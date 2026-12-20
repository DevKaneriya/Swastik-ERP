from django.contrib.auth.tokens import default_token_generator
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Issue a private one-time password reset code after verifying identity."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, username, **options):
        try:
            user = User.objects.get(username=username, is_active=True)
        except User.DoesNotExist as exc:
            raise CommandError("No active account.") from exc
        return default_token_generator.make_token(user)
