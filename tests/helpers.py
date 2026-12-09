"""Sample data used by the tests."""
import pandas as pd


def make_student(person_id, **overrides):
    """One valid CSV row. Pass keyword arguments to change any column."""
    row = {
        "person_id": person_id, "age": 20, "gender": "Female",
        "nationality": "USA", "first_generation": 0, "disability_status": 0,
        "family_income_level": "Middle", "scholarship_holder": 1,
        "tuition_up_to_date": 1, "part_time_job": 0, "weekly_work_hours": 0,
        "course_type": "STEM", "study_mode": "Full-time", "semester": 1,
        "international_student": 0, "admission_grade": 150.0,
        "previous_qualification_grade": 150.0, "units_enrolled": 10,
        "units_passed": 10, "units_failed": 0, "gpa_semester_1": 3.0,
        "gpa_semester_2": 3.0, "attendance_rate": 90.0,
        "assignments_submitted_rate": 90.0, "library_visits_per_month": 5,
        "lms_logins_per_week": 10.0, "extracurricular_activities": 1,
        "missed_deadlines": 0, "stress_level": 5, "mental_health_support": 0,
        "satisfaction_score": 7, "commute_time_mins": 20, "sleep_hours": 7.0,
        "dropout": 0,
    }
    row.update(overrides)
    return row


def sample_students():
    """10 students with easy-to-check numbers.

    - Income: 1-4 Low, 5-7 Middle, 8-10 High
    - Dropouts: students 1, 2 and 5 (GPA 1.0 and attendance 50)
    - Odd IDs: STEM and first-generation; even IDs: Business
    - 1-5 Male in semester 1; 6-10 Female in semester 2
    """
    incomes = ["Low"] * 4 + ["Middle"] * 3 + ["High"] * 3
    students = []
    for i in range(1, 11):
        dropped = i in (1, 2, 5)
        students.append(make_student(
            i,
            family_income_level=incomes[i - 1],
            dropout=int(dropped),
            gpa_semester_1=1.0 if dropped else 3.0,
            attendance_rate=50.0 if dropped else 90.0,
            course_type="STEM" if i % 2 else "Business",
            first_generation=i % 2,
            gender="Male" if i <= 5 else "Female",
            semester=1 if i <= 5 else 2,
        ))
    return students


def write_csv(rows, path):
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def student_body(student_id, dataset_id=1, **overrides):
    """JSON body for POST /students, built from a valid CSV row."""
    body = make_student(student_id, **overrides)
    body["student_id"] = body.pop("person_id")
    body["dataset_id"] = dataset_id
    return body
