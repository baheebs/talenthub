from rest_framework import generics, permissions, status
from rest_framework.generics import CreateAPIView, RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import Company, User,PasswordResetToken
from .serializers import CompanyCreateSerializer, RegisterSerializer, UserSerializer,ChangePasswordSerializer, ForgotPasswordSerializer, ResetPasswordSerializer

from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
import os
from django.conf import settings


class RegisterView(CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class CompanyCreateView(CreateAPIView):
    serializer_class = CompanyCreateSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request, *args, **kwargs):
        user = request.user
        if user.role != User.Role.COMPANY:
            return Response(
                {"detail": "Only company accounts can create a company."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if getattr(user, "company", None) is not None:
            return Response(
                {"detail": "You already own a company."},
                status=status.HTTP_409_CONFLICT,
            )
        return super().create(request, *args, **kwargs)


class MeView(RetrieveAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

class ForgotPasswordView(generics.GenericAPIView):
    serializer_class = ForgotPasswordSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        email = s.validated_data["email"].lower()
        user = User.objects.filter(email__iexact=email).first()
        if user:
            record = PasswordResetToken.issue_for(user)
            base = os.getenv("CORE_API_URL", "http://127.0.0.1:8000")
            link = f"{base}/api/accounts/reset-password/?token={record.token}"
            send_mail(
                subject="Reset your TalentHub password",
                message=(
                    f"Use this link within 1 hour: {link}\n"
                    "If you didn't request this, ignore this email."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,  # ← was "no-reply@talenthub.local"
                recipient_list=[user.email],
                fail_silently=False,  # ← stop hiding SMTP errors
            )
        return Response({"detail": "If that email exists, a reset link has been sent."})


class ResetPasswordView(generics.GenericAPIView):
    serializer_class = ResetPasswordSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        token_str = s.validated_data["token"]
        with transaction.atomic():
            # select_for_update: two concurrent resets of the same token
            # can't both succeed.
            record = PasswordResetToken.objects.select_for_update().filter(token=token_str).first()
            if record is None or not record.is_valid():
                return Response({"detail": "Invalid or expired token."}, status=status.HTTP_400_BAD_REQUEST)
            user = record.user
            user.set_password(s.validated_data["new_password"])
            user.save()
            record.used_at = timezone.now()
            record.save()
        return Response({"detail": "Password updated."})


class ChangePasswordView(generics.GenericAPIView):
    serializer_class = ChangePasswordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(s.validated_data["old_password"]):
            return Response({"detail": "Current password is incorrect."}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(s.validated_data["new_password"])
        user.save()
        # Honest caveat (interview talking point): issued JWTs stay valid
        # until their 15-min expiry; full revocation needs SimpleJWT blacklist.
        return Response({"detail": "Password changed."})