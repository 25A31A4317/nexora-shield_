import json
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.models import (
    AssistantMessage,
    GmailConnection,
    GuardianConnection,
    Notification,
    ScanResultAlert,
    StudentProfile,
    User,
)
from app.services.gmail_service import compute_scanner_status


def build_student_context(db: Session, user: User) -> Dict[str, Any]:
    """
    Assemble strictly authenticated, user-scoped student context for Nexora AI Assistant.
    Never includes OAuth tokens, passwords, or any other student's records.
    """
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == user.id).first()
    conn = db.query(GmailConnection).filter(GmailConnection.user_id == user.id).first()
    scanner_status = compute_scanner_status(conn)
    connected = bool(
        conn and (conn.encrypted_access_token or conn.encrypted_refresh_token) and scanner_status != "not_connected"
    )

    alerts = (
        db.query(ScanResultAlert)
        .filter(ScanResultAlert.user_id == user.id)
        .order_by(ScanResultAlert.detected_at.desc())
        .limit(12)
        .all()
    )
    unread_notifs = (
        db.query(Notification)
        .filter(
            Notification.user_id == user.id,
            Notification.is_cleared.is_(False),
            Notification.is_read.is_(False),
        )
        .count()
    )
    guardian = (
        db.query(GuardianConnection)
        .filter(
            GuardianConnection.user_id == user.id,
            GuardianConnection.status != "Disconnected",
        )
        .order_by(GuardianConnection.id.desc())
        .first()
    )

    high_risk = [a for a in alerts if a.risk_category == "High Risk"]
    suspicious = [a for a in alerts if a.risk_category in ("Suspicious", "Needs Verification")]
    low_risk = [a for a in alerts if a.risk_category == "No Major Red Flags Found"]

    serialized_alerts = []
    for a in alerts[:6]:
        serialized_alerts.append(
            {
                "id": a.id,
                "subject": a.subject or "(No Subject)",
                "sender_name": a.sender_name or "",
                "sender_email": a.sender_email or "",
                "claimed_company": a.claimed_company or "Unspecified",
                "risk_category": a.risk_category,
                "risk_score": a.risk_score,
                "company_verification_status": a.company_verification_status,
                "reasons_en": json.loads(a.reasons_en or "[]"),
                "reasons_te": json.loads(a.reasons_te or "[]"),
                "recommended_action_en": a.recommended_action_en,
                "recommended_action_te": a.recommended_action_te,
                "detected_at": a.detected_at.isoformat() if a.detected_at else "",
            }
        )

    return {
        "student": {
            "full_name": user.full_name,
            "college_name": profile.college_name if profile else "",
            "university_name": profile.university_name if profile else "",
            "department": profile.department if profile else "",
            "course": profile.course if profile else "",
            "year_of_study": profile.year_of_study if profile else "",
            "skills": (profile.skills or "") if profile else "",
            "interests": (profile.interests or "") if profile else "",
            "resume_filename": profile.resume_filename if profile else None,
        },
        "scanner": {
            "status": scanner_status,
            "connected": connected,
            "gmail_address": conn.gmail_address if (conn and connected) else None,
            "scanner_enabled": bool(conn and conn.scanner_enabled),
            "last_successful_scan_at": (
                conn.last_successful_scan_at.isoformat() if (conn and conn.last_successful_scan_at) else None
            ),
        },
        "guardian": {
            "status": guardian.status if guardian else "Not Added",
            "guardian_name": guardian.guardian_name if guardian else None,
        },
        "stats": {
            "total_alerts": len(alerts),
            "high_risk": len(high_risk),
            "suspicious_or_verify": len(suspicious),
            "low_risk": len(low_risk),
            "unread_notifications": unread_notifs,
        },
        "recent_alerts": serialized_alerts,
    }


def _call_external_llm(
    message: str,
    history: List[AssistantMessage],
    context: Dict[str, Any],
    language: str,
) -> Optional[str]:
    settings = get_settings()
    if not settings.ai_llm_configured:
        return None

    lang_instruction = (
        "Respond strictly in clear, polite Telugu (తెలుగు) suitable for college students."
        if language == "te"
        else "Respond clearly, concisely, and helpfully in English for a college student."
    )
    system_prompt = (
        "You are NEXORA AI Assistant, a cybersecurity and student internship safety advisor inside the NEXORA platform. "
        f"{lang_instruction} "
        "Rules: "
        "1. Ground every statement about the student's account, Gmail status, alerts, risk scores, and companies ONLY in the verified JSON context below. "
        "2. Never invent email scan results, security alerts, or company verifications. Never declare any offer 100% genuine without official portal checks. "
        "3. Never expose or request OAuth tokens, passwords, or private credentials. "
        "4. Give practical scam-protection guidance for students.\n\n"
        f"VERIFIED_STUDENT_CONTEXT:\n{json.dumps(context, ensure_ascii=False)}"
    )

    chat_messages = [{"role": "system", "content": system_prompt}]
    for h in history[-8:]:
        chat_messages.append({"role": h.role, "content": h.content})
    chat_messages.append({"role": "user", "content": message})

    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                f"{settings.AI_API_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.AI_API_KEY}"},
                json={
                    "model": settings.AI_MODEL,
                    "messages": chat_messages,
                    "temperature": 0.3,
                },
            )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"].strip()
                if content:
                    return content
    except Exception:
        return None
    return None


def _rule_based_assistant_reply(message: str, context: Dict[str, Any], language: str) -> str:
    q = message.lower().strip()
    te = language == "te"
    student = context["student"]
    scanner = context["scanner"]
    guardian = context["guardian"]
    stats = context["stats"]
    alerts = context["recent_alerts"]

    # 1. User asking about their specific alerts, risk scores, or scanned emails
    if any(
        kw in q
        for kw in (
            "alert",
            "score",
            "scan",
            "my email",
            "latest",
            "high risk",
            "unsafe",
            "fake",
            "suspicious",
            "flagged",
            "offer",
            "ఇమెయిల్",
            "హెచ్చరిక",
            "స్కోరు",
            "నకిలీ",
        )
    ):
        if not alerts:
            if te:
                return (
                    f"మీ ఖాతాలో ప్రస్తుతం స్కాన్ చేసిన ఉద్యోగ/ఇంటర్న్‌షిప్ హెచ్చరికలు లేవు "
                    f"(Gmail స్థితి: {scanner['status']}).\n\n"
                    "Email & Internship Offers పేజీలో మీ Gmail కనెక్ట్ చేసి ఉంటే, కొత్త రిక్రూట్‌మెంట్ ఇమెయిల్‌లు వచ్చినప్పుడు NEXORA వాటంతట అవే విశ్లేషిస్తుంది. "
                    "నేను ఏ ఇమెయిల్‌నూ స్వయంగా ఊహించి ఫలితం చూపించను."
                )
            return (
                f"There are currently 0 scanned recruitment alerts saved for your account "
                f"(Gmail scanner status: {scanner['status']}).\n\n"
                "Once your authorized Gmail receives recruitment emails under Email & Internship Offers, NEXORA will automatically inspect them and show their real risk score (0–100) and warning reasons here."
            )

        top_alert = next((a for a in alerts if a["risk_category"] == "High Risk"), alerts[0])
        reasons = top_alert["reasons_te"] if te else top_alert["reasons_en"]
        action = top_alert["recommended_action_te"] if te else top_alert["recommended_action_en"]
        reasons_bullets = "\n".join(f"- {r}" for r in reasons[:4])

        if te:
            return (
                f"మీ ఖాతాలో మొత్తం {stats['total_alerts']} స్కాన్ ఫలితాలు ఉన్నాయి "
                f"(High Risk: {stats['high_risk']}, Suspicious/Verify: {stats['suspicious_or_verify']}, Low Risk: {stats['low_risk']}).\n\n"
                f"ప్రస్తుత ముఖ్య హెచ్చరిక:\n"
                f"- విషయం: {top_alert['subject']}\n"
                f"- కంపెనీ / పంపినవారు: {top_alert['claimed_company']} ({top_alert['sender_email'] or 'N/A'})\n"
                f"- ప్రమాద స్థితి: {top_alert['risk_category']} ({top_alert['risk_score']}/100)\n"
                f"- కంపెనీ ధృవీకరణ: {top_alert['company_verification_status']}\n\n"
                f"కారణాలు:\n{reasons_bullets}\n\n"
                f"సిఫార్సు చేసిన చర్య: {action}"
            )
        return (
            f"You currently have {stats['total_alerts']} scanned recruitment alert(s) "
            f"(High Risk: {stats['high_risk']}, Suspicious/Verify: {stats['suspicious_or_verify']}, Low Risk: {stats['low_risk']}).\n\n"
            f"Most relevant alert from your inbox:\n"
            f"- Subject: {top_alert['subject']}\n"
            f"- Sender / Claimed Company: {top_alert['claimed_company']} ({top_alert['sender_email'] or 'N/A'})\n"
            f"- Risk Level: {top_alert['risk_category']} ({top_alert['risk_score']}/100)\n"
            f"- Company Verification: {top_alert['company_verification_status']}\n\n"
            f"Detected Reasons:\n{reasons_bullets}\n\n"
            f"Recommended Next Action: {action}"
        )

    # 2. Dashboard, Gmail status, or Guardian status help
    if any(
        kw in q
        for kw in (
            "dashboard",
            "status",
            "gmail",
            "guardian",
            "protection",
            "profile",
            "notification",
            "డాష్",
            "గార్డియన్",
            "స్థితి",
        )
    ):
        gmail_text = scanner["gmail_address"] or ("కనెక్ట్ కాలేదు" if te else "Not connected")
        if te:
            return (
                f"{student['full_name']} గారి ప్రస్తుత NEXORA రక్షణ స్థితి:\n"
                f"- Gmail స్కానర్ స్థితి: {scanner['status']} ({gmail_text})\n"
                f"- గుర్తించిన మొత్తం హెచ్చరికలు: {stats['total_alerts']} (చదవని నోటిఫికేషన్లు: {stats['unread_notifications']})\n"
                f"- గార్డియన్ స్థితి: {guardian['status']}"
                + (f" ({guardian['guardian_name']})" if guardian["guardian_name"] else "")
                + "\n\nమీరు Dashboard లోని రిస్క్ చార్ట్ మరియు గార్డియన్ ప్యానెల్‌ను, లేదా Email & Internship Offers లోని స్కాన్ వివరాలను పరిశీలించవచ్చు."
            )
        return (
            f"Here is your live NEXORA protection overview, {student['full_name']}:\n"
            f"- Gmail Scanner: {scanner['status']} ({gmail_text})\n"
            f"- Recruitment Alerts Detected: {stats['total_alerts']} (Unread notifications: {stats['unread_notifications']})\n"
            f"- Guardian Protection: {guardian['status']}"
            + (f" ({guardian['guardian_name']})" if guardian["guardian_name"] else "")
            + "\n\nYou can pause/sync Gmail under Email & Internship Offers, update academic info under Student Details, or manage Guardian alerts directly from your Dashboard."
        )

    # 3. Explaining internship / recruitment terms (stipend, CTC, NDA, fee fraud, domain mismatch)
    if any(
        kw in q
        for kw in (
            "stipend",
            "ctc",
            "nda",
            "fee",
            "deposit",
            "registration",
            "upi",
            "otp",
            "domain",
            "verify",
            "genuine",
            "spot",
            "scam",
            "term",
            "స్టైపెండ్",
            "ఫీజు",
            "మోసం",
        )
    ):
        if te:
            return (
                "ఇంటర్న్‌షిప్ & ఉద్యోగ ఆఫర్లలో ముఖ్యమైన పదాలు మరియు జాగ్రత్తలు:\n"
                "1. రిజిస్ట్రేషన్ / ట్రైనింగ్ / సెక్యూరిటీ ఫీజు: నిజమైన కంపెనీలు ఇంటర్న్‌షిప్ లేదా ఉద్యోగం ఇవ్వడానికి ఎప్పుడూ ముందస్తు డబ్బు, UPI/QR చెల్లింపు లేదా డిపాజిట్ అడగవు.\n"
                "2. Stipend vs CTC: Stipend అంటే ఇంటర్న్‌షిప్ సమయంలో ప్రతి నెల వచ్చే భత్యం. CTC (Cost to Company) అంటే పూర్తిస్థాయి ఉద్యోగంలో మొత్తం వార్షిక ప్యాకేజీ (ఇందులో పన్నులు, PF కూడా ఉంటాయి).\n"
                "3. డొమైన్ తేడా (Domain Mismatch): ప్రముఖ కంపెనీ పేరుతో `@gmail.com` లేదా `@yahoo.com` నుండి ఆఫర్ వస్తే అది మోసం అయ్యే అవకాశం ఎక్కువ.\n"
                "4. OTP & బ్యాంకింగ్ వివరాలు: ఏ HR టీమ్ కూడా OTP, ATM PIN లేదా నెట్ బ్యాంకింగ్ పాస్‌వర్డ్ అడగదు.\n\n"
                "ధృవీకరణ చిట్కా: ఎల్లప్పుడూ కంపెనీ అధికారిక కెరీర్స్ వెబ్‌సైట్ లేదా మీ కళాశాల ప్లేస్‌మెంట్ సెల్ ద్వారా నిర్ధారించుకోండి."
            )
        return (
            "Key Internship Terms & Scam Red Flags Every Student Should Know:\n"
            "1. Registration / Training / Security Fees: Legitimate employers do NOT charge candidates money, laptop deposits, or UPI/QR fees to issue an offer letter.\n"
            "2. Stipend vs CTC: A Stipend is monthly support paid during an internship; CTC (Cost to Company) is an annual full-time package before deductions.\n"
            "3. Domain Mismatch: An offer claiming to be from a known company but arriving from `@gmail.com` or an unrelated domain is a major warning sign.\n"
            "4. OTP / Bank Credentials: Never share OTPs, UPI PINs, CVV, or bank passwords for 'verification'.\n\n"
            "Golden Rule: Even if an email looks clean, verify it directly on the company's official careers website or with your college placement cell."
        )

    # 4. General help / default grounded response (honestly notes external LLM key status when needed)
    settings = get_settings()
    if te:
        note = (
            ""
            if settings.ai_llm_configured
            else "\n\n(గమనిక: సాధారణ ఓపెన్-ఎండెడ్ సంభాషణల కోసం బాహ్య LLM `AI_API_KEY` `backend/.env` లో ఇంకా సెట్ చేయబడలేదు; ప్రస్తుతం NEXORA యొక్క అంతర్నిర్మిత భద్రతా సహాయక వ్యవస్థ మీ అసలు ఖాతా డేటా ఆధారంగా సమాధానం ఇస్తోంది.)"
        )
        return (
            f"నమస్కారం {student['full_name']}! నేను NEXORA AI Assistant.\n"
            "నేను మీకు ఈ విషయాల్లో సహాయం చేయగలను:\n"
            "• మీ స్కాన్ చేసిన ఇమెయిల్ హెచ్చరికలు మరియు 0–100 రిస్క్ స్కోర్ వివరించడం\n"
            "• నకిలీ ఇంటర్న్‌షిప్ ఫీజులు, లింక్‌లు మరియు డొమైన్ నకిలీలను గుర్తించడం\n"
            "• Stipend, CTC, Offer Letter వంటి పదాలను అర్థం చేసుకోవడం\n"
            "• మీ Gmail స్కానర్ మరియు గార్డియన్ రక్షణ స్థితిని తనిఖీ చేయడం\n\n"
            "ఉదాహరణకు: 'నా తాజా High Risk హెచ్చరికను వివరించు' లేదా 'నకిలీ ఇంటర్న్‌షిప్‌ను ఎలా గుర్తించాలి?' అని అడగండి."
            + note
        )

    note = (
        ""
        if settings.ai_llm_configured
        else "\n\n(Note: External conversational LLM `AI_API_KEY` is not configured in `backend/.env`, so I am running in NEXORA Grounded Assistant mode using your verified backend security data and recruitment safety rules.)"
    )
    return (
        f"Hello {student['full_name']}, I am Nexora AI Assistant.\n"
        "I can help you with:\n"
        "- Explaining any scanned internship or job email alert and its 0–100 risk score\n"
        "- Checking your live Gmail scanner, unread notifications, and Guardian protection status\n"
        "- Understanding recruitment terms (stipend, CTC, offer letters) and spotting fee/OTP/domain scams\n\n"
        "Try asking: \"Explain my latest email alert\", \"Check my dashboard protection status\", or \"How do I spot a fake internship fee?\""
        + note
    )


def generate_assistant_reply(
    db: Session,
    user: User,
    message: str,
    history: List[AssistantMessage],
    language: str,
) -> Tuple[str, str, bool]:
    """
    Generate an assistant response grounded in user's authorized backend context.
    Returns (reply_text, assistant_mode, llm_configured).
    """
    settings = get_settings()
    context = build_student_context(db, user)

    if settings.ai_llm_configured:
        llm_reply = _call_external_llm(message, history, context, language)
        if llm_reply:
            return llm_reply, "external_llm+grounded_context", True

    fallback_reply = _rule_based_assistant_reply(message, context, language)
    return fallback_reply, "grounded_nexora_assistant", settings.ai_llm_configured
