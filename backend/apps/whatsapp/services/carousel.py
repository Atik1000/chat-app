from pathlib import Path

from django.conf import settings

PICTURES_DIR = Path(settings.BASE_DIR) / "static" / "villa_pictures"
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}


def villa_pictures_carousel_payload(sender: str) -> dict:
    """
    Build a WhatsApp interactive media carousel using pictures in static/villa_pictures,
    ordered by file name. Meta fetches images from PUBLIC_BASE_URL.
    """
    pictures = sorted(
        p.name for p in PICTURES_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_TYPES
    )
    if len(pictures) < 2:
        raise ValueError("Carousel requires at least 2 pictures.")

    base_url = settings.PUBLIC_BASE_URL.rstrip("/")
    cards = [
        {
            "card_index": index,
            "type": "cta_url",
            "header": {
                "type": "image",
                "image": {"link": f"{base_url}/static/villa_pictures/{picture}"},
            },
            "action": {
                "buttons": [
                    {
                        "type": "quick_reply",
                        "quick_reply": {
                            "id": f"book_a_stay_{index}",
                            "title": "Book a stay",
                        },
                    }
                ]
            },
        }
        for index, picture in enumerate(pictures[:10])
    ]

    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": sender,
        "type": "interactive",
        "interactive": {
            "type": "carousel",
            "body": {"text": "🏡 *Dawa Village*\n\nSwipe to see pictures of our villa."},
            "action": {"cards": cards},
        },
    }
