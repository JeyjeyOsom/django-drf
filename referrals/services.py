"""Business rules for referrals. Views stay thin and call these.

Keeping the rules here, rather than inside the API views, means the same rules
apply wherever a referral is changed from: the API, a management command, a
background job or a test.
"""

# transaction lets several database changes succeed or fail together.
from django.db import transaction

from .models import Membership, Referral, ReferralEvent

# Short aliases so the table below stays readable.
S = Referral.Status
SENDER, RECEIVER = "sender", "receiver"

# Every allowed move, and which side of the referral may make it.
# Read each line as: (current status, new status): {who may do it}.
# Any move not listed here is refused.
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


# Our own error types. The view (views.py) turns each one into the right HTTP response.
class InvalidTransition(Exception):
    """The move isn't allowed from the referral's current status."""


class NotAllowed(Exception):
    """The move exists, but the user's side of the referral can't make it."""


def sides_for(user, referral):
    """Return which sides of this referral the user is on: sender, receiver, both or neither."""
    # values_list(..., flat=True) gives a plain list of IDs instead of full objects.
    org_ids = set(Membership.objects.filter(user=user).values_list("organization_id", flat=True))
    sides = set()
    if referral.from_org_id in org_ids:
        sides.add(SENDER)
    if referral.to_org_id in org_ids:
        sides.add(RECEIVER)
    return sides


# @transaction.atomic wraps the whole function in a database transaction: if anything inside
# fails, nothing is saved. Here that means we never get a referral without its "created" event.
@transaction.atomic
def create_referral(*, user, **fields):
    # The `*` in the signature forces callers to name the arguments: create_referral(user=..., service=...).
    # **fields collects the remaining named arguments (from_org, to_org, service, ...) into a dict.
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
    # `with transaction.atomic():` does the same job as the decorator above, for just this block.
    # The lock taken below is held until this block ends.
    with transaction.atomic():
        referral = (
            # Only look among referrals this user is allowed to see.
            Referral.objects.visible_to(user)
            # Lock the row. If another request already holds the lock, this line waits until it's released.
            .select_for_update()
            # Fetch exactly one referral. If none matches, Django raises Referral.DoesNotExist.
            .get(pk=referral_id)  # Referral.DoesNotExist -> 404 in the view
        )
        from_status = referral.status
        # Look the move up in the table. .get() returns None when the move isn't listed.
        allowed = TRANSITIONS.get((from_status, to_status))
        if allowed is None:
            raise InvalidTransition(f"Can't move a referral from {from_status} to {to_status}.")
        # `&` between two sets keeps what they have in common. Empty means the user is on the wrong side.
        if not (allowed & sides_for(user, referral)):
            raise NotAllowed(f"Only the {' or '.join(sorted(allowed))} can move it to {to_status}.")

        referral.status = to_status
        # update_fields saves only these columns, so we don't overwrite other columns by accident.
        referral.save(update_fields=["status", "updated_at"])
        # Record the change in the timeline, inside the same transaction as the status change.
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
