from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from accounts.models import User
from accounts.permissions import IsCompanyOwner
from .models import Job
from django.db import transaction

from events.publisher import publish_event
from .serializers import JobSerializer

class JobViewSet(ModelViewSet):
    serializer_class = JobSerializer
    lookup_field = "id"

    def get_queryset(self):
        qs = Job.objects.select_related("company")
        user = self.request.user
        if user.is_authenticated:
            if user.role == User.Role.ADMIN:
                return qs
            if user.role == User.Role.COMPANY:
                company = getattr(user, "company", None)
                return qs.filter(company_id=company.id) if company else qs.none()
        return qs.filter(is_active=True)

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [AllowAny()]
        return [IsAuthenticated(), IsCompanyOwner()]

    def perform_create(self, serializer):
        company = getattr(self.request.user, "company", None)
        if company is None:
            raise PermissionDenied("You must own a company to post jobs.")
        job = serializer.save(company=company)
        transaction.on_commit(
            lambda: publish_event("job.created", JobSerializer(job).data)
        )



