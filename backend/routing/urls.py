from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health, name="health"),
    # milestone 3: path("trips/plan", ...), path("geocode", ...)
    # milestone 5: path("trips/heatmap", ...)
]
