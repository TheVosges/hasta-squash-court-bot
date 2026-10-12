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
from app.utils.fb_selectors import (
    COOKIE_SUBMIT_SELECTORS,
    LOGIN_INDICATORS,
    EMAIL_INPUT_SELECTORS,
    PASSWORD_INPUT_SELECTORS,
    LOGIN_SUBMIT_SELECTORS,
    TWO_FACTOR_INPUT_SELECTORS,
    TWO_FACTOR_SUBMIT_SELECTORS,
    SAVE_DEVICE_SELECTORS,
)

logger = logging.getLogger("browser_manager")
logging.basicConfig(level=logging.INFO)


class BrowserManager:
    def __init__(self):
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self._lock = asyncio.Lock()
        self._active_2fa_page: Optional[Page] = None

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

    async def save_session_cookies(self):
        """Extracts cookies from the persistent browser context and saves to file."""
        if self._context and settings.FB_COOKIES_FILE:
            try:
                cookies = await self._context.cookies()
                with open(settings.FB_COOKIES_FILE, "w", encoding="utf-8") as f:
                    json.dump(cookies, f, indent=2)
                logger.info(f"Persisted {len(cookies)} session cookies to {settings.FB_COOKIES_FILE}")
            except Exception as e:
                logger.warning(f"Could not persist cookies: {e}")

    async def login_with_credentials(
        self, email: Optional[str] = None, password: Optional[str] = None
    ) -> Dict[str, Any]:
        """Automated human-like login to mbasic.facebook.com using email and password."""
        user_email = email or settings.FB_EMAIL
        user_pass = password or settings.FB_PASSWORD

        if not user_email or not user_pass:
            return {
                "status": "error",
                "message": "No credentials provided. Set FB_EMAIL and FB_PASSWORD in .env or pass in request body.",
            }

        await self.initialize()
        async with self._lock:
            if self._active_2fa_page and not self._active_2fa_page.is_closed():
                await self._active_2fa_page.close()
            self._active_2fa_page = await self._context.new_page()
            page = self._active_2fa_page

            try:
                login_url = f"{settings.FB_BASE_URL.rstrip('/')}/login.php"
                logger.info(f"Navigating to {login_url} for automated login...")
                await page.goto(login_url, wait_until="domcontentloaded")
                await self.handle_cookie_consent(page)

                # Check if already logged in
                if await self.check_is_logged_in(page):
                    await self.save_session_cookies()
                    await page.close()
                    self._active_2fa_page = None
                    return {
                        "status": "success",
                        "message": "Already authenticated to Facebook. Session is active.",
                    }

                # 1. Locate email input
                email_input = None
                for sel in EMAIL_INPUT_SELECTORS:
                    loc = page.locator(sel).first
                    if await loc.is_visible(timeout=1500):
                        email_input = loc
                        break

                # 2. Locate password input
                pass_input = None
                for sel in PASSWORD_INPUT_SELECTORS:
                    loc = page.locator(sel).first
                    if await loc.is_visible(timeout=1500):
                        pass_input = loc
                        break

                if not email_input or not pass_input:
                    if "checkpoint" in page.url.lower():
                        return {
                            "status": "2fa_required",
                            "message": "2FA Checkpoint detected. Please submit code via POST /submit-2fa",
                            "current_url": page.url,
                        }
                    return {
                        "status": "error",
                        "message": f"Could not find email or password input fields on {page.url}",
                    }

                # Fill credentials
                logger.info(f"Filling login credentials for {user_email}...")
                await email_input.fill(user_email)
                await pass_input.fill(user_pass)

                # Locate and click submit button
                submit_btn = None
                for sel in LOGIN_SUBMIT_SELECTORS:
                    btn = page.locator(sel).first
                    if await btn.is_visible(timeout=1500):
                        submit_btn = btn
                        break

                if submit_btn:
                    await submit_btn.click()
                else:
                    await pass_input.press("Enter")

                await page.wait_for_load_state("domcontentloaded", timeout=10000)
                await self.handle_cookie_consent(page)
                current_url = page.url.lower()
                logger.info(f"Post-login URL: {page.url}")

                # Handle "Save Device / One Tap" screen if presented
                for sel in SAVE_DEVICE_SELECTORS:
                    try:
                        btn = page.locator(sel).first
                        if await btn.is_visible(timeout=1500):
                            logger.info(f"Handling post-login prompt with: {sel}")
                            await btn.click()
                            await page.wait_for_load_state("domcontentloaded", timeout=5000)
                            break
                    except Exception:
                        pass

                current_url = page.url.lower()

                # Check if 2FA Checkpoint is reached
                if "checkpoint" in current_url:
                    logger.info("2FA Checkpoint reached. Awaiting 2FA code.")
                    return {
                        "status": "2fa_required",
                        "message": "Two-factor authentication required. Please call POST /submit-2fa with {'code': '123456'}",
                        "checkpoint_url": page.url,
                    }

                # Verify if successfully logged in
                if await self.check_is_logged_in(page):
                    await self.save_session_cookies()
                    await page.close()
                    self._active_2fa_page = None
                    return {
                        "status": "success",
                        "message": "Successfully logged into Facebook! Session saved permanently.",
                    }

                # If still on login page
                if "login" in current_url:
                    return {
                        "status": "error",
                        "message": "Login attempt failed. Please check your credentials or account security.",
                        "current_url": page.url,
                    }

                # Generic success fallback
                await self.save_session_cookies()
                await page.close()
                self._active_2fa_page = None
                return {
                    "status": "success",
                    "message": f"Login completed. Current URL: {page.url}",
                }

            except Exception as e:
                logger.exception(f"Error during login: {e}")
                return {
                    "status": "error",
                    "message": f"Exception during automated login: {str(e)}",
                }

    async def submit_2fa_code(self, code: str) -> Dict[str, Any]:
        """Submits a 2FA verification code to the active Facebook checkpoint."""
        clean_code = code.strip().replace(" ", "").replace("-", "")
        await self.initialize()

        async with self._lock:
            page = self._active_2fa_page
            if not page or page.is_closed():
                page = await self._context.new_page()
                self._active_2fa_page = page
                await page.goto(f"{settings.FB_BASE_URL.rstrip('/')}/checkpoint/", wait_until="domcontentloaded")
                await self.handle_cookie_consent(page)

            try:
                logger.info(f"Submitting 2FA code to checkpoint on {page.url}...")

                # Locate 2FA code input
                code_input = None
                for sel in TWO_FACTOR_INPUT_SELECTORS:
                    loc = page.locator(sel).first
                    if await loc.is_visible(timeout=2000):
                        code_input = loc
                        break

                if not code_input:
                    return {
                        "status": "error",
                        "message": f"Could not locate 2FA code input field on {page.url}. Checkpoint might have expired.",
                    }

                await code_input.fill(clean_code)

                # Locate submit button
                submit_btn = None
                for sel in TWO_FACTOR_SUBMIT_SELECTORS:
                    btn = page.locator(sel).first
                    if await btn.is_visible(timeout=1500):
                        submit_btn = btn
                        break

                if submit_btn:
                    await submit_btn.click()
                else:
                    await code_input.press("Enter")

                await page.wait_for_load_state("domcontentloaded", timeout=10000)
                logger.info(f"Post-2FA URL: {page.url}")

                # Handle "Save browser" checkbox/radio and prompts
                for _ in range(3):
                    handled_step = False
                    for sel in SAVE_DEVICE_SELECTORS + TWO_FACTOR_SUBMIT_SELECTORS + COOKIE_SUBMIT_SELECTORS:
                        try:
                            elem = page.locator(sel).first
                            if await elem.is_visible(timeout=1000):
                                await elem.click()
                                await page.wait_for_load_state("domcontentloaded", timeout=5000)
                                handled_step = True
                                break
                        except Exception:
                            pass
                    if not handled_step:
                        break

                # Verify if logged in
                is_logged_in = await self.check_is_logged_in(page)
                if is_logged_in:
                    await self.save_session_cookies()
                    await page.close()
                    self._active_2fa_page = None
                    return {
                        "status": "success",
                        "message": "2FA confirmed! Facebook authenticated and session saved permanently.",
                    }
                else:
                    return {
                        "status": "error",
                        "message": f"2FA submitted, but session is not authenticated. Current URL: {page.url}",
                    }

            except Exception as e:
                logger.exception(f"Error submitting 2FA: {e}")
                return {
                    "status": "error",
                    "message": f"Exception while submitting 2FA code: {str(e)}",
                }


browser_manager = BrowserManager()
