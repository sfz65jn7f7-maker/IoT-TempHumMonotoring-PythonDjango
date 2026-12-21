import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('DHT', '0006_dht11_ordering'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='incident',
            name='min_temp',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.CreateModel(
            name='StatutApplication',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('etat', models.CharField(choices=[('ON', 'En fonctionnement'), ('OFF', 'Arrêtée'), ('MAINTENANCE', 'Maintenance')], default='ON', max_length=12)),
                ('motif', models.CharField(blank=True, max_length=255)),
                ('cree_a', models.DateTimeField(default=django.utils.timezone.now)),
                ('acteur', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-cree_a']},
        ),
        migrations.CreateModel(
            name='MessageIncident',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('texte', models.TextField()),
                ('cree_a', models.DateTimeField(default=django.utils.timezone.now)),
                ('auteur', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ('incident', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='messages', to='DHT.incident')),
            ],
            options={'ordering': ['cree_a']},
        ),
        migrations.CreateModel(
            name='JournalAudit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action', models.CharField(choices=[('CONNEXION', 'Connexion'), ('DECONNEXION', 'Déconnexion'), ('INCIDENT_OUVERT', 'Incident ouvert'), ('INCIDENT_FERME', 'Incident fermé'), ('ACK', 'Accusé de réception'), ('MESSAGE', 'Message opérateur'), ('LED', 'Commande LED'), ('STATUT_APP', 'Statut application'), ('AUTRE', 'Autre')], max_length=30)),
                ('detail', models.TextField(blank=True)),
                ('cree_a', models.DateTimeField(default=django.utils.timezone.now)),
                ('acteur', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ('incident', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to='DHT.incident')),
            ],
            options={'ordering': ['-cree_a']},
        ),
    ]
