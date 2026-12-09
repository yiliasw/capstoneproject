"""Tests for the /files and /admin/backup endpoints.

Most tests use local storage. The GCS tests swap in a fake bucket, so the
cloud code is tested without real Google Cloud credentials.
"""
import os
import sqlite3
from datetime import datetime, timezone

import pytest

from src.backend import main
from tests.helpers import make_student, write_csv


# ---------- Local storage ----------

def test_list_files_when_storage_is_empty(client):
    assert client.get("/files").json() == []


def test_backup_creates_a_copy_of_the_database(client, tmp_path):
    response = client.post("/admin/backup")

    assert response.status_code == 200
    backup = response.json()
    assert backup["uri"].startswith("local://backups/student_dropout_risk_")
    assert backup["size_bytes"] > 0

    # Download the backup and check it really holds the students.
    name = backup["uri"].removeprefix("local://")
    download = client.get("/files/download", params={"name": name})
    assert download.status_code == 200
    copy_path = tmp_path / "copy.db"
    copy_path.write_bytes(download.content)
    with sqlite3.connect(copy_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    assert count == 10


def test_list_files_with_prefix(client, tmp_path):
    client.post("/admin/backup")
    path = write_csv([make_student(101)], tmp_path / "new.csv")
    with open(path, "rb") as f:
        client.post("/data/upload",
                    files={"file": ("new.csv", f, "text/csv")})

    all_files = client.get("/files").json()
    backups = client.get("/files", params={"prefix": "backups/"}).json()
    raw = client.get("/files", params={"prefix": "raw/"}).json()

    assert len(all_files) == 2
    assert len(backups) == 1 and backups[0]["name"].startswith("backups/")
    assert len(raw) == 1 and raw[0]["name"].startswith("raw/")
    assert raw[0]["size"] > 0


def test_file_url_points_to_download(client):
    name = client.post("/admin/backup").json()["uri"].removeprefix(
        "local://")
    response = client.get("/files/url", params={"name": name})

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == name
    assert "/files/download?name=" in body["url"]
    assert body["expires_in_minutes"] is None
    assert client.get(body["url"]).status_code == 200


def test_missing_file_returns_404(client):
    assert client.get("/files/url",
                      params={"name": "raw/nope.csv"}).status_code == 404
    assert client.get("/files/download",
                      params={"name": "raw/nope.csv"}).status_code == 404


@pytest.mark.parametrize("name", ["../test.db", "../../secret.txt",
                                  "raw/../../test.db"])
def test_paths_outside_storage_are_blocked(client, name):
    assert client.get("/files/url", params={"name": name}).status_code == 404
    assert client.get("/files/download",
                      params={"name": name}).status_code == 404


# ---------- Google Cloud Storage (fake bucket) ----------

class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket = bucket
        self.name = name
        self.size = None
        self.updated = None

    def upload_from_filename(self, filename, content_type=None):
        self.size = os.path.getsize(filename)
        self.updated = datetime.now(timezone.utc)
        self.bucket.files[self.name] = self

    def exists(self):
        return self.name in self.bucket.files

    def delete(self):
        del self.bucket.files[self.name]

    def generate_signed_url(self, version, expiration, method):
        minutes = int(expiration.total_seconds() // 60)
        return f"https://storage.example/{self.name}?expires={minutes}m"


class FakeBucket:
    def __init__(self):
        self.files = {}

    def blob(self, name):
        return self.files.get(name) or FakeBlob(self, name)

    def list_blobs(self, prefix=""):
        return [blob for name, blob in sorted(self.files.items())
                if name.startswith(prefix)]


@pytest.fixture
def gcs(monkeypatch):
    bucket = FakeBucket()
    monkeypatch.setattr(main, "bucket", bucket)
    monkeypatch.setattr(main, "GCS_BUCKET_NAME", "test-bucket")
    return bucket


def test_health_reports_gcs(client, gcs):
    assert client.get("/health").json()["storage"] == "gcs"


def test_upload_stores_raw_file_in_gcs(client, gcs, tmp_path):
    path = write_csv([make_student(101)], tmp_path / "new.csv")
    with open(path, "rb") as f:
        body = client.post("/data/upload",
                           files={"file": ("new.csv", f, "text/csv")}).json()

    assert body["raw_file_uri"].startswith("gs://test-bucket/raw/")
    assert len(gcs.files) == 1
    files = client.get("/files", params={"prefix": "raw/"}).json()
    assert files[0]["size"] == os.path.getsize(path)


def test_failed_upload_is_deleted_from_gcs(client, gcs):
    response = client.post(
        "/data/upload", files={"file": ("bad.csv", b"a,b\n1,2\n", "text/csv")})

    assert response.status_code == 400
    assert gcs.files == {}


def test_backup_to_gcs(client, gcs):
    backup = client.post("/admin/backup").json()

    assert backup["uri"].startswith("gs://test-bucket/backups/")
    assert len(gcs.files) == 1


def test_signed_url_from_gcs(client, gcs):
    name = client.post("/admin/backup").json()["uri"].removeprefix(
        "gs://test-bucket/")
    body = client.get("/files/url", params={"name": name}).json()

    assert body["url"] == f"https://storage.example/{name}?expires=15m"
    assert body["expires_in_minutes"] == 15


def test_download_redirects_to_signed_url(client, gcs):
    name = client.post("/admin/backup").json()["uri"].removeprefix(
        "gs://test-bucket/")
    response = client.get("/files/download", params={"name": name},
                          follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"].startswith(
        f"https://storage.example/{name}")


def test_missing_gcs_file_returns_404(client, gcs):
    assert client.get("/files/url",
                      params={"name": "raw/nope.csv"}).status_code == 404
    assert client.get("/files/download",
                      params={"name": "raw/nope.csv"}).status_code == 404
