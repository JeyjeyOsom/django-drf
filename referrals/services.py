"""Business rules for referrals. Views stay thin and call these."""

from django.db import transaction

from .models import Membership, Referral, ReferralEvent

S = Referral.Status
SENDER, RECEIVER = "sender", "receiver"

# (from, to) -> which side of the referral may make that move.
TRANSITIONS = {
    (S.DRAFT, S.SENT): {SENDER},
    (S.SENT, S.OPENED): {RECEIVER},
    (S.OPENED, S.ACCEPTED): {RECEIVER},
    (S.OPENED, S.DECLINED): {RECEIVER},
    (S.ACCEPTED, S.SCHEDULED): {RECEIVER},
    (S.SCHEDULED, S.CLOSED): {SENDER, RECEIVER},
    (S.DRAFT, S.WITHDRAWN): {SENDER},
    (S.SENT, S.WITHDRAWN): {SENDER},
    (S.OPENED, S.WITHDRAWN): {SENDER},
    (S.ACCEPTED, S.WITHDRAWN): {SENDER},
}


class InvalidTransition(Exception):
    """The move isn't allowed from the referral's current status."""


class NotAllowed(Exception):
    """The move exists, but the user's side of the referral can't make it."""


def sides_for(user, referral):
    org_ids = set(Membership.objects.filter(user=user).values_list("organization_id", flat=True))
    sides = set()
    if referral.from_org_id in org_ids:
        sides.add(SENDER)
    if referral.to_org_id in org_ids:
        sides.add(RECEIVER)
    return sides


@transaction.atomic
def create_referral(*, user, **fields):
    referral = Referral.objects.create(created_by=user, status=S.DRAFT, **fields)
    ReferralEvent.objects.create(referral=referral, actor=user, kind=ReferralEvent.Kind.CREATED, to_status=S.DRAFT)
    return referral


def change_status(*, referral_id, user, to_status, note=""):
    """Move a referral to a new status, safely under concurrency.

    1. Lock the row (SELECT ... FOR UPDATE), starting from visible_to so a
       user can never lock, or learn about, a referral they can't see.
    2. Validate the move against the *locked* current status. A second
       request racing this one waits on the lock, then sees the new status
       and fails cleanly instead of overwriting it.
    3. Save the status and write the event in the same transaction, so the
       timeline can never disagree with the referral.
    """
    with transaction.atomic():
        referral = (
            Referral.objects.visible_to(user)
            .select_for_update()
            .get(pk=referral_id)  # Referral.DoesNotExist -> 404 in the view
        )
        from_status = referral.status
        allowed = TRANSITIONS.get((from_status, to_status))
        if allowed is None:
            raise InvalidTransition(f"Can't move a referral from {from_status} to {to_status}.")
        if not (allowed & sides_for(user, referral)):
            raise NotAllowed(f"Only the {' or '.join(sorted(allowed))} can move it to {to_status}.")

        referral.status = to_status
        referral.save(update_fields=["status", "updated_at"])
        ReferralEvent.objects.create(
            referral=referral,
            actor=user,
            kind=ReferralEvent.Kind.STATUS_CHANGED,
            from_status=from_status,
            to_status=to_status,
            note=note,
        )
        # Notifications would go here via transaction.on_commit(lambda: notify.delay(referral.pk)),
        # so a Celery task never fires for a change that rolled back.
    return referral
