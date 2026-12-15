from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="student", nullable=False)
    profile_completed = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    profile = relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    preferences = relationship("UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan")
    gmail_connection = relationship("GmailConnection", back_populates="user", uselist=False, cascade="all, delete-orphan")
    alerts = relationship("ScanResultAlert", back_populates="user", cascade="all, delete-orphan")
    guardians = relationship("GuardianConnection", back_populates="user", cascade="all, delete-orphan")


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    email = Column(String(255), nullable=False)
    phone_number = Column(String(30), nullable=False)
    college_name = Column(String(200), nullable=False)
    university_name = Column(String(200), nullable=False)
    department = Column(String(150), nullable=False)
    course = Column(String(150), nullable=False)
    year_of_study = Column(String(50), nullable=False)
    student_id = Column(String(80), nullable=True)
    skills = Column(Text, nullable=True)
    interests = Column(Text, nullable=True)
    resume_filename = Column(String(255), nullable=True)
    resume_text_excerpt = Column(Text, nullable=True)
    resume_uploaded_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("User", back_populates="profile")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    ui_language = Column(String(10), default="en", nullable=False)
    voice_language = Column(String(10), default="en", nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("User", back_populates="preferences")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(128), unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class GmailConnection(Base):
    __tablename__ = "gmail_connections"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    gmail_address = Column(String(255), nullable=True)
    encrypted_access_token = Column(Text, nullable=True)
    encrypted_refresh_token = Column(Text, nullable=True)
    token_expiry = Column(DateTime(timezone=True), nullable=True)
    scopes = Column(Text, nullable=True)
    scanner_enabled = Column(Boolean, default=False, nullable=False)
    status = Column(String(40), default="not_connected", nullable=False)
    last_error = Column(Text, nullable=True)
    history_id = Column(String(80), nullable=True)
    watch_expiration = Column(DateTime(timezone=True), nullable=True)
    last_successful_scan_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("User", back_populates="gmail_connection")


class ProcessedMessage(Base):
    __tablename__ = "processed_messages"
    __table_args__ = (UniqueConstraint("user_id", "gmail_message_id", name="uq_user_gmail_msg"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    gmail_message_id = Column(String(128), nullable=False)
    thread_id = Column(String(128), nullable=True)
    is_relevant = Column(Boolean, default=False, nullable=False)
    relevance_reason = Column(String(255), nullable=True)
    processed_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ScanResultAlert(Base):
    __tablename__ = "scan_result_alerts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    gmail_message_id = Column(String(128), index=True, nullable=False)
    thread_id = Column(String(128), nullable=True)
    sender_name = Column(String(200), nullable=True)
    sender_email = Column(String(255), nullable=True)
    subject = Column(String(500), nullable=True)
    claimed_company = Column(String(200), nullable=True)
    risk_category = Column(String(40), nullable=False)
    risk_score = Column(Integer, nullable=False)
    reasons_en = Column(Text, nullable=False)
    reasons_te = Column(Text, nullable=False)
    recommended_action_en = Column(Text, nullable=False)
    recommended_action_te = Column(Text, nullable=False)
    explanation_en = Column(Text, nullable=False)
    explanation_te = Column(Text, nullable=False)
    analysis_mode = Column(String(50), default="contextual_rules", nullable=False)
    company_verification_status = Column(String(50), nullable=False)
    company_verification_details_en = Column(Text, nullable=False)
    company_verification_details_te = Column(Text, nullable=False)
    signal_details_json = Column(Text, nullable=True)
    opportunity_details_json = Column(Text, nullable=True)
    is_dismissed = Column(Boolean, default=False, nullable=False)
    guardian_notified = Column(Boolean, default=False, nullable=False)
    detected_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    user = relationship("User", back_populates="alerts")


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "gmail_message_id", name="uq_user_notif_gmail_msg"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    alert_id = Column(Integer, ForeignKey("scan_result_alerts.id", ondelete="CASCADE"), index=True, nullable=False)
    gmail_message_id = Column(String(128), nullable=False)
    sender_name = Column(String(200), nullable=True)
    sender_email = Column(String(255), nullable=True)
    subject = Column(String(500), nullable=True)
    risk_level = Column(String(20), nullable=False)  # HIGH_RISK | SUSPICIOUS | LOW_RISK
    warning_color = Column(String(15), nullable=False)  # RED | ORANGE | GREEN
    risk_score = Column(Integer, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    is_cleared = Column(Boolean, default=False, nullable=False)
    push_notified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    endpoint = Column(Text, nullable=False)
    endpoint_hash = Column(String(64), unique=True, index=True, nullable=False)
    p256dh = Column(String(255), nullable=False)
    auth = Column(String(255), nullable=False)
    user_agent = Column(String(300), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class GuardianConnection(Base):
    __tablename__ = "guardian_connections"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    guardian_name = Column(String(150), nullable=False)
    guardian_email = Column(String(255), nullable=False)
    relationship_label = Column("relationship", String(80), nullable=False)
    student_consent = Column(Boolean, default=False, nullable=False)
    status = Column(String(30), default="Pending", nullable=False)
    invitation_token_hash = Column(String(128), unique=True, index=True, nullable=False)
    token_expires_at = Column(DateTime(timezone=True), nullable=False)
    delivery_status = Column(String(40), default="failed", nullable=False)
    delivery_error = Column(Text, nullable=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    user = relationship("User", back_populates="guardians")


class CommunityReport(Base):
    __tablename__ = "community_reports"

    id = Column(Integer, primary_key=True, index=True)
    reporter_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    alert_id = Column(Integer, ForeignKey("scan_result_alerts.id", ondelete="SET NULL"), nullable=True)
    reported_domain = Column(String(255), nullable=True)
    reported_company = Column(String(200), nullable=True)
    scam_type = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    moderation_status = Column(String(30), default="pending", nullable=False)
    admin_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class IntegrationEventLog(Base):
    __tablename__ = "integration_event_logs"

    id = Column(Integer, primary_key=True, index=True)
    service = Column(String(50), nullable=False)
    level = Column(String(20), nullable=False)
    message = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class AssistantConversation(Base):
    __tablename__ = "assistant_conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title = Column(String(200), default="New Conversation", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    messages = relationship(
        "AssistantMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="AssistantMessage.id",
    )


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(
        Integer,
        ForeignKey("assistant_conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role = Column(String(20), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    conversation = relationship("AssistantConversation", back_populates="messages")
