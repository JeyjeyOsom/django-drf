from django.conf import settings
from django.db import models
from django.db.models import Q


class Organization(models.Model):
    class Kind(models.TextChoices):
        COUNTY = "county", "County"
        TRIBAL_NATION = "tribal_nation", "Tribal nation"
        PROVIDER = "provider", "Provider"
        HEALTH_PLAN = "health_plan", "Health plan"

    name = models.CharField(max_length=200, unique=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)

    def __str__(self):
        return self.name


class Membership(models.Model):
    """A user belongs to one or more organisations. All access flows from this table."""

    class Role(models.TextChoices):
        STAFF = "staff", "Staff"
        ADMIN = "admin", "Admin"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STAFF)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "organization"], name="unique_membership")]

    def __str__(self):
        return f"{self.user} @ {self.organization} ({self.role})"


class ReferralQuerySet(models.QuerySet):
    def visible_to(self, user):
        """The one visibility rule: a referral is visible to members of the
        sending org, and to members of the receiving org once it has been
        sent (not while it's a draft). Nobody else sees it.

        Every view, export and background job starts from this queryset.
        A subquery (not a join on memberships) keeps rows unique and lets
        select_for_update() lock just the referral rows.
        """
        if not user or not user.is_authenticated:
            return self.none()
        org_ids = Membership.objects.filter(user=user).values("organization_id")
        return self.filter(
            Q(from_org_id__in=org_ids)
            | (Q(to_org_id__in=org_ids) & ~Q(status=Referral.Status.DRAFT))
        )


class Referral(models.Model):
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

    from_org = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="sent_referrals")
    to_org = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="received_referrals")
    # An opaque reference into the sender's own system: no names or diagnoses here.
    client_reference = models.CharField(max_length=64)
    service = models.CharField(max_length=120)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.ROUTINE)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ReferralQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=~Q(from_org=models.F("to_org")), name="referral_not_to_self"),
        ]
        indexes = [models.Index(fields=["to_org", "status"]), models.Index(fields=["from_org", "status"])]

    def __str__(self):
        return f"Referral #{self.pk}: {self.from_org} → {self.to_org} ({self.status})"


class ReferralEvent(models.Model):
    """Append-only timeline. It is both what users see and the audit trail."""

    class Kind(models.TextChoices):
        CREATED = "created", "Created"
        STATUS_CHANGED = "status_changed", "Status changed"

    referral = models.ForeignKey(Referral, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    from_status = models.CharField(max_length=12, choices=Referral.Status.choices, blank=True)
    to_status = models.CharField(max_length=12, choices=Referral.Status.choices)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("ReferralEvent is append-only and cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("ReferralEvent is append-only and cannot be deleted.")

    def __str__(self):
        return f"{self.referral_id}: {self.from_status or '∅'} → {self.to_status} by {self.actor}"
