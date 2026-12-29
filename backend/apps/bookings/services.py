from datetime import date, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.rooms.models import Room
from apps.rooms.serializers import room_to_dict

from .models import Booking, BookingRoomNight

UPDATABLE_BOT_FIELDS = {
    "guest_name",
    "contact_number",
    "check_in",
    "check_out",
    "adults",
    "children",
    "room_names",
    "room_ids",
    "special_requests",
    "dining_preferences",
    "allergies",
}


def _to_date(value) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except (ValueError, TypeError):
        raise ValueError(f"Invalid date: {value!r}. Use YYYY-MM-DD.")


def _nights(check_in: date, check_out: date) -> list[date]:
    if check_out <= check_in:
        raise ValueError("check_out must be after check_in.")
    return [check_in + timedelta(days=n) for n in range((check_out - check_in).days)]


def _today_kampala() -> date:
    return timezone.localdate()


def booking_to_dict(booking: Booking) -> dict:
    rooms = list(booking.rooms.all().order_by("id"))
    return {
        "id": booking.id,
        "booked_by_user_id": booking.booked_by_user_id,
        "created_by_admin_id": booking.created_by_admin_id,
        "source": booking.source,
        "guest_name": booking.guest_name,
        "contact_number": booking.contact_number,
        "check_in": booking.check_in.isoformat(),
        "check_out": booking.check_out.isoformat(),
        "nights": booking.nights_count,
        "adults": booking.adults,
        "children": booking.children,
        "room_ids": [r.id for r in rooms],
        "room_names": [r.room_name for r in rooms],
        "special_requests": booking.special_requests,
        "dining_preferences": booking.dining_preferences,
        "allergies": booking.allergies,
        "total_price": f"{booking.total_price:.2f}" if booking.total_price is not None else None,
        "status": booking.status,
        "created_at": booking.created_at.isoformat() if booking.created_at else None,
        "updated_at": booking.updated_at.isoformat() if booking.updated_at else None,
    }


def resolve_rooms(room_names=None, room_ids=None) -> list[Room]:
    """Resolve active and bookable (open) rooms from room_names or room_ids."""
    selected: list[Room] = []
    seen_ids: set[int] = set()

    if room_ids:
        for rid in room_ids:
            room = Room.objects.filter(id=rid, is_active=True, is_bookable=True).first()
            if not room:
                raise ValueError(f"Room with id '{rid}' does not exist or is currently paused.")
            if room.id not in seen_ids:
                selected.append(room)
                seen_ids.add(room.id)
    elif room_names:
        if isinstance(room_names, str):
            room_names = [room_names]
        for name in room_names:
            clean = str(name).strip()
            room = Room.objects.filter(room_name__iexact=clean, is_active=True, is_bookable=True).first()
            if not room:
                raise ValueError(f"Room '{clean}' does not exist or is currently paused.")
            if room.id not in seen_ids:
                selected.append(room)
                seen_ids.add(room.id)

    if not selected:
        raise ValueError("At least one room is required.")
    return selected


def calculate_total_price(rooms: list[Room], nights_count: int) -> Decimal | None:
    prices = [r.price_per_night for r in rooms]
    if any(p is None for p in prices):
        return None
    total = sum(prices, Decimal("0.00")) * nights_count
    return total.quantize(Decimal("0.01"))


def get_available_rooms(check_in, check_out, exclude_booking_id: str | None = None) -> list[dict]:
    ci = _to_date(check_in)
    co = _to_date(check_out)
    nights = _nights(ci, co)
    if nights[0] < _today_kampala():
        raise ValueError("check_in cannot be in the past.")

    occupied_qs = BookingRoomNight.objects.filter(night__in=nights)
    if exclude_booking_id:
        occupied_qs = occupied_qs.exclude(booking_id=str(exclude_booking_id).strip().upper())
    occupied_room_ids = set(occupied_qs.values_list("room_id", flat=True))

    rooms = Room.objects.filter(is_active=True, is_bookable=True).exclude(id__in=occupied_room_ids).order_by("id")
    return [room_to_dict(r) for r in rooms]


def get_available_room_objects(check_in, check_out, exclude_booking_id: str | None = None):
    ci = _to_date(check_in)
    co = _to_date(check_out)
    nights = _nights(ci, co)
    if nights[0] < _today_kampala():
        raise ValueError("check_in cannot be in the past.")

    occupied_qs = BookingRoomNight.objects.filter(night__in=nights)
    if exclude_booking_id:
        occupied_qs = occupied_qs.exclude(booking_id=str(exclude_booking_id).strip().upper())
    occupied_room_ids = set(occupied_qs.values_list("room_id", flat=True))

    return Room.objects.filter(is_active=True, is_bookable=True).exclude(id__in=occupied_room_ids).order_by("id")


def create_booking(
    guest_name,
    contact_number,
    check_in,
    check_out,
    adults,
    room_names=None,
    room_ids=None,
    children=0,
    special_requests="",
    dining_preferences="",
    allergies="",
    booked_by_user=None,
    created_by_admin=None,
    source=Booking.Source.WHATSAPP,
    status=Booking.Status.OPEN,
    reject_past: bool = True,
) -> dict:
    try:
        ci = _to_date(check_in)
        co = _to_date(check_out)
        nights = _nights(ci, co)
        if reject_past and ci < _today_kampala():
            return {"success": False, "reason": "check_in cannot be in the past."}

        clean_name = (guest_name or "").strip()
        clean_contact = str(contact_number or "").strip()
        if not clean_name:
            return {"success": False, "reason": "guest_name is required."}
        if not clean_contact:
            return {"success": False, "reason": "contact_number is required."}

        adults_int = int(adults)
        children_int = int(children or 0)
        if adults_int < 1:
            return {"success": False, "reason": "adults must be at least 1."}
        if children_int < 0:
            return {"success": False, "reason": "children cannot be negative."}

        if status not in Booking.Status.values:
            return {"success": False, "reason": f"Invalid status: {status!r}."}

        selected_rooms = resolve_rooms(room_names=room_names, room_ids=room_ids)

        max_capacity = sum(r.max_guests for r in selected_rooms)
        if adults_int + children_int > max_capacity:
            return {
                "success": False,
                "reason": (
                    f"Guest count ({adults_int + children_int}) exceeds the selected rooms' "
                    f"combined capacity of {max_capacity} guests."
                ),
            }

        with transaction.atomic():
            if status != Booking.Status.CANCELLED:
                taken_ids = set(
                    BookingRoomNight.objects.filter(
                        room_id__in=[r.id for r in selected_rooms],
                        night__in=nights,
                    ).values_list("room_id", flat=True)
                )
                if taken_ids:
                    taken_names = ", ".join(r.room_name for r in selected_rooms if r.id in taken_ids)
                    return {
                        "success": False,
                        "reason": f"Already booked for these dates: {taken_names}.",
                    }

            total_price = calculate_total_price(selected_rooms, len(nights))
            booking = Booking.objects.create(
                booked_by_user=booked_by_user,
                created_by_admin=created_by_admin,
                source=source,
                guest_name=clean_name,
                contact_number=clean_contact,
                check_in=ci,
                check_out=co,
                adults=adults_int,
                children=children_int,
                special_requests=(special_requests or "").strip(),
                dining_preferences=(dining_preferences or "").strip(),
                allergies=(allergies or "").strip(),
                total_price=total_price,
                status=status,
            )
            booking.rooms.set(selected_rooms)

            if status != Booking.Status.CANCELLED:
                BookingRoomNight.objects.bulk_create(
                    [
                        BookingRoomNight(booking=booking, room=room, night=night)
                        for room in selected_rooms
                        for night in nights
                    ]
                )

        booking = Booking.objects.prefetch_related("rooms").get(pk=booking.pk)
        return {"success": True, "booking_data": booking_to_dict(booking), "booking": booking}

    except IntegrityError:
        return {
            "success": False,
            "reason": "One or more of the rooms are already booked for these dates.",
        }
    except (ValueError, TypeError) as exc:
        return {"success": False, "reason": str(exc)}


def get_booking(booking_id: str) -> dict | None:
    if not booking_id:
        return None
    booking = (
        Booking.objects.prefetch_related("rooms")
        .filter(id=str(booking_id).strip().upper())
        .first()
    )
    return booking_to_dict(booking) if booking else None


def update_booking(booking_id: str, allow_status_change: bool = False, **changes) -> dict | None:
    if not booking_id:
        return None
    booking = Booking.objects.prefetch_related("rooms").filter(id=str(booking_id).strip().upper()).first()
    if not booking:
        return None

    allowed = set(UPDATABLE_BOT_FIELDS)
    if allow_status_change:
        allowed.add("status")
    unknown = set(changes) - allowed
    if unknown:
        return {"success": False, "reason": f"Unknown field(s): {', '.join(sorted(unknown))}."}

    if booking.status == Booking.Status.CANCELLED and not allow_status_change:
        return {"success": False, "reason": "A cancelled booking cannot be updated."}

    new_check_in = _to_date(changes["check_in"]) if "check_in" in changes else booking.check_in
    new_check_out = _to_date(changes["check_out"]) if "check_out" in changes else booking.check_out
    if "check_in" in changes and new_check_in != booking.check_in and new_check_in < _today_kampala():
        return {"success": False, "reason": "check_in cannot be in the past."}

    nights = _nights(new_check_in, new_check_out)

    stay_changed = False
    new_rooms = list(booking.rooms.all().order_by("id"))
    if "room_ids" in changes or "room_names" in changes:
        new_rooms = resolve_rooms(
            room_names=changes.get("room_names"),
            room_ids=changes.get("room_ids"),
        )
        stay_changed = True
    if "check_in" in changes or "check_out" in changes:
        stay_changed = True

    new_status = changes.get("status", booking.status)
    if new_status not in Booking.Status.values:
        return {"success": False, "reason": f"Invalid status: {new_status!r}."}
    status_changed = new_status != booking.status

    new_adults = int(changes["adults"]) if "adults" in changes else booking.adults
    new_children = int(changes["children"] or 0) if "children" in changes else booking.children
    if new_adults < 1:
        return {"success": False, "reason": "adults must be at least 1."}
    if new_children < 0:
        return {"success": False, "reason": "children cannot be negative."}
    if ("adults" in changes or "children" in changes or "room_ids" in changes or "room_names" in changes):
        max_capacity = sum(r.max_guests for r in new_rooms)
        if new_adults + new_children > max_capacity:
            return {
                "success": False,
                "reason": (
                    f"Guest count ({new_adults + new_children}) exceeds the selected rooms' "
                    f"combined capacity of {max_capacity} guests."
                ),
            }

    try:
        with transaction.atomic():
            if "guest_name" in changes:
                name = str(changes["guest_name"] or "").strip()
                if not name:
                    return {"success": False, "reason": "guest_name cannot be empty."}
                booking.guest_name = name
            if "contact_number" in changes:
                contact = str(changes["contact_number"] or "").strip()
                if not contact:
                    return {"success": False, "reason": "contact_number cannot be empty."}
                booking.contact_number = contact
            if "adults" in changes:
                adults_int = int(changes["adults"])
                if adults_int < 1:
                    return {"success": False, "reason": "adults must be at least 1."}
                booking.adults = adults_int
            if "children" in changes:
                children_int = int(changes["children"] or 0)
                if children_int < 0:
                    return {"success": False, "reason": "children cannot be negative."}
                booking.children = children_int
            for text_field in ("special_requests", "dining_preferences", "allergies"):
                if text_field in changes:
                    setattr(booking, text_field, str(changes[text_field] or "").strip())

            booking.check_in = new_check_in
            booking.check_out = new_check_out
            booking.status = new_status

            if stay_changed:
                booking.total_price = calculate_total_price(new_rooms, len(nights))

            if stay_changed or status_changed:
                # Release old locks first inside the atomic transaction
                booking.occupied_nights.all().delete()
                if new_status != Booking.Status.CANCELLED:
                    conflict_ids = set(
                        BookingRoomNight.objects.filter(
                            room_id__in=[r.id for r in new_rooms],
                            night__in=nights,
                        )
                        .exclude(booking=booking)
                        .values_list("room_id", flat=True)
                    )
                    if conflict_ids:
                        conflict_names = ", ".join(r.room_name for r in new_rooms if r.id in conflict_ids)
                        raise ValueError(f"Already booked for these dates: {conflict_names}.")

                    BookingRoomNight.objects.bulk_create(
                        [
                            BookingRoomNight(booking=booking, room=room, night=night)
                            for room in new_rooms
                            for night in nights
                        ]
                    )

            booking.save()
            if "room_ids" in changes or "room_names" in changes:
                booking.rooms.set(new_rooms)

    except IntegrityError:
        return {
            "success": False,
            "reason": "One or more of the rooms are already booked for these dates.",
        }

    booking = Booking.objects.prefetch_related("rooms").get(pk=booking.pk)
    return {"success": True, "booking_data": booking_to_dict(booking), "booking": booking}


def cancel_booking(booking_id: str) -> dict | None:
    if not booking_id:
        return None
    with transaction.atomic():
        booking = Booking.objects.prefetch_related("rooms").filter(id=str(booking_id).strip().upper()).first()
        if not booking:
            return None
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status", "updated_at"])
        booking.occupied_nights.all().delete()
    return booking_to_dict(booking)


def delete_booking(booking_id: str) -> bool:
    with transaction.atomic():
        booking = Booking.objects.filter(id=str(booking_id).strip().upper()).first()
        if not booking:
            return False
        booking.delete()
        return True
