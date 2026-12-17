from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.response import Response

from . import services
from .models import Referral
from .serializers import ReferralEventSerializer, ReferralSerializer, TransitionSerializer


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"


class ReferralViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """List, read and create referrals. Status only changes through /transition/.

    No update or delete: a referral's history is never rewritten.
    """

    serializer_class = ReferralSerializer

    def get_queryset(self):
        # Every request starts from the visibility rule. A referral you can't see is a 404, not a 403,
        # so the API doesn't confirm that it exists.
        return Referral.objects.visible_to(self.request.user).select_related("from_org", "to_org")

    def perform_create(self, serializer):
        serializer.instance = services.create_referral(user=self.request.user, **serializer.validated_data)

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        data = TransitionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            referral = services.change_status(
                referral_id=pk,
                user=request.user,
                to_status=data.validated_data["status"],
                note=data.validated_data.get("note", ""),
            )
        except Referral.DoesNotExist:
            raise NotFound()
        except services.NotAllowed as e:
            raise PermissionDenied(str(e))
        except services.InvalidTransition as e:
            raise Conflict(str(e))
        return Response(self.get_serializer(referral).data)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        referral = self.get_object()
        events = referral.events.select_related("actor")
        return Response(ReferralEventSerializer(events, many=True).data)
