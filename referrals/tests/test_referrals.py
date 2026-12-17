# The three tests for the prototype. Run them with `pytest`.
#
# pytest finds every function whose name starts with test_ and runs it.
# `assert something` fails the test if `something` is false.
# The parameters (world, client_for) are fixtures defined in conftest.py.
import threading

import pytest
from django.db import connection, transaction

from referrals.models import Referral, ReferralEvent
from referrals.services import InvalidTransition, change_status, create_referral


def test_visible_to_only_sender_and_receiver(world, client_for):
    """The visibility rule holds at the queryset and at every API endpoint."""
    r = world.referral

    # First check the queryset directly: the sender and receiver see it, the outsider doesn't.
    assert list(Referral.objects.visible_to(world.case_manager)) == [r]
    assert list(Referral.objects.visible_to(world.intake)) == [r]
    assert list(Referral.objects.visible_to(world.outsider)) == []

    # Then check every API endpoint as the outsider.
    outsider = client_for(world.outsider)
    # The list is empty...
    assert outsider.get("/api/referrals/").json() == []
    # ...and asking for the referral by ID gives "not found".
    # 404, not 403: the API doesn't even confirm the referral exists.
    assert outsider.get(f"/api/referrals/{r.pk}/").status_code == 404
    assert outsider.get(f"/api/referrals/{r.pk}/events/").status_code == 404
    assert outsider.post(f"/api/referrals/{r.pk}/transition/", {"status": "accepted"}).status_code == 404

    # The sender and the receiver can both read it.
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
    # The refused move left the database unchanged.
    r.refresh_from_db()
    assert r.status == "accepted"

    # The timeline has one event per change, in order, with who made each one.
    # The refused moves above left no events behind.
    timeline = client_for(world.case_manager).get(f"/api/referrals/{r.pk}/events/").json()
    assert [(e["from_status"], e["to_status"], e["actor"]) for e in timeline] == [
        ("", "draft", "casey"),
        ("draft", "sent", "casey"),
        ("sent", "opened", "pat"),
        ("opened", "accepted", "pat"),
    ]
    assert timeline[-1]["note"] == "Opening on Tuesdays"


# transaction=True: normally each test runs inside one transaction that is rolled back at the end.
# This test needs real commits, because a second thread (with its own database connection) must
# see the changes, so we ask pytest-django to really commit and clean up afterwards.
@pytest.mark.django_db(transaction=True)
# SQLite doesn't support row locks, so this test only runs against Postgres.
@pytest.mark.skipif(connection.vendor != "postgresql", reason="Row locks need Postgres")
def test_status_change_waits_for_row_lock(world):
    """Two people accept and decline at once: the second waits for the first, then fails cleanly.

    The main thread holds the row lock and accepts. A second thread tries to
    decline the same referral. It must block on the lock rather than read the
    stale "opened" status, then get InvalidTransition once the accept commits.
    """
    r = world.referral
    # The other thread writes its outcome here so the main thread can check it.
    result = {}

    # This function runs in a second thread, like a second person clicking "decline" at the same moment.
    def decline_in_other_thread():
        try:
            change_status(referral_id=r.pk, user=world.intake, to_status="declined")
            result["outcome"] = "declined"
        except InvalidTransition:
            result["outcome"] = "refused"
        finally:
            # Each thread gets its own database connection, so close it when the thread is done.
            connection.close()

    with transaction.atomic():
        # Take the row lock in the main thread, as if a first request is in the middle of a change.
        Referral.objects.select_for_update().get(pk=r.pk)
        other = threading.Thread(target=decline_in_other_thread)
        other.start()
        # Wait up to half a second. The other thread should still be running, stuck waiting for the lock.
        other.join(timeout=0.5)
        assert other.is_alive(), "the second request should be waiting on the row lock"
        # While still holding the lock, accept the referral.
        change_status(referral_id=r.pk, user=world.intake, to_status="accepted")
    # Leaving the `with` block commits and releases the lock, so the other thread can continue.

    # The other thread now sees "accepted", and accepted -> declined isn't allowed, so it's refused.
    other.join(timeout=5)
    assert not other.is_alive()
    assert result["outcome"] == "refused"

    # The accept stuck, and no "declined" event was written.
    r.refresh_from_db()
    assert r.status == "accepted"
    assert not ReferralEvent.objects.filter(referral=r, to_status="declined").exists()
