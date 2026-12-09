"""SQLite database setup and table models for the dropout-risk platform.

Tables follow diagrams/database_schema.mmd. Run this file directly to create
the database:  python -m src.backend.database
"""
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String,
    create_engine, event,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_URL = f"sqlite:///{PROJECT_ROOT / 'student_dropout_risk.db'}"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DB_URL)

# check_same_thread=False lets FastAPI use the connection across threads.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


@event.listens_for(engine, "connect")
def _enable_foreign_keys(dbapi_connection, connection_record):
    """SQLite ignores foreign keys unless this is turned on per connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def utc_now():
    return datetime.now(timezone.utc)


class Dataset(Base):
    """One uploaded version of the CSV and its cloud storage locations."""
    __tablename__ = "datasets"

    dataset_id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String, nullable=False)
    gcs_raw_uri = Column(String)
    gcs_clean_uri = Column(String)
    row_count = Column(Integer, nullable=False, default=0)
    checksum = Column(String, unique=True)
    uploaded_at = Column(DateTime, nullable=False, default=utc_now)

    students = relationship(
        "Student", back_populates="dataset", cascade="all, delete-orphan"
    )


class Student(Base):
    """Core student record: demographics and the dropout outcome."""
    __tablename__ = "students"

    student_id = Column(Integer, primary_key=True)  # person_id from the CSV
    dataset_id = Column(
        Integer,
        ForeignKey("datasets.dataset_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    age = Column(Integer)
    gender = Column(String, index=True)
    nationality = Column(String, index=True)
    first_generation = Column(Boolean)
    disability_status = Column(Boolean)
    international_student = Column(Boolean)
    dropout = Column(Boolean, nullable=False, index=True)

    dataset = relationship("Dataset", back_populates="students")
    socioeconomic = relationship(
        "Socioeconomic", back_populates="student", uselist=False,
        cascade="all, delete-orphan",
    )
    enrollment = relationship(
        "Enrollment", back_populates="student", uselist=False,
        cascade="all, delete-orphan",
    )
    academic_performance = relationship(
        "AcademicPerformance", back_populates="student", uselist=False,
        cascade="all, delete-orphan",
    )
    wellbeing = relationship(
        "Wellbeing", back_populates="student", uselist=False,
        cascade="all, delete-orphan",
    )
    risk_scores = relationship(
        "RiskScore", back_populates="student", cascade="all, delete-orphan"
    )


class Socioeconomic(Base):
    __tablename__ = "socioeconomic"

    student_id = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        primary_key=True,
    )
    family_income_level = Column(String, index=True)  # Low / Middle / High
    scholarship_holder = Column(Boolean)
    tuition_up_to_date = Column(Boolean)
    part_time_job = Column(Boolean)
    weekly_work_hours = Column(Integer)
    commute_time_mins = Column(Integer)

    student = relationship("Student", back_populates="socioeconomic")


class Enrollment(Base):
    __tablename__ = "enrollment"

    student_id = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        primary_key=True,
    )
    course_type = Column(String, index=True)
    study_mode = Column(String, index=True)  # Full-time / Part-time / Online
    semester = Column(Integer, index=True)
    admission_grade = Column(Float)
    previous_qualification_grade = Column(Float)
    units_enrolled = Column(Integer)
    units_passed = Column(Integer)
    units_failed = Column(Integer)

    student = relationship("Student", back_populates="enrollment")


class AcademicPerformance(Base):
    __tablename__ = "academic_performance"

    student_id = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        primary_key=True,
    )
    gpa_semester_1 = Column(Float)
    gpa_semester_2 = Column(Float)
    attendance_rate = Column(Float)
    assignments_submitted_rate = Column(Float)
    missed_deadlines = Column(Integer)
    library_visits_per_month = Column(Integer)
    lms_logins_per_week = Column(Float)

    student = relationship("Student", back_populates="academic_performance")


class Wellbeing(Base):
    __tablename__ = "wellbeing"

    student_id = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        primary_key=True,
    )
    stress_level = Column(Integer)  # 1-10
    mental_health_support = Column(Boolean)
    satisfaction_score = Column(Integer)  # 1-10
    sleep_hours = Column(Float)
    extracurricular_activities = Column(Boolean)

    student = relationship("Student", back_populates="wellbeing")


class RiskScore(Base):
    """A model's predicted dropout risk for a student at a point in time."""
    __tablename__ = "risk_scores"

    score_id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_version = Column(String, nullable=False)
    risk_probability = Column(Float, nullable=False)
    risk_tier = Column(String, index=True)  # Low / Medium / High
    scored_at = Column(DateTime, nullable=False, default=utc_now)

    student = relationship("Student", back_populates="risk_scores")


def init_db():
    """Create every table that does not exist yet (safe to run repeatedly)."""
    Base.metadata.create_all(bind=engine)


def get_db():
    """FastAPI dependency: yields a session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
    print(f"Created tables in {DATABASE_URL}: {sorted(Base.metadata.tables)}")
