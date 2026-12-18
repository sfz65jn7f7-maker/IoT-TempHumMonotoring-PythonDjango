from django.conf import settings

from .models import Incident


def traiter_mesure(mesure):
    if mesure.temp is None:
        return

    temperature = mesure.temp
    incident = Incident.objects.filter(is_open=True).first()
    if temperature < settings.SEUIL_INCIDENT_MIN or temperature > settings.SEUIL_INCIDENT_MAX:
        if incident is None:
            Incident.objects.create(counter=1, max_temp=temperature)
        else:
            incident.counter += 1
            if temperature > incident.max_temp:
                incident.max_temp = temperature
            incident.save(update_fields=["counter", "max_temp"])
    elif incident is not None:
        incident.cloturer(mesure.dt)
