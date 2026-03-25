from django.urls import path

from . import views

app_name = "checkout"

urlpatterns = [
    path("", views.step_phone, name="step_phone"),
    path("card", views.step_card, name="step_card"),
    path("waiting", views.waiting, name="waiting"),
    path("success", views.success, name="success"),
    path("error", views.error, name="error"),
    path("contact", views.contact, name="contact"),
    path("api/payment/verify/", views.verify_payment, name="verify_payment"),
    path("api/payment/status/<tx_id>/", views.payment_status, name="payment-status")
]

