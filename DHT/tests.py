from django.test import TestCase

# Create your tests here.
from django.test import TestCase

from .ml_service import mesures_minute
from .models import Dht11


class MesuresMinuteTests(TestCase):
    def test_mesures_sont_regroupees_par_minute(self):
        Dht11.objects.create(temp=20, hum=40)
        Dht11.objects.create(temp=22, hum=42)
        minutes = mesures_minute()
        self.assertEqual(len(minutes), 1)
        self.assertEqual(minutes[0]["Temperature"], 21)
        self.assertEqual(minutes[0]["Humidity"], 41)
