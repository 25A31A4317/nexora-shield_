from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_serializer, field_validator


def _serialize_utc(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


# --- Auth ---
class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class UserSummary(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    profile_completed: bool
    ui_language: str
    voice_language: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary


# --- Student Profile & Preferences ---
class StudentProfileRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    phone_number: str = Field(..., min_length=7, max_length=25)
    college_name: str = Field(..., min_length=2, max_length=200)
    university_name: str = Field(..., min_length=2, max_length=200)
    department: str = Field(..., min_length=2, max_length=150)
    course: str = Field(..., min_length=2, max_length=150)
    year_of_study: str = Field(..., min_length=1, max_length=50)
    student_id: Optional[str] = Field(default="", max_length=80)
    skills: Optional[str] = Field(default="", max_length=1000)
    interests: Optional[str] = Field(default="", max_length=1000)

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        digits = "".join(ch for ch in v if ch.isdigit())
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("Please enter a valid phone number.")
        return v.strip()


class StudentProfileResponse(BaseModel):
    full_name: str
    email: str
    phone_number: str
    college_name: str
    university_name: str
    department: str
    course: str
    year_of_study: str
    student_id: str
    skills: str = ""
    interests: str = ""
    resume_filename: Optional[str] = None
    resume_uploaded_at: Optional[datetime] = None
    profile_completed: bool
    updated_at: Optional[datetime] = None

    @field_serializer("resume_uploaded_at", "updated_at")
    def serialize_profile_dates(self, v: Optional[datetime]) -> Optional[str]:
        return _serialize_utc(v)


class PreferencesRequest(BaseModel):
    ui_language: Literal["en", "te"]
    voice_language: Literal["en", "te"]


class PreferencesResponse(BaseModel):
    ui_language: str
    voice_language: str


# --- Gmail & Scanner ---
class ScannerStatusResponse(BaseModel):
    oauth_configured: bool
    pubsub_configured: bool
    smtp_configured: bool
    ai_llm_configured: bool
    connected: bool
    gmail_address: Optional[str] = None
    scanner_enabled: bool
    status: Literal[
        "active",
        "inactive",
        "not_connected",
        "permission_required",
        "setup_required",
    ]
    last_successful_scan_at: Optional[datetime] = None
    last_error: Optional[str] = None
    watch_active: bool = False

    @field_serializer("last_successful_scan_at")
    def serialize_last_scan(self, v: Optional[datetime]) -> Optional[str]:
        return _serialize_utc(v)


class ScannerToggleRequest(BaseModel):
    enabled: bool


# --- Alerts & AI Risk ---
class ScanAlertResponse(BaseModel):
    id: int
    gmail_message_id: str
    sender_name: Optional[str]
    sender_email: Optional[str]
    subject: Optional[str]
    claimed_company: Optional[str]
    risk_category: str
    risk_score: int
    reasons_en: List[str]
    reasons_te: List[str]
    recommended_action_en: str
    recommended_action_te: str
    explanation_en: str
    explanation_te: str
    analysis_mode: str
    company_verification_status: str
    company_verification_details_en: List[str]
    company_verification_details_te: List[str]
    signal_details: Dict[str, Any] = Field(default_factory=dict)
    opportunity_details: Dict[str, Any] = Field(default_factory=dict)
    gmail_web_url: Optional[str] = None
    is_dismissed: bool
    guardian_notified: bool
    detected_at: datetime

    @field_serializer("detected_at")
    def serialize_detected_at(self, v: datetime) -> Optional[str]:
        return _serialize_utc(v)


# --- Notifications (Truecaller-Style Warning System) ---
class NotificationItemResponse(BaseModel):
    id: int
    alert_id: int
    gmail_message_id: str
    sender_name: Optional[str]
    sender_email: Optional[str]
    subject: Optional[str]
    risk_level: Literal["HIGH_RISK", "SUSPICIOUS", "LOW_RISK"]
    warning_color: Literal["RED", "ORANGE", "GREEN"]
    risk_score: int
    is_read: bool
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, v: datetime) -> Optional[str]:
        return _serialize_utc(v)


class NotificationListResponse(BaseModel):
    unread_count: int
    high_risk_unread_count: int
    items: List[NotificationItemResponse]


class PushKeysRequest(BaseModel):
    p256dh: str = Field(..., min_length=10, max_length=255)
    auth: str = Field(..., min_length=6, max_length=255)


class PushSubscriptionRequest(BaseModel):
    endpoint: str = Field(..., min_length=15, max_length=2000)
    keys: PushKeysRequest


class PushUnsubscribeRequest(BaseModel):
    endpoint: Optional[str] = Field(default=None, max_length=2000)


class PushConfigResponse(BaseModel):
    configured: bool
    vapid_public_key: Optional[str] = None


class PushStatusResponse(BaseModel):
    configured: bool
    subscribed: bool
    active_devices_count: int


class InternshipOpportunityResponse(BaseModel):
    alert_id: int
    gmail_message_id: str
    gmail_web_url: str
    company: str
    role: str
    eligibility: Optional[str] = None
    stipend: Optional[str] = None
    location: Optional[str] = None
    application_link: Optional[str] = None
    subject: Optional[str] = None
    sender_name: Optional[str] = None
    sender_email: Optional[str] = None
    risk_category: str
    risk_score: int
    company_verification_status: str
    reasons_en: List[str]
    reasons_te: List[str]
    recommended_action_en: str
    recommended_action_te: str
    detected_at: datetime

    @field_serializer("detected_at")
    def serialize_opp_detected(self, v: datetime) -> Optional[str]:
        return _serialize_utc(v)


class RecruitmentStageItem(BaseModel):
    stage: Literal["application", "interview", "selection", "offer", "verification"]
    alert_id: int
    subject: str
    sender_email: Optional[str] = None
    risk_category: str
    risk_score: int
    detected_at: datetime

    @field_serializer("detected_at")
    def serialize_stage_dt(self, v: datetime) -> Optional[str]:
        return _serialize_utc(v)


class RecruitmentJourneyResponse(BaseModel):
    journey_key: str
    company: str
    current_stage: Literal["application", "interview", "selection", "offer", "verification"]
    stages: List[RecruitmentStageItem] = Field(default_factory=list)
    anomalies_en: List[str] = Field(default_factory=list)
    anomalies_te: List[str] = Field(default_factory=list)


class OfferLetterVerifyResponse(BaseModel):
    filename: str
    extracted_char_count: int
    has_readable_text: bool
    verdict_category: Literal[
        "HIGH RISK",
        "SUSPICIOUS – VERIFY BEFORE PROCEEDING",
        "NO MAJOR RED FLAGS FOUND",
    ]
    risk_score: int
    company: str
    role: str
    stipend: Optional[str] = None
    eligibility: Optional[str] = None
    location: Optional[str] = None
    recruiter_email: Optional[str] = None
    company_verification_status: str
    company_verification_details_en: List[str]
    company_verification_details_te: List[str]
    reasons_en: List[str]
    reasons_te: List[str]
    cross_check_notes_en: List[str] = Field(default_factory=list)
    cross_check_notes_te: List[str] = Field(default_factory=list)
    recommended_action_en: str
    recommended_action_te: str
    disclaimer_en: str
    disclaimer_te: str


class StudentOverviewSummary(BaseModel):
    college_name: str = ""
    university_name: str = ""
    department: str = ""
    course: str = ""
    year_of_study: str = ""
    skills: str = ""
    interests: str = ""
    resume_filename: Optional[str] = None


# --- Dashboard Summary ---
class DashboardSummaryResponse(BaseModel):
    student_full_name: str
    student_overview: Optional[StudentOverviewSummary] = None
    scanner_status: str
    scanner_connected: bool
    scanner_enabled: bool
    gmail_address: Optional[str]
    last_successful_scan_at: Optional[datetime]
    risk_overview_score: int
    risk_overview_level: str
    total_recruitment_emails: int = 0
    high_risk_count: int = 0
    suspicious_count: int = 0
    low_risk_count: int = 0
    unread_notifications_count: int = 0
    high_risk_unread_count: int = 0
    guardian_status: str
    guardian_name: Optional[str]
    active_high_risk_alert: Optional[ScanAlertResponse] = None
    recent_alerts: List[ScanAlertResponse] = Field(default_factory=list)
    recent_opportunities: List[InternshipOpportunityResponse] = Field(default_factory=list)
    recruitment_journeys: List[RecruitmentJourneyResponse] = Field(default_factory=list)

    @field_serializer("last_successful_scan_at")
    def serialize_dash_scan(self, v: Optional[datetime]) -> Optional[str]:
        return _serialize_utc(v)


# --- Guardian ---
class GuardianInviteRequest(BaseModel):
    guardian_name: str = Field(..., min_length=2, max_length=150)
    guardian_email: EmailStr
    relationship: str = Field(..., min_length=2, max_length=80)
    student_consent: bool


class GuardianResponse(BaseModel):
    id: int
    guardian_name: str
    guardian_email: str
    relationship: str
    student_consent: bool
    status: str
    delivery_status: str
    delivery_error: Optional[str] = None
    token_expires_at: datetime
    accepted_at: Optional[datetime] = None
    created_at: datetime


class GuardianAcceptRequest(BaseModel):
    token: str = Field(..., min_length=10)


# --- Community Reports & Admin ---
class CommunityReportRequest(BaseModel):
    alert_id: Optional[int] = None
    reported_domain: Optional[str] = Field(default="", max_length=255)
    reported_company: Optional[str] = Field(default="", max_length=200)
    scam_type: str = Field(..., min_length=2, max_length=100)
    description: str = Field(..., min_length=10, max_length=2000)


class CommunityReportResponse(BaseModel):
    id: int
    reported_domain: Optional[str]
    reported_company: Optional[str]
    scam_type: str
    description: str
    moderation_status: str
    admin_notes: Optional[str]
    created_at: datetime


class ModerationUpdateRequest(BaseModel):
    moderation_status: Literal["pending", "approved", "rejected"]
    admin_notes: Optional[str] = Field(default="", max_length=500)


class AdminOverviewResponse(BaseModel):
    registered_students_count: int
    completed_profiles_count: int
    connected_scanners_count: int
    system_health: str
    risk_statistics: Dict[str, int]
    integration_status: Dict[str, Any]
    recent_integration_logs: List[Dict[str, Any]]
    community_reports: List[CommunityReportResponse]


# --- Nexora AI Assistant ---
class AssistantMessageResponse(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    @field_serializer("created_at")
    def serialize_msg_created(self, v: datetime) -> Optional[str]:
        return _serialize_utc(v)


class AssistantConversationSummary(BaseModel):
    id: int
    title: str
    updated_at: datetime
    message_count: int = 0

    @field_serializer("updated_at")
    def serialize_conv_updated(self, v: datetime) -> Optional[str]:
        return _serialize_utc(v)


class AssistantConversationDetailResponse(BaseModel):
    id: int
    title: str
    updated_at: datetime
    messages: List[AssistantMessageResponse] = Field(default_factory=list)

    @field_serializer("updated_at")
    def serialize_conv_detail_updated(self, v: datetime) -> Optional[str]:
        return _serialize_utc(v)


class AssistantChatRequest(BaseModel):
    conversation_id: Optional[int] = None
    message: str = Field(..., min_length=1, max_length=2500)
    language: Literal["en", "te"] = "en"


class AssistantChatResponse(BaseModel):
    conversation_id: int
    title: str
    llm_configured: bool
    assistant_mode: str
    user_message: AssistantMessageResponse
    assistant_message: AssistantMessageResponse
