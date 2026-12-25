# Copyright (c) 2026 Lakshay Jain. Evaluation use only. See LICENSE.
from django.urls import path
from route import views

urlpatterns = [
    path("", views.home, name="home"),
    path("api/route", views.route_view, name="route"),
    path("api/health", views.health, name="health"),
]
