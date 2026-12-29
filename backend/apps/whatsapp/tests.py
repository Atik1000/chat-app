import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AdminUser
from apps.whatsapp import tasks
from apps.whatsapp.models import WhatsAppUser
from apps.whatsapp.services import carousel

INPUT = {
    "name": "Ann",
    "check_in": "2030-01-01",
    "check_out": "2030-01-03",
    "adults": 2,
    "children": 0,
    "room_names": ["Mint"],
}
BOOKED = {
    "success": True,
    "booking_data": {
        "id": "9F2C41AB",
        "guest_name": "Ann",
        "contact_number": "123",
        "check_in": "2030-01-01",
        "check_out": "2030-01-03",
        "adults": 2,
        "children": 0,
        "room_names": ["Mint"],
        "total_price": "201.00",
        "status": "open",
    },
}
PAYLOAD = {
    "entry": [{
        "changes": [{
            "value": {
                "contacts": [{"profile": {"name": "Ann"}}],
                "messages": [{"id": "m1", "from": "123", "type": "text", "text": {"body": "yes"}}],
            }
        }]
    }]
}


class WhatsAppBotAndWebhookTests(APITestCase):
    def setUp(self):
        self.admin = AdminUser.objects.create_user(
            email="admin@dawavillage.com",
            password="AdminPassword123!",
            name="Admin",
        )

    @override_settings(VERIFY_TOKEN="secret_verify_token")
    def test_webhook_verification_and_deduplication(self):
        ok = self.client.get(
            "/webhook?hub.mode=subscribe&hub.verify_token=secret_verify_token&hub.challenge=12345"
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.content.decode(), "12345")

        bad = self.client.get("/webhook?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=12345")
        self.assertEqual(bad.status_code, 403)

        with patch("apps.whatsapp.views.process_webhook.delay") as mock_delay:
            r1 = self.client.post("/webhook", PAYLOAD, format="json")
            r2 = self.client.post("/webhook", PAYLOAD, format="json")
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            mock_delay.assert_called_once()

        self.assertTrue(WhatsAppUser.objects.filter(wp_number="123").exists())

    def test_carousel_orders_pictures_and_enforces_limits(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(carousel, "PICTURES_DIR", Path(folder)), \
                override_settings(PUBLIC_BASE_URL="https://example.com/"):
            for name in ("b.webp", "a.JPG", "notes.txt"):
                (Path(folder) / name).touch()
            cards = carousel.villa_pictures_carousel_payload("123")["interactive"]["action"]["cards"]
            links = [c["header"]["image"]["link"] for c in cards]
            self.assertEqual(
                links,
                ["https://example.com/static/villa_pictures/a.JPG", "https://example.com/static/villa_pictures/b.webp"],
            )

    def test_create_booking_tool_saves_result_even_if_send_fails(self):
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="create_booking", input=INPUT)
        fake_client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **_: SimpleNamespace(content=[block]))
        )
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "get_deepseek_client", return_value=fake_client), \
                patch.object(tasks, "create_booking", return_value=BOOKED) as mock_create, \
                patch.object(tasks, "send_whatsapp_message", side_effect=OSError("offline")), \
                patch.object(tasks.process_ai_message, "delay"):
            tasks.process_webhook.run(PAYLOAD)

        mock_create.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        self.assertEqual(saved, BOOKED)

    def test_dashboard_stats_endpoint(self):
        self.client.force_authenticate(user=self.admin)
        resp = self.client.get("/api/v1/dashboard/stats/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("rooms_total", resp.data)
        self.assertIn("bookings_total", resp.data)
        self.assertIn("total_revenue", resp.data)
        self.assertIn("recent_bookings", resp.data)

    def test_whatsapp_inbox_config_history_autobot_and_send_errors(self):
        self.client.force_authenticate(user=self.admin)

        # Safe config endpoint never exposes tokens
        cfg = self.client.get("/api/v1/whatsapp/config/")
        self.assertEqual(cfg.status_code, status.HTTP_200_OK)
        self.assertEqual(cfg.data["business_number"], "+256 200 904000")
        self.assertNotIn("ACCESS_TOKEN", cfg.data)
        self.assertNotIn("ANTHROPIC_API_KEY", cfg.data)

        # Seed contact + messages
        from apps.whatsapp.services.repository import store_message, store_user

        store_user("Alice Guest", "256700123456")
        store_message("256700123456", "user", "Hello, do you have rooms?")

        contacts = self.client.get("/api/v1/whatsapp/contacts/")
        self.assertEqual(contacts.status_code, status.HTTP_200_OK)
        item = contacts.data["results"][0]
        self.assertEqual(item["last_message_preview"], "Hello, do you have rooms?")
        self.assertEqual(item["messages_count"], 1)
        self.assertEqual(item["unread_message_count"], 1)

        # GET messages marks unread as 0
        msgs = self.client.get("/api/v1/whatsapp/contacts/256700123456/messages/")
        self.assertEqual(msgs.status_code, status.HTTP_200_OK)
        self.assertEqual(len(msgs.data), 1)
        self.assertEqual(WhatsAppUser.objects.get(wp_number="256700123456").unread_message_count, 0)

        # Auto-bot toggle and 404 on unknown contact
        off = self.client.post("/api/v1/whatsapp/contacts/256700123456/auto-bot/", {"action": "off"}, format="json")
        self.assertEqual(off.status_code, status.HTTP_200_OK)
        self.assertFalse(off.data["auto_bot_reply"])
        self.assertEqual(
            self.client.get("/api/v1/whatsapp/contacts/000000/auto-bot/").status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Empty message rejected
        empty_send = self.client.post(
            "/api/v1/whatsapp/send/",
            {"wp_number": "256700123456", "message_type": "text", "message": ""},
            format="json",
        )
        self.assertEqual(empty_send.status_code, status.HTTP_400_BAD_REQUEST)

        # Failed Meta API call returns error and does not save fake admin message
        with patch(
            "apps.whatsapp.views.send_whatsapp_message",
            return_value={"success": False, "status_code": 502, "response": "Upstream error"},
        ):
            failed_send = self.client.post(
                "/api/v1/whatsapp/send/",
                {"wp_number": "256700123456", "message_type": "text", "message": "Hi"},
                format="json",
            )
            self.assertEqual(failed_send.status_code, 502)
            self.assertEqual(
                WhatsAppUser.objects.get(wp_number="256700123456").messages.count(),
                1,
            )

        # Clear history deletes messages & keeps unread at 0
        clr = self.client.delete("/api/v1/whatsapp/contacts/256700123456/messages/")
        self.assertEqual(clr.status_code, status.HTTP_200_OK)
        self.assertEqual(WhatsAppUser.objects.get(wp_number="256700123456").messages.count(), 0)

    def test_room_images_and_available_rooms_send_photos(self):
        from decimal import Decimal
        from apps.rooms.models import Room
        from apps.whatsapp.services.ai_agent import get_ai_instruction, get_ds_function_tools

        room1 = Room.objects.create(
            room_name="Aloe",
            floor="ground_floor",
            price_per_night=Decimal("120.00"),
            max_guests=2,
            description="Garden suite.",
            images=["/media/room_images/aloe1.webp"],
        )
        room2 = Room.objects.create(
            room_name="Mint",
            floor="first_floor",
            price_per_night=Decimal("150.00"),
            max_guests=2,
            description="Bright first-floor suite.",
            images=["/media/room_images/mint1.webp", "/media/room_images/mint2.webp"],
        )

        # Tool & prompt expose show_room_images
        tool_names = [t["name"] for t in get_ds_function_tools()]
        self.assertIn("show_room_images", tool_names)
        self.assertIn("show_room_images", get_ai_instruction())

        with override_settings(PUBLIC_BASE_URL="https://example.com"):
            # Single image -> image message payload
            p1 = carousel.room_images_payloads("123", room1)
            self.assertEqual(len(p1), 1)
            self.assertEqual(p1[0]["type"], "image")
            self.assertEqual(p1[0]["image"]["link"], "https://example.com/media/room_images/aloe1.webp")
            self.assertIn("*Aloe*", p1[0]["image"]["caption"])

            # Multiple images -> carousel payload
            p2 = carousel.room_images_payloads("123", room2)
            self.assertEqual(len(p2), 1)
            self.assertEqual(p2[0]["type"], "interactive")
            self.assertEqual(p2[0]["interactive"]["type"], "carousel")
            self.assertEqual(len(p2[0]["interactive"]["action"]["cards"]), 2)

            # Available rooms carousel payload
            avail_payload = carousel.available_rooms_image_payload(
                "123",
                [
                    {"room_name": "Aloe", "floor": "ground_floor", "images": room1.images, "max_guests": 2, "price_per_night": "120.00"},
                    {"room_name": "Mint", "floor": "first_floor", "images": room2.images, "max_guests": 2, "price_per_night": "150.00"},
                ],
                "2030-01-01",
                "2030-01-03",
            )
            self.assertEqual(avail_payload["type"], "interactive")
            self.assertEqual(len(avail_payload["interactive"]["action"]["cards"]), 2)

        # Test show_room_images execution inside process_webhook
        store = {}
        block = SimpleNamespace(type="tool_use", id="t2", name="show_room_images", input={"room_name": "Mint"})
        fake_client = SimpleNamespace(
            messages=SimpleNamespace(create=lambda **_: SimpleNamespace(content=[block]))
        )
        sent = []
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "get_deepseek_client", return_value=fake_client), \
                patch.object(tasks, "send_whatsapp_message", side_effect=lambda p, h, u: sent.append(p) or {"success": True}), \
                patch.object(tasks.process_ai_message, "delay"), \
                override_settings(PUBLIC_BASE_URL="https://example.com"):
            tasks.process_webhook.run(PAYLOAD)

        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["type"], "interactive")
        self.assertEqual(sent[0]["interactive"]["type"], "carousel")

    def test_dashboard_reports_and_csv_export(self):
        from datetime import date, timedelta
        from decimal import Decimal
        from apps.bookings.services import create_booking
        from apps.rooms.models import Room

        self.client.force_authenticate(user=self.admin)
        room = Room.objects.create(room_name="Sage", floor="ground_floor", price_per_night=Decimal("100.00"), max_guests=2)
        ci = date.today() + timedelta(days=2)
        co = date.today() + timedelta(days=5)
        res = create_booking(
            guest_name="Report Guest",
            contact_number="256700555666",
            check_in=ci,
            check_out=co,
            adults=2,
            room_ids=[room.id],
            source="manual",
            status="confirmed",
        )
        self.assertTrue(res["success"])

        report = self.client.get("/api/v1/dashboard/reports/?days=30")
        self.assertEqual(report.status_code, status.HTTP_200_OK)
        self.assertEqual(report.data["bookings_total"], 1)
        self.assertEqual(report.data["bookings_confirmed"], 1)
        self.assertEqual(str(report.data["total_revenue"]), "300.00")
        self.assertEqual(report.data["room_performance"][0]["room_name"], "Sage")

        csv_resp = self.client.get("/api/v1/dashboard/reports/export/?days=30")
        self.assertEqual(csv_resp.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", csv_resp["Content-Type"])
        body = csv_resp.content.decode("utf-8")
        self.assertIn("Report Guest", body)
        self.assertIn("300.00", body)
