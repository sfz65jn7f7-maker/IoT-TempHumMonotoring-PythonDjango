from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("temperature/", views.temperature_page, name="temperature"),
    path("humidite/", views.humidite_page, name="humidite"),
    path("incidents/", views.incidents_page, name="incidents"),
    path("historique/", views.historique_page, name="historique"),
    path("test/", views.test, name="test"),
    path("api/get/", views.Dlist, name="Dlist"),
    path("api/post/", views.Dhtviews.as_view(), name="Dhtviews"),
    path("api/led/", views.led, name="led"),
    path("api/resume/", views.resume, name="resume"),
    path("api/mesures/", views.api_mesures, name="api_mesures"),
    path("api/incidents/", views.api_incidents, name="api_incidents"),
    path("api/export/", views.export_csv, name="export_csv"),
    path("api/journal/", views.journal, name="journal"),
    path("api/historique/", views.historique_liste, name="historique_liste"),
    path("api/historique/vider/", views.historique_vider, name="historique_vider"),
]
