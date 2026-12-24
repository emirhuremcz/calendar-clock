"""A made-up Thunderbird profile, keyring and server; nothing real is touched."""
import base64, ctypes, json, os, stat, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
CODE = Path(__file__).parent.parent
sys.path.insert(0, str(CODE))
import accounts, events, store

SECRET = "tajna-šifra:€1"
# NSS can be opened once per process here, so encryption runs in its own.
ENCRYPT = """
import sys, base64, ctypes; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1])
import accounts as a
n = a.load_nss(); assert n.NSS_InitReadWrite(b"sql:" + sys.argv[2].encode()) == 0
s = n.PK11_GetInternalKeySlot(); assert n.PK11_CheckUserPassword(s, sys.argv[3].encode()) == 0
for t in sys.argv[4:]:
    raw = t.encode(); b = ctypes.create_string_buffer(raw, len(raw))
    i = a.SECItem(0, ctypes.cast(b, ctypes.c_void_p), len(raw)); k = a.SECItem(0, None, 0); o = a.SECItem(0, None, 0)
    assert n.PK11SDR_Encrypt(ctypes.byref(k), ctypes.byref(i), ctypes.byref(o), None) == 0
    print(base64.b64encode(ctypes.string_at(o.data, o.len)).decode())
"""


def make_profile(root, primary=""):
    profile = root / "p"
    (profile / "calendar-data").mkdir(parents=True)
    (root / "profiles.ini").write_text("[Profile0]\nPath=p\nDefault=1\n")
    pw = root / "pw"; pw.write_text(primary + "\n")
    subprocess.run(["certutil", "-N", "-d", f"sql:{profile}", "-f", pw], check=True, capture_output=True)
    out = subprocess.run([sys.executable, "-c", ENCRYPT, CODE, profile, primary, "ja@x", SECRET, "drugi@x", "ne-diraj"],
                         check=True, capture_output=True, text=True).stdout.split()
    logins = [("https://dav.example", out[0], out[1]), ("https://dav.example", out[2], out[3]),
              ("imap://mail.example", "nije-base64!", "nije-base64!")]
    (profile / "logins.json").write_text(json.dumps({"logins": [
        {"hostname": h, "encryptedUsername": u, "encryptedPassword": p} for h, u, p in logins]}))
    prefs = {"a": dict(type="caldav", name="Moj", color="#112233", uri="https://dav.example/c/1/", username="ja@x", readOnly=False),
             "g": dict(type="caldav", name="Gmail", color="x", uri="https://apidata.googleusercontent.com/caldav/v2/q/events/", username="q"),
             "h": dict(type="storage", name="Home", uri="moz-storage-calendar://")}
    (profile / "prefs.js").write_text("".join(
        f'user_pref("calendar.registry.{c}.{k}", {json.dumps(v)});\n' for c, p in prefs.items() for k, v in p.items()))
    return profile


def answer(privileges="<d:write/>", kind="<c:calendar/>"):
    return (f'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:response><d:propstat><d:prop>'
            f'<d:resourcetype><d:collection/>{kind}</d:resourcetype><d:current-user-privilege-set><d:privilege>'
            f'{privileges}</d:privilege></d:current-user-privilege-set></d:prop></d:propstat></d:response></d:multistatus>').encode()


class Accounts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.keyring = {}
        for p in (mock.patch.object(events, "THUNDERBIRD", root), mock.patch.object(accounts, "learn_identity", lambda e, p: None),
                  mock.patch.object(store, "CONFIG", root / "cfg" / "calendars.json"),
                  mock.patch.object(accounts, "keyring_store", lambda u, n, p: self.keyring.__setitem__((u, n), p)),
                  mock.patch.object(accounts, "keyring_lookup", lambda u, n: self.keyring.get((u, n)))):
            p.start(); self.addCleanup(p.stop)
        self.root = root

    def server(self, status, writable=True):
        self.asked = []
        def login(url, user, password):
            self.asked.append((url, user, password)); return status, writable, "basic"
        p = mock.patch.object(accounts, "test_login", login); p.start(); self.addCleanup(p.stop)

    def test_import(self):
        profile = make_profile(self.root)
        before = {p: p.read_bytes() for p in profile.iterdir() if p.is_file()}
        self.server("ok")
        cals = {c["id"]: c for c in accounts.import_calendars()}
        self.assertEqual(self.asked, [("https://dav.example/c/1/", "ja@x", SECRET)])
        self.assertEqual(self.keyring, {("https://dav.example/c/1/", "ja@x"): SECRET})
        self.assertEqual((cals["a"]["status"], cals["a"]["writable"], cals["a"]["enabled"]), ("ok", True, True))
        self.assertEqual((cals["g"]["source"], cals["g"]["writable"], cals["h"]["account"]), ("thunderbird", False, "Thunderbird"))
        text = store.CONFIG.read_text()
        self.assertNotIn("tajna", text)
        self.assertEqual(stat.S_IMODE(store.CONFIG.stat().st_mode), 0o600)
        self.assertEqual(before, {p: p.read_bytes() for p in profile.iterdir() if p.is_file()})
        # A second import keeps a switched off calendar off.
        config = accounts.load_config(); config["calendars"][0]["enabled"] = False; accounts.save_config(config)
        self.assertEqual([c["enabled"] for c in accounts.import_calendars()], [False, True, True])

    def test_refused_password_is_not_stored(self):
        make_profile(self.root); self.server("password")
        self.assertEqual(accounts.import_calendars()[0]["status"], "password")
        self.assertEqual(self.keyring, {})

    def test_offline_keeps_the_password(self):
        make_profile(self.root); self.server("network")
        self.assertEqual(accounts.import_calendars()[0]["status"], "network")
        self.assertEqual(len(self.keyring), 1)

    def test_primary_password(self):
        make_profile(self.root, "Glavna1!"); self.server("ok")
        with self.assertRaises(accounts.PrimaryPasswordNeeded):
            accounts.import_calendars()
        self.assertFalse(store.CONFIG.exists())
        self.assertEqual(accounts.import_calendars("Glavna1!")[0]["status"], "ok")


class Login(unittest.TestCase):
    def run_login(self, *answers, url="https://dav.example/c/"):
        self.calls = []
        def fake(session, address, auth=None):
            self.calls.append((address, auth, session.trust_env)); return answers[len(self.calls) - 1]
        with mock.patch.object(accounts, "propfind", fake):
            return accounts.test_login(url, "ja", SECRET)[:2]

    def test_basic_and_digest(self):
        for offer, kind in (('Basic realm="x"', "HTTPBasicAuth"), ('Digest realm="x", nonce="1"', "HTTPDigestAuth")):
            result = self.run_login((401, {"WWW-Authenticate": offer}, b""), (207, {}, answer()))
            self.assertEqual(result, ("ok", True))
            self.assertIsNone(self.calls[0][1])
            self.assertEqual(type(self.calls[1][1]).__name__, kind)
            self.assertFalse(self.calls[1][2])

    def test_answers(self):
        ask = (401, {"WWW-Authenticate": "Basic"}, b"")
        self.assertEqual(self.run_login(ask, (401, {}, b"")), ("password", False))
        self.assertEqual(self.run_login(ask, (302, {}, b"")), ("server", False))
        self.assertEqual(self.run_login(ask, (207, {}, b"<html")), ("server", False))
        self.assertEqual(self.run_login(ask, (207, {}, answer(kind=""))), ("server", False))
        self.assertEqual(self.run_login(ask, (207, {}, answer("<d:read/>"))), ("ok", False))

    def test_never_without_https(self):
        self.assertEqual(self.run_login(url="http://dav.example/"), ("server", False))
        self.assertEqual(self.calls, [])


unittest.main()
