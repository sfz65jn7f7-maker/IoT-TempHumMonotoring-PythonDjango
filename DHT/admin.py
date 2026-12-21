from django.contrib import admin
from .models import (Dht11, Incident, JournalAudit, MessageIncident, Operateur,
                     StatutApplication)

admin.site.register([Dht11, Incident, Operateur, MessageIncident, JournalAudit,
                     StatutApplication])