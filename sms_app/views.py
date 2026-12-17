from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.template.loader import render_to_string
from django.utils import timezone

from .forms import GSM_CHARS, MAX_LENGTH, UNICODE_MAX_LENGTH, ContactForm, SmsForm, normalize_mobile
from .models import Contact, SmsMessage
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
        # "Send another" keeps the last number filled in; a contact's Send link (?to=) fills in theirs
        to = sent.display_recipient[4:] if sent else ""
        if not sent and request.GET.get("to"):
            try:
                to = Contact(phone=normalize_mobile(request.GET["to"])).local_phone
            except ValidationError:  # a bad link just leaves the box empty
                to = ""
        form = SmsForm(initial={"recipient": to})
    return render(
        request,
        "sms_app/send.html",
        {
            "form": form,
            "sent": sent,
            "send_error": send_error,
            "contacts": Contact.objects.all(),
            "sent_contact": Contact.objects.filter(phone=sent.recipient).first() if sent else None,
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
        match |= Q(recipient__in=Contact.objects.filter(name__icontains=query).values("phone"))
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
    saved = {c.phone: c for c in Contact.objects.filter(phone__in=grouped)}
    threads = [
        # messages oldest first, like a chat
        {"latest": msgs[0], "messages": msgs[::-1], "open": i == open_at, "contact": saved.get(msgs[0].recipient)}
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


def contacts_view(request, pk=None):
    """List, search and add contacts; with pk, the same page edits that contact."""
    editing = get_object_or_404(Contact, pk=pk) if pk else None
    if request.method == "POST":
        form = ContactForm(request.POST, instance=editing)
        quick = request.headers.get("X-Quick-Save")  # "Save as contact" in the pop-up after sending
        if form.is_valid():
            contact = form.save()
            if quick:
                return JsonResponse({"name": contact.name, "local": contact.local_phone, "initials": contact.initials})
            messages.success(request, f"{'Updated' if editing else 'Saved'} {contact.name}.")
            return redirect("contacts")  # Post/Redirect/Get
        if quick:
            return JsonResponse({"errors": form.errors}, status=400)
    else:
        form = ContactForm(instance=editing)
    query = request.GET.get("q", "").strip()[:100]
    contacts = Contact.objects.all()
    if query:
        match = Q(name__icontains=query)
        digits = "".join(c for c in query if c.isascii() and c.isdigit()).lstrip("0")
        if digits and not any(c.isalpha() for c in query):
            match |= Q(phone__contains=digits)
        contacts = contacts.filter(match)
    return render(
        request,
        "sms_app/contacts.html",
        {"form": form, "editing": editing, "contacts": contacts, "query": query, "any_contacts": Contact.objects.exists()},
    )


@require_POST
def contact_delete_view(request, pk):
    contact = get_object_or_404(Contact, pk=pk)
    contact.delete()  # messages keep their own number, so history is untouched
    messages.success(request, f"Deleted {contact.name}. Their messages stay in History.")
    return redirect("contacts")
