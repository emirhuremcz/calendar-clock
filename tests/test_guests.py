import sys, unittest
from pathlib import Path
from zoneinfo import ZoneInfo
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import edit, events, ics
events.LOCAL = ZoneInfo("Europe/Prague")
ME = "ja@x.cz"
BASE = {"title": "T", "start": "2026-12-24T18:00", "end": "2026-12-24T19:00"}


class Guests(unittest.TestCase):
    def refused(self, code, call, *args):
        with self.assertRaises(edit.Refused) as caught: call(*args)
        self.assertEqual(str(caught.exception), code)

    def test_invite_change_and_keep_answers(self):
        self.refused("ask-guests", edit.new_text, "u", BASE | {"guests": ["a@b.cz"]}, ME)
        self.refused("no-invites", edit.new_text, "u", BASE | {"guests": ["a@b.cz"], "notify": True}, "")
        for bad in ("a@b", "a b@c.cz", "a@b.cz\r\nX:1", "Ana <a@b.cz>"): self.refused("bad-guest", edit.new_text, "u", BASE | {"guests": [bad], "notify": True}, ME)
        text = edit.new_text("u", BASE | {"guests": ["a@b.cz", "C@d.cz", ME], "notify": True}, ME)
        item = ics.read_text(text, "c")[0]
        self.assertEqual((item["organizer"], [g["email"] for g in item["guests"]]), (ME, ["a@b.cz", "C@d.cz"]))
        text = "\r\n".join(ics.unfold(text)).replace("PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:a@b.cz", "PARTSTAT=ACCEPTED:mailto:a@b.cz")
        self.refused("ask-guests", edit.changed_text, text, {"title": "N"}, ME)
        kept = ics.read_text(edit.changed_text(text, {"guests": ["a@b.cz"], "notify": True}, ME), "c")[0]
        self.assertEqual(kept["guests"], [{"email": "a@b.cz", "answer": "ACCEPTED"}])
        moved = ics.read_text(edit.changed_text(text, {"start": "2026-12-25T18:00", "end": "2026-12-25T19:00", "notify": True}, ME), "c")[0]
        self.assertEqual({g["answer"] for g in moved["guests"]}, {"NEEDS-ACTION"})
        none = edit.changed_text(text, {"guests": [], "notify": True}, ME)
        self.assertNotIn("ATTENDEE", none); self.assertNotIn("ORGANIZER", none)

    def test_invited_by_others_is_read_only(self):
        text = edit.new_text("u", BASE | {"guests": [ME, "a@b.cz"], "notify": True}, "sef@x.cz")
        self.refused("invited", edit.changed_text, text, {"title": "N", "notify": True}, ME)
        self.refused("invited", edit.check_guests, ics.unfold(text), {"notify": True}, ME)


unittest.main()
