from django.contrib import admin

from .models import Booking, BookingRoomNight


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "guest_name", "contact_number", "check_in", "check_out", "status", "source", "total_price")
    list_filter = ("status", "source", "check_in")
    search_fields = ("id", "guest_name", "contact_number")


@admin.register(BookingRoomNight)
class BookingRoomNightAdmin(admin.ModelAdmin):
    list_display = ("booking", "room", "night")
    list_filter = ("night", "room")
