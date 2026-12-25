# Copyright (c) 2026 Lakshay Jain. Evaluation use only. See LICENSE.
"""Settings for the fuel-route API. Deliberately minimal: no database models are
needed, so this runs with sqlite only for Django's internals."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = "dev-only-not-secret-evaluation-build"
DEBUG = True
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "route",
]
MIDDLEWARE = ["django.middleware.common.CommonMiddleware"]
ROOT_URLCONF = "fuelroute.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "route" / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": []},
}]
WSGI_APPLICATION = "fuelroute.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True

REST_FRAMEWORK = {"DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]}

# --- Domain configuration --------------------------------------------------
FUEL_CSV = BASE_DIR / "data" / "fuel-prices-for-be-assessment.csv"
GAZ_FILES = [
    BASE_DIR / "data" / "gaz" / "2024_Gaz_place_national.txt",
    BASE_DIR / "data" / "gaz" / "2024_Gaz_cousubs_national.txt",
]
VEHICLE_RANGE_MILES = 500.0      # maximum distance on a full tank
VEHICLE_MPG = 10.0               # miles per gallon
ROUTE_CORRIDOR_MILES = 5.0       # a station must be within this of the route
OSRM_BASE_URL = "https://router.project-osrm.org"
