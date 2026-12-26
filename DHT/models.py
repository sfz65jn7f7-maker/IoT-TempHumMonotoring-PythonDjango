from django.db import models
from django.utils import timezone
from django.conf import settings

class Dht11(models.Model):
    temp = models.FloatField(null=True, blank=True)
    hum = models.FloatField()
    dt = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-dt"]

    def __str__(self):
        return f"{self.temp}°C - {self.hum}% ({self.dt})"

class Action(models.Model):
    date = models.DateTimeField(default=timezone.now)
    type = models.CharField(max_length=30)
    detail = models.CharField(max_length=255, blank=True)


class Incident(models.Model):
    start_at = models.DateTimeField(auto_now_add=True)
    end_at = models.DateTimeField(null=True, blank=True)
    is_open = models.BooleanField(default=True)
    counter = models.IntegerField(default=0)
    min_temp = models.FloatField(null=True, blank=True)
    max_temp = models.FloatField(default=0)
    op1_ack = models.BooleanField(default=False)
    op2_ack = models.BooleanField(default=False)
    op3_ack = models.BooleanField(default=False)
    op1_comment = models.TextField(blank=True)
    op2_comment = models.TextField(blank=True)
    op3_comment = models.TextField(blank=True)
    op1_saved_at = models.DateTimeField(null=True, blank=True)
    op2_saved_at = models.DateTimeField(null=True, blank=True)
    op3_saved_at = models.DateTimeField(null=True, blank=True)

    def cloturer(self, instant):
        if self.is_open:
            self.end_at = instant
            self.is_open = False
            self.save()

    @property
    def duree(self):
        fin = self.end_at or timezone.now()
        return fin - self.start_at

    def duree_humaine(self):
        duree = self.duree
        total = max(0, int(duree.total_seconds()))
        jours, reste = divmod(total, 86400)
        heures, reste = divmod(reste, 3600)
        minutes, secondes = divmod(reste, 60)
        parties = []
        if jours:
            parties.append(f"{jours} j")
        if heures:
            parties.append(f"{heures} h")
        if minutes:
            parties.append(f"{minutes} min")
        if not parties:
            parties.append(f"{secondes} s")
        return " ".join(parties)


class MessageIncident(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name="messages")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    texte = models.TextField()
    cree_a = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["cree_a"]


class JournalAudit(models.Model):
    class Action(models.TextChoices):
        CONNEXION = "CONNEXION", "Connexion"
        DECONNEXION = "DECONNEXION", "Déconnexion"
        INCIDENT_OUVERT = "INCIDENT_OUVERT", "Incident ouvert"
        INCIDENT_FERME = "INCIDENT_FERME", "Incident fermé"
        ACK = "ACK", "Accusé de réception"
        MESSAGE = "MESSAGE", "Message opérateur"
        LED = "LED", "Commande LED"
        STATUT_APP = "STATUT_APP", "Statut application"
        AUTRE = "AUTRE", "Autre"

    acteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    incident = models.ForeignKey(Incident, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=30, choices=Action.choices)
    detail = models.TextField(blank=True)
    cree_a = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-cree_a"]


class StatutApplication(models.Model):
    class Etat(models.TextChoices):
        ON = "ON", "En fonctionnement"
        OFF = "OFF", "Arrêtée"
        MAINTENANCE = "MAINTENANCE", "Maintenance"

    etat = models.CharField(max_length=12, choices=Etat.choices, default=Etat.ON)
    acteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    motif = models.CharField(max_length=255, blank=True)
    cree_a = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-cree_a"]


class PredictionTemperature(models.Model):
    mesure = models.ForeignKey(Dht11, on_delete=models.SET_NULL, null=True, blank=True)
    temperature_actuelle = models.FloatField()
    humidity_actuelle = models.FloatField()
    temperature_prevue = models.FloatField()
    horizon_minutes = models.IntegerField(default=15)
    modele = models.CharField(max_length=100, blank=True)
    calcul_a = models.DateTimeField(default=timezone.now)
    cree_a = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-cree_a"]


class Operateur(models.Model):
    class Role(models.TextChoices):
        TECH = "TECH", "Technical Fridge Manager"
        MANAGER = "MANAGER", "Fridge Manager"
        CEO = "CEO", "CEO"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=Role.choices, unique=True)
    telephone = models.CharField(max_length=25)
    token_telegram = models.CharField(max_length=200, blank=True)
    chat_id_telegram = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return self.user.username
