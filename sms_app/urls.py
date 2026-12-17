from django.urls import path

from . import views

urlpatterns = [
    path("", views.send_sms_view, name="send_sms"),
    path("history/", views.history_view, name="history"),
    path("status/", views.status_view, name="status"),
    path("contacts/", views.contacts_view, name="contacts"),
    path("contacts/<int:pk>/edit/", views.contacts_view, name="contact_edit"),
    path("contacts/<int:pk>/delete/", views.contact_delete_view, name="contact_delete"),
]
