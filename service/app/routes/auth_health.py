import logging
import os
from typing import List, Dict, Any
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from app.config import settings
from app.browser import browser_manager

logger = logging.getLogger("health_route")
router = APIRouter(tags=["Health & Session"])


class ImportCookiesRequest(BaseModel):
    cookies: List[Dict[str, Any]] = Field(
        ...,
        description="List of cookie dictionaries exported from browser (e.g. via EditThisCookie)",
    )


class SessionStatusResponse(BaseModel):
    app_version: str
    browser_data_dir: str
    cookies_file_exists: bool
    is_facebook_authenticated: bool
    details: str


@router.get("/health", summary="Service healthcheck")
async def health():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@router.get(
    "/session-status",
    response_model=SessionStatusResponse,
    summary="Check Facebook login status on mbasic.facebook.com",
)
async def session_status():
    cookies_exist = os.path.exists(settings.FB_COOKIES_FILE) if settings.FB_COOKIES_FILE else False
    is_logged_in = False
    details = "Not verified yet."

    try:
        async with browser_manager.get_page() as page:
            await page.goto(f"{settings.FB_BASE_URL}/messages/", wait_until="domcontentloaded")
            await browser_manager.handle_cookie_consent(page)
            is_logged_in = await browser_manager.check_is_logged_in(page)
            details = "Logged in" if is_logged_in else "Not logged in (redirected to login or credentials prompt)"
    except Exception as e:
        details = f"Browser verification error: {str(e)}"

    return SessionStatusResponse(
        app_version=settings.APP_VERSION,
        browser_data_dir=settings.BROWSER_DATA_DIR,
        cookies_file_exists=cookies_exist,
        is_facebook_authenticated=is_logged_in,
        details=details,
    )


@router.post(
    "/import-cookies",
    summary="Import session cookies into persistent Playwright profile",
)
async def import_cookies(request: ImportCookiesRequest):
    if not request.cookies:
        raise HTTPException(status_code=400, detail="Empty cookie list provided")

    try:
        count = await browser_manager.import_cookies(request.cookies)
        return {
            "status": "success",
            "imported_count": count,
            "message": f"Successfully injected {count} cookies into persistent browser storage.",
        }
    except Exception as e:
        logger.error(f"Failed to import cookies: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save cookies: {str(e)}",
        )
