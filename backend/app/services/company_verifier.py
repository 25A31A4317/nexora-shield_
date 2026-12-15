import ipaddress
import re
import socket
from dataclasses import dataclass
from typing import List, Optional, Tuple
from urllib.parse import urlparse

import dns.resolver
import httpx

FREE_WEBMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.co.in",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "icloud.com",
    "rediffmail.com",
    "proton.me",
    "protonmail.com",
    "aol.com",
    "zoho.com",
}

WELL_KNOWN_BRAND_DOMAINS = {
    "google": ["google.com"],
    "microsoft": ["microsoft.com"],
    "amazon": ["amazon.com", "amazon.jobs", "amazon.in"],
    "tcs": ["tcs.com"],
    "tata consultancy": ["tcs.com"],
    "infosys": ["infosys.com"],
    "wipro": ["wipro.com"],
    "accenture": ["accenture.com"],
    "cognizant": ["cognizant.com"],
    "capgemini": ["capgemini.com"],
    "deloitte": ["deloitte.com"],
    "ibm": ["ibm.com"],
    "oracle": ["oracle.com"],
    "flipkart": ["flipkart.com"],
    "zoho": ["zohocorp.com", "zoho.com"],
}


@dataclass
class CompanyVerificationResult:
    status: str  # "Verified Checks" | "Mismatch Found" | "Unverified" | "Information Unavailable"
    claimed_company: str
    sender_domain: str
    details_en: List[str]
    details_te: List[str]
    domain_mismatch: bool


def extract_domain(email_addr: str) -> str:
    if not email_addr or "@" not in email_addr:
        return ""
    return email_addr.split("@", 1)[1].strip().lower().strip(">")


def extract_claimed_company(subject: str, sender_name: str, body: str) -> str:
    combined = f"{sender_name} {subject} {body[:600]}"
    # Look for explicit patterns like "offer from X", "internship at X", "X HR Team"
    patterns = [
        r"(?:offer|internship|interview|position|recruitment)\s+(?:at|from|with)\s+([A-Z][A-Za-z0-9&\.\-\s]{2,40})",
        r"([A-Z][A-Za-z0-9&\.\-]{2,35})\s+(?:HR|Talent|Recruitment|Careers|Hiring)\s+Team",
    ]
    for pattern in patterns:
        match = re.search(pattern, combined)
        if match:
            candidate = match.group(1).strip(" .,-:")
            if len(candidate) >= 2 and candidate.lower() not in {"the", "our", "your", "this"}:
                return candidate
    if sender_name:
        cleaned = re.sub(r"\b(hr|recruitment|careers|team|hiring|admin)\b", "", sender_name, flags=re.I).strip(" -|")
        if len(cleaned) >= 2:
            return cleaned
    return ""


def _is_public_hostname(hostname: str) -> bool:
    if not hostname or hostname in {"localhost", "127.0.0.1", "::1"}:
        return False
    try:
        infos = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
            ):
                return False
        return True
    except Exception:
        return False


def _check_dns_mx(domain: str) -> bool:
    try:
        resolver = dns.resolver.Resolver()
        resolver.lifetime = 2.5
        answers = resolver.resolve(domain, "MX")
        return len(answers) > 0
    except Exception:
        return False


def _check_public_website_and_careers(domain: str) -> Tuple[bool, bool]:
    """
    Safely check whether https://<domain> responds and whether a /careers path exists.
    Only probes public domains; never guarantees legitimacy on its own.
    """
    if not _is_public_hostname(domain):
        return False, False
    website_ok = False
    careers_ok = False
    try:
        with httpx.Client(timeout=3.5, follow_redirects=True, max_redirects=3) as client:
            resp = client.head(f"https://{domain}")
            if resp.status_code < 400:
                website_ok = True
            else:
                resp_get = client.get(f"https://{domain}")
                website_ok = resp_get.status_code < 400
            if website_ok:
                for path in ("/careers", "/jobs"):
                    try:
                        c_resp = client.head(f"https://{domain}{path}")
                        if c_resp.status_code < 400:
                            careers_ok = True
                            break
                    except Exception:
                        continue
    except Exception:
        pass
    return website_ok, careers_ok


def verify_company_context(
    sender_email: str,
    sender_name: str,
    subject: str,
    body: str,
    links: List[str],
    perform_network_checks: bool = True,
) -> CompanyVerificationResult:
    sender_domain = extract_domain(sender_email)
    claimed_company = extract_claimed_company(subject, sender_name, body)

    details_en: List[str] = []
    details_te: List[str] = []

    if not sender_domain:
        return CompanyVerificationResult(
            status="Information Unavailable",
            claimed_company=claimed_company,
            sender_domain="",
            details_en=["Sender email domain could not be extracted from message headers."],
            details_te=["సందేశం హెడర్ల నుండి పంపినవారి ఇమెయిల్ డొమైన్‌ను గుర్తించలేకపోయాము."],
            domain_mismatch=False,
        )

    details_en.append(f"Checked sender domain: {sender_domain}")
    details_te.append(f"పంపినవారి డొమైన్ పరిశీలించబడింది: {sender_domain}")

    if claimed_company:
        details_en.append(f"Detected claimed organization name: {claimed_company}")
        details_te.append(f"పేర్కొన్న సంస్థ పేరు: {claimed_company}")
    else:
        details_en.append("No clear organization name was identified in the message.")
        details_te.append("సందేశంలో స్పష్టమైన సంస్థ పేరు కనబడలేదు.")

    # 1. Free webmail check
    if sender_domain in FREE_WEBMAIL_DOMAINS:
        details_en.append(
            f"Sender uses a public free email provider ({sender_domain}) instead of an official corporate domain."
        )
        details_te.append(
            f"పంపినవారు అధికారిక కంపెనీ డొమైన్‌కు బదులుగా ఉచిత పబ్లిక్ ఇమెయిల్ ({sender_domain}) ఉపయోగిస్తున్నారు."
        )
        return CompanyVerificationResult(
            status="Mismatch Found",
            claimed_company=claimed_company,
            sender_domain=sender_domain,
            details_en=details_en,
            details_te=details_te,
            domain_mismatch=True,
        )

    # 2. Brand impersonation mismatch check
    lowered_claim = f"{claimed_company} {subject} {sender_name}".lower()
    for brand, official_domains in WELL_KNOWN_BRAND_DOMAINS.items():
        if brand in lowered_claim and not any(
            sender_domain == d or sender_domain.endswith("." + d) for d in official_domains
        ):
            details_en.append(
                f"Message references '{brand.title()}', but sender domain '{sender_domain}' does not match official domains ({', '.join(official_domains)})."
            )
            details_te.append(
                f"సందేశం '{brand.title()}' పేరును పేర్కొంటోంది, కానీ పంపినవారి డొమైన్ '{sender_domain}' అధికారిక డొమైన్లతో సరిపోలడం లేదు."
            )
            return CompanyVerificationResult(
                status="Mismatch Found",
                claimed_company=claimed_company or brand.title(),
                sender_domain=sender_domain,
                details_en=details_en,
                details_te=details_te,
                domain_mismatch=True,
            )

    # 3. Link domain consistency check
    link_domains = []
    for url in links[:5]:
        try:
            parsed = urlparse(url)
            if parsed.hostname:
                link_domains.append(parsed.hostname.lower())
        except Exception:
            continue
    if link_domains:
        details_en.append(f"Checked embedded link domains: {', '.join(sorted(set(link_domains)))}")
        details_te.append(f"సందేశంలోని లింక్ డొమైన్లు పరిశీలించబడ్డాయి: {', '.join(sorted(set(link_domains)))}")

    # 4. Live DNS MX & public website checks (safe, never assumes genuine purely from having a site)
    if not perform_network_checks:
        details_en.append("Live DNS/website lookup was skipped; sender domain format appears corporate.")
        details_te.append("లైవ్ DNS/వెబ్‌సైట్ తనిఖీ నిర్వహించబడలేదు; డొమైన్ కార్పొరేట్ ఆకృతిలో ఉంది.")
        return CompanyVerificationResult(
            status="Unverified",
            claimed_company=claimed_company,
            sender_domain=sender_domain,
            details_en=details_en,
            details_te=details_te,
            domain_mismatch=False,
        )

    has_mx = _check_dns_mx(sender_domain)
    website_ok, careers_ok = _check_public_website_and_careers(sender_domain)

    details_en.append(f"DNS mail exchange (MX) record found: {'Yes' if has_mx else 'No'}")
    details_te.append(f"DNS మెయిల్ (MX) రికార్డు ఉంది: {'అవును' if has_mx else 'లేదు'}")

    if website_ok:
        details_en.append(f"Public HTTPS website reachable at https://{sender_domain}")
        details_te.append(f"https://{sender_domain} వద్ద పబ్లిక్ HTTPS వెబ్‌సైట్ అందుబాటులో ఉంది")
    else:
        details_en.append(f"Could not verify a public HTTPS website at https://{sender_domain}")
        details_te.append(f"https://{sender_domain} వద్ద పబ్లిక్ వెబ్‌సైట్ నిర్ధారించబడలేదు")

    if careers_ok:
        details_en.append("Public careers/jobs page path responded on the domain.")
        details_te.append("డొమైన్‌లో పబ్లిక్ కెరీర్స్/జాబ్స్ పేజీ ప్రతిస్పందించింది.")

    if has_mx and website_ok:
        details_en.append(
            "Note: Domain technical checks passed, but students should still confirm offers directly on the company's official portal."
        )
        details_te.append(
            "గమనిక: డొమైన్ సాంకేతిక తనిఖీలు పూర్తయ్యాయి, అయినప్పటికీ విద్యార్థులు అధికారిక పోర్టల్ ద్వారా ఆఫర్‌ను స్వయంగా నిర్ధారించుకోవాలి."
        )
        return CompanyVerificationResult(
            status="Verified Checks",
            claimed_company=claimed_company,
            sender_domain=sender_domain,
            details_en=details_en,
            details_te=details_te,
            domain_mismatch=False,
        )

    return CompanyVerificationResult(
        status="Unverified",
        claimed_company=claimed_company,
        sender_domain=sender_domain,
        details_en=details_en,
        details_te=details_te,
        domain_mismatch=False,
    )
