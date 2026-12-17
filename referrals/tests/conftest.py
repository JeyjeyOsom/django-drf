# conftest.py holds shared test setup for pytest.
#
# A "fixture" is a function marked with @pytest.fixture. When a test function
# lists a fixture's name as a parameter, pytest runs the fixture first and passes
# in what it returns. Every test gets a fresh copy, so tests can't affect each other.
import pytest
from django.contrib.auth import get_user_model

# APIClient is DRF's fake web client: it sends requests to our API without starting a real server.
from rest_framework.test import APIClient

from referrals.models import Membership, Organization
from referrals.services import change_status, create_referral


# `db` is a fixture from pytest-django that gives this fixture access to a test database.
# Changes made in a test are rolled back afterwards, so each test starts with a clean database.
@pytest.fixture
def world(db):
    """A county sends a referral to one provider. A second provider is an outsider."""
    User = get_user_model()
    county = Organization.objects.create(name="Dakota County", kind=Organization.Kind.COUNTY)
    provider = Organization.objects.create(name="Northstar Supports", kind=Organization.Kind.PROVIDER)
    other = Organization.objects.create(name="Lakeside Living", kind=Organization.Kind.PROVIDER)

    # One user per organisation.
    case_manager = User.objects.create_user("casey")
    intake = User.objects.create_user("pat")
    outsider = User.objects.create_user("otto")
    Membership.objects.create(user=case_manager, organization=county)
    Membership.objects.create(user=intake, organization=provider)
    Membership.objects.create(user=outsider, organization=other)

    # Walk the referral to "opened": the county creates and sends it, then the provider opens it.
    referral = create_referral(
        user=case_manager, from_org=county, to_org=provider, client_reference="DC-0001", service="ICS"
    )
    change_status(referral_id=referral.pk, user=case_manager, to_status="sent")
    change_status(referral_id=referral.pk, user=intake, to_status="opened")
    # Reload from the database so our Python object has the latest status.
    referral.refresh_from_db()

    # An empty class used as a simple container, so tests can write world.county, world.intake and so on.
    class W:
        pass

    w = W()
    w.county, w.provider, w.other = county, provider, other
    w.case_manager, w.intake, w.outsider = case_manager, intake, outsider
    w.referral = referral
    return w


# This fixture returns a function. Tests call client_for(some_user) to get an API client logged in as that user.
@pytest.fixture
def client_for():
    def make(user):
        c = APIClient()
        # force_authenticate skips the log-in step and treats every request as coming from `user`.
        c.force_authenticate(user)
        return c

    return make
