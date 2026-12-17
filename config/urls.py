# The project's top-level URL map. Django checks each request's path against this list, in order.
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Django's built-in admin site, for staff to browse and edit data: /admin/
    path("admin/", admin.site.urls),
    # include(...) hands every path starting with api/ to referrals/urls.py.
    path("api/", include("referrals.urls")),
    # Log-in and log-out pages for DRF's browsable API (the web pages you see at /api/ in a browser).
    path("api-auth/", include("rest_framework.urls")),
]
