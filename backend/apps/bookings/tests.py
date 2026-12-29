from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal

from django.db import connections
from django.test import TransactionTestCase
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import AdminUser
from apps.bookings.models import Booking
from apps.bookings.services import cancel_booking, create_booking, get_available_rooms, update_booking
from apps.rooms.models import Room

DAY = date.today() + timedelta(days=30)


def day(offset: int) -> str:
    return (DAY + timedelta(days=offset)).isoformat()


class BookingServiceAndConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.mint = Room.objects.create(room_name="Mint", floor="first_floor", price_per_night=Decimal("100.50"))
        self.aloe = Room.objects.create(room_name="Aloe", floor="ground_floor", price_per_night=Decimal("80.00"))
        self.paused = Room.objects.create(room_name="Ginger", floor="ground_floor", is_bookable=False)

    def _try_book(self, start=0, end=2, rooms=("Mint",), **extra):
        try:
            return create_booking(
                guest_name="Ann",
                contact_number="256700111222",
                check_in=day(start),
                check_out=day(end),
                adults=2,
                room_names=list(rooms),
                **extra,
            )
        finally:
            connections.close_all()

    def test_simultaneous_bookings_only_one_wins(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: self._try_book(), range(6)))
        self.assertEqual(sum(1 for r in results if r["success"]), 1)
        self.assertEqual(Booking.objects.count(), 1)

    def test_overlap_rejected_back_to_back_allowed_and_cancel_frees(self):
        res1 = self._try_book(0, 2, rooms=["mint", "Aloe"])
        self.assertTrue(res1["success"])
        self.assertEqual(res1["booking_data"]["total_price"], "361.00")

        overlap = self._try_book(1, 3, rooms=["Mint"])
        self.assertFalse(overlap["success"])
        self.assertIn("Mint", overlap["reason"])

        back_to_back = self._try_book(2, 4, rooms=["Mint"])
        self.assertTrue(back_to_back["success"])

        free_names = [r["room_name"] for r in get_available_rooms(day(0), day(2))]
        self.assertEqual(free_names, [])

        cancel_booking(res1["booking_data"]["id"])
        free_after = [r["room_name"] for r in get_available_rooms(day(0), day(2))]
        self.assertEqual(free_after, ["Mint", "Aloe"])

        updated = update_booking(back_to_back["booking_data"]["id"], check_in=day(1))
        self.assertTrue(updated["success"])
        self.assertEqual(updated["booking_data"]["total_price"], "301.50")


class BookingAPITests(APITestCase):
    def setUp(self):
        self.admin = AdminUser.objects.create_user(
            email="admin@dawavillage.com",
            password="AdminPassword123!",
            name="Admin",
        )
        self.client.force_authenticate(user=self.admin)
        self.room = Room.objects.create(
            room_name="Lavender",
            floor="first_floor",
            price_per_night=Decimal("150.00"),
            max_guests=3,
        )

    def test_manual_booking_crud_and_available_rooms(self):
        avail = self.client.get(f"/api/v1/bookings/available-rooms/?check_in={day(0)}&check_out={day(2)}")
        self.assertEqual(avail.status_code, status.HTTP_200_OK)
        self.assertEqual(len(avail.data), 1)

        create_resp = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "John Doe",
                "contact_number": "256700999888",
                "check_in": day(0),
                "check_out": day(2),
                "adults": 2,
                "children": 1,
                "room_ids": [self.room.id],
                "special_requests": "Late check-in",
            },
            format="json",
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        booking_id = create_resp.data["id"]
        self.assertEqual(create_resp.data["source"], "manual")
        self.assertEqual(create_resp.data["total_price"], "300.00")

        # Update status to confirmed & extend stay
        patch_resp = self.client.patch(
            f"/api/v1/bookings/{booking_id}/",
            {"status": "confirmed", "check_out": day(3)},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data["status"], "confirmed")
        self.assertEqual(patch_resp.data["total_price"], "450.00")

        # No longer available during booked dates
        avail_after = self.client.get(f"/api/v1/bookings/available-rooms/?check_in={day(0)}&check_out={day(2)}")
        self.assertEqual(len(avail_after.data), 0)

        # Delete frees room
        del_resp = self.client.delete(f"/api/v1/bookings/{booking_id}/")
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        avail_freed = self.client.get(f"/api/v1/bookings/available-rooms/?check_in={day(0)}&check_out={day(2)}")
        self.assertEqual(len(avail_freed.data), 1)

    def test_booking_validation_edge_cases(self):
        # Past check-in rejected
        past_resp = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Past Guest",
                "contact_number": "256700000001",
                "check_in": (date.today() - timedelta(days=2)).isoformat(),
                "check_out": date.today().isoformat(),
                "adults": 1,
                "room_ids": [self.room.id],
            },
            format="json",
        )
        self.assertEqual(past_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Same-day check-out <= check-in rejected
        bad_dates = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Same Day",
                "contact_number": "256700000002",
                "check_in": day(0),
                "check_out": day(0),
                "adults": 1,
                "room_ids": [self.room.id],
            },
            format="json",
        )
        self.assertEqual(bad_dates.status_code, status.HTTP_400_BAD_REQUEST)

        # Exceeding combined room max_guests capacity rejected
        over_cap = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Big Group",
                "contact_number": "256700000003",
                "check_in": day(0),
                "check_out": day(2),
                "adults": 5,
                "children": 2,
                "room_ids": [self.room.id],
            },
            format="json",
        )
        self.assertEqual(over_cap.status_code, status.HTTP_400_BAD_REQUEST)

        # Paused room cannot be booked
        paused_room = Room.objects.create(room_name="PausedSuite", floor="ground_floor", is_bookable=False)
        paused_resp = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Waiter",
                "contact_number": "256700000004",
                "check_in": day(0),
                "check_out": day(2),
                "adults": 1,
                "room_ids": [paused_room.id],
            },
            format="json",
        )
        self.assertEqual(paused_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Cancel is idempotent
        ok = self.client.post(
            "/api/v1/bookings/",
            {
                "guest_name": "Idemp Guest",
                "contact_number": "256700000005",
                "check_in": day(5),
                "check_out": day(7),
                "adults": 2,
                "room_ids": [self.room.id],
            },
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_201_CREATED)
        bid = ok.data["id"]
        c1 = self.client.post(f"/api/v1/bookings/{bid}/cancel/")
        c2 = self.client.post(f"/api/v1/bookings/{bid}/cancel/")
        self.assertEqual(c1.status_code, status.HTTP_200_OK)
        self.assertEqual(c2.status_code, status.HTTP_200_OK)
        self.assertEqual(c2.data["status"], "cancelled")
