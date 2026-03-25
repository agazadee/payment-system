from django.contrib import admin

from .models import Card, Transaction


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = ("id", "card_number", "created_at")
    search_fields = ("card_number",)
    ordering = ("-created_at",)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "transaction_uuid",
        "phone",
        "amount",
        "currency",
        "status",
        "card",
        "created_at",
    )
    search_fields = ("transaction_uuid", "phone", "card__card_number")
    list_filter = ("status", "currency", "created_at")
    ordering = ("-created_at",)
