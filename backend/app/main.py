import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models.models import GmailConnection, User, UserPreference
from app.routers import admin, alerts, assistant, auth, gmail, guardian, notifications, profile
from app.services.gmail_service import sync_user_gmail
from app.services.security import hash_password

logger = logging.getLogger("nexora")


def _bootstrap_admin_if_configured() -> None:
    settings = get_settings()
    if not (settings.ADMIN_EMAIL.strip() and settings.ADMIN_PASSWORD.strip()):
        return
    db = SessionLocal()
    try:
        email = settings.ADMIN_EMAIL.strip().lower()
        existing = db.query(User).filter(User.email == email).first()
        if not existing:
            admin_user = User(
                full_name=settings.ADMIN_FULL_NAME.strip() or "NEXORA Administrator",
                email=email,
                password_hash=hash_password(settings.ADMIN_PASSWORD),
                role="admin",
                profile_completed=True,
            )
            db.add(admin_user)
            db.flush()
            db.add(UserPreference(user_id=admin_user.id, ui_language="en", voice_language="en"))
            db.commit()
    finally:
        db.close()


async def _periodic_gmail_sync_worker(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    interval = max(30, settings.GMAIL_SYNC_INTERVAL_SECONDS)
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
            break
        except asyncio.TimeoutError:
            pass

        if not settings.google_oauth_configured:
            continue

        db = SessionLocal()
        try:
            active_conns = (
                db.query(GmailConnection)
                .filter(GmailConnection.scanner_enabled.is_(True), GmailConnection.status == "active")
                .all()
            )
            for conn in active_conns:
                await asyncio.to_thread(sync_user_gmail, db, conn.user_id)
        finally:
            db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_settings()
    if cfg.APP_ENV.lower() == "production" and "change-in-production" in cfg.SECRET_KEY:
        logger.warning("SECRET_KEY is still using the default placeholder. Set a strong SECRET_KEY in production.")
    init_db()
    _bootstrap_admin_if_configured()
    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(_periodic_gmail_sync_worker(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        await worker_task


settings = get_settings()

app = FastAPI(
    title="NEXORA API",
    description="AI-Powered Student Recruitment Scam Protection Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(gmail.router)
app.include_router(alerts.router)
app.include_router(guardian.router)
app.include_router(notifications.router)
app.include_router(assistant.router)
app.include_router(admin.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "NEXORA Backend",
        "google_oauth_configured": settings.google_oauth_configured,
        "pubsub_configured": settings.pubsub_configured,
        "smtp_configured": settings.smtp_configured,
        "ai_llm_configured": settings.ai_llm_configured,
        "web_push_configured": settings.web_push_configured,
    }
