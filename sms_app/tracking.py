"""Match our sent messages to TextBee's records and copy back the phone's delivery status."""
from datetime import datetime, timedelta

from .models import SmsMessage
from .sms_provider import SmsError, fetch_sent_messages

MATCH_WINDOW = timedelta(minutes=3)


def _last10(number):
    digits = "".join(c for c in number or "" if c.isdigit())
    return digits[-10:]


def _normalize_status(remote):
    status = (remote.get("status") or "").lower()
    if status in ("delivered", "failed", "sent"):
        return status
    return "pending"  # queued, dispatched, received by the phone, ...


# Android's SMS error codes, in a few plain words
SHORT_REASONS = {
    "GENERIC_FAILURE": "Not sent. Check the SIM's load and signal.",
    "NO_SERVICE": "Not sent. The phone has no signal.",
    "RADIO_OFF": "Not sent. The phone's mobile network is off.",
    "LIMIT_EXCEEDED": "Not sent. The phone hit its SMS limit.",
}


def _reason(remote):
    if remote.get("errorName") in SHORT_REASONS:
        return SHORT_REASONS[remote["errorName"]]
    text = remote.get("errorMessage") or remote.get("deviceMessage") or ""
    return text.split(". ")[0].rstrip(".")[:120] + "." if text else ""  # first sentence only


def _match(sms, remotes, claimed):
    if sms.provider_ref:  # we know its batch id: that record or nothing, never a guess
        return next((r for r in remotes if r.get("smsBatch") == sms.provider_ref), None)
    # No batch id: same number + same text, sent around the same time. A record another
    # message already owns is skipped, and the closest in time wins, so two identical
    # texts to one number each get their own status.
    best, best_gap = None, MATCH_WINDOW
    for r in remotes:
        if not r.get("smsBatch") or r["smsBatch"] in claimed:
            continue  # a record without a batch id can't be claimed, so it can't be shared safely either
        try:
            created = datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00"))
        except (KeyError, ValueError, AttributeError):
            continue
        if created.tzinfo is None:
            continue  # can't compare a time without a zone; TextBee sends "Z"
        gap = abs(created - sms.created_at)
        if (
            gap <= best_gap
            and _last10(r.get("recipient")) == _last10(sms.recipient)
            and (r.get("message") or "").strip() == sms.message.strip()
        ):
            best, best_gap = r, gap
    return best


def refresh_statuses(messages):
    """Update the messages still being tracked. Returns False if TextBee couldn't be reached."""
    pending = [m for m in messages if m.is_tracking]
    if not pending:
        return True
    try:
        remotes = fetch_sent_messages()
    except SmsError:
        return False
    claimed = set(SmsMessage.objects.exclude(provider_ref="").values_list("provider_ref", flat=True))
    for sms in pending:
        remote = _match(sms, remotes, claimed - {sms.provider_ref})
        if remote is None:
            continue
        sms.provider_ref = sms.provider_ref or remote.get("smsBatch") or ""
        sms.provider_status = _normalize_status(remote)
        sms.provider_detail = _reason(remote) if sms.provider_status == "failed" else ""
        sms.save(update_fields=["provider_ref", "provider_status", "provider_detail"])
        claimed.add(sms.provider_ref)
    return True
