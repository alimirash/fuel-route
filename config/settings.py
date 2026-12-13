import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

DEBUG = os.getenv("DEBUG", "0") == "1"
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-not-for-production")
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = ["rest_framework", "routing"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
DATABASES = {}
# Send the origin to Mapbox so URL-restricted tokens work.SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                      "TIMEOUT": 3600}}
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

MAPBOX_TOKEN = os.getenv("MAPBOX_TOKEN", "")
FAVICON = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NCA2NCI+PHJlY3Qgd2lkdGg9IjY0IiBoZWlnaHQ9IjY0IiByeD0iMTUiIGZpbGw9IiMwMDY2Y2MiLz48cGF0aCBkPSJNMzIgMTFjNy41IDEwLjUgMTMgMTcgMTMgMjRhMTMgMTMgMCAwIDEtMjYgMGMwLTcgNS41LTEzLjUgMTMtMjR6IiBmaWxsPSIjZmZmIi8+PC9zdmc+"
STATION_RADIUS_MILES = float(os.getenv("STATION_RADIUS_MILES", "10"))
ROAD_FACTOR = 1.3         # straight-line -> road miles for detours
DETOUR_SPEED_MPH = 40
STOP_MINUTES = 10
