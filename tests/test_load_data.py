"""Tests for the CSV loader (src/backend/load_data.py)."""
import pandas as pd
import pytest

from src.backend.database import Dataset, SessionLocal, Student
from src.backend.load_data import clean, file_checksum, load_csv, validate
from tests.helpers import make_student, sample_students, write_csv


def test_load_csv_inserts_every_table(empty_db, tmp_path):
    result = load_csv(write_csv(sample_students(), tmp_path / "s.csv"))

    assert result["status"] == "loaded"
    assert result["rows_in_file"] == 10
    assert result["rows_loaded"] == 10
    assert result["rows_rejected"] == 0
    with SessionLocal() as db:
        student = db.get(Student, 1)
        assert student.dropout is True
        assert student.socioeconomic.family_income_level == "Low"
        assert student.enrollment.course_type == "STEM"
        assert student.academic_performance.gpa_semester_1 == 1.0
        assert student.wellbeing.stress_level == 5
        assert db.query(Dataset).one().row_count == 10


def test_loading_same_file_twice_is_skipped(empty_db, tmp_path):
    path = write_csv(sample_students(), tmp_path / "s.csv")
    load_csv(path)
    second = load_csv(path)

    assert second["status"] == "skipped"
    with SessionLocal() as db:
        assert db.query(Dataset).count() == 1
        assert db.query(Student).count() == 10


def test_invalid_rows_are_rejected_with_reasons(empty_db, tmp_path):
    rows = [
        make_student(1),
        make_student(2, gpa_semester_1=9.5),
        make_student(3, family_income_level="Rich"),
        make_student(4, dropout=2),
        make_student(1),  # duplicate ID
    ]
    result = load_csv(write_csv(rows, tmp_path / "bad.csv"))

    assert result["rows_loaded"] == 1
    assert result["rows_rejected"] == 4
    assert result["reject_reasons"] == {
        "gpa_semester_1 out of range": 1,
        "invalid family_income_level": 1,
        "dropout not 0/1": 1,
        "duplicate person_id": 1,
    }


def test_colliding_student_ids_save_nothing(empty_db, tmp_path):
    load_csv(write_csv(sample_students(), tmp_path / "first.csv"))
    # Same IDs, different content, so the checksum differs.
    rows = [make_student(1, age=30), make_student(99)]

    with pytest.raises(ValueError, match="already exist"):
        load_csv(write_csv(rows, tmp_path / "second.csv"))
    with SessionLocal() as db:
        assert db.query(Dataset).count() == 1
        assert db.get(Student, 99) is None


def test_validate_rejects_missing_values():
    df = pd.DataFrame([make_student(1), make_student(2, age=None)])
    valid, rejected = validate(df)

    assert list(valid["person_id"]) == [1]
    assert list(rejected["reject_reason"]) == ["missing values"]


def test_validate_requires_all_columns():
    df = pd.DataFrame([make_student(1)]).drop(columns=["gpa_semester_1"])
    with pytest.raises(ValueError, match="gpa_semester_1"):
        validate(df)


def test_clean_renames_id_and_converts_booleans():
    df = clean(pd.DataFrame([make_student(7, first_generation=1,
                                          gender="  Male ")]))

    assert "student_id" in df.columns and "person_id" not in df.columns
    assert df["first_generation"].dtype == bool
    assert bool(df.loc[0, "first_generation"]) is True
    assert df.loc[0, "gender"] == "Male"


def test_file_checksum_depends_on_content(tmp_path):
    a = write_csv([make_student(1)], tmp_path / "a.csv")
    b = write_csv([make_student(1)], tmp_path / "b.csv")
    c = write_csv([make_student(2)], tmp_path / "c.csv")

    assert file_checksum(a) == file_checksum(b)
    assert file_checksum(a) != file_checksum(c)
