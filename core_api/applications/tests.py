import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import Company
from applications.models import Application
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
def candidate(db):
    return User.objects.create_user(username="cand", email="c@x.com",
                                    password="pw1234567", role=User.Role.CANDIDATE)


@pytest.fixture
def job(company_user, db):
    company = Company.objects.create(owner=company_user, name="Acme")
    return Job.objects.create(company=company, title="Backend", description="d",
                              skills=["python"])


# ---- state machine (unit level, no HTTP) ----

@pytest.mark.django_db
def test_full_legal_path(job, candidate, db):
    app = Application.objects.create(applicant=candidate, job=job)
    assert app.state == Application.State.APPLIED
    for target in (Application.State.SCREENING, Application.State.INTERVIEW,
                   Application.State.OFFER):
        app.transition(target)
        assert app.state == target


@pytest.mark.django_db
def test_illegal_transition_raises(job, candidate, db):
    app = Application.objects.create(applicant=candidate, job=job)
    with pytest.raises(ValidationError):
        app.transition(Application.State.OFFER)


@pytest.mark.django_db
def test_terminal_states_reject_moves(job, candidate, db):
    app = Application.objects.create(applicant=candidate, job=job)
    app.transition(Application.State.REJECTED)
    with pytest.raises(ValidationError):
        app.transition(Application.State.SCREENING)


# ---- API level ----

@pytest.mark.django_db
def test_candidate_applies(api, job, candidate):
    api.force_authenticate(candidate)
    r = api.post("/api/applications/applications/",
                 {"job": job.id, "cover_letter": "hi"}, format="json")
    assert r.status_code == 201
    assert r.data["state"] == "applied"
    assert r.data["applicant"] == candidate.id


@pytest.mark.django_db
def test_duplicate_application_is_400_not_500(api, job, candidate):
    api.force_authenticate(candidate)
    assert api.post("/api/applications/applications/", {"job": job.id},
                    format="json").status_code == 201
    r = api.post("/api/applications/applications/", {"job": job.id}, format="json")
    assert r.status_code == 400
    assert "already applied" in str(r.data)


@pytest.mark.django_db
def test_company_cannot_apply(api, job, company_user):
    api.force_authenticate(company_user)
    assert api.post("/api/applications/applications/", {"job": job.id},
                    format="json").status_code == 403


@pytest.mark.django_db
def test_candidate_sees_only_own_applications(api, job, candidate, db):
    other = User.objects.create_user(username="c2", email="c2@x.com",
                                     password="pw1234567", role=User.Role.CANDIDATE)
    mine = Application.objects.create(applicant=candidate, job=job)
    theirs = Application.objects.create(applicant=other, job=job)
    api.force_authenticate(candidate)
    ids = [a["id"] for a in api.get("/api/applications/applications/").data]
    assert mine.id in ids and theirs.id not in ids


@pytest.mark.django_db
def test_company_sees_only_own_jobs_applications(api, job, candidate, other_user, db):
    other_co = Company.objects.create(owner=other_user, name="Globex")
    other_job = Job.objects.create(company=other_co, title="FE", description="d")
    Application.objects.create(applicant=candidate, job=job)
    Application.objects.create(applicant=candidate, job=other_job)
    api.force_authenticate(other_user)
    titles = [a["job_title"] for a in api.get("/api/applications/applications/").data]
    assert titles == ["FE"]


@pytest.mark.django_db
def test_company_moves_state_legally(api, job, candidate, company_user):
    app = Application.objects.create(applicant=candidate, job=job)
    api.force_authenticate(company_user)
    r = api.patch(f"/api/applications/applications/{app.id}/",
                  {"state": "screening"}, format="json")
    assert r.status_code == 200 and r.data["state"] == "screening"


@pytest.mark.django_db
def test_illegal_transition_via_api_is_400(api, job, candidate, company_user):
    app = Application.objects.create(applicant=candidate, job=job)
    api.force_authenticate(company_user)
    r = api.patch(f"/api/applications/applications/{app.id}/",
                  {"state": "offer"}, format="json")
    assert r.status_code == 400
    assert "Illegal transition" in str(r.data)


@pytest.mark.django_db
def test_candidate_cannot_move_state(api, job, candidate):
    app = Application.objects.create(applicant=candidate, job=job)
    api.force_authenticate(candidate)
    r = api.patch(f"/api/applications/applications/{app.id}/",
                  {"state": "screening"}, format="json")
    assert r.status_code == 403


@pytest.mark.django_db
def test_wrong_company_cannot_move_state(api, job, candidate, other_user, db):
    app = Application.objects.create(applicant=candidate, job=job)
    api.force_authenticate(other_user)
    assert api.patch(f"/api/applications/applications/{app.id}/",
                     {"state": "screening"}, format="json").status_code == 404