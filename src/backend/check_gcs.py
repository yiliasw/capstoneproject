"""Check that the Google Cloud Storage setup works."""
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv
from google.cloud import storage

load_dotenv()

TEST_NAME = "healthcheck/check_gcs_test.txt"
TEST_TEXT = "Student Dropout Risk API - GCS check"


def step(label, func):
    """Run one check, print the result, and stop on failure."""
    try:
        result = func()
        print(f"  OK    {label}")
        return result
    except Exception as error:
        print(f"  FAIL  {label}\n        {type(error).__name__}: {error}")
        sys.exit(1)


def main():
    bucket_name = os.getenv("GCS_BUCKET_NAME")
    key_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")

    print("Settings from .env")
    print(f"  GCS_BUCKET_NAME = {bucket_name}")
    print(f"  GOOGLE_APPLICATION_CREDENTIALS = {key_path}")
    if not bucket_name:
        print("\nGCS_BUCKET_NAME is not set in .env.")
        sys.exit(1)
    if not key_path or not Path(key_path).is_file():
        print("\nThe service account key file was not found at that path.")
        sys.exit(1)

    print("\nChecks")
    client = step("Load service account credentials", storage.Client)
    bucket = client.bucket(bucket_name)

    with tempfile.TemporaryDirectory() as tmp:
        local_file = Path(tmp) / "test.txt"
        local_file.write_text(TEST_TEXT)
        step("Upload a test file",
             lambda: bucket.blob(TEST_NAME).upload_from_filename(
                 str(local_file), content_type="text/plain"))

    names = step("List files",
                 lambda: [b.name for b in bucket.list_blobs(
                     prefix="healthcheck/")])
    if TEST_NAME not in names:
        print("  FAIL  Uploaded file did not appear in the list")
        sys.exit(1)

    url = step("Create a signed URL",
               lambda: bucket.blob(TEST_NAME).generate_signed_url(
                   version="v4", expiration=timedelta(minutes=5),
                   method="GET"))

    def download():
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        if response.text != TEST_TEXT:
            raise ValueError("Downloaded text does not match")

    step("Download through the signed URL", download)
    step("Delete the test file", lambda: bucket.blob(TEST_NAME).delete())

    print("\nGoogle Cloud Storage is set up correctly.")


if __name__ == "__main__":
    main()
