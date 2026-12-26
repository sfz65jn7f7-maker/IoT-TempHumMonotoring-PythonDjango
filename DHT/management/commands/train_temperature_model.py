from pathlib import Path

import joblib
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from sklearn.ensemble import RandomForestRegressor

from DHT.ml_service import FEATURES, mesures_minute


class Command(BaseCommand):
    help = "Entraîne le modèle de prédiction température à +15 minutes"

    def handle(self, *args, **options):
        minutes = mesures_minute()
        if len(minutes) < 31:
            raise CommandError("Au moins 31 minutes de données sont nécessaires.")

        lignes = []
        for index in range(15, len(minutes) - 15):
            ligne = minutes[index]
            lignes.append({
                "dt": ligne["dt"],
                "Temperature": ligne["Temperature"],
                "Humidity": ligne["Humidity"],
                "Temp_5min": minutes[index - 5]["Temperature"],
                "Temp_10min": minutes[index - 10]["Temperature"],
                "Temp_15min": minutes[index - 15]["Temperature"],
                "Target": minutes[index + 15]["Temperature"],
            })

        if len(lignes) < 16:
            raise CommandError("Pas assez d'exemples pour l'entraînement.")

        split = int(len(lignes) * 0.8)
        X_train = [[row[name] for name in FEATURES] for row in lignes[:split]]
        y_train = [row["Target"] for row in lignes[:split]]
        model = RandomForestRegressor(n_estimators=30, max_depth=12, random_state=42, n_jobs=-1)
        model.fit(X_train, y_train)

        destination = Path(settings.ML_MODELE_PREDICT_TEMPERATURE)
        destination.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": model, "features": FEATURES}, destination)
        self.stdout.write(self.style.SUCCESS(f"Modèle entraîné : {destination} ({len(lignes)} exemples)"))
