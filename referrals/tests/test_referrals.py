import threading

import pytest
from django.db import connection, transaction

from referrals.models import Referral, ReferralEvent
from referrals.services import InvalidTransition, change_status, create_referral


def test_visible_to_only_sender_and_receiver(world, client_for):
    """The visibility rule holds at the queryset and at every API endpoint."""
    r = world.referral

    assert list(Referral.objects.visible_to(world.case_manager)) == [r]
    assert list(Referral.objects.visible_to(world.intake)) == [r]
    assert list(Referral.objects.visible_to(world.outsider)) == []

    outsider = client_for(world.outsider)
    assert outsider.get("/api/referrals/").json() == []
    # 404, not 403: the API doesn't even confirm the referral exists.
    assert outsider.get(f"/api/referrals/{r.pk}/").status_code == 404
    assert outsider.get(f"/api/referrals/{r.pk}/events/").status_code == 404
    assert outsider.post(f"/api/referrals/{r.pk}/transition/", {"status": "accepted"}).status_code == 404

    for user in (world.case_manager, world.intake):
        assert client_for(user).get(f"/api/referrals/{r.pk}/").json()["status"] == "opened"

    # A draft stays with the sender until it's sent.
    draft = create_referral(
        user=world.case_manager, from_org=world.county, to_org=world.provider, client_reference="DC-0002", service="ICS"
    )
    assert draft in Referral.objects.visible_to(world.case_manager)
    assert draft not in Referral.objects.visible_to(world.intake)
    assert client_for(world.intake).get(f"/api/referrals/{draft.pk}/").status_code == 404


def test_status_change_is_checked_and_logged(world, client_for):
    """Only the right side can make a move, bad moves are refused, and every move lands in the timeline."""
    r = world.referral

    # The sender can't accept its own referral.
    resp = client_for(world.case_manager).post(f"/api/referrals/{r.pk}/transition/", {"status": "accepted"})
    assert resp.status_code == 403

    # The receiving provider can.
    resp = client_for(world.intake).post(
        f"/api/referrals/{r.pk}/transition/", {"status": "accepted", "note": "Opening on Tuesdays"}
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "accepted"

    # Accepted can't jump back to declined.
    resp = client_for(world.intake).post(f"/api/referrals/{r.pk}/transition/", {"status": "declined"})
    assert resp.status_code == 409
    r.refresh_from_db()
    assert r.status == "accepted"

    timeline = client_for(world.case_manager).get(f"/api/referrals/{r.pk}/events/").json()
    assert [(e["from_status"], e["to_status"], e["actor"]) for e in timeline] == [
        ("", "draft", "casey"),
        ("draft", "sent", "casey"),
        ("sent", "opened", "pat"),
        ("opened", "accepted", "pat"),
    ]
    assert timeline[-1]["note"] == "Opening on Tuesdays"


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="Row locks need Postgres")
def test_status_change_waits_for_row_lock(world):
    """Two people accept and decline at once: the second waits for the first, then fails cleanly.

    The main thread holds the row lock and accepts. A second thread tries to
    decline the same referral. It must block on the lock rather than read the
    stale "opened" status, then get InvalidTransition once the accept commits.
    """
    r = world.referral
    result = {}

    def decline_in_other_thread():
        try:
            change_status(referral_id=r.pk, user=world.intake, to_status="declined")
            result["outcome"] = "declined"
        except InvalidTransition:
            result["outcome"] = "refused"
        finally:
            connection.close()

    with transaction.atomic():
        Referral.objects.select_for_update().get(pk=r.pk)
        other = threading.Thread(target=decline_in_other_thread)
        other.start()
        other.join(timeout=0.5)
        assert other.is_alive(), "the second request should be waiting on the row lock"
        change_status(referral_id=r.pk, user=world.intake, to_status="accepted")

    other.join(timeout=5)
    assert not other.is_alive()
    assert result["outcome"] == "refused"

    r.refresh_from_db()
    assert r.status == "accepted"
    assert not ReferralEvent.objects.filter(referral=r, to_status="declined").exists()
