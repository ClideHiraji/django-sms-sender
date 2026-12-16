"""Covers the test cases from the assignment (Step 6). The provider is mocked, so no real SMS is sent."""
import urllib.error
from unittest.mock import patch

from django.test import TestCase, override_settings

from .models import SmsMessage
from .sms_provider import SmsError

VALID = {"recipient": "09171234567", "message": "Hello from Django"}


@override_settings(TEXTBEE_API_KEY="test-key", TEXTBEE_DEVICE_ID="test-device")
class SendSmsTests(TestCase):
    def setUp(self):
        # Never call the real TextBee status API from tests
        patcher = patch("sms_app.tracking.fetch_sent_messages", return_value=[])
        self.fetch = patcher.start()
        self.addCleanup(patcher.stop)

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

    @patch("sms_app.views.send_sms", return_value={})
    def test_local_format_with_spaces_accepted(self, mock_send):
        for number in ["917 123 4567", "9171234567", "+63 917 123 4567", "639171234567"]:
            self.post({**VALID, "recipient": number})
            mock_send.assert_called_with("+639171234567", "Hello from Django")

    @patch("sms_app.views.send_sms")
    def test_must_start_with_9_and_have_10_digits(self, mock_send):
        for bad in ["817 123 4567", "917 123 456", "917 123 45678", "abc"]:
            self.assertContains(self.post({**VALID, "recipient": bad}), "Invalid phone number")
        mock_send.assert_not_called()

    def test_form_shows_plus63_prefix(self):
        response = self.client.get("/")
        self.assertContains(response, '<span class="prefix" aria-hidden="true">+63</span>', html=True)
        self.assertContains(response, 'inputmode="numeric"')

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

    @patch("sms_app.views.send_sms", return_value={})
    def test_sql_injection_in_message_is_stored_as_plain_text(self, mock_send):
        payload = "hi'); DROP TABLE sms_app_smsmessage; --"
        self.post({**VALID, "message": payload})
        self.assertEqual(SmsMessage.objects.get().message, payload)  # saved literally, table still exists
        self.post({**VALID, "message": "' OR '1'='1"})
        self.assertEqual(SmsMessage.objects.count(), 2)

    @patch("sms_app.views.send_sms")
    def test_sql_injection_in_phone_is_rejected(self, mock_send):
        self.assertContains(self.post({**VALID, "recipient": "9171234567' OR '1'='1"}), "Invalid phone number")
        mock_send.assert_not_called()
        self.assertEqual(SmsMessage.objects.count(), 0)

    @patch("sms_app.views.send_sms", return_value={})
    def test_html_in_message_is_escaped_in_history(self, mock_send):
        self.post({**VALID, "message": "<script>alert(1)</script>"})
        response = self.client.get("/history/")
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")

    @patch("sms_app.views.send_sms", return_value={})
    def test_success_state_after_send(self, mock_send):
        response = self.post(VALID)
        self.assertContains(response, 'id="sent-state"')
        self.assertContains(response, "Message submitted")
        self.assertContains(response, "+63 917 123 4567")
        self.assertContains(response, 'value="917 123 4567"')  # "Send another" keeps the number
        # Shown once: a refresh returns to a clean compose form
        self.assertNotContains(self.client.get("/"), 'id="sent-state"')

    @patch("sms_app.views.send_sms", side_effect=SmsError("Could not reach the SMS provider."))
    def test_failure_keeps_what_was_typed(self, _):
        response = self.post(VALID)
        self.assertContains(response, "Message not sent")
        self.assertContains(response, 'role="alert"')
        self.assertContains(response, "Hello from Django</textarea>")

    def test_history_empty_state_links_to_send(self):
        response = self.client.get("/history/")
        self.assertContains(response, "No messages yet")
        self.assertContains(response, "Send your first message")

    def test_nav_marks_current_page(self):
        self.assertContains(self.client.get("/history/"), '<a href="/history/" aria-current="page">History</a>', html=True)

    @patch("sms_app.views.send_sms", side_effect=SmsError("boom"))
    def test_history_shows_attempts(self, _):
        self.post(VALID)
        self.assertContains(self.client.get("/history/"), "+63 917 123 4567")


@override_settings(TEXTBEE_API_KEY="test-key", TEXTBEE_DEVICE_ID="test-device")
class DeliveryTrackingTests(TestCase):
    def remote(self, sms, **extra):
        return {
            "smsBatch": "batch-1",
            "recipient": sms.recipient,
            "message": sms.message,
            "createdAt": sms.created_at.isoformat().replace("+00:00", "Z"),
            **extra,
        }

    def make(self, **kw):
        return SmsMessage.objects.create(
            **{"recipient": "+639171234567", "message": "Hello", "status": "submitted", "provider_status": "pending", **kw}
        )

    def test_batch_id_is_found_in_send_response(self):
        from .sms_provider import find_batch_id

        self.assertEqual(find_batch_id({"data": {"success": True, "smsBatchId": "abc"}}), "abc")
        self.assertIsNone(find_batch_id({"data": {"success": True}}))

    @patch("sms_app.views.send_sms", return_value={"data": {"smsBatchId": "batch-9"}})
    @patch("sms_app.tracking.fetch_sent_messages", return_value=[])
    def test_send_stores_batch_id_and_starts_tracking(self, *_):
        self.client.post("/", {"recipient": "9171234567", "message": "Hi"})
        sms = SmsMessage.objects.get()
        self.assertEqual((sms.provider_ref, sms.provider_status), ("batch-9", "pending"))

    def test_delivered_status_shown_in_history(self):
        sms = self.make(provider_ref="batch-1")
        with patch("sms_app.tracking.fetch_sent_messages", return_value=[self.remote(sms, status="delivered")]):
            self.assertContains(self.client.get("/history/"), "Delivered")
        sms.refresh_from_db()
        self.assertEqual(sms.provider_status, "delivered")

    def test_failure_on_phone_matched_without_batch_id(self):
        sms = self.make()
        remote = self.remote(sms, smsBatch="other", status="failed", errorMessage="No SMS credit on the SIM.")
        remote["recipient"] = "09171234567"  # TextBee may store the local format
        with patch("sms_app.tracking.fetch_sent_messages", return_value=[remote]):
            response = self.client.get("/history/")
        self.assertContains(response, "Failed on phone")
        self.assertContains(response, "No SMS credit on the SIM.")

    def test_different_message_is_not_matched(self):
        sms = self.make()
        with patch("sms_app.tracking.fetch_sent_messages", return_value=[self.remote(sms, smsBatch="x", message="Other", status="failed")]):
            self.client.get("/history/")
        sms.refresh_from_db()
        self.assertEqual(sms.provider_status, "pending")

    def test_finished_messages_are_not_rechecked(self):
        self.make(provider_status="delivered")
        with patch("sms_app.tracking.fetch_sent_messages") as fetch:
            self.client.get("/history/")
        fetch.assert_not_called()

    def test_provider_unreachable_shows_notice(self):
        self.make()
        with patch("sms_app.tracking.fetch_sent_messages", side_effect=SmsError("down")):
            self.assertContains(self.client.get("/history/"), "Couldn't reach TextBee")

    def test_status_endpoint_returns_updated_pill(self):
        sms = self.make(provider_ref="batch-1")
        with patch("sms_app.tracking.fetch_sent_messages", return_value=[self.remote(sms, status="delivered")]):
            data = self.client.get(f"/status/?ids={sms.pk},abc").json()
        self.assertIn("Delivered", data[str(sms.pk)])
        self.assertIn('data-tracking="false"', data[str(sms.pk)])
