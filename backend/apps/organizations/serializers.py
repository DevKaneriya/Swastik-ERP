from rest_framework import serializers

from .models import Company


class CompanySerializer(serializers.ModelSerializer):
    hr_access = serializers.BooleanField(read_only=True)
    role = serializers.CharField(read_only=True)

    class Meta:
        model = Company
        fields = ("id", "code", "name", "role", "hr_access")
