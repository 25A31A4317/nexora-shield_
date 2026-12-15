import json
import logging
from typing import Optional

from pywebpush import WebPushException, webpush
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.models import Notification, PushSubscription, ScanResultAlert

logger = logging.getLogger("nexora.push")


def build_push_payload(alert: ScanResultAlert, notification: Notification) -> dict:
    is_high = notification.risk_level == "HIGH_RISK"
    title = (
        f"\U0001f534 NEXORA: LIKELY FAKE / UNSAFE ({alert.risk_score}/100)"
        if is_high
        else f"\U0001f7e0 NEXORA: SUSPICIOUS — VERIFY ({alert.risk_score}/100)"
    )
    verdict_line = "High-Risk scam indicators detected." if is_high else "Suspicious signs found — verify before replying."
    subject_preview = (alert.subject or "Recruitment Email")[:70]
    body = f"{subject_preview}\n{verdict_line} Click for full analysis."
    icon_path = "/icons/nexora-risk-red.png" if is_high else "/icons/nexora-risk-orange.png"
    return {
        "title": title,
        "body": body,
        "icon": icon_path,
        "risk_level": notification.risk_level,
        "warning_color": notification.warning_color,
        "risk_score": alert.risk_score,
        "alert_id": alert.id,
        "url": f"/alerts/{alert.id}",
        "tag": f"nexora-alert-{alert.id}",
    }


def send_web_push_for_alert(
    db: Session,
    user_id: int,
    alert: ScanResultAlert,
    notification: Notification,
) -> int:
    """
    Send real VAPID Web Push notifications to all active browser/device subscriptions
    belonging ONLY to `user_id` for HIGH_RISK and SUSPICIOUS emails.
    Never sends push notifications for LOW_RISK emails or duplicates.
    """
    settings = get_settings()
    if not settings.web_push_configured:
        return 0

    if notification.push_notified:
        return 0

    # Risk-based filter: HIGH RISK (RED) and SUSPICIOUS (ORANGE) trigger push; LOW RISK stays in-app only
    if notification.risk_level not in ("HIGH_RISK", "SUSPICIOUS"):
        return 0

    subscriptions = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == user_id, PushSubscription.is_active.is_(True))
        .all()
    )
    if not subscriptions:
        return 0

    payload_str = json.dumps(build_push_payload(alert, notification), ensure_ascii=False)
    sent_count = 0
    expired_ids = []

    for sub in subscriptions:
        sub_info = {
            "endpoint": sub.endpoint,
            "keys": {
                "p256dh": sub.p256dh,
                "auth": sub.auth,
            },
        }
        try:
            webpush(
                subscription_info=sub_info,
                data=payload_str,
                vapid_private_key=settings.VAPID_PRIVATE_KEY.strip(),
                vapid_claims={"sub": settings.VAPID_SUBJECT.strip() or "mailto:security@nexora.local"},
                ttl=3600,
            )
            sent_count += 1
        except WebPushException as exc:
            status_code: Optional[int] = getattr(exc.response, "status_code", None) if exc.response is not None else None
            if status_code in (404, 410):
                expired_ids.append(sub.id)
            else:
                logger.warning("Web push delivery warning for user_id=%s sub_id=%s: %s", user_id, sub.id, str(exc))
        except Exception as exc:
            logger.warning("Unexpected web push error for user_id=%s sub_id=%s: %s", user_id, sub.id, str(exc))

    if expired_ids:
        db.query(PushSubscription).filter(PushSubscription.id.in_(expired_ids)).delete(synchronize_session=False)

    notification.push_notified = True
    db.commit()
    return sent_count
