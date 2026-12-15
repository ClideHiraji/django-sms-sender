import os

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Admin path comes from .env so the public repo doesn't reveal it.
    path(os.environ.get("DJANGO_ADMIN_URL", "admin/"), admin.site.urls),
    path("", include("sms_app.urls")),
]
