# views.py holds the code that runs when a request hits an API URL.
#
# We use a DRF "ViewSet": one class that handles several related URLs, such as
#   GET  /api/referrals/        list referrals
#   POST /api/referrals/        create a referral
#   GET  /api/referrals/5/      read referral 5
# The router in urls.py connects these URLs to this class.
from rest_framework import mixins, status, viewsets

# @action adds extra URLs to a ViewSet beyond the standard list, create and detail ones.
from rest_framework.decorators import action

# Raising one of these exceptions makes DRF send back the matching HTTP error.
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.response import Response

from . import services
from .models import Referral
from .serializers import ReferralEventSerializer, ReferralSerializer, TransitionSerializer


# DRF has no built-in "409 Conflict" error, so we define one.
# 409 means "your request makes sense, but not in the resource's current state".
class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"


# Each "mixin" adds one ability. We pick list, retrieve and create, and leave out update and delete.
class ReferralViewSet(
    mixins.ListModelMixin,  # GET /api/referrals/
    mixins.RetrieveModelMixin,  # GET /api/referrals/<id>/
    mixins.CreateModelMixin,  # POST /api/referrals/
    viewsets.GenericViewSet,  # the shared machinery the mixins build on
):
    """List, read and create referrals. Status only changes through /transition/.

    No update or delete: a referral's history is never rewritten.
    """

    # The serializer used for this ViewSet's input and output.
    serializer_class = ReferralSerializer

    # DRF calls get_queryset() to decide which rows a request may touch, for listing and for
    # fetching one by ID. Because we start from visible_to, nobody can reach another org's referrals.
    def get_queryset(self):
        # Every request starts from the visibility rule. A referral you can't see is a 404, not a 403,
        # so the API doesn't confirm that it exists.
        # select_related fetches the two organisations in the same SQL query, instead of one extra
        # query per referral (the "N+1 queries" problem).
        return Referral.objects.visible_to(self.request.user).select_related("from_org", "to_org")

    # DRF calls perform_create() after the input has passed validation. Normally it would call
    # serializer.save(); we call our service instead so the "created" event is written too.
    def perform_create(self, serializer):
        # Setting serializer.instance tells DRF which object to send back in the response.
        serializer.instance = services.create_referral(user=self.request.user, **serializer.validated_data)

    # detail=True adds the URL under one referral: POST /api/referrals/<id>/transition/
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        # pk ("primary key") is the referral ID taken from the URL.
        data = TransitionSerializer(data=request.data)
        # Check the request body. If it's invalid, DRF sends a 400 error with the details.
        data.is_valid(raise_exception=True)
        # Turn each error from the service into the right HTTP response:
        #   not visible or doesn't exist -> 404 Not Found
        #   wrong side of the referral   -> 403 Forbidden
        #   move not allowed from here   -> 409 Conflict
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
        # Send back the updated referral as JSON.
        return Response(self.get_serializer(referral).data)

    # GET /api/referrals/<id>/events/ returns the referral's timeline.
    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        # get_object() looks the referral up through get_queryset(), so the visibility rule applies
        # and an invisible referral gives a 404.
        referral = self.get_object()
        # select_related("actor") loads each event's user in the same query.
        events = referral.events.select_related("actor")
        # many=True because we're serializing a list of events, not a single one.
        return Response(ReferralEventSerializer(events, many=True).data)
