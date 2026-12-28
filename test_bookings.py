"""Run with MongoDB up: python -m unittest test_bookings (uses its own timothy_test database)."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from mongoengine import connect, disconnect

import bookings as b
from rooms import DawaRooms, create_room
from users_db import DawaWpUser, store_user

DAY = date.today() + timedelta(days=30)


def day(n):
    return (DAY + timedelta(days=n)).isoformat()


def try_book(start=0, end=2, rooms=("Mint",), **extra):
    return b.create_booking(**{
        "booked_by_user_id": DawaWpUser.objects.first().id, "guest_name": "Ann", "contact_number": "123", "check_in": day(start), "check_out": day(end),
        "adults": 2, "room_names": list(rooms), **extra,
    })


def book(*args, **kwargs):
    return try_book(*args, **kwargs)["booking_data"]


class BookingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Never touch the real database that rooms.py connects to
        disconnect()
        cls.client = connect("timothy_test", host="mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=2000)

    def setUp(self):
        b.DawaBookings.drop_collection()
        DawaRooms.drop_collection()
        DawaWpUser.drop_collection()
        self.user = store_user("Ann", "123")
        create_room("Mint", "first_floor", price_per_night="100.50")
        create_room("Aloe", "first_floor", price_per_night=80)
        create_room("Kitchen", "ground_floor", is_bookable=False)

    @classmethod
    def tearDownClass(cls):
        cls.client.drop_database("timothy_test")
        disconnect()

    def free(self, start, end):
        return [room["room_name"] for room in b.get_available_rooms(day(start), day(end))]

    def test_create_and_get(self):
        booking = book(rooms=["mint", "Aloe"])
        self.assertEqual(booking["total_price"], "361.00")
        self.assertEqual(booking["booked_by_user_id"], self.user.id)
        self.assertEqual(booking["room_names"], ["Mint", "Aloe"])
        self.assertEqual(b.get_booking(booking["id"].lower())["guest_name"], "Ann")
        self.assertIsNone(b.get_booking("nope"))

    def test_overlap_rejected_but_back_to_back_allowed(self):
        book(0, 2)
        self.assertEqual(
            try_book(1, 3, rooms=["Aloe", "Mint"]),
            {"success": False, "reason": "Already booked for these dates: Mint."},
        )
        self.assertEqual(self.free(1, 3), ["Aloe"])
        self.assertEqual(self.free(2, 3), ["Mint", "Aloe"])
        book(2, 3)

    def test_simultaneous_bookings_only_one_wins(self):
        b.DawaBookings.ensure_indexes()

        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(r["success"] for r in pool.map(lambda _: try_book(), range(8))), 1)

    def test_cancel_frees_rooms(self):
        for _ in range(2):  # two cancelled bookings must not clash in the unique index
            booking = book()
            self.assertEqual(b.cancel_booking(booking["id"])["status"], "cancelled")
        self.assertEqual(self.free(0, 2), ["Mint", "Aloe"])
        with self.assertRaises(ValueError):
            b.update_booking(booking["id"], adults=1)
        self.assertIsNone(b.cancel_booking("nope"))

    def test_update(self):
        booking = book(0, 2)
        book(3, 4)
        self.assertEqual(b.update_booking(booking["id"], check_out=day(3))["total_price"], "301.50")
        with self.assertRaises(ValueError):
            b.update_booking(booking["id"], check_out=day(4))
        self.assertEqual(b.get_booking(booking["id"])["check_out"], day(3))
        self.assertEqual(b.update_booking(booking["id"], room_names=["Aloe"])["room_names"], ["Aloe"])
        self.assertEqual(self.free(0, 3), ["Mint"])
        with self.assertRaises(ValueError):
            b.update_booking(booking["id"], status="cancelled")

    def test_bad_input(self):
        for bad in ({"start": 2, "end": 2}, {"start": -40}, {"rooms": []}, {"rooms": ["Kitchen"]},
                    {"rooms": ["Nope"]}, {"check_in": "tomorrow"},
                    {"booked_by_user_id": 999999}, {"booked_by_user_id": None}):
            with self.subTest(bad):
                result = try_book(**bad)
                self.assertFalse(result["success"])
                self.assertTrue(result["reason"])
        for field, value in (("guest_name", " "), ("contact_number", None), ("adults", 0)):
            with self.subTest(field):
                self.assertIn(field, try_book(**{field: value})["reason"])
        self.assertEqual(b.DawaBookings.objects.count(), 0)


if __name__ == "__main__":
    unittest.main()
