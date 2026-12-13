from django.apps import AppConfig
from django.conf import settings


class RoutingConfig(AppConfig):
    name = "routing"

    def ready(self):
        # Warm the in-memory datasets so the first request is as fast as the rest.
        from .services import gazetteer, stations

        if (settings.DATA_DIR / "stations.csv").exists():
            stations.load_stations()
            gazetteer.load_places()
