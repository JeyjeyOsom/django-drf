# apps.py tells Django about this app. Django creates this file for you with `startapp`.
from django.apps import AppConfig


class ReferralsConfig(AppConfig):
    # Must match the app's folder name and its entry in INSTALLED_APPS in config/settings.py.
    name = "referrals"
