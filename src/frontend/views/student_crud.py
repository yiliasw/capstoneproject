"""Student Lookup, Create, Update, and Delete view."""
from typing import Any, Dict, Optional

import streamlit as st

from src.frontend import api_client, components

INCOME_LEVELS = ["Low", "Middle", "High"]
STUDY_MODES = ["Full-time", "Part-time", "Online"]


def _student_form_fields(
    defaults: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Render inputs for all StudentModel fields and return a payload dict."""
    d = defaults or {}

    st.markdown("**Demographics & Outcome**")
    c1, c2, c3, c4 = st.columns(4)
    age = c1.number_input("Age", 15, 100, int(d.get("age", 20)))
    gender = c2.text_input("Gender", str(d.get("gender", "Female")))
    nationality = c3.text_input(
        "Nationality", str(d.get("nationality", "Domestic"))
    )
    dropout = c4.checkbox("Dropout", bool(d.get("dropout", False)))

    b1, b2, b3 = st.columns(3)
    first_gen = b1.checkbox(
        "First Generation", bool(d.get("first_generation", False))
    )
    disability = b2.checkbox(
        "Disability Status", bool(d.get("disability_status", False))
    )
    intl = b3.checkbox(
        "International Student", bool(d.get("international_student", False))
    )

    st.markdown("**Socioeconomic**")
    s1, s2, s3 = st.columns(3)
    income_default = d.get("family_income_level", "Middle")
    income_idx = (
        INCOME_LEVELS.index(income_default)
        if income_default in INCOME_LEVELS
        else 1
    )
    family_income = s1.selectbox(
        "Family Income Level", INCOME_LEVELS, index=income_idx
    )
    work_hours = s2.number_input(
        "Weekly Work Hours", 0, 80, int(d.get("weekly_work_hours", 0))
    )
    commute = s3.number_input(
        "Commute Time (mins)", 0, 300, int(d.get("commute_time_mins", 20))
    )

    sb1, sb2, sb3 = st.columns(3)
    scholarship = sb1.checkbox(
        "Scholarship Holder", bool(d.get("scholarship_holder", False))
    )
    tuition_ok = sb2.checkbox(
        "Tuition Up To Date", bool(d.get("tuition_up_to_date", True))
    )
    part_time = sb3.checkbox(
        "Part-Time Job", bool(d.get("part_time_job", False))
    )

    st.markdown("**Enrollment**")
    e1, e2, e3 = st.columns(3)
    course_type = e1.text_input(
        "Course Type", str(d.get("course_type", "STEM"))
    )
    mode_default = d.get("study_mode", "Full-time")
    mode_idx = (
        STUDY_MODES.index(mode_default) if mode_default in STUDY_MODES else 0
    )
    study_mode = e2.selectbox("Study Mode", STUDY_MODES, index=mode_idx)
    semester = e3.number_input("Semester", 1, 12, int(d.get("semester", 1)))

    e4, e5, e6, e7, e8 = st.columns(5)
    admission_grade = e4.number_input(
        "Admission Grade", 0.0, 200.0, float(d.get("admission_grade", 120.0))
    )
    prev_grade = e5.number_input(
        "Prev Qual. Grade",
        0.0,
        200.0,
        float(d.get("previous_qualification_grade", 120.0)),
    )
    units_enrolled = e6.number_input(
        "Units Enrolled", 0, 40, int(d.get("units_enrolled", 6))
    )
    units_passed = e7.number_input(
        "Units Passed", 0, 40, int(d.get("units_passed", 5))
    )
    units_failed = e8.number_input(
        "Units Failed", 0, 40, int(d.get("units_failed", 1))
    )

    st.markdown("**Academic Performance**")
    a1, a2, a3, a4 = st.columns(4)
    gpa1 = a1.number_input(
        "GPA Sem 1", 0.0, 4.0, float(d.get("gpa_semester_1", 3.0)), step=0.05
    )
    gpa2 = a2.number_input(
        "GPA Sem 2", 0.0, 4.0, float(d.get("gpa_semester_2", 3.0)), step=0.05
    )
    attendance = a3.number_input(
        "Attendance (%)", 0.0, 100.0, float(d.get("attendance_rate", 85.0))
    )
    assignments = a4.number_input(
        "Assignments Submitted (%)",
        0.0,
        100.0,
        float(d.get("assignments_submitted_rate", 85.0)),
    )

    a5, a6, a7 = st.columns(3)
    missed = a5.number_input(
        "Missed Deadlines", 0, 100, int(d.get("missed_deadlines", 1))
    )
    library = a6.number_input(
        "Library Visits / Month",
        0,
        31,
        int(d.get("library_visits_per_month", 4)),
    )
    lms = a7.number_input(
        "LMS Logins / Week",
        0.0,
        200.0,
        float(d.get("lms_logins_per_week", 10.0)),
    )

    st.markdown("**Wellbeing**")
    w1, w2, w3 = st.columns(3)
    stress = w1.slider("Stress Level (1–10)", 1, 10,
                       int(d.get("stress_level", 5)))
    satisfaction = w2.slider("Satisfaction Score (1–10)", 1, 10,
                             int(d.get("satisfaction_score", 7)))
    sleep = w3.number_input(
        "Sleep Hours", 0.0, 24.0, float(d.get("sleep_hours", 7.0)), step=0.5
    )

    wb1, wb2 = st.columns(2)
    mh_support = wb1.checkbox(
        "Mental Health Support", bool(d.get("mental_health_support", False))
    )
    extracurr = wb2.checkbox(
        "Extracurricular Activities",
        bool(d.get("extracurricular_activities", False)),
    )

    return {
        "age": int(age),
        "gender": gender.strip(),
        "nationality": nationality.strip(),
        "first_generation": first_gen,
        "disability_status": disability,
        "international_student": intl,
        "dropout": dropout,
        "family_income_level": family_income,
        "scholarship_holder": scholarship,
        "tuition_up_to_date": tuition_ok,
        "part_time_job": part_time,
        "weekly_work_hours": int(work_hours),
        "commute_time_mins": int(commute),
        "course_type": course_type.strip(),
        "study_mode": study_mode,
        "semester": int(semester),
        "admission_grade": float(admission_grade),
        "previous_qualification_grade": float(prev_grade),
        "units_enrolled": int(units_enrolled),
        "units_passed": int(units_passed),
        "units_failed": int(units_failed),
        "gpa_semester_1": float(gpa1),
        "gpa_semester_2": float(gpa2),
        "attendance_rate": float(attendance),
        "assignments_submitted_rate": float(assignments),
        "missed_deadlines": int(missed),
        "library_visits_per_month": int(library),
        "lms_logins_per_week": float(lms),
        "stress_level": int(stress),
        "mental_health_support": mh_support,
        "satisfaction_score": int(satisfaction),
        "sleep_hours": float(sleep),
        "extracurricular_activities": extracurr,
    }


def _render_lookup_and_edit() -> None:
    col1, col2 = st.columns([2, 1])
    student_id = col1.number_input(
        "Student ID", min_value=1, step=1, value=1, key="lookup_sid"
    )
    if col2.button("Load Student", use_container_width=True):
        try:
            st.session_state["loaded_student"] = api_client.get_student(
                int(student_id)
            )
        except api_client.APIError as exc:
            st.session_state["loaded_student"] = None
            st.error(str(exc))

    profile = st.session_state.get("loaded_student")
    if not profile:
        return

    st.subheader(f"Student #{profile['student_id']} "
                 f"(Dataset #{profile['dataset_id']})")
    components.render_risk_badge(profile.get("latest_risk"))

    with st.form("edit_student_form"):
        updated_payload = _student_form_fields(profile)
        submitted = st.form_submit_button("Save Changes", type="primary")

    if submitted:
        try:
            saved = api_client.update_student(
                profile["student_id"], updated_payload
            )
            st.session_state["loaded_student"] = saved
            components.clear_api_cache()
            st.success(f"Updated student #{profile['student_id']}.")
        except api_client.APIError as exc:
            st.error(f"Update failed: {exc}")


def _render_create() -> None:
    try:
        datasets = components.cached_datasets()
    except api_client.APIError as exc:
        st.error(f"Could not load datasets: {exc}")
        return

    if not datasets:
        st.warning(
            "Upload at least one dataset on the Data & Admin page before "
            "manually adding a student."
        )
        return

    dataset_map = {
        f"#{d['dataset_id']} — {d['filename']} ({d['row_count']:,} rows)":
            d["dataset_id"]
        for d in datasets
    }

    with st.form("create_student_form"):
        id1, id2 = st.columns(2)
        new_id = id1.number_input("New Student ID", min_value=1, step=1)
        ds_label = id2.selectbox("Dataset", list(dataset_map.keys()))
        payload = _student_form_fields()
        submitted = st.form_submit_button("Create Student", type="primary")

    if submitted:
        payload["student_id"] = int(new_id)
        payload["dataset_id"] = dataset_map[ds_label]
        try:
            created = api_client.create_student(payload)
            components.clear_api_cache()
            st.success(f"Created student #{created['student_id']}.")
        except api_client.APIError as exc:
            st.error(f"Could not create student: {exc}")


def _render_delete() -> None:
    sid = st.number_input(
        "Student ID to Delete", min_value=1, step=1, key="delete_sid"
    )
    confirm = st.checkbox(
        f"I confirm deleting student #{int(sid)} and all linked records."
    )
    if st.button("Delete Student", type="primary", disabled=not confirm):
        try:
            res = api_client.delete_student(int(sid))
            components.clear_api_cache()
            if (st.session_state.get("loaded_student", {}).get("student_id")
                    == int(sid)):
                st.session_state["loaded_student"] = None
            st.success(res.get("message", f"Student {int(sid)} deleted."))
        except api_client.APIError as exc:
            st.error(f"Delete failed: {exc}")


def render() -> None:
    st.title("Student Record Management")
    tab_edit, tab_create, tab_delete = st.tabs(
        ["Lookup & Edit", "Add Student", "Delete Student"]
    )
    with tab_edit:
        _render_lookup_and_edit()
    with tab_create:
        _render_create()
    with tab_delete:
        _render_delete()
