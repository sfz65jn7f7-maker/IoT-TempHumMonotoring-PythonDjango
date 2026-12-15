import math
from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import Action, Dht11


def journaliser(type_action, detail=""):
    Action.objects.create(type=type_action, detail=detail[:255])


def etat_temperature(temp):
    if temp > settings.SEUIL_INCIDENT_MAX:
        return "Trop chaud"
    if temp < settings.SEUIL_INCIDENT_MIN:
        return "Trop froid"
    return "Normal"


def _lire_date(texte):
    try:
        date = parse_datetime(texte or "")
    except ValueError:
        return None
    if date is not None and timezone.is_naive(date):
        date = timezone.make_aware(date)
    return date


def lire_periode(request):
    """Retourne (debut, fin, erreur). Sans paramètres : (None, None, None) = temps réel."""
    if not request.GET.get("debut") and not request.GET.get("fin"):
        return None, None, None
    debut = _lire_date(request.GET.get("debut"))
    fin = _lire_date(request.GET.get("fin"))
    if debut is None or fin is None:
        return None, None, "Dates invalides."
    maintenant = timezone.now()
    if debut > maintenant or fin > maintenant + timedelta(seconds=60):
        return None, None, "Les dates futures sont refusées."
    if debut > fin:
        return None, None, "La date de début doit précéder la date de fin."
    return debut, fin, None


def decrire_periode(debut, fin):
    if debut is None:
        return "temps réel"
    f = lambda d: timezone.localtime(d).strftime("%d/%m/%Y %H:%M")
    return f"du {f(debut)} au {f(fin)}"


def mesures_periode(debut, fin):
    """Mesures en ordre chronologique : liste de (date, temp, hum)."""
    base = Dht11.objects.values_list("date", "temp", "hum")
    if debut is None:
        mesures = list(base.order_by("-date", "-id")[: settings.NB_MESURES_LIVE])
        mesures.reverse()
        return mesures
    return list(base.filter(date__gte=debut, date__lte=fin).order_by("date", "id"))


def regrouper(mesures):
    """Au-delà de MAX_POINTS_GRAPHIQUE, moyenne par tranche de temps.
    Retourne (points, pas_en_secondes) ; pas = 0 si aucun regroupement."""
    maximum = settings.MAX_POINTS_GRAPHIQUE
    if len(mesures) <= maximum:
        return mesures, 0
    t0 = mesures[0][0].timestamp()
    t1 = mesures[-1][0].timestamp()
    pas = max(1, math.ceil((t1 - t0) / maximum))
    tranches = {}
    for date, temp, hum in mesures:
        cle = int((date.timestamp() - t0) // pas)
        n, st, sh = tranches.get(cle, (0, 0.0, 0.0))
        tranches[cle] = (n + 1, st + temp, sh + hum)
    points = []
    for cle in sorted(tranches):
        n, st, sh = tranches[cle]
        moment = datetime.fromtimestamp(t0 + cle * pas, tz=dt_timezone.utc)
        points.append((moment, round(st / n, 1), round(sh / n, 1)))
    return points, pas


def analyser(mesures):
    """mesures : liste chronologique de (date, temp, hum).
    Retourne (lignes chronologiques, nombre d'incidents)."""
    n1, n2, n3 = settings.INCIDENT_NIVEAUX
    compteur = 0
    nb_incidents = 0
    lignes = []
    for date, temp, _hum in mesures:
        etat = etat_temperature(temp)
        incident = 0 if etat == "Normal" else 1
        compteur = compteur + 1 if incident else 0
        if compteur == 1:
            nb_incidents += 1
        lignes.append({
            "date": date.isoformat(), "temp": temp, "etat": etat,
            "incident": incident, "compteur": compteur,
            "op1": int(compteur >= n1), "op2": int(compteur >= n2), "op3": int(compteur >= n3),
        })
    return lignes, nb_incidents
