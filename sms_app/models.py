from django.db import models


class SmsMessage(models.Model):
    """One sending attempt. 'submitted' means the provider accepted it, NOT that it was delivered."""

    STATUS_CHOICES = [("submitted", "Submitted to provider"), ("failed", "Failed")]

    recipient = models.CharField(max_length=20)
    message = models.TextField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    detail = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.recipient} ({self.status})"
