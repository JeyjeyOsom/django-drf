# A custom management command. Django turns any file in <app>/management/commands/
# into a command named after the file, so this one runs with:
#     python manage.py seed_demo
# It fills an empty database with sample data you can try the API with.

# get_user_model() returns the user model this project uses, so we don't hard-code it.
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from referrals.models import Membership, Organization, Referral
from referrals.services import create_referral

# A throwaway password for local testing. Never use a fixed password like this on a real server.
PASSWORD = "demo-pass-123"


# Every management command is a class called Command that inherits from BaseCommand.
class Command(BaseCommand):
    # Shown by `python manage.py help seed_demo`.
    help = "Create three organisations, one user in each, and a draft referral. Local use only."

    # handle() is the code that runs when the command is called.
    def handle(self, *args, **options):
        User = get_user_model()
        # username -> (organisation name, organisation kind)
        orgs = {
            "casey": ("Dakota County", Organization.Kind.COUNTY),
            "pat": ("Northstar Supports", Organization.Kind.PROVIDER),
            "otto": ("Lakeside Living", Organization.Kind.PROVIDER),
        }
        for username, (org_name, kind) in orgs.items():
            # get_or_create returns the existing row if there is one, otherwise creates it.
            # That makes the command safe to run more than once. It returns (object, was_it_created).
            # `defaults` are only used when a new row is created.
            org, _ = Organization.objects.get_or_create(name=org_name, defaults={"kind": kind})
            user, created = User.objects.get_or_create(username=username)
            if created:
                # set_password stores a secure hash, never the plain password.
                user.set_password(PASSWORD)
                user.save()
            Membership.objects.get_or_create(user=user, organization=org)

        casey = User.objects.get(username="casey")
        # Only add the sample referral if the database has none, so running the command twice doesn't make two.
        if not Referral.objects.exists():
            create_referral(
                user=casey,
                from_org=Organization.objects.get(name="Dakota County"),
                to_org=Organization.objects.get(name="Northstar Supports"),
                client_reference="DC-0001",
                service="Integrated community supports (CADI waiver)",
            )
        # self.stdout.write prints to the terminal; style.SUCCESS shows it in green.
        self.stdout.write(self.style.SUCCESS(
            f"Users casey (county), pat (receiving provider), otto (other provider); password {PASSWORD}"
        ))
