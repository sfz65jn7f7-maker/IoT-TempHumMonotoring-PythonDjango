from datetime import timedelta

import joblib
from django.conf import settings
from django.utils import timezone

from .models import Dht11


FEATURES = ["Temperature", "Humidity", "Temp_5min", "Temp_10min", "Temp_15min"]


def charger_modele():
    chemin = settings.ML_MODELE_PREDICT_TEMPERATURE
    if not chemin.exists():
        return None, "Modèle indisponible"
    try:
        artefact = joblib.load(chemin)
        if isinstance(artefact, dict):
            return artefact, None
        return {"model": artefact, "features": FEATURES}, None
    except Exception as exc:
        return None, f"Modèle illisible : {exc}"


def mesures_minute():
    mesures = Dht11.objects.filter(temp__isnull=False, hum__isnull=False).order_by("dt")
    if not mesures.exists():
        return []

    groupes = {}
    for mesure in mesures:
        minute = mesure.dt.replace(second=0, microsecond=0)
        valeur = groupes.setdefault(minute, [0, 0.0, 0.0])
        valeur[0] += 1
        valeur[1] += mesure.temp
        valeur[2] += mesure.hum

    return [
        {
            "dt": minute,
            "Temperature": somme_temp / nombre,
            "Humidity": somme_hum / nombre,
        }
        for minute, (nombre, somme_temp, somme_hum) in sorted(groupes.items())
    ]


def predire_temperature():
    artefact, erreur = charger_modele()
    if erreur:
        return {"disponible": False, "erreur": erreur}

    minutes = mesures_minute()
    if len(minutes) < 16:
        return {"disponible": False, "erreur": "Historique insuffisant"}

    derniere = minutes[-1]["dt"]
    attendu = {derniere - timedelta(minutes=offset): offset for offset in (0, 5, 10, 15)}
    par_date = {ligne["dt"]: ligne for ligne in minutes}
    if any(moment not in par_date for moment in attendu):
        return {"disponible": False, "erreur": "Historique insuffisant"}

    ligne = par_date[derniere]
    valeurs = {
        "Temperature": ligne["Temperature"],
        "Humidity": ligne["Humidity"],
        "Temp_5min": par_date[derniere - timedelta(minutes=5)]["Temperature"],
        "Temp_10min": par_date[derniere - timedelta(minutes=10)]["Temperature"],
        "Temp_15min": par_date[derniere - timedelta(minutes=15)]["Temperature"],
    }
    features = artefact.get("features", FEATURES)
    model = artefact["model"]
    import numpy as np

    prediction = float(model.predict(np.array([[valeurs[nom] for nom in features]], dtype=float))[0])
    normal = settings.SEUIL_INCIDENT_MIN <= prediction <= settings.SEUIL_INCIDENT_MAX
    return {
        "disponible": True,
        "temperature_actuelle": float(ligne["Temperature"]),
        "humidity_actuelle": float(ligne["Humidity"]),
        "temperature_prevue": prediction,
        "horizon_minutes": settings.ML_HORIZON_MINUTES,
        "calcule_a": timezone.now(),
        "modele": settings.ML_MODELE_PREDICT_TEMPERATURE.name,
        "alerte_preventive": not normal,
    }
