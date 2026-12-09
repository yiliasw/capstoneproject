"""Load the student dropout CSV into the SQLite tables.

Each CSV row is split across the students, socioeconomic, enrollment,
academic_performance and wellbeing tables, and the file itself is recorded
in the datasets table.
"""

import hashlib
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy.exc import IntegrityError

from src.backend.database import (
    PROJECT_ROOT, AcademicPerformance, Dataset, Enrollment, SessionLocal,
    Socioeconomic, Student, Wellbeing, engine, init_db,
)

DEFAULT_CSV = PROJECT_ROOT / "data" / "student_dropout_risk_2026.csv"

# Tables filled from the CSV, in insert order (students first, because the
# other tables have foreign keys pointing at it).
CSV_TABLES = [Student, Socioeconomic, Enrollment, AcademicPerformance,
              Wellbeing]

# Columns stored as 0/1 in the CSV that become booleans in the database.
BOOL_COLUMNS = [
    "first_generation", "disability_status", "international_student",
    "dropout", "scholarship_holder", "tuition_up_to_date", "part_time_job",
    "mental_health_support", "extracurricular_activities",
]

# Allowed (min, max) for numeric columns. Rows outside these are rejected.
VALID_RANGES = {
    "age": (15, 100),
    "weekly_work_hours": (0, 80),
    "commute_time_mins": (0, 300),
    "semester": (1, 12),
    "admission_grade": (0, 200),
    "previous_qualification_grade": (0, 200),
    "units_enrolled": (0, 40),
    "units_passed": (0, 40),
    "units_failed": (0, 40),
    "gpa_semester_1": (0, 4),
    "gpa_semester_2": (0, 4),
    "attendance_rate": (0, 100),
    "assignments_submitted_rate": (0, 100),
    "missed_deadlines": (0, 100),
    "library_visits_per_month": (0, 31),
    "lms_logins_per_week": (0, 200),
    "stress_level": (1, 10),
    "satisfaction_score": (1, 10),
    "sleep_hours": (0, 24),
}

VALID_CATEGORIES = {
    "family_income_level": {"Low", "Middle", "High"},
    "study_mode": {"Full-time", "Part-time", "Online"},
}


def file_checksum(path):
    """SHA-256 of the file, used to detect the same file loaded twice."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def table_columns(model):
    return [col.name for col in model.__table__.columns]


def required_csv_columns():
    """Every column the tables need, using the CSV's name for the ID."""
    needed = set()
    for model in CSV_TABLES:
        needed.update(table_columns(model))
    needed.discard("dataset_id")
    needed.discard("student_id")
    needed.add("person_id")
    return needed


def validate(df):
    """Return (valid_rows, rejected_rows_with_reason)."""
    missing = required_csv_columns() - set(df.columns)
    if missing:
        raise ValueError(f"CSV is missing columns: {sorted(missing)}")

    reasons = pd.Series("", index=df.index)

    def flag(mask, reason):
        reasons[mask & (reasons == "")] = reason

    flag(df.isna().any(axis=1), "missing values")
    flag(df["person_id"].duplicated(keep="first"), "duplicate person_id")
    for col in BOOL_COLUMNS:
        flag(~df[col].isin([0, 1]), f"{col} not 0/1")
    for col, (low, high) in VALID_RANGES.items():
        flag(~df[col].between(low, high), f"{col} out of range")
    for col, allowed in VALID_CATEGORIES.items():
        flag(~df[col].isin(allowed), f"invalid {col}")

    bad = reasons != ""
    rejected = df[bad].assign(reject_reason=reasons[bad])
    return df[~bad].copy(), rejected


def clean(df):
    """Convert types so they match the database models."""
    df = df.rename(columns={"person_id": "student_id"})
    for col in BOOL_COLUMNS:
        df[col] = df[col].astype(bool)
    for col in ["gender", "nationality", "course_type", "study_mode",
                "family_income_level"]:
        df[col] = df[col].astype(str).str.strip()
    return df


def load_csv(csv_path, gcs_raw_uri=None, gcs_clean_uri=None):
    """Validate, clean and insert a CSV. Returns a summary dict.

    Written as a function so the /data/upload endpoint can reuse it.
    """
    csv_path = Path(csv_path)
    init_db()
    checksum = file_checksum(csv_path)

    with SessionLocal() as db:
        existing = db.query(Dataset).filter_by(checksum=checksum).first()
        if existing:
            return {"status": "skipped",
                    "message": "This file is already loaded.",
                    "dataset_id": existing.dataset_id,
                    "rows_loaded": existing.row_count}

    df = pd.read_csv(csv_path)
    valid, rejected = validate(df)
    valid = clean(valid)

    try:
        dataset_id = _insert(valid, csv_path.name, checksum,
                             gcs_raw_uri, gcs_clean_uri)
    except IntegrityError as exc:
        raise ValueError(
            "Some student IDs already exist from another dataset. Delete "
            "that dataset first, or use a file with new person_ids."
        ) from exc

    return {
        "status": "loaded",
        "dataset_id": dataset_id,
        "rows_in_file": len(df),
        "rows_loaded": len(valid),
        "rows_rejected": len(rejected),
        "reject_reasons": rejected["reject_reason"].value_counts().to_dict(),
    }


def _insert(valid, filename, checksum, gcs_raw_uri, gcs_clean_uri):
    """Insert the dataset row and all student rows in one transaction.

    If any insert fails, nothing is saved.
    """
    with engine.begin() as conn:
        result = conn.execute(Dataset.__table__.insert().values(
            filename=filename,
            gcs_raw_uri=gcs_raw_uri,
            gcs_clean_uri=gcs_clean_uri,
            row_count=len(valid),
            checksum=checksum,
        ))
        dataset_id = result.inserted_primary_key[0]
        valid["dataset_id"] = dataset_id

        for model in CSV_TABLES:
            records = valid[table_columns(model)].to_dict("records")
            conn.execute(model.__table__.insert(), records)
    return dataset_id


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    summary = load_csv(path)
    for key, value in summary.items():
        print(f"{key}: {value}")
