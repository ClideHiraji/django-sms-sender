"""Covers the test cases from the assignment (Step 6). The provider is mocked, so no real SMS is sent."""
import urllib.error
from unittest.mock import patch

from django.test import TestCase, override_settings

from .models import Contact, SmsMessage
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
        self.assertContains(response, "Waiting for your TextBee phone to send it")
        # Never claims delivery up front: the screen starts in the "pending" state and waits for TextBee
        self.assertContains(response, 'data-state="pending"')
        self.assertContains(response, "Sending…")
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
    def test_emoji_count_double_like_the_phone_network(self, mock_send):
        # 40 emoji = 80 UTF-16 units = more than one SMS, even though it is only 40 "characters"
        self.assertContains(self.post({**VALID, "message": "😀" * 40}), "at most 70 characters")
        mock_send.assert_not_called()
        self.post({**VALID, "message": "ă" * 70})  # non-GSM but one unit each: fits exactly
        mock_send.assert_called_once()

    @patch("sms_app.views.send_sms", return_value={})
    def test_newlines_count_once_like_the_browser_counter(self, mock_send):
        # The browser posts newlines as CRLF; the counter showed 160, so the server must agree
        self.post({**VALID, "message": "a" * 80 + "\r\n" + "b" * 79})
        mock_send.assert_called_once_with("+639171234567", "a" * 80 + "\n" + "b" * 79)

    @patch("sms_app.views.send_sms", return_value={})
    def test_pasted_byte_order_mark_is_dropped(self, mock_send):
        self.post({**VALID, "message": "\ufeff" + "a" * 100})  # JS trim() drops it, so the counter showed 100/160
        mock_send.assert_called_once_with("+639171234567", "a" * 100)

    @patch("sms_app.views.send_sms", return_value={})
    def test_plain_message_allows_160(self, mock_send):
        self.post({**VALID, "message": "a" * 160})
        mock_send.assert_called_once()

    @patch("urllib.request.urlopen")
    def test_non_json_success_body_does_not_crash(self, mock_open):
        mock_open.return_value.__enter__.return_value.read.return_value = b"OK"
        self.assertContains(self.post(VALID), "Waiting for your TextBee phone to send it")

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
        self.assertContains(response, "Waiting for your TextBee phone")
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
        self.assertContains(self.client.get("/history/"), '<a href="/history/" aria-current="page"><span style="view-transition-name: seg-history">History</span></a>', html=True)

    @patch("sms_app.views.send_sms", side_effect=SmsError("boom"))
    def test_history_shows_attempts(self, _):
        self.post(VALID)
        self.assertContains(self.client.get("/history/"), "+63 917 123 4567")

    def test_history_groups_messages_into_threads_by_number(self):
        for number, text in [("+639171234567", "first"), ("+639180000000", "other"), ("+639171234567", "second")]:
            SmsMessage.objects.create(recipient=number, message=text, status="submitted")
        threads = self.client.get("/history/").context["threads"]
        # Most recently messaged number first; its thread reads oldest to newest, like a chat
        self.assertEqual([t["latest"].recipient for t in threads], ["+639171234567", "+639180000000"])
        self.assertEqual([m.message for m in threads[0]["messages"]], ["first", "second"])
        self.assertEqual([t["open"] for t in threads], [True, False])  # newest is still sending, so it opens

    def test_finished_threads_start_closed_unless_just_sent(self):
        a = SmsMessage.objects.create(recipient="+639171234567", message="a", status="submitted", provider_status="delivered")
        SmsMessage.objects.create(recipient="+639180000000", message="b", status="failed")
        self.assertEqual([t["open"] for t in self.client.get("/history/").context["threads"]], [False, False])
        self.assertEqual([t["open"] for t in self.client.get(f"/history/?new={a.pk}").context["threads"]], [False, True])


    def test_history_search_and_status_filter(self):
        SmsMessage.objects.create(recipient="+639171234567", message="Meeting at 5", status="submitted", provider_status="delivered")
        SmsMessage.objects.create(recipient="+639180000000", message="Lunch?", status="failed", detail="boom")

        def shown(query):
            threads = self.client.get("/history/" + query).context["threads"]
            return sorted(m.message for t in threads for m in t["messages"])

        self.assertEqual(shown("?q=0917 123"), ["Meeting at 5"])  # local format finds +63 numbers
        self.assertEqual(shown("?q=%2B63918"), ["Lunch?"])
        self.assertEqual(shown("?q=lunch"), ["Lunch?"])
        self.assertEqual(shown("?status=delivered"), ["Meeting at 5"])
        self.assertEqual(shown("?status=failed"), ["Lunch?"])
        self.assertEqual(shown("?status=bogus"), ["Lunch?", "Meeting at 5"])  # unknown filter is ignored
        self.assertEqual(shown("?q=0"), [])  # a lone 0 doesn't match every number
        self.assertEqual(shown("?q=63917"), ["Meeting at 5"])
        self.assertEqual(shown("?q=Room 4"), [])  # text with a digit is not a number search
        self.assertContains(self.client.get("/history/?q=nothing"), "No messages match")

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

    def test_identical_messages_to_one_number_get_their_own_status(self):
        from datetime import timedelta

        from .tracking import refresh_statuses

        first, second = self.make(), self.make()
        SmsMessage.objects.filter(pk=second.pk).update(created_at=first.created_at + timedelta(seconds=40))
        first.refresh_from_db(); second.refresh_from_db()
        remotes = [  # TextBee lists newest first
            self.remote(second, smsBatch="b2", status="delivered"),
            self.remote(first, smsBatch="b1", status="failed", errorMessage="No load."),
        ]
        for order in ([first, second], [second, first]):  # the result must not depend on list order
            SmsMessage.objects.update(provider_ref="", provider_status="pending")
            for m in order:
                m.refresh_from_db()
            with patch("sms_app.tracking.fetch_sent_messages", return_value=remotes):
                refresh_statuses(order)
            first.refresh_from_db(); second.refresh_from_db()
            self.assertEqual((first.provider_ref, first.provider_status), ("b1", "failed"))
            self.assertEqual((second.provider_ref, second.provider_status), ("b2", "delivered"))

    def test_record_owned_by_another_message_is_not_reused(self):
        from datetime import timedelta

        from .tracking import refresh_statuses

        for first_ref in ("b1", ""):  # first already linked to b1, or both still waiting with no id
            SmsMessage.objects.all().delete()
            first = self.make(provider_ref=first_ref)
            second = self.make()
            SmsMessage.objects.filter(pk=second.pk).update(created_at=first.created_at + timedelta(seconds=40))
            first.refresh_from_db(); second.refresh_from_db()
            only_first = [self.remote(first, smsBatch="b1", status="failed")]  # second isn't listed yet
            with patch("sms_app.tracking.fetch_sent_messages", return_value=only_first):
                refresh_statuses([first, second])
            second.refresh_from_db()
            self.assertEqual((second.provider_ref, second.provider_status), ("", "pending"))

    def test_known_batch_id_never_falls_back_to_text_matching(self):
        from .tracking import refresh_statuses

        known, fresh = self.make(provider_ref="x-gone"), self.make()
        remotes = [self.remote(fresh, smsBatch="y", status="failed")]  # "x-gone" isn't listed
        for order in ([known, fresh], [fresh, known]):
            SmsMessage.objects.filter(pk=fresh.pk).update(provider_ref="", provider_status="pending")
            SmsMessage.objects.filter(pk=known.pk).update(provider_status="pending")
            for m in order:
                m.refresh_from_db()
            with patch("sms_app.tracking.fetch_sent_messages", return_value=remotes):
                refresh_statuses(order)
            known.refresh_from_db(); fresh.refresh_from_db()
            self.assertEqual(known.provider_status, "pending")
            self.assertEqual((fresh.provider_ref, fresh.provider_status), ("y", "failed"))

    def test_remote_time_without_zone_is_skipped_not_a_crash(self):
        sms = self.make()
        remote = self.remote(sms, smsBatch="z", status="delivered")
        remote["createdAt"] = remote["createdAt"].replace("Z", "")
        with patch("sms_app.tracking.fetch_sent_messages", return_value=[remote]):
            self.assertEqual(self.client.get("/history/").status_code, 200)

    def test_message_older_than_a_week_stops_spinning(self):
        from datetime import timedelta

        sms = self.make()
        SmsMessage.objects.filter(pk=sms.pk).update(created_at=sms.created_at - timedelta(days=8))
        with patch("sms_app.tracking.fetch_sent_messages") as fetch:
            response = self.client.get("/history/")
        fetch.assert_not_called()  # no point asking TextBee anymore
        self.assertContains(response, "No delivery report")
        self.assertContains(response, 'data-tracking="false"')
        self.assertEqual([t["open"] for t in response.context["threads"]], [False])
        self.assertEqual(self.client.get("/history/?status=sending").context["threads"], [])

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

    def test_android_error_code_gets_short_reason(self):
        sms = self.make()
        remote = self.remote(sms, status="failed", errorName="GENERIC_FAILURE", errorMessage="A long explanation. More text.")
        with patch("sms_app.tracking.fetch_sent_messages", return_value=[remote]):
            self.assertContains(self.client.get("/history/"), "Not sent. Check the SIM&#x27;s load and signal.")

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

    def test_live_search_skips_textbee(self):
        self.make()
        with patch("sms_app.tracking.fetch_sent_messages") as fetch:
            response = self.client.get("/history/?q=Hel", headers={"X-Live-Search": "1"})
        fetch.assert_not_called()
        self.assertContains(response, 'id="results"')
        self.assertContains(response, "Hello")

    def test_status_endpoint_ignores_odd_ids(self):
        response = self.client.get("/status/?ids=%C2%B2,99999999999999999999999,abc")
        self.assertEqual(response.json(), {})

    def test_status_endpoint_returns_updated_pill(self):
        sms = self.make(provider_ref="batch-1")
        with patch("sms_app.tracking.fetch_sent_messages", return_value=[self.remote(sms, status="delivered")]):
            data = self.client.get(f"/status/?ids={sms.pk},abc").json()
        self.assertIn("Delivered", data[str(sms.pk)])
        self.assertIn('data-tracking="false"', data[str(sms.pk)])

    def test_result_screen_follows_final_status(self):
        sms = self.make(provider_ref="batch-1")
        session = self.client.session
        session["sent_id"] = sms.pk
        session.save()
        self.assertContains(self.client.get("/"), 'data-state="pending"')
        with patch("sms_app.tracking.fetch_sent_messages", return_value=[self.remote(sms, status="failed", errorMessage="No load.")]):
            pill = self.client.get(f"/status/?ids={sms.pk}").json()[str(sms.pk)]
        self.assertIn('data-state="failed"', pill)
        self.assertIn("No load.", pill)


@patch("sms_app.tracking.fetch_sent_messages", return_value=[])  # never call TextBee from tests
class ContactTests(TestCase):
    def add(self, name="Juan dela Cruz", phone="0917 123 4567"):
        return self.client.post("/contacts/", {"name": name, "phone": phone}, follow=True)

    def test_add_contact_normalizes_number(self, _):
        response = self.add(phone="+63 917-123-4567")
        self.assertContains(response, "Saved Juan dela Cruz.")
        self.assertEqual(Contact.objects.get().phone, "+639171234567")

    def test_invalid_number_and_empty_name_rejected(self, _):
        self.assertContains(self.add(phone="12345"), "Invalid phone number")
        self.assertContains(self.add(name="   "), "Please enter a name")
        self.assertFalse(Contact.objects.exists())

    def test_duplicate_number_rejected(self, _):
        self.add()
        self.assertContains(self.add(name="Someone else", phone="09171234567"), "You already saved this number")
        self.assertEqual(Contact.objects.count(), 1)

    def test_edit_contact(self, _):
        self.add()
        c = Contact.objects.get()
        self.assertContains(self.client.get(f"/contacts/{c.pk}/edit/"), 'value="917 123 4567"')
        response = self.client.post(f"/contacts/{c.pk}/edit/", {"name": "Juan C.", "phone": "9181234567"}, follow=True)
        self.assertContains(response, "Updated Juan C.")
        c.refresh_from_db()
        self.assertEqual((c.name, c.phone), ("Juan C.", "+639181234567"))

    def test_delete_contact_keeps_messages(self, _):
        self.add()
        SmsMessage.objects.create(recipient="+639171234567", message="Hi", status="failed")
        c = Contact.objects.get()
        self.assertEqual(self.client.get(f"/contacts/{c.pk}/delete/").status_code, 405)  # never on a plain link
        self.client.post(f"/contacts/{c.pk}/delete/")
        self.assertFalse(Contact.objects.exists())
        self.assertEqual(SmsMessage.objects.count(), 1)

    def test_search_contacts(self, _):
        self.add(name="Pedro Reyes")  # not "Juan dela Cruz": that is the form's placeholder text
        self.add(name="Maria Santos", phone="9998887777")
        response = self.client.get("/contacts/?q=maria")
        self.assertContains(response, "Maria Santos")
        self.assertNotContains(response, "Pedro Reyes")
        self.assertContains(self.client.get("/contacts/?q=0917"), "Pedro Reyes")

    def test_history_shows_name_and_searches_by_it(self, _):
        self.add()
        SmsMessage.objects.create(recipient="+639171234567", message="Hello", status="failed")
        self.assertContains(self.client.get("/history/"), "Juan dela Cruz")
        self.assertContains(self.client.get("/history/?q=juan"), "Hello")

    def test_send_page_offers_contacts_and_prefills_from_link(self, _):
        self.add()
        self.assertContains(self.client.get("/"), '<option value="917 123 4567"><span class="pick-name">Juan dela Cruz</span>')
        self.assertContains(self.client.get("/?to=639171234567"), 'value="917 123 4567"')
        self.assertNotContains(self.client.get("/?to=abc"), 'value="abc"')

    def test_quick_save_from_sent_popup(self, _):
        data = {"name": "Ana", "phone": "+63 917 123 4567"}  # what the pop-up's hidden field posts
        response = self.client.post("/contacts/", data, HTTP_X_QUICK_SAVE="1")
        self.assertEqual(response.json(), {"name": "Ana", "local": "917 123 4567", "initials": "A"})
        again = self.client.post("/contacts/", data, HTTP_X_QUICK_SAVE="1")
        self.assertEqual(again.status_code, 400)
        self.assertIn("You already saved this number", again.json()["errors"]["phone"][0])

    @override_settings(TEXTBEE_API_KEY="test-key", TEXTBEE_DEVICE_ID="test-device")
    @patch("sms_app.views.send_sms", return_value={"data": {"success": True}})
    def test_sent_popup_offers_save_only_for_new_numbers(self, _send, _fetch):
        sent = self.client.post("/", VALID, follow=True)
        self.assertContains(sent, 'class="quick-save"')
        self.add()
        sent = self.client.post("/", VALID, follow=True)
        self.assertNotContains(sent, 'class="quick-save"')
        self.assertContains(sent, "<dd>Juan dela Cruz</dd>")

    def test_history_offers_save_only_for_unsaved_numbers(self, _):
        SmsMessage.objects.create(recipient="+639171234567", message="Hi", status="failed")
        self.assertContains(self.client.get("/history/"), 'class="quick-save thread-save"')
        self.add()
        self.assertNotContains(self.client.get("/history/"), 'class="quick-save thread-save"')

    def test_failed_popup_shows_reason(self, _):
        sms = SmsMessage.objects.create(recipient="+639171234567", message="Hi", status="submitted",
                                        provider_status="failed", provider_detail="Invalid number or no load.")
        session = self.client.session; session["sent_id"] = sms.pk; session.save()
        self.assertContains(self.client.get("/"), 'class="sent-reason">Invalid number or no load.</span>')

    def test_send_page_picker_without_contacts_links_to_add(self, _):
        page = self.client.get("/")
        self.assertContains(page, 'id="contact-pick"')
        self.assertContains(page, "No contacts yet")
