from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lead_control.max_client import normalize_max_update
from lead_control.max_edits import apply_max_message_edits
from lead_control.processor import rebuild_leads_and_needs_review
from lead_control.daily_duplicates import apply_daily_phone_duplicate_policy
from lead_control.lead_enrichment import enrich_leads_from_events

CHAT = -71704692523093
PARENT = "mid.ffffbec8f345ffab01a24132343a46c5"
REPLY = "mid.ffffbec8f345ffab01a24138df8e3f6b"
TEXT = "Добрый день! поскажите пожалуйста стоимость проведения свадьбы до 30 человек, на 20 марта 2027"


def event(mid, text, ts, **extra):
    return {"type": "max_message_created", "source": "MAX", "chat_id": CHAT,
            "message_id": mid, "text": text, "timestamp": ts,
            "sender_user_id": 48906491, "sender_name": "Олеся",
            "has_linked_or_forwarded_message": False, **extra}


def pair(parent_mid=PARENT, reply_mid=REPLY, **extra):
    return [
        event(parent_mid, TEXT, 1796390138938),
        event(reply_mid, "@Zinaida_zagulina", 1796390576014,
              **{"has_linked_or_forwarded_message": True, **extra}),
    ]


def review_items(events):
    return [{"channel": "MAX", "chat_id": CHAT, "message_id": e["message_id"],
             "text": e["text"], "timestamp": e["timestamp"],
             "status": "NEEDS_REVIEW"} for e in events]


def raw_update(link_type="reply", update_type="message_created"):
    return {"update_type": update_type, "timestamp": 1796390576014,
            "message": {"recipient": {"chat_id": CHAT},
                        "sender": {"user_id": 48906491, "name": "Олеся"},
                        "body": {"mid": "mid.reply", "text": "@Zinaida_zagulina"},
                        "link": {"type": link_type, "message": {"mid": "mid.parent", "text": TEXT}}}}


class LinkedRequestsTests(unittest.TestCase):
    def assert_one_request(self, events):
        leads, review = rebuild_leads_and_needs_review(events, review_items(events))
        enrich_leads_from_events(leads, events)
        apply_daily_phone_duplicate_policy(leads, events)
        self.assertEqual(len(leads), 1)
        self.assertEqual(review, [])
        lead = leads[0]
        self.assertEqual(lead["source"], "Заявка с ТГ")
        self.assertEqual(lead["received_at"], "2026-12-04T16:15:38+03:00")
        self.assertEqual(lead["event_date"], "2027-03-20")
        self.assertEqual(lead["fields"]["event_type"], "Свадьба")
        self.assertEqual(lead["fields"]["guests_max"], 30)
        self.assertIsNone(lead["fields"]["guests_count"])
        self.assertEqual(lead["identifier"], {"type": "telegram_username", "value": "zinaida_zagulina"})
        self.assertEqual(lead["name"], "")
        self.assertTrue(lead["crm_required"])
        self.assertEqual(lead["status"], "PENDING")
        self.assertEqual(lead["max"]["message_ids"], [e["message_id"] for e in events])

    def test_user_verified_historical_pair(self):
        events = pair()
        self.assert_one_request(events)
        self.assertEqual(events[0]["text"], TEXT)
        self.assertEqual(events[1]["text"], "@Zinaida_zagulina")

    def test_new_explicit_reply(self):
        events = pair("mid.parent", "mid.reply", reply_to_message_id="mid.parent")
        self.assert_one_request(events)

    def test_never_join_by_adjacency_or_forward_flag(self):
        for events in (
            pair("mid.parent", "mid.reply"),
            pair("mid.parent", "mid.reply", reply_to_message_id="mid.other"),
            pair("mid.parent", "mid.reply", reply_to_message_id="mid.parent", sender_user_id=123),
        ):
            leads, review = rebuild_leads_and_needs_review(events)
            self.assertEqual(leads, [])
            self.assertEqual(len(review), 2)

    def test_conflicting_contact_replies_stay_in_review(self):
        events = pair("mid.parent", "mid.reply", reply_to_message_id="mid.parent")
        events.append(event("mid.reply2", "@Other_contact", 1796390586014,
                            has_linked_or_forwarded_message=True, reply_to_message_id="mid.parent"))
        leads, review = rebuild_leads_and_needs_review(events)
        self.assertEqual(leads, [])
        self.assertEqual(len(review), 3)

    def test_existing_manual_decision_wins(self):
        events = pair()
        overrides = [{"channel": "MAX", "chat_id": CHAT, "message_id": REPLY,
                      "decision": "IGNORE", "decided_at": "2026-12-04T21:00:00+03:00"}]
        leads, review = rebuild_leads_and_needs_review(events, review_items(events), overrides)
        self.assertEqual(leads, [])
        self.assertEqual([x["message_id"] for x in review], [PARENT])

    def test_normalization_keeps_reply_target_but_not_forward(self):
        normalized = normalize_max_update(raw_update())
        self.assertEqual(normalized["reply_to_message_id"], "mid.parent")
        self.assertNotIn("reply_to_message_id", normalize_max_update(raw_update("forward")))

    def test_edit_preserves_reply_target(self):
        events = pair("mid.parent", "mid.reply")
        self.assertTrue(apply_max_message_edits(events, [raw_update(update_type="message_edited")], CHAT))
        self.assertEqual(events[1]["reply_to_message_id"], "mid.parent")
        self.assert_one_request(events)


if __name__ == "__main__":
    unittest.main()
