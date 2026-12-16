from django.db import models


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

    @property
    def is_tracking(self):
        """Still waiting to hear whether the phone delivered it."""
        return self.status == "submitted" and self.provider_status not in self.FINAL_STATES

    @property
    def delivery(self):
        """(kind, label) for the status pill. kind is ok / fail / wait / neutral."""
        if self.status == "failed":
            return "fail", "Not sent"
        return {
            "delivered": ("ok", "Delivered"),
            "failed": ("fail", "Failed on phone"),
            "sent": ("wait", "Sent, awaiting delivery"),
            "pending": ("wait", "Sending…"),
        }.get(self.provider_status, ("neutral", "Submitted to provider"))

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
