# admin.py sets up Django's built-in admin site (/admin/) for this app's models.
#
# Registering a model gives staff a ready-made back office: lists, search,
# filters and edit forms, with no extra code. The classes below customise what
# each page shows and what staff are allowed to do there.
from django.contrib import admin

from .models import Membership, Organization, Referral, ReferralEvent

# In production the admin shows health information: restrict it to staff with MFA,
# put it on a separate host or VPN, and log who opens what.


# An "inline" shows related rows inside another model's page.
# Here: an organisation's page lists its members in a table.
class MembershipInline(admin.TabularInline):
    model = Membership
    # Number of empty rows shown for adding new members. 0 keeps the page tidy.
    extra = 0


# @admin.register(Model) connects a model to its admin settings class.
@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    # The columns shown on the list page.
    list_display = ["name", "kind"]
    # Adds a filter sidebar, e.g. "show only providers".
    list_filter = ["kind"]
    inlines = [MembershipInline]


# Shows a referral's timeline on its page, read-only.
class ReferralEventInline(admin.TabularInline):
    model = ReferralEvent
    extra = 0
    # Hide the "delete" checkbox: events can never be removed.
    can_delete = False
    readonly_fields = ["kind", "from_status", "to_status", "actor", "note", "created_at"]

    # Returning False hides the "add another" link, so events can't be added by hand either.
    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = ["id", "from_org", "to_org", "service", "priority", "status", "created_at"]
    list_filter = ["status", "priority"]
    # Loads the organisations in the same query as the referrals, so the list page doesn't run one query per row.
    list_select_related = ["from_org", "to_org"]
    # Status changes must go through services.change_status so they're locked and logged.
    readonly_fields = ["status", "created_by", "created_at", "updated_at"]
    inlines = [ReferralEventInline]

    # Nobody can delete a referral from the admin.
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReferralEvent)
class ReferralEventAdmin(admin.ModelAdmin):
    list_display = ["referral", "kind", "from_status", "to_status", "actor", "created_at"]

    # Events can be viewed here but never added, changed or deleted.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
