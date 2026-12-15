from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import require_admin
from app.models.models import (
    CommunityReport,
    GmailConnection,
    IntegrationEventLog,
    ScanResultAlert,
    User,
)
from app.schemas import AdminOverviewResponse, CommunityReportResponse, ModerationUpdateRequest

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/overview", response_model=AdminOverviewResponse)
def get_admin_overview(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    settings = get_settings()

    student_count = db.query(User).filter(User.role == "student").count()
    completed_profiles = db.query(User).filter(User.role == "student", User.profile_completed.is_(True)).count()
    connected_scanners = db.query(GmailConnection).filter(GmailConnection.status == "active").count()

    category_rows = (
        db.query(ScanResultAlert.risk_category, func.count(ScanResultAlert.id))
        .group_by(ScanResultAlert.risk_category)
        .all()
    )
    risk_stats = {cat: count for cat, count in category_rows}

    logs = (
        db.query(IntegrationEventLog)
        .order_by(IntegrationEventLog.created_at.desc())
        .limit(25)
        .all()
    )
    reports = (
        db.query(CommunityReport)
        .order_by(CommunityReport.created_at.desc())
        .limit(50)
        .all()
    )

    return AdminOverviewResponse(
        registered_students_count=student_count,
        completed_profiles_count=completed_profiles,
        connected_scanners_count=connected_scanners,
        system_health="healthy",
        risk_statistics=risk_stats,
        integration_status={
            "google_oauth_configured": settings.google_oauth_configured,
            "pubsub_configured": settings.pubsub_configured,
            "smtp_configured": settings.smtp_configured,
            "ai_llm_configured": settings.ai_llm_configured,
        },
        recent_integration_logs=[
            {
                "id": entry.id,
                "service": entry.service,
                "level": entry.level,
                "message": entry.message,
                "created_at": entry.created_at.isoformat(),
            }
            for entry in logs
        ],
        community_reports=[
            CommunityReportResponse(
                id=r.id,
                reported_domain=r.reported_domain,
                reported_company=r.reported_company,
                scam_type=r.scam_type,
                description=r.description,
                moderation_status=r.moderation_status,
                admin_notes=r.admin_notes,
                created_at=r.created_at,
            )
            for r in reports
        ],
    )


@router.patch("/reports/{report_id}", response_model=CommunityReportResponse)
def moderate_community_report(
    report_id: int,
    payload: ModerationUpdateRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    report = db.query(CommunityReport).filter(CommunityReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Community report not found.")

    report.moderation_status = payload.moderation_status
    report.admin_notes = (payload.admin_notes or "").strip() or None
    db.commit()
    db.refresh(report)

    return CommunityReportResponse(
        id=report.id,
        reported_domain=report.reported_domain,
        reported_company=report.reported_company,
        scam_type=report.scam_type,
        description=report.description,
        moderation_status=report.moderation_status,
        admin_notes=report.admin_notes,
        created_at=report.created_at,
    )
