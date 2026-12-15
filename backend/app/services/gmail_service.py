import base64
import email.utils
import io
import json
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlencode

import httpx
from pypdf import PdfReader
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.models import (
    GmailConnection,
    GuardianConnection,
    IntegrationEventLog,
    Notification,
    ProcessedMessage,
    ScanResultAlert,
    User,
)
from app.services.ai_analyzer import analyze_recruitment_email, classify_recruitment_relevance
from app.services.email_service import send_guardian_high_risk_summary
from app.services.push_service import send_web_push_for_alert
from app.services.security import decrypt_secret, encrypt_secret, sign_oauth_state, verify_oauth_state

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


def log_integration_event(db: Session, service: str, level: str, message: str) -> None:
    entry = IntegrationEventLog(service=service, level=level, message=message[:1000])
    db.add(entry)
    db.commit()


def compute_scanner_status(conn: Optional[GmailConnection]) -> str:
    settings = get_settings()
    if not settings.google_oauth_configured:
        return "setup_required"
    if not conn or (not conn.encrypted_access_token and not conn.encrypted_refresh_token):
        return "not_connected"
    if conn.status == "permission_required":
        return "permission_required"
    if conn.scanner_enabled:
        return "active"
    return "inactive"


def build_google_oauth_url(user_id: int) -> Tuple[Optional[str], Optional[str]]:
    settings = get_settings()
    if not settings.google_oauth_configured:
        return None, "Google OAuth 2.0 credentials are not configured."

    state = sign_oauth_state(user_id)
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "redirect_uri": settings.GOOGLE_REDIRECT_URI.strip(),
        "response_type": "code",
        "scope": GMAIL_READONLY_SCOPE,
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}", None


def exchange_code_and_connect(db: Session, code: str, state: str) -> Tuple[bool, str, Optional[int]]:
    settings = get_settings()
    if not settings.google_oauth_configured:
        return False, "Google OAuth 2.0 credentials are not configured.", None

    user_id = verify_oauth_state(state)
    if not user_id:
        return False, "Invalid or expired OAuth state parameter.", None

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False, "Authenticated user not found.", None

    try:
        with httpx.Client(timeout=15.0) as client:
            token_resp = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.GOOGLE_CLIENT_ID.strip(),
                    "client_secret": settings.GOOGLE_CLIENT_SECRET.strip(),
                    "redirect_uri": settings.GOOGLE_REDIRECT_URI.strip(),
                    "grant_type": "authorization_code",
                },
            )
            if token_resp.status_code != 200:
                log_integration_event(db, "gmail_oauth", "error", f"Token exchange failed: {token_resp.text}")
                return False, "Failed to exchange Google authorization code.", user_id

            token_data = token_resp.json()
            access_token = token_data.get("access_token")
            refresh_token = token_data.get("refresh_token")
            expires_in = int(token_data.get("expires_in", 3600))
            scopes = token_data.get("scope", "")

            if not access_token:
                log_integration_event(db, "gmail_oauth", "error", "Google OAuth response missing access_token.")
                return False, "Google OAuth response did not include an access token.", user_id

            if GMAIL_READONLY_SCOPE not in scopes.split():
                log_integration_event(db, "gmail_oauth", "warning", "Gmail read-only permission was not granted.")
                return False, "Required Gmail read-only permission was not granted.", user_id

            profile_resp = client.get(
                f"{GMAIL_API_BASE}/profile",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if profile_resp.status_code != 200:
                log_integration_event(db, "gmail_oauth", "error", f"Gmail profile fetch failed: {profile_resp.text}")
                return False, "Could not verify connected Gmail profile.", user_id

            profile_data = profile_resp.json()
            gmail_address = (profile_data.get("emailAddress") or "").strip().lower() or None
            history_id = str(profile_data.get("historyId", "")) or None

            conn = db.query(GmailConnection).filter(GmailConnection.user_id == user_id).first()
            if not conn:
                conn = GmailConnection(user_id=user_id)
                db.add(conn)

            conn.gmail_address = gmail_address
            conn.encrypted_access_token = encrypt_secret(access_token)
            if refresh_token:
                conn.encrypted_refresh_token = encrypt_secret(refresh_token)
            conn.token_expiry = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
            conn.scopes = scopes
            conn.scanner_enabled = True
            conn.status = "active"
            conn.last_error = None
            conn.history_id = history_id

            # Optional Gmail Pub/Sub watch setup
            if settings.pubsub_configured:
                watch_resp = client.post(
                    f"{GMAIL_API_BASE}/watch",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={
                        "topicName": settings.GMAIL_PUBSUB_TOPIC.strip(),
                        "labelIds": ["INBOX"],
                    },
                )
                if watch_resp.status_code == 200:
                    w_data = watch_resp.json()
                    if w_data.get("historyId"):
                        conn.history_id = str(w_data["historyId"])
                    if w_data.get("expiration"):
                        exp_ms = int(w_data["expiration"])
                        conn.watch_expiration = datetime.fromtimestamp(exp_ms / 1000, tz=timezone.utc)
                else:
                    log_integration_event(
                        db,
                        "pubsub",
                        "warning",
                        f"Gmail watch registration failed (periodic sync will still run): {watch_resp.text}",
                    )

            db.commit()
            log_integration_event(db, "gmail_oauth", "info", f"Connected Gmail for user_id={user_id}")
            return True, "Gmail connected and automatic scanner activated.", user_id
    except Exception as exc:
        log_integration_event(db, "gmail_oauth", "error", f"OAuth exception: {str(exc)}")
        return False, f"OAuth connection error: {str(exc)}", user_id


def revoke_and_disconnect_gmail(db: Session, user_id: int) -> Tuple[bool, str]:
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user_id).first()
    if not conn:
        return True, "Gmail was already disconnected."

    token_to_revoke = decrypt_secret(conn.encrypted_refresh_token) or decrypt_secret(conn.encrypted_access_token)
    if token_to_revoke:
        try:
            with httpx.Client(timeout=10.0) as client:
                client.post(GOOGLE_REVOKE_URL, params={"token": token_to_revoke})
        except Exception as exc:
            log_integration_event(db, "gmail_oauth", "warning", f"Token revocation warning: {str(exc)}")

    conn.gmail_address = None
    conn.encrypted_access_token = None
    conn.encrypted_refresh_token = None
    conn.token_expiry = None
    conn.scopes = None
    conn.scanner_enabled = False
    conn.status = "not_connected"
    conn.history_id = None
    conn.watch_expiration = None
    conn.last_error = None
    db.commit()
    log_integration_event(db, "gmail_oauth", "info", f"Disconnected Gmail for user_id={user_id}")
    return True, "Gmail disconnected and access revoked."


def _get_valid_access_token(db: Session, conn: GmailConnection) -> Optional[str]:
    settings = get_settings()
    access_token = decrypt_secret(conn.encrypted_access_token)
    refresh_token = decrypt_secret(conn.encrypted_refresh_token)

    now = datetime.now(timezone.utc)
    if access_token and conn.token_expiry:
        expiry = conn.token_expiry
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry > now + timedelta(seconds=90):
            return access_token

    if not refresh_token or not settings.google_oauth_configured:
        conn.status = "permission_required"
        conn.scanner_enabled = False
        conn.last_error = "Access token expired and no refresh token is available. Please reconnect Gmail."
        db.commit()
        return None

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID.strip(),
                    "client_secret": settings.GOOGLE_CLIENT_SECRET.strip(),
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            if resp.status_code != 200:
                conn.status = "permission_required"
                conn.scanner_enabled = False
                conn.last_error = "Gmail permission expired or was revoked. Please reconnect Gmail."
                db.commit()
                log_integration_event(db, "gmail_oauth", "error", f"Refresh failed: {resp.text}")
                return None

            data = resp.json()
            new_access = data.get("access_token")
            if not new_access:
                conn.status = "permission_required"
                conn.scanner_enabled = False
                conn.last_error = "Token refresh response did not return an access token. Please reconnect Gmail."
                db.commit()
                return None
            expires_in = int(data.get("expires_in", 3600))
            conn.encrypted_access_token = encrypt_secret(new_access)
            if data.get("refresh_token"):
                conn.encrypted_refresh_token = encrypt_secret(data["refresh_token"])
            conn.token_expiry = now + timedelta(seconds=expires_in)
            conn.last_error = None
            db.commit()
            return new_access
    except Exception as exc:
        conn.last_error = f"Token refresh network error: {str(exc)}"
        db.commit()
        return None


def _decode_base64url_bytes(data: str) -> bytes:
    if not data:
        return b""
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("utf-8"))


def _decode_base64url(data: str) -> str:
    if not data:
        return ""
    return _decode_base64url_bytes(data).decode("utf-8", errors="replace")


def extract_pdf_text(raw_bytes: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        chunks: List[str] = []
        for page in reader.pages[:10]:
            txt = page.extract_text() or ""
            if txt.strip():
                chunks.append(txt.strip())
            if sum(len(c) for c in chunks) >= 15000:
                break
        return "\n".join(chunks)[:15000]
    except Exception:
        return ""


_extract_pdf_text = extract_pdf_text


def _extract_attachments(
    payload: dict,
    message_id: str,
    gmail_client: Optional[httpx.Client] = None,
    headers: Optional[Dict[str, str]] = None,
) -> Tuple[List[str], str]:
    """
    Collect attachment filenames and extract text from safe-sized PDF/text/HTML attachments.
    """
    names: List[str] = []
    texts: List[str] = []
    max_att_bytes = 2 * 1024 * 1024

    def walk(part: dict):
        filename = (part.get("filename") or "").strip()
        mime = (part.get("mimeType") or "").lower()
        body = part.get("body") or {}
        size = int(body.get("size") or 0)

        if filename:
            names.append(filename)
            raw_bytes: Optional[bytes] = None
            if body.get("data"):
                raw_bytes = _decode_base64url_bytes(body["data"])
            elif body.get("attachmentId") and gmail_client and headers and size <= max_att_bytes:
                try:
                    att_resp = gmail_client.get(
                        f"{GMAIL_API_BASE}/messages/{message_id}/attachments/{body['attachmentId']}",
                        headers=headers,
                    )
                    if att_resp.status_code == 200 and att_resp.json().get("data"):
                        raw_bytes = _decode_base64url_bytes(att_resp.json()["data"])
                except Exception:
                    raw_bytes = None

            if raw_bytes:
                lower_name = filename.lower()
                if mime == "application/pdf" or lower_name.endswith(".pdf"):
                    pdf_txt = _extract_pdf_text(raw_bytes)
                    if pdf_txt:
                        texts.append(pdf_txt)
                elif mime.startswith("text/") or lower_name.endswith((".txt", ".csv")):
                    texts.append(raw_bytes.decode("utf-8", errors="replace")[:8000])

        for sub in part.get("parts", []) or []:
            walk(sub)

    walk(payload or {})
    return names, "\n".join(texts)[:15000]


def _extract_email_body(payload: dict) -> str:
    plain_parts: List[str] = []
    html_parts: List[str] = []

    def walk(part: dict):
        filename = (part.get("filename") or "").strip()
        mime = part.get("mimeType", "")
        body_data = part.get("body", {}).get("data")
        if body_data and not filename:
            decoded = _decode_base64url(body_data)
            if mime == "text/plain":
                plain_parts.append(decoded)
            elif mime == "text/html":
                html_parts.append(decoded)
        for sub in part.get("parts", []) or []:
            walk(sub)

    walk(payload or {})
    if plain_parts:
        return "\n".join(plain_parts)
    if html_parts:
        raw_html = "\n".join(html_parts)
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw_html, flags=re.S | re.I)
        text = re.sub(r"<[^>]+>", " ", text)
        return unescape(re.sub(r"\s+", " ", text)).strip()
    return ""


def _parse_headers(headers: List[dict]) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for h in headers or []:
        name = (h.get("name") or "").lower()
        if name in {"from", "subject", "reply-to", "date"}:
            result[name] = h.get("value") or ""
    return result


def process_raw_gmail_message(
    db: Session,
    user: User,
    msg_data: dict,
    gmail_client: Optional[httpx.Client] = None,
    headers: Optional[Dict[str, str]] = None,
) -> Optional[ScanResultAlert]:
    """
    Deduplicate, relevance-filter, analyze (body + attachments + thread context),
    verify company, and persist alerts for a Gmail message.
    """
    msg_id = msg_data.get("id")
    if not msg_id:
        return None

    existing = (
        db.query(ProcessedMessage)
        .filter(ProcessedMessage.user_id == user.id, ProcessedMessage.gmail_message_id == msg_id)
        .first()
    )
    if existing:
        return None

    payload = msg_data.get("payload", {})
    parsed_headers = _parse_headers(payload.get("headers", []))
    raw_from = parsed_headers.get("from", "")
    sender_name, sender_email = email.utils.parseaddr(raw_from)
    subject = parsed_headers.get("subject", "(No Subject)")
    body = _extract_email_body(payload) or msg_data.get("snippet", "")
    label_ids = msg_data.get("labelIds", [])
    attachment_names, attachment_text = _extract_attachments(
        payload=payload,
        message_id=msg_id,
        gmail_client=gmail_client,
        headers=headers,
    )

    is_relevant, reason = classify_recruitment_relevance(
        subject=subject,
        sender_name=sender_name,
        sender_email=sender_email,
        body=body,
        label_ids=label_ids,
        attachment_names=attachment_names,
        attachment_text=attachment_text,
    )

    processed = ProcessedMessage(
        user_id=user.id,
        gmail_message_id=msg_id,
        thread_id=msg_data.get("threadId"),
        is_relevant=is_relevant,
        relevance_reason=reason[:255],
    )
    db.add(processed)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None

    if not is_relevant:
        return None

    thread_id = msg_data.get("threadId")
    prior_alerts_count = 0
    prior_max_risk = 0
    if thread_id:
        prior_alerts = (
            db.query(ScanResultAlert.risk_score)
            .filter(ScanResultAlert.user_id == user.id, ScanResultAlert.thread_id == thread_id)
            .all()
        )
        if prior_alerts:
            prior_alerts_count = len(prior_alerts)
            prior_max_risk = max(r[0] for r in prior_alerts)

    analysis = analyze_recruitment_email(
        subject=subject,
        sender_name=sender_name,
        sender_email=sender_email,
        body=body,
        perform_network_checks=True,
        attachment_names=attachment_names,
        attachment_text=attachment_text,
        prior_thread_alerts_count=prior_alerts_count,
        prior_thread_max_risk=prior_max_risk,
    )

    alert = ScanResultAlert(
        user_id=user.id,
        gmail_message_id=msg_id,
        thread_id=thread_id,
        sender_name=sender_name or None,
        sender_email=sender_email or None,
        subject=subject[:500],
        claimed_company=analysis.company_verification.claimed_company or None,
        risk_category=analysis.risk_category,
        risk_score=analysis.risk_score,
        reasons_en=json.dumps(analysis.reasons_en, ensure_ascii=False),
        reasons_te=json.dumps(analysis.reasons_te, ensure_ascii=False),
        recommended_action_en=analysis.recommended_action_en,
        recommended_action_te=analysis.recommended_action_te,
        explanation_en=analysis.explanation_en,
        explanation_te=analysis.explanation_te,
        analysis_mode=analysis.analysis_mode,
        company_verification_status=analysis.company_verification.status,
        company_verification_details_en=json.dumps(analysis.company_verification.details_en, ensure_ascii=False),
        company_verification_details_te=json.dumps(analysis.company_verification.details_te, ensure_ascii=False),
        signal_details_json=json.dumps(analysis.signal_details, ensure_ascii=False),
        opportunity_details_json=json.dumps(analysis.opportunity_details, ensure_ascii=False),
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)

    # Create Truecaller-style warning notification (deduplicated per user_id + gmail_message_id)
    if alert.risk_category == "High Risk":
        r_level, w_color = "HIGH_RISK", "RED"
    elif alert.risk_category in ("Suspicious", "Needs Verification"):
        r_level, w_color = "SUSPICIOUS", "ORANGE"
    else:
        r_level, w_color = "LOW_RISK", "GREEN"

    notif = Notification(
        user_id=user.id,
        alert_id=alert.id,
        gmail_message_id=msg_id,
        sender_name=alert.sender_name,
        sender_email=alert.sender_email,
        subject=alert.subject,
        risk_level=r_level,
        warning_color=w_color,
        risk_score=alert.risk_score,
        is_read=False,
        is_cleared=False,
    )
    db.add(notif)
    try:
        db.commit()
        db.refresh(notif)
        send_web_push_for_alert(db, user.id, alert, notif)
    except IntegrityError:
        db.rollback()

    # Notify accepted guardian ONLY on High Risk when student consent is granted
    if alert.risk_category == "High Risk":
        guardian = (
            db.query(GuardianConnection)
            .filter(
                GuardianConnection.user_id == user.id,
                GuardianConnection.status == "Accepted",
                GuardianConnection.student_consent.is_(True),
            )
            .order_by(GuardianConnection.id.desc())
            .first()
        )
        if guardian:
            sent, err = send_guardian_high_risk_summary(
                guardian_email=guardian.guardian_email,
                guardian_name=guardian.guardian_name,
                student_name=user.full_name,
                claimed_company=alert.claimed_company or "Unknown Organization",
                risk_score=alert.risk_score,
                summary_text=" ".join(analysis.reasons_en),
            )
            if sent:
                alert.guardian_notified = True
                db.commit()
            elif err:
                log_integration_event(db, "smtp", "warning", f"Guardian high-risk notify skipped/failed: {err}")

    return alert


def _ensure_pubsub_watch(
    db: Session,
    conn: GmailConnection,
    client: httpx.Client,
    headers: Dict[str, str],
) -> None:
    settings = get_settings()
    if not settings.pubsub_configured:
        return
    now = datetime.now(timezone.utc)
    needs_watch = conn.watch_expiration is None
    if conn.watch_expiration is not None:
        exp = conn.watch_expiration
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now + timedelta(hours=24):
            needs_watch = True
    if not needs_watch:
        return
    try:
        watch_resp = client.post(
            f"{GMAIL_API_BASE}/watch",
            headers=headers,
            json={"topicName": settings.GMAIL_PUBSUB_TOPIC.strip(), "labelIds": ["INBOX"]},
        )
        if watch_resp.status_code == 200:
            w_data = watch_resp.json()
            if w_data.get("expiration"):
                conn.watch_expiration = datetime.fromtimestamp(int(w_data["expiration"]) / 1000, tz=timezone.utc)
                db.commit()
    except Exception as exc:
        log_integration_event(db, "pubsub", "warning", f"Watch renewal warning: {str(exc)}")


def sync_user_gmail(db: Session, user_id: int) -> Tuple[bool, str, int]:
    """
    Synchronize new Gmail inbox messages using History API (when available) or recent message listing.
    Returns (success, message, new_alerts_count).
    """
    settings = get_settings()
    if not settings.google_oauth_configured:
        return False, "Google OAuth 2.0 is not configured.", 0

    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user_id).first()
    if not conn or not (conn.encrypted_access_token or conn.encrypted_refresh_token):
        return False, "Gmail is not connected.", 0
    if not conn.scanner_enabled:
        return False, "Automatic scanner is currently paused.", 0

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False, "User not found.", 0

    access_token = _get_valid_access_token(db, conn)
    if not access_token:
        return False, conn.last_error or "Gmail permission required.", 0

    headers = {"Authorization": f"Bearer {access_token}"}
    message_ids: List[str] = []
    latest_history_id = conn.history_id

    try:
        with httpx.Client(timeout=20.0) as client:
            used_history = False
            if conn.history_id:
                page_token: Optional[str] = None
                for _ in range(5):
                    params: Dict[str, str] = {
                        "startHistoryId": conn.history_id,
                        "historyTypes": "messageAdded",
                        "labelId": "INBOX",
                    }
                    if page_token:
                        params["pageToken"] = page_token
                    hist_resp = client.get(f"{GMAIL_API_BASE}/history", headers=headers, params=params)
                    if hist_resp.status_code == 200:
                        used_history = True
                        h_data = hist_resp.json()
                        if h_data.get("historyId"):
                            latest_history_id = str(h_data["historyId"])
                        for item in h_data.get("history", []) or []:
                            for added in item.get("messagesAdded", []) or []:
                                mid = (added.get("message") or {}).get("id")
                                if mid and mid not in message_ids:
                                    message_ids.append(mid)
                        page_token = h_data.get("nextPageToken")
                        if not page_token:
                            break
                    elif hist_resp.status_code == 401:
                        conn.status = "permission_required"
                        conn.scanner_enabled = False
                        conn.last_error = "Gmail access was revoked. Please reconnect Gmail."
                        db.commit()
                        return False, conn.last_error, 0
                    else:
                        # e.g., 404 expired historyId -> fall back to recent message listing
                        used_history = False
                        message_ids.clear()
                        break

            if not used_history:
                # Fallback / initial sync of recent inbox messages
                list_resp = client.get(
                    f"{GMAIL_API_BASE}/messages",
                    headers=headers,
                    params={"labelIds": "INBOX", "maxResults": 15},
                )
                if list_resp.status_code == 401:
                    conn.status = "permission_required"
                    conn.scanner_enabled = False
                    conn.last_error = "Gmail access was revoked. Please reconnect Gmail."
                    db.commit()
                    return False, conn.last_error, 0
                if list_resp.status_code != 200:
                    conn.last_error = f"Gmail sync error ({list_resp.status_code})"
                    db.commit()
                    return False, conn.last_error, 0

                for m in list_resp.json().get("messages", []) or []:
                    if m.get("id") and m["id"] not in message_ids:
                        message_ids.append(m["id"])

                prof_resp = client.get(f"{GMAIL_API_BASE}/profile", headers=headers)
                if prof_resp.status_code == 200 and prof_resp.json().get("historyId"):
                    latest_history_id = str(prof_resp.json()["historyId"])

            new_alerts = 0
            for mid in message_ids:
                # Skip already processed before fetching full payload
                already = (
                    db.query(ProcessedMessage.id)
                    .filter(ProcessedMessage.user_id == user_id, ProcessedMessage.gmail_message_id == mid)
                    .first()
                )
                if already:
                    continue
                msg_resp = client.get(
                    f"{GMAIL_API_BASE}/messages/{mid}",
                    headers=headers,
                    params={"format": "full"},
                )
                if msg_resp.status_code == 200:
                    alert = process_raw_gmail_message(
                        db,
                        user,
                        msg_resp.json(),
                        gmail_client=client,
                        headers=headers,
                    )
                    if alert:
                        new_alerts += 1

            _ensure_pubsub_watch(db, conn, client, headers)

            conn.history_id = latest_history_id
            conn.last_successful_scan_at = datetime.now(timezone.utc)
            conn.status = "active"
            conn.last_error = None
            db.commit()
            return True, "Gmail synchronization completed.", new_alerts
    except Exception as exc:
        conn.last_error = f"Sync error: {str(exc)}"
        db.commit()
        log_integration_event(db, "gmail_sync", "error", f"Sync failed for user_id={user_id}: {str(exc)}")
        return False, conn.last_error, 0
