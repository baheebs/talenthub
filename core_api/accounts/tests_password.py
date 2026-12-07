from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from .models import PasswordResetToken

User = get_user_model()


@pytest.fixture
def api():
    return APIClient()


def _user(username):
    return User.objects.create_user(username=username, email=f"{username}@x.com",
                                    password="pw1234567", role=User.Role.CANDIDATE)


@pytest.mark.django_db
def test_forgot_creates_token_and_sends_mail(api):
    u = _user("fp1")
    r = api.post("/api/accounts/forgot-password/", {"email": u.email}, format="json")
    assert r.status_code == 200
    assert len(mail.outbox) == 1
    assert "reset-password" in mail.outbox[0].body


@pytest.mark.django_db
def test_forgot_unknown_email_same_response_no_token(api):
    r = api.post("/api/accounts/forgot-password/", {"email": "nobody@x.com"}, format="json")
    assert r.status_code == 200
    assert r.data["detail"].startswith("If that email exists")
    assert len(mail.outbox) == 0
    assert not PasswordResetToken.objects.exists()


@pytest.mark.django_db
def test_reset_full_flow(api):
    u = _user("rp1")
    api.post("/api/accounts/forgot-password/", {"email": u.email}, format="json")
    record = PasswordResetToken.objects.get(user=u)

    r = api.post("/api/accounts/reset-password/",
                 {"token": record.token, "new_password": "BrandNew123"}, format="json")
    assert r.status_code == 200

    fresh = User.objects.get(pk=u.pk)
    assert fresh.check_password("BrandNew123")
    assert api.post("/api/accounts/auth/token/",
                    {"username": "rp1", "password": "pw1234567"}, format="json").status_code == 401
    assert api.post("/api/accounts/auth/token/",
                    {"username": "rp1", "password": "BrandNew123"}, format="json").status_code == 200


@pytest.mark.django_db
def test_reset_expired_token_rejected(api):
    u = _user("rp2")
    PasswordResetToken.objects.create(user=u, token="exp1",
                                     expires_at=timezone.now() - timedelta(hours=1))
    r = api.post("/api/accounts/reset-password/",
                 {"token": "exp1", "new_password": "BrandNew123"}, format="json")
    assert r.status_code == 400


@pytest.mark.django_db
def test_reset_used_token_cannot_be_replayed(api):
    u = _user("rp3")
    api.post("/api/accounts/forgot-password/", {"email": u.email}, format="json")
    record = PasswordResetToken.objects.get(user=u)
    body = {"token": record.token, "new_password": "BrandNew123"}
    assert api.post("/api/accounts/reset-password/", body, format="json").status_code == 200
    assert api.post("/api/accounts/reset-password/", body, format="json").status_code == 400


@pytest.mark.django_db
def test_change_password_ok(api):
    u = _user("cp1")
    api.force_authenticate(u)
    r = api.post("/api/accounts/change-password/",
                 {"old_password": "pw1234567", "new_password": "EvenNewer123"}, format="json")
    assert r.status_code == 200
    assert User.objects.get(pk=u.pk).check_password("EvenNewer123")


@pytest.mark.django_db
def test_change_password_wrong_old_is_400(api):
    u = _user("cp2")
    api.force_authenticate(u)
    r = api.post("/api/accounts/change-password/",
                 {"old_password": "nope", "new_password": "EvenNewer123"}, format="json")
    assert r.status_code == 400


@pytest.mark.django_db
def test_change_password_requires_auth(api):
    r = api.post("/api/accounts/change-password/",
                 {"old_password": "x", "new_password": "EvenNewer123"}, format="json")
    assert r.status_code == 401