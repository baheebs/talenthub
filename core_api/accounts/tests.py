import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

User = get_user_model()


@pytest.fixture
def api():
    return APIClient()


def _user(username, role, **kw):
    return User.objects.create_user(
        username=username, email=f"{username}@x.com",
        password="pw1234567", role=role, **kw
    )


# --- register ---

@pytest.mark.django_db
def test_register_stores_role(api):
    r = api.post("/api/accounts/register/",
                 {"username": "n1", "email": "n1@x.com", "password": "SuperSecret123",
                  "role": "company"}, format="json")
    assert r.status_code == 201
    assert User.objects.get(username="n1").role == User.Role.COMPANY


@pytest.mark.django_db
def test_register_defaults_to_candidate(api):
    r = api.post("/api/accounts/register/",
                 {"username": "n2", "email": "n2@x.com", "password": "SuperSecret123"},
                 format="json")
    assert r.status_code == 201
    assert User.objects.get(username="n2").role == User.Role.CANDIDATE


@pytest.mark.django_db
def test_register_duplicate_username_is_400(api):
    _user("dup", User.Role.CANDIDATE)
    r = api.post("/api/accounts/register/",
                 {"username": "dup", "email": "d2@x.com", "password": "SuperSecret123"},
                 format="json")
    assert r.status_code == 400


@pytest.mark.django_db
def test_register_invalid_role_is_400(api):
    r = api.post("/api/accounts/register/",
                 {"username": "n3", "email": "n3@x.com", "password": "SuperSecret123",
                  "role": "hacker"}, format="json")
    assert r.status_code == 400


# --- JWT ---

@pytest.mark.django_db
def test_token_obtain_and_refresh(api):
    _user("jwtu", User.Role.CANDIDATE)
    r = api.post("/api/accounts/auth/token/",
                 {"username": "jwtu", "password": "pw1234567"}, format="json")
    assert r.status_code == 200
    assert "access" in r.data and "refresh" in r.data
    r2 = api.post("/api/accounts/auth/token/refresh/",
                  {"refresh": r.data["refresh"]}, format="json")
    assert r2.status_code == 200 and "access" in r2.data


@pytest.mark.django_db
def test_token_wrong_password_is_401(api):
    _user("jwtu2", User.Role.CANDIDATE)
    r = api.post("/api/accounts/auth/token/",
                 {"username": "jwtu2", "password": "wrong"}, format="json")
    assert r.status_code == 401


# --- company + me ---

@pytest.mark.django_db
def test_company_user_creates_company(api):
    u = _user("co1", User.Role.COMPANY)
    api.force_authenticate(u)
    r = api.post("/api/accounts/company/", {"name": "Acme"}, format="json")
    assert r.status_code == 201
    u.refresh_from_db()
    assert u.company.name == "Acme"


@pytest.mark.django_db
def test_candidate_cannot_create_company(api):
    u = _user("co2", User.Role.CANDIDATE)
    api.force_authenticate(u)
    assert api.post("/api/accounts/company/", {"name": "X"}, format="json").status_code == 403


@pytest.mark.django_db
def test_second_company_is_409(api):
    u = _user("co3", User.Role.COMPANY)
    api.force_authenticate(u)
    assert api.post("/api/accounts/company/", {"name": "A"}, format="json").status_code == 201
    assert api.post("/api/accounts/company/", {"name": "B"}, format="json").status_code == 409


@pytest.mark.django_db
def test_me_returns_self(api):
    u = _user("memo", User.Role.CANDIDATE)
    api.force_authenticate(u)
    r = api.get("/api/accounts/me/")
    assert r.status_code == 200 and r.data["username"] == "memo"


@pytest.mark.django_db
def test_me_requires_auth(api):
    assert api.get("/api/accounts/me/").status_code == 401