import uuid

from django.conf import settings
from django.core.cache import cache
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RouteRequestSerializer
from .services.gazetteer import UnknownLocation, nearest, suggest
from .services.optimizer import NoFeasiblePlan
from .services.planner import plan_trip
from .services.providers import RoutingError

ERRORS = {UnknownLocation: 400, NoFeasiblePlan: 422, RoutingError: 502}


class RoutePlanView(APIView):
    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = plan_trip(**serializer.validated_data)
        except tuple(ERRORS) as exc:
            return Response({"detail": str(exc)}, status=ERRORS[type(exc)])
        plan_id = uuid.uuid4().hex
        cache.set(f"plan:{plan_id}", result)
        url = request.build_absolute_uri(reverse("route-map", args=[plan_id]))
        return Response({"map_url": url, **result})


class PlacesView(APIView):
    def get(self, request):
        return Response(suggest(request.query_params.get("q", "")[:60]))


class NearestPlaceView(APIView):
    def get(self, request):
        lat, lon = request.query_params.get("lat"), request.query_params.get("lon")
        if lat is None or lon is None:
            return Response({"detail": "lat and lon are required."}, status=400)
        try:
            point = nearest(float(lat), float(lon))
        except UnknownLocation as exc:
            return Response({"detail": str(exc)}, status=400)
        except (TypeError, ValueError):
            return Response({"detail": "lat and lon must be numbers."}, status=400)
        return Response(point)


def app(request, plan_id=None):
    """The web UI; with a plan_id it opens that saved plan."""
    plan = None
    if plan_id:
        plan = cache.get(f"plan:{plan_id}")
        if plan is None:
            raise Http404("Plan expired or unknown.")
    token = settings.MAPBOX_TOKEN
    # Only public tokens may reach the browser.
    token = token if token.startswith("pk.") else ""
    return render(request, "routing/app.html", {
        "plan": plan, "token": token, "favicon": settings.FAVICON,
    })
