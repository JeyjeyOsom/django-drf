import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from referrals.models import Membership, Organization
from referrals.services import change_status, create_referral


@pytest.fixture
def world(db):
    """A county sends a referral to one provider. A second provider is an outsider."""
    User = get_user_model()
    county = Organization.objects.create(name="Dakota County", kind=Organization.Kind.COUNTY)
    provider = Organization.objects.create(name="Northstar Supports", kind=Organization.Kind.PROVIDER)
    other = Organization.objects.create(name="Lakeside Living", kind=Organization.Kind.PROVIDER)

    case_manager = User.objects.create_user("casey")
    intake = User.objects.create_user("pat")
    outsider = User.objects.create_user("otto")
    Membership.objects.create(user=case_manager, organization=county)
    Membership.objects.create(user=intake, organization=provider)
    Membership.objects.create(user=outsider, organization=other)

    referral = create_referral(
        user=case_manager, from_org=county, to_org=provider, client_reference="DC-0001", service="ICS"
    )
    change_status(referral_id=referral.pk, user=case_manager, to_status="sent")
    change_status(referral_id=referral.pk, user=intake, to_status="opened")
    referral.refresh_from_db()

    class W:
        pass

    w = W()
    w.county, w.provider, w.other = county, provider, other
    w.case_manager, w.intake, w.outsider = case_manager, intake, outsider
    w.referral = referral
    return w


@pytest.fixture
def client_for():
    def make(user):
        c = APIClient()
        c.force_authenticate(user)
        return c

    return make
