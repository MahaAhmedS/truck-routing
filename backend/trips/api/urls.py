from django.urls import path

from .views import AnalysisView, DeparturesView, HealthView, HeatmapView, PlacesView, TripsView

urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("places", PlacesView.as_view(), name="places"),
    path("trips", TripsView.as_view(), name="trips"),
    path("trips/<uuid:trip_id>/analysis", AnalysisView.as_view(), name="analysis"),
    path("trips/<uuid:trip_id>/departures", DeparturesView.as_view(), name="departures"),
    path("trips/<uuid:trip_id>/heatmap", HeatmapView.as_view(), name="heatmap"),
]
