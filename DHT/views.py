from django.http import HttpResponse
from django.shortcuts import render
from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework import generics
from rest_framework.response import Response
import paho.mqtt.publish as publish

from .models import Dht11
from .serializers import DHT11serialize
from .alertes import verifier_alerte


def test(request):
    return HttpResponse("je suis lotfi")


def dashboard(request):
    return render(request, 'DHT/dashboard.html')


def temperature_page(request):
    return render(request, 'DHT/temperature.html')


def humidite_page(request):
    return render(request, 'DHT/humidite.html')


def incidents_page(request):
    return render(request, 'DHT/incidents.html')


@api_view(['GET'])
def Dlist(request):
    all_data = Dht11.objects.order_by('-date')[:50]
    data = DHT11serialize(all_data, many=True).data
    return Response({'data': data})


class Dhtviews(generics.CreateAPIView):
    queryset = Dht11.objects.all()
    serializer_class = DHT11serialize

    def perform_create(self, serializer):
        data = serializer.save()
        verifier_alerte(data.temp)


@api_view(['POST'])
def led(request):
    etat = str(request.data.get('state', '')).upper()
    if etat not in ('ON', 'OFF'):
        return Response({'error': 'state doit etre ON ou OFF'}, status=400)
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
        return Response({'error': 'Broker MQTT injoignable'}, status=503)
    return Response({'topic': settings.MQTT_TOPIC_LED, 'etat': etat})
