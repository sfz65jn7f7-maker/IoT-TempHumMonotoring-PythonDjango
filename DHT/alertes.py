from django.conf import settings
from django.core.mail import send_mail


def verifier_alerte(temperature):
    if settings.SEUIL_ALERTE_MIN <= temperature <= settings.SEUIL_ALERTE_MAX:
        return

    message = f"Alerte ! Temperature = {temperature} °C"

    try:
        send_mail(
            subject="Alerte Temperature",
            message=message,
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[settings.EMAIL_HOST_USER],
            fail_silently=False,
        )
        print(">>> Mail envoye", flush=True)
    except Exception as e:
        print(">>> ERREUR MAIL :", repr(e), flush=True)

    token = getattr(settings, "TELEGRAM_TOKEN", "")
    chat_id = getattr(settings, "TELEGRAM_CHAT_ID", "")
    if token and chat_id:
        try:
            import telebot
            telebot.TeleBot(token).send_message(chat_id, message)
            print(">>> Telegram envoye", flush=True)
        except Exception as e:
            print(">>> ERREUR TELEGRAM :", repr(e), flush=True)
