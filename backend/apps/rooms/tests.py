import io
import tempfile
from datetime import date, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AdminUser
from apps.bookings.services import create_booking
from apps.rooms.models import Room


def _make_png_file(name="suite.png"):
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), color=(31, 78, 61)).save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/png")


class RoomTests(APITestCase):
    def setUp(self):
        self.admin = AdminUser.objects.create_user(
            email="admin@dawavillage.com",
            password="AdminPassword123!",
            name="Admin",
        )
        self.client.force_authenticate(user=self.admin)

    def test_room_crud_and_availability_toggle(self):
        create_resp = self.client.post(
            "/api/v1/rooms/",
            {
                "room_name": "Basil",
                "floor": "ground_floor",
                "price_per_night": "140.00",
                "max_guests": 3,
                "description": "Garden-facing suite.",
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        room_id = create_resp.data["id"]
        self.assertEqual(create_resp.data["availability_status"], "open")

        # Pause room availability
        pause_resp = self.client.patch(
            f"/api/v1/rooms/{room_id}/availability/",
            {"availability_status": "paused"},
            format="json",
        )
        self.assertEqual(pause_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(pause_resp.data["availability_status"], "paused")
        self.assertFalse(pause_resp.data["is_bookable"])

        # Filter paused rooms
        list_resp = self.client.get("/api/v1/rooms/?availability_status=paused")
        self.assertEqual(list_resp.data["count"], 1)
        self.assertEqual(list_resp.data["results"][0]["room_name"], "Basil")

        # Delete unbooked room
        del_resp = self.client.delete(f"/api/v1/rooms/{room_id}/")
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_upload_image_and_delete_protection_on_active_booking(self):
        room = Room.objects.create(
            room_name="Mint",
            floor="first_floor",
            price_per_night=Decimal("100.00"),
            max_guests=2,
        )
        with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
            upload_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/upload-image/",
                {"image": _make_png_file()},
                format="multipart",
            )
            self.assertEqual(upload_resp.status_code, status.HTTP_200_OK)
            self.assertEqual(len(upload_resp.data["images"]), 1)

        ci = date.today() + timedelta(days=5)
        co = date.today() + timedelta(days=7)
        result = create_booking(
            guest_name="Ann",
            contact_number="256700000000",
            check_in=ci,
            check_out=co,
            adults=2,
            room_ids=[room.id],
        )
        self.assertTrue(result["success"])

        del_resp = self.client.delete(f"/api/v1/rooms/{room.id}/")
        self.assertEqual(del_resp.status_code, status.HTTP_409_CONFLICT)

    def test_multi_image_upload_remove_and_validation_edge_cases(self):
        room = Room.objects.create(
            room_name="Thyme",
            floor="ground_floor",
            price_per_night=Decimal("120.00"),
            max_guests=2,
        )
        # Duplicate name (case-insensitive)
        dup = self.client.post(
            "/api/v1/rooms/",
            {"room_name": "thyme", "floor": "first_floor", "max_guests": 2},
            format="json",
        )
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

        # Negative price & invalid max_guests
        neg_price = self.client.post(
            "/api/v1/rooms/",
            {"room_name": "Sage", "floor": "ground_floor", "price_per_night": "-10.00", "max_guests": 2},
            format="json",
        )
        self.assertEqual(neg_price.status_code, status.HTTP_400_BAD_REQUEST)

        zero_guests = self.client.post(
            "/api/v1/rooms/",
            {"room_name": "Sage", "floor": "ground_floor", "max_guests": 0},
            format="json",
        )
        self.assertEqual(zero_guests.status_code, status.HTTP_400_BAD_REQUEST)

        with tempfile.TemporaryDirectory() as media_dir, override_settings(MEDIA_ROOT=media_dir):
            # Multiple images uploaded at once
            multi_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/upload-image/",
                {"images": [_make_png_file("one.png"), _make_png_file("two.png")]},
                format="multipart",
            )
            self.assertEqual(multi_resp.status_code, status.HTTP_200_OK)
            self.assertEqual(len(multi_resp.data["images"]), 2)

            # Unsupported extension rejected
            bad_file = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
            bad_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/upload-image/",
                {"images": [bad_file]},
                format="multipart",
            )
            self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

            # Remove one image cleanly
            first_url = multi_resp.data["images"][0]
            rem_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/remove-image/",
                {"image_url": first_url},
                format="json",
            )
            self.assertEqual(rem_resp.status_code, status.HTTP_200_OK)
            self.assertEqual(len(rem_resp.data["images"]), 1)

            # Removing non-existent image returns 404
            missing_resp = self.client.post(
                f"/api/v1/rooms/{room.id}/remove-image/",
                {"image_url": "/media/room_images/does-not-exist.png"},
                format="json",
            )
            self.assertEqual(missing_resp.status_code, status.HTTP_404_NOT_FOUND)
