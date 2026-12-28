from mongoengine import *
from datetime import datetime
from decimal import Decimal, InvalidOperation

connect(
    host="mongodb://127.0.0.1:27017/timothy?directConnection=true&serverSelectionTimeoutMS=2000&appName=mongosh+2.7.0"
)


class DawaRooms(Document):
    id = SequenceField(primary_key=True)
    room_name = StringField(required=True, unique=True)
    floor = StringField(
        choices=["ground_floor", "first_floor"],
        required=True
    )
    description = StringField(default="")
    images = ListField(StringField())
    price_per_night = Decimal128Field(min_value=0)
    max_guests = IntField(min_value=1)
    is_bookable = BooleanField(default=True)
    is_active = BooleanField(default=True)

    created_at = DateTimeField(default=datetime.utcnow)
    updated_at = DateTimeField(default=datetime.utcnow)

    meta = {
        "collection": "dawa_rooms"
    }

    def save(self, *args, **kwargs):
        self.updated_at = datetime.utcnow()
        return super().save(*args, **kwargs)


# ============================================================
# ROOM FUNCTIONS
# ============================================================
UPDATABLE_ROOM_FIELDS = {
    "room_name",
    "floor",
    "description",
    "images",
    "price_per_night",
    "max_guests",
    "is_bookable",
    "is_active",
}


def _to_decimal(value):
    """Convert a price (int, float, str or Decimal) to Decimal without float rounding."""
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid price: {value!r}")


def _room_to_dict(room):
    return {
        "id": room.id,
        "room_name": room.room_name,
        "floor": room.floor,
        "description": room.description,
        "images": list(room.images or []),
        "price_per_night": str(room.price_per_night) if room.price_per_night is not None else None,
        "max_guests": room.max_guests,
        "is_bookable": room.is_bookable,
        "is_active": room.is_active,
        "created_at": room.created_at.isoformat() if room.created_at else None,
        "updated_at": room.updated_at.isoformat() if room.updated_at else None,
    }


def create_room(
    room_name,
    floor,
    description="",
    images=None,
    price_per_night=None,
    max_guests=None,
    is_bookable=True,
    is_active=True,
):
    """
    Create a new room.

    Raises:
        ValueError if room_name is empty or already exists
        mongoengine.ValidationError if floor, price or max_guests is invalid

    Returns:
        The created room as a dict
    """
    room_name = (room_name or "").strip()
    if not room_name:
        raise ValueError("room_name is required.")

    if DawaRooms.objects(room_name=room_name).first():
        raise ValueError(f"A room named '{room_name}' already exists.")

    room = DawaRooms(
        room_name=room_name,
        floor=floor,
        description=description or "",
        images=list(images or []),
        price_per_night=_to_decimal(price_per_night),
        max_guests=max_guests,
        is_bookable=is_bookable,
        is_active=is_active,
    )
    room.save()

    return _room_to_dict(room)


def get_room(room_id):
    """
    Get a single room by its id.

    Returns:
        Room dict or None if not found
    """
    room = DawaRooms.objects(id=room_id).first()
    return _room_to_dict(room) if room else None


def get_room_by_name(room_name):
    """
    Get a single room by its exact name.

    Returns:
        Room dict or None if not found
    """
    room = DawaRooms.objects(room_name=room_name).first()
    return _room_to_dict(room) if room else None


def get_all_rooms(floor=None, bookable_only=False, include_inactive=False):
    """
    List rooms, ordered by id.

    Args:
        floor: only return rooms on this floor ("ground_floor" / "first_floor")
        bookable_only: only return rooms with is_bookable=True
        include_inactive: also return rooms with is_active=False

    Returns:
        List of room dicts
    """
    rooms = DawaRooms.objects()

    if floor is not None:
        rooms = rooms.filter(floor=floor)

    if bookable_only:
        rooms = rooms.filter(is_bookable=True)

    if not include_inactive:
        rooms = rooms.filter(is_active=True)

    return [_room_to_dict(room) for room in rooms.order_by("id")]


def update_room(room_id, **changes):
    """
    Update one or more fields of a room. Only the given keyword arguments change.

    Example:
        update_room(3, price_per_night=120, is_bookable=False)

    Raises:
        ValueError for unknown fields, a duplicate room_name, or an invalid price
        mongoengine.ValidationError if a value fails the model's validation

    Returns:
        Updated room dict or None if the room was not found
    """
    room = DawaRooms.objects(id=room_id).first()
    if not room:
        return None

    unknown = set(changes) - UPDATABLE_ROOM_FIELDS
    if unknown:
        raise ValueError(f"Unknown room field(s): {', '.join(sorted(unknown))}")

    if "room_name" in changes:
        new_name = (changes["room_name"] or "").strip()
        if not new_name:
            raise ValueError("room_name cannot be empty.")
        if DawaRooms.objects(room_name=new_name, id__ne=room_id).first():
            raise ValueError(f"A room named '{new_name}' already exists.")
        changes["room_name"] = new_name

    if "price_per_night" in changes:
        changes["price_per_night"] = _to_decimal(changes["price_per_night"])

    if "images" in changes:
        changes["images"] = list(changes["images"] or [])

    for field, value in changes.items():
        setattr(room, field, value)

    room.save()

    return _room_to_dict(room)


def set_room_bookable(room_id, is_bookable):
    """
    Turn bookings for a room on or off.

    Returns:
        Updated room dict or None if not found
    """
    return update_room(room_id, is_bookable=bool(is_bookable))


def set_room_active(room_id, is_active):
    """
    Activate or deactivate a room (soft delete). Inactive rooms are hidden
    from get_all_rooms() unless include_inactive=True.

    Returns:
        Updated room dict or None if not found
    """
    return update_room(room_id, is_active=bool(is_active))


def add_room_image(room_id, image_url):
    """
    Add an image URL to a room. Duplicates are ignored.

    Returns:
        Updated room dict or None if not found
    """
    room = DawaRooms.objects(id=room_id).first()
    if not room:
        return None

    if image_url and image_url not in room.images:
        room.images.append(image_url)
        room.save()

    return _room_to_dict(room)


def remove_room_image(room_id, image_url):
    """
    Remove an image URL from a room.

    Returns:
        Updated room dict or None if the room was not found
    """
    room = DawaRooms.objects(id=room_id).first()
    if not room:
        return None

    if image_url in room.images:
        room.images.remove(image_url)
        room.save()

    return _room_to_dict(room)


def delete_room(room_id):
    """
    Permanently delete a room. Use set_room_active(room_id, False) to hide it instead.

    Returns:
        True if deleted
        False if the room was not found
    """
    room = DawaRooms.objects(id=room_id).first()
    if not room:
        return False

    room.delete()
    return True


