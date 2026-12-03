from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lead_control.parsers.marquiz import parse_marquiz_message
from lead_control.processor import normalize_updates, rebuild_leads_and_needs_review
from lead_control.daily_duplicates import apply_daily_phone_duplicate_policy


class MarquizParserTests(unittest.TestCase):
    def test_marquiz_sender_is_full_lead(self) -> None:
        message = {
            "from": {"username": "MarquizBot", "first_name": "MarquizBot"},
            "text": (
                '🎯 Заявка на квиз "Организуйте идеальное мероприятие в ресторане «Светлый»."\n\n'
                "Имя: Александр\n"
                "Телефон: +79036729289\n\n"
                "Какое мероприятие вы планируете?\n"
                "Корпоратив\n\n"
                "Сколько гостей ожидается?\n"
                "150+\n\n"
                "Уточните дату Вашего мероприятия?\n"
                "20.08.2026\n\n"
                "Какой формат мероприятия интересует?\n"
                "Банкет"
            ),
        }

        lead = parse_marquiz_message(message)

        self.assertIsNotNone(lead)
        assert lead is not None
        self.assertEqual(lead["source"], "MARQUIZ")
        self.assertEqual(lead["name"], "Александр")
        self.assertEqual(lead["phone_digits"], "79036729289")
        self.assertEqual(lead["event_type"], "Корпоратив")
        self.assertEqual(lead["event_format"], "Банкет")
        self.assertEqual(lead["event_date"], "2026-08-20")
        self.assertEqual(lead["guests_count"], 150)
        self.assertNotIn("ignored_reason", lead)

    def test_new_and_saved_test_messages_are_excluded_but_history_is_kept(self) -> None:
        chat_id = -1001645768111
        cases = [(6511, "test", "+79111111111"),
                 (6512, "test@marquiz.ru", "+79111111111"),
                 (6513, "Александр", "+79111111111"),
                 (6514, "test", "+79036729289"),
                 (6515, "Александр", "+79036729289")]
        updates = []
        for mid, name, phone in cases:
            updates.append({"update_id": mid + 10000, "message": {
                "message_id": mid, "date": 1796203548 + mid - 6511,
                "chat": {"id": chat_id}, "from": {"username": "MarquizBot"},
                "text": f"Имя: {name}\nТелефон: {phone}\n",
            }})
        events = normalize_updates(updates, chat_id, set())
        self.assertEqual(len(events), 5)
        self.assertEqual([e["ignored"] for e in events], [True, True, True, True, False])
        # Replay older saved history where the parser had not marked the tests.
        legacy = [dict(e, ignored=False, ignored_reason="") for e in events]
        for history in (events, legacy):
            leads, review = rebuild_leads_and_needs_review(history)
            apply_daily_phone_duplicate_policy(leads, history)
            self.assertEqual(len(leads), 1)
            self.assertEqual(leads[0]["identifier"]["value"], "79036729289")
            self.assertEqual(leads[0]["telegram"]["message_ids"], [6515])
            self.assertEqual(review, [])
            self.assertEqual(len(history), 5)


if __name__ == "__main__":
    unittest.main()
