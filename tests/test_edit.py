import json, sys, tempfile, unittest
from datetime import date
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import edit, events, ics, store, sync

events.LOCAL = ZoneInfo("Europe/Prague")
OLD = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:stari
DTSTART;TZID=America/New_York:20261224T100000
DTEND;TZID=America/New_York:20261224T110000
SUMMARY:Staro
X-MOJE;A="b:c":ostaje
SEQUENCE:4
BEGIN:VALARM
ACTION:DISPLAY
TRIGGER:-PT5M
DESCRIPTION:x
END:VALARM
END:VEVENT
END:VCALENDAR
""".replace("\n", "\r\n")


def read(text, first="2026-01-01", last="2027-12-31"):
    return events.collect(ics.read_text(text, "c"), {"c": {}}, date.fromisoformat(first), date.fromisoformat(last))[0]


def new(**fields):
    return edit.new_text("u", {"title": "T", "start": "2026-12-24T18:00", "end": "2026-12-24T19:30"} | fields)


class Edit(unittest.TestCase):
    def test_new(self):
        text = new(title="Čaj, kolač; \\ i\nред", location="Praha", description="a\n" + "š" * 200, url="https://x.cz/a?b=1,2",
                   reminders=[15, 0], private=True, busy=False)
        self.assertTrue(all(len(line.encode()) <= 75 for line in text.split("\r\n")))
        e = read(text)[0]
        self.assertEqual((e["title"], e["description"], e["url"], e["firstDay"], e["startTime"], e["endTime"]),
                         ("Čaj, kolač; \\ i\nред", "a\n" + "š" * 200, "https://x.cz/a?b=1,2", "2026-12-24", "18:00", "19:30"))
        self.assertEqual(text.count("BEGIN:VALARM"), 2)
        self.assertIn("CLASS:PRIVATE", text); self.assertIn("TRANSP:TRANSPARENT", text)

    def test_zone_block_is_right(self):
        block = "\r\n".join(edit.timezone_lines(events.LOCAL, 2026)).replace("Europe/Prague", "Moja")
        text = new(rrule="FREQ=WEEKLY;COUNT=30", start="2026-09-01T09:00", end="2026-09-01T10:00")
        own = text.replace("Europe/Prague", "Moja")
        self.assertIn(block, own)
        self.assertEqual({(e["startTime"], e["endTime"]) for e in read(own)}, {("09:00", "10:00")})

    def test_all_day_last_day_is_included(self):
        e = read(new(allDay=True, start="2026-12-24", end="2026-12-26"))[0]
        self.assertEqual((e["firstDay"], e["lastDay"], e["allDay"]), ("2026-12-24", "2026-12-26", True))

    def test_update_keeps_the_rest(self):
        text = edit.changed_text(OLD, {"title": "Novo"})
        for kept in ('X-MOJE;A="b:c":ostaje', "DTSTART;TZID=America/New_York:20261224T100000", "TRIGGER:-PT5M", "SEQUENCE:5"):
            self.assertIn(kept, text)
        self.assertNotIn("VTIMEZONE", text)
        moved = edit.changed_text(OLD, {"allDay": False, "start": "2026-12-25T08:00", "end": "2026-12-25T09:00", "reminders": []})
        self.assertEqual([(e["firstDay"], e["startTime"]) for e in read(moved)], [("2026-12-25", "08:00")])
        self.assertNotIn("VALARM", moved)
        # A meeting elsewhere goes on following the clocks there.
        self.assertIn("DTSTART;TZID=America/New_York:20261225T020000", moved); self.assertIn("DTEND;TZID=America/New_York:20261225T030000", moved)
        weekly = edit.changed_text(OLD, {"allDay": False, "start": "2027-03-08T15:00", "end": "2027-03-08T16:00", "rrule": "FREQ=WEEKLY"})
        self.assertEqual([e["startTime"] for e in read(weekly, last="2027-04-01")], ["15:00", "14:00", "14:00", "15:00"])
        whole = edit.changed_text(OLD, {"allDay": True, "start": "2026-12-25", "end": "2026-12-25"}); self.assertIn("DTSTART;VALUE=DATE:20261225", whole)
        self.assertIn("DTSTART;TZID=Europe/Prague:20261226T080000", edit.changed_text(whole, {"allDay": False, "start": "2026-12-26T08:00", "end": "2026-12-26T09:00"}))

    def test_a_reminder_at_one_moment_stays(self):
        fixed = "BEGIN:VALARM\r\nACTION:DISPLAY\r\nTRIGGER;VALUE=DATE-TIME:20261224T080000Z\r\nEND:VALARM\r\n"
        text = edit.changed_text(OLD.replace("END:VEVENT", fixed + "END:VEVENT"), {"reminders": [30]})
        self.assertEqual(ics.read_text(text, "c")[0]["alarms"], [{"at": 1798099200}, {"offset": -1800}])
        none = fixed.replace("DISPLAY", "NONE"); self.assertNotIn("ACTION:NONE", edit.changed_text(OLD.replace("END:VEVENT", none + "END:VEVENT"), {"reminders": [30]}))

    def test_refusals(self):
        for fields, code in (({"title": " "}, "no-title"), ({"end": "2026-12-24T17:00"}, "end-before-start"), ({"start": "x"}, "bad-time"),
                             ({"rrule": "FREQ=DAILY\r\nATTENDEE:mailto:a@b"}, "bad-repeat"), ({"url": "javascript:1"}, "bad-url"),
                             ({"url": "https://a\r\nX:1"}, "bad-url"), ({"reminders": [-2000]}, "bad-reminder")):
            with self.assertRaises(edit.Refused) as caught: new(**fields)
            self.assertEqual(str(caught.exception), code)
        self.assertNotIn("\r\nATTENDEE", new(title="a\r\nATTENDEE:mailto:x@y"))
        with self.assertRaises(edit.Refused):
            edit.changed_text(OLD.replace("SEQUENCE:4", "ATTENDEE:mailto:a@b"), {"title": "x"}, "ja@x.cz")

    def test_files(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); entry = {"id": "k", "source": "caldav", "writable": True, "sendChanges": True, "url": "https://a/", "user": "u"}
            with mock.patch.object(store, "CONFIG", t / "c.json"), mock.patch.object(store, "DATA", t / "d"), mock.patch.object(store, "STATE", t / "s"):
                store.save_config({"calendars": [entry]}); (t / "d/k").mkdir(parents=True)
                store.write_json(t / "s/sync.json", {"k": {"lastSync": 1}})
                uid = edit.change("create", "k", None, {"title": "a", "start": "2026-12-24T18:00", "end": "2026-12-24T19:00"})
                edit.change("update", "k", uid, {"title": "b"})
                self.assertIn("SUMMARY:b", edit.find(t / "d/k", uid)[1])
                edit.change("delete", "k", uid, {})
                self.assertTrue(store.load_state()["k"]["emptied"])
                self.assertIn("read_only = false", sync.config_text([entry]))
                store.save_config({"calendars": [entry | {"enabled": False}]})
                with self.assertRaises(edit.Refused) as off: edit.change("create", "k", None, {"title": "a", "start": "2026-12-24T18:00", "end": "2026-12-24T19:00"})
                self.assertEqual((str(off.exception), list((t / "d/k").iterdir())), ("read-only", []))
                for wrong in ([], {"calendars": {}}, {"calendars": ["k"]}):
                    store.CONFIG.write_text(json.dumps(wrong))
                    with self.assertRaises(ValueError): store.load_config()
                (t / "s/sync.json").write_text("[]"); (t / "s/online.json").write_text("[]"); self.assertEqual((store.load_state(), store.load_online()), ({}, {"refused": [], "leftOut": []}))
                entry.pop("sendChanges"); store.save_config({"calendars": [entry]})
                self.assertIn("read_only = true", sync.config_text([entry]))
                with self.assertRaises(edit.Refused): edit.change("create", "k", None, {})


unittest.main()
