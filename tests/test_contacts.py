"""The address book with made-up accounts and servers."""
import http.server, sys, tempfile, threading, unittest
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent.parent))
import accounts, contacts, graph, online, store

NS = 'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav"'
CARDS = "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Ana Marić\\, dr.\r\nitem1.EMAIL;TYPE=HOME:ana@x.cz\r\nEMAIL:mailto:ana@posao.cz\r\nEMAIL:nije adresa\r\nTEL:123\r\nEND:VCARD\r\nBEGIN:VCARD\r\nN:Novak;Petr;;;\r\nEMAIL:p@x.cz\r\nEND:VCARD\r\n"
SEEN = []


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def answer(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))); SEEN.append(self.command)
        if "Authorization" not in self.headers: self.send_response(401); self.send_header("WWW-Authenticate", "Basic"); self.send_header("Content-Length", "0"); return self.end_headers()
        if self.command == "REPORT" and b"EMAIL" in body and self.server.plain: self.send_response(400); self.send_header("Content-Length", "0"); return self.end_headers()
        inner = {"/": "<d:current-user-principal><d:href>/p/</d:href></d:current-user-principal>", "/p/": "<c:addressbook-home-set><d:href>/h/</d:href></c:addressbook-home-set>"}.get(self.path, "")
        inner = f"<c:address-data>{CARDS}</c:address-data>" if self.command == "REPORT" else inner
        parts = [(self.path, inner)] if self.path != "/h/" else [("/h/", "<d:resourcetype><d:collection/></d:resourcetype>"), ("/h/k/", "<d:resourcetype><d:collection/><c:addressbook/></d:resourcetype>")]
        out = f"<d:multistatus {NS}>{''.join(f'<d:response><d:href>{h}</d:href><d:propstat><d:prop>{p}</d:prop></d:propstat></d:response>' for h, p in parts)}</d:multistatus>".encode()
        self.send_response(207); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
    do_PROPFIND = do_REPORT = answer


class Contacts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); [(p.start(), self.addCleanup(p.stop)) for p in (mock.patch.object(store, "STATE", Path(tmp.name)), mock.patch.object(store, "CONFIG", Path(tmp.name) / "c.json"))]

    def test_carddav(self):
        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); threading.Thread(target=web.serve_forever, daemon=True).start(); self.addCleanup(web.server_close); self.addCleanup(web.shutdown)
        with mock.patch.object(accounts, "same_site", lambda a, b: True), mock.patch.object(accounts, "tidy_url", lambda u: u):
            web.plain = False; ask = lambda: contacts.from_carddav({"url": f"http://127.0.0.1:{web.server_port}/", "user": "ja", "kind": "webdav"}, "x")
            found = ask(); web.plain = True; self.assertEqual(ask(), found)
        self.assertEqual(found, [{"name": "Ana Marić, dr.", "email": "ana@x.cz"}, {"name": "Ana Marić, dr.", "email": "ana@posao.cz"}, {"name": "Petr Novak", "email": "p@x.cz"}])
        self.assertEqual(set(SEEN), {"PROPFIND", "REPORT"})

    def test_keeps_drops_and_waits_a_day(self):
        there = {("webdav x", "ja"): {"kind": "webdav"}, ("microsoft", "ja"): {"kind": "microsoft"}}; asked = []
        def ask(key, account):
            asked.append(key[0])
            if key[0] == self.down: raise graph.Trouble("network")
            return [{"name": "" if key[0] == "microsoft" else "Ana", "email": "Ana@x.cz"}, {"name": "", "email": key[0].split()[0] + "@x.cz"}]
        mails = lambda: sorted(p["name"] + p["email"] for p in contacts.everyone(contacts.refresh()))
        with mock.patch.object(online, "signed_in", lambda feature: dict(there)), mock.patch.object(contacts, "ask", ask), mock.patch("sys.stderr"):
            self.down = ""; self.assertEqual(mails(), ["AnaAna@x.cz", "microsoft@x.cz", "webdav@x.cz"]); mails(); self.assertEqual(len(asked), 2)
            store.write_json(contacts.file(), contacts.load() | {"tried": 1}); self.down = "microsoft"; self.assertEqual(len(mails()), 3); self.assertEqual(len(asked), 4)
            del there["microsoft", "ja"]; self.assertEqual(mails(), ["AnaAna@x.cz", "webdav@x.cz"]); self.assertNotIn("microsoft", contacts.file().read_text())
        self.assertEqual(contacts.file().stat().st_mode & 0o77, 0)

    def test_default_book_comes_first(self):
        who = lambda n: {"name": n, "email": n.lower() + "@x.cz"}
        kept = {"accounts": {"webdav prazan ja": [], "webdav dav.x.cz ja": [who("Ana"), who("Zoran")], "microsoft ja@h.cz": [who("Boris"), who("Ana")]}, "tried": 1}; store.write_json(contacts.file(), kept)
        store.save_config({"accountNames": {"webdav dav.x.cz ja": "Posao"}, "calendars": [{"id": "a", "source": "caldav", "online": "webdav dav.x.cz", "account": "dav.x.cz", "user": "ja"}]})
        order = lambda: [p["name"] for p in contacts.everyone(contacts.load())]
        self.assertEqual([(b["name"], b["count"], b["isDefault"]) for b in contacts.books(kept)], [("prazan", 0, False), ("Posao", 2, True), ("ja@h.cz", 2, False)]); self.assertEqual(order(), ["Ana", "Zoran", "Boris"])
        contacts.make_default("microsoft ja@h.cz"); self.assertEqual(order(), ["Ana", "Boris", "Zoran"])
        with self.assertRaises(ValueError): contacts.make_default("nema")


unittest.main()
