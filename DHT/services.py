from django.conf import settings

from django.utils import timezone

from .analyse import journaliser
from .models import Incident, JournalAudit

HISTORIQUE_ACTIONS = {
    "ACK": "accuse_reception",
    "MESSAGE": "message_operateur",
    "INCIDENT_OUVERT": "incident_ouvert",
    "INCIDENT_FERME": "incident_ferme",
}


def journaliser_audit(action, detail="", acteur=None, incident=None):
    evenement = JournalAudit.objects.create(
        action=action,
        detail=detail,
        acteur=acteur,
        incident=incident,
    )
    type_historique = HISTORIQUE_ACTIONS.get(action)
    if type_historique:
        qui = acteur.username if acteur is not None else "Système"
        incident_txt = f"incident #{incident.pk}" if incident is not None else ""
        texte = " — ".join(partie for partie in (qui, incident_txt, detail) if partie)
        journaliser(type_historique, texte)
    return evenement


def traiter_mesure(mesure):
    if mesure.temp is None:
        return

    temperature = mesure.temp
    incident = Incident.objects.filter(is_open=True).first()
    if temperature < settings.SEUIL_INCIDENT_MIN or temperature > settings.SEUIL_INCIDENT_MAX:
        if incident is None:
            incident = Incident.objects.create(
                counter=1,
                min_temp=temperature,
                max_temp=temperature,
            )
            journaliser_audit("INCIDENT_OUVERT", f"Température hors seuil : {temperature} °C", incident=incident)
        else:
            incident.counter += 1
            if incident.min_temp is None or temperature < incident.min_temp:
                incident.min_temp = temperature
            if temperature > incident.max_temp:
                incident.max_temp = temperature
            incident.save(update_fields=["counter", "min_temp", "max_temp"])
    elif incident is not None:
        incident.cloturer(mesure.dt)
        journaliser_audit("INCIDENT_FERME", f"Mesure normale : {temperature} °C", incident=incident)
