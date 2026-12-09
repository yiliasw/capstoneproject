"""Shared test setup and fixtures.

The environment variables below are set BEFORE the app is imported, so the
tests use a throwaway database and storage folder instead of the real ones.
"""
import os
import shutil
import tempfile
from pathlib import Path

TEST_DIR = Path(tempfile.mkdtemp(prefix="dropout_tests_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_DIR / 'test.db').as_posix()}"
os.environ["LOCAL_STORAGE_DIR"] = str(TEST_DIR / "storage")
os.environ["GCS_BUCKET_NAME"] = ""  # always use local storage in tests

# These imports must come after the environment variables above, because
# the app reads DATABASE_URL when it is imported. "noqa: E402" tells flake8
# this is intentional.
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src.backend.database import Base, engine  # noqa: E402
from src.backend.load_data import load_csv  # noqa: E402
from src.backend.main import app, stats_cache  # noqa: E402
from tests.helpers import sample_students, write_csv  # noqa: E402


def reset_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    shutil.rmtree(os.environ["LOCAL_STORAGE_DIR"], ignore_errors=True)
    stats_cache.clear()  # cached stats from the previous test


@pytest.fixture
def empty_db():
    """A database with all tables but no rows."""
    reset_database()


@pytest.fixture
def client(tmp_path):
    """Test client backed by a fresh database holding the 10 sample students.

    Every test that uses this starts from the same state.
    """
    reset_database()
    load_csv(write_csv(sample_students(), tmp_path / "sample.csv"))
    with TestClient(app) as test_client:
        yield test_client


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    shutil.rmtree(TEST_DIR, ignore_errors=True)
