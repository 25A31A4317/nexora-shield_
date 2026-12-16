from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import get_settings

settings = get_settings()

database_url = settings.DATABASE_URL
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}

engine = create_engine(
    database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_recycle=300,
    future=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_sqlite_columns():
    if not database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(scan_result_alerts)").fetchall()]
        if cols and "signal_details_json" not in cols:
            conn.exec_driver_sql("ALTER TABLE scan_result_alerts ADD COLUMN signal_details_json TEXT")
        if cols and "opportunity_details_json" not in cols:
            conn.exec_driver_sql("ALTER TABLE scan_result_alerts ADD COLUMN opportunity_details_json TEXT")
        notif_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(notifications)").fetchall()]
        if notif_cols and "push_notified" not in notif_cols:
            conn.exec_driver_sql("ALTER TABLE notifications ADD COLUMN push_notified BOOLEAN NOT NULL DEFAULT 0")
        prof_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(student_profiles)").fetchall()]
        if prof_cols:
            for col_name, col_def in [
                ("skills", "TEXT"),
                ("interests", "TEXT"),
                ("resume_filename", "VARCHAR(255)"),
                ("resume_text_excerpt", "TEXT"),
                ("resume_uploaded_at", "DATETIME"),
            ]:
                if col_name not in prof_cols:
                    conn.exec_driver_sql(f"ALTER TABLE student_profiles ADD COLUMN {col_name} {col_def}")


def _backfill_notifications():
    from app.models.models import Notification, ScanResultAlert

    db = SessionLocal()
    try:
        existing_alert_ids = {row[0] for row in db.query(Notification.alert_id).all()}
        alerts = db.query(ScanResultAlert).all()
        created = False
        for a in alerts:
            if a.id in existing_alert_ids:
                continue
            if a.risk_category == "High Risk":
                r_level, w_color = "HIGH_RISK", "RED"
            elif a.risk_category in ("Suspicious", "Needs Verification"):
                r_level, w_color = "SUSPICIOUS", "ORANGE"
            else:
                r_level, w_color = "LOW_RISK", "GREEN"
            db.add(
                Notification(
                    user_id=a.user_id,
                    alert_id=a.id,
                    gmail_message_id=a.gmail_message_id,
                    sender_name=a.sender_name,
                    sender_email=a.sender_email,
                    subject=a.subject,
                    risk_level=r_level,
                    warning_color=w_color,
                    risk_score=a.risk_score,
                    is_read=a.is_dismissed,
                    is_cleared=False,
                    created_at=a.detected_at,
                )
            )
            created = True
        if created:
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def init_db():
    from app.models import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_columns()
    _backfill_notifications()
