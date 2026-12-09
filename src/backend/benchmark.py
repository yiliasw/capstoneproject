"""Measure API response times for the key endpoints.

Start the API first, then run from the project root:
    uvicorn src.backend.main:app
    python -m src.backend.benchmark            # 30 requests per endpoint
    python -m src.backend.benchmark --runs 50

Prints a Markdown table with each endpoint's first-request time (before
anything is cached) and the median and 95th percentile of the repeats.
"""
import argparse
import os
import statistics
import time

import requests

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")

# (label, path) for each endpoint the dashboard calls.
ENDPOINTS = [
    ("Health check", "/health"),
    ("Retrieve page (100 rows)", "/data/retrieve?limit=100"),
    ("Retrieve filtered",
     "/data/retrieve?family_income_level=Low&study_mode=Online&semester=3"),
    ("Retrieve deep page", "/data/retrieve?limit=100&offset=90000"),
    ("Student profile", "/students/12345"),
    ("Summary KPIs", "/stats/summary"),
    ("Summary filtered", "/stats/summary?family_income_level=Low"),
    ("Dropout by income", "/stats/dropout-by?factor=family_income_level"),
    ("Dropout by semester (STEM)",
     "/stats/dropout-by?factor=semester&course_type=STEM"),
    ("Correlations", "/stats/correlations"),
]


def time_request(session, path):
    """Time one GET request in milliseconds."""
    start = time.perf_counter()
    response = session.get(BASE_URL + path)
    elapsed = (time.perf_counter() - start) * 1000
    response.raise_for_status()
    return elapsed


def time_endpoint(session, path, runs):
    """Return (first request time, list of repeat request times) in ms.

    The first request is reported separately because it is the one that
    fills the stats cache; the repeats show cached performance.
    """
    first = time_request(session, path)
    repeats = [time_request(session, path) for _ in range(runs)]
    return first, repeats


def percentile(values, pct):
    ordered = sorted(values)
    index = round(pct / 100 * (len(ordered) - 1))
    return ordered[index]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()

    print(f"{args.runs} requests per endpoint against {BASE_URL}\n")
    print("| Endpoint | First request (ms) | Median (ms) | p95 (ms) |")
    print("|---|---:|---:|---:|")
    with requests.Session() as session:
        for label, path in ENDPOINTS:
            first, times = time_endpoint(session, path, args.runs)
            print(f"| {label} | {first:.1f} | {statistics.median(times):.1f} "
                  f"| {percentile(times, 95):.1f} |")


if __name__ == "__main__":
    main()
