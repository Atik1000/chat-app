import csv
import logging
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.db.models import Count, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce, TruncDate, TruncMonth
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.models import Booking, BookingRoomNight
from apps.bookings.serializers import BookingReadSerializer
from apps.hotel.models import HotelProfile
from apps.rooms.models import Room

from .models import WhatsAppMessage, WhatsAppTemplate, WhatsAppUser
from .serializers import (
    AdminSendMessageSerializer,
    AutoBotStatusResponseSerializer,
    AutoBotToggleSerializer,
    DashboardReportSerializer,
    DashboardStatsSerializer,
    GenericSuccessSerializer,
    LastMessageTimeframeSerializer,
    SendTemplateSerializer,
    WhatsAppConfigSerializer,
    WhatsAppMessageSerializer,
    WhatsAppTemplateSerializer,
    WhatsAppUserSerializer,
)
from .services.repository import (
    add_message_id,
    check_if_last_message_within_timeframe,
    clear_message_history,
    get_message_history,
    store_message,
    store_user,
    turn_off_auto_bot,
    turn_on_auto_bot,
)
from .services.whatsapp_api import (
    create_media_payload,
    download_whatsapp_media,
    extract_message_fields,
    is_inbound_message_event,
    save_whatsapp_media,
    send_whatsapp_message,
    whatsapp_auth_headers,
    whatsapp_messages_url,
)
from .tasks import process_webhook

logger = logging.getLogger("whatsapp-bot")


def privacy_page(request):
    path = Path(settings.BASE_DIR) / "static" / "privacy.html"
    return FileResponse(open(path, "rb"), content_type="text/html; charset=utf-8")


def terms_page(request):
    path = Path(settings.BASE_DIR) / "static" / "terms.html"
    return FileResponse(open(path, "rb"), content_type="text/html; charset=utf-8")


class WebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["WhatsApp"],
        parameters=[
            OpenApiParameter("hub.mode", str),
            OpenApiParameter("hub.verify_token", str),
            OpenApiParameter("hub.challenge", str),
        ],
        responses={200: str, 403: str},
    )
    def get(self, request):
        mode = request.query_params.get("hub.mode")
        token = request.query_params.get("hub.verify_token")
        challenge = request.query_params.get("hub.challenge") or ""
        if mode == "subscribe" and token == settings.VERIFY_TOKEN:
            return HttpResponse(challenge, content_type="text/plain", status=200)
        return HttpResponse("Forbidden", content_type="text/plain", status=403)

    @extend_schema(
        tags=["WhatsApp"],
        request=dict,
        responses={200: str},
    )
    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            if not is_inbound_message_event(data):
                return HttpResponse("ok", content_type="text/plain", status=200)

            for entry in data.get("entry", []):
                for change in entry.get("changes", []):
                    value = change.get("value", {})
                    profile_name = None
                    try:
                        profile_name = value["contacts"][0]["profile"]["name"]
                    except Exception:
                        pass

                    messages = value.get("messages")
                    if not messages:
                        continue

                    msg = messages[0]
                    msg_id = msg.get("id")
                    if msg_id and not add_message_id(msg_id):
                        return HttpResponse("okay", content_type="text/plain", status=200)

                    sender = msg.get("from") or msg.get("from_user_id")
                    if not sender:
                        continue

                    _, _, button_msg_id, text_body, media_id, _, _, _ = extract_message_fields(msg)
                    if button_msg_id:
                        text_body = button_msg_id

                    if media_id:
                        try:
                            media_link = download_whatsapp_media(media_id)
                            text_body = f"{text_body}\n{media_link}" if text_body else media_link
                        except Exception as exc:
                            logger.warning("Failed to download WhatsApp media %s: %s", media_id, exc)

                    user = store_user(wp_name=profile_name, wp_number=sender)
                    store_message(wp_number=sender, role="user", content=text_body or "")

                    if user.auto_bot_reply:
                        process_webhook.delay(data)

                    return HttpResponse("okay", content_type="text/plain", status=200)

            return HttpResponse("okay", content_type="text/plain", status=200)
        except Exception as exc:
            logger.exception("Error processing WhatsApp webhook: %s", exc)
            return HttpResponse("okay", content_type="text/plain", status=500)


class AdminSendWhatsAppView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(
        tags=["WhatsApp"],
        request=AdminSendMessageSerializer,
        responses={200: GenericSuccessSerializer},
    )
    def post(self, request):
        serializer = AdminSendMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        wp_number = serializer.validated_data["wp_number"]
        message_type = serializer.validated_data["message_type"]
        message = serializer.validated_data.get("message")
        media_type = serializer.validated_data.get("media_type")
        media = serializer.validated_data.get("media")

        url = whatsapp_messages_url("v26.0")
        headers = whatsapp_auth_headers()

        if message_type == "text":
            if not message:
                return Response({"detail": "Message is required."}, status=status.HTTP_400_BAD_REQUEST)
            payload = {
                "messaging_product": "whatsapp",
                "to": wp_number,
                "type": "text",
                "text": {"body": message.strip()},
            }
            response = send_whatsapp_message(payload, headers, url)
            if not response.get("success", True):
                return Response(
                    {"detail": response.get("response", "Failed to send WhatsApp message.")},
                    status=response.get("status_code", status.HTTP_502_BAD_GATEWAY),
                )
            store_message(wp_number=wp_number, role="admin", content=message)
            return Response({"success": True, "message": "Text message sent successfully."})

        if not media or not media_type:
            return Response(
                {"detail": "Both media and media_type are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            filename = save_whatsapp_media(media, media_type)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        media_url = f"{settings.PUBLIC_BASE_URL}{settings.MEDIA_URL}whatsapp_media/{filename}"
        text_payload, media_payload = create_media_payload(wp_number, media_type, media_url, caption=message)
        if text_payload:
            send_whatsapp_message(text_payload, headers, url)
        media_response = send_whatsapp_message(media_payload, headers, url)
        if not media_response.get("success", True):
            return Response(
                {"detail": media_response.get("response", "Failed to send WhatsApp media message.")},
                status=media_response.get("status_code", status.HTTP_502_BAD_GATEWAY),
            )

        history_content = f"{message}\n{media_url}" if message else media_url
        store_message(wp_number=wp_number, role="admin", content=history_content)
        return Response({
            "success": True,
            "message": "Media message sent successfully.",
            "media_url": media_url,
        })


class WhatsAppConfigView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["WhatsApp"], responses={200: WhatsAppConfigSerializer})
    def get(self, request):
        profile = HotelProfile.get_solo()
        business_number = (
            profile.whatsapp_business_number
            or getattr(settings, "WHATSAPP_BUSINESS_NUMBER", "")
            or "+256 200 904000"
        )
        webhook_url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/webhook"
        credentials_configured = bool(
            settings.ACCESS_TOKEN
            and settings.ACCESS_TOKEN != "YOUR_ACCESS_TOKEN"
            and settings.PHONE_NUMBER_ID
            and settings.PHONE_NUMBER_ID != "YOUR_PHONE_NUMBER_ID"
        )
        deepseek_configured = bool(
            settings.ANTHROPIC_API_KEY and settings.ANTHROPIC_API_KEY != "YOUR_ANTHROPIC_API_KEY"
        )
        verify_token_configured = bool(
            settings.VERIFY_TOKEN and settings.VERIFY_TOKEN != "YOUR_VERIFY_TOKEN"
        )
        return Response({
            "business_number": business_number,
            "graph_version": settings.WHATSAPP_GRAPH_VERSION,
            "webhook_url": webhook_url,
            "credentials_configured": credentials_configured,
            "deepseek_configured": deepseek_configured,
            "verify_token_configured": verify_token_configured,
        })


@extend_schema(tags=["WhatsApp"])
class WhatsAppContactListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = WhatsAppUserSerializer
    search_fields = ["wp_name", "wp_number"]
    ordering_fields = ["last_user_message_datetime", "created_at", "unread_message_count"]

    def get_queryset(self):
        latest_msg = WhatsAppMessage.objects.filter(user=OuterRef("pk")).order_by("-created_at", "-id")
        return (
            WhatsAppUser.objects.annotate(
                last_message_preview=Subquery(latest_msg.values("content")[:1]),
                last_message_role=Subquery(latest_msg.values("role")[:1]),
                last_message_at=Subquery(latest_msg.values("created_at")[:1]),
                messages_count=Count("messages"),
            )
            .order_by(Coalesce("last_message_at", "last_user_message_datetime", "created_at").desc())
        )


class AutoBotToggleView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["WhatsApp"], responses={200: AutoBotStatusResponseSerializer})
    def get(self, request, wp_number: str):
        user = WhatsAppUser.objects.filter(wp_number=wp_number).first()
        if not user:
            return Response({"detail": "Contact not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"wp_number": user.wp_number, "auto_bot_reply": user.auto_bot_reply})

    @extend_schema(
        tags=["WhatsApp"],
        request=AutoBotToggleSerializer,
        responses={200: AutoBotStatusResponseSerializer},
    )
    def post(self, request, wp_number: str):
        serializer = AutoBotToggleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]
        user = turn_on_auto_bot(wp_number) if action == "on" else turn_off_auto_bot(wp_number)
        if not user:
            return Response({"detail": "Contact not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"wp_number": user.wp_number, "auto_bot_reply": user.auto_bot_reply})


class LastMessageTimeframeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["WhatsApp"],
        parameters=[OpenApiParameter("timeframe_minutes", int, required=False)],
        responses={200: LastMessageTimeframeSerializer},
    )
    def get(self, request, wp_number: str):
        try:
            timeframe = int(request.query_params.get("timeframe_minutes", 5))
        except ValueError:
            return Response({"detail": "timeframe_minutes must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        result = check_if_last_message_within_timeframe(wp_number, timeframe)
        if result is None:
            return Response({"detail": "Contact not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "wp_number": wp_number,
            "timeframe_minutes": timeframe,
            "is_within_timeframe": result,
        })


class WhatsAppMessagesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["WhatsApp"], responses={200: WhatsAppMessageSerializer(many=True)})
    def get(self, request, wp_number: str):
        history = get_message_history(wp_number)
        if history is None:
            return Response({"detail": "Contact not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(history)

    @extend_schema(tags=["WhatsApp"], responses={200: GenericSuccessSerializer})
    def delete(self, request, wp_number: str):
        cleared = clear_message_history(wp_number)
        if not cleared:
            return Response({"detail": "Contact not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"success": True, "message": "Message history cleared."})


@extend_schema(tags=["WhatsApp"])
class WhatsAppTemplateListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = WhatsAppTemplateSerializer
    queryset = WhatsAppTemplate.objects.all()


class SendTemplateMessageView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["WhatsApp"],
        request=SendTemplateSerializer,
        responses={200: GenericSuccessSerializer},
    )
    def post(self, request):
        serializer = SendTemplateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        wp_number = serializer.validated_data["wp_number"]
        template_name = serializer.validated_data["template_name"]
        template_language = serializer.validated_data["template_language"]
        template_parameters = serializer.validated_data.get("template_parameters", [])

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": wp_number,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": template_language},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": p} for p in template_parameters],
                    }
                ],
            },
        }
        response = send_whatsapp_message(payload, whatsapp_auth_headers(), whatsapp_messages_url())
        if not response.get("success", True):
            return Response(
                {"detail": response.get("response", "Failed to send template message.")},
                status=response.get("status_code", status.HTTP_502_BAD_GATEWAY),
            )
        store_message(
            wp_number=wp_number,
            role="admin",
            content=f"Template: {template_name}, Parameters: {template_parameters}",
        )
        return Response({"success": True, "message": "Template message sent successfully."})


class DashboardStatsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Dashboard"], responses={200: DashboardStatsSerializer})
    def get(self, request):
        today = timezone.localdate()

        active_rooms = Room.objects.filter(is_active=True)
        rooms_total = active_rooms.count()
        rooms_open = active_rooms.filter(is_bookable=True).count()
        rooms_paused = active_rooms.filter(is_bookable=False).count()

        bookings_qs = Booking.objects.all()
        bookings_total = bookings_qs.count()
        bookings_open = bookings_qs.filter(status=Booking.Status.OPEN).count()
        bookings_confirmed = bookings_qs.filter(status=Booking.Status.CONFIRMED).count()
        bookings_cancelled = bookings_qs.filter(status=Booking.Status.CANCELLED).count()

        revenue = (
            bookings_qs.exclude(status=Booking.Status.CANCELLED)
            .aggregate(total=Sum("total_price"))
            .get("total")
            or Decimal("0.00")
        )

        wa_contacts = WhatsAppUser.objects.count()
        unread_total = WhatsAppUser.objects.aggregate(total=Sum("unread_message_count")).get("total") or 0

        upcoming = (
            Booking.objects.select_related("booked_by_user", "created_by_admin")
            .prefetch_related("rooms")
            .exclude(status=Booking.Status.CANCELLED)
            .filter(check_in__gte=today)
            .order_by("check_in")[:6]
        )
        recent = (
            Booking.objects.select_related("booked_by_user", "created_by_admin")
            .prefetch_related("rooms")
            .order_by("-created_at")[:8]
        )

        data = {
            "rooms_total": rooms_total,
            "rooms_open": rooms_open,
            "rooms_paused": rooms_paused,
            "bookings_total": bookings_total,
            "bookings_open": bookings_open,
            "bookings_confirmed": bookings_confirmed,
            "bookings_cancelled": bookings_cancelled,
            "total_revenue": revenue,
            "whatsapp_contacts": wa_contacts,
            "unread_messages": unread_total,
            "upcoming_check_ins": BookingReadSerializer(upcoming, many=True).data,
            "recent_bookings": BookingReadSerializer(recent, many=True).data,
        }
        return Response(data)


def _filter_bookings_by_days(queryset, days_param: str):
    today = timezone.localdate()
    raw = (days_param or "30").strip().lower()
    if raw == "all":
        return queryset, None, today, "All time"
    try:
        days = int(raw)
        if days <= 0 or days > 3650:
            days = 30
    except ValueError:
        days = 30
    start_date = today - timedelta(days=days - 1)
    return queryset.filter(created_at__date__gte=start_date), start_date, today, f"Last {days} days"


class DashboardReportsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Dashboard"],
        parameters=[
            OpenApiParameter("days", str, required=False, description="Number of days: 30, 90, 365, or all"),
        ],
        responses={200: DashboardReportSerializer},
    )
    def get(self, request):
        days_param = request.query_params.get("days", "30")
        qs, start_date, today, range_label = _filter_bookings_by_days(
            Booking.objects.prefetch_related("rooms"),
            days_param,
        )

        active_qs = qs.exclude(status=Booking.Status.CANCELLED)
        confirmed_qs = qs.filter(status=Booking.Status.CONFIRMED)
        open_qs = qs.filter(status=Booking.Status.OPEN)
        cancelled_qs = qs.filter(status=Booking.Status.CANCELLED)

        bookings_total = qs.count()
        bookings_confirmed = confirmed_qs.count()
        bookings_open = open_qs.count()
        bookings_cancelled = cancelled_qs.count()
        active_count = bookings_confirmed + bookings_open

        total_revenue = active_qs.aggregate(total=Sum("total_price")).get("total") or Decimal("0.00")
        confirmed_revenue = confirmed_qs.aggregate(total=Sum("total_price")).get("total") or Decimal("0.00")
        open_revenue = open_qs.aggregate(total=Sum("total_price")).get("total") or Decimal("0.00")

        cancellation_rate = round((bookings_cancelled / bookings_total) * 100, 1) if bookings_total else 0.0
        avg_booking_value = (
            (total_revenue / active_count).quantize(Decimal("0.01")) if active_count else Decimal("0.00")
        )

        total_nights_stays = 0
        for bk in active_qs.only("check_in", "check_out"):
            total_nights_stays += max((bk.check_out - bk.check_in).days, 0)
        average_nights = round(total_nights_stays / active_count, 1) if active_count else 0.0

        # Room-night occupancy in the selected period
        rooms_qs = Room.objects.filter(is_active=True).order_by("id")
        rooms_count = rooms_qs.count()
        nights_qs = BookingRoomNight.objects.all()
        if start_date is not None:
            nights_qs = nights_qs.filter(night__gte=start_date, night__lte=today)
            period_days = max((today - start_date).days + 1, 1)
        else:
            period_days = 30
        total_room_nights = nights_qs.count()
        capacity_nights = rooms_count * period_days
        occupancy_rate = round(min((total_room_nights / capacity_nights) * 100, 100.0), 1) if capacity_nights else 0.0

        # Trend series (daily for <= 31 days, monthly otherwise)
        use_daily = start_date is not None and (today - start_date).days <= 31
        trunc_fn = TruncDate("created_at") if use_daily else TruncMonth("created_at")
        grouped = (
            qs.annotate(period=trunc_fn)
            .values("period")
            .annotate(
                bookings=Count("id"),
                cancelled=Count("id", filter=Q(status=Booking.Status.CANCELLED)),
                revenue=Sum("total_price", filter=~Q(status=Booking.Status.CANCELLED)),
            )
            .order_by("period")
        )
        trend = [
            {
                "period": row["period"].strftime("%b %d") if use_daily else row["period"].strftime("%b %Y"),
                "revenue": row["revenue"] or Decimal("0.00"),
                "bookings": row["bookings"],
                "cancelled": row["cancelled"],
            }
            for row in grouped
            if row["period"] is not None
        ]

        # Breakdown by source (whatsapp vs manual)
        by_source = []
        for source_val in (Booking.Source.WHATSAPP, Booking.Source.MANUAL):
            src_qs = qs.filter(source=source_val)
            src_rev = (
                src_qs.exclude(status=Booking.Status.CANCELLED)
                .aggregate(total=Sum("total_price"))
                .get("total")
                or Decimal("0.00")
            )
            by_source.append({
                "source": source_val,
                "count": src_qs.count(),
                "revenue": src_rev,
            })

        # Room performance
        room_perf_map: dict[int, dict] = {
            r.id: {
                "room_id": r.id,
                "room_name": r.room_name,
                "floor": r.floor,
                "availability_status": "open" if r.is_bookable else "paused",
                "bookings_count": 0,
                "nights_booked": 0,
                "revenue": Decimal("0.00"),
            }
            for r in rooms_qs
        }
        for bk in active_qs:
            nights_count = max((bk.check_out - bk.check_in).days, 0)
            for room in bk.rooms.all():
                entry = room_perf_map.get(room.id)
                if not entry:
                    continue
                entry["bookings_count"] += 1
                entry["nights_booked"] += nights_count
                if room.price_per_night is not None:
                    entry["revenue"] += (room.price_per_night * nights_count).quantize(Decimal("0.01"))

        room_performance = sorted(
            room_perf_map.values(),
            key=lambda x: (x["revenue"], x["nights_booked"]),
            reverse=True,
        )

        return Response({
            "range_label": range_label,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": today.isoformat(),
            "total_revenue": total_revenue,
            "confirmed_revenue": confirmed_revenue,
            "open_revenue": open_revenue,
            "bookings_total": bookings_total,
            "bookings_confirmed": bookings_confirmed,
            "bookings_open": bookings_open,
            "bookings_cancelled": bookings_cancelled,
            "cancellation_rate": cancellation_rate,
            "average_booking_value": avg_booking_value,
            "average_nights": average_nights,
            "total_room_nights": total_room_nights,
            "occupancy_rate": occupancy_rate,
            "trend": trend,
            "by_source": by_source,
            "room_performance": room_performance,
        })


class DashboardReportExportCSVView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Dashboard"],
        parameters=[
            OpenApiParameter("days", str, required=False),
            OpenApiParameter("status", str, required=False),
            OpenApiParameter("source", str, required=False),
        ],
        responses={200: bytes},
    )
    def get(self, request):
        days_param = request.query_params.get("days", "all")
        qs, _, today, _ = _filter_bookings_by_days(
            Booking.objects.prefetch_related("rooms").order_by("-created_at"),
            days_param,
        )
        status_filter = request.query_params.get("status", "").strip()
        if status_filter in Booking.Status.values:
            qs = qs.filter(status=status_filter)
        source_filter = request.query_params.get("source", "").strip()
        if source_filter in Booking.Source.values:
            qs = qs.filter(source=source_filter)

        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="dawa-village-report-{today.isoformat()}.csv"'

        writer = csv.writer(response)
        writer.writerow([
            "Booking ID",
            "Guest Name",
            "Contact Number",
            "Check-in",
            "Check-out",
            "Nights",
            "Adults",
            "Children",
            "Rooms",
            "Source",
            "Status",
            "Total Price (USD)",
            "Created At",
        ])

        total_active_revenue = Decimal("0.00")
        for bk in qs:
            if bk.status != Booking.Status.CANCELLED and bk.total_price is not None:
                total_active_revenue += bk.total_price
            writer.writerow([
                bk.id,
                bk.guest_name,
                bk.contact_number,
                bk.check_in.isoformat(),
                bk.check_out.isoformat(),
                bk.nights_count,
                bk.adults,
                bk.children,
                ", ".join(r.room_name for r in bk.rooms.all()),
                bk.source,
                bk.status,
                f"{bk.total_price:.2f}" if bk.total_price is not None else "",
                bk.created_at.strftime("%Y-%m-%d %H:%M"),
            ])

        writer.writerow([])
        writer.writerow(["Total Active Revenue (excl. cancelled)", f"{total_active_revenue:.2f}"])
        return response
