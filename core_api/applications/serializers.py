from rest_framework import serializers

from .models import Application


class ApplicationSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(source="job.title", read_only=True)

    class Meta:
        model = Application
        fields = ("id", "applicant", "job", "job_title", "state", "cover_letter",
                  "created_at", "updated_at")
        read_only_fields = ("id", "applicant", "state", "created_at", "updated_at", "job_title")