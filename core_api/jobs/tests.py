import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from accounts.models import Company
from jobs.models import Job

User = get_user_model()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def company_user(db):
    return User.objects.create_user(username="hr", email="h@x.com",
                                    password="pw1234567", role=User.Role.COMPANY)


@pytest.fixture
def other_user(db):
    return User.objects.create_user(username="hr2", email="h2@x.com",
                                    password="pw1234567", role=User.Role.COMPANY)


@pytest.fixture
def company(company_user, db):
    return Company.objects.create(owner=company_user, name="Acme")


@pytest.fixture
def job(company, db):
    return Job.objects.create(company=company, title="Backend", description="d",
                              skills=["python"])


# --- reads ---

@pytest.mark.django_db
def test_anonymous_sees_only_active_jobs(api, company, db):
    Job.objects.create(company=company, title="Live", description="d", is_active=True)
    Job.objects.create(company=company, title="Hidden", description="d", is_active=False)
    r = api.get("/api/jobs/jobs/")
    titles = [j["title"] for j in r.data]
    assert "Live" in titles and "Hidden" not in titles


@pytest.mark.django_db
def test_anonymous_job_detail(api, job):
    r = api.get(f"/api/jobs/jobs/{job.id}/")
    assert r.status_code == 200 and r.data["title"] == "Backend"


@pytest.mark.django_db
def test_company_list_scoped_to_own_jobs(api, job, company, other_user, db):
    other_co = Company.objects.create(owner=other_user, name="Globex")
    Job.objects.create(company=other_co, title="Other", description="d")
    api.force_authenticate(other_user)
    titles = [j["title"] for j in api.get("/api/jobs/jobs/").data]
    assert titles == ["Other"]


@pytest.mark.django_db
def test_admin_sees_all_jobs(api, job, db):
    admin = User.objects.create_user(username="root", email="r@x.com",
                                     password="pw1234567", role=User.Role.ADMIN)
    api.force_authenticate(admin)
    assert any(j["id"] == job.id for j in api.get("/api/jobs/jobs/").data)


@pytest.mark.django_db
def test_other_company_cannot_touch_job(api, job, other_user, db):
    Company.objects.create(owner=other_user, name="Globex")
    api.force_authenticate(other_user)
    assert api.get(f"/api/jobs/jobs/{job.id}/").status_code == 404
    assert api.patch(f"/api/jobs/jobs/{job.id}/", {"title": "x"},
                     format="json").status_code == 404


# --- writes ---

@pytest.mark.django_db
def test_company_creates_job_owned_by_company(api, company, company_user):
    api.force_authenticate(company_user)
    r = api.post("/api/jobs/jobs/", {"title": "New", "description": "d"}, format="json")
    assert r.status_code == 201
    assert Job.objects.get(pk=r.data["id"]).company == company


@pytest.mark.django_db
def test_user_without_company_cannot_post(api, other_user):
    api.force_authenticate(other_user)
    assert api.post("/api/jobs/jobs/", {"title": "X", "description": "d"},
                    format="json").status_code == 403


@pytest.mark.django_db
def test_candidate_cannot_post(api, company, db):
    cand = User.objects.create_user(username="c", email="c@x.com",
                                    password="pw1234567", role=User.Role.CANDIDATE)
    api.force_authenticate(cand)
    assert api.post("/api/jobs/jobs/", {"title": "X", "description": "d"},
                    format="json").status_code == 403


@pytest.mark.django_db
def test_admin_without_company_cannot_post(api, company, db):
    """Regression: used to fall through to a raw IntegrityError 500."""
    admin = User.objects.create_user(username="root2", email="r2@x.com",
                                     password="pw1234567", role=User.Role.ADMIN)
    api.force_authenticate(admin)
    r = api.post("/api/jobs/jobs/", {"title": "X", "description": "d"}, format="json")
    assert r.status_code == 403