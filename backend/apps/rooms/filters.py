from django_filters import rest_framework as filters

from .models import Room


class RoomFilter(filters.FilterSet):
    availability_status = filters.CharFilter(method="filter_availability_status")

    class Meta:
        model = Room
        fields = ["floor", "is_bookable", "is_active"]

    def filter_availability_status(self, queryset, name, value):
        val = (value or "").strip().lower()
        if val == "open":
            return queryset.filter(is_bookable=True)
        if val == "paused":
            return queryset.filter(is_bookable=False)
        return queryset
