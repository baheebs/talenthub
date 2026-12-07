from rest_framework.permissions import BasePermission

from .models import User


class IsCompanyOwner(BasePermission):
    """Admins pass everywhere. A company user may only touch their own company's jobs."""

    def has_permission(self, request, view):
        user = request.user
        if not user.is_authenticated:
            return False
        return user.role in (User.Role.ADMIN, User.Role.COMPANY)

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == User.Role.ADMIN:
            return True
        if user.role == User.Role.COMPANY:
            company = getattr(user, "company", None)  # None if no company yet
            return company is not None and company.id == obj.company_id
        return False