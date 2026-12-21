from django.conf import settings

from django.utils import timezone

from .models import Incident, JournalAudit


def journaliser_audit(action, detail="", acteur=None, incident=None):
    return JournalAudit.objects.create(
        action=action,
        detail=detail,
        acteur=acteur,
        incident=incident,
    )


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
