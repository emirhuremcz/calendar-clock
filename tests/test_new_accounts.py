"""Adding accounts against a small CalDAV server on this computer; keyring faked."""
import subprocess, base64, http.server, sys, tempfile, threading, unittest
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import accounts, events, store, sync

NS = 'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" xmlns:i="http://apple.com/ns/ical/"'
ICS = b"BEGIN:VCALENDAR\r\nX-WR-CALNAME:Posao\\, ured\r\nBEGIN:VEVENT\r\nUID:1\r\nSUMMARY:Sastanak\r\nDTSTART:20261224T100000Z\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
SEEN = []


def response(href, props): return f"<d:response><d:href>{href}</d:href><d:propstat><d:prop>{props}</d:prop></d:propstat></d:response>"


def calendar(href, name, comp="VEVENT", right="write", color="#FF8800FF"):
    return response(href, f'<d:displayname>{name}</d:displayname><d:resourcetype><d:collection/><c:calendar/></d:resourcetype><i:calendar-color>{color}</i:calendar-color>'
                    f'<c:supported-calendar-component-set><c:comp name="{comp}"/></c:supported-calendar-component-set>'
                    f'<d:current-user-privilege-set><d:privilege><d:{right}/></d:privilege></d:current-user-privilege-set>')


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, code, body=b"", **headers):
        self.send_response(code)
        for k, v in headers.items(): self.send_header(k.replace("_", "-"), v)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        self.reply(200, ICS if self.path == "/tajna.ics" else b"<html>")

    def do_PROPFIND(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        SEEN.append((self.command, self.path))
        if self.path == "/.well-known/caldav": return self.reply(301, Location="/dav/")
        if self.headers.get("Authorization") != "Basic " + base64.b64encode("ja@x.cz:šifra".encode()).decode():
            return self.reply(401, WWW_Authenticate='Basic realm="x"')
        body = {"/dav/": response("/dav/", "<d:current-user-principal><d:href>/p/ja/</d:href></d:current-user-principal>"),
                "/k/a/": response("/k/a/", "<d:current-user-principal><d:href>/p/ja/</d:href></d:current-user-principal>"),
                "/p/ja/": response("/p/ja/", '<c:calendar-home-set><d:href>/k/</d:href></c:calendar-home-set><c:calendar-user-address-set><d:href>/p/ja/</d:href>'
                                   '<d:href>mailto:drugi@x.cz</d:href><d:href>mailto:ja@x.cz</d:href></c:calendar-user-address-set><c:schedule-outbox-URL><d:href>/k/out/</d:href></c:schedule-outbox-URL>'),
                "/k/": response("/k/", "<d:resourcetype><d:collection/></d:resourcetype>") + calendar("/k/a/", "Moj") + calendar("/k/b/", "Tuđi", right="read") + calendar("/k/t/", "Zadaci", comp="VTODO")}.get(self.path)
        if body is None: return self.reply(404)
        self.reply(207, f"<d:multistatus {NS}>{body}</d:multistatus>".encode(), DAV="1, calendar-access, calendar-auto-schedule")


class Accounts(unittest.TestCase):
    def setUp(self):
        self.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.addCleanup(self.web.server_close); self.addCleanup(self.web.shutdown)
        self.at = f"http://127.0.0.1:{self.web.server_port}"
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); t = Path(tmp.name); self.keys, self.links = {}, {}
        for p in (mock.patch.object(store, "CONFIG", t / "c.json"), mock.patch.object(store, "DATA", t / "d"), mock.patch.object(store, "STATE", t / "s"),
                  mock.patch.object(accounts, "keyring_store", lambda u, n, p: self.keys.__setitem__((u, n), p)),
                  mock.patch.object(accounts, "link_store", self.links.__setitem__), mock.patch.object(accounts.subprocess, "run"),
                  mock.patch.object(accounts, "same_site", lambda a, b: b.startswith(self.at)), mock.patch.object(accounts, "tidy_url", lambda u: u)):
            p.start(); self.addCleanup(p.stop)

    def test_without_a_keyring(self):
        run = accounts.subprocess.run; gone = subprocess.CalledProcessError(1, "x")
        for wrong in (gone, subprocess.TimeoutExpired("x", 60)):
            run.side_effect = wrong
            with self.assertRaisesRegex(accounts.Unusable, "^no-keyring$"): accounts.keep_secret("L", ["a", "b"], "tajna")
        with mock.patch.object(accounts, "keyring_store", lambda u, n, p: accounts.keep_secret("L", [u, n], p)), self.assertRaisesRegex(accounts.Unusable, "no-keyring"):
            accounts.add_server(self.at + "/", "ja@x.cz", "šifra")
        self.assertFalse(store.CONFIG.exists())
        run.side_effect = None; accounts.keep_secret("L", ["a", "b"], "tajna"); self.assertNotIn("tajna", str(run.call_args.args)); self.assertEqual(run.call_args.kwargs["input"], b"tajna")

    def test_add_finds_calendars(self):
        SEEN.clear()
        found = accounts.add_server(self.at + "/", "ja@x.cz", "šifra")
        self.assertEqual([(e["name"], e["writable"], e["color"]) for e in found], [("Moj", True, "#FF8800"), ("Tuđi", False, "#FF8800")])
        self.assertEqual((found[0]["address"], found[0]["invites"], found[0]["sendChanges"]), ("ja@x.cz", True, True))
        self.assertEqual({m for m, _ in SEEN}, {"PROPFIND"})
        self.assertNotIn("šifra", store.CONFIG.read_text())
        self.assertEqual(len(self.keys), 2)
        accounts.add_server(self.at + "/", "ja@x.cz", "šifra")
        self.assertEqual(len(store.load_config()["calendars"]), 2)
        a, b = (e["id"] for e in found)
        with mock.patch.object(store, "synced", lambda i: True):
            self.assertEqual([c["isDefault"] for c in events.overview()], [True, False])
            self.assertTrue(events.overview()[0]["canInvite"])
        with mock.patch.object(accounts, "keyring_lookup", lambda *x: "šifra"): self.assertEqual(accounts.find_calendars(a), [])
        # A wrong password changes nothing, a good one is for the whole account.
        self.keys.clear(); before = store.CONFIG.read_text()
        real = accounts.urlsplit
        https = mock.patch.object(accounts, "urlsplit", lambda u: real(u)._replace(scheme="https"))
        with https, self.assertRaises(accounts.Unusable) as caught: accounts.set_password(b, "kriva")
        self.assertEqual((str(caught.exception), self.keys, store.CONFIG.read_text()), ("password", {}, before))
        with mock.patch.object(accounts, "test_login", lambda *x: ("ok", True, "basic")): accounts.set_password(b, "šifra")
        self.assertEqual(set(self.keys.values()), {"šifra"}); self.assertEqual(len(self.keys), 2)
        accounts.remove(a); self.assertEqual([e["id"] for e in store.load_config()["calendars"]], [b])

    def test_wrong_password_and_no_calendar(self):
        for call, code in ((lambda: accounts.add_server(self.at + "/", "ja@x.cz", "x"), "password"), (lambda: accounts.add_link(self.at + "/"), "no-calendar")):
            with self.assertRaises(accounts.Unusable) as caught: call()
            self.assertEqual(str(caught.exception), code)
        self.assertEqual((self.keys, self.links), ({}, {}))

    def test_link(self):
        real = accounts.urlsplit
        with mock.patch.object(accounts, "urlsplit", lambda u: real(u.replace("http://", "https://"))):
            entry = accounts.add_link(self.at + "/tajna.ics")[0]
            self.assertEqual((entry["name"], entry["source"]), ("Posao, ured", "ics"))
            self.assertNotIn("tajna", store.CONFIG.read_text())
            with mock.patch.object(sync, "link_lookup", self.links.get): self.assertEqual(sync.sync_calendar(entry), "ok")
        store.write_json(store.STATE / "sync.json", {entry["id"]: {"lastSync": 1}})
        self.assertEqual(events.load_all()[1][0]["title"], "Sastanak")


class Rules(unittest.TestCase):
    def test_same_site(self):
        yes = accounts.same_site
        for a, b in (("https://a.cz/", "https://A.cz:443/x"), ("https://a.cz:8443/", "https://a.cz:8443/x"),
                     ("https://caldav.icloud.com/", "https://p12-caldav.icloud.com/x"), ("https://caldav.icloud.com/", "https://p12-caldav.icloud.com:443/x"),
                     ("https://contacts.icloud.com/", "https://p7-contacts.icloud.com/x")):
            self.assertTrue(yes(a, b), (a, b))
        for a, b in (("https://a.cz/", "http://a.cz/"), ("https://a.cz/", "https://a.cz:8443/"), ("https://a.cz/", "https://a.cz:x/"),
                     ("https://dav.dobar.cz/", "https://dav.losi.cz/"), ("https://a.co.uk/", "https://b.co.uk/"), ("https://dobar.cz/", "https://dobar.cz.losi.cz/"),
                     ("https://ana.duckdns.org/", "https://marko.duckdns.org/"), ("https://dav.firma.cz/", "https://www.firma.cz/"),
                     ("https://a.cz/", "https://losi.cz\\@a.cz/"), ("https://a.cz/", "https://a.cz@losi.cz/"),
                     ("https://caldav.icloud.com/", "https://p12-contacts.icloud.com/"), ("https://caldav.icloud.com/", "https://www.icloud.com/"),
                     ("https://caldav.icloud.com/", "https://p12-caldav.icloud.com:8443/"), ("https://caldav.icloud.com/", "https://p12-caldav.icloud.com.losi.cz/"),
                     ("https://caldav.icloud.com/", "https://px-caldav.icloud.com/"), ("https://p12-caldav.icloud.com/", "https://p13-caldav.icloud.com/")):
            self.assertFalse(yes(a, b), (a, b))

    def test_password_stays(self):
        """A redirect or a discovered address on a neighbour's host gets no request at all."""
        asked = []

        class Answer:
            status_code, headers = 302, {"Location": "https://marko.duckdns.org/dav/"}
            def __enter__(self): return self
            def __exit__(self, *_): return False

        server = accounts.Server("https://ana.duckdns.org/", "ana", "tajna")
        with mock.patch.object(server.session, "request", lambda method, url, **_: asked.append(url) or Answer()):
            self.assertEqual(server.ask("https://ana.duckdns.org/", "")[0], 0)
            self.assertEqual(server.ask("https://marko.duckdns.org/dav/", "")[0], 0)
        self.assertEqual(asked, ["https://ana.duckdns.org/"])

    def test_addresses(self):
        self.assertEqual(accounts.tidy_url("caldav.seznam.cz"), "https://caldav.seznam.cz")
        self.assertEqual(accounts.tidy_url("webcal://a.cz/x.ics"), "https://a.cz/x.ics")
        for bad in ("http://a.cz", "", "localhost", "https://a.cz/x y"):
            with self.assertRaises(accounts.Unusable): accounts.tidy_url(bad)


unittest.main()
