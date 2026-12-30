from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Room


class RoomSerializer(serializers.ModelSerializer):
    availability_status = serializers.ChoiceField(
        choices=["open", "paused"],
        required=False,
    )
    images = serializers.ListField(
        child=serializers.CharField(max_length=1000, allow_blank=False),
        required=False,
    )
    active_bookings_count = serializers.SerializerMethodField()
    is_occupied_today = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = (
            "id",
            "room_name",
            "floor",
            "description",
            "images",
            "price_per_night",
            "max_guests",
            "is_bookable",
            "availability_status",
            "is_active",
            "active_bookings_count",
            "is_occupied_today",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "active_bookings_count", "is_occupied_today", "created_at", "updated_at")

    @extend_schema_field(serializers.IntegerField())
    def get_active_bookings_count(self, obj: Room) -> int:
        # Use annotated value if present to avoid N+1 queries
        annotated = getattr(obj, "active_bookings_count", None)
        if annotated is not None:
            return int(annotated)
        return (
            obj.occupied_nights.filter(night__gte=timezone.localdate())
            .values("booking_id")
            .distinct()
            .count()
        )

    @extend_schema_field(serializers.BooleanField())
    def get_is_occupied_today(self, obj: Room) -> bool:
        annotated = getattr(obj, "is_occupied_today", None)
        if annotated is not None:
            return bool(annotated)
        return obj.occupied_nights.filter(night=timezone.localdate()).exists()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["availability_status"] = "open" if instance.is_bookable else "paused"
        return data

    def validate_room_name(self, value: str) -> str:
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Room name cannot be empty.")
        qs = Room.objects.filter(room_name__iexact=name)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(f"A room named '{name}' already exists.")
        return name

    def validate_price_per_night(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError("Price per night cannot be negative.")
        return value

    def validate_max_guests(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError("Max guests must be at least 1.")
        return value

    def validate_images(self, value: list[str]) -> list[str]:
        return [str(v).strip() for v in value if str(v).strip()]

    def validate(self, attrs):
        availability_status = attrs.pop("availability_status", None)
        if availability_status is not None:
            attrs["is_bookable"] = availability_status == "open"
        return attrs


class RoomAvailabilitySerializer(serializers.Serializer):
    availability_status = serializers.ChoiceField(choices=["open", "paused"], required=False)
    is_bookable = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if "availability_status" not in attrs and "is_bookable" not in attrs:
            raise serializers.ValidationError("Provide either 'availability_status' or 'is_bookable'.")
        if "availability_status" in attrs:
            attrs["is_bookable"] = attrs["availability_status"] == "open"
        return attrs


class RoomImageUploadSerializer(serializers.Serializer):
    image = serializers.ImageField(required=False)
    images = serializers.ListField(
        child=serializers.ImageField(),
        required=False,
        allow_empty=False,
    )


class RoomImageRemoveSerializer(serializers.Serializer):
    image_url = serializers.CharField(max_length=1000, required=True)


def room_to_dict(room: Room) -> dict:
    return {
        "id": room.id,
        "room_name": room.room_name,
        "floor": room.floor,
        "description": room.description,
        "images": list(room.images or []),
        "price_per_night": f"{room.price_per_night:.2f}" if room.price_per_night is not None else None,
        "max_guests": room.max_guests,
        "is_bookable": room.is_bookable,
        "availability_status": room.availability_status,
        "is_active": room.is_active,
        "created_at": room.created_at.isoformat() if room.created_at else None,
        "updated_at": room.updated_at.isoformat() if room.updated_at else None,
    }
