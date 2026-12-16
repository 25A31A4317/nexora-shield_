from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models.models import GuardianConnection, User
from app.schemas import GuardianAcceptRequest, GuardianInviteRequest, GuardianResponse
from app.services.email_service import send_guardian_invitation_email
from app.services.gmail_service import log_integration_event
from app.services.security import generate_secure_token, hash_token

router = APIRouter(prefix="/api/guardian", tags=["Guardian Protection"])


def _serialize_guardian(g: GuardianConnection) -> GuardianResponse:
    return GuardianResponse(
        id=g.id,
        guardian_name=g.guardian_name,
        guardian_email=g.guardian_email,
        relationship=g.relationship_label,
        student_consent=g.student_consent,
        status=g.status,
        delivery_status=g.delivery_status,
        delivery_error=g.delivery_error,
        token_expires_at=g.token_expires_at,
        accepted_at=g.accepted_at,
        created_at=g.created_at,
    )


def _refresh_expired_guardians(db: Session, user_id: int) -> None:
    now = datetime.now(timezone.utc)
    pending_list = (
        db.query(GuardianConnection)
        .filter(GuardianConnection.user_id == user_id, GuardianConnection.status == "Pending")
        .all()
    )
    changed = False
    for g in pending_list:
        exp = g.token_expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < now:
            g.status = "Expired"
            changed = True
    if changed:
        db.commit()


@router.get("", response_model=List[GuardianResponse])
def list_guardians(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _refresh_expired_guardians(db, current_user.id)
    rows = (
        db.query(GuardianConnection)
        .filter(GuardianConnection.user_id == current_user.id, GuardianConnection.status != "Disconnected")
        .order_by(GuardianConnection.created_at.desc())
        .all()
    )
    return [_serialize_guardian(g) for g in rows]


@router.post("/invite", response_model=GuardianResponse, status_code=status.HTTP_201_CREATED)
def invite_guardian(
    payload: GuardianInviteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.student_consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit student consent is required before inviting a guardian.",
        )

    settings = get_settings()
    if not settings.smtp_configured:
        log_integration_event(db, "smtp", "error", "Guardian invitation blocked: Email delivery is not configured.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Guardian invitation email could not be sent because email delivery is not configured on this server.",
        )

    target_email = payload.guardian_email.strip().lower()
    if target_email == current_user.email.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot invite your own account email as a guardian.",
        )

    _refresh_expired_guardians(db, current_user.id)
    duplicate = (
        db.query(GuardianConnection)
        .filter(
            GuardianConnection.user_id == current_user.id,
            GuardianConnection.guardian_email == target_email,
            GuardianConnection.status.in_(["Pending", "Accepted"]),
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This guardian email already has a {duplicate.status} connection. Use Resend or Disconnect instead.",
        )

    raw_token = generate_secure_token(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=72)
    accept_url = f"{settings.FRONTEND_URL.rstrip('/')}/guardian/accept?token={raw_token}"

    sent, err = send_guardian_invitation_email(
        guardian_email=target_email,
        guardian_name=payload.guardian_name.strip(),
        student_name=current_user.full_name,
        relationship=payload.relationship.strip(),
        accept_url=accept_url,
    )

    if not sent:
        log_integration_event(db, "smtp", "error", f"Guardian invite failed for user_id={current_user.id}: {err}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=err or "Failed to deliver guardian invitation email.",
        )

    connection = GuardianConnection(
        user_id=current_user.id,
        guardian_name=payload.guardian_name.strip(),
        guardian_email=target_email,
        relationship_label=payload.relationship.strip(),
        student_consent=True,
        status="Pending",
        invitation_token_hash=hash_token(raw_token),
        token_expires_at=expires_at,
        delivery_status="sent",
        delivery_error=None,
    )
    db.add(connection)
    db.commit()
    db.refresh(connection)
    return _serialize_guardian(connection)


@router.post("/accept")
def accept_guardian_invitation(payload: GuardianAcceptRequest, db: Session = Depends(get_db)):
    t_hash = hash_token(payload.token.strip())
    conn = (
        db.query(GuardianConnection)
        .filter(GuardianConnection.invitation_token_hash == t_hash)
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="Invalid guardian invitation token.")

    if conn.status == "Disconnected":
        raise HTTPException(status_code=400, detail="This guardian invitation was revoked by the student.")
    if conn.status == "Accepted":
        return {"status": "Accepted", "message": "Guardian invitation has already been accepted."}

    now = datetime.now(timezone.utc)
    exp = conn.token_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        conn.status = "Expired"
        db.commit()
        raise HTTPException(status_code=400, detail="This guardian invitation has expired.")

    conn.status = "Accepted"
    conn.accepted_at = now
    db.commit()

    student = db.query(User).filter(User.id == conn.user_id).first()
    return {
        "status": "Accepted",
        "guardian_name": conn.guardian_name,
        "student_name": student.full_name if student else "Student",
        "message": "Guardian protection connection accepted. You will receive only consented high-risk alert summaries.",
    }


@router.post("/{guardian_id}/resend", response_model=GuardianResponse)
def resend_guardian_invitation(
    guardian_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = (
        db.query(GuardianConnection)
        .filter(GuardianConnection.id == guardian_id, GuardianConnection.user_id == current_user.id)
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="Guardian connection not found.")

    if conn.status == "Accepted":
        raise HTTPException(status_code=400, detail="Guardian invitation has already been accepted.")
    if conn.status == "Disconnected":
        raise HTTPException(status_code=400, detail="Cannot resend a disconnected guardian invitation.")
    if conn.status not in {"Pending", "Expired"}:
        raise HTTPException(status_code=400, detail="Guardian invitation cannot be resent in its current state.")
    if not conn.student_consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit student consent is required before inviting a guardian.",
        )

    settings = get_settings()
    if not settings.smtp_configured:
        log_integration_event(db, "smtp", "error", "Guardian invitation resend blocked: SMTP is not configured.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Guardian invitation email could not be sent because SMTP email delivery is not configured on this server.",
        )

    raw_token = generate_secure_token(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=72)
    accept_url = f"{settings.FRONTEND_URL.rstrip('/')}/guardian/accept?token={raw_token}"

    sent, err = send_guardian_invitation_email(
        guardian_email=conn.guardian_email,
        guardian_name=conn.guardian_name,
        student_name=current_user.full_name,
        relationship=conn.relationship_label,
        accept_url=accept_url,
    )

    if not sent:
        log_integration_event(db, "smtp", "error", f"Guardian invite resend failed for user_id={current_user.id}: {err}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=err or "Failed to deliver guardian invitation email.",
        )

    conn.invitation_token_hash = hash_token(raw_token)
    conn.token_expires_at = expires_at
    conn.status = "Pending"
    conn.delivery_status = "sent"
    conn.delivery_error = None
    db.commit()
    db.refresh(conn)
    return _serialize_guardian(conn)


@router.post("/{guardian_id}/disconnect")
def disconnect_guardian(
    guardian_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = (
        db.query(GuardianConnection)
        .filter(GuardianConnection.id == guardian_id, GuardianConnection.user_id == current_user.id)
        .first()
    )
    if not conn:
        raise HTTPException(status_code=404, detail="Guardian connection not found.")

    conn.status = "Disconnected"
    db.commit()
    return {"disconnected": True, "message": "Guardian disconnected and access revoked."}
