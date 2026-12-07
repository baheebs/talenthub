from django.db import models

from accounts.models import Company


class Job(models.Model):
    """A single job posting owned by a company."""

    class Remote(models.TextChoices):
        ONSITE = "onsite", "On-site"
        HYBRID = "hybrid", "Hybrid"
        REMOTE = "remote", "Remote"

    title = models.CharField(max_length=200)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="jobs"
    )
    description = models.TextField()
    location = models.CharField(max_length=120, blank=True, default="")
    remote = models.CharField(max_length=10, choices=Remote.choices, default=Remote.ONSITE)
    salary_min = models.PositiveIntegerField(null=True, blank=True)
    salary_max = models.PositiveIntegerField(null=True, blank=True)
    # e.g. ["django", "fastapi", "postgres"] — JSONB in Postgres, queried by FastAPI
    skills = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["title", "created_at"]),
            models.Index(fields=["company", "is_active"]),
        ]

    def __str__(self) -> str:
        return self.title