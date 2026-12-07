from app.matching import job_matches_subscription


def test_skills_intersection():
    job = {"title": "Python Engineer", "skills": ["python", "fastapi"],
           "salary_max": 100000, "remote": "remote"}
    assert job_matches_subscription(job, {"skills": ["python"]})
    assert not job_matches_subscription(job, {"skills": ["rust"]})


def test_empty_filters_match_everything():
    assert job_matches_subscription({"title": "X", "skills": []}, {})


def test_title_contains_case_insensitive():
    job = {"title": "Senior Backend Engineer", "skills": [], "salary_max": None}
    assert job_matches_subscription(job, {"title_contains": "backend"})
    assert not job_matches_subscription(job, {"title_contains": "frontend"})


def test_salary_floor():
    job = {"title": "X", "skills": ["python"], "salary_max": 60000}
    assert job_matches_subscription(job, {"salary_min": 50000})
    assert not job_matches_subscription(job, {"salary_min": 80000})