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
from app.services.ai_analyzer import analyze_recruitment_email
from app.services.gmail_service import compute_scanner_status

ROMAN_TELUGU_MARKERS = {
    "naku",
    "naaku",
    "nenu",
    "nuvvu",
    "manam",
    "meeku",
    "mee",
    "mana",
    "ela",
    "enduku",
    "endhuku",
    "emati",
    "emiti",
    "entha",
    "ekkada",
    "eppudu",
    "cheppu",
    "cheppava",
    "cheppandi",
    "cheyyali",
    "cheyali",
    "kavali",
    "kaavali",
    "undi",
    "vundi",
    "undha",
    "vundha",
    "ledu",
    "ledhu",
    "avvuthundha",
    "avuthundi",
    "vasthundi",
    "vastundha",
    "dabbulu",
    "paisalu",
    "ardham",
    "chudu",
    "chupinchu",
    "teliyadu",
    "kadha",
    "antey",
    "ayithe",
    "mariyu",
    "kosam",
    "gurinchi",
    "idhi",
    "tarvatha",
    "ippudu",
    "pampanu",
    "raledu",
    "vellali",
    "namaskaram",
    "bagunnava",
    "vadhu",
    "vaddhu",
    "avunu",
    "kani",
    "leka",
    "oka",
    "okka",
    "evaru",
    "edhi",
    "enni",
    "motham",
    "koncham",
    "idi",
    "adi",
    "adhi",
    "aduguthunnaru",
    "aduguthundi",
    "adigaru",
    "adigithe",
    "bhayya",
    "anna",
    "chala",
    "unnai",
    "vunnai",
    "unna",
    "vundhi",
    "undhi",
    "kabatti",
    "asalu",
    "malli",
    "inka",
    "prathi",
    "evarina",
    "lekapothey",
    "avvutundhi",
    "avuthundha",
    "vastundhi",
    "cheyyavacha",
    "cheyochu",
    "chesanu",
    "chesaru",
    "pettali",
    "pampali",
    "pampandi",
    "velladha",
    "telusa",
    "kadu",
    "kadhu",
    "ayindhi",
    "ayyindhi",
    "nammavacha",
    "nijama",
    "nijam",
    "cheyyoddu",
    "cheyoddu",
}

ROMAN_TELUGU_STRONG_PATTERNS = re.compile(
    r"(thunnaru|tunnaru|thunnanu|tunnanu|thundha|tundha|vuthundi|avuthundi|cheyyali|cheppava|cheppandi|aduguth|nammavacha)"
)


def detect_reply_style(message: str, ui_language: str = "en") -> str:
    """
    Detect whether the user's message is in Telugu script, Roman Telugu, or English.
    Returns: 'telugu_script' | 'roman_telugu' | 'english'
    """
    if re.search(r"[\u0c00-\u0c7f]", message):
        return "telugu_script"

    lowered = message.lower()
    tokens = re.findall(r"[a-z]+", lowered)
    hits = sum(1 for tok in tokens if tok in ROMAN_TELUGU_MARKERS)
    if hits >= 2 or (hits == 1 and len(tokens) <= 5) or ROMAN_TELUGU_STRONG_PATTERNS.search(lowered):
        return "roman_telugu"

    if not tokens and ui_language == "te":
        return "telugu_script"
    return "english"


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
        .limit(15)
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
    for a in alerts[:8]:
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


def _compact_context_for_llm(context: Dict[str, Any], reply_style: str) -> Dict[str, Any]:
    use_te = reply_style == "telugu_script"
    compact_alerts = []
    for a in (context.get("recent_alerts") or [])[:5]:
        compact_alerts.append(
            {
                "subject": a.get("subject"),
                "sender_email": a.get("sender_email"),
                "claimed_company": a.get("claimed_company"),
                "risk_category": a.get("risk_category"),
                "risk_score": a.get("risk_score"),
                "company_verification_status": a.get("company_verification_status"),
                "reasons": (a.get("reasons_te") if use_te else a.get("reasons_en")) or [],
                "recommended_action": a.get("recommended_action_te") if use_te else a.get("recommended_action_en"),
            }
        )
    return {
        "student": context.get("student"),
        "scanner": context.get("scanner"),
        "guardian": context.get("guardian"),
        "stats": context.get("stats"),
        "recent_alerts": compact_alerts,
    }


def _build_llm_system_prompt(context: Dict[str, Any], reply_style: str) -> str:
    if reply_style == "telugu_script":
        style_rule = (
            "The user is writing in Telugu script (తెలుగు). "
            "Respond naturally, clearly, and politely in Telugu script."
        )
    elif reply_style == "roman_telugu":
        style_rule = (
            "The user is writing in Roman Telugu (Telugu written using English letters, e.g. 'idi fake aa', 'ela cheyyali'). "
            "Respond naturally in friendly, clear Roman Telugu matching their conversational style!"
        )
    else:
        style_rule = (
            "The user is writing in English. Respond clearly, helpfully, and conversationally in English."
        )

    compact_ctx = _compact_context_for_llm(context, reply_style)
    return (
        "You are NEXORA AI Assistant, an intelligent cybersecurity, internship safety, and student career assistant inside NEXORA. "
        f"{style_rule}\n\n"
        "Strict Security & Accuracy Rules:\n"
        "1. Answer the user's specific question directly like ChatGPT — never give a generic canned template.\n"
        "2. Do NOT mention or repeat the student's name, college, university, course, or year of study unless the user explicitly asks about their profile, college, resume, or personalized eligibility/fit.\n"
        "3. Ground any statements about the student's scanned emails, risk scores, Gmail scanner status, Guardian status, or profile strictly in VERIFIED_STUDENT_CONTEXT below.\n"
        "4. Never invent email scan results, company verification results, or alerts. Never declare an unverified offer 100% genuine.\n"
        "5. Never expose or ask for OAuth tokens, passwords, OTPs, or banking credentials.\n"
        "6. Format cleanly using plain text and simple numbered or '-' bullet points (avoid markdown **bold** asterisks or backticks).\n\n"
        f"VERIFIED_STUDENT_CONTEXT:\n{json.dumps(compact_ctx, ensure_ascii=False)}"
    )


_DISCOVERED_GEMINI_MODELS: Dict[str, str] = {}


def _discover_active_gemini_models(client: httpx.Client, api_key: str) -> List[str]:
    get_fn = getattr(client, "get", None)
    if not callable(get_fn):
        return []
    try:
        resp = get_fn(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": api_key},
        )
        if getattr(resp, "status_code", 0) != 200:
            return []
        models = (resp.json() or {}).get("models") or []
    except Exception:
        return []

    ranked: List[Tuple[int, str]] = []
    for item in models:
        name = (item.get("name") or "").replace("models/", "").strip()
        methods = item.get("supportedGenerationMethods") or []
        lowered = name.lower()
        if not name or "generateContent" not in methods:
            continue
        if any(skip in lowered for skip in ("embedding", "image", "-tts", "robotics", "computer-use", "live", "veo", "imagen", "gemma")):
            continue
        score = 50
        if "flash" in lowered:
            score += 30
        if "3." in lowered or "3-" in lowered:
            score += 15
        if "lite" in lowered:
            score += 5
        ranked.append((score, name))

    ranked.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
    return [name for _, name in ranked[:4]]


def _call_gemini_api(
    api_key: str,
    model_name: str,
    system_prompt: str,
    history: List[AssistantMessage],
    message: str,
) -> Tuple[Optional[str], Optional[str]]:
    contents = []
    for h in history[-10:]:
        role = "model" if h.role == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": h.content}]})
    contents.append({"role": "user", "parts": [{"text": message}]})

    key_sig = api_key[:12]
    candidate_models = []
    cached_model = _DISCOVERED_GEMINI_MODELS.get(key_sig)
    for m in (
        cached_model,
        model_name,
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.8-flash",
        "gemini-2.5-flash",
    ):
        if m and m not in candidate_models:
            candidate_models.append(m)

    last_error = None
    tried = set()
    discovery_done = False
    attempts = 0
    max_attempts = 4

    try:
        with httpx.Client(timeout=httpx.Timeout(connect=8.0, read=18.0, write=10.0, pool=8.0)) as client:
            idx = 0
            while idx < len(candidate_models) and attempts < max_attempts:
                candidate = candidate_models[idx]
                idx += 1
                if candidate in tried:
                    continue
                tried.add(candidate)
                attempts += 1

                url = f"https://generativelanguage.googleapis.com/v1beta/models/{candidate}:generateContent"
                if "gemini-3" in candidate.lower():
                    gen_config: Dict[str, Any] = {
                        "maxOutputTokens": 800,
                        "thinkingConfig": {"thinking_level": "MINIMAL"},
                    }
                else:
                    gen_config = {"temperature": 0.4, "maxOutputTokens": 800}

                try:
                    resp = client.post(
                        url,
                        params={"key": api_key},
                        headers={"Content-Type": "application/json"},
                        json={
                            "system_instruction": {"parts": [{"text": system_prompt}]},
                            "contents": contents,
                            "generationConfig": gen_config,
                        },
                    )
                except Exception as exc:
                    last_error = f"Connection error ({candidate}): {str(exc)[:120]}"
                    continue

                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if candidates:
                        parts = (candidates[0].get("content") or {}).get("parts") or []
                        text = "".join(p.get("text", "") for p in parts).strip()
                        if text:
                            _DISCOVERED_GEMINI_MODELS[key_sig] = candidate
                            return text, None
                    last_error = f"Gemini returned empty response for {candidate}"
                else:
                    err_msg = ""
                    try:
                        err_msg = ((resp.json() or {}).get("error") or {}).get("message") or ""
                    except Exception:
                        err_msg = ""
                    last_error = f"HTTP {resp.status_code} ({candidate})" + (f": {err_msg[:140]}" if err_msg else "")
                    # Stop retrying alternate models if API key itself is invalid/unauthorized
                    if resp.status_code in (400, 401, 403) and "not found" not in (err_msg or "").lower():
                        break

                    # If Google mentions a replacement model (e.g. "use models/gemini-3.5-flash-lite") or returns 404,
                    # dynamically queue both the suggested model and live /v1beta/models list!
                    if resp.status_code == 404:
                        for match in re.findall(r"use models/([A-Za-z0-9_.-]+)", err_msg, flags=re.IGNORECASE):
                            if match not in tried and match not in candidate_models:
                                candidate_models.insert(idx, match)
                        if not discovery_done:
                            discovery_done = True
                            for live_model in _discover_active_gemini_models(client, api_key):
                                if live_model not in tried and live_model not in candidate_models:
                                    candidate_models.append(live_model)
    except Exception as exc:
        return None, f"Connection error: {str(exc)[:120]}"
    return None, last_error


def _call_openai_compat_api(
    api_key: str,
    base_url: str,
    model_name: str,
    system_prompt: str,
    history: List[AssistantMessage],
    message: str,
) -> Tuple[Optional[str], Optional[str]]:
    # Auto-detect Groq key if base_url was left as default OpenAI
    effective_base = base_url.rstrip("/")
    effective_model = model_name
    if api_key.startswith("gsk_") and "api.openai.com" in effective_base:
        effective_base = "https://api.groq.com/openai/v1"
        if effective_model == "gpt-4o-mini":
            effective_model = "llama-3.3-70b-versatile"

    chat_messages = [{"role": "system", "content": system_prompt}]
    for h in history[-10:]:
        chat_messages.append({"role": h.role, "content": h.content})
    chat_messages.append({"role": "user", "content": message})

    try:
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(
                f"{effective_base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": effective_model,
                    "messages": chat_messages,
                    "temperature": 0.4,
                },
            )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"].strip()
                if content:
                    return content, None
                return None, "OpenAI-compatible provider returned empty response"
            return None, f"HTTP {resp.status_code}"
    except Exception as exc:
        return None, f"Connection error: {str(exc)[:120]}"


def _call_external_llm(
    message: str,
    history: List[AssistantMessage],
    context: Dict[str, Any],
    reply_style: str,
) -> Tuple[Optional[str], Optional[str]]:
    settings = get_settings()
    if not settings.ai_llm_configured:
        return None, None

    system_prompt = _build_llm_system_prompt(context, reply_style)
    gemini_key = settings.GEMINI_API_KEY.strip()
    ai_key = settings.AI_API_KEY.strip()
    gemini_model = settings.GEMINI_MODEL.strip() or "gemini-2.5-flash"
    last_error = None

    if gemini_key:
        reply, err = _call_gemini_api(
            api_key=gemini_key,
            model_name=gemini_model,
            system_prompt=system_prompt,
            history=history,
            message=message,
        )
        if reply:
            return reply, None
        last_error = err

    if ai_key.startswith(("AIza", "AQ.")):
        reply, err = _call_gemini_api(
            api_key=ai_key,
            model_name=gemini_model,
            system_prompt=system_prompt,
            history=history,
            message=message,
        )
        if reply:
            return reply, None
        last_error = err
    elif ai_key:
        reply, err = _call_openai_compat_api(
            api_key=ai_key,
            base_url=settings.AI_API_BASE_URL,
            model_name=settings.AI_MODEL,
            system_prompt=system_prompt,
            history=history,
            message=message,
        )
        if reply:
            return reply, None
        last_error = err

    return None, last_error


def _tr(style: str, en: str, te_script: str, roman_te: str) -> str:
    if style == "telugu_script":
        return te_script
    if style == "roman_telugu":
        return roman_te
    return en


def _find_matching_alert(message: str, alerts: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    words = [w for w in re.findall(r"[a-z0-9]{3,}", message.lower()) if w not in {"the", "and", "for", "this", "that", "about", "email", "offer", "alert", "fake", "real", "check", "explain", "gurinchi", "cheppu"}]
    for a in alerts:
        hay = f"{a['claimed_company']} {a['subject']} {a['sender_email']}".lower()
        if any(w in hay for w in words):
            return a
    return None


def _looks_like_offer_scenario(q: str) -> bool:
    signals = (
        "pay",
        "fee",
        "upi",
        "gpay",
        "phonepe",
        "otp",
        "stipend",
        "deposit",
        "rs",
        "inr",
        "₹",
        "whatsapp",
        "telegram",
        "selected",
        "offer letter",
        "dabbulu",
        "paisalu",
        "aduguthunnaru",
        "pampanu",
        "fake aa",
        "fake ah",
        "real aa",
        "real ah",
    )
    hits = sum(1 for s in signals if s in q)
    return hits >= 2 or ("aduguthunnaru" in q)


def _smart_grounded_reply(
    message: str,
    context: Dict[str, Any],
    style: str,
    llm_configured: bool = False,
    llm_error: Optional[str] = None,
) -> str:
    q = message.lower().strip()
    student = context["student"]
    scanner = context["scanner"]
    guardian = context["guardian"]
    stats = context["stats"]
    alerts = context["recent_alerts"]

    # 1. Greetings / conversational openers
    if re.fullmatch(r"(hi|hello|hey|hii+|namaste|namaskaram|good morning|good evening|good afternoon|bagunnava|how are you|thanks|thank you|ok|okay|sare)[!.? ]*", q):
        if any(k in q for k in ("thanks", "thank")):
            return _tr(
                style,
                f"You're welcome, {student['full_name']}! Let me know whenever you want to check an internship offer or alert.",
                f"ధన్యవాదాలు {student['full_name']}! ఏదైనా ఇంటర్న్‌షిప్ ఆఫర్ లేదా హెచ్చరిక గురించి సందేహం ఉంటే ఎప్పుడైనా అడగండి.",
                f"Welcome {student['full_name']}! Emaina internship offer leka email alert check cheyalante eppudaina adagandi.",
            )
        return _tr(
            style,
            f"Hi {student['full_name']}! How can I help you today? You can ask about your {stats['total_alerts']} scanned alert(s), paste details of a suspicious message to evaluate, or ask about internship terms.",
            f"నమస్కారం {student['full_name']}! ఈరోజు నేను మీకు ఎలా సహాయం చేయగలను? మీ {stats['total_alerts']} స్కాన్ చేసిన హెచ్చరికలు, అనుమానాస్పద ఆఫర్ వివరాలు లేదా ఇంటర్న్‌షిప్ పదాల గురించి అడగండి.",
            f"Hi {student['full_name']}! Ela sahayam cheyali? Mee {stats['total_alerts']} scanned alerts gurinchi, leda oka suspicious internship offer message gurinchi direct ga adagandi.",
        )

    # 2. Specific company or alert match in user's own DB
    matched_alert = _find_matching_alert(message, alerts)
    if matched_alert and any(k in q for k in ("alert", "fake", "real", "safe", "why", "explain", "score", "status", "check", "aa", "ah", "gurinchi", "ఎందుకు", "వివరించు")):
        reasons = matched_alert["reasons_te"] if style == "telugu_script" else matched_alert["reasons_en"]
        action = matched_alert["recommended_action_te"] if style == "telugu_script" else matched_alert["recommended_action_en"]
        bullets = "\n".join(f"- {r}" for r in reasons[:4])
        return _tr(
            style,
            f"From your scanned inbox, here is what NEXORA found for **{matched_alert['subject']}** ({matched_alert['claimed_company']}):\n"
            f"- Verdict: **{matched_alert['risk_category']}** ({matched_alert['risk_score']}/100)\n"
            f"- Sender: {matched_alert['sender_email'] or 'N/A'} (Company verification: {matched_alert['company_verification_status']})\n\n"
            f"Reasons:\n{bullets}\n\nNext step: {action}",
            f"మీ ఇన్‌బాక్స్‌లో స్కాన్ చేసిన **{matched_alert['subject']}** ({matched_alert['claimed_company']}) వివరాలు:\n"
            f"- స్థితి: **{matched_alert['risk_category']}** ({matched_alert['risk_score']}/100)\n"
            f"- పంపినవారు: {matched_alert['sender_email'] or 'N/A'} (కంపెనీ తనిఖీ: {matched_alert['company_verification_status']})\n\n"
            f"కారణాలు:\n{bullets}\n\nతదుపరి చర్య: {action}",
            f"Mee scanned inbox lo **{matched_alert['subject']}** ({matched_alert['claimed_company']}) details idigo:\n"
            f"- Result: **{matched_alert['risk_category']}** ({matched_alert['risk_score']}/100)\n"
            f"- Sender: {matched_alert['sender_email'] or 'N/A'} (Company check: {matched_alert['company_verification_status']})\n\n"
            f"Reasons:\n{bullets}\n\nCheyalsina step: {action}",
        )

    # 3. Hypothetical offer scenario described by the user in chat
    if _looks_like_offer_scenario(q):
        sim = analyze_recruitment_email(
            subject="User Chat Offer Question",
            sender_name="",
            sender_email="",
            body=message,
            perform_network_checks=False,
        )
        reasons = sim.reasons_te if style == "telugu_script" else sim.reasons_en
        bullets = "\n".join(f"- {r}" for r in reasons[:4])
        return _tr(
            style,
            f"Based strictly on what you described in chat (not an inbox scan): Risk Assessment = **{sim.risk_category}** ({sim.risk_score}/100).\n\n"
            f"Signals spotted:\n{bullets}\n\nAdvice: {sim.recommended_action_en}",
            f"మీరు చాట్‌లో వివరించిన సమాచారం ఆధారంగా అంచనా (ఇది ఇన్‌బాక్స్ స్కాన్ కాదు): **{sim.risk_category}** ({sim.risk_score}/100).\n\n"
            f"గుర్తించిన సంకేతాలు:\n{bullets}\n\nసూచన: {sim.recommended_action_te}",
            f"Meeru chat lo cheppina details prakaram (idi inbox scan kadhu, mee message analysis): **{sim.risk_category}** ({sim.risk_score}/100).\n\n"
            f"Kanipinchina signs:\n{bullets}\n\nAdvice: Dabbulu/UPI/OTP eppudu ivvoddu — official company careers page lo check chesaka matrame proceed avvandi.",
        )

    # 4. General Alerts / Latest Risk summary / Mail doubt
    if any(k in q for k in ("alert", "score", "latest", "high risk", "unsafe", "scanned", "my email", "my mail", "inbox", "హెచ్చరిక", "స్కోరు", "ఇమెయిల్")):
        if not alerts:
            return _tr(
                style,
                f"You have 0 scanned recruitment alerts right now (Gmail scanner status: {scanner['status']}). Once recruitment emails arrive in your connected Gmail, NEXORA will analyze them automatically.",
                f"మీ ఖాతాలో ప్రస్తుతం స్కాన్ చేసిన నియామక హెచ్చరికలు లేవు (Gmail స్థితి: {scanner['status']}). మీ కనెక్ట్ అయిన Gmail కు ఉద్యోగ ఇమెయిల్స్ వచ్చినప్పుడు NEXORA వాటంతట అవే విశ్లేషిస్తుంది.",
                f"Mee account lo ippatiki 0 scanned alerts unnai (Gmail status: {scanner['status']}). Connected Gmail Inbox ki internship/job mails vachinappudu NEXORA automatic ga check chesthundi.",
            )
        top = next((a for a in alerts if a["risk_category"] == "High Risk"), alerts[0])
        reasons = top["reasons_te"] if style == "telugu_script" else top["reasons_en"]
        bullets = "\n".join(f"- {r}" for r in reasons[:3])
        return _tr(
            style,
            f"You have **{stats['total_alerts']}** scanned alert(s) (High Risk: {stats['high_risk']}, Verify: {stats['suspicious_or_verify']}, Low Risk: {stats['low_risk']}).\n\n"
            f"Most urgent alert: **{top['subject']}** ({top['claimed_company']}) — **{top['risk_category']} ({top['risk_score']}/100)**\n{bullets}",
            f"మీ ఖాతాలో మొత్తం **{stats['total_alerts']}** స్కాన్ ఫలితాలు ఉన్నాయి (High Risk: {stats['high_risk']}, Verify: {stats['suspicious_or_verify']}, Low Risk: {stats['low_risk']}).\n\n"
            f"ముఖ్యమైన హెచ్చరిక: **{top['subject']}** ({top['claimed_company']}) — **{top['risk_category']} ({top['risk_score']}/100)**\n{bullets}",
            f"Mee account lo total **{stats['total_alerts']}** scanned alerts unnai (High Risk: {stats['high_risk']}, Verify: {stats['suspicious_or_verify']}, Low Risk: {stats['low_risk']}).\n\n"
            f"Latest/Top alert: **{top['subject']}** ({top['claimed_company']}) — **{top['risk_category']} ({top['risk_score']}/100)**\n{bullets}",
        )

    # 5. Stipend vs CTC specific question
    if "stipend" in q or "ctc" in q or "స్టైపెండ్" in q:
        return _tr(
            style,
            "**Stipend vs CTC:**\n- **Stipend** is a fixed monthly allowance paid during an internship (usually ₹5,000–₹40,000/month in India; beware of unrealistic ₹80k+ zero-interview promises).\n"
            "- **CTC (Cost to Company)** is the total annual full-time salary package before PF, insurance, and tax deductions (so monthly in-hand pay is lower than CTC ÷ 12).",
            "**Stipend మరియు CTC మధ్య తేడా:**\n- **Stipend:** ఇంటర్న్‌షిప్ సమయంలో ప్రతి నెల ఇచ్చే భత్యం.\n- **CTC (Cost to Company):** పూర్తిస్థాయి ఉద్యోగంలో మొత్తం వార్షిక ప్యాకేజీ (ఇందులో PF, పన్నులు ఉంటాయి కాబట్టి చేతికి వచ్చే జీతం కొంచెం తక్కువ ఉంటుంది).",
            "**Stipend vs CTC simple difference:**\n- **Stipend:** Internship chesthunappudu prathi month icche monthly allowance.\n- **CTC (Cost to Company):** Full-time job lo total yearly package (taxes & PF cut ayyaka in-hand salary vasthundi).",
        )

    # 6. Registration fee / spot fake internship
    if any(k in q for k in ("fee", "deposit", "spot", "identify", "scam", "fraud", "మోసం", "ఫీజు", "నకిలీ")):
        return _tr(
            style,
            "**How to Spot Fake Internship Fees & Scams:**\n1. Genuine employers **never** ask for registration, training, laptop, or security fees (especially via UPI/QR).\n"
            "2. Watch for personal `@gmail.com` senders claiming to be major brands (e.g. TCS/Infosys).\n3. Never share OTPs, bank PINs, or click shortened links under '2-hour deadline' pressure.\n4. You can also upload any PDF offer letter under **Email & Internship Offers → Check Offer Letter PDF**.",
            "**నకిలీ ఇంటర్న్‌షిప్‌ను ఎలా గుర్తించాలి:**\n1. నిజమైన కంపెనీలు రిజిస్ట్రేషన్, ట్రైనింగ్ లేదా సెక్యూరిటీ ఫీజులు (ముఖ్యంగా UPI/QR) ఎప్పుడూ అడగవు.\n"
            "2. ప్రముఖ కంపెనీ పేరుతో `@gmail.com` నుండి వస్తే అనుమానించండి.\n3. అత్యవసర ఒత్తిడిలో OTP లేదా బ్యాంక్ వివరాలు పంచుకోవద్దు. **Email & Internship Offers** లో PDF ఆఫర్ లెటర్ కూడా తనిఖీ చేయవచ్చు.",
            "**Fake internship ni easy ga ela gurthinchali:**\n1. Real companies registration, training, laptop, or security fee ani **eppudu dabbulu (UPI/QR) adagavu**.\n"
            "2. Pedda company peru cheppi `@gmail.com` nundi offer vasthe adi danger sign.\n3. Urgent 2-hour deadline petti OTP/bank details adigithe respond avvoddu. Meeru PDF offer letter kuda **Email & Internship Offers** lo upload chesi check cheyochu.",
        )

    # 7. Dashboard / Gmail / Guardian / Notification status
    if any(k in q for k in ("dashboard", "status", "gmail", "guardian", "notification", "push", "డాష్", "గార్డియన్", "స్థితి")):
        g_addr = scanner["gmail_address"] or "Not connected"
        return _tr(
            style,
            f"Live NEXORA status for **{student['full_name']}**:\n"
            f"- Gmail Protection: **{scanner['status']}** ({g_addr})\n"
            f"- Guardian Protection: **{guardian['status']}**"
            + (f" ({guardian['guardian_name']})" if guardian["guardian_name"] else "")
            + f"\n- Unread Notifications: **{stats['unread_notifications']}**",
            f"**{student['full_name']}** ప్రస్తుత NEXORA స్థితి:\n"
            f"- Gmail రక్షణ: **{scanner['status']}** ({g_addr})\n"
            f"- గార్డియన్ రక్షణ: **{guardian['status']}**"
            + (f" ({guardian['guardian_name']})" if guardian["guardian_name"] else "")
            + f"\n- చదవని నోటిఫికేషన్లు: **{stats['unread_notifications']}**",
            f"**{student['full_name']}** live NEXORA status idigo:\n"
            f"- Gmail Scanner: **{scanner['status']}** ({g_addr})\n"
            f"- Guardian Protection: **{guardian['status']}**"
            + (f" ({guardian['guardian_name']})" if guardian["guardian_name"] else "")
            + f"\n- Unread Notifications: **{stats['unread_notifications']}**",
        )

    # 8. Student Profile / Resume / Skills / Career guidance
    if any(k in q for k in ("resume", "skill", "profile", "college", "course", "career", "cv")):
        skills_text = student["skills"] or "none listed yet"
        resume_text = student["resume_filename"] or "not uploaded yet"
        return _tr(
            style,
            f"Your Student Details currently show **{student['course']} ({student['year_of_study']})** at **{student['college_name']}**.\n"
            f"- Saved Skills: {skills_text}\n- Resume on file: {resume_text}\n\n"
            "Tip: Keep 5–8 concrete technical skills and an updated PDF resume under **Student Details**, and never share your Aadhaar/PAN/bank passbook before verifying an employer's official portal.",
            f"మీ విద్యా ప్రొఫైల్ ప్రకారం: **{student['course']} ({student['year_of_study']})**, **{student['college_name']}**.\n"
            f"- నైపుణ్యాలు: {skills_text}\n- రెస్యూమ్: {resume_text}\n\nసూచన: Student Details లో మీ నైపుణ్యాలు & రెస్యూమ్ అప్‌డేట్ చేసి ఉంచండి.",
            f"Mee Student Details prakaram: **{student['course']} ({student['year_of_study']})**, **{student['college_name']}**.\n"
            f"- Skills: {skills_text}\n- Resume: {resume_text}\n\nTip: Student Details lo skills & PDF resume update chesi unchandi, kani unknown recruiters ki Aadhaar/PAN/bank details eppudu pampoddu.",
        )

    # 9. General fallback (concise, helpful, explicitly honest about external LLM status)
    if llm_configured:
        err_suffix = f" ({llm_error})" if llm_error else ""
        return _tr(
            style,
            f"Your external LLM key is present on the server, but the AI provider rejected or could not complete this request{err_suffix}.\n\n"
            "Tip: If you used a Google AI Studio key, verify **Generative Language API** / key validity in Google AI Studio (or add a Groq key `gsk_...` in `AI_API_KEY`). Meanwhile, paste the suspicious email text or company name here and I can analyze it directly!",
            f"సర్వర్‌లో బాహ్య AI కీ సెట్ చేయబడింది కానీ AI ప్రొవైడర్ అభ్యర్థన విఫలమైంది{err_suffix}.\n\n"
            "మీ Google AI Studio కీ పని చేస్తుందో లేదో తనిఖీ చేయండి, లేదా అనుమానాస్పద ఇమెయిల్ టెక్స్ట్ ఇక్కడ పేస్ట్ చేసి అడగండి.",
            f"Server lo mee AI key undi kani external AI provider request accept cheyaledu{err_suffix}.\n\n"
            "Google AI Studio lo aa key active ga undo ledo check cheyyandi (leka free Groq key `AI_API_KEY` lo pettochu). Ee lopala mee mail lo unna text leda company peru ikkada paste chesthe nenu direct ga check chesi chepputhanu!",
        )

    return _tr(
        style,
        f"I didn't find a direct keyword match in your NEXORA account for \"{message[:60]}\", and external generative AI (`GEMINI_API_KEY` / `AI_API_KEY`) is not configured yet on this server.\n\n"
        "You can ask me specifically about:\n- Your scanned email alerts or a specific company name\n- Evaluating an offer text you paste here (e.g. fee/UPI/OTP requests)\n- Your Gmail scanner, Guardian status, or Student Details.",
        f"మీరు అడిగిన \"{message[:50]}\" ప్రశ్నకు పూర్తి సమాధానం ఇవ్వడానికి సర్వర్‌లో బాహ్య AI కీ (`GEMINI_API_KEY` / `AI_API_KEY`) ఇంకా సెట్ చేయబడలేదు.\n\n"
        "ప్రస్తుతం నేను మీ స్కాన్ చేసిన ఇమెయిల్ హెచ్చరికలు, రిస్క్ స్కోర్లు, అనుమానాస్పద ఆఫర్ సందేశాల తనిఖీ మరియు Gmail/గార్డియన్ స్థితి గురించి ఖచ్చితంగా సహాయం చేయగలను.",
        f"Mee question \"{message[:50]}\" open-ended general question la undi — server lo external LLM key (`GEMINI_API_KEY` leka `AI_API_KEY`) inka add cheyaledu.\n\n"
        "Prasthutham meeru nannu mee scanned alerts, suspicious offer message paste chesi fake aa real aa check cheyyadam, Gmail/Guardian status, leda stipend/fee doubts direct ga adagochu!",
    )


def generate_assistant_reply(
    db: Session,
    user: User,
    message: str,
    history: List[AssistantMessage],
    language: str,
) -> Tuple[str, str, bool, str]:
    """
    Generate an assistant response grounded in user's authorized backend context.
    Returns (reply_text, assistant_mode, llm_configured, reply_style).
    """
    settings = get_settings()
    context = build_student_context(db, user)
    reply_style = detect_reply_style(message, language)
    llm_error = None

    if settings.ai_llm_configured:
        llm_reply, llm_error = _call_external_llm(message, history, context, reply_style)
        if llm_reply:
            return llm_reply, "external_llm+grounded_context", True, reply_style

    fallback_reply = _smart_grounded_reply(
        message,
        context,
        reply_style,
        llm_configured=settings.ai_llm_configured,
        llm_error=llm_error,
    )
    return fallback_reply, "grounded_nexora_assistant", settings.ai_llm_configured, reply_style
