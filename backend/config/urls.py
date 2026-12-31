from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from .frontend import index

urlpatterns = [
    path("api/v1/", include("trips.api.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("", index),
    path("trips/<uuid:trip_id>", index),
]

if settings.DEBUG:
    urlpatterns.append(path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")))
