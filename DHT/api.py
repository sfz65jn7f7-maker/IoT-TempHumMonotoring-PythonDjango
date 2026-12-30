import csv
import math
from datetime import timedelta

import paho.mqtt.publish as publish
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .alertes import verifier_alerte
from .analyse import (decrire_periode, etat_temperature, journaliser,
                      lire_periode, mesures_periode, regrouper)
from .ml_service import predire_temperature
from .models import Action, Dht11, Incident, PredictionTemperature
from .serializers import DHT11serialize
from .services import traiter_mesure
from .views import operateur_required, utilisateur_est_operateur


@operateur_required
def latest_json(request):
    last = Dht11.objects.order_by("-dt").first()
    if not last:
        return JsonResponse({"detail": "no data"}, status=404)
    return JsonResponse({
        "temperature": last.temp,
        "humidity": last.hum,
        "timestamp": last.dt.isoformat(),
    })


@operateur_required
@require_POST
def mesures_vider(request):
    nombre = Dht11.objects.count()
    Dht11.objects.all().delete()
    journaliser("suppression", f"{request.user.username} : Vidage mesures - {nombre} ligne(s)")
    return JsonResponse({"ok": True, "nombre": nombre})


@operateur_required
@api_view(["GET"])
def mesures_count(request):
    return Response({"count": Dht11.objects.count()})


@operateur_required
@api_view(["GET"])
def prediction_temperature(request):
    resultat = predire_temperature()
    if resultat.get("disponible"):
        derniere = Dht11.objects.filter(temp__isnull=False).order_by("-dt").first()
        recente = PredictionTemperature.objects.filter(
            calcul_a__gte=timezone.now() - timedelta(minutes=1)
        ).exists()
        if not recente:
            PredictionTemperature.objects.create(
                mesure=derniere,
                temperature_actuelle=resultat["temperature_actuelle"],
                humidity_actuelle=resultat["humidity_actuelle"],
                temperature_prevue=resultat["temperature_prevue"],
                horizon_minutes=resultat["horizon_minutes"],
                modele=resultat["modele"],
                calcul_a=resultat["calcule_a"],
            )
    return Response(resultat)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def Dlist(request):
    all_data = Dht11.objects.order_by("-dt")[: settings.NB_MESURES_LIVE]
    data = DHT11serialize(all_data, many=True).data
    return Response({"data": data})


@api_view(["GET"])
def DListPublic(request):
    all_data = Dht11.objects.order_by("-dt")[: settings.NB_MESURES_LIVE]
    data = DHT11serialize(all_data, many=True).data
    return Response({"data": data})


class Dhtviews(generics.CreateAPIView):
    queryset = Dht11.objects.all()
    serializer_class = DHT11serialize

    @transaction.atomic
    def perform_create(self, serializer):
        data = serializer.save()
        if self.request.headers.get("X-Source") == "formulaire":
            journaliser("mesure", f"Mesure envoyée manuellement : {data.temp} °C, {data.hum} %")
        if data.temp is not None:
            verifier_alerte(data.temp)
        traiter_mesure(data)


class IncidentStatus(APIView):
    def get(self, request):
        if not utilisateur_est_operateur(request):
            return Response({"error": "Accès réservé aux opérateurs"}, status=403)
        incident = Incident.objects.filter(is_open=True).order_by("-start_at").first()
        if not incident:
            return Response({"is_open": False, "counter": 0})
        return Response({
            "id": incident.id,
            "start_at": incident.start_at,
            "end_at": incident.end_at,
            "is_open": incident.is_open,
            "counter": incident.counter,
            "max_temp": incident.max_temp,
            "op1_ack": incident.op1_ack,
            "op2_ack": incident.op2_ack,
            "op3_ack": incident.op3_ack,
            "op1_comment": incident.op1_comment,
            "op2_comment": incident.op2_comment,
            "op3_comment": incident.op3_comment,
        })


class IncidentUpdateOperator(APIView):
    def post(self, request):
        if not utilisateur_est_operateur(request):
            return Response({"error": "Accès réservé aux opérateurs"}, status=403)
        incident = Incident.objects.filter(is_open=True).order_by("-start_at").first()
        if not incident:
            return Response({"error": "no open incident"}, status=400)
        try:
            op = int(request.data.get("op", 1))
        except (TypeError, ValueError):
            return Response({"error": "invalid operator"}, status=400)
        if op not in (1, 2, 3):
            return Response({"error": "invalid operator"}, status=400)
        ack = bool(request.data.get("ack", False))
        comment = request.data.get("comment", "")
        setattr(incident, f"op{op}_ack", ack)
        setattr(incident, f"op{op}_comment", comment)
        setattr(incident, f"op{op}_saved_at", timezone.now())
        incident.save(update_fields=[f"op{op}_ack", f"op{op}_comment", f"op{op}_saved_at"])
        return Response({"id": incident.id, "is_open": incident.is_open, "counter": incident.counter,
                         "op": op, "ack": ack, "comment": comment})


@api_view(["GET"])
def resume(request):
    mesures = mesures_periode(None, None)
    if not mesures:
        return Response({"vide": True})
    date, temp, hum = mesures[-1]
    return Response({
        "vide": False, "date": date.isoformat(), "temp": temp, "hum": hum,
        "etat": etat_temperature(temp), "nb_incidents": Incident.objects.count(),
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
        "points": [{"dt": d.isoformat(), "temp": t, "hum": h} for d, t, h in points],
        "derniere": {"dt": date.isoformat(), "temp": temp, "hum": hum, "etat": etat_temperature(temp)},
    })


@api_view(["GET"])
def api_incidents(request):
    debut, fin, erreur = lire_periode(request)
    if erreur:
        return Response({"error": erreur}, status=400)
    incidents = Incident.objects.all()
    if debut is not None:
        incidents = incidents.filter(start_at__gte=debut, start_at__lte=fin)
    incidents = incidents.order_by("-start_at")
    lignes = [{
        "id": incident.id,
        "start_at": incident.start_at.isoformat(),
        "end_at": incident.end_at.isoformat() if incident.end_at else None,
        "is_open": incident.is_open,
        "counter": incident.counter,
        "max_temp": incident.max_temp,
        "op1_ack": incident.op1_ack,
        "op2_ack": incident.op2_ack,
        "op3_ack": incident.op3_ack,
        "op1_comment": incident.op1_comment,
        "op2_comment": incident.op2_comment,
        "op3_comment": incident.op3_comment,
    } for incident in incidents]
    nb_incidents = len(lignes)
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
        ecrivain.writerow(["ID", "Début", "Fin", "État", "Compteur", "Température max",
                           "Op1 ACK", "Op2 ACK", "Op3 ACK", "Op1 commentaire", "Op2 commentaire", "Op3 commentaire"])
        incidents = Incident.objects.all()
        if debut is not None:
            incidents = incidents.filter(start_at__gte=debut, start_at__lte=fin)
        for incident in incidents.order_by("-start_at"):
            ecrivain.writerow([
                incident.id,
                local(incident.start_at),
                local(incident.end_at) if incident.end_at else "",
                "Ouvert" if incident.is_open else "Fermé",
                incident.counter,
                nombre(incident.max_temp),
                incident.op1_ack, incident.op2_ack, incident.op3_ack,
                incident.op1_comment, incident.op2_comment, incident.op3_comment,
            ])
    journaliser("csv", f"Téléchargement CSV : {noms[type_export]} ({decrire_periode(debut, fin)})")
    return reponse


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
