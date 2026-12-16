import html
import smtplib
import ssl
from email.message import EmailMessage
from typing import Optional, Tuple

import httpx

from app.config import get_settings


def _send_via_resend_https(
    api_key: str,
    from_name: str,
    from_email: str,
    to_email: str,
    subject: str,
    plain_body: str,
    html_body: Optional[str],
) -> Tuple[bool, Optional[str]]:
    """Send email over HTTPS port 443 via Resend Email API (works on Render Free Tier)."""
    sender_header = f"{from_name or 'NEXORA Protection'} <{from_email}>"
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": sender_header,
                    "to": [to_email],
                    "subject": subject,
                    "text": plain_body,
                    "html": html_body or plain_body,
                },
            )
        if resp.status_code in (200, 201, 202):
            return True, None
        return False, f"Resend API delivery error ({resp.status_code}): {resp.text[:220]}"
    except Exception as exc:
        return False, f"Resend API delivery error: {str(exc)}"


def _send_via_brevo_https(
    api_key: str,
    from_name: str,
    from_email: str,
    to_email: str,
    subject: str,
    plain_body: str,
    html_body: Optional[str],
) -> Tuple[bool, Optional[str]]:
    """Send email over HTTPS port 443 via Brevo API (bypasses Render Free Tier SMTP port blocks)."""
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": api_key,
                    "accept": "application/json",
                    "content-type": "application/json",
                },
                json={
                    "sender": {"name": from_name or "NEXORA Protection", "email": from_email},
                    "to": [{"email": to_email}],
                    "subject": subject,
                    "textContent": plain_body,
                    "htmlContent": html_body or plain_body,
                },
            )
        if resp.status_code in (200, 201, 202):
            return True, None
        return False, f"Email API delivery error ({resp.status_code}): {resp.text[:200]}"
    except Exception as exc:
        return False, f"Email API delivery error: {str(exc)}"


def send_smtp_email(
    to_email: str,
    subject: str,
    plain_body: str,
    html_body: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Send a real email via configured HTTPS Email API (Resend / Brevo) or SMTP server.
    Never simulates or fakes delivery if email settings are missing.
    """
    settings = get_settings()
    if not settings.smtp_configured:
        return (
            False,
            "Email delivery is not configured. Set RESEND_API_KEY, BREVO_API_KEY, or SMTP_* variables.",
        )

    from_email = settings.SMTP_FROM_EMAIL.strip() or settings.SMTP_USERNAME.strip()
    if settings.RESEND_API_KEY.strip():
        resend_sender = settings.RESEND_FROM_EMAIL.strip() or from_email
        return _send_via_resend_https(
            api_key=settings.RESEND_API_KEY.strip(),
            from_name=settings.SMTP_FROM_NAME,
            from_email=resend_sender,
            to_email=to_email,
            subject=subject,
            plain_body=plain_body,
            html_body=html_body,
        )

    if settings.BREVO_API_KEY.strip():
        return _send_via_brevo_https(
            api_key=settings.BREVO_API_KEY.strip(),
            from_name=settings.SMTP_FROM_NAME,
            from_email=from_email,
            to_email=to_email,
            subject=subject,
            plain_body=plain_body,
            html_body=html_body,
        )
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.SMTP_FROM_NAME} <{from_email}>"
    msg["To"] = to_email
    msg.set_content(plain_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        context = ssl.create_default_context()
        if settings.SMTP_PORT == 465 and not settings.SMTP_USE_TLS:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, context=context, timeout=15) as server:
                if settings.SMTP_USERNAME:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                server.ehlo()
                if settings.SMTP_USE_TLS:
                    server.starttls(context=context)
                    server.ehlo()
                if settings.SMTP_USERNAME:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
        return True, None
    except Exception as exc:
        return False, f"SMTP delivery error: {str(exc)}"


def send_guardian_invitation_email(
    guardian_email: str,
    guardian_name: str,
    student_name: str,
    relationship: str,
    accept_url: str,
) -> Tuple[bool, Optional[str]]:
    subject = f"NEXORA Guardian Invitation from {student_name}"
    plain_body = (
        f"Hello {guardian_name},\n\n"
        f"{student_name} has invited you to be their trusted Guardian ({relationship}) on NEXORA, "
        f"a student recruitment scam protection platform.\n\n"
        f"With {student_name}'s consent, you will only receive high-risk recruitment scam alert summaries "
        f"to help protect them from fraudulent job or internship offers. You will NEVER receive access "
        f"to their private email inbox or conversations.\n\n"
        f"To accept this invitation, please open the link below (valid for 72 hours):\n"
        f"{accept_url}\n\n"
        f"If you did not expect this invitation, you may safely ignore this email.\n\n"
        f"- NEXORA Protection Team"
    )
    safe_guardian = html.escape(guardian_name)
    safe_student = html.escape(student_name)
    safe_relationship = html.escape(relationship)
    safe_url = html.escape(accept_url, quote=True)
    html_body = f"""
    <div style="font-family:Segoe UI,Arial,sans-serif;background:#070b14;color:#e2e8f0;padding:24px;border-radius:12px;">
      <h2 style="color:#38bdf8;margin-top:0;">NEXORA Guardian Protection Invitation</h2>
      <p>Hello <strong>{safe_guardian}</strong>,</p>
      <p><strong>{safe_student}</strong> has invited you to act as their trusted Guardian (<em>{safe_relationship}</em>) on NEXORA.</p>
      <p>With student consent, NEXORA shares only high-risk recruitment scam alert summaries. Your access never includes their private inbox or personal emails.</p>
      <p style="margin:24px 0;">
        <a href="{safe_url}" style="background:#0284c7;color:#ffffff;padding:12px 22px;text-decoration:none;border-radius:8px;font-weight:600;">
          Accept Guardian Invitation
        </a>
      </p>
      <p style="font-size:12px;color:#94a3b8;">This secure link expires in 72 hours. If you did not expect this, you can ignore this message.</p>
    </div>
    """
    return send_smtp_email(guardian_email, subject, plain_body, html_body)


def send_guardian_high_risk_summary(
    guardian_email: str,
    guardian_name: str,
    student_name: str,
    claimed_company: str,
    risk_score: int,
    summary_text: str,
) -> Tuple[bool, Optional[str]]:
    subject = f"NEXORA High-Risk Recruitment Alert Summary for {student_name}"
    plain_body = (
        f"Hello {guardian_name},\n\n"
        f"NEXORA detected a High-Risk recruitment message targeting {student_name}.\n\n"
        f"Claimed Organization: {claimed_company or 'Unspecified'}\n"
        f"Indicative Risk Score: {risk_score}/100\n"
        f"Summary: {summary_text}\n\n"
        f"Recommended Action: Advise {student_name} not to pay any registration/security fees "
        f"or share OTPs, passwords, or banking details.\n\n"
        f"(Sent with student consent. Private email contents are never shared.)\n"
        f"- NEXORA Protection"
    )
    return send_smtp_email(guardian_email, subject, plain_body)


def send_password_reset_email(
    to_email: str,
    full_name: str,
    reset_url: str,
) -> Tuple[bool, Optional[str]]:
    subject = "NEXORA Password Reset Request"
    plain_body = (
        f"Hello {full_name},\n\n"
        f"We received a request to reset your NEXORA account password.\n\n"
        f"Open this link to choose a new password (valid for 30 minutes):\n"
        f"{reset_url}\n\n"
        f"If you did not request a password reset, please ignore this email.\n\n"
        f"- NEXORA Security"
    )
    return send_smtp_email(to_email, subject, plain_body)
