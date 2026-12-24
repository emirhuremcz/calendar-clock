import sys, unittest
from datetime import datetime, date
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import accounts, edit, events, ics, reminders, store
events.LOCAL = ZoneInfo("Europe/Prague")
at = lambda *p: datetime(*p, tzinfo=events.LOCAL).timestamp()


def found(*lines, days=("2026-12-20", "2026-12-31")):
    text = "\r\n".join(["BEGIN:VCALENDAR", "BEGIN:VEVENT", "UID:u", "SUMMARY:<b>A&B</b>", *lines, "END:VEVENT", "END:VCALENDAR"])
    return events.collect(ics.read_text(text, "c"), {"c": {}}, *map(date.fromisoformat, days))[0]


def alarm(trigger): return ["BEGIN:VALARM", "ACTION:DISPLAY", trigger, "END:VALARM"]


class Reminders(unittest.TestCase):
    def times(self, *lines):
        return [w for w, _, _ in reminders.plan(found(*lines), at(2026, 12, 20), at(2026, 12, 31))]

    def test_when(self):
        timed = ["DTSTART;TZID=Europe/Prague:20261224T180000", "DTEND;TZID=Europe/Prague:20261224T190000"]
        self.assertEqual(self.times(*timed, *alarm("TRIGGER:-PT15M"), *alarm("TRIGGER;RELATED=END:PT0S")), [at(2026, 12, 24, 17, 45), at(2026, 12, 24, 19)])
        self.assertEqual(self.times("DTSTART;VALUE=DATE:20261224", *alarm("TRIGGER:PT9H")), [at(2026, 12, 24, 9)])
        self.assertEqual(self.times(*timed, *alarm("TRIGGER;VALUE=DATE-TIME:19760401T005545Z")), [])
        self.assertEqual(len(self.times(*timed, "RRULE:FREQ=DAILY;COUNT=3", *alarm("TRIGGER:-PT5M"))), 3)

    def test_after_sleep(self):
        e = found("DTSTART;TZID=Europe/Prague:20261224T180000", *alarm("TRIGGER:-PT15M"))
        planned = reminders.plan(e, at(2026, 12, 24, 12), at(2026, 12, 25))
        self.assertEqual(len(reminders.due_now(planned, at(2026, 12, 24, 17, 50))), 1)
        self.assertEqual(len(reminders.due_now(planned, at(2026, 12, 24, 20))), 0)
        self.assertEqual(len(reminders.due_now(planned, at(2026, 12, 24, 17, 40))), 0)

    def test_message_has_no_markup(self):
        e = found("DTSTART;TZID=Europe/Prague:20261224T180000", "DTEND;TZID=Europe/Prague:20261224T190000", "LOCATION:<img src=x>")[0]
        title, body = reminders.message(at(2026, 12, 24, 18), e, at(2026, 12, 23, 10))
        self.assertEqual((title, body), ("<b>A&B</b>", "Tomorrow 18:00 – 19:00\n&lt;img src=x&gt;"))

    def test_many_become_one(self):
        title, body = reminders.together([(f"<i>{n}", "Tomorrow\nx") for n in range(9)])
        self.assertEqual((title, len(body.splitlines()), body.splitlines()[0], body.splitlines()[-1]), ("9 events", 7, "&lt;i&gt;0 · Tomorrow", "+3 more"))

    def test_show_and_until(self):
        text = edit.new_text("u", {"title": "T", "start": "2026-12-24T18:00", "end": "2026-12-24T19:00", "rrule": "FREQ=DAILY;UNTIL=20261226", "reminders": [15, 60]})
        self.assertIn("UNTIL=20261226T225959Z", text)
        entry = {"id": "c", "source": "caldav", "writable": True, "sendChanges": True, "name": "n", "color": "#ffffff", "account": "a"}
        with mock.patch.object(events, "load_all", lambda: ({}, ics.read_text(text, "c"), 0)), mock.patch.object(store, "load_config", lambda: {"calendars": [entry]}), mock.patch.object(store, "synced", lambda i: True):
            s = events.show("c", "u")
            self.assertEqual((s["start"], s["end"], s["rrule"], s["reminders"], s["locked"], s["timesLocked"]), ("2026-12-24T18:00", "2026-12-24T19:00", "FREQ=DAILY;UNTIL=20261226", [15, 60], "", False))
            whole = edit.changed_text(text, {"allDay": True, "start": "2026-12-24", "end": "2026-12-24", "reminders": [-540]})
            self.assertIn("UNTIL=20261226\r\n", whole); self.assertIn("TRIGGER:PT540M", whole)

    def test_switch_waits_for_unsent(self):
        config = {"calendars": [{"id": "c", "enabled": True}]}
        with mock.patch.object(accounts, "load_config", lambda: config), mock.patch.object(accounts, "save_config", lambda c: None), mock.patch.object(store, "load_state", lambda: {"c": {"pending": True}}), mock.patch.object(accounts.subprocess, "run"):
            with self.assertRaises(accounts.Unsent): accounts.switch("c", False)
            self.assertTrue(config["calendars"][0]["enabled"])


unittest.main()
