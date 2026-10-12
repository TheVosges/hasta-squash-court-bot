import logging
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from app.config import settings
from app.browser import browser_manager
from app.utils.fb_selectors import (
    format_mbasic_thread_url,
    COMPOSER_SELECTORS,
    SEND_BUTTON_SELECTORS,
)

logger = logging.getLogger("messenger_route")
router = APIRouter(tags=["Messenger"])


class SendMessageRequest(BaseModel):
    group_chat_id: str = Field(..., description="Messenger group chat ID, e.g. '123456789' or 'cid.g.123456789'")
    message: str = Field(..., description="Text message content to send")


class SendMessageResponse(BaseModel):
    status: str
    group_chat_id: str
    message_length: int
    sent_at: str
    details: Optional[str] = None


@router.post(
    "/send-message",
    response_model=SendMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Send message to Messenger group via mbasic.facebook.com",
)
async def send_message(request: SendMessageRequest):
    if not request.group_chat_id.strip():
        raise HTTPException(status_code=400, detail="group_chat_id cannot be empty")
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="message content cannot be empty")

    target_url = format_mbasic_thread_url(settings.FB_BASE_URL, request.group_chat_id)
    logger.info(f"Navigating to Messenger thread URL: {target_url}")

    async with browser_manager.get_page() as page:
        try:
            # 1. Navigate to target thread
            response = await page.goto(target_url, wait_until="domcontentloaded")
            if response and response.status >= 400:
                logger.warning(f"Received HTTP {response.status} when accessing {target_url}")

            # 2. Handle Cookie Consent if displayed
            dismissed = await browser_manager.handle_cookie_consent(page)
            if dismissed:
                logger.info("Dismissed cookie consent banner, ensuring thread is loaded...")
                await page.wait_for_timeout(1000)

            # 3. Check for active login session
            is_logged_in = await browser_manager.check_is_logged_in(page)
            if not is_logged_in:
                logger.info("Session not authenticated. Checking for automatic login credentials...")
                if settings.FB_EMAIL and settings.FB_PASSWORD:
                    login_res = await browser_manager.login_with_credentials()
                    if login_res.get("status") == "success":
                        logger.info("Automatic login succeeded! Reloading thread URL...")
                        await page.goto(target_url, wait_until="domcontentloaded")
                        is_logged_in = await browser_manager.check_is_logged_in(page)
                    elif login_res.get("status") == "2fa_required":
                        raise HTTPException(
                            status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Facebook 2FA required. Please submit your 6-digit code to POST /submit-2fa with {'code': '123456'}.",
                        )

            if not is_logged_in:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=(
                        "Facebook session not authenticated. "
                        "Please configure FB_EMAIL & FB_PASSWORD in .env or call POST /login."
                    ),
                )

            # 4. Locate composer textarea
            composer_locator = None
            for sel in COMPOSER_SELECTORS:
                try:
                    loc = page.locator(sel).first
                    if await loc.is_visible(timeout=2000):
                        composer_locator = loc
                        logger.info(f"Located message composer using selector: {sel}")
                        break
                except Exception:
                    continue

            if not composer_locator:
                current_url = page.url
                title = await page.title()
                logger.error(f"Failed to find composer. Current URL: {current_url}, Title: {title}")
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Could not locate message textarea on page (URL: {current_url}, Title: {title})",
                )

            # 5. Focus and type the message
            await composer_locator.click()
            await composer_locator.fill(request.message)
            logger.info("Message text filled into composer")

            # 6. Locate Send button
            send_button = None
            for sel in SEND_BUTTON_SELECTORS:
                try:
                    btn = page.locator(sel).first
                    if await btn.is_visible(timeout=1500):
                        send_button = btn
                        logger.info(f"Located send button using selector: {sel}")
                        break
                except Exception:
                    continue

            if not send_button:
                # Fallback: attempt to submit the parent form
                logger.warning("Dedicated send button not found, attempting to submit parent form...")
                form = composer_locator.locator("xpath=ancestor::form[1]")
                if await form.count() > 0:
                    await form.evaluate("form => form.submit()")
                else:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Could not locate Send button or parent form on mbasic.facebook.com",
                    )
            else:
                await send_button.click()

            # 7. Wait for post-submission network load
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=7000)
            except Exception:
                pass

            sent_timestamp = datetime.utcnow().isoformat() + "Z"
            logger.info(f"Message successfully sent to {request.group_chat_id}")

            return SendMessageResponse(
                status="success",
                group_chat_id=request.group_chat_id,
                message_length=len(request.message),
                sent_at=sent_timestamp,
                details="Message successfully dispatched via mbasic.facebook.com",
            )

        except HTTPException:
            raise
        except Exception as e:
            logger.exception(f"Unexpected error while sending message: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Internal Playwright error sending message: {str(e)}",
            )
