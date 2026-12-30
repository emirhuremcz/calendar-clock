"""Microsoft Graph with a made-up server."""
import json, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import accounts, edit, events, graph, online, store, sync

PRAGUE, UTC = ZoneInfo("Europe/Prague"), timezone.utc
DAY0 = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0, tzinfo=None) - timedelta(days=28)
at = lambda t: {"dateTime": t.strftime("%Y-%m-%dT%H:%M:%S.0000000"), "timeZone": "UTC"}
utc = lambda t, zone=PRAGUE: t.replace(tzinfo=zone).astimezone(UTC)
ALL = lambda t: t.replace(hour=0)


def event(id, start, minutes=60, zone=PRAGUE, **more):
    return {"id": id, "@odata.etag": id + "-1", "type": "singleInstance", "subject": id, "start": at(utc(start, zone)), "end": at(utc(start + timedelta(minutes=minutes), zone)),
            "isOrganizer": True, "isAllDay": False, "showAs": "busy", "sensitivity": "normal"} | more


def weekly(id, start, zone=PRAGUE, zone_name="Central Europe Standard Time", skip=(), moved=(), count=6):
    """A series and its days; skip and moved are the numbers of days."""
    day = lambda n: start + timedelta(weeks=n)
    names = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    master = event(id, start, zone=zone, type="seriesMaster", originalStartTimeZone=zone_name, recurrence={
        "pattern": {"type": "weekly", "interval": 1, "daysOfWeek": [names[start.weekday()]], "firstDayOfWeek": "monday"}, "range": {"type": "numbered", "numberOfOccurrences": count, "startDate": f"{start:%Y-%m-%d}", "endDate": "0001-01-01"}})
    days = [event(f"{id}{n}", day(n) + timedelta(hours=2 if n in moved else 0), zone=zone, type="exception" if n in moved else "occurrence", seriesMasterId=id, subject=id, originalStart=f"{utc(day(n), zone):%Y-%m-%dT%H:%M:%S}Z")
            for n in range(count) if n not in skip]
    return master, days


class Graph(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); t = Path(tmp.name)
        self.view, self.masters, self.sent, self.answers, self.far, self.asked, self.moved = [], [], [], {}, [], [], {}
        def request(session, method, url, params=None, json=None, headers=None, **k):
            body = {}
            if method != "GET":
                self.sent.append((method, url.rpartition("/")[2], json, (headers or {}).get("If-Match"))); status, body = self.answers.get(method, (204 if method == "DELETE" else 200, {}))
                if status < 300: self.apply(method, url.rpartition("/")[2], json, body)
            elif "calendarView" in url: status, body = self.answers.get("GET", (200, {"value": self.view}))
            elif url.endswith("/events"): status, body = 200, {"value": self.masters}
            elif url.endswith("/calendar"): status, body = 200, {"id": self.moved.get(url.split("/")[-2], self.entry["graphId"])}
            elif "/me/events/" in url: self.asked.append(url.rpartition("/")[2]); status, body = next(((200, e) for e in self.far if e["id"] == self.asked[-1]), (404, {}))
            else: status, body = 200, {"value": self.list}
            answer = mock.MagicMock(); answer.__enter__.return_value = answer; answer.status_code = status
            answer.raw.read = lambda n, decode_content: __import__("json").dumps(body).encode()[:n]; return answer
        for p in (mock.patch.object(store, "CONFIG", t / "c.json"), mock.patch.object(store, "DATA", t / "d"), mock.patch.object(store, "STATE", t / "s"), mock.patch.object(events, "LOCAL", PRAGUE),
                  mock.patch.object(graph.requests.Session, "request", request), mock.patch.object(online, "secret", lambda *a: "T"), mock.patch.object(accounts.subprocess, "run")):
            p.start(); self.addCleanup(p.stop)
        self.list = [{"id": "x/1", "name": "Obitelj", "hexColor": "", "canEdit": False}, {"id": "y", "name": "Calendar", "hexColor": "#112233", "isDefaultCalendar": True, "canEdit": True}]
        self.entry = accounts.take_online(("microsoft", "ja@hotmail.com"))[0]; self.id = self.entry["id"]
        store.write_json(store.STATE / "sync.json", {self.id: {"lastSync": 1}})

    def apply(self, method, id, body, answer):
        """What the server would do, for single events."""
        if method == "POST":
            new = event("NOVI", DAY0, subject=body["subject"], transactionId=body["transactionId"]); self.view.append(new); answer |= new
        elif method == "PATCH":
            old = next(e for e in self.view + self.masters if e["id"] == id); old |= {k: v for k, v in body.items() if k in ("subject", "location", "attendees")} | {"@odata.etag": old["@odata.etag"] + "+"}; answer |= old
        else: self.view[:] = [e for e in self.view if e["id"] != id and e.get("seriesMasterId") != id]

    def sync(self, status="ok"): self.assertEqual(graph.sync(self.entry, "T", not any(store.calendar_folder(self.id).glob("*.ics"))), status)
    def items(self): return {i["title"]: i for i in events.load_all()[1] if i["calendar"] == self.id}
    def edit(self, action, title=None, /, **fields): return edit.change(action, self.id, self.items()[title]["uid"] if title else None, fields)

    def test_reads_all_kinds(self):
        self.view = [event("Ručak; s, A", DAY0, location={"displayName": "Prag"}, body={"content": "a\r\nb"}, isReminderOn=True, reminderMinutesBeforeStart=15, showAs="free", sensitivity="private"),
                     event("Praznik", ALL(DAY0), 2880, UTC, isAllDay=True), event("Otkazan", DAY0, isCancelled=True),
                     event("Poziv", DAY0, isOrganizer=False, organizer={"emailAddress": {"address": "sef@x.cz"}}, attendees=[{"emailAddress": {"address": "ja@hotmail.com"}, "status": {"response": "accepted"}}])]
        self.sync(); i = self.items(); self.assertEqual(set(i), {"Ručak; s, A", "Praznik", "Poziv"})
        a = i["Ručak; s, A"]; self.assertEqual((a["location"], a["description"], a["alarms"], a["tz"]), ("Prag", "a\nb", [{"offset": -900}], "Europe/Prague"))
        self.assertEqual((i["Praznik"]["end"] - i["Praznik"]["start"]) // 86_400_000_000, 2)
        self.assertTrue(events.overview()[0]["canWrite"] and events.overview()[0]["canInvite"]); self.assertFalse(events.overview()[1]["canWrite"])
        with self.assertRaises(edit.Refused) as no: self.edit("update", "Poziv", title="x")
        self.assertEqual(str(no.exception), "invited")
        self.sync(); self.assertEqual(self.sent, [])

    def test_series(self):
        m, days = weekly("Trening", DAY0, skip=(2,), moved=(4,)); c, cd = weekly("Ny", DAY0, ZoneInfo("America/New_York"), "Eastern Standard Time", count=60); w, wd = weekly("Krivo", DAY0)
        wd[1]["originalStart"] = f"{utc(DAY0 + timedelta(days=9)):%Y-%m-%dT%H:%M:%S}Z"  # a day no rule explains
        self.masters, self.view = [m, c, w], days + cd + wd; self.sync()
        text = {t: next(x for _, x in graph.read_folder(store.calendar_folder(self.id)).values() if f"SUMMARY:{t}" in x) for t in ("Trening", "Ny", "Krivo")}
        self.assertIn("RRULE:FREQ=WEEKLY;COUNT=6\r\n", text["Trening"]); self.assertIn(f"EXDATE;TZID=Europe/Prague:{DAY0 + timedelta(weeks=2):%Y%m%dT%H%M%S}", text["Trening"])
        self.assertIn(f"RECURRENCE-ID;TZID=Europe/Prague:{DAY0 + timedelta(weeks=4):%Y%m%dT%H%M%S}", text["Trening"]); self.assertEqual(text["Trening"].count("BEGIN:VEVENT"), 2)
        self.assertIn("DTSTART;TZID=America/New_York", text["Ny"]); self.assertEqual((text["Krivo"].count("RECURRENCE-ID"), "RRULE" in text["Krivo"]), (6, False))
        for title, code in (("Trening", "has-exceptions"), ("Krivo", "unusual-event")):
            with self.assertRaises(edit.Refused) as no: self.edit("update", title, start="2026-12-29T10:00", end="2026-12-29T11:00")
            self.assertEqual(str(no.exception), code)
        self.edit("update", "Trening", title="Joga"); self.sync()
        self.assertEqual(self.sent, [("PATCH", "Trening", {"subject": "Joga"}, "Trening-1")])

    def test_writes(self):
        self.sync()
        self.edit("create", title="Zubar", start="2026-12-29T10:00", end="2026-12-29T11:00", location="Praha", url="https://a.cz/x", reminders=[15, 60], rrule="FREQ=WEEKLY;UNTIL=20270131", guests=["on@x.cz"], notify=True)
        self.sync(); method, _, body, _ = self.sent.pop()
        self.assertEqual((method, body["start"], body["location"], body["body"]["content"], body["reminderMinutesBeforeStart"], body["attendees"]), ("POST", {"dateTime": "2026-12-29T10:00:00", "timeZone": "Europe/Prague"}, {"displayName": "Praha"}, "https://a.cz/x", 15,
                         [{"emailAddress": {"address": "on@x.cz"}, "type": "required"}]))
        self.assertEqual(body["recurrence"], {"pattern": {"interval": 1, "type": "weekly", "daysOfWeek": ["tuesday"], "firstDayOfWeek": "monday"}, "range": {"type": "endDate", "startDate": "2026-12-29", "endDate": "2027-01-31"}})
        self.sync(); self.assertEqual((self.sent, list(self.items())), ([], ["Zubar"]))
        self.edit("update", "Zubar", location="Brno"); self.sync(); self.assertEqual(self.sent.pop(), ("PATCH", "NOVI", {"location": {"displayName": "Brno"}}, "NOVI-1"))
        self.edit("delete", "Zubar"); self.sync(); self.assertEqual((self.sent.pop(), self.view, self.items()), (("DELETE", "NOVI", None, "NOVI-1+"), [], {}))

    def test_the_server_wins_and_nothing_is_lost(self):
        self.view = [event("A", DAY0), event("B", DAY0)]; self.sync()
        self.edit("update", "A", title="moj"); self.view[0] |= {"subject": "njihov", "@odata.etag": "A-2"}; self.edit("delete", "B"); self.view[1] |= {"location": {"displayName": "tamo"}, "@odata.etag": "B-2"}
        self.sync(); self.assertEqual((self.sent, set(self.items())), ([], {"njihov", "B"}))
        # Only its mark moved, not the event: the change still goes.
        self.edit("update", "B", title="C"); self.view[1]["@odata.etag"] = "B-3"; self.sync(); self.assertEqual(self.sent.pop(), ("PATCH", "B", {"subject": "C"}, "B-3")); self.edit("update", "C", title="B"); self.sync()
        # Offline: the change waits. Refused: it stays, and says so.
        self.edit("update", "B", title="ceka"); self.answers["GET"] = (503, {}); self.sync("network"); self.assertIn("ceka", self.items())
        del self.answers["GET"]; self.answers["PATCH"] = (400, {}); self.sync("server"); self.sync("server"); self.assertIn("ceka", self.items())
        del self.answers["PATCH"]; self.sync(); self.assertEqual(self.view[1]["subject"], "ceka")
        # Lost files or lost notes are no wish to delete, or to send everything again.
        self.sent.clear(); [p.unlink() for p in store.calendar_folder(self.id).glob("*.ics")]
        self.assertEqual(graph.sync(self.entry, "T"), "ok"); graph.notes_file(self.id).unlink(); self.sync(); self.assertEqual((self.sent, len(self.items())), ([], 2))
        # A calendar that is not to be written to gets the server's version back.
        self.edit("update", "ceka", title="x"); self.entry["sendChanges"] = False; self.sync(); self.assertEqual((self.sent, "ceka" in self.items()), ([], True))
        self.answers["GET"] = (200, {"value": [], "@odata.nextLink": "https://zlo.example/x"}); self.sync("server"); self.assertEqual(len(self.items()), 2)

    def test_what_was_given_up_is_told(self):
        self.view = [event(x, DAY0) for x in "ABC"]; self.sync()
        self.edit("update", "A", title="moj"); self.edit("delete", "B"); self.edit("update", "C", title="ide"); uids = {t: i["uid"] for t, i in self.items().items()}
        for e, subject in zip(self.view, ("njihov", "B2")): e |= {"subject": subject, "@odata.etag": "x"}
        dropped = set(); graph.sync(self.entry, "T", False, dropped); after = {t: i["uid"] for t, i in self.items().items()}
        self.assertEqual((dropped, set(after)), ({uids["moj"], after["B2"]}, {"njihov", "B2", "ide"}))

    def test_further_ahead_than_two_years(self):
        self.sync(); far = DAY0 + timedelta(days=1200)
        self.edit("create", title="Daleko", start=f"{far:%Y-%m-%dT%H:%M}", end=f"{far + timedelta(hours=1):%Y-%m-%dT%H:%M}")
        def apply(method, id, body, answer):
            if method == "POST": self.far.append(event("F", far, subject=body["subject"])); answer |= self.far[0]
            elif method == "PATCH": self.far[0] |= {"subject": body["subject"], "@odata.etag": "F-2"}; answer |= self.far[0]
            else: self.far.clear()
        self.apply = apply
        for _ in range(3): self.sync(); self.assertEqual(list(self.items()), ["Daleko"])
        self.assertEqual(len(self.sent), 1); self.edit("update", "Daleko", title="Dalje"); self.sync(); self.sync(); self.assertEqual((list(self.items()), self.far[0]["subject"]), (["Dalje"], "Dalje"))
        self.edit("delete", "Dalje"); self.sync(); self.assertEqual((self.items(), self.far), ({}, []))
        # A series, then gone from the server; and nothing nearer is asked for one by one.
        master, _ = weekly("S", far); self.view = [event("Blizu", DAY0)]; self.far = [master]; self.asked.clear()
        text = edit.new_text("s", {"title": "S", "start": f"{far:%Y-%m-%dT%H:%M}", "end": f"{far + timedelta(hours=1):%Y-%m-%dT%H:%M}", "rrule": "FREQ=WEEKLY;COUNT=6"})
        edit.write(store.calendar_folder(self.id) / "s.ics", graph.with_id(text, "S")); self.sync(); self.assertEqual((set(self.items()), set(self.asked)), ({"Blizu", "S"}, {"S"}))
        self.assertEqual(self.items()["S"]["rules"], ["RRULE:FREQ=WEEKLY;COUNT=6"]); self.far = []; self.sync(); self.assertEqual(set(self.items()), {"Blizu"})

    def test_far_event_moved_to_another_calendar(self):
        far = DAY0 + timedelta(days=1200); master, _ = weekly("S", far); self.far = [event("F", far), master]
        for id, rule in (("F", {}), ("S", {"rrule": "FREQ=WEEKLY;COUNT=6"})):
            text = edit.new_text(id, {"title": id, "start": f"{far:%Y-%m-%dT%H:%M}", "end": f"{far + timedelta(hours=1):%Y-%m-%dT%H:%M}"} | rule)
            folder = store.calendar_folder(self.id); folder.mkdir(parents=True, exist_ok=True); edit.write(folder / f"{id}.ics", graph.with_id(text, id))
        self.sync(); self.assertEqual(set(self.items()), {"F", "S"})
        # Graph still answers for them by the same id, with what they are now.
        self.moved = {"F": "other", "S": "other"}
        for e in self.far: e["subject"] = "tajna"
        self.sync(); self.assertEqual((self.items(), self.sent), ({}, []))
        self.asked.clear(); self.sync(); self.assertEqual(self.asked, [])

    def test_rules_there_and_back(self):
        for start, rule in (("2026-12-29", "FREQ=DAILY"), ("2026-12-29", "FREQ=WEEKLY;INTERVAL=2"), ("2026-12-29", "FREQ=WEEKLY;BYDAY=MO,WE"), ("2026-12-29", "FREQ=MONTHLY"), ("2026-12-29", "FREQ=YEARLY"), ("2026-12-29", "FREQ=YEARLY;COUNT=3"),
                            ("2026-12-29", "FREQ=MONTHLY;BYDAY=TU;BYSETPOS=-1"), ("2026-12-29", "FREQ=YEARLY;BYMONTH=12;BYDAY=TU;BYSETPOS=-1"), ("2026-12-29", "FREQ=WEEKLY;UNTIL=20270131"), ("2026-12-29", "FREQ=MONTHLY;BYMONTHDAY=5"), ("2026-12-29", "FREQ=WEEKLY;UNTIL=20270131T225959Z")):
            first, whole = datetime.fromisoformat(start), "Z" not in rule
            times = "DTSTART;VALUE=DATE:20261229" if whole else "DTSTART;TZID=Europe/Prague:20261229T100000"
            sent = graph.payload(f"BEGIN:VEVENT\r\nUID:1\r\n{times}\r\nRRULE:{rule}\r\nEND:VEVENT\r\n")["recurrence"]
            self.assertEqual(graph.rule_of(sent, first, whole, PRAGUE), rule)
        with self.assertRaises(graph.Unlike): graph.payload("BEGIN:VEVENT\r\nDTSTART:20261229T100000Z\r\nRRULE:FREQ=HOURLY\r\nEND:VEVENT\r\n")

    def test_answer_and_join(self):
        self.view = [event("Poziv", DAY0, isOrganizer=False, onlineMeeting={"joinUrl": "https://teams.microsoft.com/l/meetup-join/1"}, organizer={"emailAddress": {"address": "sef@x.cz"}}, attendees=[{"emailAddress": {"address": "ja@hotmail.com"}, "status": {"response": "none"}}])]
        self.sync(); uid = self.items()["Poziv"]["uid"]; shown = events.show(self.id, uid); self.assertEqual((shown["answer"], shown["join"]), ("NEEDS-ACTION", "https://teams.microsoft.com/l/meetup-join/1"))
        self.answers["POST"] = (202, {}); before = len(self.sent)
        with mock.patch.object(self, "apply", lambda *a: None): edit.answer(self.id, uid, "DECLINED")
        self.assertEqual([x[:3] for x in self.sent[before:]], [("POST", "decline", {"sendResponse": True})])


unittest.main()
