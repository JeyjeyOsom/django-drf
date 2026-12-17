from django.contrib import admin

from .models import Membership, Organization, Referral, ReferralEvent

# In production the admin shows health information: restrict it to staff with MFA,
# put it on a separate host or VPN, and log who opens what.


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "kind"]
    list_filter = ["kind"]
    inlines = [MembershipInline]


class ReferralEventInline(admin.TabularInline):
    model = ReferralEvent
    extra = 0
    can_delete = False
    readonly_fields = ["kind", "from_status", "to_status", "actor", "note", "created_at"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = ["id", "from_org", "to_org", "service", "priority", "status", "created_at"]
    list_filter = ["status", "priority"]
    list_select_related = ["from_org", "to_org"]
    # Status changes must go through services.change_status so they're locked and logged.
    readonly_fields = ["status", "created_by", "created_at", "updated_at"]
    inlines = [ReferralEventInline]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReferralEvent)
class ReferralEventAdmin(admin.ModelAdmin):
    list_display = ["referral", "kind", "from_status", "to_status", "actor", "created_at"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
