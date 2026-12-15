from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models.models import Notification, PushSubscription, User
from app.schemas import (
    NotificationItemResponse,
    NotificationListResponse,
    PushConfigResponse,
    PushStatusResponse,
    PushSubscriptionRequest,
    PushUnsubscribeRequest,
)
from app.services.security import hash_token

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


def _serialize_notification(n: Notification) -> NotificationItemResponse:
    return NotificationItemResponse(
        id=n.id,
        alert_id=n.alert_id,
        gmail_message_id=n.gmail_message_id,
        sender_name=n.sender_name,
        sender_email=n.sender_email,
        subject=n.subject,
        risk_level=n.risk_level,
        warning_color=n.warning_color,
        risk_score=n.risk_score,
        is_read=n.is_read,
        created_at=n.created_at,
    )


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.is_cleared.is_(False))
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(50)
        .all()
    )
    unread_count = sum(1 for r in rows if not r.is_read)
    high_risk_unread_count = sum(1 for r in rows if not r.is_read and r.risk_level == "HIGH_RISK")
    return NotificationListResponse(
        unread_count=unread_count,
        high_risk_unread_count=high_risk_unread_count,
        items=[_serialize_notification(r) for r in rows],
    )


@router.post("/{notification_id}/read", response_model=NotificationItemResponse)
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
            Notification.is_cleared.is_(False),
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found.")
    row.is_read = True
    db.commit()
    db.refresh(row)
    return _serialize_notification(row)


@router.post("/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_cleared.is_(False),
        Notification.is_read.is_(False),
    ).update({"is_read": True})
    db.commit()
    return {"marked_all_read": True}


@router.delete("/{notification_id}")
def clear_notification(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
            Notification.is_cleared.is_(False),
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found.")
    row.is_cleared = True
    row.is_read = True
    db.commit()
    return {"cleared": True}


@router.delete("")
def clear_all_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_cleared.is_(False),
    ).update({"is_cleared": True, "is_read": True})
    db.commit()
    return {"cleared_all": True}


@router.get("/push/config", response_model=PushConfigResponse)
def get_push_config(_current_user: User = Depends(get_current_user)):
    settings = get_settings()
    return PushConfigResponse(
        configured=settings.web_push_configured,
        vapid_public_key=settings.VAPID_PUBLIC_KEY.strip() if settings.web_push_configured else None,
    )


@router.get("/push/status", response_model=PushStatusResponse)
def get_push_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    count = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == current_user.id, PushSubscription.is_active.is_(True))
        .count()
    )
    return PushStatusResponse(
        configured=settings.web_push_configured,
        subscribed=count > 0,
        active_devices_count=count,
    )


@router.post("/push/subscribe", response_model=PushStatusResponse)
def subscribe_push(
    payload: PushSubscriptionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.web_push_configured:
        raise HTTPException(
            status_code=503,
            detail="Web Push VAPID keys are not configured on this server.",
        )

    endpoint = payload.endpoint.strip()
    if not endpoint.startswith("https://"):
        raise HTTPException(status_code=400, detail="Push subscription endpoint must use HTTPS.")

    ep_hash = hash_token(endpoint)
    user_agent = (request.headers.get("user-agent") or "")[:300]

    existing = db.query(PushSubscription).filter(PushSubscription.endpoint_hash == ep_hash).first()
    if existing:
        # Re-bind this browser endpoint exclusively to the currently authenticated user
        existing.user_id = current_user.id
        existing.endpoint = endpoint
        existing.p256dh = payload.keys.p256dh.strip()
        existing.auth = payload.keys.auth.strip()
        existing.user_agent = user_agent or existing.user_agent
        existing.is_active = True
    else:
        db.add(
            PushSubscription(
                user_id=current_user.id,
                endpoint=endpoint,
                endpoint_hash=ep_hash,
                p256dh=payload.keys.p256dh.strip(),
                auth=payload.keys.auth.strip(),
                user_agent=user_agent or None,
                is_active=True,
            )
        )
    db.commit()

    count = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == current_user.id, PushSubscription.is_active.is_(True))
        .count()
    )
    return PushStatusResponse(configured=True, subscribed=count > 0, active_devices_count=count)


@router.post("/push/unsubscribe", response_model=PushStatusResponse)
def unsubscribe_push(
    payload: PushUnsubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    query = db.query(PushSubscription).filter(PushSubscription.user_id == current_user.id)
    if payload.endpoint:
        ep_hash = hash_token(payload.endpoint.strip())
        query = query.filter(PushSubscription.endpoint_hash == ep_hash)
    query.delete(synchronize_session=False)
    db.commit()

    count = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == current_user.id, PushSubscription.is_active.is_(True))
        .count()
    )
    return PushStatusResponse(
        configured=settings.web_push_configured,
        subscribed=count > 0,
        active_devices_count=count,
    )
