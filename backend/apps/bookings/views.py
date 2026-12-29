from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.rooms.serializers import RoomSerializer

from .filters import BookingFilter
from .models import Booking
from .serializers import BookingReadSerializer, BookingWriteSerializer
from .services import cancel_booking, create_booking, get_available_room_objects, update_booking


@extend_schema(tags=["Bookings"])
class BookingViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    lookup_value_regex = r"[A-Za-z0-9]+"
    filterset_class = BookingFilter
    search_fields = ["id", "guest_name", "contact_number", "rooms__room_name"]
    ordering_fields = ["created_at", "check_in", "check_out", "total_price", "status"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return (
            Booking.objects.select_related("booked_by_user", "created_by_admin")
            .prefetch_related("rooms")
            .distinct()
        )

    def get_object(self):
        lookup_value = self.kwargs.get(self.lookup_field, "")
        self.kwargs[self.lookup_field] = str(lookup_value).strip().upper()
        return super().get_object()

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return BookingWriteSerializer
        return BookingReadSerializer

    @extend_schema(
        tags=["Bookings"],
        request=BookingWriteSerializer,
        responses={201: BookingReadSerializer},
    )
    def create(self, request, *args, **kwargs):
        serializer = BookingWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        result = create_booking(
            guest_name=data["guest_name"],
            contact_number=data["contact_number"],
            check_in=data["check_in"],
            check_out=data["check_out"],
            adults=data["adults"],
            children=data.get("children", 0),
            room_ids=data.get("room_ids"),
            room_names=data.get("room_names"),
            special_requests=data.get("special_requests", ""),
            dining_preferences=data.get("dining_preferences", ""),
            allergies=data.get("allergies", ""),
            status=data.get("status", Booking.Status.OPEN),
            created_by_admin=request.user,
            source=Booking.Source.MANUAL,
        )
        if not result["success"]:
            http_status = (
                status.HTTP_409_CONFLICT
                if "already booked" in result["reason"].lower()
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": result["reason"]}, status=http_status)

        booking = self.get_queryset().get(pk=result["booking"].pk)
        return Response(BookingReadSerializer(booking).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=["Bookings"],
        request=BookingWriteSerializer,
        responses={200: BookingReadSerializer},
    )
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = BookingWriteSerializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        try:
            result = update_booking(
                instance.id,
                allow_status_change=True,
                **serializer.validated_data,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        if result is None:
            return Response({"detail": "Booking not found."}, status=status.HTTP_404_NOT_FOUND)
        if not result["success"]:
            http_status = (
                status.HTTP_409_CONFLICT
                if "already booked" in result["reason"].lower()
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": result["reason"]}, status=http_status)

        booking = self.get_queryset().get(pk=instance.pk)
        return Response(BookingReadSerializer(booking).data)

    @extend_schema(
        tags=["Bookings"],
        request=None,
        responses={200: BookingReadSerializer},
    )
    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        instance = self.get_object()
        cancel_booking(instance.id)
        booking = self.get_queryset().get(pk=instance.pk)
        return Response(BookingReadSerializer(booking).data)

    @extend_schema(
        tags=["Bookings"],
        parameters=[
            OpenApiParameter(name="check_in", type=str, required=True, description="YYYY-MM-DD"),
            OpenApiParameter(name="check_out", type=str, required=True, description="YYYY-MM-DD"),
            OpenApiParameter(name="exclude_booking_id", type=str, required=False),
        ],
        responses={200: RoomSerializer(many=True)},
    )
    @action(detail=False, methods=["get"], url_path="available-rooms")
    def available_rooms(self, request):
        check_in = request.query_params.get("check_in")
        check_out = request.query_params.get("check_out")
        exclude_booking_id = request.query_params.get("exclude_booking_id")
        if not check_in or not check_out:
            return Response(
                {"detail": "Both check_in and check_out query parameters are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            rooms = get_available_room_objects(check_in, check_out, exclude_booking_id=exclude_booking_id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(RoomSerializer(rooms, many=True).data)
