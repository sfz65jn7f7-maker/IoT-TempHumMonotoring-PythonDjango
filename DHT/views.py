import socket
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .analyse import journaliser
from .models import (Dht11, Incident, JournalAudit, MessageIncident,
                     Operateur, StatutApplication)
from .services import journaliser_audit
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


# ---------------- Pages ----------------
@operateur_required
def dashboard(request):
    contexte = _contexte()
    contexte["profil"] = Operateur.objects.filter(user=request.user).first()
    return render(request, "DHT/dashboard.html", contexte)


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
