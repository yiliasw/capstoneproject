"""Shared Streamlit UI components and cached API wrappers."""
from typing import Any, Dict, List, Optional

import streamlit as st

from src.frontend import api_client


@st.cache_data(ttl=30)
def cached_health() -> Dict[str, Any]:
    return api_client.get_health()


@st.cache_data(ttl=60)
def cached_summary(filters_key: tuple) -> Dict[str, Any]:
    return api_client.get_summary(dict(filters_key))


@st.cache_data(ttl=60)
def cached_dropout_by(factor: str, filters_key: tuple) -> Dict[str, Any]:
    return api_client.get_dropout_by(factor, dict(filters_key))


@st.cache_data(ttl=60)
def cached_correlations(filters_key: tuple) -> List[Dict[str, Any]]:
    return api_client.get_correlations(dict(filters_key))


@st.cache_data(ttl=60)
def cached_retrieve(
    filters_key: tuple, limit: int, offset: int
) -> Dict[str, Any]:
    return api_client.retrieve_students(
        dict(filters_key), limit=limit, offset=offset
    )


@st.cache_data(ttl=60)
def cached_datasets() -> List[Dict[str, Any]]:
    return api_client.get_datasets()


def clear_api_cache() -> None:
    """Clear cached GET responses after any write operation."""
    st.cache_data.clear()


def to_cache_key(filters: Dict[str, Any]) -> tuple:
    return tuple(sorted(filters.items()))


def format_label(name: str) -> str:
    return name.replace("_", " ").title()


def _distinct_values(factor: str) -> List[str]:
    try:
        data = cached_dropout_by(factor, ())
        return [str(g["group"]) for g in data.get("groups", [])]
    except api_client.APIError:
        return []


def render_backend_status() -> Optional[Dict[str, Any]]:
    """Display API connectivity and database count in the sidebar."""
    with st.sidebar:
        st.caption(f"API: `{api_client.API_BASE_URL}`")
        try:
            health = cached_health()
            st.success(
                f"Connected • {health['students']:,} students "
                f"({health['storage']})"
            )
            return health
        except api_client.APIError as exc:
            st.error(str(exc))
            return None


def render_sidebar_filters(key_prefix: str = "global") -> Dict[str, Any]:
    """Render shared StudentFilters controls matching backend query params."""
    with st.sidebar:
        st.subheader("Cohort Filters")

        income = st.selectbox(
            "Family Income Level",
            ["All", "Low", "Middle", "High"],
            key=f"{key_prefix}_income",
        )
        study_mode = st.selectbox(
            "Study Mode",
            ["All", "Full-time", "Part-time", "Online"],
            key=f"{key_prefix}_study_mode",
        )

        course_options = ["All"] + _distinct_values("course_type")
        course_type = st.selectbox(
            "Course Type", course_options, key=f"{key_prefix}_course"
        )

        gender_options = ["All"] + _distinct_values("gender")
        gender = st.selectbox(
            "Gender", gender_options, key=f"{key_prefix}_gender"
        )

        semester_options = ["All"] + list(range(1, 13))
        semester = st.selectbox(
            "Semester", semester_options, key=f"{key_prefix}_semester"
        )

        first_gen = st.selectbox(
            "First Generation",
            ["All", "Yes", "No"],
            key=f"{key_prefix}_first_gen",
        )
        dropout = st.selectbox(
            "Dropout Status",
            ["All", "Dropped Out", "Retained"],
            key=f"{key_prefix}_dropout",
        )

    filters: Dict[str, Any] = {}
    if income != "All":
        filters["family_income_level"] = income
    if study_mode != "All":
        filters["study_mode"] = study_mode
    if course_type != "All":
        filters["course_type"] = course_type
    if gender != "All":
        filters["gender"] = gender
    if semester != "All":
        filters["semester"] = int(semester)
    if first_gen != "All":
        filters["first_generation"] = first_gen == "Yes"
    if dropout != "All":
        filters["dropout"] = dropout == "Dropped Out"

    return filters


def render_risk_badge(latest_risk: Optional[Dict[str, Any]]) -> None:
    """Display a student's latest RiskScore if one has been generated."""
    if not latest_risk:
        st.info("No risk score recorded yet for this student.")
        return

    tier = latest_risk.get("risk_tier") or "Unknown"
    prob = latest_risk.get("risk_probability", 0.0)
    version = latest_risk.get("model_version", "n/a")
    scored_at = latest_risk.get("scored_at", "")

    msg = (
        f"**Risk Tier:** {tier} | **Probability:** {prob:.1%} | "
        f"**Model:** `{version}` | **Scored:** {scored_at}"
    )
    if tier == "High":
        st.error(msg)
    elif tier == "Medium":
        st.warning(msg)
    else:
        st.success(msg)
