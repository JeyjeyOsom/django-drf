from rest_framework import serializers

from .models import Membership, Organization, Referral, ReferralEvent


class ReferralSerializer(serializers.ModelSerializer):
    from_org_name = serializers.CharField(source="from_org.name", read_only=True)
    to_org_name = serializers.CharField(source="to_org.name", read_only=True)

    class Meta:
        model = Referral
        fields = [
            "id", "from_org", "from_org_name", "to_org", "to_org_name",
            "client_reference", "service", "priority", "status", "created_at", "updated_at",
        ]
        read_only_fields = ["status", "created_at", "updated_at"]

    def validate_from_org(self, org):
        user = self.context["request"].user
        if not Membership.objects.filter(user=user, organization=org).exists():
            raise serializers.ValidationError("You can only send referrals from your own organisation.")
        return org

    def validate(self, attrs):
        if attrs["from_org"] == attrs["to_org"]:
            raise serializers.ValidationError("A referral must go to a different organisation.")
        if attrs["to_org"].kind != Organization.Kind.PROVIDER:
            raise serializers.ValidationError({"to_org": "Referrals go to providers."})
        return attrs


class TransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Referral.Status.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class ReferralEventSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.username", read_only=True)

    class Meta:
        model = ReferralEvent
        fields = ["id", "kind", "from_status", "to_status", "note", "actor", "created_at"]
