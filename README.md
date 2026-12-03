# Student Dropout Risk Early-Warning Platform

## Project Overview
An analytics platform that helps academic advisors and administrators find students at risk of dropping out early and see what is driving the risk. The goal is to direct tutoring, counseling, and financial aid to students before they fail. The platform has a FastAPI backend, a SQLite database, Cloud Storage, and a Streamlit dashboard. It is built on the [Student Academic Performance & Dropout Risk](https://www.kaggle.com/datasets/mohankrishnathalla/student-academic-performance-and-dropout-risk) dataset.

## Team

| Member | Role | Responsibilities |
|---|---|---|
| **Jake** | Backend & Data Management Lead | FastAPI endpoints, SQLite schema, GCS ingestion and backup pipeline, backend tests (`src/backend/`, `tests/`) |
| **Yilias** | Frontend & Visualization Lead | Streamlit pages, Plotly charts, API client, GitHub Actions CI/CD, user guide (`src/frontend/`, `.github/`) |

Both members share design work: architecture, API contracts, database schema, and planning in GitHub Issues. Coding tasks do not overlap, and every pull request is reviewed by the other member.

## Milestones

| Milestone | Deliverables |
|---|---|
| **1. Planning** | Proposal, architecture and data-flow diagrams, API and schema design, repository setup, GitHub Issues |
| **2. Development (Data & API)** | Ingestion pipeline (CSV -> GCS/AWS -> SQLite), core `/data`, `/stats`, `/students` endpoints, CI pipeline |
| **3. Development (Model & Dashboard)** | Risk model and `/risk` endpoints, Streamlit pages and charts connected to the API |
| **4. Finalization** | Fairness audit, testing, deployment, user documentation, final presentation |

Tasks for each milestone are tracked in [GitHub Issues](../../issues) and assigned to one owner each.

## Repository Structure

```
├── data/            # Dataset
├── docs/            # Proposal, peer reviews, user guide, API reference
├── diagrams/        # Mermaid sources: system architecture, data flow, DB schema
├── src/
│   ├── backend/     # FastAPI app, SQLAlchemy models, GCS client, risk model
│   └── frontend/    # Streamlit pages, API client, Plotly charts
├── tests/           # tests for backend and API
├── data/            # Local copy of the dataset
├── .env.example     # Environment variable template
└── requirements.txt
```

## Setup

```bash
git clone <repo-url>
cd capstoneproject
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # then fill in your GCS/AWS bucket and credentials path

# Run the backend (API docs at http://localhost:8000/docs)
uvicorn src.backend.main:app --reload

# Run the dashboard in a second terminal
streamlit run src/frontend/app.py
```

## Tech Stack

- FastAPI   
- Streamlit
- SQLite
- GCS / AWS