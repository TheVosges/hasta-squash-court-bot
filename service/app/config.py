import os
from typing import Optional
from pydantic import BaseModel, Field

try:
    from pydantic_settings import BaseSettings

    class BaseConfig(BaseSettings):
        model_config = {"env_file": ".env", "extra": "ignore"}
except ImportError:
    try:
        from pydantic import BaseSettings

        class BaseConfig(BaseSettings):  # type: ignore
            class Config:
                env_file = ".env"
                extra = "ignore"
    except ImportError:
        class BaseConfig(BaseModel):  # type: ignore
            pass


class Settings(BaseConfig):
    APP_NAME: str = os.getenv("APP_NAME", "Hasta Squash Playwright Automation API")
    APP_VERSION: str = "1.2.0"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() in ("true", "1")

    # Browser & Storage
    BROWSER_DATA_DIR: str = Field(
        default_factory=lambda: os.getenv("BROWSER_DATA_DIR", "/app/browser_data")
    )
    PLAYWRIGHT_HEADLESS: bool = Field(
        default_factory=lambda: os.getenv("PLAYWRIGHT_HEADLESS", "true").lower() in ("true", "1")
    )
    BROWSER_TIMEOUT_MS: int = Field(
        default_factory=lambda: int(os.getenv("BROWSER_TIMEOUT_MS", "30000"))
    )
    SLOW_MO_MS: int = Field(
        default_factory=lambda: int(os.getenv("SLOW_MO_MS", "50"))
    )

    # Facebook / Messenger
    FB_BASE_URL: str = os.getenv("FB_BASE_URL", "https://mbasic.facebook.com")
    DEFAULT_GROUP_CHAT_ID: Optional[str] = os.getenv("FB_GROUP_CHAT_ID", None)
    FB_COOKIES_FILE: Optional[str] = os.getenv("FB_COOKIES_FILE", "/app/browser_data/fb_cookies.json")
    FB_EMAIL: Optional[str] = os.getenv("FB_EMAIL", None)
    FB_PASSWORD: Optional[str] = os.getenv("FB_PASSWORD", None)

    # Squash Club (Hasta la Vista / Club System)
    HASTA_BASE_URL: str = os.getenv("HASTA_BASE_URL", "https://system.hastalavista.pl")
    HASTA_USERNAME: Optional[str] = os.getenv("HASTA_USERNAME", None)
    HASTA_PASSWORD: Optional[str] = os.getenv("HASTA_PASSWORD", None)
    DEFAULT_TIME_SLOT: str = os.getenv("DEFAULT_TIME_SLOT", "19:00-20:00")


settings = Settings()
