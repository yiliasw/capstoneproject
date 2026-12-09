"""Tests for /health and the /data endpoints."""
from tests.helpers import make_student, sample_students, write_csv


def upload(client, path, filename=None):
    with open(path, "rb") as f:
        return client.post(
            "/data/upload",
            files={"file": (filename or path.name, f, "text/csv")},
        )


# ---------- /health ----------

def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "students": 10,
                               "storage": "local"}


# ---------- /data/upload ----------

def test_upload_new_csv(client, tmp_path):
    rows = [make_student(101), make_student(102),
            make_student(103, attendance_rate=140)]
    response = upload(client, write_csv(rows, tmp_path / "new.csv"))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "loaded"
    assert body["dataset_id"] == 2
    assert body["rows_loaded"] == 2
    assert body["reject_reasons"] == {"attendance_rate out of range": 1}
    assert body["raw_file_uri"].startswith("local://raw/")
    assert client.get("/health").json()["students"] == 12

    # The raw file was stored and can be listed.
    files = client.get("/files", params={"prefix": "raw/"}).json()
    assert len(files) == 1


def test_upload_same_file_twice_is_skipped(client, tmp_path):
    path = write_csv([make_student(101)], tmp_path / "new.csv")
    upload(client, path)
    response = upload(client, path)

    assert response.status_code == 200
    assert response.json()["status"] == "skipped"
    assert len(client.get("/data/datasets").json()) == 2


def test_upload_rejects_non_csv(client):
    response = client.post(
        "/data/upload", files={"file": ("notes.txt", b"hi", "text/plain")})

    assert response.status_code == 400
    assert response.json()["detail"] == "Please upload a .csv file"


def test_upload_csv_missing_columns(client):
    response = client.post(
        "/data/upload", files={"file": ("bad.csv", b"a,b\n1,2\n", "text/csv")})

    assert response.status_code == 400
    assert "missing columns" in response.json()["detail"]
    # The failed upload's raw file was cleaned up.
    assert client.get("/files").json() == []


def test_upload_empty_csv(client):
    response = client.post(
        "/data/upload", files={"file": ("empty.csv", b"", "text/csv")})

    assert response.status_code == 400


def test_upload_with_existing_student_ids(client, tmp_path):
    rows = [make_student(1, age=30)]  # ID 1 is already in the sample data
    response = upload(client, write_csv(rows, tmp_path / "dupes.csv"))

    assert response.status_code == 400
    assert "already exist" in response.json()["detail"]
    assert len(client.get("/data/datasets").json()) == 1
    assert client.get("/files").json() == []


def test_upload_filename_is_made_safe(client, tmp_path):
    path = write_csv([make_student(101)], tmp_path / "x.csv")
    response = upload(client, path, filename="../../my data.csv")

    assert response.status_code == 200
    assert response.json()["raw_file_uri"].endswith("_my_data.csv")


# ---------- /data/datasets ----------

def test_list_datasets(client):
    response = client.get("/data/datasets")

    assert response.status_code == 200
    datasets = response.json()
    assert len(datasets) == 1
    assert datasets[0]["dataset_id"] == 1
    assert datasets[0]["filename"] == "sample.csv"
    assert datasets[0]["row_count"] == 10


def test_delete_dataset_removes_its_students(client, tmp_path):
    upload(client, write_csv([make_student(101), make_student(102)],
                             tmp_path / "new.csv"))
    response = client.delete("/data/datasets/2")

    assert response.status_code == 200
    assert response.json() == {"message": "Dataset 2 deleted"}
    assert client.get("/health").json()["students"] == 10
    assert client.get("/students/101").status_code == 404


def test_delete_missing_dataset(client):
    response = client.delete("/data/datasets/999")

    assert response.status_code == 404


# ---------- /data/retrieve ----------

def test_retrieve_first_page(client):
    response = client.get("/data/retrieve", params={"limit": 3})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 10
    assert body["limit"] == 3
    assert [s["student_id"] for s in body["items"]] == [1, 2, 3]
    # Each item combines fields from all five tables.
    first = body["items"][0]
    assert first["family_income_level"] == "Low"
    assert first["course_type"] == "STEM"
    assert first["gpa_semester_1"] == 1.0
    assert first["stress_level"] == 5


def test_retrieve_with_offset(client):
    body = client.get("/data/retrieve",
                      params={"limit": 5, "offset": 8}).json()

    assert [s["student_id"] for s in body["items"]] == [9, 10]


def test_retrieve_with_filters(client):
    body = client.get("/data/retrieve", params={
        "family_income_level": "Low", "course_type": "STEM"}).json()

    assert body["total"] == 2
    assert [s["student_id"] for s in body["items"]] == [1, 3]


def test_retrieve_with_every_filter(client):
    body = client.get("/data/retrieve", params={
        "family_income_level": "Middle", "course_type": "STEM",
        "study_mode": "Full-time", "semester": 1, "gender": "Male",
        "first_generation": True, "dropout": True,
    }).json()

    assert [s["student_id"] for s in body["items"]] == [5]


def test_retrieve_rejects_bad_limit(client):
    assert client.get("/data/retrieve",
                      params={"limit": 0}).status_code == 400
    assert client.get("/data/retrieve",
                      params={"limit": 5000}).status_code == 400
    assert client.get("/data/retrieve",
                      params={"offset": -1}).status_code == 400


def test_retrieve_rejects_unknown_income_level(client):
    response = client.get("/data/retrieve",
                          params={"family_income_level": "Rich"})

    assert response.status_code == 422


def test_sample_data_matches_helper(client):
    """Guard: the numbers in other tests assume this sample data."""
    assert len(sample_students()) == 10
    assert client.get("/data/retrieve").json()["total"] == 10
