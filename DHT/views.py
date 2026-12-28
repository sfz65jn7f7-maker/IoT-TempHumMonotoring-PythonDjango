import csv
import math
import socket
from datetime import timedelta
from functools import wraps

import paho.mqtt.publish as publish
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db import transaction

from .alertes import verifier_alerte
from .analyse import (decrire_periode, etat_temperature, journaliser,
                      lire_periode, mesures_periode, regrouper)
from .models import (Action, Dht11, Incident, JournalAudit, MessageIncident,
                     Operateur, PredictionTemperature, StatutApplication)
from .serializers import DHT11serialize
from .services import journaliser_audit, traiter_mesure
from .ml_service import predire_temperature
from .system_status import lire_etat_mqtt


def _contexte():
    return {
        "seuil_min": settings.SEUIL_INCIDENT_MIN,
        "seuil_max": settings.SEUIL_INCIDENT_MAX,
    }


def operateur_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapped(request, *args, **kwargs):
        if request.user.is_staff or request.user.is_superuser:
            return HttpResponseForbidden("Les administrateurs ne peuvent pas accéder à l'application")
        if not Operateur.objects.filter(user=request.user).exists():
            return HttpResponseForbidden("Profil opérateur requis")
        return view_func(request, *args, **kwargs)
    return wrapped


def utilisateur_est_operateur(request):
    utilisateur = request.user
    if not utilisateur.is_authenticated or utilisateur.is_staff or utilisateur.is_superuser:
        return False
    return Operateur.objects.filter(user=utilisateur).exists()


def test(request):
    return HttpResponse("je suis lotfi")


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


# ---------------- Pages ----------------
@operateur_required
def dashboard(request):
    contexte = _contexte()
    contexte["profil"] = Operateur.objects.filter(user=request.user).first()
    return render(request, "DHT/dashboard.html", contexte)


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


@operateur_required
def temperature_page(request):
    journaliser("page", "Ouverture : graphique de la température")
    return render(request, "DHT/temperature.html", _contexte())


@operateur_required
def humidite_page(request):
    journaliser("page", "Ouverture : graphique de l'humidité")
    return render(request, "DHT/humidite.html", _contexte())


@operateur_required
def incidents_page(request):
    profil = Operateur.objects.filter(user=request.user).first()
    if profil is None:
        return HttpResponseForbidden("Profil requis")
    journaliser("page", "Ouverture : tableau de suivi des incidents")
    incidents = Incident.objects.order_by("-start_at")
    discussion = None
    messages_discussion = []
    discussion_id = request.GET.get("discussion")
    if discussion_id:
        discussion = Incident.objects.filter(pk=discussion_id).first()
        if discussion is not None:
            messages_discussion = discussion.messages.select_related("auteur").all()
    return render(request, "DHT/incidents.html", {
        "incidents": incidents,
        "profil": profil,
        "ouverts": incidents.filter(is_open=True).count(),
        "clotures": incidents.filter(is_open=False).count(),
        "discussion": discussion,
        "messages_discussion": messages_discussion,
        **_contexte(),
    })


@operateur_required
@require_POST
def incidents_vider(request):
    nombre = Incident.objects.count()
    Incident.objects.all().delete()
    journaliser("suppression", f"{request.user.username} : Vidage tous incidents - {nombre} élément(s)")
    return redirect("incidents")


@operateur_required
def incident_archive(request):
    journaliser("page", "Ouverture : archives des incidents")
    incidents = Incident.objects.filter(is_open=False)
    debut = request.GET.get("debut")
    fin = request.GET.get("fin")
    if debut:
        incidents = incidents.filter(start_at__date__gte=debut)
    if fin:
        incidents = incidents.filter(start_at__date__lte=fin)
    incidents = incidents.order_by("-end_at")
    return render(request, "DHT/incident_archive.html", {
        "incidents": incidents,
        "debut": debut or "",
        "fin": fin or "",
    })


@operateur_required
@require_POST
def incident_archive_vider(request):
    incidents_fermes = Incident.objects.filter(is_open=False)
    nombre = incidents_fermes.count()
    incidents_fermes.delete()
    journaliser("suppression", f"{request.user.username} : Vidage archives incidents - {nombre} élément(s)")
    return redirect("incident_archive")


@operateur_required
def incident_detail(request, pk):
    incident = get_object_or_404(Incident, pk=pk)
    return render(request, "DHT/incident_detail.html", {
        "incident": incident,
        "messages": incident.messages.select_related("auteur").all(),
    })


@operateur_required
def journal_audit(request):
    journaliser("page", "Ouverture : journal d'audit")
    return render(request, "DHT/journal_audit.html", {
        "evenements": JournalAudit.objects.select_related("acteur", "incident").all()[:500],
    })


@operateur_required
@require_POST
def journal_audit_vider(request):
    nombre = JournalAudit.objects.count()
    JournalAudit.objects.all().delete()
    journaliser("suppression", f"{request.user.username} : Vidage journal d'audit - {nombre} élément(s)")
    return redirect("journal_audit")


@operateur_required
def statut_application(request):
    if request.method == "POST":
        etat = request.POST.get("etat")
        if etat not in dict(StatutApplication.Etat.choices):
            return HttpResponseForbidden("État invalide")
        StatutApplication.objects.create(etat=etat, acteur=request.user, motif=request.POST.get("motif", "").strip())
        journaliser_audit("STATUT_APP", f"Application {etat}", acteur=request.user)
        journaliser("statut_application", f"{request.user.username} : Application {etat}")
    else:
        journaliser("page", "Ouverture : statut application")
    return render(request, "DHT/statut_application.html", {
        "statuts": StatutApplication.objects.select_related("acteur").all()[:100],
    })


@operateur_required
def etats_systeme(request):
    journaliser("page", "Ouverture : états système")

    service_actif = True
    try:
        Dht11.objects.count()
    except Exception:
        service_actif = False

    broker_actif = False
    try:
        with socket.create_connection((settings.MQTT_HOST, settings.MQTT_PORT), timeout=1):
            broker_actif = True
    except OSError:
        broker_actif = False

    mqtt_status = lire_etat_mqtt()
    subscriber_actif = (
        mqtt_status is not None
        and mqtt_status.get("etat") == "CONNECTE"
        and mqtt_status.get("age", timedelta(days=999)) < timedelta(seconds=15)
    )

    derniere = Dht11.objects.filter(temp__isnull=False).order_by("-dt").first()
    capteur_actif = False
    capteur_detail = "Aucune mesure reçue"
    if derniere is not None:
        age = timezone.now() - derniere.dt
        if age < timedelta(seconds=60):
            capteur_actif = True
            capteur_detail = "Mesure récente"
        elif age < timedelta(seconds=300):
            capteur_detail = "Mesures retardées"
        else:
            capteur_detail = "Aucune mesure récente"

    return render(request, "DHT/etats_systeme.html", {
        "service_actif": service_actif,
        "broker_actif": broker_actif,
        "subscriber_actif": subscriber_actif,
        "mqtt_status": mqtt_status,
        "capteur_actif": capteur_actif,
        "capteur_detail": capteur_detail,
        "derniere_mesure": derniere,
    })


@operateur_required
@require_POST
def statut_application_vider(request):
    nombre = StatutApplication.objects.count()
    StatutApplication.objects.all().delete()
    journaliser("suppression", f"{request.user.username} : Vidage statuts application - {nombre} élément(s)")
    return redirect("statut_application")


@operateur_required
@require_POST
def message_incident(request, pk):
    profil = Operateur.objects.filter(user=request.user).first()
    if profil is None:
        return HttpResponseForbidden("Profil requis")
    incident = get_object_or_404(Incident, pk=pk)
    texte = request.POST.get("texte", "").strip()
    if texte:
        MessageIncident.objects.create(incident=incident, auteur=request.user, texte=texte)
        journaliser_audit("MESSAGE", texte[:500], acteur=request.user, incident=incident)
    if request.POST.get("retour") == "suivi":
        return redirect(f"{reverse('incidents')}?discussion={incident.pk}")
    return redirect("incident_detail", pk=pk)


@operateur_required
@require_POST
def acquitter(request, pk):
    profil = Operateur.objects.filter(user=request.user).first()
    if profil is None:
        return HttpResponseForbidden("Profil requis")

    incident = get_object_or_404(Incident, pk=pk)
    if not incident.is_open:
        return HttpResponseForbidden("Cet incident est fermé.")
    numero = {"TECH": 1, "MANAGER": 2, "CEO": 3}[profil.role]
    ack_field = f"op{numero}_ack"
    message_field = f"op{numero}_comment"
    saved_field = f"op{numero}_saved_at"
    if getattr(incident, ack_field):
        return HttpResponseForbidden("Cet acquittement a déjà été effectué.")

    setattr(incident, ack_field, True)
    setattr(incident, message_field, request.POST.get("message", ""))
    setattr(incident, saved_field, timezone.now())
    incident.save(update_fields=[ack_field, message_field, saved_field])
    journaliser_audit("ACK", f"{ack_field} validé", acteur=request.user, incident=incident)
    return redirect("incidents")


@operateur_required
def historique_page(request):
    return render(request, "DHT/historique.html", _contexte())


# ---------------- API : mesures ----------------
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
