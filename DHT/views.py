import csv
import math

import paho.mqtt.publish as publish
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from rest_framework import generics
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .alertes import verifier_alerte
from .analyse import (analyser, decrire_periode, etat_temperature, journaliser,
                      lire_periode, mesures_periode, regrouper)
from .models import Action, Dht11
from .serializers import DHT11serialize


def _contexte():
    return {
        "seuil_min": settings.SEUIL_INCIDENT_MIN,
        "seuil_max": settings.SEUIL_INCIDENT_MAX,
    }


def test(request):
    return HttpResponse("je suis lotfi")


# ---------------- Pages ----------------
def dashboard(request):
    return render(request, "DHT/dashboard.html", _contexte())


def temperature_page(request):
    journaliser("page", "Ouverture : graphique de la température")
    return render(request, "DHT/temperature.html", _contexte())


def humidite_page(request):
    journaliser("page", "Ouverture : graphique de l'humidité")
    return render(request, "DHT/humidite.html", _contexte())


def incidents_page(request):
    journaliser("page", "Ouverture : tableau de suivi des incidents")
    return render(request, "DHT/incidents.html", _contexte())


def historique_page(request):
    return render(request, "DHT/historique.html", _contexte())


# ---------------- API : mesures ----------------
@api_view(["GET"])
def Dlist(request):
    all_data = Dht11.objects.order_by("-date")[: settings.NB_MESURES_LIVE]
    data = DHT11serialize(all_data, many=True).data
    return Response({"data": data})


class Dhtviews(generics.CreateAPIView):
    queryset = Dht11.objects.all()
    serializer_class = DHT11serialize

    def perform_create(self, serializer):
        data = serializer.save()
        if self.request.headers.get("X-Source") == "formulaire":
            journaliser("mesure", f"Mesure envoyée manuellement : {data.temp} °C, {data.hum} %")
        verifier_alerte(data.temp)


@api_view(["GET"])
def resume(request):
    mesures = mesures_periode(None, None)
    if not mesures:
        return Response({"vide": True})
    _, nb_incidents = analyser(mesures)
    date, temp, hum = mesures[-1]
    return Response({
        "vide": False, "date": date.isoformat(), "temp": temp, "hum": hum,
        "etat": etat_temperature(temp), "nb_incidents": nb_incidents,
    })


@api_view(["GET"])
def api_mesures(request):
    debut, fin, erreur = lire_periode(request)
    if erreur:
        return Response({"error": erreur}, status=400)
    brutes = mesures_periode(debut, fin)
    if not brutes:
        return Response({"vide": True, "filtre": debut is not None, "total": 0, "points": []})
    points, pas = regrouper(brutes)
    date, temp, hum = brutes[-1]
    return Response({
        "vide": False, "filtre": debut is not None, "total": len(brutes), "pas": pas,
        "points": [{"date": d.isoformat(), "temp": t, "hum": h} for d, t, h in points],
        "derniere": {"date": date.isoformat(), "temp": temp, "hum": hum, "etat": etat_temperature(temp)},
    })


@api_view(["GET"])
def api_incidents(request):
    debut, fin, erreur = lire_periode(request)
    if erreur:
        return Response({"error": erreur}, status=400)
    lignes, nb_incidents = analyser(mesures_periode(debut, fin))
    lignes.reverse()                      # plus récent en premier (supprimer cette ligne pour l'ordre chronologique)
    taille = settings.TAILLE_PAGE_INCIDENTS
    nb_pages = max(1, math.ceil(len(lignes) / taille))
    try:
        page = int(request.GET.get("page", 1))
    except ValueError:
        page = 1
    page = min(max(page, 1), nb_pages)
    debut_page = (page - 1) * taille
    return Response({
        "vide": not lignes, "filtre": debut is not None, "total": len(lignes),
        "nb_incidents": nb_incidents, "page": page, "nb_pages": nb_pages,
        "lignes": lignes[debut_page: debut_page + taille],
    })


def export_csv(request):
    noms = {"temperature": "temperature.csv", "humidite": "humidite.csv", "incidents": "suivi_incidents.csv"}
    type_export = request.GET.get("type")
    if type_export not in noms:
        return JsonResponse({"error": "Type d'export inconnu."}, status=400)
    debut, fin, erreur = lire_periode(request)
    if erreur:
        return JsonResponse({"error": erreur}, status=400)

    mesures = mesures_periode(debut, fin)
    local = lambda d: timezone.localtime(d).strftime("%Y-%m-%d %H:%M:%S")
    nombre = lambda v: str(v).replace(".", ",")

    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    reponse["Content-Disposition"] = f'attachment; filename="{noms[type_export]}"'
    reponse.write("\ufeff")
    ecrivain = csv.writer(reponse, delimiter=";")
    if type_export == "temperature":
        ecrivain.writerow(["Date et heure", "Température (°C)"])
        for date, temp, _hum in mesures:
            ecrivain.writerow([local(date), nombre(temp)])
    elif type_export == "humidite":
        ecrivain.writerow(["Date et heure", "Humidité (%)"])
        for date, _temp, hum in mesures:
            ecrivain.writerow([local(date), nombre(hum)])
    else:
        ecrivain.writerow(["Temps", "Température (°C)", "État", "Incident", "Compteur", "Op1", "Op2", "Op3"])
        lignes, _ = analyser(mesures)
        for l, (date, _t, _h) in zip(lignes, mesures):
            ecrivain.writerow([local(date), nombre(l["temp"]), l["etat"], l["incident"],
                               l["compteur"], l["op1"], l["op2"], l["op3"]])
    journaliser("csv", f"Téléchargement CSV : {noms[type_export]} ({decrire_periode(debut, fin)})")
    return reponse


# ---------------- API : LED et historique ----------------
@api_view(["POST"])
def led(request):
    etat = str(request.data.get("state", "")).upper()
    if etat not in ("ON", "OFF"):
        return Response({"error": "state doit etre ON ou OFF"}, status=400)
    try:
        publish.single(
            settings.MQTT_TOPIC_LED,
            payload=etat,
            hostname=settings.MQTT_HOST,
            port=settings.MQTT_PORT,
            qos=1,
            retain=True,
        )
    except Exception:
        return Response({"error": "Broker MQTT injoignable"}, status=503)
    journaliser("led", f"LED {etat}")
    return Response({"topic": settings.MQTT_TOPIC_LED, "etat": etat})


@api_view(["POST"])
def journal(request):
    if request.data.get("type") != "filtre":
        return Response({"error": "type non autorisé"}, status=400)
    journaliser("filtre", f"Filtre appliqué : {request.data.get('detail', '')}")
    return Response({"ok": True})


@api_view(["GET"])
def historique_liste(request):
    actions = Action.objects.order_by("-date", "-id")[:500]
    return Response({
        "total": Action.objects.count(),
        "actions": [{"date": a.date.isoformat(), "type": a.type, "detail": a.detail} for a in actions],
    })


@api_view(["POST"])
def historique_vider(request):
    Action.objects.all().delete()
    return Response({"ok": True})
