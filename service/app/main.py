import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.browser import browser_manager
from app.routes import messenger, reactions, courts, auth_health

# Configure root logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    # Playwright browser manager initializes lazily or can be pre-warmed
    yield
    # Shutdown actions
    logger.info("Shutting down browser manager...")
    await browser_manager.close()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Microservice powering n8n squash court automation, Facebook Messenger reactions, and message sending.",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include endpoint routers
app.include_router(messenger.router)
app.include_router(reactions.router)
app.include_router(courts.router)
app.include_router(auth_health.router)


@app.get("/", summary="Root index")
async def root():
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs_url": "/docs",
        "endpoints": [
            "POST /login",
            "POST /submit-2fa",
            "POST /send-message",
            "POST /scrape-reactions",
            "POST /sync-courts",
            "GET  /health",
            "GET  /session-status",
            "POST /import-cookies",
        ],
    }
