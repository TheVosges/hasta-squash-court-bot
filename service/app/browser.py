import os
import json
import logging
import asyncio
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager

try:
    from playwright.async_api import async_playwright, Playwright, BrowserContext, Page, Error as PlaywrightError
except ImportError:
    async_playwright = None
    Playwright = Any  # type: ignore
    BrowserContext = Any  # type: ignore
    Page = Any  # type: ignore
    PlaywrightError = Exception  # type: ignore

from app.config import settings
from app.utils.fb_selectors import COOKIE_SUBMIT_SELECTORS, LOGIN_INDICATORS

logger = logging.getLogger("browser_manager")
logging.basicConfig(level=logging.INFO)


class BrowserManager:
    def __init__(self):
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self._lock = asyncio.Lock()

    async def initialize(self):
        """Initializes Playwright persistent browser context."""
        async with self._lock:
            if self._context is not None:
                return

            os.makedirs(settings.BROWSER_DATA_DIR, exist_ok=True)
            logger.info(f"Initializing Playwright with persistent context in: {settings.BROWSER_DATA_DIR}")

            self._playwright = await async_playwright().start()

            # Mobile user-agent works best with mbasic.facebook.com
            user_agent = (
                "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36"
            )

            launch_args = [
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-accelerated-2d-canvas",
                "--no-first-run",
                "--no-zygote",
                "--disable-gpu",
            ]

            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=settings.BROWSER_DATA_DIR,
                headless=settings.PLAYWRIGHT_HEADLESS,
                args=launch_args,
                user_agent=user_agent,
                viewport={"width": 412, "height": 915},
                locale="pl-PL",
                timezone_id="Europe/Warsaw",
                slow_mo=settings.SLOW_MO_MS,
            )

            # Check if cookie file exists to inject
            if settings.FB_COOKIES_FILE and os.path.exists(settings.FB_COOKIES_FILE):
                try:
                    with open(settings.FB_COOKIES_FILE, "r", encoding="utf-8") as f:
                        cookies = json.load(f)
                    if isinstance(cookies, list) and len(cookies) > 0:
                        await self._context.add_cookies(cookies)
                        logger.info(f"Loaded {len(cookies)} cookies from {settings.FB_COOKIES_FILE}")
                except Exception as e:
                    logger.warning(f"Could not load cookies from {settings.FB_COOKIES_FILE}: {e}")

    async def close(self):
        """Clean shutdown of browser context and playwright instance."""
        async with self._lock:
            if self._context:
                await self._context.close()
                self._context = None
            if self._playwright:
                await self._playwright.stop()
                self._playwright = None
            logger.info("Playwright browser manager shut down successfully.")

    @asynccontextmanager
    async def get_page(self):
        """Provides a safe isolated page inside a concurrency lock."""
        await self.initialize()
        async with self._lock:
            page = await self._context.new_page()
            try:
                page.set_default_timeout(settings.BROWSER_TIMEOUT_MS)
                page.set_default_navigation_timeout(settings.BROWSER_TIMEOUT_MS)
                yield page
            finally:
                if not page.is_closed():
                    await page.close()

    async def handle_cookie_consent(self, page: Page) -> bool:
        """
        Attempts to detect and dismiss cookie consent banners on Facebook.
        Returns True if a banner was found and dismissed.
        """
        try:
            for selector in COOKIE_SUBMIT_SELECTORS:
                try:
                    button = page.locator(selector).first
                    if await button.is_visible(timeout=1500):
                        logger.info(f"Detected cookie consent banner with selector: {selector}. Clicking...")
                        await button.click()
                        await page.wait_for_load_state("domcontentloaded", timeout=5000)
                        return True
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Cookie consent check finished: {e}")
        return False

    async def check_is_logged_in(self, page: Page) -> bool:
        """
        Verifies whether the current page indicates an active Facebook login.
        """
        current_url = page.url.lower()
        if "login" in current_url or "checkpoint" in current_url:
            return False

        for selector in LOGIN_INDICATORS:
            try:
                if await page.locator(selector).first.is_visible(timeout=1000):
                    return False
            except Exception:
                continue

        return True

    async def import_cookies(self, cookies: List[Dict[str, Any]]) -> int:
        """Imports session cookies into current context and saves to persistent file."""
        await self.initialize()
        async with self._lock:
            # Format cookies if necessary
            formatted = []
            for c in cookies:
                cookie_dict = {
                    "name": c.get("name"),
                    "value": c.get("value"),
                    "domain": c.get("domain", ".facebook.com"),
                    "path": c.get("path", "/"),
                    "httpOnly": c.get("httpOnly", False),
                    "secure": c.get("secure", True),
                    "sameSite": c.get("sameSite", "Lax"),
                }
                if "expires" in c:
                    cookie_dict["expires"] = c["expires"]
                formatted.append(cookie_dict)

            await self._context.add_cookies(formatted)
            if settings.FB_COOKIES_FILE:
                with open(settings.FB_COOKIES_FILE, "w", encoding="utf-8") as f:
                    json.dump(formatted, f, indent=2)
            logger.info(f"Successfully imported {len(formatted)} cookies.")
            return len(formatted)


browser_manager = BrowserManager()
