"""FastAPI backend for the Student Dropout Risk platform.

Run from the project root:
    uvicorn src.backend.main:app --reload
API docs: http://localhost:8000/docs
"""
import math
import os
import re
import shutil
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Literal, Optional, Union

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from google.cloud import storage
from pydantic import BaseModel, Field
from sqlalchemy import Float, Integer, cast, func
from sqlalchemy.orm import Session, contains_eager

from src.backend.database import (
    PROJECT_ROOT, AcademicPerformance, Dataset, Enrollment, RiskScore,
    Socioeconomic, Student, Wellbeing, engine, get_db, init_db,
)
from src.backend.load_data import file_checksum, load_csv

load_dotenv()
init_db()
app = FastAPI(title="Student Dropout Risk API")

# Files go to Google Cloud Storage when GCS_BUCKET_NAME is set in .env,
# otherwise to a local storage/ folder (for development and tests).
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME")
LOCAL_STORAGE_DIR = Path(
    os.getenv("LOCAL_STORAGE_DIR", PROJECT_ROOT / "storage"))
SIGNED_URL_MINUTES = 15
bucket = storage.Client().bucket(GCS_BUCKET_NAME) if GCS_BUCKET_NAME else None

# Tables that make up one student record, in insert order.
DETAIL_TABLES = [Socioeconomic, Enrollment, AcademicPerformance, Wellbeing]
STUDENT_TABLES = [Student] + DETAIL_TABLES

# Results of the /stats endpoints, kept until the data changes. Every
# endpoint that writes to the database calls stats_cache.clear().
stats_cache = {}

# Columns that /stats/dropout-by can group on.
GROUP_FACTORS = {
    "gender": Student.gender,
    "nationality": Student.nationality,
    "first_generation": Student.first_generation,
    "disability_status": Student.disability_status,
    "international_student": Student.international_student,
    "family_income_level": Socioeconomic.family_income_level,
    "scholarship_holder": Socioeconomic.scholarship_holder,
    "tuition_up_to_date": Socioeconomic.tuition_up_to_date,
    "part_time_job": Socioeconomic.part_time_job,
    "course_type": Enrollment.course_type,
    "study_mode": Enrollment.study_mode,
    "semester": Enrollment.semester,
    "mental_health_support": Wellbeing.mental_health_support,
    "extracurricular_activities": Wellbeing.extracurricular_activities,
}

# Numeric and yes/no columns compared with dropout in /stats/correlations.
CORRELATION_COLUMNS = [
    Student.age, Student.first_generation, Student.disability_status,
    Student.international_student,
    Socioeconomic.scholarship_holder, Socioeconomic.tuition_up_to_date,
    Socioeconomic.part_time_job, Socioeconomic.weekly_work_hours,
    Socioeconomic.commute_time_mins,
    Enrollment.semester, Enrollment.admission_grade,
    Enrollment.previous_qualification_grade, Enrollment.units_enrolled,
    Enrollment.units_passed, Enrollment.units_failed,
    AcademicPerformance.gpa_semester_1, AcademicPerformance.gpa_semester_2,
    AcademicPerformance.attendance_rate,
    AcademicPerformance.assignments_submitted_rate,
    AcademicPerformance.missed_deadlines,
    AcademicPerformance.library_visits_per_month,
    AcademicPerformance.lms_logins_per_week,
    Wellbeing.stress_level, Wellbeing.mental_health_support,
    Wellbeing.satisfaction_score, Wellbeing.sleep_hours,
    Wellbeing.extracurricular_activities,
]


class StudentModel(BaseModel):
    age: int = Field(..., ge=15, le=100)
    gender: str
    nationality: str
    first_generation: bool
    disability_status: bool
    international_student: bool
    dropout: bool
    family_income_level: Literal["Low", "Middle", "High"]
    scholarship_holder: bool
    tuition_up_to_date: bool
    part_time_job: bool
    weekly_work_hours: int = Field(..., ge=0, le=80)
    commute_time_mins: int = Field(..., ge=0, le=300)
    course_type: str
    study_mode: Literal["Full-time", "Part-time", "Online"]
    semester: int = Field(..., ge=1, le=12)
    admission_grade: float = Field(..., ge=0, le=200)
    previous_qualification_grade: float = Field(..., ge=0, le=200)
    units_enrolled: int = Field(..., ge=0, le=40)
    units_passed: int = Field(..., ge=0, le=40)
    units_failed: int = Field(..., ge=0, le=40)
    gpa_semester_1: float = Field(..., ge=0, le=4)
    gpa_semester_2: float = Field(..., ge=0, le=4)
    attendance_rate: float = Field(..., ge=0, le=100)
    assignments_submitted_rate: float = Field(..., ge=0, le=100)
    missed_deadlines: int = Field(..., ge=0, le=100)
    library_visits_per_month: int = Field(..., ge=0, le=31)
    lms_logins_per_week: float = Field(..., ge=0, le=200)
    stress_level: int = Field(..., ge=1, le=10)
    mental_health_support: bool
    satisfaction_score: int = Field(..., ge=1, le=10)
    sleep_hours: float = Field(..., ge=0, le=24)
    extracurricular_activities: bool


class NewStudentModel(StudentModel):
    student_id: int = Field(..., gt=0)
    dataset_id: int


class RiskScoreModel(BaseModel):
    model_version: str
    risk_probability: float
    risk_tier: Optional[str]
    scored_at: datetime


class StudentProfileModel(NewStudentModel):
    latest_risk: Optional[RiskScoreModel] = None


class StudentPageModel(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[NewStudentModel]


class StudentFilters(BaseModel):
    """Optional query parameters shared by /data/retrieve and /stats."""
    family_income_level: Optional[Literal["Low", "Middle", "High"]] = None
    course_type: Optional[str] = None
    study_mode: Optional[Literal["Full-time", "Part-time", "Online"]] = None
    semester: Optional[int] = None
    gender: Optional[str] = None
    first_generation: Optional[bool] = None
    dropout: Optional[bool] = None


class DatasetModel(BaseModel):
    dataset_id: int
    filename: str
    gcs_raw_uri: Optional[str]
    gcs_clean_uri: Optional[str]
    row_count: int
    checksum: Optional[str]
    uploaded_at: datetime


class UploadResultModel(BaseModel):
    status: str
    dataset_id: int
    message: Optional[str] = None
    raw_file_uri: Optional[str] = None
    rows_in_file: Optional[int] = None
    rows_loaded: int
    rows_rejected: Optional[int] = None
    reject_reasons: Dict[str, int] = {}


class SummaryModel(BaseModel):
    total_students: int
    dropouts: int
    dropout_rate: float
    avg_gpa_semester_1: Optional[float]
    avg_gpa_semester_2: Optional[float]
    avg_attendance_rate: Optional[float]
    high_risk_students: int


class GroupRateModel(BaseModel):
    group: Union[bool, int, str]
    students: int
    dropouts: int
    dropout_rate: float


class DropoutByModel(BaseModel):
    factor: str
    groups: List[GroupRateModel]


class CorrelationModel(BaseModel):
    feature: str
    correlation: float


class FileModel(BaseModel):
    name: str
    size: Optional[int]
    updated: Optional[datetime]


class FileUrlModel(BaseModel):
    name: str
    url: str
    expires_in_minutes: Optional[int]


class BackupModel(BaseModel):
    uri: str
    size_bytes: int
    created_at: datetime


# Helper functions

def join_and_filter(query, filters, tables=()):
    """Join the tables a query needs and apply the optional filters.

    `tables` lists the detail tables the query's columns come from. Tables
    that a filter uses are added automatically. Joining only what is needed
    matters: counting over all five joined tables took ~117 ms, compared
    with ~0.1 ms for the students table alone (see docs/performance_report).
    """
    needed = set(tables)
    if filters.family_income_level:
        needed.add(Socioeconomic)
    if filters.course_type or filters.study_mode or \
            filters.semester is not None:
        needed.add(Enrollment)

    query = query.select_from(Student)
    for table in DETAIL_TABLES:
        if table in needed:
            query = query.join(table, table.student_id == Student.student_id)

    if filters.family_income_level:
        query = query.filter(
            Socioeconomic.family_income_level == filters.family_income_level)
    if filters.course_type:
        query = query.filter(Enrollment.course_type == filters.course_type)
    if filters.study_mode:
        query = query.filter(Enrollment.study_mode == filters.study_mode)
    if filters.semester is not None:
        query = query.filter(Enrollment.semester == filters.semester)
    if filters.gender:
        query = query.filter(Student.gender == filters.gender)
    if filters.first_generation is not None:
        query = query.filter(
            Student.first_generation == filters.first_generation)
    if filters.dropout is not None:
        query = query.filter(Student.dropout == filters.dropout)
    return query


def student_query(db, filters):
    """Query for Student objects with their four detail tables loaded."""
    query = join_and_filter(db.query(Student), filters, DETAIL_TABLES)
    return query.options(
        contains_eager(Student.socioeconomic),
        contains_eager(Student.enrollment),
        contains_eager(Student.academic_performance),
        contains_eager(Student.wellbeing),
    )


def student_to_dict(student):
    """Combine a student and its detail tables into one flat dict."""
    record = {}
    parts = [student, student.socioeconomic, student.enrollment,
             student.academic_performance, student.wellbeing]
    for part in parts:
        for column in part.__table__.columns:
            record[column.name] = getattr(part, column.name)
    return record


def student_profile(db, student_id):
    """Flat student record plus latest risk score, or None if not found."""
    student = student_query(db, StudentFilters()).filter(
        Student.student_id == student_id).first()
    if student is None:
        return None

    record = student_to_dict(student)
    risk = (db.query(RiskScore)
            .filter(RiskScore.student_id == student_id)
            .order_by(RiskScore.score_id.desc())
            .first())
    if risk:
        record["latest_risk"] = {
            "model_version": risk.model_version,
            "risk_probability": risk.risk_probability,
            "risk_tier": risk.risk_tier,
            "scored_at": risk.scored_at,
        }
    return record


def round_or_none(value, digits=3):
    return round(value, digits) if value is not None else None


def timestamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def safe_filename(name):
    """Keep only the base name and safe characters from an uploaded name."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).name)


def local_storage_path(name):
    """Path inside the local storage folder, blocking ../ tricks."""
    root = LOCAL_STORAGE_DIR.resolve()
    path = (root / name).resolve()
    if root not in path.parents:
        raise FileNotFoundError(name)
    return path


def save_file(local_path, name, content_type):
    """Store a file (e.g. raw/data.csv) in GCS or locally. Returns its URI."""
    if bucket:
        blob = bucket.blob(name)
        blob.upload_from_filename(str(local_path), content_type=content_type)
        return f"gs://{GCS_BUCKET_NAME}/{name}"
    dest = local_storage_path(name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(local_path, dest)
    return f"local://{name}"


def delete_file(name):
    if bucket:
        blob = bucket.blob(name)
        if blob.exists():
            blob.delete()
    else:
        local_storage_path(name).unlink(missing_ok=True)


def get_signed_url(name):
    """Temporary GCS download link. Raises FileNotFoundError."""
    blob = bucket.blob(name)
    if not blob.exists():
        raise FileNotFoundError(name)
    return blob.generate_signed_url(
        version="v4",
        expiration=timedelta(minutes=SIGNED_URL_MINUTES),
        method="GET",
    )


@app.get("/health")
def health(db: Session = Depends(get_db)):
    students = db.query(func.count(Student.student_id)).scalar()
    return {"status": "ok", "students": students,
            "storage": "gcs" if bucket else "local"}


@app.post("/data/upload", response_model=UploadResultModel)
def upload_dataset(file: UploadFile = File(...),
                   db: Session = Depends(get_db)):
    """Upload a CSV: store the raw file, validate it, and load it."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400,
                            detail="Please upload a .csv file")

    with tempfile.TemporaryDirectory() as tmp:
        local_path = Path(tmp) / safe_filename(file.filename)
        with open(local_path, "wb") as out:
            shutil.copyfileobj(file.file, out)

        existing = (db.query(Dataset)
                    .filter(Dataset.checksum == file_checksum(local_path))
                    .first())
        if existing:
            return {"status": "skipped",
                    "message": "This file is already loaded",
                    "dataset_id": existing.dataset_id,
                    "rows_loaded": existing.row_count}

        raw_name = f"raw/{timestamp()}_{local_path.name}"
        raw_uri = save_file(local_path, raw_name, "text/csv")
        try:
            result = load_csv(local_path, gcs_raw_uri=raw_uri)
        except (ValueError, TypeError) as error:
            delete_file(raw_name)  # files that failed to load gets deleted
            raise HTTPException(status_code=400,
                                detail=f"Could not load CSV: {error}")

    stats_cache.clear()
    result["raw_file_uri"] = raw_uri
    return result


@app.get("/data/datasets", response_model=List[DatasetModel])
def get_datasets(db: Session = Depends(get_db)):
    datasets = db.query(Dataset).order_by(Dataset.dataset_id).all()
    return [
        {
            "dataset_id": d.dataset_id,
            "filename": d.filename,
            "gcs_raw_uri": d.gcs_raw_uri,
            "gcs_clean_uri": d.gcs_clean_uri,
            "row_count": d.row_count,
            "checksum": d.checksum,
            "uploaded_at": d.uploaded_at,
        } for d in datasets
    ]


@app.delete("/data/datasets/{dataset_id}")
def delete_dataset(dataset_id: int, db: Session = Depends(get_db)):
    """Delete a dataset; the database cascades to all of its students."""
    deleted = (db.query(Dataset)
               .filter(Dataset.dataset_id == dataset_id)
               .delete())
    db.commit()
    stats_cache.clear()
    if not deleted:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {"message": f"Dataset {dataset_id} deleted"}


@app.get("/data/retrieve", response_model=StudentPageModel)
def retrieve_students(filters: StudentFilters = Depends(),
                      limit: int = 100, offset: int = 0,
                      db: Session = Depends(get_db)):
    """Paginated student records, optionally filtered."""
    if limit < 1 or limit > 1000 or offset < 0:
        raise HTTPException(status_code=400,
                            detail="limit must be 1-1000, offset >= 0")

    # Counting needs no detail tables unless a filter uses them.
    total = join_and_filter(
        db.query(func.count(Student.student_id)), filters).scalar()
    students = (student_query(db, filters)
                .order_by(Student.student_id)
                .limit(limit)
                .offset(offset)
                .all())
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [student_to_dict(s) for s in students],
    }


@app.get("/students/{student_id}", response_model=StudentProfileModel)
def get_student(student_id: int, db: Session = Depends(get_db)):
    student = student_profile(db, student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


@app.post("/students", response_model=StudentProfileModel, status_code=201)
def create_student(new_student: NewStudentModel,
                   db: Session = Depends(get_db)):
    if db.get(Dataset, new_student.dataset_id) is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if db.get(Student, new_student.student_id) is not None:
        raise HTTPException(status_code=409,
                            detail="A student with this ID already exists")

    data = new_student.model_dump()
    for model in STUDENT_TABLES:
        columns = [c.name for c in model.__table__.columns]
        db.add(model(**{name: data[name] for name in columns}))
    db.commit()
    stats_cache.clear()
    return student_profile(db, new_student.student_id)


@app.put("/students/{student_id}", response_model=StudentProfileModel)
def update_student(student_id: int, updated: StudentModel,
                   db: Session = Depends(get_db)):
    """Replace all of a student's fields."""
    if db.get(Student, student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found")

    data = updated.model_dump()
    for model in STUDENT_TABLES:
        row = db.get(model, student_id)
        for column in model.__table__.columns:
            if column.name in data:
                setattr(row, column.name, data[column.name])
    db.commit()
    stats_cache.clear()
    return student_profile(db, student_id)


@app.delete("/students/{student_id}")
def delete_student(student_id: int, db: Session = Depends(get_db)):
    """Delete a student; the database cascades to the detail tables."""
    deleted = (db.query(Student)
               .filter(Student.student_id == student_id)
               .delete())
    db.commit()
    stats_cache.clear()
    if not deleted:
        raise HTTPException(status_code=404, detail="Student not found")
    return {"message": f"Student {student_id} deleted"}


# Statistics

@app.get("/stats/summary", response_model=SummaryModel)
def get_summary(filters: StudentFilters = Depends(),
                db: Session = Depends(get_db)):
    """KPI totals for the dashboard's overview cards."""
    cache_key = ("summary", filters.model_dump_json())
    if cache_key in stats_cache:
        return stats_cache[cache_key]

    total, dropouts, gpa1, gpa2, attendance = join_and_filter(
        db.query(
            func.count(Student.student_id),
            func.sum(cast(Student.dropout, Integer)),
            func.avg(AcademicPerformance.gpa_semester_1),
            func.avg(AcademicPerformance.gpa_semester_2),
            func.avg(AcademicPerformance.attendance_rate),
        ),
        filters,
        [AcademicPerformance],
    ).one()

    # Students whose most recent risk score is "High".
    latest_scores = (db.query(func.max(RiskScore.score_id))
                     .group_by(RiskScore.student_id))
    high_risk_ids = db.query(RiskScore.student_id).filter(
        RiskScore.score_id.in_(latest_scores),
        RiskScore.risk_tier == "High",
    )
    high_risk = join_and_filter(
        db.query(func.count(Student.student_id)), filters
    ).filter(Student.student_id.in_(high_risk_ids)).scalar()

    dropouts = dropouts or 0
    result = {
        "total_students": total,
        "dropouts": dropouts,
        "dropout_rate": round(dropouts / total, 4) if total else 0.0,
        "avg_gpa_semester_1": round_or_none(gpa1),
        "avg_gpa_semester_2": round_or_none(gpa2),
        "avg_attendance_rate": round_or_none(attendance),
        "high_risk_students": high_risk,
    }
    stats_cache[cache_key] = result
    return result


@app.get("/stats/dropout-by", response_model=DropoutByModel)
def get_dropout_by(factor: str, filters: StudentFilters = Depends(),
                   db: Session = Depends(get_db)):
    """Dropout rate for each value of a categorical factor."""
    if factor not in GROUP_FACTORS:
        raise HTTPException(
            status_code=400,
            detail=f"factor must be one of: {', '.join(GROUP_FACTORS)}")

    cache_key = ("dropout-by", factor, filters.model_dump_json())
    if cache_key in stats_cache:
        return stats_cache[cache_key]

    column = GROUP_FACTORS[factor]
    rows = (join_and_filter(
                db.query(column, func.count(Student.student_id),
                         func.sum(cast(Student.dropout, Integer))),
                filters,
                [column.class_],  # the table this column belongs to
            )
            .group_by(column)
            .order_by(column)
            .all())
    result = {
        "factor": factor,
        "groups": [
            {
                "group": group,
                "students": count,
                "dropouts": dropouts,
                "dropout_rate": round(dropouts / count, 4),
            } for group, count, dropouts in rows
        ],
    }
    stats_cache[cache_key] = result
    return result


@app.get("/stats/correlations", response_model=List[CorrelationModel])
def get_correlations(filters: StudentFilters = Depends(),
                     db: Session = Depends(get_db)):
    """Correlation of each feature with dropout, strongest first."""
    cache_key = ("correlations", filters.model_dump_json())
    if cache_key in stats_cache:
        return stats_cache[cache_key]

    # Pearson correlation only needs a few totals per column, so SQLite
    # adds them up in one pass instead of sending 100,000 rows to Python
    # (~0.5 s instead of ~2.3 s; see docs/performance_report.md).
    y = cast(Student.dropout, Float)
    sums = [func.count(Student.student_id), func.sum(y), func.sum(y * y)]
    for column in CORRELATION_COLUMNS:
        x = cast(column, Float)
        sums += [func.sum(x), func.sum(x * x), func.sum(x * y)]
    row = join_and_filter(db.query(*sums), filters, DETAIL_TABLES).one()

    n, sum_y, sum_yy = row[0], row[1], row[2]
    result = []
    if n >= 2:
        y_spread = n * sum_yy - sum_y ** 2
        for i, column in enumerate(CORRELATION_COLUMNS):
            sum_x, sum_xx, sum_xy = row[3 + 3 * i: 6 + 3 * i]
            x_spread = n * sum_xx - sum_x ** 2
            # Skip columns (or a dropout value) that never change: their
            # correlation is undefined. The tolerance absorbs rounding.
            if x_spread <= 1e-9 * n * sum_xx or \
                    y_spread <= 1e-9 * n * sum_yy:
                continue
            r = (n * sum_xy - sum_x * sum_y) / math.sqrt(x_spread * y_spread)
            result.append({"feature": column.name,
                           "correlation": round(r, 4)})
        result.sort(key=lambda item: abs(item["correlation"]), reverse=True)

    stats_cache[cache_key] = result
    return result


# Files (cloud storage)

@app.get("/files", response_model=List[FileModel])
def list_files(prefix: str = ""):
    """List stored files, e.g. prefix=raw/ or prefix=backups/."""
    if bucket:
        return [{"name": b.name, "size": b.size, "updated": b.updated}
                for b in bucket.list_blobs(prefix=prefix)]

    if not LOCAL_STORAGE_DIR.exists():
        return []
    files = []
    for path in sorted(LOCAL_STORAGE_DIR.rglob("*")):
        name = path.relative_to(LOCAL_STORAGE_DIR).as_posix()
        if path.is_file() and name.startswith(prefix):
            files.append({
                "name": name,
                "size": path.stat().st_size,
                "updated": datetime.fromtimestamp(path.stat().st_mtime,
                                                  timezone.utc),
            })
    return files


@app.get("/files/url", response_model=FileUrlModel)
def get_file_url(name: str, request: Request):
    """Download link for a stored file (a signed URL when using GCS)."""
    try:
        if bucket:
            return {"name": name, "url": get_signed_url(name),
                    "expires_in_minutes": SIGNED_URL_MINUTES}
        if not local_storage_path(name).is_file():
            raise FileNotFoundError(name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="File not found")

    url = request.url_for("download_file").include_query_params(name=name)
    return {"name": name, "url": str(url), "expires_in_minutes": None}


@app.get("/files/download")
def download_file(name: str):
    """Download a stored file (redirects to a signed URL when using GCS)."""
    try:
        if bucket:
            return RedirectResponse(get_signed_url(name))
        path = local_storage_path(name)
        if not path.is_file():
            raise FileNotFoundError(name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, filename=path.name)


# Admin

@app.post("/admin/backup", response_model=BackupModel)
def backup_database():
    """Copy the SQLite database to storage under backups/."""
    created_at = datetime.now(timezone.utc)
    with tempfile.TemporaryDirectory() as tmp:
        backup_path = Path(tmp) / f"student_dropout_risk_{timestamp()}.db"

        source = engine.raw_connection()
        target = sqlite3.connect(backup_path)
        try:
            source.driver_connection.backup(target)
        finally:
            target.close()
            source.close()

        size = backup_path.stat().st_size
        uri = save_file(backup_path, f"backups/{backup_path.name}",
                        "application/x-sqlite3")
    return {"uri": uri, "size_bytes": size, "created_at": created_at}
