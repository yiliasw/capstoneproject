"""HTTP client for the Student Dropout Risk FastAPI backend."""
import os
from typing import Any, Dict, List, Optional

import requests
from dotenv import load_dotenv

load_dotenv()

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
DEFAULT_TIMEOUT = 30
LONG_TIMEOUT = 120

GROUP_FACTORS = [
    "family_income_level",
    "course_type",
    "study_mode",
    "semester",
    "gender",
    "nationality",
    "first_generation",
    "disability_status",
    "international_student",
    "scholarship_holder",
    "tuition_up_to_date",
    "part_time_job",
    "mental_health_support",
    "extracurricular_activities",
]


class APIError(Exception):
    """Raised when the backend returns an error or cannot be reached."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


def _extract_error_detail(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text or f"HTTP {response.status_code}"

    detail = payload.get("detail")
    if isinstance(detail, list):
        parts = []
        for err in detail:
            loc = ".".join(str(x) for x in err.get("loc", []))
            msg = err.get("msg", "Invalid value")
            parts.append(f"{loc}: {msg}" if loc else msg)
        return "; ".join(parts)
    if detail:
        return str(detail)
    return f"HTTP {response.status_code}"


def _clean_params(params: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not params:
        return {}
    return {k: v for k, v in params.items() if v is not None and v != ""}


def _request(
    method: str,
    path: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    json: Optional[Dict[str, Any]] = None,
    files: Optional[Dict[str, Any]] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Any:
    url = f"{API_BASE_URL}{path}"
    try:
        response = requests.request(
            method,
            url,
            params=_clean_params(params),
            json=json,
            files=files,
            timeout=timeout,
        )
    except requests.ConnectionError as exc:
        raise APIError(
            f"Cannot connect to backend at {API_BASE_URL}. "
            "Start FastAPI with: uvicorn src.backend.main:app --reload"
        ) from exc
    except requests.Timeout as exc:
        raise APIError(
            f"Request to {path} timed out after {timeout}s."
        ) from exc
    except requests.RequestException as exc:
        raise APIError(f"Network error calling {path}: {exc}") from exc

    if not response.ok:
        detail = _extract_error_detail(response)
        raise APIError(detail, status_code=response.status_code)

    return response.json()


# Health & Statistics

def get_health() -> Dict[str, Any]:
    return _request("GET", "/health")


def get_summary(filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return _request("GET", "/stats/summary", params=filters)


def get_dropout_by(
    factor: str, filters: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    params = dict(filters or {})
    params["factor"] = factor
    return _request("GET", "/stats/dropout-by", params=params)


def get_correlations(
    filters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    return _request("GET", "/stats/correlations", params=filters)


# Data & Students

def retrieve_students(
    filters: Optional[Dict[str, Any]] = None,
    limit: int = 100,
    offset: int = 0,
) -> Dict[str, Any]:
    params = dict(filters or {})
    params["limit"] = limit
    params["offset"] = offset
    return _request("GET", "/data/retrieve", params=params)


def get_student(student_id: int) -> Dict[str, Any]:
    return _request("GET", f"/students/{student_id}")


def create_student(payload: Dict[str, Any]) -> Dict[str, Any]:
    return _request("POST", "/students", json=payload)


def update_student(
    student_id: int, payload: Dict[str, Any]
) -> Dict[str, Any]:
    return _request("PUT", f"/students/{student_id}", json=payload)


def delete_student(student_id: int) -> Dict[str, Any]:
    return _request("DELETE", f"/students/{student_id}")


# Datasets, Files & Admin

def get_datasets() -> List[Dict[str, Any]]:
    return _request("GET", "/data/datasets")


def upload_dataset(filename: str, content: bytes) -> Dict[str, Any]:
    files = {"file": (filename, content, "text/csv")}
    return _request(
        "POST", "/data/upload", files=files, timeout=LONG_TIMEOUT
    )


def delete_dataset(dataset_id: int) -> Dict[str, Any]:
    return _request("DELETE", f"/data/datasets/{dataset_id}")


def list_files(prefix: str = "") -> List[Dict[str, Any]]:
    return _request("GET", "/files", params={"prefix": prefix})


def get_file_url(name: str) -> Dict[str, Any]:
    return _request("GET", "/files/url", params={"name": name})


def backup_database() -> Dict[str, Any]:
    return _request("POST", "/admin/backup", timeout=LONG_TIMEOUT)
