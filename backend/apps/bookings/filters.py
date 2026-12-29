from django_filters import rest_framework as filters

from .models import Booking


class BookingFilter(filters.FilterSet):
    check_in_from = filters.DateFilter(field_name="check_in", lookup_expr="gte")
    check_in_to = filters.DateFilter(field_name="check_in", lookup_expr="lte")

    class Meta:
        model = Booking
        fields = ["status", "source", "check_in", "check_out"]
