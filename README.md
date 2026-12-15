# Django SMS Sender

IT 120 – Integrative Programming and Technologies, Laboratory Assignment (individual submission).

A Django web app that sends SMS through the [TextBee](https://textbee.dev) gateway. A user enters a
Philippine mobile number and a message; the app validates the input, submits it to TextBee, shows a
success or error message, and records every attempt in a history page.

## Member and responsibilities

This project was completed individually, so one member handled every role.

| Member | Responsibility |
|---|---|
| King Clide Jagape | Django project setup, views, URLs, application logic; user interface, forms, validation, user feedback; SMS provider integration, testing, documentation, demo |

## Main features

- SMS form: recipient number, message, Send SMS button (CSRF-protected)
- Phone input: fixed `+63` prefix, numbers only, auto-formats as you type to `9XX XXX XXXX` (a pasted `09…` or `+639…` number is converted automatically)
- Validation: required fields, 10 digits starting with 9, 160-character limit (70 with emoji/special characters)
- Instant feedback: errors appear under each field while typing (letters typed, wrong first digit, too short, empty or too-long message), and the form won't submit until they're fixed. The server re-checks everything, so validation still holds if JavaScript is off.
- Error handling: missing/wrong credentials, unknown device, network errors, provider rejections
- **Additional features:** live character counter, sending history page (`/history/`), admin view
- Status is reported as *"Submitted to provider"*, never "Delivered", because an accepted API request does not confirm delivery

## Technologies

Python 3, Django, python-dotenv, Bootstrap 5 (CDN), SQLite, TextBee SMS gateway (Android phone as SMS sender).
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
| History page | Shows previous attempts | Pass |
| SQL injection in message (`'); DROP TABLE …; --`) | Saved as plain text, table intact | Pass |
| SQL injection in phone number | Rejected by validation | Pass |
| HTML/script in message | Shown escaped in history, not executed | Pass |

_Manual test with a real authorized recipient: (fill in date, number used (masked), result)._

## Security

- Credentials live only in `.env` / environment variables; `.env.example` holds placeholders.
- Error messages never include the API key.
- Django CSRF protection is on for the form.
- SQL injection: all database access goes through the Django ORM, which sends user input as query parameters, never as part of the SQL text. There is no raw SQL in the project. The phone number is also restricted to digits by validation.
- XSS: Django templates escape all output, so HTML or scripts typed into a message are shown as plain text in the history page.
- The admin panel path is read from `DJANGO_ADMIN_URL` in `.env`, so it isn't the guessable `/admin/` and isn't visible in the repo. It still requires a superuser login.
- Only send to numbers that agreed to receive test messages.

## Known limitations

- Only Philippine mobile numbers are accepted.
- One recipient per message; messages limited to one SMS: 160 characters, or 70 if the message has emoji or other non-GSM characters.
- No user login: anyone who can reach the server can send SMS (using the linked phone's load) and see the history. Run it on localhost only.
- Delivery status is not tracked; "submitted" means TextBee accepted the request.
- Sending depends on the linked Android phone being online and having load.
