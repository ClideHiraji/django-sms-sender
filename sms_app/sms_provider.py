"""TextBee SMS gateway client: https://textbee.dev"""
import json
import urllib.error
import urllib.request

from django.conf import settings

API_URL = "https://api.textbee.dev/api/v1/gateway/devices/{device_id}/send-sms"


class SmsError(Exception):
    """Raised with a user-safe message (never contains the API key)."""


def send_sms(recipient, message):
    if not settings.TEXTBEE_API_KEY or not settings.TEXTBEE_DEVICE_ID:
        raise SmsError("SMS provider is not configured. Set TEXTBEE_API_KEY and TEXTBEE_DEVICE_ID in .env.")

    request = urllib.request.Request(
        API_URL.format(device_id=settings.TEXTBEE_DEVICE_ID),
        data=json.dumps({"recipients": [recipient], "message": message}).encode(),
        headers={"x-api-key": settings.TEXTBEE_API_KEY, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise SmsError("The SMS provider rejected the API credentials. Check your API key and device ID.")
        if e.code == 404:
            raise SmsError("The SMS device was not found. Check TEXTBEE_DEVICE_ID.")
        raise SmsError(f"The SMS provider rejected the message (HTTP {e.code}).")
    except (urllib.error.URLError, TimeoutError):
        raise SmsError("Could not reach the SMS provider. Check your internet connection and try again.")
    try:
        return json.loads(body or b"{}")
    except ValueError:
        return {}  # 2xx means the provider accepted it; a non-JSON body shouldn't crash the page
