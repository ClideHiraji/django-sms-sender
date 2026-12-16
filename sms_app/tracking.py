"""Match our sent messages to TextBee's records and copy back the phone's delivery status."""
from datetime import datetime, timedelta

from .sms_provider import SmsError, fetch_sent_messages

MATCH_WINDOW = timedelta(minutes=3)
TRACK_FOR = timedelta(days=7)  # older messages are left as they are


def _last10(number):
    digits = "".join(c for c in number or "" if c.isdigit())
    return digits[-10:]


def _normalize_status(remote):
    status = (remote.get("status") or "").lower()
    if status in ("delivered", "failed", "sent"):
        return status
    return "pending"  # queued, dispatched, received by the phone, ...


def _reason(remote):
    # TextBee's errorMessage is already written for people; keep it short enough for the pill
    return (remote.get("errorMessage") or remote.get("deviceMessage") or "")[:255]


def _match(sms, remotes):
    if sms.provider_ref:
        for r in remotes:
            if r.get("smsBatch") == sms.provider_ref:
                return r
    for r in remotes:
        try:
            created = datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if (
            _last10(r.get("recipient")) == _last10(sms.recipient)
            and (r.get("message") or "").strip() == sms.message.strip()
            and abs(created - sms.created_at) <= MATCH_WINDOW
        ):
            return r
    return None


def refresh_statuses(messages, now):
    """Update the messages still being tracked. Returns False if TextBee couldn't be reached."""
    pending = [m for m in messages if m.is_tracking and now - m.created_at <= TRACK_FOR]
    if not pending:
        return True
    try:
        remotes = fetch_sent_messages()
    except SmsError:
        return False
    for sms in pending:
        remote = _match(sms, remotes)
        if remote is None:
            continue
        sms.provider_ref = sms.provider_ref or remote.get("smsBatch", "")
        sms.provider_status = _normalize_status(remote)
        sms.provider_detail = _reason(remote) if sms.provider_status == "failed" else ""
        sms.save(update_fields=["provider_ref", "provider_status", "provider_detail"])
    return True
