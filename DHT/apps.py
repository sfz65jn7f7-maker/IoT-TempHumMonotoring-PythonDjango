from django.apps import AppConfig


class DhtConfig(AppConfig):
    name = 'DHT'

    def ready(self):
        from django.contrib.auth.signals import user_logged_in, user_logged_out
        from django.dispatch import receiver
        from .models import Action, JournalAudit

        @receiver(user_logged_in)
        def audit_login(sender, request, user, **kwargs):
            JournalAudit.objects.create(action="CONNEXION", detail="Connexion utilisateur", acteur=user)
            Action.objects.create(type="connexion", detail=f"Connexion : {user.username}")

        @receiver(user_logged_out)
        def audit_logout(sender, request, user, **kwargs):
            if user is not None:
                JournalAudit.objects.create(action="DECONNEXION", detail="Déconnexion utilisateur", acteur=user)
                Action.objects.create(type="deconnexion", detail=f"Déconnexion : {user.username}")
