import json
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.models import (
    CommunityReport,
    GmailConnection,
    GuardianConnection,
    Notification,
    ProcessedMessage,
    ScanResultAlert,
    StudentProfile,
    User,
)
from app.schemas import (
    CommunityReportRequest,
    CommunityReportResponse,
    DashboardSummaryResponse,
    InternshipOpportunityResponse,
    OfferLetterVerifyResponse,
    RecruitmentJourneyResponse,
    RecruitmentStageItem,
    ScanAlertResponse,
    StudentOverviewSummary,
)
from app.services.ai_analyzer import analyze_recruitment_email, extract_opportunity_details
from app.services.company_verifier import FREE_WEBMAIL_DOMAINS, extract_claimed_company, extract_domain
from app.services.gmail_service import compute_scanner_status, extract_pdf_text

router = APIRouter(prefix="/api", tags=["Dashboard & Alerts"])

MAX_OFFER_PDF_BYTES = 5 * 1024 * 1024
STAGE_ORDER = {"application": 1, "interview": 2, "selection": 3, "offer": 4, "verification": 5}


def _classify_recruitment_stage(a: ScanResultAlert) -> str:
    text = f"{a.subject or ''}".lower()
    if any(k in text for k in ("offer letter", "joining letter", "appointment letter", "offer")):
        if a.risk_category in ("High Risk", "Suspicious", "Needs Verification"):
            return "verification"
        return "offer"
    if any(k in text for k in ("selected", "shortlisted", "selection", "congratulations")):
        return "selection"
    if any(k in text for k in ("interview", "assessment", "coding round", "technical round")):
        return "interview"
    if any(k in text for k in ("application", "applied", "registration confirmed")):
        return "application"
    return "verification" if a.risk_category in ("High Risk", "Suspicious", "Needs Verification") else "offer"


def _build_recruitment_journeys(alerts: List[ScanResultAlert]) -> List[RecruitmentJourneyResponse]:
    if not alerts:
        return []

    grouped: dict = {}
    ordered = sorted(alerts, key=lambda x: x.detected_at)
    for a in ordered:
        comp = (a.claimed_company or "").strip()
        if comp and comp.lower() not in {"unspecified", "unknown", "unknown organization"}:
            key = f"comp:{comp.lower()}"
            label = comp
        elif a.thread_id:
            key = f"thread:{a.thread_id}"
            label = comp or a.sender_name or a.sender_email or "Recruitment Process"
        else:
            key = f"alert:{a.id}"
            label = comp or a.sender_name or a.sender_email or "Recruitment Process"

        if key not in grouped:
            grouped[key] = {"company": label, "alerts": []}
        grouped[key]["alerts"].append(a)

    journeys: List[RecruitmentJourneyResponse] = []
    for key, grp in grouped.items():
        grp_alerts: List[ScanResultAlert] = grp["alerts"]
        stages: List[RecruitmentStageItem] = []
        domains_seen: List[str] = []
        corporate_seen = False
        switched_to_personal = False
        fee_after_selection = False
        reached_selection_or_offer = False

        for a in grp_alerts:
            stage = _classify_recruitment_stage(a)
            if stage in ("selection", "offer", "verification"):
                reached_selection_or_offer = True

            dom = extract_domain(a.sender_email or "")
            if dom:
                domains_seen.append(dom)
                if dom in FREE_WEBMAIL_DOMAINS and corporate_seen:
                    switched_to_personal = True
                elif dom not in FREE_WEBMAIL_DOMAINS:
                    corporate_seen = True

            sig = {}
            if a.signal_details_json:
                try:
                    sig = json.loads(a.signal_details_json)
                except Exception:
                    sig = {}
            if reached_selection_or_offer and (sig.get("fee_request_detected") or sig.get("payment_channel_detected")):
                fee_after_selection = True

            stages.append(
                RecruitmentStageItem(
                    stage=stage,
                    alert_id=a.id,
                    subject=a.subject or "(No Subject)",
                    sender_email=a.sender_email,
                    risk_category=a.risk_category,
                    risk_score=a.risk_score,
                    detected_at=a.detected_at,
                )
            )

        anomalies_en: List[str] = []
        anomalies_te: List[str] = []
        if switched_to_personal:
            anomalies_en.append("Sender switched from a corporate email domain to a personal webmail account across messages.")
            anomalies_te.append("సందేశాల మధ్యలో అధికారిక కంపెనీ డొమైన్ నుండి వ్యక్తిగత ఇమెయిల్ ఖాతాకు మారడం గుర్తించబడింది.")
        if fee_after_selection:
            anomalies_en.append("Payment or fee demand detected during or after selection/offer stage.")
            anomalies_te.append("ఎంపిక లేదా ఆఫర్ దశ తర్వాత డబ్బు/ఫీజు అభ్యర్థన గుర్తించబడింది.")
        distinct_domains = {d for d in domains_seen if d}
        if len(distinct_domains) > 1 and not switched_to_personal:
            anomalies_en.append(f"Multiple sender domains observed in this process: {', '.join(sorted(distinct_domains))}.")
            anomalies_te.append(f"ఈ ప్రక్రియలో వేర్వేరు పంపినవారి డొమైన్లు కనిపించాయి: {', '.join(sorted(distinct_domains))}.")

        current_stage = max(stages, key=lambda s: STAGE_ORDER.get(s.stage, 0)).stage
        journeys.append(
            RecruitmentJourneyResponse(
                journey_key=key,
                company=grp["company"],
                current_stage=current_stage,
                stages=stages,
                anomalies_en=anomalies_en,
                anomalies_te=anomalies_te,
            )
        )

    # Newest activity first
    journeys.sort(key=lambda j: j.stages[-1].detected_at, reverse=True)
    return journeys[:10]


def _gmail_web_url(gmail_message_id: str) -> str:
    return f"https://mail.google.com/mail/u/0/#all/{gmail_message_id}"


def _parse_opportunity_details(a: ScanResultAlert) -> dict:
    if a.opportunity_details_json:
        try:
            data = json.loads(a.opportunity_details_json)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return extract_opportunity_details(
        subject=a.subject or "",
        body="",
        claimed_company=a.claimed_company or "",
        links=[],
    )


def _opportunity_from_alert(a: ScanResultAlert) -> InternshipOpportunityResponse:
    opp = _parse_opportunity_details(a)
    return InternshipOpportunityResponse(
        alert_id=a.id,
        gmail_message_id=a.gmail_message_id,
        gmail_web_url=_gmail_web_url(a.gmail_message_id),
        company=opp.get("company") or a.claimed_company or a.sender_name or "Unspecified",
        role=opp.get("role") or a.subject or "Recruitment Opportunity",
        eligibility=opp.get("eligibility"),
        stipend=opp.get("stipend"),
        location=opp.get("location"),
        application_link=opp.get("application_link"),
        subject=a.subject,
        sender_name=a.sender_name,
        sender_email=a.sender_email,
        risk_category=a.risk_category,
        risk_score=a.risk_score,
        company_verification_status=a.company_verification_status,
        reasons_en=json.loads(a.reasons_en or "[]"),
        reasons_te=json.loads(a.reasons_te or "[]"),
        recommended_action_en=a.recommended_action_en,
        recommended_action_te=a.recommended_action_te,
        detected_at=a.detected_at,
    )


def _serialize_alert(a: ScanResultAlert) -> ScanAlertResponse:
    return ScanAlertResponse(
        id=a.id,
        gmail_message_id=a.gmail_message_id,
        sender_name=a.sender_name,
        sender_email=a.sender_email,
        subject=a.subject,
        claimed_company=a.claimed_company,
        risk_category=a.risk_category,
        risk_score=a.risk_score,
        reasons_en=json.loads(a.reasons_en or "[]"),
        reasons_te=json.loads(a.reasons_te or "[]"),
        recommended_action_en=a.recommended_action_en,
        recommended_action_te=a.recommended_action_te,
        explanation_en=a.explanation_en,
        explanation_te=a.explanation_te,
        analysis_mode=a.analysis_mode,
        company_verification_status=a.company_verification_status,
        company_verification_details_en=json.loads(a.company_verification_details_en or "[]"),
        company_verification_details_te=json.loads(a.company_verification_details_te or "[]"),
        signal_details=json.loads(a.signal_details_json or "{}"),
        opportunity_details=_parse_opportunity_details(a),
        gmail_web_url=_gmail_web_url(a.gmail_message_id),
        is_dismissed=a.is_dismissed,
        guardian_notified=a.guardian_notified,
        detected_at=a.detected_at,
    )


@router.get("/dashboard", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == current_user.id).first()
    scanner_status = compute_scanner_status(conn)
    connected = bool(conn and (conn.encrypted_access_token or conn.encrypted_refresh_token) and scanner_status != "not_connected")

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    student_overview = (
        StudentOverviewSummary(
            college_name=profile.college_name,
            university_name=profile.university_name,
            department=profile.department,
            course=profile.course,
            year_of_study=profile.year_of_study,
            skills=profile.skills or "",
            interests=profile.interests or "",
            resume_filename=profile.resume_filename,
        )
        if profile
        else None
    )

    all_alerts = (
        db.query(ScanResultAlert)
        .filter(ScanResultAlert.user_id == current_user.id)
        .order_by(ScanResultAlert.detected_at.desc())
        .all()
    )
    active_alerts = sorted(
        [a for a in all_alerts if not a.is_dismissed],
        key=lambda a: (a.risk_score, a.detected_at),
        reverse=True,
    )

    if active_alerts:
        top = active_alerts[0]
        risk_overview_score = top.risk_score
        risk_overview_level = top.risk_category
    else:
        risk_overview_score = 0
        risk_overview_level = "Clear"

    high_risk_alert = next((a for a in active_alerts if a.risk_category == "High Risk"), None)

    high_risk_count = sum(1 for a in all_alerts if a.risk_category == "High Risk")
    suspicious_count = sum(1 for a in all_alerts if a.risk_category in ("Suspicious", "Needs Verification"))
    low_risk_count = sum(1 for a in all_alerts if a.risk_category == "No Major Red Flags Found")

    relevant_processed = (
        db.query(ProcessedMessage)
        .filter(ProcessedMessage.user_id == current_user.id, ProcessedMessage.is_relevant.is_(True))
        .count()
    )
    total_recruitment_emails = max(relevant_processed, len(all_alerts))

    unread_notifs = (
        db.query(Notification)
        .filter(
            Notification.user_id == current_user.id,
            Notification.is_cleared.is_(False),
            Notification.is_read.is_(False),
        )
        .all()
    )
    unread_notifications_count = len(unread_notifs)
    high_risk_unread_count = sum(1 for n in unread_notifs if n.risk_level == "HIGH_RISK")

    guardian = (
        db.query(GuardianConnection)
        .filter(
            GuardianConnection.user_id == current_user.id,
            GuardianConnection.status != "Disconnected",
        )
        .order_by(GuardianConnection.id.desc())
        .first()
    )

    return DashboardSummaryResponse(
        student_full_name=current_user.full_name,
        student_overview=student_overview,
        scanner_status=scanner_status,
        scanner_connected=connected,
        scanner_enabled=bool(conn and conn.scanner_enabled),
        gmail_address=conn.gmail_address if conn else None,
        last_successful_scan_at=conn.last_successful_scan_at if conn else None,
        risk_overview_score=risk_overview_score,
        risk_overview_level=risk_overview_level,
        total_recruitment_emails=total_recruitment_emails,
        high_risk_count=high_risk_count,
        suspicious_count=suspicious_count,
        low_risk_count=low_risk_count,
        unread_notifications_count=unread_notifications_count,
        high_risk_unread_count=high_risk_unread_count,
        guardian_status=guardian.status if guardian else "Not Added",
        guardian_name=guardian.guardian_name if guardian else None,
        active_high_risk_alert=_serialize_alert(high_risk_alert) if high_risk_alert else None,
        recent_alerts=[_serialize_alert(a) for a in all_alerts[:5]],
        recent_opportunities=[_opportunity_from_alert(a) for a in all_alerts[:5]],
        recruitment_journeys=_build_recruitment_journeys(all_alerts)[:3],
    )


@router.get("/offers/journeys", response_model=List[RecruitmentJourneyResponse])
def list_recruitment_journeys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alerts = (
        db.query(ScanResultAlert)
        .filter(ScanResultAlert.user_id == current_user.id)
        .order_by(ScanResultAlert.detected_at.desc())
        .limit(100)
        .all()
    )
    return _build_recruitment_journeys(alerts)


@router.post("/offers/verify-pdf", response_model=OfferLetterVerifyResponse)
async def verify_offer_letter_pdf(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF offer letter files (.pdf) are supported.")

    raw = await file.read()
    if not raw or len(raw) > MAX_OFFER_PDF_BYTES:
        raise HTTPException(status_code=400, detail="PDF file must be non-empty and under 5 MB.")
    if not raw.lstrip().startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Uploaded file does not have a valid PDF header.")

    safe_filename = "".join(ch for ch in filename if ch.isalnum() or ch in "._- ")[:120] or "offer_letter.pdf"
    pdf_text = extract_pdf_text(raw).strip()

    disclaimer_en = (
        "Indicative automated check only: a low-risk result does NOT guarantee offer authenticity. "
        "Always confirm through the employer's official careers website or your college placement cell."
    )
    disclaimer_te = (
        "ఇది సూచిక ఆటోమేటిక్ తనిఖీ మాత్రమే: తక్కువ ప్రమాదం అని రావడం వల్ల ఆఫర్ ఖచ్చితంగా అసలైనదని హామీ కాదు. "
        "ఎల్లప్పుడూ కంపెనీ అధికారిక కెరీర్స్ వెబ్‌సైట్ లేదా మీ కళాశాల ప్లేస్‌మెంట్ సెల్ ద్వారా ధృవీకరించుకోండి."
    )

    if len(pdf_text) < 20:
        return OfferLetterVerifyResponse(
            filename=safe_filename,
            extracted_char_count=len(pdf_text),
            has_readable_text=False,
            verdict_category="SUSPICIOUS – VERIFY BEFORE PROCEEDING",
            risk_score=45,
            company="Unspecified",
            role="Unspecified",
            company_verification_status="Information Unavailable",
            company_verification_details_en=["Could not extract readable text from this PDF (it may be scanned/image-only)."],
            company_verification_details_te=["ఈ PDF నుండి చదవగలిగే టెక్స్ట్ సేకరించలేకపోయాము (ఇది స్కాన్ చేసిన ఇమేజ్ PDF కావచ్చు)."],
            reasons_en=["No readable text could be extracted for automated verification; manual official verification is required."],
            reasons_te=["ఆటోమేటిక్ తనిఖీకి సరిపడా టెక్స్ట్ PDF లో లేదు; అధికారిక పోర్టల్‌లో స్వయంగా ధృవీకరించండి."],
            recommended_action_en="Verify the offer letter directly with the company's official HR portal or placement cell before acting.",
            recommended_action_te="ముందుకు వెళ్లే ముందు కంపెనీ అధికారిక HR పోర్టల్ లేదా ప్లేస్‌మెంట్ సెల్‌లో ఈ ఆఫర్ లెటర్‌ను ధృవీకరించండి.",
            disclaimer_en=disclaimer_en,
            disclaimer_te=disclaimer_te,
        )

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", pdf_text)
    recruiter_email = email_match.group(0).lower() if email_match else ""
    inferred_company = extract_claimed_company("Offer Letter", "", pdf_text) or "Unspecified"

    analysis = analyze_recruitment_email(
        subject=f"PDF Offer Letter: {inferred_company}",
        sender_name=inferred_company if inferred_company != "Unspecified" else "",
        sender_email=recruiter_email,
        body=pdf_text,
        perform_network_checks=True,
        attachment_names=[safe_filename],
        attachment_text="",
    )

    links = re.findall(r"https?://[^\s<>'\"()]+", pdf_text)
    opp = extract_opportunity_details(
        subject=f"Offer Letter - {inferred_company}",
        body=pdf_text,
        claimed_company=analysis.company_verification.claimed_company or inferred_company,
        links=links,
    )

    # Cross-check with current user's own previously scanned Gmail alerts (strictly scoped to current_user.id)
    cross_en: List[str] = []
    cross_te: List[str] = []
    comp_name = (analysis.company_verification.claimed_company or inferred_company).strip()
    if comp_name and comp_name != "Unspecified":
        matching_alerts = (
            db.query(ScanResultAlert)
            .filter(ScanResultAlert.user_id == current_user.id)
            .order_by(ScanResultAlert.detected_at.desc())
            .limit(40)
            .all()
        )
        comp_hits = [
            a for a in matching_alerts
            if a.claimed_company and comp_name.lower() in a.claimed_company.lower()
        ]
        if comp_hits:
            max_hist = max(a.risk_score for a in comp_hits)
            cross_en.append(
                f"Matched {len(comp_hits)} previously scanned email(s) mentioning '{comp_name}' (highest prior risk score: {max_hist}/100)."
            )
            cross_te.append(
                f"'{comp_name}' పేరుతో మీ ఇన్‌బాక్స్‌లో ఇప్పటికే స్కాన్ అయిన {len(comp_hits)} ఇమెయిల్‌లు ఉన్నాయి (గరిష్ట రిస్క్ స్కోరు: {max_hist}/100)."
            )

    if analysis.risk_score >= 70:
        verdict = "HIGH RISK"
    elif analysis.risk_score >= 20:
        verdict = "SUSPICIOUS – VERIFY BEFORE PROCEEDING"
    else:
        verdict = "NO MAJOR RED FLAGS FOUND"

    return OfferLetterVerifyResponse(
        filename=safe_filename,
        extracted_char_count=len(pdf_text),
        has_readable_text=True,
        verdict_category=verdict,
        risk_score=analysis.risk_score,
        company=comp_name,
        role=opp.get("role") or "Offer Letter Role",
        stipend=opp.get("stipend"),
        eligibility=opp.get("eligibility"),
        location=opp.get("location"),
        recruiter_email=recruiter_email or None,
        company_verification_status=analysis.company_verification.status,
        company_verification_details_en=analysis.company_verification.details_en,
        company_verification_details_te=analysis.company_verification.details_te,
        reasons_en=analysis.reasons_en,
        reasons_te=analysis.reasons_te,
        cross_check_notes_en=cross_en,
        cross_check_notes_te=cross_te,
        recommended_action_en=analysis.recommended_action_en,
        recommended_action_te=analysis.recommended_action_te,
        disclaimer_en=disclaimer_en,
        disclaimer_te=disclaimer_te,
    )


@router.get("/offers", response_model=List[InternshipOpportunityResponse])
def list_internship_opportunities(
    risk_category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alerts = (
        db.query(ScanResultAlert)
        .filter(ScanResultAlert.user_id == current_user.id)
        .order_by(ScanResultAlert.detected_at.desc())
        .limit(100)
        .all()
    )
    opportunities = [_opportunity_from_alert(a) for a in alerts]
    if risk_category and risk_category.lower() != "all":
        opportunities = [o for o in opportunities if o.risk_category.lower() == risk_category.strip().lower()]
    if search and search.strip():
        q = search.strip().lower()
        opportunities = [
            o
            for o in opportunities
            if q in (o.role or "").lower()
            or q in (o.company or "").lower()
            or q in (o.subject or "").lower()
            or q in (o.location or "").lower()
        ]
    return opportunities


@router.get("/alerts", response_model=List[ScanAlertResponse])
def list_alerts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alerts = (
        db.query(ScanResultAlert)
        .filter(ScanResultAlert.user_id == current_user.id)
        .order_by(ScanResultAlert.detected_at.desc())
        .limit(50)
        .all()
    )
    return [_serialize_alert(a) for a in alerts]


@router.get("/alerts/{alert_id}", response_model=ScanAlertResponse)
def get_alert_detail(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = (
        db.query(ScanResultAlert)
        .filter(ScanResultAlert.id == alert_id, ScanResultAlert.user_id == current_user.id)
        .first()
    )
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    return _serialize_alert(alert)


@router.post("/alerts/{alert_id}/dismiss")
def dismiss_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = (
        db.query(ScanResultAlert)
        .filter(ScanResultAlert.id == alert_id, ScanResultAlert.user_id == current_user.id)
        .first()
    )
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    alert.is_dismissed = True
    db.commit()
    return {"dismissed": True}


@router.post("/reports", response_model=CommunityReportResponse, status_code=201)
def create_community_report(
    payload: CommunityReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.alert_id:
        alert = (
            db.query(ScanResultAlert)
            .filter(ScanResultAlert.id == payload.alert_id, ScanResultAlert.user_id == current_user.id)
            .first()
        )
        if not alert:
            raise HTTPException(status_code=404, detail="Referenced alert not found.")

    report = CommunityReport(
        reporter_user_id=current_user.id,
        alert_id=payload.alert_id,
        reported_domain=(payload.reported_domain or "").strip() or None,
        reported_company=(payload.reported_company or "").strip() or None,
        scam_type=payload.scam_type.strip(),
        description=payload.description.strip(),
        moderation_status="pending",
    )
    db.add(report)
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
