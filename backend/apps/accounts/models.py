from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Login identity. Company roles belong to memberships, not users."""
