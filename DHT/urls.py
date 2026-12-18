from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("latest/", views.latest_json, name="latest_json"),
    path("temperature/", views.temperature_page, name="temperature"),
    path("humidite/", views.humidite_page, name="humidite"),
    path("incidents/", views.incidents_page, name="incidents"),
    path("incidents/<int:pk>/ack/", views.acquitter, name="ack"),
    path("incident/archive/", views.incident_archive, name="incident_archive"),
    path("incident/<int:pk>/", views.incident_detail, name="incident_detail"),
    path("incident/status/", views.IncidentStatus.as_view(), name="incident_status"),
    path("incident/update/", views.IncidentUpdateOperator.as_view(), name="incident_update"),
    path("historique/", views.historique_page, name="historique"),
    path("test/", views.test, name="test"),
    path("api/", views.DListPublic, name="json"),
    path("api/get/", views.Dlist, name="Dlist"),
    path("api/post", views.Dhtviews.as_view(), name="Dhtviews_no_slash"),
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
