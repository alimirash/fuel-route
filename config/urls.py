from django.urls import path

from routing.views import NearestPlaceView, PlacesView, RoutePlanView, app

urlpatterns = [
    path("", app, name="app"),
    path("api/v1/places/", PlacesView.as_view(), name="places"),
    path("api/v1/places/nearest/", NearestPlaceView.as_view(), name="places-nearest"),
    path("api/v1/route/", RoutePlanView.as_view(), name="route-plan"),
    path("api/v1/route/<str:plan_id>/map/", app, name="route-map"),
]
