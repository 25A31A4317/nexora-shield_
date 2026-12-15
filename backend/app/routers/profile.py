from datetime import datetime, timezone
from io import BytesIO

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.models import StudentProfile, User, UserPreference
from app.schemas import (
    PreferencesRequest,
    PreferencesResponse,
    StudentProfileRequest,
    StudentProfileResponse,
)

router = APIRouter(prefix="/api/profile", tags=["Student Profile & Preferences"])

MAX_RESUME_BYTES = 2 * 1024 * 1024


def _serialize_profile(profile: StudentProfile, user: User) -> StudentProfileResponse:
    return StudentProfileResponse(
        full_name=profile.full_name,
        email=profile.email,
        phone_number=profile.phone_number,
        college_name=profile.college_name,
        university_name=profile.university_name,
        department=profile.department,
        course=profile.course,
        year_of_study=profile.year_of_study,
        student_id=profile.student_id or "",
        skills=profile.skills or "",
        interests=profile.interests or "",
        resume_filename=profile.resume_filename,
        resume_uploaded_at=profile.resume_uploaded_at,
        profile_completed=user.profile_completed,
        updated_at=profile.updated_at,
    )


@router.get("", response_model=StudentProfileResponse)
def get_student_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    if not profile:
        return StudentProfileResponse(
            full_name=current_user.full_name,
            email=current_user.email,
            phone_number="",
            college_name="",
            university_name="",
            department="",
            course="",
            year_of_study="",
            student_id="",
            skills="",
            interests="",
            resume_filename=None,
            resume_uploaded_at=None,
            profile_completed=current_user.profile_completed,
            updated_at=None,
        )

    return _serialize_profile(profile, current_user)


@router.put("", response_model=StudentProfileResponse)
def upsert_student_profile(
    payload: StudentProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    normalized_email = payload.email.strip().lower()
    if normalized_email != current_user.email:
        conflict = db.query(User).filter(User.email == normalized_email, User.id != current_user.id).first()
        if conflict:
            raise HTTPException(status_code=409, detail="Another account is already using this email address.")

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    if not profile:
        profile = StudentProfile(user_id=current_user.id)
        db.add(profile)

    profile.full_name = payload.full_name.strip()
    profile.email = normalized_email
    profile.phone_number = payload.phone_number.strip()
    profile.college_name = payload.college_name.strip()
    profile.university_name = payload.university_name.strip()
    profile.department = payload.department.strip()
    profile.course = payload.course.strip()
    profile.year_of_study = payload.year_of_study.strip()
    profile.student_id = (payload.student_id or "").strip()
    if payload.skills is not None:
        profile.skills = payload.skills.strip()
    if payload.interests is not None:
        profile.interests = payload.interests.strip()

    current_user.full_name = profile.full_name
    current_user.email = normalized_email
    current_user.profile_completed = True

    db.commit()
    db.refresh(profile)
    db.refresh(current_user)

    return _serialize_profile(profile, current_user)


@router.post("/resume", response_model=StudentProfileResponse)
async def upload_student_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(status_code=400, detail="Please complete and save your Student Profile before uploading a resume.")

    filename = (file.filename or "").strip()
    lower_name = filename.lower()
    if not (lower_name.endswith(".pdf") or lower_name.endswith(".txt")):
        raise HTTPException(status_code=400, detail="Only PDF or TXT resume files are supported.")

    raw = await file.read()
    if not raw or len(raw) > MAX_RESUME_BYTES:
        raise HTTPException(status_code=400, detail="Resume file must be non-empty and under 2 MB.")

    extracted = ""
    if lower_name.endswith(".pdf"):
        try:
            reader = PdfReader(BytesIO(raw))
            chunks = []
            for page in reader.pages[:4]:
                txt = (page.extract_text() or "").strip()
                if txt:
                    chunks.append(txt)
            extracted = "\n".join(chunks)[:2000]
        except Exception:
            extracted = ""
    else:
        extracted = raw.decode("utf-8", errors="ignore").strip()[:2000]

    safe_filename = "".join(ch for ch in filename if ch.isalnum() or ch in "._- ")[:120] or "resume.pdf"
    profile.resume_filename = safe_filename
    profile.resume_text_excerpt = extracted
    profile.resume_uploaded_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    return _serialize_profile(profile, current_user)


@router.delete("/resume", response_model=StudentProfileResponse)
def delete_student_resume(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    profile.resume_filename = None
    profile.resume_text_excerpt = None
    profile.resume_uploaded_at = None
    db.commit()
    db.refresh(profile)
    return _serialize_profile(profile, current_user)


@router.get("/preferences", response_model=PreferencesResponse)
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
    if not pref:
        pref = UserPreference(user_id=current_user.id, ui_language="en", voice_language="en")
        db.add(pref)
        db.commit()
    return PreferencesResponse(ui_language=pref.ui_language, voice_language=pref.voice_language)


@router.put("/preferences", response_model=PreferencesResponse)
def update_preferences(
    payload: PreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == current_user.id).first()
    if not pref:
        pref = UserPreference(user_id=current_user.id)
        db.add(pref)
    pref.ui_language = payload.ui_language
    pref.voice_language = payload.voice_language
    db.commit()
    return PreferencesResponse(ui_language=pref.ui_language, voice_language=pref.voice_language)
