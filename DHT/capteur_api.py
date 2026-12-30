import hmac
import json
import math
from pathlib import Path

from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Dht11
from .services import traiter_mesure

FICHIER_TOKEN = Path.home() / ".capteur_token"


def lire_token():
    try:
        return FICHIER_TOKEN.read_text().strip()
    except OSError:
        return ""


@csrf_exempt
@require_POST
def recevoir_mesure(request):
    token = lire_token()
    recu = request.headers.get("X-Capteur-Token", "")
    if not token or not hmac.compare_digest(recu.encode(), token.encode()):
        return JsonResponse({"error": "token invalide"}, status=403)

    try:
        data = json.loads(request.body)
        temp = float(data["temperature"])
        hum = float(data["humidity"])
        if not (math.isfinite(temp) and math.isfinite(hum)):
            raise ValueError
    except (ValueError, TypeError, KeyError):
        return JsonResponse({"error": "mesure invalide"}, status=400)

    with transaction.atomic():
        mesure = Dht11.objects.create(temp=temp, hum=hum)
        traiter_mesure(mesure)
    return JsonResponse({"ok": True}, status=201)