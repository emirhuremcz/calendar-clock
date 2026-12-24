from unittest import mock
import sys, unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import events

events.LOCAL = ZoneInfo("Europe/Prague")
CAL = {"c": {}}


def us(*parts, tz="floating"):
    zone = timezone.utc if tz == "floating" else ZoneInfo(tz)
    return int(datetime(*parts, tzinfo=zone).timestamp() * 1_000_000)


def item(start, end, tz="Europe/Prague", rules=(), **more):
    base = dict(calendar="c", uid="u", title="x", location=None, description=None, url=None, status=None,
                all_day=tz == "floating", start=us(*start, tz=tz), end=us(*end, tz=tz), tz=tz, end_tz=tz,
                recurrence_id=None, recurrence_tz=None, rules=list(rules))
    return base | more


def days(items, first, last):
    found, failed = events.collect(items, CAL, date.fromisoformat(first), date.fromisoformat(last))
    assert failed == 0
    return [(e["firstDay"], e["lastDay"], e["startTime"], e["endTime"]) for e in found]


class Events(unittest.TestCase):
    def test_all_day_is_one_day(self):
        i = item((2026, 12, 24), (2026, 12, 25), tz="floating")
        self.assertEqual(days([i], "2026-12-01", "2026-12-31"), [("2026-12-24", "2026-12-24", "", "")])
        self.assertEqual(days([i], "2026-12-25", "2026-12-31"), [])

    def test_ends_at_midnight(self):
        i = item((2026, 12, 24, 20), (2026, 12, 25, 0))
        self.assertEqual(days([i], "2026-12-01", "2026-12-31"), [("2026-12-24", "2026-12-24", "20:00", "00:00")])

    def test_multi_day_from_before_window(self):
        i = item((2026, 11, 28), (2026, 12, 3), tz="floating")
        self.assertEqual(days([i], "2026-12-01", "2026-12-31"), [("2026-11-28", "2026-12-02", "", "")])

    def test_weekly_keeps_wall_time_over_dst(self):
        i = item((2026, 10, 19, 9), (2026, 10, 19, 10), rules=["RRULE:FREQ=WEEKLY;UNTIL=20261102T080000Z"])
        self.assertEqual([d[0::2] for d in days([i], "2026-10-01", "2026-11-30")],
                         [("2026-10-19", "09:00"), ("2026-10-26", "09:00"), ("2026-11-02", "09:00")])

    def test_all_day_until_is_inclusive(self):
        i = item((2026, 12, 1), (2026, 12, 2), tz="floating", rules=["RRULE:FREQ=DAILY;UNTIL=20261203"])
        self.assertEqual(len(days([i], "2026-12-01", "2026-12-31")), 3)

    def test_exdate_and_moved_occurrence(self):
        master = item((2026, 12, 1, 9), (2026, 12, 1, 10),
                      rules=["RRULE:FREQ=DAILY;COUNT=4", "EXDATE;TZID=Europe/Prague:20261202T090000"])
        moved = item((2026, 12, 3, 15), (2026, 12, 3, 16),
                     recurrence_id=us(2026, 12, 3, 9, tz="Europe/Prague"), recurrence_tz="Europe/Prague")
        self.assertEqual([d[0::2] for d in days([master, moved], "2026-12-01", "2026-12-31")],
                         [("2026-12-01", "09:00"), ("2026-12-03", "15:00"), ("2026-12-04", "09:00")])

    def test_other_zone(self):
        i = item((2026, 12, 24, 20), (2026, 12, 24, 21), tz="America/New_York")
        self.assertEqual(days([i], "2026-12-25", "2026-12-25"), [("2026-12-25", "2026-12-25", "02:00", "03:00")])

    def test_birthday_from_before_1970(self):
        i = item((1961, 5, 4), (1961, 5, 5), tz="floating", rules=["RRULE:FREQ=YEARLY"])
        self.assertEqual(days([i], "2026-05-01", "2026-05-31"), [("2026-05-04", "2026-05-04", "", "")])

    def test_cancelled_and_disabled(self):
        i = item((2026, 12, 24, 20), (2026, 12, 24, 21), status="CANCELLED")
        j = item((2026, 12, 24, 20), (2026, 12, 24, 21), calendar="off")
        self.assertEqual(days([i, j], "2026-12-01", "2026-12-31"), [])



class Hostile(unittest.TestCase):
    def test_a_rule_that_never_ends_does_not_stop_the_rest(self):
        import time, ics
        one = lambda uid, rule: f"BEGIN:VEVENT\r\nUID:{uid}\r\nSUMMARY:{uid}\r\nDTSTART:20000101T000000Z\r\nRRULE:{rule}\r\nEND:VEVENT\r\n"
        rules = ["FREQ=SECONDLY", "FREQ=MINUTELY", "FREQ=HOURLY;BYSECOND=59;BYMONTH=2;BYMONTHDAY=30"] + ["FREQ=DAILY;BYMONTH=2;BYMONTHDAY=30"] * 20 + ["FREQ=WEEKLY"]
        began = time.monotonic(); items = [i for n, rule in enumerate(rules) for i in ics.read_text("BEGIN:VCALENDAR\r\n" + one(n, rule) + "END:VCALENDAR\r\n", "c")]
        found, failed = events.collect(items, {"c": {}}, date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual({e["uid"] for e in found}, {str(len(rules) - 1)}); self.assertGreaterEqual(failed, 3); self.assertLess(time.monotonic() - began, 8)

    def test_a_new_user_has_an_empty_calendar(self):
        with mock.patch.object(events.store, "load_config", lambda: {"calendars": []}), mock.patch.object(events, "THUNDERBIRD", Path("/nema")): self.assertEqual(events.load_all(), ({}, [], 0))


unittest.main()
