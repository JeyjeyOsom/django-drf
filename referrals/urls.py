# urls.py maps URL paths to views for this app.
#
# A DRF router writes the URL patterns for a ViewSet for us. Registering
# ReferralViewSet under "referrals" creates:
#   /referrals/                    list and create
#   /referrals/<id>/               read one referral
#   /referrals/<id>/transition/    the extra @action for status changes
#   /referrals/<id>/events/        the extra @action for the timeline
# config/urls.py puts all of these under /api/.
from rest_framework.routers import DefaultRouter

from .views import ReferralViewSet

# DefaultRouter also adds a browsable index page at /api/ that links to each endpoint.
router = DefaultRouter()
# basename is the prefix for the URL names Django uses internally, e.g. "referral-list".
router.register("referrals", ReferralViewSet, basename="referral")

# Django looks for a variable called urlpatterns in every urls.py.
urlpatterns = router.urls
