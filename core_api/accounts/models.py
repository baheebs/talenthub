from django.contrib.auth.models import AbstractUser
from django.db import models
import secrets
from datetime import timedelta
from django.utils import timezone

class User(AbstractUser):
    """Custom user: every account carries a role.

    candidate — browses jobs, applies
    company   — owns a Company, posts jobs, reviews applications
    admin     — platform operator
    """

    class Role(models.TextChoices):
        CANDIDATE = "candidate", "Candidate"
        COMPANY = "company", "Company"
        ADMIN = "admin", "Admin"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.CANDIDATE)

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"

class Company(models.Model):
    """A hiring organization. One company user owns one company (v1)."""

    owner = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="company"
    )
    name = models.CharField(max_length=200)
    website = models.URLField(blank=True, default="")
    location = models.CharField(max_length=120, blank=True, default="")
    about = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.name

class PasswordResetToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reset_tokens")
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def issue_for(cls, user, hours=1):
        return cls.objects.create(
            user=user,
            token=secrets.token_urlsafe(32),
            expires_at=timezone.now() + timedelta(hours=hours),
        )

    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()