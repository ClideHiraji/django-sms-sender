import re

from django import forms

from .models import Contact

MAX_LENGTH = 160
UNICODE_MAX_LENGTH = 70  # one SMS holds only 70 chars once any non-GSM char (emoji, etc.) is present
LOCAL_MOBILE = re.compile(r"^9[0-9]{9}$")  # the part after +63; [0-9], not \d: \d also matches non-ASCII digits
# shortcut: extension chars (^{}[]~|€\) really count as 2 in GSM; upgrade if exact segment counting matters.
GSM_CHARS = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà^{}\\[~]|€"
)


PHONE_ERROR = "Invalid phone number. Enter 10 digits starting with 9, like 917 123 4567."


def normalize_mobile(value):
    """Any way people type a PH mobile number -> +639XXXXXXXXX, or ValidationError."""
    number = re.sub(r"[\s-]", "", value)
    # Tolerate a pasted full number: +639..., 639... or 09...
    if number.startswith("+63"):
        number = number[3:]
    elif number.startswith("63") and len(number) == 12:
        number = number[2:]
    elif number.startswith("0"):
        number = number[1:]
    if not LOCAL_MOBILE.match(number):
        raise forms.ValidationError(PHONE_ERROR)
    return "+63" + number


class SmsTextField(forms.CharField):
    """Counts the text the way the browser counter does: a browser posts each newline as CRLF
    (one SMS character, but two here), and JS trim() also drops a pasted byte-order mark."""

    def to_python(self, value):
        return super().to_python(value).replace("\r\n", "\n").replace("\ufeff", "").strip()


class SmsForm(forms.Form):
    recipient = forms.CharField(
        label="Recipient phone number",
        max_length=20,
        error_messages={
            "required": "Please enter the recipient's phone number.",
            "max_length": PHONE_ERROR,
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
    message = SmsTextField(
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
        return normalize_mobile(self.cleaned_data["recipient"])

    def clean_message(self):
        message = self.cleaned_data["message"]
        if not message:
            raise forms.ValidationError("Message cannot be empty.")
        # Non-GSM SMS are counted in UTF-16 units, so most emoji take 2 of the 70
        if not set(message) <= GSM_CHARS and len(message.encode("utf-16-le")) // 2 > UNICODE_MAX_LENGTH:
            raise forms.ValidationError(
                f"Messages with emoji or special characters must be at most {UNICODE_MAX_LENGTH} characters."
            )
        return message


class ContactForm(forms.ModelForm):
    # Declared here so it takes "917 123 4567" or a pasted +63 number; clean_phone stores +639XXXXXXXXX
    phone = forms.CharField(
        label="Mobile number",
        max_length=20,
        error_messages={
            "required": "Please enter a mobile number.",
            "max_length": PHONE_ERROR,
            "unique": "You already saved this number.",  # raised by the model's unique check
        },
        widget=forms.TextInput(
            attrs={"class": "input", "placeholder": "9XX XXX XXXX", "inputmode": "numeric", "autocomplete": "off"}
        ),
    )

    class Meta:
        model = Contact
        fields = ["name", "phone"]
        labels = {"name": "Name"}
        error_messages = {
            "name": {"required": "Please enter a name."},
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "input", "placeholder": "Juan dela Cruz", "autocomplete": "off"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The model stores +639...; the box sits after a fixed +63, so show "917 123 4567" when editing
        if self.instance.pk and not self.is_bound:
            self.initial["phone"] = self.instance.local_phone

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if not name:
            raise forms.ValidationError("Please enter a name.")
        return name

    def clean_phone(self):
        return normalize_mobile(self.cleaned_data["phone"])
