from datetime import timedelta

from django.utils import timezone

from apps.whatsapp.models import ProcessedMessageId, WhatsAppMessage, WhatsAppTemplate, WhatsAppUser


def add_message_id(msg_id: str) -> bool:
    _, created = ProcessedMessageId.objects.get_or_create(msg_id=str(msg_id))
    return created


def store_user(wp_name: str | None, wp_number: str) -> WhatsAppUser:
    user, created = WhatsAppUser.objects.get_or_create(
        wp_number=str(wp_number),
        defaults={"wp_name": (wp_name or "").strip()},
    )
    if not created and wp_name and not user.wp_name:
        user.wp_name = wp_name.strip()
        user.save(update_fields=["wp_name", "updated_at"])
    return user


def store_message(wp_number: str, role: str, content: str | None) -> WhatsAppUser | None:
    if role not in {"user", "bot", "admin"}:
        raise ValueError("Invalid role. Role must be 'user', 'bot', or 'admin'.")

    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None

    WhatsAppMessage.objects.create(user=user, role=role, content=content or "")
    update_fields = ["updated_at"]
    if role == "admin":
        user.auto_bot_reply = False
        update_fields.append("auto_bot_reply")
    if role == "user":
        user.last_user_message_datetime = timezone.now()
        user.unread_message_count += 1
        update_fields.extend(["last_user_message_datetime", "unread_message_count"])
    user.save(update_fields=update_fields)
    return user


def turn_on_auto_bot(wp_number: str) -> WhatsAppUser | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    user.auto_bot_reply = True
    user.save(update_fields=["auto_bot_reply", "updated_at"])
    return user


def turn_off_auto_bot(wp_number: str) -> WhatsAppUser | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    user.auto_bot_reply = False
    user.save(update_fields=["auto_bot_reply", "updated_at"])
    return user


def check_if_last_message_within_timeframe(wp_number: str, timeframe_minutes: int) -> bool | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    if not user.last_user_message_datetime:
        return False
    return (timezone.now() - user.last_user_message_datetime) <= timedelta(minutes=timeframe_minutes)


def get_message_history(wp_number: str) -> list[dict] | None:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return None
    if user.unread_message_count:
        user.unread_message_count = 0
        user.save(update_fields=["unread_message_count", "updated_at"])
    return [
        {
            "id": msg.id,
            "role": msg.role,
            "content": msg.content,
            "created_at": msg.created_at.isoformat(),
        }
        for msg in user.messages.all()
    ]


def clear_message_history(wp_number: str) -> bool:
    user = WhatsAppUser.objects.filter(wp_number=str(wp_number)).first()
    if not user:
        return False
    user.messages.all().delete()
    if user.unread_message_count:
        user.unread_message_count = 0
        user.save(update_fields=["unread_message_count", "updated_at"])
    return True


def store_template(template_name: str, template_language: str, template_parameters: list | None = None):
    obj, _ = WhatsAppTemplate.objects.get_or_create(
        template_name=template_name,
        template_language=template_language,
        defaults={"template_parameters": template_parameters or []},
    )
    return obj
