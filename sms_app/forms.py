import re

from django import forms

MAX_LENGTH = 160
UNICODE_MAX_LENGTH = 70  # one SMS holds only 70 chars once any non-GSM char (emoji, etc.) is present
LOCAL_MOBILE = re.compile(r"^9[0-9]{9}$")  # the part after +63; [0-9], not \d: \d also matches non-ASCII digits
# shortcut: extension chars (^{}[]~|€\) really count as 2 in GSM; upgrade if exact segment counting matters.
GSM_CHARS = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà^{}\\[~]|€"
)


class SmsForm(forms.Form):
    recipient = forms.CharField(
        label="Recipient phone number",
        max_length=20,
        error_messages={
            "required": "Please enter the recipient's phone number.",
            "max_length": "Invalid phone number. Enter 10 digits starting with 9, like 917 123 4567.",
        },
        widget=forms.TextInput(
            attrs={
                "class": "input",
                "placeholder": "9XX XXX XXXX",
                "aria-describedby": "recipient-hint recipient-error",
                "inputmode": "numeric",
                "autocomplete": "tel-national",
                # no maxlength: it would cut a pasted "+639171234567" before JS can strip the +63
            }
        ),
    )
    message = forms.CharField(
        max_length=MAX_LENGTH,
        error_messages={
            "required": "Message cannot be empty.",
            "max_length": f"Message must be at most {MAX_LENGTH} characters.",
        },
        widget=forms.Textarea(
            attrs={
                "class": "input",
                "rows": 4,
                "maxlength": MAX_LENGTH,
                "placeholder": "Write your message",
                "aria-describedby": "message-counter message-hint message-error",
            }
        ),
    )

    def clean_recipient(self):
        number = re.sub(r"[\s-]", "", self.cleaned_data["recipient"])
        # Tolerate a pasted full number: +639..., 639... or 09...
        if number.startswith("+63"):
            number = number[3:]
        elif number.startswith("63") and len(number) == 12:
            number = number[2:]
        elif number.startswith("0"):
            number = number[1:]
        if not LOCAL_MOBILE.match(number):
            raise forms.ValidationError(
                "Invalid phone number. Enter 10 digits starting with 9, like 917 123 4567."
            )
        return "+63" + number

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if not message:
            raise forms.ValidationError("Message cannot be empty.")
        if len(message) > UNICODE_MAX_LENGTH and not set(message) <= GSM_CHARS:
            raise forms.ValidationError(
                f"Messages with emoji or special characters must be at most {UNICODE_MAX_LENGTH} characters."
            )
        return message
