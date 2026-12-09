"""Streamlit entry point for the Student Dropout Risk Platform.

Run from the project root:
    streamlit run src/frontend/app.py
"""
import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.frontend import components  # noqa: E402
from src.frontend.views import (  # noqa: E402
    data_admin, explorer, overview, student_crud,
)

st.set_page_config(
    page_title="Student Dropout Risk Platform",
    page_icon=":material/school:",
    layout="wide",
)

components.render_backend_status()

pages = [
    st.Page(
        overview.render,
        title="Overview & Analytics",
        icon=":material/analytics:",
        url_path="overview",
        default=True,
    ),
    st.Page(
        explorer.render,
        title="Student Explorer",
        icon=":material/table_view:",
        url_path="explorer",
    ),
    st.Page(
        student_crud.render,
        title="Student Management",
        icon=":material/person_edit:",
        url_path="students",
    ),
    st.Page(
        data_admin.render,
        title="Data & Admin",
        icon=":material/cloud_upload:",
        url_path="admin",
    ),
]

navigation = st.navigation(pages)
navigation.run()
