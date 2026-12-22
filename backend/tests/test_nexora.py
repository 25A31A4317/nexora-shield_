import base64
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

# Ensure backend package is importable and use an isolated test database
BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

TEST_DB_PATH = BACKEND_ROOT / "test_nexora.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["SECRET_KEY"] = "test-secret-key-for-nexora-suite-min-32-chars"
for _isolated_key in (
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "GMAIL_PUBSUB_TOPIC",
    "GMAIL_PUBSUB_VERIFICATION_TOKEN",
    "SMTP_HOST",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_FROM_EMAIL",
    "RESEND_API_KEY",
    "RESEND_FROM_EMAIL",
    "BREVO_API_KEY",
    "AI_API_KEY",
    "GEMINI_API_KEY",
    "ADMIN_EMAIL",
    "ADMIN_PASSWORD",
    "VAPID_PUBLIC_KEY",
    "VAPID_PRIVATE_KEY",
):
    os.environ[_isolated_key] = ""

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.models import GmailConnection, User, UserPreference  # noqa: E402
from app.services.ai_analyzer import analyze_recruitment_email, classify_recruitment_relevance  # noqa: E402
from app.services.gmail_service import process_raw_gmail_message  # noqa: E402
from app.services.security import hash_password, sign_oauth_state, verify_oauth_state  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


client = TestClient(app)


def register_and_login(full_name: str, email: str, password: str = "StrongPass123"):
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
    )
    assert reg.status_code == 201
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    data = login.json()
    return data["access_token"], data["user"]


def test_01_protected_routes_require_auth():
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/alerts").status_code == 401
    assert client.get("/api/gmail/status").status_code == 401
    assert client.get("/api/guardian").status_code == 401


def test_02_registration_duplicate_and_login_errors():
    r1 = client.post(
        "/api/auth/register",
        json={
            "full_name": "Kiran Reddy",
            "email": "kiran@example.edu",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert r1.status_code == 201

    # Duplicate email prevented
    r_dup = client.post(
        "/api/auth/register",
        json={
            "full_name": "Kiran Reddy",
            "email": "kiran@example.edu",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert r_dup.status_code == 409

    # Wrong password returns exact message
    r_bad_pw = client.post(
        "/api/auth/login",
        json={"email": "kiran@example.edu", "password": "WrongPassword"},
    )
    assert r_bad_pw.status_code == 401
    assert r_bad_pw.json()["detail"] == "Invalid email or password"

    # Unregistered email offers Create Account code
    r_missing = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.edu", "password": "Password123"},
    )
    assert r_missing.status_code == 404
    assert r_missing.json()["code"] == "ACCOUNT_NOT_FOUND"


def test_03_forgot_and_reset_password_flow():
    # Without SMTP configured, must honestly return 503 instead of faking email send
    r_no_smtp = client.post("/api/auth/forgot-password", json={"email": "kiran@example.edu"})
    assert r_no_smtp.status_code == 503

    captured = {}

    def fake_send_reset(to_email, full_name, reset_url):
        captured["reset_url"] = reset_url
        return True, None

    with patch.dict(os.environ, {"SMTP_HOST": "smtp.test.local", "SMTP_FROM_EMAIL": "noreply@nexora.test"}):
        get_settings.cache_clear()
        with patch("app.routers.auth.send_password_reset_email", side_effect=fake_send_reset):
            r_ok = client.post("/api/auth/forgot-password", json={"email": "kiran@example.edu"})
            assert r_ok.status_code == 200

    get_settings.cache_clear()
    token = captured["reset_url"].split("token=")[1]
    r_reset = client.post(
        "/api/auth/reset-password",
        json={
            "token": token,
            "new_password": "NewStrongPass99",
            "confirm_password": "NewStrongPass99",
        },
    )
    assert r_reset.status_code == 200

    r_login_new = client.post(
        "/api/auth/login",
        json={"email": "kiran@example.edu", "password": "NewStrongPass99"},
    )
    assert r_login_new.status_code == 200


def test_04_mandatory_profile_persistence_and_greeting():
    token, user = register_and_login("Divya Rao", "divya@example.edu")
    assert user["profile_completed"] is False

    headers = {"Authorization": f"Bearer {token}"}
    profile_payload = {
        "full_name": "Divya Sri Rao",
        "email": "divya@example.edu",
        "phone_number": "+91 9876543210",
        "college_name": "JNTU College of Engineering",
        "university_name": "JNTUH",
        "department": "Computer Science",
        "course": "B.Tech",
        "year_of_study": "3rd Year",
        "student_id": "22CS1042",
    }
    save_res = client.put("/api/profile", json=profile_payload, headers=headers)
    assert save_res.status_code == 200
    assert save_res.json()["profile_completed"] is True
    assert save_res.json()["full_name"] == "Divya Sri Rao"

    dash = client.get("/api/dashboard", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["student_full_name"] == "Divya Sri Rao"

    # Preferences persistence (English <-> Telugu)
    pref_res = client.put(
        "/api/profile/preferences",
        json={"ui_language": "te", "voice_language": "te"},
        headers=headers,
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["ui_language"] == "te"
    assert pref_res.json()["voice_language"] == "te"


def test_05_separate_student_accounts_isolation():
    token_a, _ = register_and_login("Student Alpha", "alpha@example.edu")
    token_b, _ = register_and_login("Student Beta", "beta@example.edu")

    dash_a = client.get("/api/dashboard", headers={"Authorization": f"Bearer {token_a}"}).json()
    dash_b = client.get("/api/dashboard", headers={"Authorization": f"Bearer {token_b}"}).json()
    assert dash_a["student_full_name"] == "Student Alpha"
    assert dash_b["student_full_name"] == "Student Beta"


def test_06_relevance_filtering_ai_analysis_and_company_verification():
    # Promotional shopping email should be ignored
    rel_promo, _ = classify_recruitment_relevance(
        subject="Flash Sale 50% off Sneakers",
        sender_name="ShopKart",
        sender_email="deals@shopkart.com",
        body="Use coupon code SAVE50. Unsubscribe from this newsletter.",
        label_ids=["CATEGORY_PROMOTIONS"],
    )
    assert rel_promo is False

    # Genuine internship scam email should be detected as relevant & High Risk
    rel_scam, _ = classify_recruitment_relevance(
        subject="Urgent: Internship Offer Letter from Google India",
        sender_name="HR Team",
        sender_email="hr.google.offers@gmail.com",
        body="Congratulations! Selected without interview. Pay Rs 1500 registration fee via UPI within 2 hours.",
        label_ids=["INBOX"],
    )
    assert rel_scam is True

    scam_analysis = analyze_recruitment_email(
        subject="Urgent: Internship Offer Letter from Google India",
        sender_name="HR Team",
        sender_email="hr.google.offers@gmail.com",
        body="Selected without interview. Pay Rs 1500 registration fee via UPI within 2 hours at http://bit.ly/fakeoffer and share OTP.",
        perform_network_checks=False,
    )
    assert scam_analysis.risk_category == "High Risk"
    assert scam_analysis.risk_score >= 70
    assert scam_analysis.company_verification.status == "Mismatch Found"
    assert len(scam_analysis.reasons_en) >= 3
    assert len(scam_analysis.reasons_te) >= 3

    # Context check: negation "no registration fee" should NOT trigger fee fraud!
    clean_analysis = analyze_recruitment_email(
        subject="Software Intern Interview Schedule",
        sender_name="Campus Talent Team",
        sender_email="talent@acmecorp-careers.example",
        body="We invite you for a technical interview round. There is no registration fee and no security deposit at any stage.",
        perform_network_checks=False,
    )
    assert clean_analysis.risk_category != "High Risk"


def test_07_gmail_pipeline_deduplication_and_oauth_state():
    state = sign_oauth_state(42)
    assert verify_oauth_state(state) == 42
    tampered = ("A" if state[0] != "A" else "B") + state[1:]
    assert verify_oauth_state(tampered) is None
    assert verify_oauth_state(state + "tamper") is None

    token, user = register_and_login("Scanner Student", "scanner@example.edu")
    db = SessionLocal()
    try:
        db_user = db.query(User).filter(User.id == user["id"]).first()
        body_b64 = base64.urlsafe_b64encode(
            b"Congratulations! You have an internship offer letter from Infosys. Pay Rs 2000 training fee via UPI today."
        ).decode("utf-8")
        raw_msg = {
            "id": "gmail-msg-101",
            "threadId": "thread-101",
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": "Infosys HR <infosys.hiring.desk@gmail.com>"},
                    {"name": "Subject", "value": "Internship Offer Letter - Immediate Action"},
                ],
                "mimeType": "text/plain",
                "body": {"data": body_b64},
            },
        }
        with patch("app.services.company_verifier._check_dns_mx", return_value=False):
            alert1 = process_raw_gmail_message(db, db_user, raw_msg)
            # Duplicate message ID must NOT create a second alert
            alert2 = process_raw_gmail_message(db, db_user, raw_msg)
        assert alert1 is not None
        assert alert1.risk_category == "High Risk"
        assert alert2 is None
    finally:
        db.close()

    alerts_res = client.get("/api/alerts", headers={"Authorization": f"Bearer {token}"})
    assert alerts_res.status_code == 200
    assert len(alerts_res.json()) == 1


def test_08_guardian_invite_consent_acceptance_and_disconnect():
    token, _ = register_and_login("Guardian Student", "gstudent@example.edu")
    headers = {"Authorization": f"Bearer {token}"}

    # Consent required
    r_no_consent = client.post(
        "/api/guardian/invite",
        json={
            "guardian_name": "Ramesh",
            "guardian_email": "ramesh@example.com",
            "relationship": "Father",
            "student_consent": False,
        },
        headers=headers,
    )
    assert r_no_consent.status_code == 400

    # Without SMTP configured, must honestly fail (no fake Pending guardian)
    r_no_smtp = client.post(
        "/api/guardian/invite",
        json={
            "guardian_name": "Ramesh",
            "guardian_email": "ramesh@example.com",
            "relationship": "Father",
            "student_consent": True,
        },
        headers=headers,
    )
    assert r_no_smtp.status_code == 503

    captured = {}

    def fake_guardian_mail(guardian_email, guardian_name, student_name, relationship, accept_url):
        captured["accept_url"] = accept_url
        return True, None

    with patch.dict(os.environ, {"SMTP_HOST": "smtp.test.local", "SMTP_FROM_EMAIL": "noreply@nexora.test"}):
        get_settings.cache_clear()
        with patch("app.routers.guardian.send_guardian_invitation_email", side_effect=fake_guardian_mail):
            r_inv = client.post(
                "/api/guardian/invite",
                json={
                    "guardian_name": "Ramesh",
                    "guardian_email": "ramesh@example.com",
                    "relationship": "Father",
                    "student_consent": True,
                },
                headers=headers,
            )
    get_settings.cache_clear()
    assert r_inv.status_code == 201
    guardian_id = r_inv.json()["id"]
    assert r_inv.json()["status"] == "Pending"

    invite_token = captured["accept_url"].split("token=")[1]
    r_acc = client.post("/api/guardian/accept", json={"token": invite_token})
    assert r_acc.status_code == 200
    assert r_acc.json()["status"] == "Accepted"

    r_disc = client.post(f"/api/guardian/{guardian_id}/disconnect", headers=headers)
    assert r_disc.status_code == 200


def test_09_admin_role_protection_and_report_moderation():
    student_token, _ = register_and_login("Regular Student", "regstu@example.edu")
    assert (
        client.get("/api/admin/overview", headers={"Authorization": f"Bearer {student_token}"}).status_code == 403
    )

    # Create admin directly in DB
    db = SessionLocal()
    try:
        admin_user = User(
            full_name="Platform Admin",
            email="admin@nexora.org",
            password_hash=hash_password("AdminPass123"),
            role="admin",
            profile_completed=True,
        )
        db.add(admin_user)
        db.flush()
        db.add(UserPreference(user_id=admin_user.id, ui_language="en", voice_language="en"))
        db.commit()
    finally:
        db.close()

    admin_login = client.post(
        "/api/auth/login", json={"email": "admin@nexora.org", "password": "AdminPass123"}
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["access_token"]

    # Student submits a report
    rep_res = client.post(
        "/api/reports",
        json={
            "reported_company": "FakeTech",
            "reported_domain": "faketech.example",
            "scam_type": "Registration Fee",
            "description": "Asked for Rs 999 registration fee via QR code.",
        },
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert rep_res.status_code == 201
    rep_id = rep_res.json()["id"]

    ov = client.get("/api/admin/overview", headers={"Authorization": f"Bearer {admin_token}"})
    assert ov.status_code == 200
    assert ov.json()["registered_students_count"] >= 1

    mod = client.patch(
        f"/api/admin/reports/{rep_id}",
        json={"moderation_status": "approved", "admin_notes": "Confirmed scam domain"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert mod.status_code == 200
    assert mod.json()["moderation_status"] == "approved"


def test_10_guardian_resend_security_and_expiry():
    from datetime import datetime, timedelta, timezone
    from app.models.models import GuardianConnection

    token_owner, _ = register_and_login("Resend Owner", "resend_owner@example.edu")
    token_other, _ = register_and_login("Other Student", "other_student@example.edu")
    owner_headers = {"Authorization": f"Bearer {token_owner}"}
    other_headers = {"Authorization": f"Bearer {token_other}"}

    captured_urls = []

    def fake_send(guardian_email, guardian_name, student_name, relationship, accept_url):
        captured_urls.append(accept_url)
        return True, None

    with patch.dict(os.environ, {"SMTP_HOST": "smtp.test.local", "SMTP_FROM_EMAIL": "noreply@nexora.test"}):
        get_settings.cache_clear()
        with patch("app.routers.guardian.send_guardian_invitation_email", side_effect=fake_send):
            r_inv = client.post(
                "/api/guardian/invite",
                json={
                    "guardian_name": "Lakshmi",
                    "guardian_email": "lakshmi@example.com",
                    "relationship": "Mother",
                    "student_consent": True,
                },
                headers=owner_headers,
            )
    get_settings.cache_clear()
    assert r_inv.status_code == 201
    inv_data = r_inv.json()
    guardian_id = inv_data["id"]
    # Must NEVER expose raw invitation token or hash in API response
    assert "invitation_token" not in inv_data
    assert "invitation_token_hash" not in inv_data

    first_token = captured_urls[0].split("token=")[1]

    # Unauthorized user cannot resend
    r_unauth = client.post(f"/api/guardian/{guardian_id}/resend", headers=other_headers)
    assert r_unauth.status_code == 404

    # Resending without SMTP must fail honestly (503) and NOT mutate token
    r_no_smtp = client.post(f"/api/guardian/{guardian_id}/resend", headers=owner_headers)
    assert r_no_smtp.status_code == 503

    # Force invitation to Expired in DB, then resend with SMTP configured
    db = SessionLocal()
    try:
        row = db.query(GuardianConnection).filter(GuardianConnection.id == guardian_id).first()
        row.status = "Expired"
        row.token_expires_at = datetime.now(timezone.utc) - timedelta(hours=2)
        db.commit()
    finally:
        db.close()

    with patch.dict(os.environ, {"SMTP_HOST": "smtp.test.local", "SMTP_FROM_EMAIL": "noreply@nexora.test"}):
        get_settings.cache_clear()
        with patch("app.routers.guardian.send_guardian_invitation_email", side_effect=fake_send):
            r_resend = client.post(f"/api/guardian/{guardian_id}/resend", headers=owner_headers)
    get_settings.cache_clear()
    assert r_resend.status_code == 200
    resend_data = r_resend.json()
    assert resend_data["status"] == "Pending"
    assert "invitation_token" not in resend_data
    assert "invitation_token_hash" not in resend_data

    second_token = captured_urls[1].split("token=")[1]
    assert second_token != first_token

    # Old token must no longer be accepted
    assert client.post("/api/guardian/accept", json={"token": first_token}).status_code == 404

    # New token succeeds
    r_accept = client.post("/api/guardian/accept", json={"token": second_token})
    assert r_accept.status_code == 200
    assert r_accept.json()["status"] == "Accepted"

    # Accepted invitation cannot be resent
    with patch.dict(os.environ, {"SMTP_HOST": "smtp.test.local", "SMTP_FROM_EMAIL": "noreply@nexora.test"}):
        get_settings.cache_clear()
        r_after_accept = client.post(f"/api/guardian/{guardian_id}/resend", headers=owner_headers)
    get_settings.cache_clear()
    assert r_after_accept.status_code == 400


def test_11_gmail_attachments_thread_context_pubsub_and_oauth_scopes():
    from app.services.gmail_service import exchange_code_and_connect

    # 1. Attachment processing (text attachment with fee demand + dangerous .exe attachment)
    token, user = register_and_login("Attachment Student", "attstudent@example.edu")
    db = SessionLocal()
    try:
        db_user = db.query(User).filter(User.id == user["id"]).first()
        att_text_b64 = base64.urlsafe_b64encode(
            b"Official Offer Letter. Please pay Rs 2500 refundable security deposit via UPI within 2 hours."
        ).decode("utf-8")
        body_b64 = base64.urlsafe_b64encode(b"Please check the attached document.").decode("utf-8")

        raw_with_att = {
            "id": "gmail-att-201",
            "threadId": "thread-att-201",
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": "Recruiter <jobs@fast-hire-desk.example>"},
                    {"name": "Subject", "value": "Congratulations - Offer Letter Attached"},
                ],
                "mimeType": "multipart/mixed",
                "parts": [
                    {"mimeType": "text/plain", "body": {"data": body_b64}},
                    {
                        "filename": "Offer_Letter.txt",
                        "mimeType": "text/plain",
                        "body": {"data": att_text_b64, "size": 90},
                    },
                    {
                        "filename": "Onboarding_Installer.exe",
                        "mimeType": "application/octet-stream",
                        "body": {"data": base64.urlsafe_b64encode(b"MZ").decode("utf-8"), "size": 2},
                    },
                ],
            },
        }
        with patch("app.services.company_verifier._check_dns_mx", return_value=False):
            with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(False, False)):
                alert1 = process_raw_gmail_message(db, db_user, raw_with_att)
        assert alert1 is not None
        assert alert1.risk_category == "High Risk"
        assert "executable" in alert1.explanation_en.lower()

        # 2. Thread history follow-up context increases awareness
        followup_msg = {
            "id": "gmail-att-202",
            "threadId": "thread-att-201",
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": "Recruiter <jobs@fast-hire-desk.example>"},
                    {"name": "Subject", "value": "Re: Congratulations - Offer Letter Attached"},
                ],
                "mimeType": "text/plain",
                "body": {
                    "data": base64.urlsafe_b64encode(
                        b"Kindly share your offer acceptance and interview confirmation."
                    ).decode("utf-8")
                },
            },
        }
        with patch("app.services.company_verifier._check_dns_mx", return_value=False):
            with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(False, False)):
                alert2 = process_raw_gmail_message(db, db_user, followup_msg)
        assert alert2 is not None
        assert "follow-up in an email thread" in alert2.explanation_en.lower()

        # 3. OAuth missing gmail.readonly scope must be rejected honestly
        class FakeResp:
            def __init__(self, status_code, data):
                self.status_code = status_code
                self._data = data
                self.text = str(data)

            def json(self):
                return self._data

        state = sign_oauth_state(user["id"])
        with patch.dict(
            os.environ,
            {"GOOGLE_CLIENT_ID": "test-client-id", "GOOGLE_CLIENT_SECRET": "test-client-secret"},
        ):
            get_settings.cache_clear()
            with patch("app.services.gmail_service.httpx.Client") as mock_client_cls:
                mock_client = mock_client_cls.return_value.__enter__.return_value
                mock_client.post.return_value = FakeResp(
                    200,
                    {"access_token": "tok", "expires_in": 3600, "scope": "openid email"},
                )
                ok, msg, _ = exchange_code_and_connect(db, "fake-code", state)
                assert ok is False
                assert "read-only" in msg.lower()
        get_settings.cache_clear()
    finally:
        db.close()

    # 4. Pub/Sub webhook token check
    with patch.dict(os.environ, {"GMAIL_PUBSUB_VERIFICATION_TOKEN": "pub-secret"}):
        get_settings.cache_clear()
        r_bad = client.post("/api/gmail/pubsub/webhook?token=wrong", json={})
        assert r_bad.status_code == 403
        payload_b64 = base64.b64encode(b'{"emailAddress":"nobody@gmail.com","historyId":"123"}').decode("utf-8")
        r_ok = client.post("/api/gmail/pubsub/webhook?token=pub-secret", json={"message": {"data": payload_b64}})
        assert r_ok.status_code == 200
    get_settings.cache_clear()


def _build_minimal_pdf(text_content: str) -> bytes:
    """Create a valid minimal PDF 1.4 document with selectable text for pypdf extraction tests."""
    safe = text_content.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(buf)


def test_12_pdf_csv_attachments_sync_pagination_and_high_risk_guardian_email():
    from datetime import datetime, timedelta, timezone
    from app.models.models import GuardianConnection
    from app.services.gmail_service import sync_user_gmail
    from app.services.security import encrypt_secret, hash_token

    token, user = register_and_login("PDF Student", "pdfstudent@example.edu")
    headers = {"Authorization": f"Bearer {token}"}
    db = SessionLocal()
    notified_payloads = []
    try:
        # Accepted guardian with consent
        g = GuardianConnection(
            user_id=user["id"],
            guardian_name="Suresh",
            guardian_email="suresh@example.com",
            relationship_label="Father",
            student_consent=True,
            status="Accepted",
            invitation_token_hash=hash_token("tok-accepted-1"),
            token_expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            delivery_status="sent",
        )
        db.add(g)

        # Connected Gmail with expired access token to test refresh rotation + encrypted storage
        conn = GmailConnection(
            user_id=user["id"],
            gmail_address="pdfstudent@gmail.com",
            encrypted_access_token=encrypt_secret("expired-access"),
            encrypted_refresh_token=encrypt_secret("valid-refresh-token"),
            token_expiry=datetime.now(timezone.utc) - timedelta(minutes=10),
            scopes="https://www.googleapis.com/auth/gmail.readonly",
            scanner_enabled=True,
            status="active",
            history_id="100",
        )
        db.add(conn)
        db.commit()

        assert "valid-refresh-token" not in conn.encrypted_refresh_token

        pdf_bytes = _build_minimal_pdf("Internship Offer Letter pay Rs 1800 registration fee via UPI today")
        pdf_b64 = base64.urlsafe_b64encode(pdf_bytes).decode("utf-8")
        csv_b64 = base64.urlsafe_b64encode(b"step,amount\nsecurity deposit,1500\n").decode("utf-8")

        class MockResp:
            def __init__(self, status_code, data):
                self.status_code = status_code
                self._data = data
                self.text = str(data)

            def json(self):
                return self._data

        def fake_post(url, data=None, **kwargs):
            if "oauth2.googleapis.com/token" in url:
                return MockResp(200, {"access_token": "fresh-access-token", "expires_in": 3600})
            return MockResp(404, {})

        def fake_get(url, headers=None, params=None, **kwargs):
            if url.endswith("/history"):
                if params.get("pageToken") == "page2":
                    return MockResp(200, {"historyId": "102", "history": [{"messagesAdded": [{"message": {"id": "m-csv"}}]}]})
                return MockResp(
                    200,
                    {
                        "historyId": "101",
                        "nextPageToken": "page2",
                        "history": [{"messagesAdded": [{"message": {"id": "m-pdf"}}]}],
                    },
                )
            if url.endswith("/messages/m-pdf"):
                return MockResp(
                    200,
                    {
                        "id": "m-pdf",
                        "threadId": "th-pdf",
                        "labelIds": ["INBOX"],
                        "payload": {
                            "headers": [
                                {"name": "From", "value": "TCS Hiring <tcs.hr.desk@gmail.com>"},
                                {"name": "Subject", "value": "Internship Offer Letter Attached"},
                            ],
                            "mimeType": "multipart/mixed",
                            "parts": [
                                {"mimeType": "text/plain", "body": {"data": base64.urlsafe_b64encode(b"Please see attached PDF.").decode("utf-8")}},
                                {
                                    "filename": "Offer_Letter.pdf",
                                    "mimeType": "application/pdf",
                                    "body": {"attachmentId": "att-pdf-1", "size": len(pdf_bytes)},
                                },
                            ],
                        },
                    },
                )
            if url.endswith("/attachments/att-pdf-1"):
                return MockResp(200, {"data": pdf_b64})
            if url.endswith("/messages/m-csv"):
                return MockResp(
                    200,
                    {
                        "id": "m-csv",
                        "threadId": "th-csv",
                        "labelIds": ["INBOX"],
                        "payload": {
                            "headers": [
                                {"name": "From", "value": "Campus Drive <hr@unknown-portal.example>"},
                                {"name": "Subject", "value": "Interview Schedule Fee Sheet"},
                            ],
                            "mimeType": "multipart/mixed",
                            "parts": [
                                {"mimeType": "text/plain", "body": {"data": base64.urlsafe_b64encode(b"See fee schedule.").decode("utf-8")}},
                                {"filename": "fees.csv", "mimeType": "text/csv", "body": {"data": csv_b64, "size": 32}},
                            ],
                        },
                    },
                )
            return MockResp(404, {})

        def fake_high_risk_mail(**kwargs):
            notified_payloads.append(kwargs)
            return True, None

        with patch.dict(
            os.environ,
            {"GOOGLE_CLIENT_ID": "test-id", "GOOGLE_CLIENT_SECRET": "test-secret"},
        ):
            get_settings.cache_clear()
            with patch("app.services.gmail_service.httpx.Client") as mock_cli_cls:
                mock_cli = mock_cli_cls.return_value.__enter__.return_value
                mock_cli.post.side_effect = fake_post
                mock_cli.get.side_effect = fake_get
                with patch("app.services.company_verifier._check_dns_mx", return_value=False):
                    with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(False, False)):
                        with patch("app.services.gmail_service.send_guardian_high_risk_summary", side_effect=fake_high_risk_mail):
                            ok, msg, new_alerts = sync_user_gmail(db, user["id"])
        get_settings.cache_clear()

        assert ok is True
        assert new_alerts == 2
        assert len(notified_payloads) >= 1
        # Verify guardian email summary is readable prose, not raw JSON array
        assert not notified_payloads[0]["summary_text"].startswith("[")
    finally:
        db.close()

    alerts = client.get("/api/alerts", headers=headers).json()
    assert len(alerts) == 2
    pdf_alert = next(a for a in alerts if a["gmail_message_id"] == "m-pdf")
    assert pdf_alert["risk_category"] == "High Risk"
    assert pdf_alert["guardian_notified"] is True


def test_13_truecaller_style_notifications_and_detailed_analysis():
    # Unauthenticated access must be rejected
    assert client.get("/api/notifications").status_code == 401

    token_owner, owner = register_and_login("Notif Owner", "notif_owner@example.edu")
    token_other, _ = register_and_login("Notif Other", "notif_other@example.edu")
    owner_headers = {"Authorization": f"Bearer {token_owner}"}
    other_headers = {"Authorization": f"Bearer {token_other}"}

    def make_msg(msg_id: str, sender: str, subject: str, body: str):
        return {
            "id": msg_id,
            "threadId": f"th-{msg_id}",
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": sender},
                    {"name": "Subject", "value": subject},
                ],
                "mimeType": "text/plain",
                "body": {"data": base64.urlsafe_b64encode(body.encode("utf-8")).decode("utf-8")},
            },
        }

    db = SessionLocal()
    try:
        db_user = db.query(User).filter(User.id == owner["id"]).first()

        # 1. High-Risk internship email -> RED notification
        high_msg = make_msg(
            "notif-high-1",
            "Fake HR <hr.jobs@gmail.com>",
            "Urgent Internship Offer - Pay Registration Fee",
            "Earn Rs 60,000 per week! Pay Rs 1500 registration fee via UPI within 2 hours at http://bit.ly/paynow.",
        )
        # 2. Suspicious email -> ORANGE notification (no fee, but domain mismatch + urgency)
        med_msg = make_msg(
            "notif-med-1",
            "Talent Desk <recruiter@gmail.com>",
            "Internship Interview Schedule",
            "You are shortlisted for an internship interview. Confirm within 2 hours.",
        )
        # 3. Low-risk email -> GREEN notification (corporate domain verified)
        low_msg = make_msg(
            "notif-low-1",
            "Campus Team <careers@acmecorp.com>",
            "Software Engineering Internship Interview",
            "Thank you for applying for our summer internship. There is no registration fee at any stage.",
        )

        with patch("app.services.company_verifier._check_dns_mx", return_value=True):
            with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(True, True)):
                a_high = process_raw_gmail_message(db, db_user, high_msg)
                # Duplicate sync must NOT create a duplicate notification
                a_high_dup = process_raw_gmail_message(db, db_user, high_msg)
                a_med = process_raw_gmail_message(db, db_user, med_msg)
                a_low = process_raw_gmail_message(db, db_user, low_msg)

        assert a_high is not None and a_high_dup is None
        assert a_med is not None and a_low is not None
    finally:
        db.close()

    res = client.get("/api/notifications", headers=owner_headers)
    assert res.status_code == 200
    payload = res.json()
    assert payload["unread_count"] == 3
    assert payload["high_risk_unread_count"] == 1
    items = payload["items"]
    assert len(items) == 3

    by_msg = {it["gmail_message_id"]: it for it in items}
    assert by_msg["notif-high-1"]["warning_color"] == "RED"
    assert by_msg["notif-high-1"]["risk_level"] == "HIGH_RISK"
    assert by_msg["notif-med-1"]["warning_color"] == "ORANGE"
    assert by_msg["notif-med-1"]["risk_level"] == "SUSPICIOUS"
    assert by_msg["notif-low-1"]["warning_color"] == "GREEN"
    assert by_msg["notif-low-1"]["risk_level"] == "LOW_RISK"

    # Notification previews must not expose raw email body or OAuth tokens
    for it in items:
        assert "body" not in it
        assert "encrypted_access_token" not in it
        assert it["created_at"].endswith("Z")

    # Detailed analysis endpoint works for owner and includes structured signals
    high_alert_id = by_msg["notif-high-1"]["alert_id"]
    detail = client.get(f"/api/alerts/{high_alert_id}", headers=owner_headers)
    assert detail.status_code == 200
    d_json = detail.json()
    assert d_json["risk_score"] >= 70
    assert d_json["signal_details"]["fee_request_detected"] is True
    assert d_json["signal_details"]["unrealistic_promise_detected"] is True
    assert d_json["signal_details"]["urgency_detected"] is True
    assert len(d_json["signal_details"]["suspicious_links"]) >= 1

    # Other user CANNOT access, mark read, clear, or view detailed analysis
    assert client.get(f"/api/alerts/{high_alert_id}", headers=other_headers).status_code == 404
    high_notif_id = by_msg["notif-high-1"]["id"]
    assert client.post(f"/api/notifications/{high_notif_id}/read", headers=other_headers).status_code == 404
    assert client.delete(f"/api/notifications/{high_notif_id}", headers=other_headers).status_code == 404

    # Read / unread & clear flow
    r_read = client.post(f"/api/notifications/{high_notif_id}/read", headers=owner_headers)
    assert r_read.status_code == 200
    assert r_read.json()["is_read"] is True

    after_read = client.get("/api/notifications", headers=owner_headers).json()
    assert after_read["unread_count"] == 2
    assert after_read["high_risk_unread_count"] == 0

    assert client.post("/api/notifications/read-all", headers=owner_headers).status_code == 200
    assert client.get("/api/notifications", headers=owner_headers).json()["unread_count"] == 0

    assert client.delete(f"/api/notifications/{high_notif_id}", headers=owner_headers).status_code == 200
    assert len(client.get("/api/notifications", headers=owner_headers).json()["items"]) == 2

    assert client.delete("/api/notifications", headers=owner_headers).status_code == 200
    assert len(client.get("/api/notifications", headers=owner_headers).json()["items"]) == 0


def test_14_web_push_vapid_subscriptions_risk_filtering_and_cleanup():
    from app.models.models import PushSubscription

    token_a, user_a = register_and_login("Push User A", "push_a@example.edu")
    token_b, user_b = register_and_login("Push User B", "push_b@example.edu")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Unconfigured by default in isolated test env
    cfg_off = client.get("/api/notifications/push/config", headers=headers_a).json()
    assert cfg_off["configured"] is False
    assert cfg_off["vapid_public_key"] is None

    with patch.dict(
        os.environ,
        {
            "VAPID_PUBLIC_KEY": "BTestPublicKeyForNexoraWebPush1234567890",
            "VAPID_PRIVATE_KEY": "TestPrivateKeyNeverExposedInFrontend",
            "VAPID_SUBJECT": "mailto:security@nexora.local",
        },
    ):
        get_settings.cache_clear()

        cfg_on = client.get("/api/notifications/push/config", headers=headers_a).json()
        assert cfg_on["configured"] is True
        assert cfg_on["vapid_public_key"] == "BTestPublicKeyForNexoraWebPush1234567890"
        assert "TestPrivateKeyNeverExposedInFrontend" not in str(cfg_on)

        # Non-HTTPS endpoint rejected
        r_bad_ep = client.post(
            "/api/notifications/push/subscribe",
            json={"endpoint": "http://insecure.example/push", "keys": {"p256dh": "B" * 20, "auth": "A" * 12}},
            headers=headers_a,
        )
        assert r_bad_ep.status_code == 400

        # Subscribe User A device
        r_sub = client.post(
            "/api/notifications/push/subscribe",
            json={
                "endpoint": "https://fcm.googleapis.com/fcm/send/device-user-a",
                "keys": {"p256dh": "B" * 32, "auth": "A" * 16},
            },
            headers=headers_a,
        )
        assert r_sub.status_code == 200
        assert r_sub.json()["subscribed"] is True
        assert r_sub.json()["active_devices_count"] == 1

        # User B should have 0 subscribed devices
        r_status_b = client.get("/api/notifications/push/status", headers=headers_b).json()
        assert r_status_b["subscribed"] is False

        sent_pushes = []

        def fake_webpush(subscription_info, data, vapid_private_key, vapid_claims, ttl=3600):
            sent_pushes.append((subscription_info["endpoint"], json.loads(data)))

        def make_raw(msg_id, sender, subject, body):
            return {
                "id": msg_id,
                "threadId": f"th-{msg_id}",
                "labelIds": ["INBOX"],
                "payload": {
                    "headers": [{"name": "From", "value": sender}, {"name": "Subject", "value": subject}],
                    "mimeType": "text/plain",
                    "body": {"data": base64.urlsafe_b64encode(body.encode("utf-8")).decode("utf-8")},
                },
            }

        db = SessionLocal()
        try:
            db_a = db.query(User).filter(User.id == user_a["id"]).first()
            db_b = db.query(User).filter(User.id == user_b["id"]).first()

            with patch("app.services.push_service.webpush", side_effect=fake_webpush):
                with patch("app.services.company_verifier._check_dns_mx", return_value=True):
                    with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(True, True)):
                        # 1. High-risk email for User A -> triggers RED push with /alerts/<id>
                        a1 = process_raw_gmail_message(
                            db,
                            db_a,
                            make_raw(
                                "push-high-a",
                                "Scam HR <scam@gmail.com>",
                                "Urgent Internship Fee",
                                "Pay Rs 1500 registration fee via UPI within 2 hours.",
                            ),
                        )
                        a1_id = a1.id
                        # Duplicate sync must NOT trigger duplicate push
                        process_raw_gmail_message(
                            db,
                            db_a,
                            make_raw(
                                "push-high-a",
                                "Scam HR <scam@gmail.com>",
                                "Urgent Internship Fee",
                                "Pay Rs 1500 registration fee via UPI within 2 hours.",
                            ),
                        )
                        # 2. Low-risk email for User A -> must NOT trigger push
                        process_raw_gmail_message(
                            db,
                            db_a,
                            make_raw(
                                "push-low-a",
                                "Campus Team <careers@acmecorp.com>",
                                "Summer Internship Update",
                                "Thank you for applying for our internship. There is no registration fee.",
                            ),
                        )
                        # 3. High-risk email for User B (who has 0 subscriptions) -> must NOT push to User A's device
                        process_raw_gmail_message(
                            db,
                            db_b,
                            make_raw(
                                "push-high-b",
                                "Scam HR <scam@gmail.com>",
                                "Urgent Job Offer",
                                "Pay Rs 2000 security deposit via UPI.",
                            ),
                        )
        finally:
            db.close()

        assert len(sent_pushes) == 1
        ep, payload = sent_pushes[0]
        assert ep == "https://fcm.googleapis.com/fcm/send/device-user-a"
        assert payload["risk_level"] == "HIGH_RISK"
        assert payload["warning_color"] == "RED"
        assert payload["url"] == f"/alerts/{a1_id}"

        # Unsubscribe User A
        r_unsub = client.post(
            "/api/notifications/push/unsubscribe",
            json={"endpoint": "https://fcm.googleapis.com/fcm/send/device-user-a"},
            headers=headers_a,
        )
        assert r_unsub.status_code == 200
        assert r_unsub.json()["subscribed"] is False

    get_settings.cache_clear()


def test_15_redesign_offers_profile_resume_and_assistant():
    from app.models.models import GmailConnection
    from app.services.security import encrypt_secret

    token_a, user_a = register_and_login("Redesign Student", "redesign_a@example.edu")
    token_b, _ = register_and_login("Isolated Student", "redesign_b@example.edu")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 1. Update Student Details with skills & interests + resume upload
    r_prof = client.put(
        "/api/profile",
        json={
            "full_name": "Redesign Student",
            "email": "redesign_a@example.edu",
            "phone_number": "9876543210",
            "college_name": "NEXORA Tech College",
            "university_name": "State Tech University",
            "department": "CSE",
            "course": "B.Tech",
            "year_of_study": "3rd Year",
            "student_id": "CS2109",
            "skills": "Python, React, FastAPI",
            "interests": "AI Security, Backend Internships",
        },
        headers=headers_a,
    )
    assert r_prof.status_code == 200
    assert r_prof.json()["skills"] == "Python, React, FastAPI"

    r_res = client.post(
        "/api/profile/resume",
        files={"file": ("student_resume.txt", b"Skills: Python, FastAPI, React\nProject: NEXORA", "text/plain")},
        headers=headers_a,
    )
    assert r_res.status_code == 200
    assert r_res.json()["resume_filename"] == "student_resume.txt"

    # 2. Seed GmailConnection with encrypted secret + scanned internship alert (must NEVER leak secret token)
    db = SessionLocal()
    try:
        db_a = db.query(User).filter(User.id == user_a["id"]).first()
        conn = GmailConnection(
            user_id=db_a.id,
            gmail_address="redesign_a@gmail.com",
            encrypted_access_token=encrypt_secret("SUPER_SECRET_OAUTH_TOKEN_NEVER_LEAK"),
            scanner_enabled=True,
            status="active",
        )
        db.add(conn)
        db.commit()

        raw_msg = {
            "id": "offer-msg-101",
            "threadId": "th-offer-101",
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": "Acme HR <hr@gmail.com>"},
                    {"name": "Subject", "value": "Backend Developer Internship Offer - Acme Cloud"},
                ],
                "mimeType": "text/plain",
                "body": {
                    "data": base64.urlsafe_b64encode(
                        b"Role: Backend Developer Intern\nLocation: Remote\nStipend: Rs. 25,000 per month\nEligibility: B.Tech CSE 3rd Year\nPay Rs. 1500 registration fee via UPI within 2 hours."
                    ).decode("utf-8")
                },
            },
        }
        with patch("app.services.company_verifier._check_dns_mx", return_value=True):
            with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(True, True)):
                alert = process_raw_gmail_message(db, db_a, raw_msg)
                assert alert is not None
    finally:
        db.close()

    # 3. Verify Dashboard extended metrics and /api/offers extraction + filters
    dash = client.get("/api/dashboard", headers=headers_a).json()
    assert dash["total_recruitment_emails"] >= 1
    assert dash["high_risk_count"] >= 1
    assert dash["student_overview"]["college_name"] == "NEXORA Tech College"
    assert len(dash["recent_alerts"]) >= 1
    assert len(dash["recent_opportunities"]) >= 1

    offers = client.get("/api/offers", headers=headers_a).json()
    assert len(offers) >= 1
    assert offers[0]["stipend"] is not None
    assert offers[0]["location"] == "Remote"
    assert "offer-msg-101" in offers[0]["gmail_web_url"]
    assert client.get("/api/offers?risk_category=No%20Major%20Red%20Flags%20Found", headers=headers_a).json() == []

    # 4. Test Nexora AI Assistant (English + Telugu + strict user isolation + no OAuth token leakage)
    chat_en = client.post(
        "/api/assistant/chat",
        json={"message": "Explain my latest high risk alert and gmail token", "language": "en"},
        headers=headers_a,
    )
    assert chat_en.status_code == 200
    body_en = chat_en.json()
    conv_id = body_en["conversation_id"]
    assert "SUPER_SECRET_OAUTH_TOKEN_NEVER_LEAK" not in body_en["assistant_message"]["content"]
    assert "High Risk" in body_en["assistant_message"]["content"]

    chat_te = client.post(
        "/api/assistant/chat",
        json={"conversation_id": conv_id, "message": "నా డాష్‌బోర్డ్ మరియు Gmail స్థితి చెప్పు", "language": "te"},
        headers=headers_a,
    )
    assert chat_te.status_code == 200
    assert "redesign_a@gmail.com" in chat_te.json()["assistant_message"]["content"]

    # User B cannot access or continue User A's conversation
    assert client.get(f"/api/assistant/conversations/{conv_id}", headers=headers_b).status_code == 404
    assert (
        client.post(
            "/api/assistant/chat",
            json={"conversation_id": conv_id, "message": "leak", "language": "en"},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/assistant/conversations/{conv_id}", headers=headers_b).status_code == 404

    # Cleanup resume & clear conversation for User A
    assert client.delete("/api/profile/resume", headers=headers_a).json()["resume_filename"] is None
    assert client.delete("/api/assistant/conversations", headers=headers_a).status_code == 200
    assert client.get("/api/assistant/conversations", headers=headers_a).json() == []


def test_16_recruitment_journeys_and_pdf_offer_verification():
    token_a, user_a = register_and_login("Journey Student", "journey_a@example.edu")
    token_b, _ = register_and_login("Other Student", "journey_b@example.edu")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 1. Invalid file types / fake PDF header rejected
    r_bad_ext = client.post(
        "/api/offers/verify-pdf",
        files={"file": ("offer.exe", b"MZ-not-a-pdf", "application/octet-stream")},
        headers=headers_a,
    )
    assert r_bad_ext.status_code == 400

    r_bad_hdr = client.post(
        "/api/offers/verify-pdf",
        files={"file": ("fake.pdf", b"NOT_A_REAL_PDF_HEADER", "application/pdf")},
        headers=headers_a,
    )
    assert r_bad_hdr.status_code == 400

    # 2. Simulate recruitment journey: corporate domain interview -> personal Gmail payment offer
    db = SessionLocal()
    try:
        db_a = db.query(User).filter(User.id == user_a["id"]).first()
        msg_interview = {
            "id": "j-msg-1",
            "threadId": "th-journey-acme",
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": "Acme HR Team <careers@acmecorp.com>"},
                    {"name": "Subject", "value": "Interview Invitation at Acme Corp"},
                ],
                "mimeType": "text/plain",
                "body": {
                    "data": base64.urlsafe_b64encode(
                        b"We invite you for a technical interview at Acme Corp. No registration fee required."
                    ).decode("utf-8")
                },
            },
        }
        msg_offer_scam = {
            "id": "j-msg-2",
            "threadId": "th-journey-acme",
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": "Acme HR Team <acme.hr.desk@gmail.com>"},
                    {"name": "Subject", "value": "Selected Offer Letter at Acme Corp"},
                ],
                "mimeType": "text/plain",
                "body": {
                    "data": base64.urlsafe_b64encode(
                        b"Congratulations! Pay Rs 2000 security deposit via UPI within 2 hours for Acme Corp offer letter."
                    ).decode("utf-8")
                },
            },
        }
        with patch("app.services.company_verifier._check_dns_mx", return_value=True):
            with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(True, True)):
                a1 = process_raw_gmail_message(db, db_a, msg_interview)
                a2 = process_raw_gmail_message(db, db_a, msg_offer_scam)
                assert a1 is not None and a2 is not None
    finally:
        db.close()

    journeys_a = client.get("/api/offers/journeys", headers=headers_a).json()
    assert len(journeys_a) >= 1
    assert any("personal webmail" in an.lower() or "payment or fee" in an.lower() for j in journeys_a for an in j["anomalies_en"])
    assert client.get("/api/offers/journeys", headers=headers_b).json() == []

    dash_a = client.get("/api/dashboard", headers=headers_a).json()
    assert len(dash_a["recruitment_journeys"]) >= 1

    # 3. Verify High-Risk Offer Letter PDF (extracts text, flags fee/Gmail/urgency, cross-checks Acme alerts)
    scam_pdf = _build_minimal_pdf(
        "Offer Letter from Acme Corp HR Team contact hr.desk@gmail.com Role Python Intern Stipend Rs 25000 per month pay Rs 1800 registration fee via UPI within 2 hours"
    )
    with patch("app.services.company_verifier._check_dns_mx", return_value=True):
        with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(True, True)):
            r_scam = client.post(
                "/api/offers/verify-pdf",
                files={"file": ("Acme_Offer.pdf", scam_pdf, "application/pdf")},
                headers=headers_a,
            )
    assert r_scam.status_code == 200
    scam_data = r_scam.json()
    assert scam_data["has_readable_text"] is True
    assert scam_data["verdict_category"] == "HIGH RISK"
    assert scam_data["risk_score"] >= 70
    assert "does NOT guarantee" in scam_data["disclaimer_en"]

    # 4. Verify Low-Risk PDF returns NO MAJOR RED FLAGS FOUND + honest non-guarantee disclaimer
    clean_pdf = _build_minimal_pdf(
        "Internship Offer at Acme Corp from careers@acmecorp.com Role Software Intern Stipend Rs 20000 per month No registration fee or deposit is required"
    )
    with patch("app.services.company_verifier._check_dns_mx", return_value=True):
        with patch("app.services.company_verifier._check_public_website_and_careers", return_value=(True, True)):
            r_clean = client.post(
                "/api/offers/verify-pdf",
                files={"file": ("Clean_Offer.pdf", clean_pdf, "application/pdf")},
                headers=headers_b,
            )
    assert r_clean.status_code == 200
    clean_data = r_clean.json()
    assert clean_data["verdict_category"] == "NO MAJOR RED FLAGS FOUND"
    assert clean_data["cross_check_notes_en"] == []
    assert "does NOT guarantee" in clean_data["disclaimer_en"]


def test_17_resend_email_delivery_and_multilingual_assistant():
    """
    Verify:
    1. Guardian invite uses Resend HTTPS API when RESEND_API_KEY is configured, returns honest 502 on Resend failure,
       blocks self-invites (400) and duplicate Pending/Accepted invites (409).
    2. Nexora AI Assistant auto-detects Roman Telugu, Telugu script, and English styles, differentiates intents,
       stores reply_style/tts_lang in metadata, and integrates cleanly with GEMINI_API_KEY when configured.
    """
    from types import SimpleNamespace

    student_email = "part12student@example.edu"
    token, _ = register_and_login("Part12 Student", student_email)
    headers = {"Authorization": f"Bearer {token}"}

    # 1a. Self-invitation blocked (400) even before email provider check
    with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_123", "RESEND_FROM_EMAIL": "onboarding@resend.dev"}):
        get_settings.cache_clear()
        r_self = client.post(
            "/api/guardian/invite",
            json={
                "guardian_name": "Self",
                "guardian_email": student_email,
                "relationship": "Other",
                "student_consent": True,
            },
            headers=headers,
        )
        assert r_self.status_code == 400

        # 1b. Resend API rejection (e.g. 403 unverified domain/recipient) surfaces honest 502 error
        class _FakeClient:
            def __init__(self, status_code, json_data, text=""):
                self._status = status_code
                self._json = json_data
                self._text = text

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def post(self, url, **kwargs):
                recorded_calls.append((url, kwargs))
                return SimpleNamespace(status_code=self._status, json=lambda: self._json, text=self._text)

        recorded_calls = []
        with patch(
            "app.services.email_service.httpx.Client",
            return_value=_FakeClient(403, {"message": "testing_domain_restriction"}, text="testing_domain_restriction"),
        ):
            r_fail = client.post(
                "/api/guardian/invite",
                json={
                    "guardian_name": "Ravi Parent",
                    "guardian_email": "ravi.parent@example.com",
                    "relationship": "Father",
                    "student_consent": True,
                },
                headers=headers,
            )
        assert r_fail.status_code == 502
        assert "Resend API delivery error" in r_fail.json()["detail"]

        # 1c. Resend HTTPS API success (200/201) saves Pending invitation
        recorded_calls.clear()
        with patch(
            "app.services.email_service.httpx.Client",
            return_value=_FakeClient(200, {"id": "re_msg_001"}),
        ):
            r_ok = client.post(
                "/api/guardian/invite",
                json={
                    "guardian_name": "Ravi Parent",
                    "guardian_email": "ravi.parent@example.com",
                    "relationship": "Father",
                    "student_consent": True,
                },
                headers=headers,
            )
        assert r_ok.status_code == 201
        assert len(recorded_calls) == 1
        assert recorded_calls[0][0] == "https://api.resend.com/emails"
        assert "Bearer re_test_123" == recorded_calls[0][1]["headers"]["Authorization"]

        # 1d. Duplicate Pending invite to same guardian email blocked (409)
        r_dup = client.post(
            "/api/guardian/invite",
            json={
                "guardian_name": "Ravi Parent",
                "guardian_email": "ravi.parent@example.com",
                "relationship": "Father",
                "student_consent": True,
            },
            headers=headers,
        )
        assert r_dup.status_code == 409
    get_settings.cache_clear()

    # 2a. Multilingual Assistant (fallback mode): Roman Telugu vs Telugu script vs English
    r_roman = client.post(
        "/api/assistant/chat",
        json={"message": "idi fake aa real aa registration fee Rs 1500 UPI aduguthunnaru", "language": "en"},
        headers=headers,
    )
    assert r_roman.status_code == 200
    roman_data = r_roman.json()
    assert roman_data["assistant_message"]["metadata"]["reply_style"] == "roman_telugu"
    assert roman_data["assistant_message"]["metadata"]["tts_lang"] == "en"
    assert ("Suspicious" in roman_data["assistant_message"]["content"]) or (
        "High Risk" in roman_data["assistant_message"]["content"]
    )
    assert "Dabbulu/UPI/OTP" in roman_data["assistant_message"]["content"]

    r_te = client.post(
        "/api/assistant/chat",
        json={"message": "నకిలీ ఇంటర్న్‌షిప్ రిజిస్ట్రేషన్ ఫీజును ఎలా గుర్తించాలి?", "language": "te"},
        headers=headers,
    )
    assert r_te.status_code == 200
    te_data = r_te.json()
    assert te_data["assistant_message"]["metadata"]["reply_style"] == "telugu_script"
    assert te_data["assistant_message"]["metadata"]["tts_lang"] == "te"
    assert "నకిలీ" in te_data["assistant_message"]["content"]

    r_en = client.post(
        "/api/assistant/chat",
        json={"message": "What is the difference between Stipend and CTC?", "language": "en"},
        headers=headers,
    )
    assert r_en.status_code == 200
    en_data = r_en.json()
    assert en_data["assistant_message"]["metadata"]["reply_style"] == "english"
    assert "Stipend" in en_data["assistant_message"]["content"]
    assert en_data["assistant_message"]["content"] != roman_data["assistant_message"]["content"]

    # 2b. External Gemini LLM integration via GEMINI_API_KEY
    gemini_calls = []

    class _FakeGeminiClient:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, **kwargs):
            gemini_calls.append((url, kwargs))
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": "Ee offer lo UPI fee aduguthunnaru kabatti idi high-risk scam avvachu, pay cheyoddu."}
                                ]
                            }
                        }
                    ]
                },
            )

    with patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyFakeTestKeyForUnitTests", "GEMINI_MODEL": "gemini-2.5-flash"}):
        get_settings.cache_clear()
        with patch("app.services.assistant_service.httpx.Client", return_value=_FakeGeminiClient()):
            r_gemini = client.post(
                "/api/assistant/chat",
                json={"message": "bhayya ee company legit aa?", "language": "en"},
                headers=headers,
            )
    get_settings.cache_clear()
    assert r_gemini.status_code == 200
    gem_data = r_gemini.json()
    assert gem_data["llm_configured"] is True
    assert gem_data["assistant_mode"] == "external_llm+grounded_context"
    assert gem_data["assistant_message"]["metadata"]["reply_style"] == "roman_telugu"
    assert len(gemini_calls) == 1
    assert "generativelanguage.googleapis.com" in gemini_calls[0][0]
    assert gemini_calls[0][1]["params"]["key"] == "AIzaSyFakeTestKeyForUnitTests"
    assert "Roman Telugu" in gemini_calls[0][1]["json"]["system_instruction"]["parts"][0]["text"]

    # 2c. Google AI Studio AQ. key placed in AI_API_KEY also routes to Gemini cleanly
    gemini_calls.clear()
    with patch.dict(os.environ, {"AI_API_KEY": "AQ.Ab8FakeTestKey123", "GEMINI_API_KEY": ""}):
        get_settings.cache_clear()
        with patch("app.services.assistant_service.httpx.Client", return_value=_FakeGeminiClient()):
            r_aq = client.post(
                "/api/assistant/chat",
                json={"message": "What are my risks?", "language": "en"},
                headers=headers,
            )
    get_settings.cache_clear()
    assert r_aq.status_code == 200
    assert r_aq.json()["assistant_mode"] == "external_llm+grounded_context"
    assert len(gemini_calls) == 1
    assert "generativelanguage.googleapis.com" in gemini_calls[0][0]
    assert gemini_calls[0][1]["params"]["key"] == "AQ.Ab8FakeTestKey123"

    # 2d. If external LLM rejects request (401), fallback reports provider rejection instead of "not configured yet"
    class _FakeRejectGeminiClient:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, **kwargs):
            return SimpleNamespace(
                status_code=401,
                json=lambda: {"error": {"message": "API key invalid"}},
            )

    with patch.dict(os.environ, {"GEMINI_API_KEY": "AQ.BadKey"}):
        get_settings.cache_clear()
        with patch("app.services.assistant_service.httpx.Client", return_value=_FakeRejectGeminiClient()):
            r_err = client.post(
                "/api/assistant/chat",
                json={"message": "Explain quantum computing", "language": "en"},
                headers=headers,
            )
    get_settings.cache_clear()
    assert r_err.status_code == 200
    err_content = r_err.json()["assistant_message"]["content"]
    assert "HTTP 401" in err_content
    assert "not configured yet" not in err_content

    # 2e. Dynamic Gemini model discovery when configured model returns 404 deprecation
    class _FakeDiscoveryGeminiClient:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def get(self, url, **kwargs):
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "models": [
                        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]}
                    ]
                },
            )

        def post(self, url, **kwargs):
            if "gemini-3.5-flash-lite" in url:
                return SimpleNamespace(
                    status_code=200,
                    json=lambda: {
                        "candidates": [
                            {"content": {"parts": [{"text": "Python is a high-level programming language."}]}}
                        ]
                    },
                )
            return SimpleNamespace(
                status_code=404,
                json=lambda: {"error": {"message": "This model models/legacy is no longer available to new users."}},
            )

    with patch.dict(os.environ, {"GEMINI_API_KEY": "AQ.DiscoveryTestKey", "GEMINI_MODEL": "gemini-legacy-test"}):
        get_settings.cache_clear()
        with patch("app.services.assistant_service.httpx.Client", return_value=_FakeDiscoveryGeminiClient()):
            r_disc = client.post(
                "/api/assistant/chat",
                json={"message": "what is meant python", "language": "en"},
                headers=headers,
            )
    get_settings.cache_clear()
    assert r_disc.status_code == 200
    assert r_disc.json()["assistant_mode"] == "external_llm+grounded_context"
    assert "programming language" in r_disc.json()["assistant_message"]["content"]

