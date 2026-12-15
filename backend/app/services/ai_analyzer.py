import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import get_settings
from app.services.company_verifier import CompanyVerificationResult, verify_company_context


PROMO_OR_NON_RECRUITMENT_MARKERS = [
    "unsubscribe from this newsletter",
    "order shipped",
    "order delivered",
    "your otp for",
    "bank statement",
    "electricity bill",
    "flash sale",
    "flat 50% off",
    "coupon code",
    "cart is waiting",
    "your flight booking",
]

RECRUITMENT_STRONG_TERMS = [
    "internship",
    "job offer",
    "offer letter",
    "appointment letter",
    "interview invitation",
    "interview schedule",
    "campus placement",
    "placement drive",
    "shortlisted",
    "selection letter",
    "joining letter",
    "hr team",
    "talent acquisition",
    "recruitment",
    "stipend",
    "ctc",
    "onboarding",
]

RECRUITMENT_SUPPORTING_TERMS = [
    "resume",
    "cv",
    "position",
    "role",
    "candidate",
    "hiring",
    "recruiter",
    "career",
    "selected",
    "application",
]

URL_SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "rb.gy", "is.gd", "cutt.ly", "shorturl.at"}
DANGEROUS_ATTACHMENT_EXTENSIONS = (
    ".exe",
    ".scr",
    ".bat",
    ".cmd",
    ".js",
    ".vbs",
    ".ps1",
    ".apk",
    ".hta",
    ".msi",
)
PHISHING_HTML_EXTENSIONS = (".html", ".htm")


@dataclass
class AIAnalysisOutput:
    risk_category: str
    risk_score: int
    reasons_en: List[str]
    reasons_te: List[str]
    recommended_action_en: str
    recommended_action_te: str
    explanation_en: str
    explanation_te: str
    analysis_mode: str
    company_verification: CompanyVerificationResult
    signal_details: Dict[str, Any] = field(default_factory=dict)
    opportunity_details: Dict[str, Any] = field(default_factory=dict)


def extract_opportunity_details(
    subject: str,
    body: str,
    claimed_company: str,
    links: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Extract only factual recruitment/internship fields actually present in the email text."""
    text = f"{subject}\n{body}"
    lower = text.lower()
    role = None
    role_patterns = [
        r"(?:role|position|profile|for the (?:position|role) of)\s*[:\-]?\s*([A-Za-z0-9 &/\-\+]{3,70})",
        r"([A-Za-z][A-Za-z0-9 &/\-\+]{2,50}\s+(?:Intern(?:ship)?|Developer|Engineer|Analyst|Trainee|Associate))",
    ]
    for pat in role_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            cand = " ".join(m.group(1).strip(" .,-:\n\t").split())
            if 3 <= len(cand) <= 75:
                role = cand
                break

    stipend = None
    stipend_match = re.search(
        r"(?:stipend|salary|ctc|compensation|package|pay)\s*(?:of|:|-)?\s*((?:rs\.?|inr|₹|\$)\s*[\d,]+(?:\s*(?:-|to)\s*(?:rs\.?|inr|₹|\$)?\s*[\d,]+)?(?:\s*(?:per\s+month|/month|pm|per\s+annum|lpa|pa|/year))?)",
        text,
        re.IGNORECASE,
    )
    if not stipend_match:
        stipend_match = re.search(
            r"((?:rs\.?|inr|₹|\$)\s*[\d,]+\s*(?:per\s+month|/month|monthly\s+stipend|per\s+annum|lpa))",
            text,
            re.IGNORECASE,
        )
    if stipend_match:
        stipend = " ".join(stipend_match.group(1).strip().split())[:80]

    location = None
    loc_match = re.search(
        r"(?:location|work\s*mode|mode)\s*[:\-]\s*([A-Za-z0-9 ,/\-]{2,60})",
        text,
        re.IGNORECASE,
    )
    if loc_match:
        location = " ".join(loc_match.group(1).strip(" .,\n\t").split())[:60]
    elif re.search(r"\bremote\b", lower):
        location = "Remote"
    elif re.search(r"\bhybrid\b", lower):
        location = "Hybrid"

    eligibility = None
    elig_match = re.search(
        r"(?:eligibility|eligible|qualification|branches?)\s*[:\-]\s*([^\n\r]{4,120})",
        text,
        re.IGNORECASE,
    )
    if elig_match:
        eligibility = " ".join(elig_match.group(1).strip(" .,\t").split())[:120]

    safe_links = [
        u for u in (links or [])
        if u.lower().startswith("https://") and not any(s in u.lower() for s in URL_SHORTENERS)
    ]
    is_internship = bool(
        re.search(r"\b(intern(?:ship)?|stipend|trainee|summer\s+program|campus|fresher)\b", lower)
    )

    return {
        "is_internship": is_internship,
        "company": claimed_company or "",
        "role": role or subject[:75],
        "stipend": stipend,
        "location": location,
        "eligibility": eligibility,
        "application_link": safe_links[0][:250] if safe_links else None,
    }


def classify_recruitment_relevance(
    subject: str,
    sender_name: str,
    sender_email: str,
    body: str,
    label_ids: Optional[List[str]] = None,
    attachment_names: Optional[List[str]] = None,
    attachment_text: str = "",
) -> Tuple[bool, str]:
    """
    Determine whether an incoming email is recruitment-related.
    Ignores shopping, personal, and ordinary promotional messages.
    """
    labels = set(label_ids or [])
    att_names_str = " ".join(attachment_names or [])
    text = f"{subject} {sender_name} {att_names_str} {body[:2500]} {attachment_text[:2000]}".lower()

    if "CATEGORY_PROMOTIONS" in labels or "CATEGORY_SOCIAL" in labels:
        # Still allow if clearly an offer/interview letter from placement/HR
        if not any(term in text for term in ("offer letter", "interview invitation", "shortlisted", "campus placement")):
            return False, "Ignored promotional/social category email"

    if any(marker in text for marker in PROMO_OR_NON_RECRUITMENT_MARKERS):
        if not any(term in text for term in ("offer letter", "internship", "interview")):
            return False, "Ignored non-recruitment commercial or utility email"

    strong_hits = [term for term in RECRUITMENT_STRONG_TERMS if term in text]
    support_hits = [term for term in RECRUITMENT_SUPPORTING_TERMS if term in text]

    if strong_hits:
        return True, f"Recruitment signals detected: {', '.join(strong_hits[:3])}"
    if len(support_hits) >= 2:
        return True, f"Multiple recruitment terms detected: {', '.join(support_hits[:3])}"

    return False, "No sufficient recruitment context found"


def _extract_links(text: str) -> List[str]:
    return re.findall(r"https?://[^\s<>\"'\)\]]+", text or "")


def _has_negation_near(text: str, start_idx: int) -> bool:
    window = text[max(0, start_idx - 35) : start_idx]
    return bool(re.search(r"\b(no|zero|without|never|not|free of)\b", window))


def _optional_llm_enrichment(
    subject: str,
    sender_email: str,
    body_excerpt: str,
) -> Optional[dict]:
    settings = get_settings()
    if not settings.ai_llm_configured:
        return None
    prompt = (
        "Analyze this recruitment email for scam indicators (registration/training/security fees, "
        "OTP/bank credential requests, urgency pressure, guaranteed selection without interview, domain mismatch). "
        "Return strict JSON with keys: additional_score_delta (int -15 to 25), extra_reason_en (string or empty), "
        "extra_reason_te (Telugu translation or empty).\n\n"
        f"Sender: {sender_email}\nSubject: {subject}\nBody:\n{body_excerpt[:1500]}"
    )
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(
                f"{settings.AI_API_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.AI_API_KEY}"},
                json={
                    "model": settings.AI_MODEL,
                    "messages": [
                        {"role": "system", "content": "You are a student recruitment fraud analyst. Output valid JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                },
            )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"]
                return json.loads(content)
    except Exception:
        return None
    return None


def analyze_recruitment_email(
    subject: str,
    sender_name: str,
    sender_email: str,
    body: str,
    perform_network_checks: bool = True,
    attachment_names: Optional[List[str]] = None,
    attachment_text: str = "",
    prior_thread_alerts_count: int = 0,
    prior_thread_max_risk: int = 0,
) -> AIAnalysisOutput:
    combined_body = body
    if attachment_text:
        combined_body = f"{body}\n\n[Attachment Content]\n{attachment_text}"
    text = f"{subject}\n{combined_body}"
    lower = text.lower()
    links = _extract_links(text)

    company_ver = verify_company_context(
        sender_email=sender_email,
        sender_name=sender_name,
        subject=subject,
        body=combined_body,
        links=links,
        perform_network_checks=perform_network_checks,
    )

    score = 0
    reasons_en: List[str] = []
    reasons_te: List[str] = []

    # 1. Registration / training / security deposit / interview fee demands (context-aware with negation check)
    fee_patterns = [
        r"(?:registration|training|security|processing|documentation|laptop|verification|interview|refundable)\s+(?:fee|fees|deposit|charge|charges|amount)",
        r"pay\s+(?:rs\.?|inr|₹|\$)\s*\d+",
        r"(?:rs\.?|inr|₹)\s*\d{3,6}\s+(?:for|towards|as)\s+(?:registration|training|kit|deposit|offer)",
    ]
    fee_detected = False
    for pat in fee_patterns:
        for m in re.finditer(pat, lower):
            if not _has_negation_near(lower, m.start()):
                fee_detected = True
                break
        if fee_detected:
            break

    if fee_detected:
        score += 42
        reasons_en.append("Requests an upfront registration, training, security, or processing fee from the candidate.")
        reasons_te.append("అభ్యర్థి నుండి ముందస్తు రిజిస్ట్రేషన్, శిక్షణ, సెక్యూరిటీ డిపాజిట్ లేదా ప్రాసెసింగ్ ఫీజు చెల్లించాలని కోరుతోంది.")

    # 2. Suspicious payment channels
    payment_channel_detected = bool(
        re.search(r"\b(upi|qr\s*code|paytm|phonepe|google\s*pay|gpay|usdt|crypto|gift\s*card)\b", lower)
        and (fee_detected or re.search(r"\b(pay|send|transfer|deposit|scan)\b", lower))
    )
    if payment_channel_detected:
        score += 22
        reasons_en.append("Mentions informal payment methods (UPI, QR code, wallet, or crypto) in a hiring context.")
        reasons_te.append("ఉద్యోగ నియామక ప్రక్రియలో UPI, QR కోడ్ లేదా వాలెట్ ద్వారా డబ్బు చెల్లింపు ప్రస్తావన ఉంది.")

    # 3. Sensitive credentials / OTP / banking info request
    credential_request_detected = bool(
        re.search(r"\b(otp|one\s*time\s*password|cvv|atm\s*pin|net\s*banking\s*password|share\s*your\s*pin)\b", lower)
    )
    if credential_request_detected:
        score += 45
        reasons_en.append("Asks for sensitive banking credentials, PIN, or OTPs, which legitimate employers never request.")
        reasons_te.append("సున్నితమైన బ్యాంకింగ్ వివరాలు, పిన్ లేదా OTP కోరుతోంది; నిజమైన కంపెనీలు ఎప్పుడూ వీటిని అడగవు.")

    # 4. Suspicious links (shorteners, IP URLs, insecure HTTP payment/login links)
    suspicious_links: List[str] = []
    for url in links:
        lower_url = url.lower()
        if (
            any(short in lower_url for short in URL_SHORTENERS)
            or re.match(r"https?://\d{1,3}(?:\.\d{1,3}){3}", lower_url)
            or (lower_url.startswith("http://") and any(w in lower_url for w in ("pay", "verify", "login", "offer", "form")))
        ):
            suspicious_links.append(url[:200])
    if suspicious_links:
        score += 20
        reasons_en.append("Contains shortened, IP-based, or unencrypted HTTP links that hide the true destination.")
        reasons_te.append("అసలు వెబ్‌సైట్‌ను దాచే షార్ట్ లింక్‌లు, IP ఆధారిత లింక్‌లు లేదా అసురక్షిత HTTP లింక్‌లు ఉన్నాయి.")

    # 5. Urgency & pressure tactics
    urgency_detected = bool(
        re.search(
            r"\b(within\s+\d+\s+hours?|pay\s+today|urgent\s+payment|offer\s+expires\s+today|last\s+chance|limited\s+slots?\s+left)\b",
            lower,
        )
    )
    if urgency_detected:
        score += 18
        reasons_en.append("Uses artificial urgency or pressure tactics to rush your decision or payment.")
        reasons_te.append("మీరు త్వరగా నిర్ణయం లేదా చెల్లింపు చేసేలా అత్యవసర ఒత్తిడి వ్యూహాలను ఉపయోగిస్తోంది.")

    # 6. Guaranteed selection without real evaluation
    guaranteed_selection_detected = bool(
        re.search(
            r"\b(100%\s*(?:job|placement)\s*guarantee|selected\s+without\s+interview|no\s+interview\s+required|direct\s+joining\s+on\s+payment)\b",
            lower,
        )
    )
    if guaranteed_selection_detected:
        score += 25
        reasons_en.append("Claims guaranteed selection or direct joining without standard interview screening.")
        reasons_te.append("సాధారణ ఇంటర్వ్యూ ప్రక్రియ లేకుండానే 100% ఉద్యోగ హామీ లేదా డైరెక్ట్ జాయినింగ్ అని పేర్కొంటోంది.")

    # 6b. Unrealistic salary or part-time internship promises
    unrealistic_promise_detected = bool(
        re.search(
            r"(?:earn\s+(?:rs\.?|inr|₹|\$)\s*(?:[2-9]\d{4,}|\d{2,3},?\d{3})\s*(?:per\s+(?:week|day)|weekly|daily)|"
            r"(?:stipend|salary)\s+(?:of\s+)?(?:rs\.?|inr|₹)\s*(?:[6-9]\d,?\d{3}|[1-9]\d{5,})\s*(?:per\s+month|/month)?\s*(?:for\s+part\s*time|no\s+experience|work\s+1\s*hour))",
            lower,
        )
    )
    if unrealistic_promise_detected:
        score += 22
        reasons_en.append("Promises unusually high or unrealistic stipend/income for minimal effort or part-time work.")
        reasons_te.append("తక్కువ శ్రమ లేదా పార్ట్-టైమ్ పనికి అసాధారణంగా ఎక్కువ జీతం/స్టైపెండ్ హామీ ఇస్తోంది.")

    # 7. Suspicious attachment inspection
    raw_att_names = [a.strip() for a in (attachment_names or []) if a and a.strip()]
    suspicious_attachments = [
        name
        for name in raw_att_names
        if name.lower().endswith(DANGEROUS_ATTACHMENT_EXTENSIONS) or name.lower().endswith(PHISHING_HTML_EXTENSIONS)
    ]
    if any(name.lower().endswith(DANGEROUS_ATTACHMENT_EXTENSIONS) for name in suspicious_attachments):
        score += 45
        reasons_en.append("Includes an executable, script, or installer attachment (.exe/.apk/.js/.bat) disguised in a recruitment email.")
        reasons_te.append("ఉద్యోగ ఇమెయిల్‌లో ప్రమాదకరమైన అటాచ్‌మెంట్ (.exe/.apk/.js/.bat) జతచేయబడింది.")
    elif suspicious_attachments:
        score += 24
        reasons_en.append("Includes an HTML attachment, a common method used for fake login or credential harvesting forms.")
        reasons_te.append("నకిలీ లాగిన్ పేజీల కోసం తరచుగా ఉపయోగించే HTML అటాచ్‌మెంట్ జతచేయబడింది.")

    # 8. Conversation thread history context
    thread_followup_detected = prior_thread_alerts_count > 0 and prior_thread_max_risk >= 45
    if thread_followup_detected:
        score += 15
        reasons_en.append("This message is a follow-up in an email thread that already triggered a recruitment risk alert.")
        reasons_te.append("ఇప్పటికే ప్రమాద హెచ్చరిక వచ్చిన ఇమెయిల్ సంభాషణలో భాగంగా ఈ సందేశం వచ్చింది.")

    # 9. Company / Domain mismatch
    if company_ver.domain_mismatch:
        score += 28
        reasons_en.append("Sender email domain does not match an official corporate domain for the claimed organization.")
        reasons_te.append("పంపినవారి ఇమెయిల్ డొమైన్ పేర్కొన్న సంస్థ యొక్క అధికారిక డొమైన్‌తో సరిపోలడం లేదు.")
    elif company_ver.status == "Unverified":
        score += 12
        reasons_en.append("Sender organization domain could not be independently verified through public checks.")
        reasons_te.append("పంపినవారి సంస్థ డొమైన్‌ను పబ్లిక్ తనిఖీల ద్వారా స్వతంత్రంగా నిర్ధారించలేకపోయాము.")

    # Optional external NLP/LLM enhancement if configured
    analysis_mode = "contextual_rules"
    llm_result = _optional_llm_enrichment(subject, sender_email, body)
    if llm_result:
        analysis_mode = "contextual_rules+llm"
        delta = max(-10, min(20, int(llm_result.get("additional_score_delta", 0))))
        score += delta
        extra_en = (llm_result.get("extra_reason_en") or "").strip()
        extra_te = (llm_result.get("extra_reason_te") or "").strip()
        if extra_en:
            reasons_en.append(extra_en)
            reasons_te.append(extra_te or extra_en)

    score = max(0, min(100, score))

    if score >= 70:
        risk_category = "High Risk"
        rec_en = "Do NOT pay any fee, click suspicious links, or share personal/banking details. Verify directly on the company's official website and report if fraudulent."
        rec_te = "ఎలాంటి ఫీజు చెల్లించవద్దు, అనుమానాస్పద లింక్‌లను క్లిక్ చేయవద్దు మరియు బ్యాంకింగ్/OTP వివరాలు పంచుకోవద్దు. కంపెనీ అధికారిక వెబ్‌సైట్‌లో నేరుగా ధృవీకరించండి."
    elif score >= 45:
        risk_category = "Suspicious"
        rec_en = "Treat this message with caution. Confirm the recruiter's identity via the official company careers page or your college placement cell before responding."
        rec_te = "ఈ సందేశాన్ని జాగ్రత్తగా పరిశీలించండి. స్పందించే ముందు కంపెనీ అధికారిక కెరీర్స్ పేజీ లేదా మీ కళాశాల ప్లేస్‌మెంట్ సెల్ ద్వారా ధృవీకరించండి."
    elif score >= 20:
        risk_category = "Needs Verification"
        rec_en = "No payment demand was found, but independent verification is still needed. Check the official company portal before sharing documents."
        rec_te = "డబ్బు చెల్లింపు అభ్యర్థన కనబడకపోయినా, పత్రాలు పంపే ముందు సంస్థ యొక్క అధికారిక పోర్టల్‌లో స్వతంత్రంగా నిర్ధారించుకోండి."
    else:
        risk_category = "No Major Red Flags Found"
        rec_en = "No major scam indicators were detected in this scan, though NEXORA never certifies an offer automatically. Always confirm through official company channels."
        rec_te = "ఈ స్కాన్‌లో ప్రధాన మోసపూరిత సంకేతాలు కనిపించలేదు, అయినప్పటికీ NEXORA ఏ ఆఫర్‌నూ స్వయంగా ధృవీకరించదు. ఎల్లప్పుడూ అధికారిక మార్గాల ద్వారా నిర్ధారించుకోండి."

    if not reasons_en:
        reasons_en.append("No upfront fee demands, OTP requests, or obvious domain impersonation markers were detected.")
        reasons_te.append("ముందస్తు ఫీజు డిమాండ్లు, OTP అభ్యర్థనలు లేదా స్పష్టమైన డొమైన్ నకిలీ సంకేతాలు గుర్తించబడలేదు.")

    explanation_en = (
        f"NEXORA Risk Assessment: {risk_category} (indicative score {score} out of 100). "
        f"Reasons: {' '.join(reasons_en)} "
        f"Company verification status: {company_ver.status}. "
        f"Recommended action: {rec_en}"
    )
    explanation_te = (
        f"NEXORA ప్రమాద అంచనా: {risk_category} (సూచిక స్కోరు 100లో {score}). "
        f"కారణాలు: {' '.join(reasons_te)} "
        f"కంపెనీ ధృవీకరణ స్థితి: {company_ver.status}. "
        f"సిఫార్సు చేసిన చర్య: {rec_te}"
    )

    opportunity_details = extract_opportunity_details(
        subject=subject,
        body=combined_body,
        claimed_company=company_ver.claimed_company,
        links=links,
    )

    return AIAnalysisOutput(
        risk_category=risk_category,
        risk_score=score,
        reasons_en=reasons_en,
        reasons_te=reasons_te,
        recommended_action_en=rec_en,
        recommended_action_te=rec_te,
        explanation_en=explanation_en,
        explanation_te=explanation_te,
        analysis_mode=analysis_mode,
        company_verification=company_ver,
        signal_details={
            "fee_request_detected": fee_detected,
            "payment_channel_detected": payment_channel_detected,
            "credential_request_detected": credential_request_detected,
            "suspicious_links": suspicious_links[:10],
            "detected_links_count": len(links),
            "attachment_names": raw_att_names[:10],
            "suspicious_attachments": suspicious_attachments[:10],
            "urgency_detected": urgency_detected,
            "guaranteed_selection_detected": guaranteed_selection_detected,
            "unrealistic_promise_detected": unrealistic_promise_detected,
            "domain_mismatch_detected": company_ver.domain_mismatch,
            "thread_followup_detected": thread_followup_detected,
        },
        opportunity_details=opportunity_details,
    )
