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
