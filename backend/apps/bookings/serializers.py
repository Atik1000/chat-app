from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.rooms.serializers import RoomSerializer

from .models import Booking


class BookingReadSerializer(serializers.ModelSerializer):
    room_ids = serializers.SerializerMethodField()
    room_names = serializers.SerializerMethodField()
    rooms = RoomSerializer(many=True, read_only=True)
    nights = serializers.IntegerField(source="nights_count", read_only=True)
    created_by_admin_name = serializers.SerializerMethodField()
    whatsapp_number = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = (
            "id",
            "booked_by_user_id",
            "whatsapp_number",
            "created_by_admin_id",
            "created_by_admin_name",
            "source",
            "guest_name",
            "contact_number",
            "check_in",
            "check_out",
            "nights",
            "adults",
            "children",
            "room_ids",
            "room_names",
            "rooms",
            "special_requests",
            "dining_preferences",
            "allergies",
            "total_price",
            "status",
            "created_at",
            "updated_at",
        )

    @extend_schema_field(serializers.ListField(child=serializers.IntegerField()))
    def get_room_ids(self, obj: Booking) -> list[int]:
        return [r.id for r in obj.rooms.all()]

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_room_names(self, obj: Booking) -> list[str]:
        return [r.room_name for r in obj.rooms.all()]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_created_by_admin_name(self, obj: Booking) -> str | None:
        return obj.created_by_admin.name if obj.created_by_admin else None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_whatsapp_number(self, obj: Booking) -> str | None:
        return obj.booked_by_user.wp_number if obj.booked_by_user else None


class BookingWriteSerializer(serializers.Serializer):
    guest_name = serializers.CharField(max_length=150)
    contact_number = serializers.CharField(max_length=50)
    check_in = serializers.DateField()
    check_out = serializers.DateField()
    adults = serializers.IntegerField(min_value=1)
    children = serializers.IntegerField(min_value=0, default=0)
    room_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=False,
    )
    room_names = serializers.ListField(
        child=serializers.CharField(max_length=120),
        required=False,
        allow_empty=False,
    )
    special_requests = serializers.CharField(required=False, allow_blank=True, default="")
    dining_preferences = serializers.CharField(required=False, allow_blank=True, default="")
    allergies = serializers.CharField(required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(
        choices=Booking.Status.choices,
        required=False,
        default=Booking.Status.OPEN,
    )

    def validate(self, attrs):
        if not self.partial:
            if not attrs.get("room_ids") and not attrs.get("room_names"):
                raise serializers.ValidationError("Provide either 'room_ids' or 'room_names'.")
            if attrs["check_out"] <= attrs["check_in"]:
                raise serializers.ValidationError({"check_out": "check_out must be after check_in."})
        return attrs
