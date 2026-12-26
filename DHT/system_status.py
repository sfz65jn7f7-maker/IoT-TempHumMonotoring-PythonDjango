import json
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone


STATUS_FILE = Path(settings.BASE_DIR) / "mqtt_subscriber_status.json"


def ecrire_etat_mqtt(etat, detail=""):
    payload = {
        "etat": etat,
        "detail": detail,
        "updated_at": timezone.now().isoformat(),
    }
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    tmp.replace(STATUS_FILE)


def lire_etat_mqtt():
    if not STATUS_FILE.exists():
        return None
    try:
        payload = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        updated_at = timezone.datetime.fromisoformat(payload["updated_at"])
        if timezone.is_naive(updated_at):
            updated_at = timezone.make_aware(updated_at)
        payload["age"] = timezone.now() - updated_at
        payload["timestamp"] = updated_at
        return payload
    except (OSError, json.JSONDecodeError, KeyError, ValueError, TypeError):
        return None
