from django.db.models import Q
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


HISTORY_FILTERS = {
    "delivered": Q(status="submitted", provider_status="delivered"),
    "failed": Q(status="failed") | Q(provider_status="failed"),
    "sending": Q(status="submitted") & ~Q(provider_status__in=SmsMessage.FINAL_STATES),
}


def _history_filter(status):
    q = HISTORY_FILTERS[status]
    if status == "sending":  # past a week we stop waiting, so it's no longer "sending"
        q &= Q(created_at__gte=timezone.now() - SmsMessage.TRACK_FOR)
    return q


def history_view(request):
    recent = list(SmsMessage.objects.order_by("-created_at", "-pk")[:50])
    # Live search asks on every pause in typing: skip the TextBee round-trip, status.js keeps pending pills fresh
    tracking_ok = True if request.headers.get("X-Live-Search") else refresh_statuses(recent)
    highlight = request.GET.get("new", "")
    query = request.GET.get("q", "").strip()[:100]
    status = request.GET.get("status", "")
    status = status if status in HISTORY_FILTERS else ""

    sms_qs = SmsMessage.objects.order_by("-created_at", "-pk")
    if status:
        sms_qs = sms_qs.filter(_history_filter(status))
    if query:
        # shortcut: SQLite's icontains ignores case for A-Z only ("SEÑOR" won't find "Señor"); fine for this app
        match = Q(message__icontains=query)
        # Only a search with no letters is also a number search: "Room 4" must not match every number with a 4.
        # "0917 123", "917" and "+63917" all find +639171234567.
        if not any(c.isalpha() for c in query):
            digits = "".join(c for c in query if c in "0123456789").lstrip("0")
            if digits:
                match |= Q(recipient__contains=digits)
        sms_qs = sms_qs.filter(match)
    filtering = bool(query or status)
    sms_list = list(sms_qs[:50]) if filtering else recent

    # One thread per number; dicts keep insertion order, so the most recently used number comes first
    grouped = {}
    for sms in sms_list:
        grouped.setdefault(sms.recipient, []).append(sms)
    groups = list(grouped.values())
    # Threads start closed, like a Messages inbox. At most one opens by itself, in this order:
    # the one you just sent to, the top search/filter result, or one whose latest message is still on its way.
    open_at = next((i for i, msgs in enumerate(groups) if any(str(m.pk) == highlight for m in msgs)), None)
    if open_at is None and filtering and groups:
        open_at = 0
    if open_at is None:
        open_at = next((i for i, msgs in enumerate(groups) if msgs[0].is_tracking), None)
    threads = [
        {"latest": msgs[0], "messages": msgs[::-1], "open": i == open_at}  # messages oldest first, like a chat
        for i, msgs in enumerate(groups)
    ]
    return render(
        request,
        "sms_app/history.html",
        {
            "threads": threads,
            "highlight": highlight,
            "tracking_ok": tracking_ok,
            "query": query,
            "status": status,
            "filtering": filtering,
            "any_messages": bool(recent),
            "filters": [("", "All"), ("delivered", "Delivered"), ("failed", "Failed"), ("sending", "Sending")],
        },
    )


def status_view(request):
    """Live status pills for the given message ids, e.g. /status/?ids=3,4 -> {"3": "<span ...>"}."""
    ids = [int(i) for i in request.GET.get("ids", "").split(",") if i.isascii() and i.isdigit() and len(i) < 10][:50]
    messages = list(SmsMessage.objects.filter(pk__in=ids))
    refresh_statuses(messages)
    return JsonResponse(
        {str(m.pk): render_to_string("sms_app/_status.html", {"sms": m}) for m in messages}
    )
