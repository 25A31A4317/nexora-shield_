from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NEXORA"
    APP_ENV: str = "development"
    SECRET_KEY: str = "nexora-dev-secret-change-in-production-min-32-chars"
    TOKEN_ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'nexora.db').as_posix()}"

    # Google OAuth 2.0 / Gmail API
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/gmail/callback"
    GMAIL_PUBSUB_TOPIC: str = ""
    GMAIL_PUBSUB_VERIFICATION_TOKEN: str = ""
    GMAIL_SYNC_INTERVAL_SECONDS: int = 120

    # Email Delivery (Resend / Brevo HTTPS API for cloud, or SMTP for local/VPS)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_FROM_NAME: str = "NEXORA Protection"
    SMTP_USE_TLS: bool = True
    BREVO_API_KEY: str = ""
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = ""

    # External Conversational AI / LLM (Groq / OpenAI / OpenRouter / Gemini)
    AI_API_KEY: str = ""
    AI_API_BASE_URL: str = "https://api.openai.com/v1"
    AI_MODEL: str = "gpt-4o-mini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # Optional Admin bootstrap
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""
    ADMIN_FULL_NAME: str = "NEXORA Administrator"

    # Web Push Notifications (VAPID)
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_SUBJECT: str = "mailto:security@nexora.local"

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def google_oauth_configured(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID.strip() and self.GOOGLE_CLIENT_SECRET.strip())

    @property
    def pubsub_configured(self) -> bool:
        return bool(self.GMAIL_PUBSUB_TOPIC.strip())

    @property
    def smtp_configured(self) -> bool:
        has_sender = bool(self.SMTP_FROM_EMAIL.strip() or self.SMTP_USERNAME.strip())
        if self.RESEND_API_KEY.strip() and (self.RESEND_FROM_EMAIL.strip() or has_sender):
            return True
        if self.BREVO_API_KEY.strip() and has_sender:
            return True
        return bool(self.SMTP_HOST.strip() and has_sender)

    @property
    def ai_llm_configured(self) -> bool:
        return bool(self.AI_API_KEY.strip() or self.GEMINI_API_KEY.strip())

    @property
    def web_push_configured(self) -> bool:
        return bool(self.VAPID_PUBLIC_KEY.strip() and self.VAPID_PRIVATE_KEY.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
