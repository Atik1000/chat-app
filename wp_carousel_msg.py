import os
from pathlib import Path

PICTURES_DIR = Path(__file__).parent / "static" / "villa_pictures"
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}


def villa_pictures_carousel_payload(sender):
    """
    WhatsApp media carousel with the pictures in static/villa_pictures, ordered by file name.

    WhatsApp downloads the pictures from PUBLIC_BASE_URL, so it must be reachable from the internet.

    Raises:
        ValueError if there are fewer than 2 pictures (the WhatsApp minimum)
    """
    pictures = sorted(p.name for p in PICTURES_DIR.iterdir() if p.suffix.lower() in IMAGE_TYPES)
    if len(pictures) < 2:
        raise ValueError("Carousel requires at least 2 pictures.")

    base_url = os.environ["PUBLIC_BASE_URL"].rstrip("/")

    cards = [
        {
            "card_index": index,
            # WhatsApp uses this card type for quick reply buttons too
            "type": "cta_url",
            "header": {
                "type": "image",
                "image": {"link": f"{base_url}/static/villa_pictures/{picture}"}
            },
            # WhatsApp requires a button, and every card must have the same ones
            "action": {
                "buttons": [
                    {
                        "type": "quick_reply",
                        "quick_reply": {
                            "id": f"book_a_stay_{index}",
                            "title": "Book a stay"
                        }
                    }
                ]
            }
        }
        # shortcut: only the first 10 pictures (the WhatsApp maximum), send a second carousel if there are more
        for index, picture in enumerate(pictures[:10])
    ]

    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": sender,
        "type": "interactive",
        "interactive": {
            "type": "carousel",
            "body": {
                "text": "🏡 *Dawa Village*\n\nSwipe to see pictures of our villa."
            },
            "action": {"cards": cards}
        }
    }
