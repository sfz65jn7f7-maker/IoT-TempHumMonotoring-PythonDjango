from django.contrib.auth.models import User
from django.test import TestCase

from .ml_service import mesures_minute
from .models import Action, Dht11, Incident, JournalAudit, MessageIncident, Operateur
from .services import traiter_mesure


class MesuresMinuteTests(TestCase):
    def test_mesures_sont_regroupees_par_minute(self):
        Dht11.objects.create(temp=20, hum=40)
        Dht11.objects.create(temp=22, hum=42)
        minutes = mesures_minute()
        self.assertEqual(len(minutes), 1)
        self.assertEqual(minutes[0]["Temperature"], 21)
        self.assertEqual(minutes[0]["Humidity"], 41)


class DiscussionSuiviTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("tech", password="secret-test")
        Operateur.objects.create(user=self.user, role=Operateur.Role.TECH, telephone="0600000000")
        self.incident = Incident.objects.create(max_temp=30, is_open=False)
        self.client.force_login(self.user)

    def test_colonne_discussion_ouvre_le_cadre(self):
        page = self.client.get("/incidents/")
        self.assertContains(page, "Discussion")
        self.assertContains(page, f"/incidents/?discussion={self.incident.pk}")
        cadre = self.client.get(f"/incidents/?discussion={self.incident.pk}")
        self.assertContains(cadre, f"Discussion opérateurs — incident #{self.incident.pk}")
        self.assertContains(cadre, "Aucun message.")
        self.assertNotContains(cadre, "Temp max")

    def test_message_depuis_le_suivi_est_journalise(self):
        reponse = self.client.post(
            f"/incident/{self.incident.pk}/message/",
            {"texte": "Vérification chaîne du froid", "retour": "suivi"},
        )
        self.assertRedirects(reponse, f"/incidents/?discussion={self.incident.pk}")
        self.assertTrue(MessageIncident.objects.filter(incident=self.incident, texte="Vérification chaîne du froid").exists())
        self.assertTrue(JournalAudit.objects.filter(action="MESSAGE", incident=self.incident, detail="Vérification chaîne du froid").exists())
        self.assertTrue(Action.objects.filter(
            type="message_operateur",
            detail=f"tech — incident #{self.incident.pk} — Vérification chaîne du froid",
        ).exists())
        cadre = self.client.get(f"/incidents/?discussion={self.incident.pk}")
        self.assertContains(cadre, "Vérification chaîne du froid")


class HistoriqueIncidentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("tech", password="secret-test")
        Operateur.objects.create(user=self.user, role=Operateur.Role.TECH, telephone="0600000000")
        self.client.force_login(self.user)

    def test_acquittement_apparait_dans_l_historique(self):
        incident = Incident.objects.create(max_temp=30, is_open=True)
        reponse = self.client.post(f"/incidents/{incident.pk}/ack/", {"message": "vu"})
        self.assertRedirects(reponse, "/incidents/")
        self.assertTrue(Action.objects.filter(
            type="accuse_reception",
            detail=f"tech — incident #{incident.pk} — op1_ack validé",
        ).exists())

    def test_ouverture_et_fermeture_apparaissent_dans_l_historique(self):
        chaude = Dht11.objects.create(temp=30, hum=40)
        traiter_mesure(chaude)
        incident = Incident.objects.get(is_open=True)
        self.assertTrue(Action.objects.filter(
            type="incident_ouvert",
            detail=f"Système — incident #{incident.pk} — Température hors seuil : 30 °C",
        ).exists())
        traiter_mesure(Dht11.objects.create(temp=20, hum=40))
        self.assertTrue(Action.objects.filter(
            type="incident_ferme",
            detail=f"Système — incident #{incident.pk} — Mesure normale : 20 °C",
        ).exists())
