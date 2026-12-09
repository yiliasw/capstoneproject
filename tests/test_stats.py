"""Tests for the /stats endpoints.

Expected numbers come from the sample data in tests/helpers.py:
10 students, dropouts are 1, 2 and 5.
"""
import pytest

from src.backend.database import RiskScore, SessionLocal
from src.backend.main import stats_cache
from tests.helpers import make_student, student_body, write_csv


# ---------- /stats/summary ----------

def test_summary(client):
    response = client.get("/stats/summary")

    assert response.status_code == 200
    assert response.json() == {
        "total_students": 10,
        "dropouts": 3,
        "dropout_rate": 0.3,
        "avg_gpa_semester_1": 2.4,  # (3 x 1.0 + 7 x 3.0) / 10
        "avg_gpa_semester_2": 3.0,
        "avg_attendance_rate": 78.0,  # (3 x 50 + 7 x 90) / 10
        "high_risk_students": 0,
    }


def test_summary_with_filter(client):
    summary = client.get("/stats/summary",
                         params={"family_income_level": "Low"}).json()

    assert summary["total_students"] == 4
    assert summary["dropouts"] == 2
    assert summary["dropout_rate"] == 0.5


def test_summary_with_no_matching_students(client):
    summary = client.get("/stats/summary", params={
        "gender": "Male", "family_income_level": "High"}).json()

    assert summary["total_students"] == 0
    assert summary["dropouts"] == 0
    assert summary["dropout_rate"] == 0.0
    assert summary["avg_gpa_semester_1"] is None


def test_summary_counts_latest_high_risk_scores(client):
    with SessionLocal() as db:
        db.add_all([
            # Student 1 was High, but the latest score is Low.
            RiskScore(student_id=1, model_version="v1",
                      risk_probability=0.9, risk_tier="High"),
            RiskScore(student_id=1, model_version="v2",
                      risk_probability=0.1, risk_tier="Low"),
            # Students 2 and 3 are currently High.
            RiskScore(student_id=2, model_version="v1",
                      risk_probability=0.8, risk_tier="High"),
            RiskScore(student_id=3, model_version="v1",
                      risk_probability=0.2, risk_tier="Low"),
            RiskScore(student_id=3, model_version="v2",
                      risk_probability=0.7, risk_tier="High"),
        ])
        db.commit()

    assert client.get("/stats/summary").json()["high_risk_students"] == 2
    # Of the dropouts (1, 2, 5), only student 2 is currently High.
    dropouts_only = client.get("/stats/summary",
                               params={"dropout": True}).json()
    assert dropouts_only["high_risk_students"] == 1


# ---------- /stats/dropout-by ----------

def test_dropout_by_income(client):
    response = client.get("/stats/dropout-by",
                          params={"factor": "family_income_level"})

    assert response.status_code == 200
    assert response.json() == {
        "factor": "family_income_level",
        "groups": [
            {"group": "High", "students": 3, "dropouts": 0,
             "dropout_rate": 0.0},
            {"group": "Low", "students": 4, "dropouts": 2,
             "dropout_rate": 0.5},
            {"group": "Middle", "students": 3, "dropouts": 1,
             "dropout_rate": 0.3333},
        ],
    }


def test_dropout_by_yes_no_factor(client):
    groups = client.get("/stats/dropout-by",
                        params={"factor": "first_generation"}).json()["groups"]

    assert groups == [
        {"group": False, "students": 5, "dropouts": 1, "dropout_rate": 0.2},
        {"group": True, "students": 5, "dropouts": 2, "dropout_rate": 0.4},
    ]


def test_dropout_by_with_filter(client):
    groups = client.get("/stats/dropout-by", params={
        "factor": "semester", "course_type": "STEM"}).json()["groups"]

    # STEM students are 1, 3, 5 (semester 1) and 7, 9 (semester 2).
    assert groups == [
        {"group": 1, "students": 3, "dropouts": 2, "dropout_rate": 0.6667},
        {"group": 2, "students": 2, "dropouts": 0, "dropout_rate": 0.0},
    ]


@pytest.mark.parametrize("factor", ["gender", "nationality", "course_type",
                                    "study_mode", "part_time_job"])
def test_dropout_by_other_factors_add_up(client, factor):
    groups = client.get("/stats/dropout-by",
                        params={"factor": factor}).json()["groups"]

    assert sum(g["students"] for g in groups) == 10
    assert sum(g["dropouts"] for g in groups) == 3


def test_dropout_by_unknown_factor(client):
    response = client.get("/stats/dropout-by", params={"factor": "person_id"})

    assert response.status_code == 400
    assert "factor must be one of" in response.json()["detail"]


def test_dropout_by_requires_factor(client):
    assert client.get("/stats/dropout-by").status_code == 422


# ---------- /stats/correlations ----------

def test_correlations(client):
    response = client.get("/stats/correlations")

    assert response.status_code == 200
    results = {r["feature"]: r["correlation"] for r in response.json()}
    # Every dropout has GPA 1.0 and attendance 50, so both are perfect.
    assert results["gpa_semester_1"] == -1.0
    assert results["attendance_rate"] == -1.0
    # Columns that never change (like age) have no correlation and are left
    # out instead of returning NaN.
    assert "age" not in results


def test_correlations_sorted_strongest_first(client):
    values = [abs(r["correlation"])
              for r in client.get("/stats/correlations").json()]

    assert values == sorted(values, reverse=True)


def test_correlations_with_too_few_students(client):
    response = client.get("/stats/correlations", params={
        "gender": "Male", "family_income_level": "High"})

    assert response.status_code == 200
    assert response.json() == []


# ---------- Caching ----------

def test_stats_results_are_cached(client):
    urls = ["/stats/summary", "/stats/dropout-by?factor=gender",
            "/stats/correlations"]
    first = [client.get(url).json() for url in urls]
    assert len(stats_cache) == 3

    second = [client.get(url).json() for url in urls]
    assert second == first
    assert len(stats_cache) == 3  # served from the cache, nothing new added


def test_different_filters_are_cached_separately(client):
    everyone = client.get("/stats/summary").json()
    low = client.get("/stats/summary",
                     params={"family_income_level": "Low"}).json()

    assert everyone["total_students"] == 10
    assert low["total_students"] == 4
    assert len(stats_cache) == 2


def test_creating_a_student_clears_the_cache(client):
    assert client.get("/stats/summary").json()["total_students"] == 10
    client.post("/students", json=student_body(50, dropout=1))

    summary = client.get("/stats/summary").json()
    assert summary["total_students"] == 11
    assert summary["dropouts"] == 4


def test_updating_a_student_clears_the_cache(client):
    client.get("/stats/summary")
    body = student_body(4, family_income_level="Low", dropout=1)
    body.pop("student_id")
    body.pop("dataset_id")
    client.put("/students/4", json=body)

    assert client.get("/stats/summary").json()["dropouts"] == 4


def test_deleting_a_student_clears_the_cache(client):
    client.get("/stats/summary")
    client.delete("/students/1")

    assert client.get("/stats/summary").json()["total_students"] == 9


def test_upload_and_dataset_delete_clear_the_cache(client, tmp_path):
    client.get("/stats/summary")
    path = write_csv([make_student(101), make_student(102)],
                     tmp_path / "new.csv")
    with open(path, "rb") as f:
        client.post("/data/upload",
                    files={"file": ("new.csv", f, "text/csv")})
    assert client.get("/stats/summary").json()["total_students"] == 12

    client.delete("/data/datasets/2")
    assert client.get("/stats/summary").json()["total_students"] == 10
