"""Tests for the /students CRUD endpoints."""
from src.backend.database import (
    AcademicPerformance, RiskScore, SessionLocal, Socioeconomic,
)
from tests.helpers import student_body


def update_body(**overrides):
    """JSON body for PUT /students/{id} (no IDs)."""
    body = student_body(1, **overrides)
    body.pop("student_id")
    body.pop("dataset_id")
    return body


# ---------- GET ----------

def test_get_student(client):
    response = client.get("/students/2")

    assert response.status_code == 200
    student = response.json()
    assert student["student_id"] == 2
    assert student["dataset_id"] == 1
    assert student["dropout"] is True
    assert student["family_income_level"] == "Low"
    assert student["course_type"] == "Business"
    assert student["latest_risk"] is None


def test_get_student_includes_latest_risk_score(client):
    with SessionLocal() as db:
        db.add(RiskScore(student_id=3, model_version="v1",
                         risk_probability=0.2, risk_tier="Low"))
        db.add(RiskScore(student_id=3, model_version="v2",
                         risk_probability=0.8, risk_tier="High"))
        db.commit()

    risk = client.get("/students/3").json()["latest_risk"]

    assert risk["model_version"] == "v2"
    assert risk["risk_probability"] == 0.8
    assert risk["risk_tier"] == "High"


def test_get_missing_student(client):
    response = client.get("/students/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Student not found"


# ---------- POST ----------

def test_create_student(client):
    response = client.post("/students", json=student_body(
        50, gpa_semester_1=2.5, family_income_level="High"))

    assert response.status_code == 201
    assert response.json()["student_id"] == 50
    saved = client.get("/students/50").json()
    assert saved["gpa_semester_1"] == 2.5
    assert saved["family_income_level"] == "High"
    assert client.get("/health").json()["students"] == 11


def test_create_duplicate_student(client):
    response = client.post("/students", json=student_body(1))

    assert response.status_code == 409


def test_create_student_in_missing_dataset(client):
    response = client.post("/students", json=student_body(50, dataset_id=9))

    assert response.status_code == 404
    assert response.json()["detail"] == "Dataset not found"


def test_create_student_with_invalid_values(client):
    for field, bad_value in [("gpa_semester_1", 7),
                             ("family_income_level", "Rich"),
                             ("study_mode", "Weekends"),
                             ("stress_level", 0)]:
        response = client.post("/students",
                               json=student_body(50, **{field: bad_value}))
        assert response.status_code == 422, field

    assert client.get("/students/50").status_code == 404


def test_create_student_missing_field(client):
    body = student_body(50)
    del body["age"]

    assert client.post("/students", json=body).status_code == 422


# ---------- PUT ----------

def test_update_student(client):
    response = client.put("/students/4", json=update_body(
        gpa_semester_1=1.25, family_income_level="High", stress_level=9))

    assert response.status_code == 200
    updated = response.json()
    assert updated["student_id"] == 4
    assert updated["gpa_semester_1"] == 1.25
    assert updated["family_income_level"] == "High"
    assert updated["stress_level"] == 9


def test_update_missing_student(client):
    response = client.put("/students/999", json=update_body())

    assert response.status_code == 404


def test_update_with_invalid_value(client):
    response = client.put("/students/4",
                          json=update_body(attendance_rate=150))

    assert response.status_code == 422
    assert client.get("/students/4").json()["attendance_rate"] == 90.0


# ---------- DELETE ----------

def test_delete_student_removes_related_rows(client):
    response = client.delete("/students/6")

    assert response.status_code == 200
    assert response.json() == {"message": "Student 6 deleted"}
    assert client.get("/students/6").status_code == 404
    with SessionLocal() as db:
        assert db.get(Socioeconomic, 6) is None
        assert db.get(AcademicPerformance, 6) is None


def test_delete_missing_student(client):
    response = client.delete("/students/999")

    assert response.status_code == 404
