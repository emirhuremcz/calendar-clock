import sys, tempfile, unittest
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import events, ics, sync

events.LOCAL = ZoneInfo("Europe/Prague")
OWN = """BEGIN:VTIMEZONE
TZID:Moja zona
BEGIN:STANDARD
DTSTART:19701025T030000
RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=10
TZOFFSETFROM:+0100
TZOFFSETTO:+0000
END:STANDARD
BEGIN:DAYLIGHT
DTSTART:19700329T020000
RRULE:FREQ=YEARLY;BYDAY=-1SU;BYMONTH=3
TZOFFSETFROM:+0000
TZOFFSETTO:+0100
END:DAYLIGHT
END:VTIMEZONE
"""


def show(body, first="2026-01-01", last="2026-12-31", zone=""):
    items = ics.read_text(f"BEGIN:VCALENDAR\n{zone}{body}\nEND:VCALENDAR".replace("\n", "\r\n"), "c")
    found, failed = events.collect(items, {"c": {}}, date.fromisoformat(first), date.fromisoformat(last))
    assert failed == 0
    return [(e["firstDay"], e["lastDay"], e["startTime"], e["endTime"]) for e in found], found


def event(*lines):
    return "\n".join(["BEGIN:VEVENT", "UID:u", *lines, "END:VEVENT"])


class Ics(unittest.TestCase):
    def test_text_folding_and_alarm(self):
        _, found = show(event("DTSTART;TZID=Europe/Prague:20261204T120000", "DTEND;TZID=Europe/Prague:20261204T133000",
                              "SUMMARY:Ručak\\, važ", " no\\; ok", 'LOCATION;ALTREP="http://a:b/;c":Praha', "DESCRIPTION:a\\nb\\\\n",
                              "BEGIN:VALARM", "DESCRIPTION:alarm", "TRIGGER:-PT15M", "END:VALARM"))
        e = found[0]
        self.assertEqual((e["title"], e["location"], e["description"], e["startTime"], e["endTime"]),
                         ("Ručak, važno; ok", "Praha", "a\nb\\n", "12:00", "13:30"))

    def test_all_day_and_missing_end(self):
        self.assertEqual(show(event("DTSTART;VALUE=DATE:20261224", "DTEND;VALUE=DATE:20261227"))[0], [("2026-12-24", "2026-12-26", "", "")])
        self.assertEqual(show(event("DTSTART;VALUE=DATE:20261224"))[0], [("2026-12-24", "2026-12-24", "", "")])
        self.assertEqual(show(event("DTSTART:20261224T100000Z", "DURATION:PT1H30M"))[0], [("2026-12-24", "2026-12-24", "11:00", "12:30")])

    def test_zones(self):
        self.assertEqual(show(event("DTSTART;TZID=/mozilla.org/2005/Europe/London:20260701T090000"))[0][0][2], "10:00")
        self.assertEqual([d[2] for d in show(event("DTSTART;TZID=Moja zona:20261019T090000", "RRULE:FREQ=WEEKLY;COUNT=2"), zone=OWN)[0]],
                         ["10:00", "10:00"])
        self.assertEqual(show(event("DTSTART:20260701T090000"))[0][0][2], "09:00")

    def test_series_with_exception(self):
        master = event("DTSTART;TZID=Europe/Prague:20261201T090000", "DTEND;TZID=Europe/Prague:20261201T100000",
                       "RRULE:FREQ=DAILY;COUNT=4", "EXDATE;TZID=Europe/Prague:20261202T090000")
        moved = event("RECURRENCE-ID;TZID=Europe/Prague:20261203T090000", "DTSTART;TZID=Europe/Prague:20261203T150000",
                      "DTEND;TZID=Europe/Prague:20261203T160000")
        gone = event("RECURRENCE-ID;TZID=Europe/Prague:20261204T090000", "DTSTART;TZID=Europe/Prague:20261204T090000", "STATUS:CANCELLED")
        self.assertEqual([d[0::2] for d in show("\n".join([master, moved, gone]))[0]], [("2026-12-01", "09:00"), ("2026-12-03", "15:00")])

    def test_bad_file_is_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.ics").write_text("BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:x\nEND:VEVENT\nEND:VCALENDAR")
            Path(folder, "b.ics").write_text("BEGIN:VCALENDAR\n" + event("DTSTART:20261224T100000Z") + "\nEND:VCALENDAR")
            items, bad = ics.read_folder(Path(folder), "c")
            self.assertEqual((len(items), bad), (1, 1))

    def test_sync_settings(self):
        text = sync.config_text([{"id": "a-1", "url": "https://dav.example/c/", "user": 'ja"@x'}])
        self.assertIn("read_only = true", text)
        self.assertIn('"server", "dav.example"', text)
        self.assertEqual(sync.kind_of("error: 401, message='Unauthorized'"), "password")
        self.assertEqual(sync.kind_of("Cannot connect to host"), "network")


class Meetings(unittest.TestCase):
    def test_where_join_leads(self):
        for item, link in (({"location": "https://us02web.zoom.us/j/123?pwd=a"}, "https://us02web.zoom.us/j/123?pwd=a"), ({"description": 'Tu: <a href="https://teams.microsoft.com/l/meetup-join/19%3a?x=1&amp;y=2">x</a>'}, "https://teams.microsoft.com/l/meetup-join/19%3a?x=1&y=2"),
                           ({"description": "dođi (https://meet.google.com/abc-defg-hij)."}, "https://meet.google.com/abc-defg-hij"), ({"conference": "https://meet.firma.cz/x"}, "https://meet.firma.cz/x"),
                           ({"conference": "javascript:alert(1)"}, ""), ({"description": "https://evilzoom.us/j/1 https://zoom.us.evil.com/j/1 http://zoom.us/j/1 https://zoom.us/pricing https://a.cz"}, ""), ({}, "")):
            self.assertEqual(ics.meeting(item), link)


unittest.main()
