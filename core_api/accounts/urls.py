from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import CompanyCreateView, MeView, RegisterView,ForgotPasswordView,ResetPasswordView,ChangePasswordView

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("company/", CompanyCreateView.as_view(), name="company-create"),
    path("me/", MeView.as_view(), name="me"),
    path("auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("forgot-password/", ForgotPasswordView.as_view(), name="forgot-password"),
    path("reset-password/", ResetPasswordView.as_view(), name="reset-password"),
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
]