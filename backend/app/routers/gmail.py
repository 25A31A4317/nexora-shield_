import asyncio
import base64
import json
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, get_db
from app.dependencies import get_current_user
from app.models.models import GmailConnection, User
from app.schemas import ScannerStatusResponse, ScannerToggleRequest
from app.services.gmail_service import (
    build_google_oauth_url,
    compute_scanner_status,
    exchange_code_and_connect,
    revoke_and_disconnect_gmail,
    sync_user_gmail,
)

router = APIRouter(prefix="/api/gmail", tags=["Gmail & Automatic Scanner"])


@router.get("/status", response_model=ScannerStatusResponse)
def get_scanner_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == current_user.id).first()
    status_val = compute_scanner_status(conn)
    connected = bool(conn and (conn.encrypted_access_token or conn.encrypted_refresh_token) and status_val != "not_connected")
    return ScannerStatusResponse(
        oauth_configured=settings.google_oauth_configured,
        pubsub_configured=settings.pubsub_configured,
        smtp_configured=settings.smtp_configured,
        ai_llm_configured=settings.ai_llm_configured,
        connected=connected,
        gmail_address=conn.gmail_address if conn else None,
        scanner_enabled=bool(conn and conn.scanner_enabled),
        status=status_val,
        last_successful_scan_at=conn.last_successful_scan_at if conn else None,
        last_error=conn.last_error if conn else None,
        watch_active=bool(conn and conn.watch_expiration),
    )


@router.get("/connect-url")
def get_connect_url(current_user: User = Depends(get_current_user)):
    url, err = build_google_oauth_url(current_user.id)
    if err or not url:
        raise HTTPException(status_code=400, detail=err or "Google OAuth is not configured.")
    return {"auth_url": url}


@router.get("/callback")
def oauth_callback(
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    base_redirect = f"{settings.FRONTEND_URL.rstrip('/')}/offers"

    if error:
        return RedirectResponse(url=f"{base_redirect}?gmail=error&reason={quote(error)}")
    if not code or not state:
        return RedirectResponse(url=f"{base_redirect}?gmail=error&reason=missing_oauth_parameters")

    ok, msg, user_id = exchange_code_and_connect(db, code, state)
    if not ok:
        return RedirectResponse(url=f"{base_redirect}?gmail=error&reason={quote(msg)}")

    if user_id:
        sync_user_gmail(db, user_id)

    return RedirectResponse(url=f"{base_redirect}?gmail=connected")


@router.post("/toggle")
def toggle_scanner(
    payload: ScannerToggleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.google_oauth_configured:
        raise HTTPException(status_code=400, detail="Google OAuth credentials are not configured.")

    conn = db.query(GmailConnection).filter(GmailConnection.user_id == current_user.id).first()
    if not conn or not (conn.encrypted_access_token or conn.encrypted_refresh_token):
        raise HTTPException(status_code=400, detail="Please connect your Gmail account first.")
    if conn.status == "permission_required":
        raise HTTPException(status_code=400, detail="Gmail permission is required. Please reconnect Gmail.")

    conn.scanner_enabled = payload.enabled
    conn.status = "active" if payload.enabled else "inactive"
    db.commit()

    return {"scanner_enabled": conn.scanner_enabled, "status": conn.status}


@router.post("/sync")
def manual_sync_trigger(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ok, msg, new_alerts = sync_user_gmail(db, current_user.id)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg, "new_alerts": new_alerts}


@router.post("/disconnect")
def disconnect_gmail(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ok, msg = revoke_and_disconnect_gmail(db, current_user.id)
    return {"disconnected": ok, "message": msg}


@router.post("/pubsub/webhook")
async def gmail_pubsub_webhook(
    request: Request,
    token: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if settings.GMAIL_PUBSUB_VERIFICATION_TOKEN and token != settings.GMAIL_PUBSUB_VERIFICATION_TOKEN:
        raise HTTPException(status_code=403, detail="Invalid Pub/Sub verification token.")

    try:
        body = await request.json()
        message = body.get("message", {})
        encoded_data = message.get("data", "")
        if not encoded_data:
            return {"status": "ignored"}
        decoded = json.loads(base64.b64decode(encoded_data).decode("utf-8"))
        gmail_address = (decoded.get("emailAddress") or "").strip().lower()
        if not gmail_address:
            return {"status": "ignored"}

        conn = (
            db.query(GmailConnection)
            .filter(
                func.lower(GmailConnection.gmail_address) == gmail_address,
                GmailConnection.scanner_enabled.is_(True),
            )
            .first()
        )
        if conn:
            target_user_id = conn.user_id

            def _run_sync():
                thread_db = SessionLocal()
                try:
                    sync_user_gmail(thread_db, target_user_id)
                finally:
                    thread_db.close()

            await asyncio.to_thread(_run_sync)
        return {"status": "processed"}
    except Exception:
        return {"status": "ignored"}
