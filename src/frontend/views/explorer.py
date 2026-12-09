"""Paginated Student Explorer view."""
import math

import pandas as pd
import streamlit as st

from src.frontend import api_client, components

COLUMN_PRESETS = {
    "Key Metrics": [
        "student_id", "course_type", "study_mode", "semester",
        "family_income_level", "gpa_semester_1", "gpa_semester_2",
        "attendance_rate", "dropout",
    ],
    "Academic": [
        "student_id", "course_type", "semester", "admission_grade",
        "units_enrolled", "units_passed", "units_failed",
        "gpa_semester_1", "gpa_semester_2", "attendance_rate",
        "assignments_submitted_rate", "missed_deadlines",
        "lms_logins_per_week", "dropout",
    ],
    "Socioeconomic": [
        "student_id", "age", "gender", "nationality", "first_generation",
        "family_income_level", "scholarship_holder", "tuition_up_to_date",
        "part_time_job", "weekly_work_hours", "commute_time_mins", "dropout",
    ],
    "Wellbeing": [
        "student_id", "stress_level", "mental_health_support",
        "satisfaction_score", "sleep_hours", "extracurricular_activities",
        "dropout",
    ],
    "All Columns": None,
}


def render() -> None:
    st.title("Student Explorer")
    filters = components.render_sidebar_filters("explorer")
    fkey = components.to_cache_key(filters)

    # Reset page to 1 when filters change
    if st.session_state.get("explorer_last_fkey") != fkey:
        st.session_state["explorer_page"] = 1
        st.session_state["explorer_last_fkey"] = fkey

    ctrl1, ctrl2, ctrl3 = st.columns([2, 1, 1])
    preset = ctrl1.selectbox("Column View", list(COLUMN_PRESETS.keys()))
    page_size = ctrl2.selectbox("Rows per Page", [25, 50, 100, 250], index=1)

    current_page = st.session_state.get("explorer_page", 1)
    offset = (current_page - 1) * page_size

    try:
        page_data = components.cached_retrieve(fkey, page_size, offset)
    except api_client.APIError as exc:
        st.error(f"Could not retrieve students: {exc}")
        return

    total = page_data["total"]
    items = page_data["items"]
    total_pages = max(1, math.ceil(total / page_size))

    new_page = ctrl3.number_input(
        f"Page (of {total_pages:,})",
        min_value=1,
        max_value=total_pages,
        value=min(current_page, total_pages),
        step=1,
    )
    if new_page != current_page:
        st.session_state["explorer_page"] = int(new_page)
        st.rerun()

    st.caption(
        f"Showing {len(items):,} of {total:,} matching students "
        f"(offset {offset:,})"
    )

    if not items:
        st.info("No students match the current filter criteria.")
        return

    df = pd.DataFrame(items)
    selected_cols = COLUMN_PRESETS[preset]
    display_df = df[selected_cols] if selected_cols else df

    st.dataframe(display_df, use_container_width=True, hide_index=True)

    # Pagination buttons + CSV download
    nav1, nav2, nav3 = st.columns([1, 1, 3])
    if nav1.button("Previous", disabled=current_page <= 1):
        st.session_state["explorer_page"] = current_page - 1
        st.rerun()
    if nav2.button("Next", disabled=current_page >= total_pages):
        st.session_state["explorer_page"] = current_page + 1
        st.rerun()
    nav3.download_button(
        "Download Current Page (CSV)",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=f"students_page_{current_page}.csv",
        mime="text/csv",
    )

    # Quick Profile Inspector
    st.divider()
    st.subheader("Quick Student Profile")
    student_ids = df["student_id"].tolist()
    chosen_id = st.selectbox("Inspect student from current page", student_ids)
    if chosen_id:
        try:
            profile = api_client.get_student(int(chosen_id))
        except api_client.APIError as exc:
            st.error(f"Failed to load profile: {exc}")
            return

        components.render_risk_badge(profile.get("latest_risk"))

        p1, p2, p3, p4 = st.columns(4)
        p1.metric("GPA Sem 1 / 2",
                  f"{profile['gpa_semester_1']:.2f} / "
                  f"{profile['gpa_semester_2']:.2f}")
        p2.metric("Attendance", f"{profile['attendance_rate']:.1f}%")
        p3.metric("Stress / Satisfaction",
                  f"{profile['stress_level']} / "
                  f"{profile['satisfaction_score']}")
        p4.metric("Status", "Dropped Out" if profile["dropout"] else "Active")
