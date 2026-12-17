from datetime import timedelta

from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class SmsMessage(models.Model):
    """One sending attempt. 'submitted' means the provider accepted it, NOT that it was delivered."""

    STATUS_CHOICES = [("submitted", "Submitted to provider"), ("failed", "Failed")]

    recipient = models.CharField(max_length=20)
    message = models.TextField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    detail = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # What happened after submission, as reported back by the TextBee phone
    provider_ref = models.CharField(max_length=64, blank=True)  # TextBee batch id
    provider_status = models.CharField(max_length=20, blank=True)  # pending / sent / delivered / failed
    provider_detail = models.CharField(max_length=255, blank=True)  # failure reason from the phone

    class Meta:
        ordering = ["-created_at"]

    FINAL_STATES = ("delivered", "failed")
    TRACK_FOR = timedelta(days=7)  # after this we stop asking TextBee and stop showing a spinner

    @property
    def is_tracking(self):
        """Still waiting to hear whether the phone delivered it."""
        return (
            self.status == "submitted"
            and self.provider_status not in self.FINAL_STATES
            and timezone.now() - self.created_at <= self.TRACK_FOR
        )

    @property
    def delivery(self):
        """(kind, label) for the status pill. kind is ok / fail / wait / neutral."""
        if self.status == "failed":
            return "fail", "Not sent"
        if self.provider_status not in self.FINAL_STATES and not self.is_tracking:
            return "neutral", "No delivery report"  # gave up waiting; TextBee never said
        return {
            "delivered": ("ok", "Delivered"),
            "failed": ("fail", "Failed on phone"),
            "sent": ("wait", "Sent, awaiting delivery"),
            "pending": ("wait", "Sending…"),
        }.get(self.provider_status, ("neutral", "Submitted to provider"))

    @property
    def state(self):
        """One word for the result screen: submitted / pending / sent / delivered / failed."""
        if self.status == "failed":
            return "failed"
        return self.provider_status or "submitted"

    @property
    def failure_reason(self):
        return self.detail if self.status == "failed" else self.provider_detail

    @property
    def display_recipient(self):
        """+639171234567 -> +63 917 123 4567 (the way people read it)."""
        r = self.recipient
        if r.startswith("+63") and len(r) == 13:
            return f"+63 {r[3:6]} {r[6:9]} {r[9:]}"
        return r

    def __str__(self):
        return f"{self.recipient} ({self.status})"


class Contact(models.Model):
    """A saved recipient. Messages keep their own number, so deleting a contact never touches history."""

    name = models.CharField(max_length=60)
    phone = models.CharField(max_length=13, unique=True)  # +639XXXXXXXXX, same form SmsMessage.recipient uses
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = [Lower("name")]

    @property
    def display_phone(self):
        p = self.phone
        return f"+63 {p[3:6]} {p[6:9]} {p[9:]}" if p.startswith("+63") and len(p) == 13 else p

    @property
    def local_phone(self):
        """917 123 4567: what goes in the Send form after the fixed +63."""
        return self.display_phone[4:]

    @property
    def initials(self):
        parts = self.name.split()
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    def __str__(self):
        return f"{self.name} ({self.phone})"
