from django.contrib import messages
from django.shortcuts import redirect, render

from .forms import GSM_CHARS, MAX_LENGTH, UNICODE_MAX_LENGTH, SmsForm
from .models import SmsMessage
from .sms_provider import SmsError, send_sms


def send_sms_view(request):
    form = SmsForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        recipient = form.cleaned_data["recipient"]
        text = form.cleaned_data["message"]
        try:
            send_sms(recipient, text)
        except SmsError as e:
            SmsMessage.objects.create(recipient=recipient, message=text, status="failed", detail=str(e))
            messages.error(request, str(e))
        else:
            SmsMessage.objects.create(recipient=recipient, message=text, status="submitted")
            messages.success(
                request,
                f"Message submitted to the SMS provider for {recipient}. "
                "Delivery depends on the provider and network.",
            )
            return redirect("send_sms")  # Post/Redirect/Get: refreshing won't resend
    return render(
        request,
        "sms_app/send.html",
        {
            "form": form,
            # Same limits as the server-side form, so the live browser checks match exactly
            "limits": {"max": MAX_LENGTH, "unicodeMax": UNICODE_MAX_LENGTH, "gsm": "".join(sorted(GSM_CHARS))},
        },
    )


def history_view(request):
    return render(request, "sms_app/history.html", {"sms_list": SmsMessage.objects.all()[:50]})
