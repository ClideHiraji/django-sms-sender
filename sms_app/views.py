from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.utils import timezone

from .forms import GSM_CHARS, MAX_LENGTH, UNICODE_MAX_LENGTH, SmsForm
from .models import SmsMessage
from .sms_provider import SmsError, find_batch_id, send_sms
from .tracking import refresh_statuses


def send_sms_view(request):
    sent = None
    send_error = None
    if request.method == "POST":
        form = SmsForm(request.POST)
        if form.is_valid():
            recipient = form.cleaned_data["recipient"]
            text = form.cleaned_data["message"]
            try:
                response = send_sms(recipient, text)
            except SmsError as e:
                SmsMessage.objects.create(recipient=recipient, message=text, status="failed", detail=str(e))
                send_error = str(e)  # form keeps its values so the user can retry
            else:
                sms = SmsMessage.objects.create(
                    recipient=recipient,
                    message=text,
                    status="submitted",
                    provider_ref=find_batch_id(response) or "",
                    provider_status="pending",
                )
                request.session["sent_id"] = sms.pk
                return redirect("send_sms")  # Post/Redirect/Get: refreshing won't resend
    else:
        sent_id = request.session.pop("sent_id", None)
        sent = SmsMessage.objects.filter(pk=sent_id).first() if sent_id else None
        # "Send another" keeps the last number filled in
        form = SmsForm(initial={"recipient": sent.display_recipient[4:] if sent else ""})
    return render(
        request,
        "sms_app/send.html",
        {
            "form": form,
            "sent": sent,
            "send_error": send_error,
            # Same limits as the server-side form, so the live browser checks match exactly
            "limits": {"max": MAX_LENGTH, "unicodeMax": UNICODE_MAX_LENGTH, "gsm": "".join(sorted(GSM_CHARS))},
        },
    )


def history_view(request):
    sms_list = list(SmsMessage.objects.all()[:50])
    tracking_ok = refresh_statuses(sms_list, timezone.now())
    return render(
        request,
        "sms_app/history.html",
        {"sms_list": sms_list, "highlight": request.GET.get("new"), "tracking_ok": tracking_ok},
    )


def status_view(request):
    """Live status pills for the given message ids, e.g. /status/?ids=3,4 -> {"3": "<span ...>"}."""
    ids = [int(i) for i in request.GET.get("ids", "").split(",") if i.isdigit()][:50]
    messages = list(SmsMessage.objects.filter(pk__in=ids))
    refresh_statuses(messages, timezone.now())
    return JsonResponse(
        {str(m.pk): render_to_string("sms_app/_status.html", {"sms": m}) for m in messages}
    )
