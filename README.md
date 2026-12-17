# Padala: Django SMS Sender

*Padala* is Filipino for "send".

IT 120 – Integrative Programming and Technologies, Laboratory Assignment (individual submission).

A Django web app that sends SMS through the [TextBee](https://textbee.dev) gateway. A user enters a
Philippine mobile number and a message; the app validates the input, submits it to TextBee, shows a
success or error message, and records every attempt in a history page. Saved contacts can be picked when sending
and show by name in the history.

## Screenshots

| | Light | Dark |
|---|---|---|
| **Send** | ![Send page, light mode](docs/screenshots/send-light.png) | ![Send page, dark mode](docs/screenshots/send-dark.png) |
| **History** (searching "924") | ![History page, light mode](docs/screenshots/history-light.png) | ![History page, dark mode](docs/screenshots/history-dark.png) |
| **Contacts** | ![Contacts page, light mode](docs/screenshots/contacts-light.png) | ![Contacts page, dark mode](docs/screenshots/contacts-dark.png) |

### Feedback and pop-ups

| | |
|---|---|
| ![Contacts menu in the number box](docs/screenshots/picker-open.png)<br>Contacts menu in the number box | ![Contacts menu with no contacts yet](docs/screenshots/picker-empty.png)<br>Contacts menu with no contacts yet |
| ![Inline errors: wrong number, empty message](docs/screenshots/feedback-errors.png)<br>Inline errors: wrong number, empty message | ![Character counter turns amber near the limit](docs/screenshots/feedback-counter.png)<br>Character counter turns amber near the limit |
| ![Pop-up: delivered, with Save contact](docs/screenshots/popup-delivered.png)<br>Pop-up: delivered, with Save contact | ![Pop-up: sent by the phone, waiting for the network](docs/screenshots/popup-pending.png)<br>Pop-up: sent by the phone, waiting for the network |
| ![Pop-up: failed, with the phone's reason and Try again](docs/screenshots/popup-failed.png)<br>Pop-up: failed, with the phone's reason and Try again | ![History: failed message with its reason, Save contact](docs/screenshots/history-failed-save.png)<br>History: failed message with its reason, Save contact |
| ![Contacts: saved confirmation](docs/screenshots/contacts-saved.png)<br>Contacts: saved confirmation | ![Contacts: a number saved twice is refused](docs/screenshots/contacts-duplicate.png)<br>Contacts: a number saved twice is refused |
| ![Contacts: delete asks first](docs/screenshots/contacts-delete-confirm.png)<br>Contacts: delete asks first | ![Contacts: deleted, messages kept](docs/screenshots/contacts-deleted.png)<br>Contacts: deleted, messages kept |

_Screenshots use made-up sample numbers, not real recipients._

## Member and responsibilities

This project was completed individually, so one member handled every role.

| Member | Responsibility |
|---|---|
| King Clide Jagape | Django project setup, views, URLs, application logic; user interface, forms, validation, user feedback; SMS provider integration, testing, documentation, demo |

## Main features

- SMS form: recipient number, message, Send SMS button (CSRF-protected)
- Phone input: fixed `+63` prefix, numbers only, auto-formats as you type to `9XX XXX XXXX` (a pasted `09…` or `+639…` number is converted automatically)
- Validation: required fields, 10 digits starting with 9, 160-character limit (70 with emoji/special characters, where most emoji count as 2, like on the phone network)
- Instant feedback: errors appear under each field while typing (letters typed, wrong first digit, too short, empty or too-long message), and the form won't submit until they're fixed. The server re-checks everything, so validation still holds if JavaScript is off.
- Error handling: missing/wrong credentials, unknown device, network errors, provider rejections
- **Contact management** (`/contacts/`):
  - Add, edit, delete and search contacts (name + Philippine mobile number). Numbers are checked the same way as on the Send form, typed or pasted in any form (`917 123 4567`, `09…`, `+63…`), and the same number can't be saved twice.
  - On the Send page, a **Contacts** button inside the number box (an address-book icon) opens a list of saved contacts and fills in the number; with no contacts yet it offers to add one; each contact also has a **Send** button that opens the form with their number filled in.
  - After sending to a number that isn't saved yet, the result pop-up offers **Save contact**: type a name and it's saved without leaving the pop-up. The same **Save contact** box appears under an unsaved number's messages in History, so numbers you texted before can be saved too. Numbers are never saved automatically, so one-off or mistyped numbers don't clutter the list.
  - History shows a saved contact's name (with initials in the avatar) instead of only the number, and searching History by name works too.
  - Deleting a contact asks first in a pop-up and never deletes their messages: History simply shows the number again.
- **Additional features:**
  - Live character counter that turns amber near the limit and red when over, and switches to 70 when emoji are typed (most emoji count as 2)
  - "Sending…" state on the button while the message is submitted (it can't be sent twice)
  - A result pop-up (no page reload) that waits for the real outcome: it shows **Sending…** until TextBee reports back, then switches to **Message delivered** (animated check), **Message failed** (with the reason and a **Try again** button that keeps the number and message) or **Sent by your phone** (no delivery report yet). **Send another** keeps the number.
  - On failure, an inline error and the form keeps what you typed so you can retry
  - Sending history (`/history/`) grouped into one chat-style thread per phone number (oldest to newest, each bubble with its time and delivery status), works on phones, with the newest message highlighted. Each number gets a tinted avatar with its last two digits. Live search by number or message text (results update as you type) and filter by Delivered / Failed / Sending
  - <kbd>Ctrl</kbd>+<kbd>Enter</kbd> to send, light and dark mode with a toggle button (remembers your choice, follows the device setting until you pick one), admin view
- **Design and motion:** custom CSS (no framework), a custom logo and icon set, frosted-glass cards and a navy-to-teal brand gradient. Apple-style spring animations: sliding highlights on the nav and filters, rows that glide when results change, smooth page transitions between Send and History, and full support for the "reduce motion" accessibility setting
- **Accessibility:** labelled fields with linked hints and errors, screen-reader announcements for sending and character limits, visible keyboard focus, 44px tap targets
- **Message status tracking:** an accepted API request does not mean the SMS arrived, so the app reports the two steps separately:
  1. *Submitted*: TextBee accepted the request (shown right after sending).
  2. *Delivered* / *Failed on phone* (with the reason, e.g. no SMS credit or weak signal) / *Sent, awaiting delivery*: what the TextBee Android phone reported back.

  The app saves TextBee's batch id when sending, then reads `GET /gateway/devices/<DEVICE_ID>/messages?type=sent` to look up each message's status. The success screen and the History page update by themselves every few seconds while a message is still on its way. "Delivered" is only shown when TextBee reports it.

## Technologies

Python 3, Django, python-dotenv, SQLite, HTML/CSS/JavaScript (custom stylesheet in `sms_app/static/sms_app/app.css`, Inter font stored in the project, so no outside font service is used), TextBee SMS gateway (Android phone as SMS sender).
The TextBee API is called with Python's built-in `urllib`, so no extra HTTP library is needed.

## How it works (workflow)

1. User opens `/` and fills in the form.
2. `SmsForm` (`sms_app/forms.py`) validates and normalizes the number to `+639XXXXXXXXX`.
3. `send_sms_view` (`sms_app/views.py`) calls `send_sms()` in `sms_app/sms_provider.py`.
4. `send_sms()` POSTs to `https://api.textbee.dev/api/v1/gateway/devices/<DEVICE_ID>/send-sms` with the `x-api-key` header.
5. Result is saved as an `SmsMessage` (submitted / failed) and shown to the user as a success or error alert.

## Setup

```bash
git clone https://github.com/ClideHiraji/django-sms-sender.git
cd django-sms-sender
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS/Linux
pip install -r requirements.txt
copy .env.example .env         # Windows  (cp .env.example .env on macOS/Linux)
python manage.py migrate       # creates the database tables (run once, and again after model changes)
```

Then fill in `.env` (see **Configuring TextBee** below) and start the app (see **Running the application**).

## Configuring TextBee

1. Sign up at https://textbee.dev.
2. Install the TextBee app on an Android phone with a SIM that has load, and link it to your account (scan the QR code in the dashboard).
3. In the dashboard, generate an **API key** and copy the **Device ID**.
4. Put them in `.env` (this file is in `.gitignore` and must never be committed):

```
TEXTBEE_API_KEY=...
TEXTBEE_DEVICE_ID=...
```

## Running the application

Every time you want to start the app, open a terminal in the project folder and run:

```bash
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS/Linux
python manage.py runserver
```

Then open in your browser:

| Page | URL |
|---|---|
| Send SMS | http://127.0.0.1:8000/ |
| Sending history | http://127.0.0.1:8000/history/ |
| Contacts | http://127.0.0.1:8000/contacts/ |
| Admin panel | `http://127.0.0.1:8000/<DJANGO_ADMIN_URL>` (value from `.env`; `/admin/` if unset) |

To stop the server, press **Ctrl+C** in the terminal.

Before sending, make sure the TextBee Android phone is on, online, has load, and the TextBee app is running.

To use the admin panel, create an account once with `python manage.py createsuperuser`.

If you see "You have unapplied migration(s)" or "no such table", stop the server and run `python manage.py migrate`.

## Testing

Automated tests mock the provider, so no real SMS is sent:

```bash
python manage.py test sms_app
```

| Test case | Expected result | Result |
|---|---|---|
| Valid phone number and message | Submitted to provider, success message, no "delivered" claim | Pass |
| Empty phone number | Rejected with validation message | Pass |
| Empty message | Rejected with validation message | Pass |
| Invalid phone number (wrong first digit, too short/long, letters, non-ASCII digits) | Validation error | Pass |
| Number typed as `917 123 4567` or pasted as `+63…` / `09…` | Accepted and sent as `+639171234567` | Pass |
| Emoji message over 70 characters | Validation error | Pass |
| Provider returns non-JSON success body | Still shows "submitted", no crash | Pass |
| Missing credentials | "Not configured" failure message | Pass |
| Incorrect credentials | Failure message, API key not shown | Pass |
| Network error | "Could not reach the SMS provider" | Pass |
| Provider rejection | "Rejected the message" | Pass |
| History page | Shows previous attempts, grouped into one thread per number | Pass |
| SQL injection in message (`'); DROP TABLE …; --`) | Saved as plain text, table intact | Pass |
| SQL injection in phone number | Rejected by validation | Pass |
| HTML/script in message | Shown escaped in history, not executed | Pass |
| Phone reports delivered | History shows "Delivered" | Pass |
| Phone fails (e.g. no load) | History shows "Failed on phone" with TextBee's reason | Pass |
| TextBee unreachable while checking status | Notice shown, last known status kept | Pass |
| Add contact with `+63 917-123-4567` | Saved as `+639171234567` | Pass |
| Contact with invalid number or empty name | Validation error, nothing saved | Pass |
| Contact with an already saved number | "You already saved this number" | Pass |
| Edit contact | Form shows the current number; changes are saved | Pass |
| Delete contact | Contact removed, their messages stay in History; a plain link (GET) can't delete | Pass |
| Search contacts by name or number | Only matching contacts listed | Pass |
| History with a saved contact | Shows the name, and searching by name finds their messages | Pass |
| Send page with contacts / `?to=` link | Contacts menu lists them; the link fills in the number | Pass |
| "Save contact" in History | Shown only under unsaved numbers | Pass |
| "Save contact" in the pop-up after sending | Offered only for unsaved numbers; saves without leaving the pop-up; a duplicate is refused | Pass |
| Real test, 15 Dec 2026: two messages to an authorized number | One "Delivered"; one "Failed on phone" (Android generic failure, likely no SMS credit or weak signal). Matches the TextBee dashboard | Pass |

## Security

- Credentials live only in `.env` / environment variables; `.env.example` holds placeholders.
- Contacts can only be deleted with a CSRF-protected POST, never by visiting a link.
- Error messages never include the API key.
- Django CSRF protection is on for the form.
- SQL injection: all database access goes through the Django ORM, which sends user input as query parameters, never as part of the SQL text. There is no raw SQL in the project. The phone number is also restricted to digits by validation.
- XSS: Django templates escape all output, so HTML or scripts typed into a message are shown as plain text in the history page.
- The admin panel path is read from `DJANGO_ADMIN_URL` in `.env`, so it isn't the guessable `/admin/` and isn't visible in the repo. It still requires a superuser login.
- Only send to numbers that agreed to receive test messages.

## Known limitations

- Only Philippine mobile numbers are accepted.
- One recipient per message; messages limited to one SMS: 160 characters, or 70 if the message has emoji or other non-GSM characters (most emoji count as 2, so 35 emoji fill one SMS).
- No user login: anyone who can reach the server can send SMS (using the linked phone's load) and see the history and contacts. Run it on localhost only.
- Delivery status is checked for messages from the last 7 days. If TextBee can't be reached, History shows a notice and keeps the last known status.
- "Delivered" depends on the phone's delivery report; some networks don't send one, so a message can stay at "Sent, awaiting delivery".
- Sending depends on the linked Android phone being online and having load.
