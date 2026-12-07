"""Pure filter-matching: a subscription's filters vs. a job event's payload.

No DB, no HTTP — the only kind of function that's cheap to unit test.
"""

from typing import Any


def job_matches_subscription(job: dict[str, Any], filters: dict[str, Any]) -> bool:
    """True when EVERY specified filter key passes. Empty/missing keys impose
    no constraint, so `{}` matches every job.

    Supported keys:
      title_contains -> case-insensitive substring of job title
      skills         -> non-empty intersection with the job's skills
      salary_min     -> job.salary_max >= salary_min (the role pays at least this)
      remote         -> exact match on job.remote
    """
    title = (job.get("title") or "").lower()
    if filters.get("title_contains"):
        if str(filters["title_contains"]).lower() not in title:
            return False

    want_skills = filters.get("skills")
    if want_skills:
        have = {s.lower() for s in (job.get("skills") or [])}
        if not have & {s.lower() for s in want_skills}:
            return False

    floor = filters.get("salary_min")
    if floor:
        ceiling = job.get("salary_max")
        if ceiling is None or ceiling < floor:
            return False

    if filters.get("remote") and job.get("remote") != filters["remote"]:
        return False

    return True