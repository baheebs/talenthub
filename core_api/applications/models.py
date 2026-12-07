from django.core.exceptions import ValidationError
from django.db import models


class Application(models.Model):
    class State(models.TextChoices):
        APPLIED = "applied", "Applied"
        SCREENING = "screening", "Screening"
        INTERVIEW = "interview", "Interview"
        OFFER = "offer", "Offer"
        REJECTED = "rejected", "Rejected"

    # The whole state machine lives here: from-state -> [legal to-states].
    # Offer and Rejected are terminal (empty list = nowhere to go).
    ALLOWED = {
        State.APPLIED: [State.SCREENING, State.REJECTED],
        State.SCREENING: [State.INTERVIEW, State.REJECTED],
        State.INTERVIEW: [State.OFFER, State.REJECTED],
        State.OFFER: [],
        State.REJECTED: [],
    }

    applicant = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="applications"
    )
    job = models.ForeignKey(
        "jobs.Job", on_delete=models.CASCADE, related_name="applications"
    )
    state = models.CharField(max_length=10, choices=State.choices, default=State.APPLIED)
    cover_letter = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("applicant", "job"), name="unique_application_per_user_job"
            )
        ]

    def transition(self, new_state: str) -> None:
        """Validate + apply a state move. Raises on illegal moves. Does NOT save."""
        if new_state == self.state:
            return  # no-op, idempotent
        if new_state not in self.ALLOWED[self.state]:
            raise ValidationError(
                f"Illegal transition {self.state} -> {new_state}. "
                f"Allowed from {self.state}: {[s.value for s in self.ALLOWED[self.state]]}"
            )
        self.state = new_state

    def __str__(self) -> str:
        return f"App #{self.id}: {self.applicant.username} -> {self.job.title}"