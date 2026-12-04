from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health, name="health"),
    path("geocode", views.geocode, name="geocode"),
    path("trips/plan", views.plan, name="plan"),
    path("trips/heatmap", views.heatmap, name="heatmap"),
]
