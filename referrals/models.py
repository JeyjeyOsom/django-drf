# models.py describes the database tables for this app.
#
# In Django, each class that inherits from models.Model becomes one table,
# and each attribute like `name = models.CharField(...)` becomes one column.
# You never write CREATE TABLE yourself: you change this file, run
# `python manage.py makemigrations` (Django writes a migration file describing
# the change), then `python manage.py migrate` (Django applies it to the database).

# `settings` lets us refer to the user model without hard-coding which one it is.
from django.conf import settings
from django.db import models

# Q objects let us build "OR" conditions in queries, e.g. Q(a=1) | Q(b=2).
from django.db.models import Q


class Organization(models.Model):
    """A county, tribal nation, provider or health plan that uses the system."""

    # TextChoices is a list of allowed values for a text column.
    # Each line is: PYTHON_NAME = "value stored in the database", "Label shown to people".
    class Kind(models.TextChoices):
        COUNTY = "county", "County"
        TRIBAL_NATION = "tribal_nation", "Tribal nation"
        PROVIDER = "provider", "Provider"
        HEALTH_PLAN = "health_plan", "Health plan"

    # A short text column. unique=True means no two organisations can share a name.
    name = models.CharField(max_length=200, unique=True)
    # choices=... means Django only accepts one of the Kind values above.
    kind = models.CharField(max_length=20, choices=Kind.choices)

    # __str__ controls how an object is shown as text, for example in the admin site.
    def __str__(self):
        return self.name


class Membership(models.Model):
    """A user belongs to one or more organisations. All access flows from this table."""

    class Role(models.TextChoices):
        STAFF = "staff", "Staff"
        ADMIN = "admin", "Admin"

    # A ForeignKey is a link to a row in another table (here: a user).
    # on_delete=CASCADE: if the user is deleted, their memberships are deleted too.
    # related_name="memberships" lets us go the other way: some_user.memberships.all().
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    # default=... is the value used when none is given.
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STAFF)

    # Meta holds settings for the whole table rather than one column.
    class Meta:
        # The database itself refuses a second membership for the same user and organisation.
        constraints = [models.UniqueConstraint(fields=["user", "organization"], name="unique_membership")]

    def __str__(self):
        return f"{self.user} @ {self.organization} ({self.role})"


# A QuerySet is Django's name for "a database query that hasn't run yet".
# Writing our own QuerySet class lets us add reusable filters, so we can write
# Referral.objects.visible_to(user) anywhere instead of repeating the filter logic.
class ReferralQuerySet(models.QuerySet):
    def visible_to(self, user):
        """The one visibility rule: a referral is visible to members of the
        sending org, and to members of the receiving org once it has been
        sent (not while it's a draft). Nobody else sees it.

        Every view, export and background job starts from this queryset.
        A subquery (not a join on memberships) keeps rows unique and lets
        select_for_update() lock just the referral rows.
        """
        # Logged-out visitors see nothing. self.none() is an empty result that never touches the database.
        if not user or not user.is_authenticated:
            return self.none()
        # The IDs of every organisation this user belongs to. .values(...) keeps this as a
        # subquery: Django puts it inside the main SQL query instead of running it separately.
        org_ids = Membership.objects.filter(user=user).values("organization_id")
        # In Django, `from_org_id__in=org_ids` means "from_org_id is one of org_ids".
        # The double underscore (__) adds a lookup like "in", "gt" (greater than) or "contains".
        # | means OR, & means AND, and ~ means NOT.
        return self.filter(
            Q(from_org_id__in=org_ids)
            | (Q(to_org_id__in=org_ids) & ~Q(status=Referral.Status.DRAFT))
        )


class Referral(models.Model):
    """One referral: an organisation asking a provider to take on a client."""

    # The steps a referral can be in. Which moves between them are allowed lives in services.py.
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        OPENED = "opened", "Opened"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        SCHEDULED = "scheduled", "Next step scheduled"
        CLOSED = "closed", "Closed"
        WITHDRAWN = "withdrawn", "Withdrawn"

    class Priority(models.TextChoices):
        ROUTINE = "routine", "Routine"
        URGENT = "urgent", "Urgent"

    # Two links to the same table, so each needs its own related_name:
    # some_org.sent_referrals.all() and some_org.received_referrals.all().
    # on_delete=PROTECT: Django refuses to delete an organisation that still has referrals.
    from_org = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="sent_referrals")
    to_org = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="received_referrals")
    # An opaque reference into the sender's own system: no names or diagnoses here.
    client_reference = models.CharField(max_length=64)
    service = models.CharField(max_length=120)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.ROUTINE)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    # related_name="+" means "don't create a reverse link"; we never need user.referrals_created.
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    # auto_now_add: set once, when the row is created. auto_now: updated every time the row is saved.
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # `objects` is the entry point for every query, like Referral.objects.filter(...).
    # Building it from our QuerySet adds .visible_to() to it.
    objects = ReferralQuerySet.as_manager()

    class Meta:
        # Default sort order: newest first (the minus sign means descending).
        ordering = ["-created_at"]
        constraints = [
            # The database refuses a referral whose sender and receiver are the same organisation.
            # F("to_org") means "the value of the to_org column in this same row".
            models.CheckConstraint(condition=~Q(from_org=models.F("to_org")), name="referral_not_to_self"),
        ]
        # Indexes make common lookups fast, e.g. "all sent referrals for this provider".
        indexes = [models.Index(fields=["to_org", "status"]), models.Index(fields=["from_org", "status"])]

    def __str__(self):
        return f"Referral #{self.pk}: {self.from_org} → {self.to_org} ({self.status})"


class ReferralEvent(models.Model):
    """Append-only timeline. It is both what users see and the audit trail."""

    class Kind(models.TextChoices):
        CREATED = "created", "Created"
        STATUS_CHANGED = "status_changed", "Status changed"

    # PROTECT here means a referral with history can never be deleted, which keeps the audit trail whole.
    # related_name="events" lets us write referral.events.all() to get its timeline.
    referral = models.ForeignKey(Referral, on_delete=models.PROTECT, related_name="events")
    # Who made the change.
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    # blank=True means it may be left empty: a newly created referral has no previous status.
    from_status = models.CharField(max_length=12, choices=Referral.Status.choices, blank=True)
    to_status = models.CharField(max_length=12, choices=Referral.Status.choices)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Oldest first, so the timeline reads top to bottom. "id" breaks ties between events in the same instant.
        ordering = ["created_at", "id"]

    # We override save() and delete() so that once an event is written it can't be edited or removed.
    # A new event has no primary key (pk) yet; an existing one does, so a pk means "this is an edit".
    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("ReferralEvent is append-only and cannot be changed.")
        # super().save(...) calls Django's normal save, which actually writes the row.
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("ReferralEvent is append-only and cannot be deleted.")

    def __str__(self):
        return f"{self.referral_id}: {self.from_status or '∅'} → {self.to_status} by {self.actor}"
