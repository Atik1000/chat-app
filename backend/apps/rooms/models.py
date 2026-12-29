from django.core.validators import MinValueValidator
from django.db import models


class Room(models.Model):
    class Floor(models.TextChoices):
        GROUND_FLOOR = "ground_floor", "Ground Floor"
        FIRST_FLOOR = "first_floor", "First Floor"

    room_name = models.CharField(max_length=120, unique=True)
    floor = models.CharField(max_length=32, choices=Floor.choices)
    description = models.TextField(blank=True, default="")
    images = models.JSONField(default=list, blank=True)
    price_per_night = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    max_guests = models.PositiveIntegerField(default=2, validators=[MinValueValidator(1)])
    is_bookable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "dawa_rooms"
        ordering = ["id"]
        indexes = [
            models.Index(fields=["is_active", "is_bookable"], name="rooms_active_bookable_idx"),
            models.Index(fields=["floor"], name="rooms_floor_idx"),
        ]

    @property
    def availability_status(self) -> str:
        return "open" if self.is_bookable else "paused"

    def save(self, *args, **kwargs):
        if self.room_name:
            self.room_name = self.room_name.strip()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.room_name} ({self.get_floor_display()})"
