"""The command line, on a made-up calendar in a folder of its own; nothing is sent anywhere."""
import json, os, subprocess, sys, tempfile, unittest
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
CODE = Path(__file__).parent.parent
GUEST = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:tudji\r\nDTSTART:20261224T100000Z\r\nDTEND:20261224T110000Z\r\nSUMMARY:Poziv\x1b[31m\r\nORGANIZER:mailto:x@y.cz\r\nATTENDEE:mailto:ja@x.cz\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"


class Cli(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); t = Path(folder.name)
        self.env = os.environ | {"XDG_CONFIG_HOME": str(t / "c"), "XDG_DATA_HOME": str(t / "d"), "XDG_STATE_HOME": str(t / "s"), "CALENDAR_CLOCK_THUNDERBIRD": str(t / "none"), "TZ": "Europe/Prague"}
        entry = lambda key, name, **more: {"id": key, "name": name, "color": "#fff", "source": "caldav", "url": "https://localhost:1/", "user": "ja@x.cz", "address": "ja@x.cz", "account": "x", "writable": True, "sendChanges": True, "invites": True} | more
        config = {"version": 1, "default": "k", "calendars": [entry("k", "Posao"), entry("r", "Praznici", writable=False), entry("o", "Ugašen", enabled=False), entry("a", "Isti"), entry("b", "Isti")]}
        for path, value in ((t / "c/calendar-clock/calendars.json", config), (t / "s/calendar-clock/sync.json", {key: {"lastSync": 1} for key in "kroab"})):
            path.parent.mkdir(parents=True); path.write_text(json.dumps(value))
        for key in "kroab": (t / "d/calendar-clock" / key).mkdir(parents=True)
        self.folder = t / "d/calendar-clock/k"

    def cli(self, *arguments, code=0, raw=False):
        done = subprocess.run([CODE / "cli.py", *arguments, *([] if raw else ["--json"])], env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, code, (arguments, done.stdout, done.stderr))
        return done.stdout if raw else json.loads(done.stdout) if done.stdout else {}

    def add(self, *arguments): return self.cli("add", *arguments, "--no-sync")["uid"]

    def test_the_whole_round(self):
        uid = self.add("Zubar, kod doktora", "--start", "2026-12-28T10:00", "--location", "Praha", "--notes", "a\nb", "--remind", "15m", "--remind", "1d", "--free", "--private")
        found = self.cli("list", "2026-12-28")["events"]
        self.assertEqual([(e["uid"], e["title"], e["startTime"], e["endTime"], e["calendarName"]) for e in found], [(uid, "Zubar, kod doktora", "10:00", "11:00", "Posao")])
        one = self.cli("get", "posao", uid)
        self.assertEqual((one["reminders"], one["busy"], one["private"], one["description"], one["location"]), ([15, 1440], False, True, "a\nb", "Praha"))
        self.assertFalse(self.cli("edit", "Posao", uid, "--start", "12:30", "--no-sync")["sent"])  # keeps its day and length
        one = self.cli("get", "k", uid); self.assertEqual((one["start"], one["end"], one["title"], one["private"]), ("2026-12-28T12:30", "2026-12-28T13:30", "Zubar, kod doktora", True))
        self.cli("edit", "k", uid, "--title", "Novo", "--remind", "none", "--busy", "--public", "--location", "", "--no-sync")
        one = self.cli("get", "k", uid); self.assertEqual((one["title"], one["reminders"], one["busy"], one["private"], one["location"], one["start"]), ("Novo", [], True, False, "", "2026-12-28T12:30"))
        self.assertIn(uid, self.cli("list", "2026-12-28", "--ids", raw=True)); self.cli("delete", "k", uid, "--no-sync")
        self.assertEqual(self.cli("list", "2026-12-28")["events"], []); self.assertEqual(list(self.folder.glob("*.ics")), [])

    def test_whole_days_and_repeats(self):
        uid = self.add("Odmor", "--start", "2026-12-28", "--end", "2026-12-30", "--remind", "09:00"); one = self.cli("get", "k", uid)
        self.assertEqual((one["allDay"], one["start"], one["end"], one["reminders"]), (True, "2026-12-28", "2026-12-30", [-540]))
        self.cli("edit", "k", uid, "--start", "2027-01-04", "--no-sync"); one = self.cli("get", "k", uid); self.assertEqual((one["start"], one["end"]), ("2027-01-04", "2027-01-06"))
        self.cli("edit", "k", uid, "--start", "2027-01-04T08:00", "--no-sync"); one = self.cli("get", "k", uid); self.assertEqual((one["allDay"], one["end"]), (False, "2027-01-04T09:00"))
        uid = self.add("Sastanak", "--start", "2026-12-07 09:00", "--end", "09:30", "--repeat", "weekly", "--until", "2026-12-21")
        self.assertEqual([e["firstDay"] for e in self.cli("list", "2026-12-01", "2026-12-31")["events"]], ["2026-12-07", "2026-12-14", "2026-12-21"])
        self.cli("edit", "k", uid, "--repeat", "none", "--no-sync"); self.assertEqual(self.cli("get", "k", uid)["rrule"], "")
        self.add("Sutra", "--start", "tomorrow 10:00"); self.assertEqual([e["title"] for e in self.cli("list", "tomorrow")["events"]], ["Sutra"])
        self.assertEqual(self.cli("list", (date.today() + timedelta(days=1)).isoformat())["events"], self.cli("list", "tomorrow")["events"])

    def test_refusals_change_nothing(self):
        start = ("--start", "2026-12-28T10:00")
        for arguments, code in ((("add", "x", *start, "--calendar", "Praznici"), "read-only"), (("add", "x", *start, "--calendar", "Ugašen"), "read-only"), (("add", "x", *start, "--calendar", "Isti"), "many-calendars"),
                                (("add", "x", *start, "--calendar", "nema"), "no-such-calendar"), (("add", " ", *start), "no-title"), (("add", "x", "--start", "28.12."), "bad-time"), (("add", "x", "--start", "2026-02-30"), "bad-time"),
                                (("add", "x", *start, "--end", "09:00"), "end-before-start"), (("add", "x", *start, "--end", "2026-12-29"), "bad-time"), (("add", "x", *start, "--url", "javascript:1"), "bad-url"),
                                (("add", "x", *start, "--repeat", "often"), "bad-repeat"), (("add", "x", *start, "--until", "2026-12-30"), "bad-repeat"), (("add", "x", *start, "--remind", "soon"), "bad-reminder"),
                                (("add", "x", *start, "--guest", "a@b.cz"), "ask-guests"), (("get", "k", "nema"), "not-found"), (("delete", "k", "nema"), "not-found"), (("list", "2026-12-28", "2026-12-01"), "bad-time")):
            with self.subTest(arguments): answer = self.cli(*arguments, code=1); self.assertEqual(answer["error"], code); self.assertTrue(answer["message"])
        self.cli("add", "x", code=2, raw=True); self.cli("nema", code=2, raw=True); self.assertEqual(list(self.folder.parent.rglob("*.ics")), [])

    def test_guests_and_what_others_wrote(self):
        uid = self.add("Ručak", "--start", "2026-12-28T12:00", "--guest", "a@b.cz", "--notify"); self.assertEqual([g["email"] for g in self.cli("get", "k", uid)["guests"]], ["a@b.cz"])
        for command in (("edit", "k", uid, "--title", "y"), ("delete", "k", uid)): self.assertEqual(self.cli(*command, "--no-sync", code=1)["error"], "ask-guests")
        (self.folder / "t.ics").write_text(GUEST, newline="")
        for command in (("edit", "k", "tudji", "--title", "y", "--notify"), ("delete", "k", "tudji", "--notify")): self.assertEqual(self.cli(*command, "--no-sync", code=1)["error"], "invited")
        self.assertNotIn("\x1b", self.cli("list", "2026-12-24", raw=True)); self.assertNotIn("\x1b", self.cli("get", "k", "tudji", raw=True))

    def test_no_sync_holds_back_google_guests(self):
        path = Path(self.env["XDG_CONFIG_HOME"]) / "calendar-clock/calendars.json"; config = json.loads(path.read_text())
        config["calendars"][0] |= {"auth": "google", "url": "https://localhost:1/caldav/v2/ja%40x.cz/events/"}; path.write_text(json.dumps(config))
        start = ("--start", "2026-12-28T10:00")
        def held(*command):
            answer = self.cli(*command, "--notify", "--no-sync", code=1); self.assertEqual(answer["error"], "google-guests"); self.assertIn("--no-sync", answer["message"])
        held("add", "x", *start, "--guest", "a@b.cz"); self.assertEqual(list(self.folder.glob("*.ics")), [])
        uid = self.add("Bez gostiju", *start); held("edit", "k", uid, "--guest", "a@b.cz")
        file = self.folder / "g.ics"; file.write_text(GUEST.replace("x@y.cz", "ja@x.cz").replace("ATTENDEE:mailto:ja@x.cz", "ATTENDEE:mailto:a@b.cz"), newline=""); before = file.read_bytes()
        held("edit", "k", "tudji", "--title", "y"); held("edit", "k", "tudji", "--guest", "none"); held("delete", "k", "tudji"); self.assertEqual(file.read_bytes(), before)

    def test_the_guide_has_every_option(self):
        guide = (CODE / "COMMAND.md").read_text(); import re
        for command in ("calendars", "list", "get", "add", "edit", "delete", "sync"):
            self.assertIn(f"calendar-clock {command}", guide)
            for option in re.findall(r"--[a-z-]+", self.cli(command, "--help", raw=True)): self.assertIn(option, guide)


unittest.main()
