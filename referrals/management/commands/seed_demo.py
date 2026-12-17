from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from referrals.models import Membership, Organization, Referral
from referrals.services import create_referral

PASSWORD = "demo-pass-123"


class Command(BaseCommand):
    help = "Create three organisations, one user in each, and a draft referral. Local use only."

    def handle(self, *args, **options):
        User = get_user_model()
        orgs = {
            "casey": ("Dakota County", Organization.Kind.COUNTY),
            "pat": ("Northstar Supports", Organization.Kind.PROVIDER),
            "otto": ("Lakeside Living", Organization.Kind.PROVIDER),
        }
        for username, (org_name, kind) in orgs.items():
            org, _ = Organization.objects.get_or_create(name=org_name, defaults={"kind": kind})
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_password(PASSWORD)
                user.save()
            Membership.objects.get_or_create(user=user, organization=org)

        casey = User.objects.get(username="casey")
        if not Referral.objects.exists():
            create_referral(
                user=casey,
                from_org=Organization.objects.get(name="Dakota County"),
                to_org=Organization.objects.get(name="Northstar Supports"),
                client_reference="DC-0001",
                service="Integrated community supports (CADI waiver)",
            )
        self.stdout.write(self.style.SUCCESS(
            f"Users casey (county), pat (receiving provider), otto (other provider); password {PASSWORD}"
        ))
