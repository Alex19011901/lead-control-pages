"""Join a client's enquiry and its explicitly linked Telegram contact.

Never infer links from adjacent messages or a shared time window. Preserve
both immutable source events and respect all existing manual review decisions.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import re
from typing import Any

from .event_type import infer_event_type
from .normalize import normalize_username
from .parsers.max_leads import (
    MONTHS_PATTERN, NEEDS_REVIEW, TG_LEAD, _EXTERNAL_MONTHS,
    _extract_date_raw, _extract_guest_value, _extract_phone_raw,
    _extract_username, _result, classify_max_event,
)
from .review_overrides import review_key


# One historical reply whose exact parent was verified by the user screenshot.
# Old saved events contain the link flag but not the target ID.
_VERIFIED_REPLY_TARGETS = {
    (-71704692523093, "mid.ffffbec8f345ffab01a24138df8e3f6b"):
        "mid.ffffbec8f345ffab01a24132343a46c5",
}
_OLESYA_ID = "48906491"
_REQUEST = re.compile(
    r"стоимост|сколько\s+стоит|цен[ауеы]|подскаж|поскаж|"
    r"планиру|хотел[аи]?\s+бы|ищ[еу]м?\s|"
    r"можно\s+ли|хоч[уе]м?\s|заявка",
    re.IGNORECASE,
)
_CONTACT = re.compile(r"@([A-Za-z0-9_]{3,})")
_NAMED_YEAR = re.compile(
    rf"\b(\d{{1,2}})\s+({MONTHS_PATTERN})\s+(\d{{4}})\b",
    re.IGNORECASE,
)


def _timestamp(event: dict[str, Any]) -> int:
    try:
        value = int(event.get("timestamp") or 0)
    except (ValueError, TypeError):
        return 0
    return value // 1000 if value > 10_000_000_000 else value


def _event_key(event: dict[str, Any]) -> str:
    return review_key("MAX", event["chat_id"], event["message_id"])


def _classify_pair(parent: dict[str, Any], reply: dict[str, Any]) -> dict[str, Any] | None:
    text = str(parent.get("text") or "").strip()
    contact = str(reply.get("text") or "").strip()
    username = _CONTACT.fullmatch(contact)
    if not username or not _REQUEST.search(text):
        return None
    if _extract_phone_raw(text) or _extract_username(text):
        return None
    event_type = infer_event_type(text)
    guests = _extract_guest_value(text)
    if not event_type or not guests:
        return None
    named = _NAMED_YEAR.search(text)
    if named:
        try:
            event_date = date(int(named[3]), _EXTERNAL_MONTHS[named[2].casefold()], int(named[1]))
        except (ValueError, KeyError):
            return None
        date_raw = event_date.strftime("%d.%m.%Y")
    else:
        date_raw = _extract_date_raw(text)
    if not date_raw:
        return None

    # Existing source rule: Olesya's client request with Telegram username
    # belongs to TG_LEAD. Never guess a customer's name from their username.
    result = _result(
        TG_LEAD, text + "\n" + contact, is_lead=True, crm_check_required=True,
        fields={"telegram_username": normalize_username(username[1]),
                "event_date_raw": date_raw, "event_type": event_type, **guests},
    )
    result.update({k: parent.get(k) for k in (
        "chat_id", "message_id", "sender_user_id", "sender_username",
        "sender_name", "timestamp",
    )})
    result["source"] = "MAX"
    return result


def pair_linked_tg_requests(
    events: list[dict[str, Any]], manual_keys: set[str],
) -> tuple[dict[str, tuple[dict[str, Any], dict[str, Any]]], set[str]]:
    by_id = {
        (int(e["chat_id"]), str(e["message_id"])): e
        for e in events if e.get("type") == "max_message_created"
        and e.get("source") == "MAX" and e.get("chat_id") is not None
        and e.get("message_id")
    }
    candidates = defaultdict(list)
    for (chat_id, mid), reply in by_id.items():
        if str(reply.get("sender_user_id") or "") != _OLESYA_ID:
            continue
        if not _CONTACT.fullmatch(str(reply.get("text") or "").strip()):
            continue
        if not reply.get("has_linked_or_forwarded_message"):
            continue
        parent_mid = str(reply.get("reply_to_message_id") or "")
        if not parent_mid:
            parent_mid = _VERIFIED_REPLY_TARGETS.get((chat_id, mid), "")
        parent = by_id.get((chat_id, parent_mid))
        if not parent or str(parent.get("sender_user_id") or "") != _OLESYA_ID:
            continue
        if _event_key(parent) in manual_keys or _event_key(reply) in manual_keys:
            continue
        if not 0 < _timestamp(reply) - _timestamp(parent) <= 24 * 3600:
            continue
        # Already classified leads or service messages retain existing behavior.
        if classify_max_event(parent).get("classification") != NEEDS_REVIEW:
            continue
        if classify_max_event(reply).get("classification") != NEEDS_REVIEW:
            continue
        classification = _classify_pair(parent, reply)
        if classification:
            candidates[_event_key(parent)].append((classification, reply))

    # Multiple candidate contacts for the same request are ambiguous. Leave
    # every such record in review rather than selecting one by guesswork.
    pairs = {key: values[0] for key, values in candidates.items() if len(values) == 1}
    consumed = {_event_key(reply) for _, reply in pairs.values()}
    return pairs, consumed
