"""Unit tests for the Streamlit frontend API client."""
from unittest.mock import MagicMock, patch

import pytest
import requests

from src.frontend import api_client


def _mock_response(status_code=200, json_data=None, text=""):
    """Build a mock requests.Response object."""
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.text = text
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON body")
    return resp


# Parameter cleaning & endpoint wrappers

def test_clean_params_drops_empty_and_preserves_falsy_values():
    cleaned = api_client._clean_params({
        "family_income_level": "Low",
        "course_type": None,
        "gender": "",
        "dropout": False,
        "offset": 0,
    })
    assert cleaned == {
        "family_income_level": "Low",
        "dropout": False,
        "offset": 0,
    }


@patch("src.frontend.api_client.requests.request")
def test_get_health(mock_req):
    payload = {"status": "ok", "students": 100, "storage": "local"}
    mock_req.return_value = _mock_response(200, payload)

    result = api_client.get_health()

    assert result == payload
    mock_req.assert_called_once_with(
        "GET",
        f"{api_client.API_BASE_URL}/health",
        params={},
        json=None,
        files=None,
        timeout=api_client.DEFAULT_TIMEOUT,
    )


@patch("src.frontend.api_client.requests.request")
def test_get_summary_forwards_filters(mock_req):
    mock_req.return_value = _mock_response(200, {"total_students": 42})

    result = api_client.get_summary({
        "family_income_level": "Low",
        "course_type": None,
        "dropout": False,
    })

    assert result["total_students"] == 42
    _, kwargs = mock_req.call_args
    assert kwargs["params"] == {
        "family_income_level": "Low",
        "dropout": False,
    }


@patch("src.frontend.api_client.requests.request")
def test_get_dropout_by_adds_factor_param(mock_req):
    mock_req.return_value = _mock_response(
        200, {"factor": "semester", "groups": []}
    )

    api_client.get_dropout_by("semester", {"course_type": "STEM"})

    _, kwargs = mock_req.call_args
    assert kwargs["params"] == {"course_type": "STEM", "factor": "semester"}


@patch("src.frontend.api_client.requests.request")
def test_get_correlations(mock_req):
    expected = [{"feature": "attendance_rate", "correlation": -0.52}]
    mock_req.return_value = _mock_response(200, expected)

    result = api_client.get_correlations({"study_mode": "Online"})

    assert result == expected
    args, kwargs = mock_req.call_args
    assert args == ("GET", f"{api_client.API_BASE_URL}/stats/correlations")
    assert kwargs["params"] == {"study_mode": "Online"}


@patch("src.frontend.api_client.requests.request")
def test_retrieve_students_pagination_and_filters(mock_req):
    mock_req.return_value = _mock_response(
        200, {"total": 200, "limit": 50, "offset": 100, "items": []}
    )

    api_client.retrieve_students(
        filters={"semester": 2}, limit=50, offset=100
    )

    args, kwargs = mock_req.call_args
    assert args == ("GET", f"{api_client.API_BASE_URL}/data/retrieve")
    assert kwargs["params"] == {"semester": 2, "limit": 50, "offset": 100}


@patch("src.frontend.api_client.requests.request")
def test_student_crud_endpoints(mock_req):
    sample = {"student_id": 7, "age": 21}
    mock_req.return_value = _mock_response(200, sample)

    assert api_client.get_student(7) == sample
    assert mock_req.call_args[0] == (
        "GET", f"{api_client.API_BASE_URL}/students/7"
    )

    api_client.create_student(sample)
    assert mock_req.call_args[0] == (
        "POST", f"{api_client.API_BASE_URL}/students"
    )
    assert mock_req.call_args[1]["json"] == sample

    api_client.update_student(7, {"age": 22})
    assert mock_req.call_args[0] == (
        "PUT", f"{api_client.API_BASE_URL}/students/7"
    )
    assert mock_req.call_args[1]["json"] == {"age": 22}

    api_client.delete_student(7)
    assert mock_req.call_args[0] == (
        "DELETE", f"{api_client.API_BASE_URL}/students/7"
    )


@patch("src.frontend.api_client.requests.request")
def test_upload_dataset_uses_multipart_and_long_timeout(mock_req):
    mock_req.return_value = _mock_response(
        200, {"status": "loaded", "dataset_id": 1, "rows_loaded": 10}
    )

    result = api_client.upload_dataset("students.csv", b"person_id\n1\n")

    assert result["status"] == "loaded"
    args, kwargs = mock_req.call_args
    assert args == ("POST", f"{api_client.API_BASE_URL}/data/upload")
    assert kwargs["files"] == {
        "file": ("students.csv", b"person_id\n1\n", "text/csv")
    }
    assert kwargs["timeout"] == api_client.LONG_TIMEOUT


@patch("src.frontend.api_client.requests.request")
def test_datasets_files_and_backup(mock_req):
    mock_req.return_value = _mock_response(200, [])
    api_client.get_datasets()
    assert mock_req.call_args[0] == (
        "GET", f"{api_client.API_BASE_URL}/data/datasets"
    )

    api_client.delete_dataset(3)
    assert mock_req.call_args[0] == (
        "DELETE", f"{api_client.API_BASE_URL}/data/datasets/3"
    )

    api_client.list_files("raw/")
    assert mock_req.call_args[0] == (
        "GET", f"{api_client.API_BASE_URL}/files"
    )
    assert mock_req.call_args[1]["params"] == {"prefix": "raw/"}

    api_client.get_file_url("raw/sample.csv")
    assert mock_req.call_args[0] == (
        "GET", f"{api_client.API_BASE_URL}/files/url"
    )
    assert mock_req.call_args[1]["params"] == {"name": "raw/sample.csv"}

    api_client.backup_database()
    assert mock_req.call_args[0] == (
        "POST", f"{api_client.API_BASE_URL}/admin/backup"
    )
    assert mock_req.call_args[1]["timeout"] == api_client.LONG_TIMEOUT


# Error handling

@patch("src.frontend.api_client.requests.request")
def test_http_error_with_string_detail(mock_req):
    mock_req.return_value = _mock_response(
        404, {"detail": "Student not found"}
    )

    with pytest.raises(api_client.APIError) as exc_info:
        api_client.get_student(999)

    assert exc_info.value.status_code == 404
    assert "Student not found" in str(exc_info.value)


@patch("src.frontend.api_client.requests.request")
def test_http_422_validation_error_list(mock_req):
    mock_req.return_value = _mock_response(
        422,
        {
            "detail": [
                {"loc": ["body", "age"], "msg": "Input should be <= 100"},
                {"loc": ["body", "gpa_semester_1"], "msg": "Field required"},
            ]
        },
    )

    with pytest.raises(api_client.APIError) as exc_info:
        api_client.create_student({})

    msg = str(exc_info.value)
    assert exc_info.value.status_code == 422
    assert "body.age: Input should be <= 100" in msg
    assert "body.gpa_semester_1: Field required" in msg


@patch("src.frontend.api_client.requests.request")
def test_http_error_without_json_falls_back_to_text(mock_req):
    mock_req.return_value = _mock_response(
        500, json_data=None, text="Internal Server Error"
    )

    with pytest.raises(api_client.APIError) as exc_info:
        api_client.get_health()

    assert exc_info.value.status_code == 500
    assert "Internal Server Error" in str(exc_info.value)


@patch("src.frontend.api_client.requests.request")
def test_connection_error_raises_api_error(mock_req):
    mock_req.side_effect = requests.ConnectionError("refused")

    with pytest.raises(api_client.APIError) as exc_info:
        api_client.get_health()

    assert exc_info.value.status_code is None
    assert "Cannot connect to backend" in str(exc_info.value)


@patch("src.frontend.api_client.requests.request")
def test_timeout_error_raises_api_error(mock_req):
    mock_req.side_effect = requests.Timeout("timed out")

    with pytest.raises(api_client.APIError) as exc_info:
        api_client.get_health()

    assert exc_info.value.status_code is None
    assert "timed out" in str(exc_info.value)


@patch("src.frontend.api_client.requests.request")
def test_generic_request_exception_raises_api_error(mock_req):
    mock_req.side_effect = requests.RequestException("boom")

    with pytest.raises(api_client.APIError) as exc_info:
        api_client.get_health()

    assert exc_info.value.status_code is None
    assert "Network error" in str(exc_info.value)
