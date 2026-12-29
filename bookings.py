import secrets
from datetime import date, datetime, timedelta

from mongoengine import *

from rooms import DawaRooms, get_all_rooms
from users_db import DawaWpUser


class DawaBookings(Document):
    # Random, not sequential: anyone who can guess an id can view or cancel that booking
    id = StringField(primary_key=True, default=lambda: secrets.token_hex(4).upper())
    booked_by_user_id = IntField(required=True)  # DawaWpUser.id
    guest_name = StringField(required=True, min_length=1)
    contact_number = StringField(required=True, min_length=1)
    check_in = DateField(required=True)
    check_out = DateField(required=True)
    adults = IntField(required=True, min_value=1)
    children = IntField(default=0, min_value=0)
    room_ids = ListField(IntField(), required=True)
    special_requests = StringField(default="")
    dining_preferences = StringField(default="")
    allergies = StringField(default="")
    total_price = Decimal128Field(min_value=0)
    status = StringField(choices=["open", "confirmed", "cancelled"], default="open")

    # One "room_id:date" entry per occupied night. The unique index makes MongoDB
    # itself reject double bookings, even when two guests book at the same moment.
    room_nights = ListField(StringField())

    created_at = DateTimeField(default=datetime.utcnow)
    updated_at = DateTimeField(default=datetime.utcnow)

    meta = {
        "collection": "dawa_bookings",
        "indexes": [
            {"fields": ["room_nights"], "unique": True, "sparse": True},
        ]
    }

    def save(self, *args, **kwargs):
        self.updated_at = datetime.utcnow()
        return super().save(*args, **kwargs)


# ============================================================
# BOOKING FUNCTIONS
# ============================================================
UPDATABLE_BOOKING_FIELDS = {
    "guest_name",
    "contact_number",
    "check_in",
    "check_out",
    "adults",
    "children",
    "room_names",
    "special_requests",
    "dining_preferences",
    "allergies",
}


def _to_date(value):
    """Convert a date or "YYYY-MM-DD" string to a date."""
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ValueError(f"Invalid date: {value!r}. Use YYYY-MM-DD.")


def _nights(check_in, check_out):
    """Every night of the stay. The check-out day is not a night, so it stays free."""
    if check_out <= check_in:
        raise ValueError("check_out must be after check_in.")
    return [check_in + timedelta(days=n) for n in range((check_out - check_in).days)]


def _find_booking(booking_id):
    return DawaBookings.objects(id=str(booking_id).strip().upper()).first()


def _find_room_ids(room_names):
    """Turn room names (any letter case) into ids of rooms that can be booked."""
    if isinstance(room_names, str):
        room_names = [room_names]

    room_ids = []
    for name in room_names or []:
        room = DawaRooms.objects(
            room_name__iexact=name.strip(), is_active=True, is_bookable=True
        ).first()
        if not room:
            raise ValueError(f"Room '{name}' does not exist or cannot be booked.")
        if room.id not in room_ids:
            room_ids.append(room.id)

    if not room_ids:
        raise ValueError("At least one room is required.")
    return room_ids


def _set_stay(booking):
    """Recalculate the occupied nights and total price from the dates and rooms."""
    nights = _nights(booking.check_in, booking.check_out)
    prices = [room.price_per_night for room in DawaRooms.objects(id__in=booking.room_ids)]

    booking.room_nights = [f"{room_id}:{night}" for room_id in booking.room_ids for night in nights]
    booking.total_price = None if None in prices else sum(prices) * len(nights)


def _save_booking(booking, **kwargs):
    try:
        booking.save(**kwargs)
    except NotUniqueError:
        raise ValueError("One or more of the rooms are already booked for these dates.")


def _booking_to_dict(booking):
    return {
        "id": booking.id,
        "booked_by_user_id": booking.booked_by_user_id,
        "guest_name": booking.guest_name,
        "contact_number": booking.contact_number,
        "check_in": booking.check_in.isoformat(),
        "check_out": booking.check_out.isoformat(),
        "adults": booking.adults,
        "children": booking.children,
        "room_names": [room.room_name for room in DawaRooms.objects(id__in=booking.room_ids).order_by("id")],
        "special_requests": booking.special_requests,
        "dining_preferences": booking.dining_preferences,
        "allergies": booking.allergies,
        "total_price": str(booking.total_price) if booking.total_price is not None else None,
        "status": booking.status,
        "created_at": booking.created_at.isoformat(),
        "updated_at": booking.updated_at.isoformat(),
    }


def get_available_rooms(check_in, check_out):
    """
    List the bookable rooms that are free for every night of the stay.

    Raises:
        ValueError if a date is invalid, check_in is in the past or check_out is not after check_in

    Returns:
        List of room dicts
    """
    nights = _nights(_to_date(check_in), _to_date(check_out))
    if nights[0] < date.today():
        raise ValueError("check_in cannot be in the past.")

    return [
        room for room in get_all_rooms(bookable_only=True)
        if not DawaBookings.objects(room_nights__in=[f"{room['id']}:{night}" for night in nights]).first()
    ]


def create_booking(
    booked_by_user_id,
    guest_name,
    contact_number,
    check_in,
    check_out,
    adults,
    room_names,
    children=0,
    special_requests="",
    dining_preferences="",
    allergies="",
):
    """
    Create a confirmed booking for one or more rooms.

    Args:
        booked_by_user_id: id of the DawaWpUser making the booking
        check_in, check_out: date or "YYYY-MM-DD"
        room_names: list of room names

    Returns:
        {"success": True, "booking_data": booking dict} or
        {"success": False, "reason": why the booking was rejected}
    """
    try:
        if booked_by_user_id is None or not DawaWpUser.objects(id=booked_by_user_id).first():
            raise ValueError(f"User {booked_by_user_id!r} does not exist.")

        booking = DawaBookings(
            booked_by_user_id=booked_by_user_id,
            guest_name=(guest_name or "").strip(),
            contact_number=str(contact_number or "").strip(),
            check_in=_to_date(check_in),
            check_out=_to_date(check_out),
            adults=adults,
            children=children or 0,
            room_ids=_find_room_ids(room_names),
            special_requests=special_requests or "",
            dining_preferences=dining_preferences or "",
            allergies=allergies or "",
        )
        if booking.check_in < date.today():
            return {"success": False, "reason": "check_in cannot be in the past."}

        free_ids = {room["id"] for room in get_available_rooms(check_in, check_out)}
        taken = DawaRooms.objects(id__in=[i for i in booking.room_ids if i not in free_ids])
        if taken:
            names = ", ".join(room.room_name for room in taken)
            return {"success": False, "reason": f"Already booked for these rooms in the given checkin date: {names}."}

        # The unique index still decides if two guests pass the check above at the same moment
        _set_stay(booking)
        # force_insert: an id collision must fail, not overwrite another booking
        _save_booking(booking, force_insert=True)
    except ValidationError as error:
        reason = "; ".join(f"{field}: {message}" for field, message in error.to_dict().items())
        return {"success": False, "reason": "issues"}
    except ValueError as error:
        return {"success": False, "reason": "issues"}

    return {"success": True, "booking_data": _booking_to_dict(booking)}


def get_booking(booking_id):
    """
    Get a single booking by its id.

    Returns:
        Booking dict or None if not found
    """
    booking = _find_booking(booking_id)
    return _booking_to_dict(booking) if booking else None


def update_booking(booking_id, **changes):
    """
    Update one or more fields of a booking. Only the given keyword arguments change.

    Example:
        update_booking("9F2C41AB", check_out="2027-03-05", room_names=["Mint", "Aloe"])

    Raises:
        ValueError for unknown fields, a cancelled booking, invalid dates or rooms,
        or a room that is already booked
        mongoengine.ValidationError if a value fails the model's validation

    Returns:
        Updated booking dict or None if the booking was not found
    """
    booking = _find_booking(booking_id)
    if not booking:
        return None

    unknown = set(changes) - UPDATABLE_BOOKING_FIELDS
    if unknown:
        return {"success": False, "reason": "issues in fields"}

    if booking.status == "cancelled":
        return {"success": False, "reason": "A cancelled booking cannot be updated."}

    for field in ("check_in", "check_out"):
        if field in changes:
            changes[field] = _to_date(changes[field])

    if changes.get("check_in", booking.check_in) != booking.check_in and changes["check_in"] < date.today():
        return {"success": False, "reason": "check_in cannot be in the past."}

    if "room_names" in changes:
        changes["room_ids"] = _find_room_ids(changes.pop("room_names"))

    for field, value in changes.items():
        setattr(booking, field, value.strip() if isinstance(value, str) else value)

    # Other edits must keep the price the guest agreed to
    if changes.keys() & {"check_in", "check_out", "room_ids"}:
        _set_stay(booking)

    _save_booking(booking)

    return _booking_to_dict(booking)


def cancel_booking(booking_id):
    """
    Cancel a booking and free its rooms. The booking itself is kept.

    Returns:
        Cancelled booking dict or None if not found
    """
    booking = _find_booking(booking_id)
    if not booking:
        return None

    booking.status = "cancelled"
    booking.room_nights = []
    booking.save()

    return _booking_to_dict(booking)
