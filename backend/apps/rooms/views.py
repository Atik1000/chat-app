from datetime import date
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .filters import RoomFilter
from .models import Room
from .serializers import (
    RoomAvailabilitySerializer,
    RoomImageRemoveSerializer,
    RoomImageUploadSerializer,
    RoomSerializer,
)

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB per image


@extend_schema(tags=["Rooms"])
class RoomViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = RoomSerializer
    filterset_class = RoomFilter
    search_fields = ["room_name", "description"]
    ordering_fields = ["id", "room_name", "price_per_night", "max_guests", "created_at"]
    ordering = ["id"]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        return Room.objects.annotate(
            active_bookings_count=Count(
                "occupied_nights__booking_id",
                filter=Q(occupied_nights__night__gte=date.today()),
                distinct=True,
            )
        ).order_by("id")

    @extend_schema(
        tags=["Rooms"],
        request=RoomAvailabilitySerializer,
        responses={200: RoomSerializer},
    )
    @action(detail=True, methods=["patch"], url_path="availability")
    def set_availability(self, request, pk=None):
        room = self.get_object()
        serializer = RoomAvailabilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        room.is_bookable = serializer.validated_data["is_bookable"]
        room.save(update_fields=["is_bookable", "updated_at"])
        return Response(self.get_serializer(room).data)

    @extend_schema(
        tags=["Rooms"],
        request=RoomImageUploadSerializer,
        responses={200: RoomSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="upload-image",
        parser_classes=[MultiPartParser, FormParser],
    )
    def upload_image(self, request, pk=None):
        """Upload one (`image`) or multiple (`images`) photos for a room (JPG/PNG/WebP, max 5 MB each)."""
        room = self.get_object()
        files = list(request.FILES.getlist("images"))
        if not files and "image" in request.FILES:
            files = [request.FILES["image"]]

        if not files:
            return Response(
                {"detail": "Provide at least one image file in 'image' or 'images'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate all files before writing any to disk
        for uploaded in files:
            ext = Path(uploaded.name).suffix.lower()
            if ext not in ALLOWED_IMAGE_EXTENSIONS:
                return Response(
                    {"detail": f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if uploaded.size > MAX_IMAGE_SIZE_BYTES:
                return Response(
                    {"detail": f"Image '{uploaded.name}' exceeds the 5 MB size limit."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        target_dir = Path(settings.MEDIA_ROOT) / "room_images"
        target_dir.mkdir(parents=True, exist_ok=True)

        images = list(room.images or [])
        for uploaded in files:
            ext = Path(uploaded.name).suffix.lower()
            filename = f"{uuid4().hex}{ext}"
            file_path = target_dir / filename
            with open(file_path, "wb") as destination:
                for chunk in uploaded.chunks():
                    destination.write(chunk)
            images.append(f"{settings.MEDIA_URL}room_images/{filename}")

        room.images = images
        room.save(update_fields=["images", "updated_at"])
        return Response(self.get_serializer(room).data)

    @extend_schema(
        tags=["Rooms"],
        request=RoomImageRemoveSerializer,
        responses={200: RoomSerializer},
    )
    @action(detail=True, methods=["post"], url_path="remove-image")
    def remove_image(self, request, pk=None):
        """Remove a specific image URL from a room and delete the local file if stored under MEDIA_ROOT/room_images."""
        room = self.get_object()
        serializer = RoomImageRemoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        image_url = serializer.validated_data["image_url"].strip()

        images = list(room.images or [])
        if image_url not in images:
            return Response({"detail": "Image not found on this room."}, status=status.HTTP_404_NOT_FOUND)

        images = [img for img in images if img != image_url]
        room.images = images
        room.save(update_fields=["images", "updated_at"])

        # Safely clean up locally uploaded file (prevent path traversal)
        prefix = f"{settings.MEDIA_URL}room_images/"
        if image_url.startswith(prefix):
            room_images_dir = (Path(settings.MEDIA_ROOT) / "room_images").resolve()
            candidate = (room_images_dir / Path(image_url[len(prefix):]).name).resolve()
            if candidate.parent == room_images_dir and candidate.is_file():
                try:
                    candidate.unlink()
                except OSError:
                    pass

        return Response(self.get_serializer(room).data)

    def destroy(self, request, *args, **kwargs):
        room = self.get_object()
        if room.occupied_nights.exists():
            return Response(
                {"detail": "Cannot delete this room because it has active (non-cancelled) bookings. Pause or cancel those bookings first."},
                status=status.HTTP_409_CONFLICT,
            )
        room.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
