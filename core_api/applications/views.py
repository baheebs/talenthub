# from django.core.exceptions import ValidationError
from rest_framework import status, viewsets
# from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import User
from .models import Application
from .serializers import ApplicationSerializer
from django.db import transaction

from events.publisher import publish_event
from django.db import IntegrityError, transaction
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import PermissionDenied, ValidationError


class ApplicationViewSet(viewsets.ModelViewSet):
    serializer_class = ApplicationSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        qs = Application.objects.select_related("job", "applicant")
        if user.role == User.Role.ADMIN:
            return qs
        if user.role == User.Role.COMPANY:
            company = getattr(user, "company", None)
            return qs.filter(job__company=company) if company else qs.none()
        return qs.filter(applicant=user)  # candidate sees only their own

    def perform_create(self, serializer):
        user = self.request.user
        if user.role not in (User.Role.CANDIDATE, User.Role.ADMIN):
            raise PermissionDenied("Only candidates can submit applications.")

        job = self.request.data.get("job")
        if Application.objects.filter(applicant=user, job=job).exists():
            raise ValidationError("You've already applied to this job.")

        try:
            with transaction.atomic():
                serializer.save(applicant=user)
        except IntegrityError:
            raise ValidationError("You've already applied to this job.")

    def partial_update(self, request, *args, **kwargs):
        """The only way state ever changes: POST a new 'state', rules enforced here."""
        app = self.get_object()
        new_state = request.data.get("state")
        if not new_state:
            return Response({"detail": "Provide a new 'state'."}, status=status.HTTP_400_BAD_REQUEST)

        user = request.user
        if user.role == User.Role.COMPANY:
            company = getattr(user, "company", None)
            if not company or app.job.company_id != company.id:
                raise PermissionDenied("You can only move applications on your company's jobs.")
        elif user.role != User.Role.ADMIN:
            raise PermissionDenied("Only the hiring company or an admin can change application state.")

        try:
            app.transition(new_state)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)

        app.save(update_fields=["state", "updated_at"]),
        transaction.on_commit(
            lambda: publish_event(
                "application.state_changed",
                {
                    "application_id": app.id,
                    "applicant_id": app.applicant_id,
                    "job_id": app.job_id,
                    "job_title": app.job.title,
                    "state": app.state,
                },
            )
        )
        return Response(self.get_serializer(app).data)