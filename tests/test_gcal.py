"""Invitations through Google's Calendar API, with a made-up server."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import edit, events, gcal, online, store

ME, ANA = "ja@gmail.com", "ana@x.cz"
FIELDS = {"title": "Sastanak", "start": "2026-12-24T18:00", "end": "2026-12-24T19:00", "guests": [ANA], "notify": True, "reminders": [15]}
ENTRY = {"id": "g", "source": "caldav", "auth": "google", "url": "https://apidata.googleusercontent.com/caldav/v2/ja%40gmail.com/events/", "user": ME,
         "address": ME, "invites": False, "writable": True, "sendChanges": True, "enabled": True, "name": "G", "color": "#112233", "account": "Google"}


class Google(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); t = Path(tmp.name)
        self.sent, self.there, self.fail = [], [], {}
        def request(session, method, url, params=None, json=None, **k):
            self.assertTrue(url.startswith("https://www.googleapis.com/calendar/v3/calendars/ja%40gmail.com/events")); self.assertEqual(session.headers["Authorization"], "Bearer T")
            if method != "GET": self.sent.append((method, params, json))
            status, body = self.fail.get(method, (200, {"items": self.there} if method == "GET" else {"iCalUID": "novi@google.com"}))
            if status == 0: raise gcal.requests.ConnectionError
            answer = mock.MagicMock(); answer.__enter__.return_value = answer; answer.status_code = status
            answer.raw.read = lambda n, decode_content: __import__("json").dumps(body).encode(); return answer
        for p in (mock.patch.object(store, "CONFIG", t / "c.json"), mock.patch.object(store, "DATA", t / "d"), mock.patch.object(store, "STATE", t / "s"), mock.patch.object(events, "LOCAL", ZoneInfo("Europe/Prague")),
                  mock.patch.object(gcal.requests.Session, "request", request), mock.patch.object(online, "secret", lambda *a: "T")):
            p.start(); self.addCleanup(p.stop)
        store.save_config({"calendars": [ENTRY]}); store.write_json(store.STATE / "sync.json", {"g": {"lastSync": 1}})
        self.folder = store.calendar_folder("g"); self.folder.mkdir(parents=True)

    def refused(self, code, *args):
        with self.assertRaises(edit.Refused) as caught: edit.change(*args)
        self.assertEqual(str(caught.exception), code)

    def keep(self, **more):
        (self.folder / "a.ics").write_text(edit.new_text("u1", FIELDS | more, ME), newline="")
        self.there = [{"id": "day", "recurringEventId": "e1"}, {"id": "e1", "attendees": [{"email": ME, "organizer": True, "self": True, "responseStatus": "accepted"}, {"email": ANA, "responseStatus": "accepted", "comment": "ok"}]}]

    def test_offered(self):
        self.assertTrue(events.overview()[0]["canInvite"])
        self.assertEqual(events.sender(ENTRY | {"url": "https://x/caldav/v2/abc%40group.calendar.google.com/events/"}), "abc@group.calendar.google.com")

    def test_create(self):
        self.refused("ask-guests", "create", "g", None, FIELDS | {"notify": False}); self.assertEqual(self.sent, [])
        self.assertEqual(edit.change("create", "g", None, FIELDS | {"url": "https://a.cz", "rrule": "FREQ=WEEKLY"}), "novi@google.com")
        (method, params, body), = self.sent
        self.assertEqual((method, params), ("POST", {"sendUpdates": "all"})); self.assertEqual(body["attendees"], [{"email": ANA, "responseStatus": "needsAction"}])
        self.assertEqual(body["start"], {"dateTime": "2026-12-24T18:00:00", "timeZone": "Europe/Prague"}); self.assertEqual((body["description"], body["recurrence"]), ("https://a.cz", ["RRULE:FREQ=WEEKLY"]))
        self.assertEqual(body["reminders"], {"useDefault": False, "overrides": [{"method": "popup", "minutes": 15}]}); self.assertEqual(list(self.folder.iterdir()), [])
        edit.change("create", "g", None, FIELDS | {"allDay": True, "start": "2026-12-24", "end": "2026-12-25", "reminders": []})
        self.assertEqual((self.sent[1][2]["start"], self.sent[1][2]["end"]), ({"date": "2026-12-24"}, {"date": "2026-12-26"}))
        edit.change("create", "g", None, FIELDS | {"guests": []}); self.assertEqual((len(self.sent), len(list(self.folder.iterdir()))), (2, 1))

    def test_change(self):
        self.keep(); edit.change("update", "g", "u1", {"title": "Novi", "notify": True})
        self.assertEqual(self.sent.pop(), ("PATCH", {"sendUpdates": "all"}, {"summary": "Novi"}))
        edit.change("update", "g", "u1", {"start": "2026-12-25T18:00", "end": "2026-12-25T19:00", "notify": True})
        body = self.sent.pop()[2]; self.assertEqual([a["responseStatus"] for a in body["attendees"]], ["accepted", "needsAction"]); self.assertEqual(body["start"]["dateTime"], "2026-12-25T18:00:00")
        edit.change("update", "g", "u1", {"guests": [ANA, "b@x.cz"], "notify": True})
        self.assertEqual([(a["email"], a["responseStatus"]) for a in self.sent.pop()[2]["attendees"]], [(ME, "accepted"), (ANA, "accepted"), ("b@x.cz", "needsAction")])
        edit.change("update", "g", "u1", {"guests": [], "notify": True}); self.assertEqual(self.sent.pop()[2], {"attendees": []})

    def test_delete(self):
        self.keep(); self.refused("ask-guests", "delete", "g", "u1", {}); self.fail = {"DELETE": (500, {})}
        self.refused("no-answer", "delete", "g", "u1", {"notify": True}); self.assertTrue((self.folder / "a.ics").exists())
        self.fail = {}; edit.change("delete", "g", "u1", {"notify": True}); self.assertEqual(self.sent[-1][:2], ("DELETE", {"sendUpdates": "all"})); self.assertFalse((self.folder / "a.ics").exists())

    def test_nothing_goes_out_when_it_should_wait(self):
        wait = {"notify": True, "local": True}
        self.refused("google-guests", "create", "g", None, FIELDS | wait); self.assertEqual(list(self.folder.iterdir()), [])
        self.keep(); before = (self.folder / "a.ics").read_bytes()
        for fields in ({"title": "Novi"}, {"start": "2026-12-25T18:00", "end": "2026-12-25T19:00"}, {"guests": [ANA, "b@x.cz"]}, {"guests": []}): self.refused("google-guests", "update", "g", "u1", fields | wait)
        self.refused("google-guests", "delete", "g", "u1", wait)
        self.assertEqual((self.sent, (self.folder / "a.ics").read_bytes()), ([], before))
        uid = edit.change("create", "g", None, FIELDS | wait | {"guests": []}); edit.change("update", "g", uid, {"title": "Novi", "local": True})  # without guests it waits here
        self.refused("google-guests", "update", "g", uid, {"guests": [ANA]} | wait); edit.change("delete", "g", uid, {"local": True}); self.assertEqual(self.sent, [])

    def test_nobody_else_to_ask_about(self):
        self.keep(); path = self.folder / "a.ics"; path.write_text(edit.join([l.replace(ANA, ME) for l in edit.ics.unfold(path.read_text()) if l]), newline="")
        shown = events.show("g", "u1"); self.assertEqual((shown["locked"], shown["guests"]), ("", []))
        edit.change("update", "g", "u1", {"title": "Novi"}); self.assertEqual(self.sent.pop()[0], "PATCH")
        self.refused("ask-guests", "update", "g", "u1", {"guests": [ANA]}); edit.change("delete", "g", "u1", {}); self.assertEqual(self.sent.pop()[0], "DELETE")
        self.assertNotIn("changed", store.load_state()["g"])  # Google has these already

    def test_answer(self):
        (self.folder / "p.ics").write_text(edit.new_text("p1", FIELDS | {"guests": [ME, ANA]}, "sef@x.cz"), newline="")
        self.there = [{"id": "e9", "attendees": [{"email": "sef@x.cz", "organizer": True}, {"email": ME, "self": True, "responseStatus": "needsAction", "comment": "c"}, {"email": ANA}]}]
        self.assertEqual(events.show("g", "p1")["answer"], "NEEDS-ACTION")
        edit.answer("g", "p1", "TENTATIVE")
        self.assertEqual(self.sent, [("PATCH", {"sendUpdates": "all"}, {"attendeesOmitted": True, "attendees": [{"email": ME, "self": True, "responseStatus": "tentative", "comment": "c"}]})])
        self.keep(); self.assertEqual(events.show("g", "u1")["answer"], "")
        for args in (("g", "u1", "ACCEPTED"), ("g", "p1", "MAYBE"), ("g", "nema", "ACCEPTED")):
            with self.assertRaises(edit.Refused): edit.answer(*args)

    def test_trouble(self):
        for answer, code in (((401, {}), "signin-refused"), ((403, {}), "failed"), ((400, {}), "failed")):
            self.fail = {"POST": answer}; self.refused(code, "create", "g", None, FIELDS)
        self.fail = {"POST": (0, {}), "GET": (404, {})}; self.refused("no-answer", "create", "g", None, FIELDS)
        self.fail = {"POST": (0, {}), "GET": (200, {"iCalUID": "stigao@google.com"})}; self.assertEqual(edit.change("create", "g", None, FIELDS), "stigao@google.com")
        self.fail = {}; self.keep(); self.there = []; self.refused("not-found", "update", "g", "u1", {"title": "x", "notify": True})
        for wrong in ([-540], [0, 5, 15, 30, 60, 120]): self.refused("google-reminder", "create", "g", None, FIELDS | {"reminders": wrong})


unittest.main()
