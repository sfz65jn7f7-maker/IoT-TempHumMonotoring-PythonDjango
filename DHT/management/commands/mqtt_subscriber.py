import json
import threading

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.management.base import BaseCommand

from DHT.models import Dht11
from DHT.alertes import verifier_alerte
from DHT.services import traiter_mesure
from DHT.system_status import ecrire_etat_mqtt

import requests
from DHT.capteur_api import lire_token


arreter_heartbeat = threading.Event()


def heartbeat():
    while not arreter_heartbeat.wait(5):
        ecrire_etat_mqtt("CONNECTE", "Subscriber MQTT actif")


def envoyer_au_site(site, temp, hum):
    try:
        reponse = requests.post(
            f"{site.rstrip('/')}/api/capteur/",
            json={"temperature": temp, "humidity": hum},
            headers={"X-Capteur-Token": lire_token()},
            timeout=10,
        )
        reponse.raise_for_status()
        print("Mesure envoyee au site", flush=True)
    except requests.RequestException as exc:
        print("Envoi au site impossible :", exc, flush=True)

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        ecrire_etat_mqtt("ERREUR", "Connexion MQTT refusée")
        print("Erreur de connexion MQTT :", reason_code, flush=True)
    else:
        client.subscribe(settings.MQTT_TOPIC_DHT, qos=1)
        ecrire_etat_mqtt("CONNECTE", "Subscriber MQTT connecté et abonné")
        print("MQTT connecte, abonne a", settings.MQTT_TOPIC_DHT, flush=True)


def on_disconnect(client, userdata, flags, reason_code, properties):
    ecrire_etat_mqtt("DECONNECTE", "Subscriber MQTT déconnecté")


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode())
        temp = float(data.get("temperature", data.get("temp")))
        hum = float(data.get("humidity", data.get("hum")))
    except Exception as exc:
        print("Message ignore :", msg.payload, repr(exc), flush=True)
        return

    mesure = Dht11.objects.create(temp=temp, hum=hum)
    traiter_mesure(mesure)
    print(f"[{msg.topic}] temp={temp} hum={hum} -> enregistre", flush=True)
    if userdata["site"]:
        envoyer_au_site(userdata["site"], temp, hum)
    verifier_alerte(temp)


class Command(BaseCommand):
    help = "Abonne MQTT : enregistre les mesures DHT11 recues"
    def add_arguments(self, parser):
        parser.add_argument("--site", help="URL du site en ligne")
    def handle(self, *args, **options):
        arreter_heartbeat.clear()
        heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)

        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="django-dht",
            userdata={"site": options["site"]},
        )        
        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message

        try:
            client.connect(settings.MQTT_HOST, settings.MQTT_PORT, 60)
        except OSError as exc:
            ecrire_etat_mqtt("ERREUR", str(exc))
            print("Impossible de joindre Mosquitto :", exc, flush=True)
            print("Verifiez que le service mosquitto est demarre.", flush=True)
            return

        try:
            heartbeat_thread.start()
            client.loop_forever()
        except KeyboardInterrupt:
            print("Arret de l'abonne MQTT", flush=True)
        finally:
            arreter_heartbeat.set()
            ecrire_etat_mqtt("ARRETE", "Subscriber MQTT arrêté")
            client.disconnect()
