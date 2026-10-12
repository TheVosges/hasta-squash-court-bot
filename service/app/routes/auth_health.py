import logging
import os
from typing import List, Dict, Any, Optional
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


class LoginRequest(BaseModel):
    email: Optional[str] = Field(
        default=None,
        description="Facebook email or phone number. Defaults to FB_EMAIL from environment."
    )
    password: Optional[str] = Field(
        default=None,
        description="Facebook password. Defaults to FB_PASSWORD from environment."
    )


class Submit2FARequest(BaseModel):
    code: str = Field(
        ...,
        description="6-digit verification code from authenticator app or SMS."
    )


@router.post(
    "/login",
    summary="Automated login using email and password via Playwright",
)
async def login(request: LoginRequest):
    result = await browser_manager.login_with_credentials(
        email=request.email,
        password=request.password,
    )
    if result.get("status") == "error":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("message", "Login failed"),
        )
    return result


@router.post(
    "/submit-2fa",
    summary="Submit 2FA verification code to checkpoint",
)
async def submit_2fa(request: Submit2FARequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="2FA code cannot be empty")

    result = await browser_manager.submit_2fa_code(request.code)
    if result.get("status") == "error":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("message", "2FA submission failed"),
        )
    return result

