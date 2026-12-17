# serializers.py converts between Python objects and JSON for the API.
#
# A Django REST Framework (DRF) serializer does two jobs:
#   - output: turns a Referral object into a JSON dict to send back to the client
#   - input:  checks JSON sent by the client (validation) before we save anything
from rest_framework import serializers

from .models import Membership, Organization, Referral, ReferralEvent


# A ModelSerializer builds its fields automatically from a model, so we only list which ones we want.
class ReferralSerializer(serializers.ModelSerializer):
    # Extra output-only fields. source="from_org.name" follows the link to the organisation and reads its name.
    # read_only=True means clients can see this field but can't send it.
    from_org_name = serializers.CharField(source="from_org.name", read_only=True)
    to_org_name = serializers.CharField(source="to_org.name", read_only=True)

    class Meta:
        model = Referral
        # The fields that appear in the JSON.
        fields = [
            "id", "from_org", "from_org_name", "to_org", "to_org_name",
            "client_reference", "service", "priority", "status", "created_at", "updated_at",
        ]
        # Clients can't set these directly. Status only changes through the /transition/ endpoint.
        read_only_fields = ["status", "created_at", "updated_at"]

    # DRF automatically calls any method named validate_<field name> to check that one field.
    # Whatever it returns becomes the field's value; raising ValidationError sends a 400 error back.
    def validate_from_org(self, org):
        # The serializer's context carries the current request, which tells us who is logged in.
        user = self.context["request"].user
        if not Membership.objects.filter(user=user, organization=org).exists():
            raise serializers.ValidationError("You can only send referrals from your own organisation.")
        return org

    # validate() runs after the single-field checks, for rules that involve more than one field.
    def validate(self, attrs):
        if attrs["from_org"] == attrs["to_org"]:
            raise serializers.ValidationError("A referral must go to a different organisation.")
        if attrs["to_org"].kind != Organization.Kind.PROVIDER:
            # A dict ties the error to the to_org field in the response.
            raise serializers.ValidationError({"to_org": "Referrals go to providers."})
        return attrs


# A plain Serializer (not tied to a model) that only checks the body of a /transition/ request.
class TransitionSerializer(serializers.Serializer):
    # ChoiceField rejects any status that isn't one of Referral.Status.
    status = serializers.ChoiceField(choices=Referral.Status.choices)
    # The note is optional and may be empty.
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class ReferralEventSerializer(serializers.ModelSerializer):
    # Show the actor's username instead of their numeric user ID.
    actor = serializers.CharField(source="actor.username", read_only=True)

    class Meta:
        model = ReferralEvent
        fields = ["id", "kind", "from_status", "to_status", "note", "actor", "created_at"]
