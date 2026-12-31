"""Accounts from a made-up GNOME Online Accounts."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode = True
CODE = Path(__file__).parent.parent
sys.path.insert(0, str(CODE))
import accounts, events, online, packages, store, sync, vdir


def goa(user, kind="google", off=False, expired=False, url=""):
    return ({online.BUS + ".Calendar": {"Uri": {"data": url}}} if url else {}) | {online.BUS + ".Account": {"Identity": {"data": user}, "ProviderType": {"data": kind}, "CalendarDisabled": {"data": off}, "AttentionNeeded": {"data": expired}}}


class Online(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.t = Path(tmp.name); self.goa, self.token = {}, ["T", 3599]
        def call(path, interface, method, *arguments):
            return [self.goa] if method == "GetManagedObjects" else self.token
        for p in (mock.patch.object(online, "call", call), mock.patch.object(store, "CONFIG", self.t / "c.json"), mock.patch.object(store, "STATE", self.t / "s"),
                  mock.patch.object(store, "DATA", self.t / "d"), mock.patch.object(events, "THUNDERBIRD", self.t), mock.patch.object(online.subprocess, "Popen", side_effect=AssertionError("a real window")), mock.patch.object(accounts.subprocess, "run"),
                  mock.patch.object(accounts.Server, "principal", lambda *a: "p"), mock.patch.object(accounts.Server, "link", lambda *a: ("h", {})),
                  mock.patch.object(accounts.Server, "calendars", lambda *a: self.found), mock.patch.object(accounts.Server, "identity", lambda *a: ("ja@gmail.com", True))):
            p.start(); self.addCleanup(p.stop)

    def code(self, call):
        with self.assertRaises(online.SignInError) as caught: call()
        return str(caught.exception)

    def test_accounts_and_token(self):
        self.goa = {"/1": goa("ja@gmail.com"), "/2": goa("off@gmail.com", off=True), "/3": goa("ja@x.cz", kind="exchange"), "/m": {"x.Manager": {}}}
        self.assertEqual(online.signed_in(), {("google", "ja@gmail.com"): {"path": "/1", "kind": "google", "user": "ja@gmail.com", "url": "", "expired": False}})
        self.assertEqual(online.secret("google", "ja@gmail.com"), "T")
        self.assertEqual(self.code(lambda: online.secret("google", "off@gmail.com")), "signin-refused")
        self.token = None
        self.assertEqual(self.code(lambda: online.secret("google", "ja@gmail.com")), "no-answer")
        self.goa["/1"] = goa("ja@gmail.com", expired=True)
        self.assertEqual(self.code(lambda: online.secret("google", "ja@gmail.com")), "signin-refused")
        with mock.patch.object(online, "call", lambda *a: None): self.assertEqual(self.code(online.signed_in), "accounts-missing")

    def test_window(self):
        window = mock.Mock(); window.poll.return_value = None
        with mock.patch.object(online.shutil, "which", lambda n: None): self.assertEqual(self.code(lambda: online.wait_in_window(lambda: True)), "accounts-missing")
        with mock.patch.object(online.shutil, "which", lambda n: n), mock.patch.object(online.system, "show_window") as shown, mock.patch.object(online, "window_open", lambda: self.there), mock.patch.object(online.subprocess, "Popen", return_value=window), mock.patch.object(online.time, "sleep"):
            self.there = False; answers = iter([[], [], ["ja"]])
            self.assertEqual(online.wait_in_window(lambda: next(answers)), ["ja"])
            with mock.patch.object(online, "WAIT", 0): self.assertEqual(self.code(lambda: online.wait_in_window(list)), "signin-timeout")
            window.poll.return_value = 0
            with mock.patch.object(online, "SETTLE", -1): 
                self.assertEqual(self.code(lambda: online.wait_in_window(list)), "cancelled"); shown.assert_not_called()
                # Open before: ours ends at once, and closing that one ends the wait.
                self.there = True; asked = []
                def ready(): asked.append(1); self.there = len(asked) < 3; return []
                self.assertEqual(self.code(lambda: online.wait_in_window(ready)), "cancelled"); self.assertEqual(len(asked), 4); shown.assert_called_once()

    def test_takes_over_and_import_does_not_double(self):
        (self.t / "p/calendar-data").mkdir(parents=True); (self.t / "profiles.ini").write_text("[Profile0]\nPath=p\nDefault=1\n")
        place = "https://apidata.googleusercontent.com/caldav/v2/ja%40gmail.com/events/"
        prefs = {"g": dict(type="caldav", name="Gmail", color="#112233", uri=place, username="ja@gmail.com"),
                 "s": dict(type="caldav", name="S", uri="https://dav.example/c/", username="u"), "h": dict(type="storage", name="Home", uri="moz-storage-calendar://")}
        (self.t / "p/prefs.js").write_text("".join(f'user_pref("calendar.registry.{c}.{k}", {json.dumps(v)});\n' for c, p in prefs.items() for k, v in p.items()))
        store.save_config({"calendars": [accounts.describe("g", prefs["g"]) | {"enabled": False}, {"id": "own-1", "source": "caldav", "url": "https://dav.example/c", "user": "u", "name": "moj", "color": "#000000", "account": "dav.example"}]})
        self.found = [(place.replace("%40", "@"), "x", "", True), ("https://apidata.googleusercontent.com/caldav/v2/novi/events/", "Novi", "#ff0000", True)]
        self.goa = {"/1": goa("ja@gmail.com")}
        self.assertEqual(len(accounts.add_online()), 2)
        with mock.patch.object(online, "wait_in_window", side_effect=online.SignInError("cancelled")): self.assertEqual(self.code(accounts.add_online), "cancelled")
        self.assertEqual(accounts.find_calendars("g"), [])
        cals = store.load_config()["calendars"]
        self.assertEqual([(c["id"][:4], c["name"], c.get("auth"), c.get("enabled")) for c in cals], [("g", "Gmail", "google", False), ("own-", "moj", None, None), ("own-", "Novi", "google", True)])
        self.assertTrue(cals[0]["sendChanges"])
        with mock.patch.object(accounts, "read_passwords", lambda *a: {}), mock.patch.object(accounts, "keyring_lookup", lambda *a: None): accounts.import_calendars()
        after = store.load_config()["calendars"]
        self.assertEqual([c["name"] for c in after], ["Gmail", "moj", "Novi", "Home"]); self.assertEqual(after[0]["auth"], "google")
        self.assertEqual([(c["account"], c["kind"]) for c in events.overview()], [("ja@gmail.com", "google"), ("dav.example", "caldav"), ("ja@gmail.com", "google"), ("Thunderbird", "thunderbird")])
        # Names and colors given here outlive another import.
        accounts.rename("g", "  Moj\nGmail "); accounts.recolor("g", "#abcdef"); accounts.rename_account("g", "Privatni")
        home = after[3]["id"]; accounts.rename(home, "Kuća")
        with mock.patch.object(accounts, "read_passwords", lambda *a: {}), mock.patch.object(accounts, "keyring_lookup", lambda *a: None): accounts.import_calendars(); accounts.import_calendars()
        seen = {c["id"]: c for c in events.overview()}
        self.assertEqual((seen["g"]["name"], seen["g"]["color"], seen["g"]["account"], seen[home]["name"]), ("Moj Gmail", "#abcdef", "Privatni", "Kuća"))
        with self.assertRaises(accounts.Unusable): accounts.rename("g", " ")
        with self.assertRaises(ValueError): accounts.recolor("g", "red")
        accounts.rename_account("g", ""); self.assertEqual(events.overview()[0]["account"], "ja@gmail.com")
        accounts.rename_account("g", "Opet"); accounts.remove_account("g")
        config = store.load_config()
        self.assertEqual(([c["name"] for c in config["calendars"]], config["accountNames"]), (["moj", "Kuća"], {}))
        self.assertEqual(accounts.pick_up(), []); self.assertEqual(len(accounts.add_back(("google", "ja@gmail.com"))), 2)  # comes back only when asked for

    def test_webdav_takes_over_a_calendar_of_ours(self):
        store.save_config({"accountNames": {"caldav dav.example.cz u": "Posao"}, "calendars": [
            {"id": "a", "source": "caldav", "url": "https://dav.example.cz/k/a%40b/", "user": "u", "name": "Moj", "color": "#000000", "account": "dav.example.cz", "sendChanges": False}]})
        self.goa = {"/1": goa("ja@x.cz", "webdav", url="https://ja%40x.cz@dav.example.cz/.well-known/caldav"), "/2": goa("ja", "owncloud", url="http://cloud.example.cz/"), "/3": goa("f", "webdav")}
        self.token = ["šifra"]; self.found = [("https://dav.example.cz/k/a@b/", "x", "", True), ("https://dav.example.cz/k/n/", "Novi", "", False)]
        self.assertEqual(set(online.signed_in()), {("webdav dav.example.cz", "ja@x.cz"), ("nextcloud cloud.example.cz", "ja")})
        kept = []
        with mock.patch.object(accounts, "find_auth", lambda *a: "basic"), mock.patch.object(accounts.Server, "ask", lambda *a: (207, "", {}, {})), mock.patch.object(accounts, "keyring_store", lambda *a: kept.append(a)):
            self.assertEqual(len(accounts.add_online()), 2)  # the http one is refused, and does not stand in the way
            with mock.patch.object(online, "open_window") as window, self.assertRaises(accounts.Unusable): accounts.add_online()
            window.assert_called_once()
        cals = store.load_config()["calendars"]
        self.assertEqual([(c["id"][:4], c["name"], c["online"], c["user"], c["sendChanges"]) for c in cals], [("a", "Moj", "webdav dav.example.cz", "ja@x.cz", False), ("own-", "Novi", "webdav dav.example.cz", "ja@x.cz", True)])
        self.assertEqual([(c["account"], c["kind"]) for c in events.overview()], [("Posao", "webdav")] * 2)
        self.assertEqual(kept, []); self.assertNotIn("šifra", store.CONFIG.read_text())
        self.assertTrue(any(c[0][0][:2] == ["secret-tool", "clear"] and "u" in c[0][0] for c in accounts.subprocess.run.call_args_list))
        text = sync.config_text(cals); self.assertIn('"printenv", "CALENDAR_CLOCK_TOKEN"', text); self.assertIn('auth = "basic"', text); self.assertNotIn("secret-tool", text)

    def test_sign_in_again_tries_a_password_once(self):
        store.save_config({"calendars": [{"id": "a", "source": "caldav", "url": "https://d.cz/", "user": "ja", "online": "webdav d.cz", "name": "", "color": "", "account": "d.cz", "status": "password"}]})
        self.goa = {"/1": goa("ja", "webdav", url="https://d.cz/")}; self.token = ["stara"]; tried = []
        def login(url, user, password): tried.append(password); return ("ok" if password == "nova" else "password", True, "basic")
        def window(ready):
            self.assertFalse(ready()); self.assertFalse(ready()); self.token = ["nova"]; self.assertTrue(ready())
        with mock.patch.object(accounts, "test_login", login), mock.patch.object(online, "wait_in_window", window): accounts.sign_in_again("a")
        self.assertEqual((tried, store.load_config()["calendars"][0]["status"]), (["stara", "nova"], "ok"))

    def test_picks_up_by_itself(self):
        place = "https://d.cz/k/"; self.found = [(place, "K", "", True)]; self.goa = {"/1": goa("ja", "webdav", url="https://d.cz/")}
        self.token = ["kriva"]; marks, asked, said = {}, [], []
        def tried(key, value=None):
            if value is None: return marks.get(key, "")
            marks[key] = value
        def add(url, user, password, *rest):
            asked.append(password)
            if password != "prava": raise accounts.Unusable(password if password == "no-answer" else "password")
            return real(url, user, password, *rest)
        real = accounts.add_server
        accounts.subprocess.run.side_effect = lambda c, **k: said.append(c[-2]) if c[0].startswith("omarchy") else None
        with mock.patch.object(accounts, "tried", tried), mock.patch.object(accounts, "add_server", add), mock.patch.object(accounts, "find_auth", lambda *a: "basic"), mock.patch.object(accounts.Server, "ask", lambda *a: (207, "", {}, {})):
            self.assertEqual((accounts.pick_up(), accounts.pick_up(), asked, said), ([], [], ["kriva"], ["Calendar sign-in failed"]))
            self.assertEqual(store.load_online()["refused"], [{"service": "webdav d.cz", "user": "ja", "status": "password"}])
            self.assertNotIn("kriva", (store.STATE / "online.json").read_text())
            # No keyring to remember in: asked again, but said no more.
            n = len(asked)
            with mock.patch.object(accounts, "tried", lambda key, value=None: ""): self.assertEqual((accounts.pick_up(), accounts.pick_up(), len(asked) - n, len(said)), ([], [], 2, 1))
            del asked[n:]
            self.token = ["no-answer"]; accounts.pick_up(); accounts.pick_up(); self.assertEqual(len(asked), 3)  # offline: asked again
            self.token = ["prava"]; self.assertEqual(len(accounts.pick_up()), 1); self.assertEqual(store.load_online()["refused"], [])
            self.assertEqual((accounts.pick_up(), len(asked)), ([], 4))
            # Removed here: stays away until asked for, or signed in to anew.
            accounts.remove_account(store.load_config()["calendars"][0]["id"])
            self.assertEqual((accounts.pick_up(), store.load_config()["calendars"]), ([], []))
            with mock.patch.object(online, "wait_in_window", side_effect=online.SignInError("cancelled")): self.assertEqual(self.code(accounts.add_online), "cancelled")  # opens the window for another one
            self.assertEqual(store.load_online()["leftOut"], [{"service": "webdav d.cz", "user": "ja"}])
            self.assertEqual(len(accounts.add_back(("webdav d.cz", "ja"))), 1); self.assertEqual(store.load_online()["leftOut"], [])
            accounts.remove(store.load_config()["calendars"][0]["id"]); there, self.goa = self.goa, {}
            accounts.pick_up(); self.goa = there; self.assertEqual(len(accounts.pick_up()), 1)
            self.token = ["kriva"]; self.goa = {"/2": goa("on", "webdav", url="https://d.cz/")}; accounts.pick_up(); accounts.leave_out(("webdav d.cz", "on"))
            self.assertEqual((accounts.pick_up(), store.load_online()["refused"]), ([], []))
        with mock.patch.object(online, "call", lambda *a: None): self.assertEqual(accounts.pick_up(), [])

    def test_nothing_is_there_twice(self):
        family, mine, yours = (f"https://apidata.googleusercontent.com/caldav/v2/{n}/events/" for n in ("obitelj%40group", "ja%40gmail.com", "ti%40gmail.com"))
        self.goa = {"/1": goa("ja@gmail.com")}; self.found = [(mine, "Ja", "", True), (family, "Obitelj", "", True)]; self.assertEqual(len(accounts.pick_up()), 2)
        ids = lambda: [(c["name"], c["user"]) for c in store.load_config()["calendars"]]
        # A second account sharing one calendar brings only its own.
        self.goa["/2"] = goa("ti@gmail.com"); self.found = [(yours, "Ti", "", True), (family.replace("%40", "@"), "Obitelj", "", False)]
        self.assertEqual(len(accounts.pick_up()), 1); self.assertEqual(ids(), [("Ja", "ja@gmail.com"), ("Obitelj", "ja@gmail.com"), ("Ti", "ti@gmail.com")])
        # Twice in a row, or from two screens at once.
        yours_id = store.load_config()["calendars"][2]["id"]; accounts.remove_account(yours_id); before = ids()
        accounts.add_back(("google", "ti@gmail.com")); accounts.add_back(("google", "ti@gmail.com")); accounts.pick_up()
        self.assertEqual(ids(), before + [("Ti", "ti@gmail.com")]); self.assertEqual(store.load_online()["leftOut"], [])
        # Nothing of its own: said once when asked, and not looked at over and over.
        self.goa["/3"] = goa("on@gmail.com"); self.found = [(family, "Obitelj", "", True)]; accounts.subprocess.run.reset_mock()
        self.assertEqual(accounts.pick_up(), []); self.assertFalse(any(c[0][0][0].startswith("omarchy") for c in accounts.subprocess.run.call_args_list))
        with mock.patch.object(accounts, "take_online", side_effect=AssertionError): self.assertEqual(accounts.pick_up(), [])
        with self.assertRaises(accounts.Unusable) as no: accounts.add_back(("google", "on@gmail.com"))
        self.assertEqual((str(no.exception), len(ids())), ("already-here", 3))
        # Once the first account is gone, the shared one can come from the other.
        accounts.remove_account(store.load_config()["calendars"][0]["id"]); self.assertEqual(len(accounts.add_back(("google", "on@gmail.com"))), 1); self.assertEqual(ids()[-1], ("Obitelj", "on@gmail.com"))

    def test_packages(self):
        with mock.patch.object(packages.shutil, "which", lambda n: None if n == "vdirsyncer" else n): self.assertEqual(packages.missing(), ["vdirsyncer"])

    def test_what_was_sent_is_fetched_again(self):
        store.save_config({"calendars": [{"id": i, "source": "caldav", "url": "https://a/", "user": "ja", "auth": "google"} for i in "ab"]})
        store.write_json(store.STATE / "sync.json", {"a": {"pending": True}}); runs = []
        with mock.patch.object(sync, "sync_calendar", lambda e, emptied=False, dropped=None: runs.append(e["id"]) or "ok"), mock.patch("builtins.print"): sync.main(["sync.py"])
        self.assertEqual((runs, "pending" in store.load_state()["a"]), (["a", "a", "b"], False))

    def test_vdirsyncer_gets_the_token_only(self):
        text = sync.config_text([{"id": "g", "url": "https://a/", "user": "ja", "auth": "google"}])
        self.assertIn('"printenv", "CALENDAR_CLOCK_TOKEN"', text); self.assertIn('auth = "bearer"', text)
        self.assertEqual(vdir.vdirsyncer.storage.dav.prepare_auth("bearer", "ja", "T").get_auth_header("GET", "u"), "Bearer T")
        self.assertTrue(vdir.prepare_auth("basic", "ja", "T").get_auth_header("GET", "u").startswith("Basic "))


unittest.main()
