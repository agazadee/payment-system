import uuid

from django.db import models


def generate_transaction_code() -> str:
    return uuid.uuid4().hex[:16].upper()


class Card(models.Model):
    card_number = models.CharField(max_length=16, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.card_number


class Transaction(models.Model):
    class Status(models.TextChoices):
        UNKNOWN = "unknown", "Unknown"
        CONFIRMED = "confirmed", "Confirmed"
        PENDING = "pending", "Pending"

    transaction_uuid = models.CharField(
        max_length=16, unique=True, default=generate_transaction_code, editable=False
    )
    phone = models.CharField(max_length=32)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    card = models.ForeignKey(Card, on_delete=models.PROTECT, related_name="transactions")
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.CONFIRMED
    )
    account_code = models.CharField(max_length=255, verbose_name="Account no",
                                    null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.transaction_uuid} | {self.amount} {self.currency} | {self.status}"
