"""Covers the test cases from the assignment (Step 6). The provider is mocked, so no real SMS is sent."""
import urllib.error
from unittest.mock import patch

from django.test import TestCase, override_settings

from .models import SmsMessage
from .sms_provider import SmsError

VALID = {"recipient": "09171234567", "message": "Hello from Django"}


@override_settings(TEXTBEE_API_KEY="test-key", TEXTBEE_DEVICE_ID="test-device")
class SendSmsTests(TestCase):
    def post(self, data):
        return self.client.post("/", data, follow=True)

    @patch("sms_app.views.send_sms", return_value={"data": {"success": True}})
    def test_valid_input_is_submitted(self, mock_send):
        response = self.post(VALID)
        mock_send.assert_called_once_with("+639171234567", "Hello from Django")
        self.assertContains(response, "submitted to the SMS provider")
        self.assertNotContains(response, "delivered")  # never claims delivery
        self.assertEqual(SmsMessage.objects.get().status, "submitted")

    @patch("sms_app.views.send_sms")
    def test_empty_phone_rejected(self, mock_send):
        self.assertContains(self.post({**VALID, "recipient": ""}), "enter the recipient")
        mock_send.assert_not_called()

    @patch("sms_app.views.send_sms")
    def test_empty_message_rejected(self, mock_send):
        self.assertContains(self.post({**VALID, "message": "   "}), "Message cannot be empty")
        mock_send.assert_not_called()

    @patch("sms_app.views.send_sms")
    def test_invalid_phone_rejected(self, mock_send):
        for bad in ["12345", "0917123456a", "+1555123456"]:
            self.assertContains(self.post({**VALID, "recipient": bad}), "Invalid phone number")
        mock_send.assert_not_called()

    @override_settings(TEXTBEE_API_KEY="", TEXTBEE_DEVICE_ID="")
    def test_missing_credentials(self):
        self.assertContains(self.post(VALID), "not configured")
        self.assertEqual(SmsMessage.objects.get().status, "failed")

    @patch("urllib.request.urlopen", side_effect=urllib.error.HTTPError("u", 401, "Unauthorized", {}, None))
    def test_wrong_credentials_do_not_leak_key(self, _):
        response = self.post(VALID)
        self.assertContains(response, "rejected the API credentials")
        self.assertNotContains(response, "test-key")

    @patch("urllib.request.urlopen", side_effect=urllib.error.URLError("no network"))
    def test_network_error(self, _):
        self.assertContains(self.post(VALID), "Could not reach the SMS provider")

    @patch("urllib.request.urlopen", side_effect=urllib.error.HTTPError("u", 400, "Bad", {}, None))
    def test_provider_rejection(self, _):
        self.assertContains(self.post(VALID), "rejected the message")

    @patch("sms_app.views.send_sms")
    def test_non_ascii_digits_rejected(self, mock_send):
        self.assertContains(self.post({**VALID, "recipient": "09١٢٣٤٥٦٧٨٩"}), "Invalid phone number")
        mock_send.assert_not_called()

    @patch("sms_app.views.send_sms")
    def test_unicode_message_limited_to_70(self, mock_send):
        self.assertContains(self.post({**VALID, "message": "😀" * 71}), "at most 70 characters")
        mock_send.assert_not_called()

    @patch("sms_app.views.send_sms", return_value={})
    def test_plain_message_allows_160(self, mock_send):
        self.post({**VALID, "message": "a" * 160})
        mock_send.assert_called_once()

    @patch("urllib.request.urlopen")
    def test_non_json_success_body_does_not_crash(self, mock_open):
        mock_open.return_value.__enter__.return_value.read.return_value = b"OK"
        self.assertContains(self.post(VALID), "submitted to the SMS provider")

    @patch("sms_app.views.send_sms", side_effect=SmsError("boom"))
    def test_history_shows_attempts(self, _):
        self.post(VALID)
        self.assertContains(self.client.get("/history/"), "+639171234567")
