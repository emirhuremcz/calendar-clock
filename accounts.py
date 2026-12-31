#!/usr/bin/env python3
"""Bring Thunderbird's calendars and their passwords over to the clock.

    accounts.py import                 import every calendar and test the logins
    accounts.py test                   test the stored logins again
    accounts.py set-password ID        read a new password from stdin, test, store;
                                       it is for every calendar of that account
    accounts.py add                    {"url"} of an ICS link as JSON on stdin
    accounts.py online                 add the accounts signed in to in GNOME Online
                                       Accounts, or open its window for one
    accounts.py pick-up                add what was signed in to there since, without
                                       a window; what was removed here stays away
    accounts.py add-back               {"service", "user"} on stdin: bring one that was
                                       removed here back
    accounts.py leave-out              {"service", "user"} on stdin: a refused account
                                       is not asked for again
    accounts.py sign-in ID             open that window to sign in again
    accounts.py find ID                look for new calendars in this one's account
    accounts.py rename ID              read a new name from stdin
    accounts.py color ID #RRGGBB       its color here
    accounts.py rename-account ID      name the account this calendar is in, from
                                       stdin; an empty name brings the usual one back
    accounts.py remove-account ID      forget all calendars of that account
    accounts.py default ID             new events go here unless told otherwise
    accounts.py server ID              read an imported calendar from its server
    accounts.py offline ID             read it from Thunderbird's copy instead
    accounts.py remove ID              forget a calendar; the server keeps it
    accounts.py enable ID              switch a calendar on
    accounts.py disable ID             switch it off, once its changes are sent

`import` reads a Thunderbird Primary Password from stdin when it is given
--primary-password. The answer is JSON on stdout and never holds a password.

Passwords live in the keyring only. calendars.json has names, colors,
addresses and user names. Thunderbird's files are copied and only the copy is
read, and only the logins its calendars need are decrypted.
"""

import base64
import configparser
import contextlib
import ctypes
import fcntl
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import requests

import events
import graph
import online
import store
import system
import words
from store import load_config, save_config

SERVICE = "calendar-clock"
TIMEOUT = 15
MAX_ANSWER = 1_000_000


class PrimaryPasswordNeeded(Exception):
    pass


class NssError(Exception):
    pass


# ---- Thunderbird's saved logins, through NSS


class SECItem(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint), ("data", ctypes.c_void_p), ("len", ctypes.c_uint)]


def load_nss():
    nss = ctypes.CDLL("libnss3.so")
    pointer, item = ctypes.c_void_p, ctypes.POINTER(SECItem)
    nss.NSS_Init.argtypes = [ctypes.c_char_p]
    nss.PK11_GetInternalKeySlot.restype = pointer
    nss.PK11_FreeSlot.argtypes = [pointer]
    nss.PK11_CheckUserPassword.argtypes = [pointer, ctypes.c_char_p]
    nss.PK11SDR_Encrypt.argtypes = [item, item, item, pointer]
    nss.PK11SDR_Decrypt.argtypes = [item, item, pointer]
    nss.SECITEM_ZfreeItem.argtypes = [item, ctypes.c_int]
    return nss


def decrypt(nss, encoded):
    raw = base64.b64decode(encoded)
    buffer = ctypes.create_string_buffer(raw, len(raw))
    source = SECItem(0, ctypes.cast(buffer, ctypes.c_void_p), len(raw))
    result = SECItem(0, None, 0)
    if nss.PK11SDR_Decrypt(ctypes.byref(source), ctypes.byref(result), None) != 0:
        raise NssError("a saved login could not be decrypted")
    try:
        return ctypes.string_at(result.data, result.len).decode("utf-8")
    finally:
        nss.SECITEM_ZfreeItem(ctypes.byref(result), 0)


def origin(url):
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc.rpartition('@')[2]}".lower()


def read_passwords(profile, wanted, primary_password=""):
    """{(origin, user): password} for the wanted pairs and nothing else."""
    with open(profile / "logins.json", encoding="utf-8") as source:
        saved = json.load(source).get("logins", [])
    origins = {place for place, _ in wanted}
    saved = [login for login in saved if str(login.get("hostname", "")).lower() in origins]
    if not saved:
        return {}
    # pkcs11.txt stays behind: it names the real profile, and NSS would open
    # that instead of the copy. NSS writes a new one here.
    with tempfile.TemporaryDirectory(prefix="calendar-clock-", dir=os.environ.get("XDG_RUNTIME_DIR")) as folder:
        for name in ("key4.db", "cert9.db"):
            for suffix in ("", "-wal"):
                if (profile / (name + suffix)).exists():
                    shutil.copyfile(profile / (name + suffix), Path(folder) / (name + suffix))
        nss = load_nss()
        if nss.NSS_Init(b"sql:" + os.fsencode(folder)) != 0:
            raise NssError("Thunderbird's key store could not be opened")
        try:
            slot = nss.PK11_GetInternalKeySlot()
            try:
                if nss.PK11_CheckUserPassword(slot, primary_password.encode("utf-8")) != 0:
                    raise PrimaryPasswordNeeded
            finally:
                nss.PK11_FreeSlot(slot)
            found = {}
            for login in saved:
                pair = (login["hostname"].lower(), decrypt(nss, login["encryptedUsername"]))
                if pair in wanted:
                    found[pair] = decrypt(nss, login["encryptedPassword"])
            return found
        finally:
            nss.NSS_Shutdown()


# ---- Keyring. The password goes through stdin, never on a command line.


def keyring_attributes(url, user):
    # The bare host: vdirsyncer tidies the arguments of its password command as
    # if they were paths, which would turn "https://" into "https:/".
    return ["service", SERVICE, "server", urlsplit(url).netloc.rpartition("@")[2].lower(), "user", user]


def keep_secret(label, attributes, value):
    """It fails where no keyring runs, and waits where one is locked and nobody opens it."""
    try:
        subprocess.run(["secret-tool", "store", "--label", label, *attributes], input=value.encode("utf-8"),
                       check=True, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.SubprocessError:
        raise Unusable("no-keyring") from None


def keyring_store(url, user, password):
    keep_secret(f"Calendar: {user} at {urlsplit(url).hostname}", keyring_attributes(url, user), password)


def keyring_lookup(url, user):
    answer = subprocess.run(
        ["secret-tool", "lookup", *keyring_attributes(url, user)],
        timeout=60, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    return answer.stdout.decode("utf-8") if answer.returncode == 0 and answer.stdout else None


# ---- Testing a login. PROPFIND only asks; it changes nothing on the server.

ASK = b"""<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>
<d:resourcetype/><d:current-user-privilege-set/><c:supported-calendar-component-set/>
</d:prop></d:propfind>"""


def propfind(session, url, auth=None):
    """Status, headers and body, with a redirect reported rather than followed."""
    headers = {"Depth": "0", "Content-Type": "application/xml; charset=utf-8"}
    with session.request("PROPFIND", url, data=ASK, headers=headers, auth=auth, timeout=TIMEOUT,
                         allow_redirects=False, stream=True) as answer:
        body = answer.raw.read(MAX_ANSWER, decode_content=True)
        return answer.status_code, answer.headers, body


def test_login(url, user, password):
    """(status, writable, auth), status one of ok, password, network, server."""
    auth = "basic"
    if urlsplit(url).scheme != "https":
        return "server", False, auth
    with requests.Session() as session:
        session.trust_env = False  # no ~/.netrc login in place of ours
        try:
            status, headers, _ = propfind(session, url)
            offered = headers.get("WWW-Authenticate", "").lower() if status == 401 else ""
            # Digest never sends the password itself, so it wins when offered.
            if re.search(r"(^|,\s*)digest\s", offered):
                auth, login = "digest", requests.auth.HTTPDigestAuth(user, password)
            else:
                login = requests.auth.HTTPBasicAuth(user.encode("utf-8"), password.encode("utf-8"))
            status, _, body = propfind(session, url, login)
        except requests.RequestException:
            return "network", False, auth
    if status in (401, 403):
        return "password", False, auth
    if status != 207:
        return "server", False, auth
    return *read_answer(body), auth


def read_answer(body):
    dav, cal = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"
    try:
        tree = ET.fromstring(body)
    except ET.ParseError:
        return "server", False
    if tree.find(f".//{dav}resourcetype/{cal}calendar") is None:
        return "server", False
    granted = {p.tag for p in tree.iterfind(f".//{dav}current-user-privilege-set/{dav}privilege/*")}
    return "ok", bool(granted & {dav + "write", dav + "write-content", dav + "bind", dav + "all"})


# ---- calendars.json


def registry(profile):
    """Every calendar in Thunderbird with the settings the import needs."""
    pattern = re.compile(r'^user_pref\("calendar\.registry\.([^."]+)\.(name|color|type|uri|username|readOnly)", (.*)\);$')
    found = {}
    with open(profile / "prefs.js", encoding="utf-8", errors="replace") as prefs:
        for line in prefs:
            match = pattern.match(line.rstrip("\n"))
            if match:
                try:
                    found.setdefault(match[1], {})[match[2]] = json.loads(match[3])
                except ValueError:
                    pass
    return {key: value for key, value in found.items() if "type" in value}


def describe(cal_id, prefs):
    """One calendars.json entry. Google's token belongs to Thunderbird, so its
    calendars, like local ones, are read from Thunderbird's own copy."""
    uri = str(prefs.get("uri", ""))
    host = urlsplit(uri).hostname or ""
    google = host.endswith("googleusercontent.com") or host.endswith("google.com")
    color = str(prefs.get("color", ""))
    entry = {
        "id": cal_id,
        "name": str(prefs.get("name", ""))[:200],
        "color": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#a8c2e1",
        "source": "thunderbird",
        "account": "Google" if google else "Thunderbird",
        "writable": False,
        "status": "ok",
    }
    if prefs["type"] == "caldav" and not google and uri.startswith("https://") and prefs.get("username"):
        parts = urlsplit(uri)
        entry |= {
            "source": "caldav",
            "account": host,
            "url": parts._replace(netloc=parts.netloc.rpartition("@")[2], query="", fragment="").geturl(),
            "user": str(prefs["username"]),
            "readOnly": prefs.get("readOnly") is True,
            "status": "password",
        }
    return entry


def try_password(entry, password, store=True):
    """Test, and keep the password unless the server turned it down."""
    status, writable, auth = test_login(entry["url"], entry["user"], password)
    entry["status"] = status
    if status == "ok":
        entry["auth"] = auth
        entry["writable"] = writable and not entry.get("readOnly")
        learn_identity(entry, password)
    if store and status != "password":
        keyring_store(entry["url"], entry["user"], password)


def credentials(user, password, auth):
    if auth == "google":
        return online.Bearer(password)
    if auth == "digest":
        return requests.auth.HTTPDigestAuth(user, password)
    return requests.auth.HTTPBasicAuth(user.encode("utf-8"), password.encode("utf-8"))


def host_and_port(url):
    """(host, port) of an https address, None for any other."""
    if "\\" in url:
        return None  # read as one host here and as another by requests
    try:
        parts = urlsplit(url)
        return (parts.hostname, parts.port or 443) if parts.scheme == "https" and parts.hostname else None
    except ValueError:
        return None


def same_site(first, second):
    """Whether the password for first may go to second: only to the same host and
    port. iCloud alone names another host, the numbered one that holds the
    account, as p12-caldav.icloud.com for caldav.icloud.com."""
    a, b = host_and_port(first), host_and_port(second)
    if not a or not b:
        return False
    if a == b:
        return True
    return (a in (("caldav.icloud.com", 443), ("contacts.icloud.com", 443)) and b[1] == 443
            and re.fullmatch(r"p[0-9]+-" + re.escape(a[0]), b[0]) is not None)


class Server:
    """Questions to one CalDAV server. PROPFIND only; nothing is changed."""

    def __init__(self, url, user, password, auth="basic"):
        self.url, self.login = url, credentials(user, password, auth)
        self.session = requests.Session()
        self.session.trust_env = False

    def ask(self, url, inner, depth="0"):
        """(status, final url, {href: element}, headers)"""
        body = ('<?xml version="1.0" encoding="utf-8"?><d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav" '
                f'xmlns:i="http://apple.com/ns/ical/"><d:prop>{inner}</d:prop></d:propfind>').encode()
        for _ in range(4):
            if not same_site(self.url, url):
                return 0, url, {}, {}
            with self.session.request("PROPFIND", url, data=body, auth=self.login, timeout=TIMEOUT, allow_redirects=False, stream=True,
                                      headers={"Depth": depth, "Content-Type": "application/xml; charset=utf-8"}) as answer:
                if answer.status_code in (301, 302, 303, 307, 308) and answer.headers.get("Location"):
                    url = urljoin(url, answer.headers["Location"])
                    continue
                text = answer.raw.read(MAX_ANSWER, decode_content=True)
                try:
                    found = ET.fromstring(text).iter("{DAV:}response") if answer.status_code == 207 else []
                    return answer.status_code, url, {urljoin(url, r.findtext("{DAV:}href", "")): r for r in found}, answer.headers
                except ET.ParseError:
                    return answer.status_code, url, {}, answer.headers
        return 0, url, {}, {}

    def link(self, url, prop, inner):
        """The address inside one property of url."""
        _, at, found, headers = self.ask(url, inner)
        for element in found.values():
            href = element.findtext(f".//{prop}/{{DAV:}}href")
            if href:
                return urljoin(at, href.strip()), headers
        return None, headers

    def principal(self, url):
        return self.link(url, "{DAV:}current-user-principal", "<d:current-user-principal/>")[0]

    def calendars(self, home):
        """[(url, name, color, writable)] of what holds events."""
        cal, result = "{urn:ietf:params:xml:ns:caldav}", []
        _, _, found, _ = self.ask(home, "<d:displayname/><d:resourcetype/><i:calendar-color/><c:supported-calendar-component-set/>"
                                        "<d:current-user-privilege-set/>", "1")
        for url, element in found.items():
            kinds = {c.get("name", "").upper() for c in element.iter(cal + "comp")}
            if element.find(f".//{{DAV:}}resourcetype/{cal}calendar") is None or (kinds and "VEVENT" not in kinds) or not same_site(self.url, url):
                continue
            granted = {p.tag for p in element.iterfind(".//{DAV:}current-user-privilege-set/{DAV:}privilege/*")}
            color = (element.findtext(".//{http://apple.com/ns/ical/}calendar-color") or "").strip()[:7]
            result.append((url, (element.findtext(".//{DAV:}displayname") or "").strip()[:200], color,
                           bool(granted & {"{DAV:}write", "{DAV:}write-content", "{DAV:}bind", "{DAV:}all"})))
        return result

    def identity(self, url, user):
        """(address invitations go out from, whether the server sends them)"""
        cal = "{urn:ietf:params:xml:ns:caldav}"
        principal = self.principal(url)
        if not principal:
            return "", False
        _, _, found, headers = self.ask(principal, "<c:calendar-user-address-set/><c:schedule-outbox-URL/>")
        links = [h for element in found.values() for h in element.iterfind(f".//{cal}calendar-user-address-set/{{DAV:}}href")
                 if (h.text or "").strip().lower().startswith("mailto:")]
        mails = [h.text.strip()[7:] for h in sorted(links, key=lambda h: h.get("preferred") != "1")]
        mail = next((m for m in mails if m.lower() == user.lower()), mails[0] if mails else "")
        outbox = any(element.find(f".//{cal}schedule-outbox-URL/{{DAV:}}href") is not None for element in found.values())
        dav = headers.get("DAV", "")
        if "calendar-auto-schedule" not in dav:
            with self.session.options(url, auth=self.login, timeout=TIMEOUT, allow_redirects=False) as answer:
                dav = answer.headers.get("DAV", "")
        return mail, "calendar-auto-schedule" in dav and (outbox or bool(mail))


def learn_identity(entry, password):
    try:
        server = Server(entry["url"], entry["user"], password, entry.get("auth", "basic"))
        entry["address"], entry["invites"] = server.identity(entry["url"], entry["user"])
    except requests.RequestException:
        pass  # asked again with the next test


# ---- Accounts added by hand

COLORS = ("#7aa2f7", "#e0af68", "#9ece6a", "#f7768e", "#bb9af7", "#7dcfff")


def same_calendar(url):
    """An address with nothing left that is only spelling."""
    parts = urlsplit(url)
    return parts.netloc.lower(), unquote(parts.path).rstrip("/")


def online_key(entry):
    return store.online(entry), entry.get("user", "")


def add_online():
    """The accounts that are signed in to but not here yet, apart from those removed
    here. With none, the accounts window opens and this waits for one."""
    def new():
        here = {online_key(e) for e in load_config()["calendars"] if store.online(e)}
        there = online.signed_in()
        with taking():
            left_out = {(n["service"], n["user"]) for n in forget_gone(there)["leftOut"]}
        return sorted(set(there) - here - left_out)

    keys, waited = new(), False
    if not keys:
        keys, waited = online.wait_in_window(new), True
    added, trouble = [], None
    with taking():
        for key in keys:
            found, reason = take(key)
            added += found
            trouble = trouble or reason
    if trouble and not added:
        if not waited:
            online.open_window()  # to mend or remove it there, or to add another
        raise trouble
    if waited:
        # That window is in front by now, and the panel closed.
        system.notify(words.t("notify.account"), words.t("added", count=len(added)))
    return added


@contextlib.contextmanager
def taking():
    """One at a time: the bar of every screen looks for new accounts."""
    store.STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(store.STATE / "online.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def take(key):
    """(calendars, why not). Remembers what the server refused, to say so and to not
    send it the same password again and again."""
    notes, reason = store.load_online(), None
    try:
        found = take_online(key)
    except (Unusable, online.SignInError) as error:
        found, reason = [], error
    if reason is not None and str(reason) == "no-answer":
        return found, reason
    was = {name: [n for n in notes[name] if (n["service"], n["user"]) != key] for name in notes}
    if reason is None and not any(online_key(e) == key for e in load_config()["calendars"]):
        # Nothing of its own to show. Kept aside, or it would be asked for again and again.
        was["leftOut"].append({"service": key[0], "user": key[1]})
        store.save_online(was)
        return [], Unusable("already-here")
    if reason is None:
        if was != notes:
            tried(key, "")
    else:
        was["refused"].append({"service": key[0], "user": key[1], "status": "password" if str(reason) in ("password", "signin-refused") else "server"})
        tried(key, fingerprint(key))
    store.save_online(was)
    return found, reason


def fingerprint(key):
    """Tells one password from another. A token is new every hour, so it does not count."""
    try:
        return key[0] if key[0] in online.TOKENS else hashlib.sha256(online.secret(*key).encode()).hexdigest()
    except online.SignInError:
        return "none"


def tried(key, value=None):
    """The fingerprint of what was refused, in the keyring; "" clears it."""
    attributes = ["service", SERVICE, "refused", " ".join(key)]
    if value is None:
        answer = subprocess.run(["secret-tool", "lookup", *attributes], timeout=60, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        return answer.stdout.decode()
    command = ["store", "--label", "Calendar: refused sign-in"] if value else ["clear"]
    subprocess.run(["secret-tool", *command, *attributes], input=value.encode(), timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def forget_gone(there):
    """What is gone from Online Accounts is forgotten, so signing in anew counts as new."""
    notes = store.load_online()
    kept = {name: [n for n in notes[name] if (n["service"], n["user"]) in there] for name in notes}
    if kept != notes:
        store.save_online(kept)
    return kept


def pick_up():
    """New accounts in Online Accounts, without being asked."""
    try:
        there = online.signed_in()
    except online.SignInError:
        return []  # not installed, or not running
    added, refused = [], []
    with taking():
        kept = forget_gone(there)
        left_out = {(n["service"], n["user"]) for n in kept["leftOut"]}
        failed = {(n["service"], n["user"]) for n in kept["refused"]}
        here = {online_key(e) for e in load_config()["calendars"] if store.online(e)}
        for key in sorted(set(there) - here - left_out):
            before = tried(key) if key in failed else None
            if there[key]["expired"] or before is not None and before == fingerprint(key):
                continue
            found, reason = take(key)
            added += found
            # Where no keyring keeps what was refused it is tried again each time, but said only once.
            if reason is not None and str(reason) not in ("no-answer", "already-here") and before != "":
                refused.append(key[1])
    for title, text in ([(words.t("notify.account"), words.t("added", count=len(added)))] if added else []) + [(words.t("notify.signIn"), html.escape(user, quote=False)) for user in refused]:
        system.notify(title, text)
    return added


def add_back(key):
    with taking():
        found, reason = take(key)
    if reason is not None:
        raise reason
    return found


def leave_out(key):
    """Not picked up by itself any more; add_back() brings it back."""
    with taking():
        notes = store.load_online()
        notes = {name: [n for n in notes[name] if (n["service"], n["user"]) != key] for name in notes}
        notes["leftOut"].append({"service": key[0], "user": key[1]})
        store.save_online(notes)
        tried(key, "")
    return []


def take_online(key):
    where, user = key
    if where == "google":
        return take_google(user)
    if where == "microsoft":
        return take_microsoft(user)
    account = online.signed_in().get(key)
    if account is None:
        raise online.SignInError("signin-refused")
    url = tidy_url(account["url"])
    return add_server(url, user, online.secret(where, user), urlsplit(url).hostname, where)


def take_microsoft(user):
    try:
        found = graph.calendars(online.secret("microsoft", user))
    except graph.Trouble as reason:
        raise Unusable({"password": "signin-refused", "network": "no-answer"}.get(str(reason), "no-calendar")) from None
    config, added = load_config(), []
    for place, name, color, main, writable in sorted(found, key=lambda c: not c[3]):
        entry = next((e for e in config["calendars"] if e.get("graphId") == place and e.get("user") == user), None)
        if entry is None:
            entry = {"id": "own-" + uuid.uuid4().hex, "name": name or user, "enabled": True,
                     "color": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else COLORS[len(config["calendars"]) % len(COLORS)],
                     "source": "graph", "account": "Microsoft", "online": "microsoft", "user": user, "graphId": place}
            config["calendars"].append(entry)
        entry |= {"status": "ok", "writable": writable, "address": user, "invites": "@" in user}
        entry.setdefault("sendChanges", writable)
        added.append(entry)
    save_config(config)
    return added


def elsewhere(config, place, key):
    """Whether another online account shows this very calendar already, as when a family
    shares one. The one that was first keeps it."""
    return any(store.online(e) and online_key(e) != key and same_calendar(e.get("url", "")) == same_calendar(place) for e in config["calendars"])


def take_google(user):
    """Take over the account's calendars. One that was read from Thunderbird until
    now stays the same entry and gets its server."""
    token = online.secret("google", user)
    try:
        server = Server(online.CALENDARS, user, token, "google")
        principal = server.principal(online.CALENDARS) or online.principal(user)
        home = server.link(principal, "{urn:ietf:params:xml:ns:caldav}calendar-home-set", "<c:calendar-home-set/>")[0]
        found = server.calendars(home) if home else []
        if not found:
            raise Unusable("google-api")
        address, invites = server.identity(principal, user)
    except requests.RequestException:
        raise Unusable("no-answer") from None
    try:
        imported = {same_calendar(str(prefs.get("uri", ""))): cal_id for cal_id, prefs in registry(events.profile_dir()).items()}
    except (OSError, configparser.Error):
        imported = {}
    config, added = load_config(), []
    for place, name, color, writable in found:
        old = next((e for e in config["calendars"] if e.get("auth") == "google" and e.get("user") == user
                    and same_calendar(e["url"]) == same_calendar(place)), None)
        old = old or next((e for e in config["calendars"] if e["id"] == imported.get(same_calendar(place)) and not store.online(e)), None)
        if old is None and elsewhere(config, place, ("google", user)):
            continue
        entry = old or {"id": "own-" + uuid.uuid4().hex, "name": name or user, "enabled": True,
                        "color": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else COLORS[len(config["calendars"]) % len(COLORS)]}
        entry |= {"source": "caldav", "account": "Google", "auth": "google", "url": place, "user": user, "writable": writable,
                  "status": "ok", "address": address or user, "invites": invites}
        entry.setdefault("sendChanges", writable)
        entry.pop("offline", None)
        if old is None:
            config["calendars"].append(entry)
        added.append(entry)
    save_config(config)
    return added


class Unusable(Exception):
    """An account that cannot be added; the text is a code for the widget."""


def tidy_url(value):
    value = re.sub(r"(?i)^webcals?://", "https://", value.strip())
    if "://" not in value:
        value = "https://" + value
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or "." not in parts.hostname or re.search(r"\s", value):
        raise Unusable("bad-address")
    return parts._replace(netloc=parts.netloc.rpartition("@")[2]).geturl()


def link_attributes(cal_id):
    return ["service", SERVICE, "link", cal_id]


def link_lookup(cal_id):
    answer = subprocess.run(["secret-tool", "lookup", *link_attributes(cal_id)], timeout=60,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return answer.stdout.decode("utf-8") if answer.returncode == 0 and answer.stdout else None


def link_store(cal_id, link):
    keep_secret("Calendar link", link_attributes(cal_id), link)


def fetch_link(link):
    """(status, bytes). The link is a secret, so nothing here repeats it."""
    try:
        with requests.Session() as session:
            session.trust_env = False
            for _ in range(5):
                if urlsplit(link).scheme != "https":
                    return "server", b""
                with session.get(link, timeout=TIMEOUT, allow_redirects=False, stream=True) as answer:
                    if answer.status_code in (301, 302, 303, 307, 308) and answer.headers.get("Location"):
                        link = urljoin(link, answer.headers["Location"])
                        continue
                    body = answer.raw.read(events.ics.MAX_FILE + 1, decode_content=True)
                    good = answer.status_code == 200 and len(body) <= events.ics.MAX_FILE and b"BEGIN:VCALENDAR" in body[:2000]
                    return ("ok", body) if good else ("server", b"")
    except (requests.RequestException, OSError):
        return "network", b""
    return "server", b""


def add_link(link):
    status, body = fetch_link(link)
    if status != "ok":
        raise Unusable("no-answer" if status == "network" else "no-calendar")
    config = load_config()
    lines = events.ics.unfold(body.decode("utf-8", "replace"))
    name = next((line.partition(":")[2].strip() for line in lines[:200] if line.upper().startswith("X-WR-CALNAME")), "")
    host = urlsplit(link).hostname
    entry = {"id": "own-" + uuid.uuid4().hex, "name": events.ics.unescape(name)[:200] or host, "color": COLORS[len(config["calendars"]) % len(COLORS)],
             "source": "ics", "account": host, "writable": False, "status": "ok", "enabled": True}
    link_store(entry["id"], link)
    config["calendars"].append(entry)
    save_config(config)
    return [entry]


def find_auth(url, user, password):
    """basic or digest, from what the server offers; raises Unusable."""
    with requests.Session() as session:
        session.trust_env = False
        status, headers, _ = propfind(session, url)
    return "digest" if status == 401 and re.search(r"(^|,\s*)digest\s", headers.get("WWW-Authenticate", "").lower()) else "basic"


def forget_login(attributes, config):
    """Clear a password of ours that no calendar signs in with any more."""
    if not any(e["source"] == "caldav" and not store.online(e) and keyring_attributes(e["url"], e["user"]) == attributes for e in config["calendars"]):
        subprocess.run(["secret-tool", "clear", *attributes], timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def add_server(url, user, password, account=None, where=""):
    """where: the online account the password belongs to; without it, it is ours to keep."""
    try:
        server = Server(url, user, password, find_auth(url, user, password))
        auth = "digest" if isinstance(server.login, requests.auth.HTTPDigestAuth) else "basic"
        status = server.ask(url, "<d:current-user-principal/>")[0]
        principal = server.principal(url) or server.principal(urljoin(url, "/.well-known/caldav")) or server.principal(urljoin(url, "/"))
        home = server.link(principal, "{urn:ietf:params:xml:ns:caldav}calendar-home-set", "<c:calendar-home-set/>")[0] if principal else None
        found = server.calendars(home or url)
        if not found:
            # A refusal only counts once every way in was tried.
            again = server.ask(urljoin(url, "/.well-known/caldav"), "<d:current-user-principal/>")[0]
            raise Unusable("password" if 401 in (status, again) else "no-calendar")
        address, invites = server.identity(found[0][0], user)
    except requests.RequestException:
        raise Unusable("no-answer") from None
    config, added, freed = load_config(), [], []
    for place, name, color, writable in found:
        # One calendar is shown once, whichever way it was added before.
        old = next((e for e in config["calendars"] if "url" in e and same_calendar(e["url"]) == same_calendar(place)
                    and (online_key(e) == (where, user) or not store.online(e) and (where or e.get("user") == user) or not where and e.get("user") == user)), None)
        if old is None and elsewhere(config, place, (where, user)):
            continue
        if old and store.online(old) and not where:
            added.append(old)
            continue
        entry = old or {"id": "own-" + uuid.uuid4().hex, "name": name or urlsplit(place).hostname, "enabled": True,
                        "color": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else COLORS[(len(config["calendars"])) % len(COLORS)],
                        "source": "caldav", "account": account or urlsplit(url).hostname, "url": place, "user": user}
        if where and not store.online(entry):
            if old:
                freed.append(keyring_attributes(old["url"], old["user"]))
                own_name = config.get("accountNames", {}).pop(store.account_key(old), None)
            entry |= {"online": where, "user": user, "account": account}
            entry.pop("offline", None)
            if old and own_name:
                config["accountNames"][store.account_key(entry)] = own_name
        elif not where:
            keyring_store(place, user, password)
        entry |= {"auth": auth, "writable": writable and not entry.get("readOnly"), "status": "ok", "address": address, "invites": invites}
        entry.setdefault("sendChanges", True)
        if old is None:
            config["calendars"].append(entry)
        added.append(entry)
    save_config(config)
    for attributes in freed:
        forget_login(attributes, config)
    return added


def change_entry(cal_id, change):
    config = load_config()
    entry = next((e for e in config["calendars"] if e["id"] == cal_id), None)
    if entry is None:
        raise ValueError("no such calendar")
    change(config, entry)
    save_config(config)
    return [entry]


def same_account(cal_id, config=None):
    """Every calendar of the account this one is in."""
    entries = (config or load_config())["calendars"]
    key = next((store.account_key(e) for e in entries if e["id"] == cal_id), None)
    if key is None:
        raise ValueError("no such calendar")
    return [e for e in entries if store.account_key(e) == key]


def tidy_name(value):
    return " ".join("".join(c if c.isprintable() else " " for c in value).split())[:200]


def rename(cal_id, name):
    """Here only; an import from Thunderbird leaves it alone from now on."""
    if not tidy_name(name):
        raise Unusable("no-name")
    return change_entry(cal_id, lambda config, entry: entry.update(name=tidy_name(name), ownName=True))


def recolor(cal_id, color):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("not a color")
    return change_entry(cal_id, lambda config, entry: entry.update(color=color, ownColor=True))


def rename_account(cal_id, name):
    def change(config, entry):
        names = config.setdefault("accountNames", {})
        names.pop(store.account_key(entry), None)
        if tidy_name(name):
            names[store.account_key(entry)] = tidy_name(name)

    return change_entry(cal_id, change)


def remove_account(cal_id):
    entries = same_account(cal_id)
    for entry in entries:  # all of them, before the first one goes
        send_first(entry["id"])
    for entry in entries:
        remove(entry["id"])
    config = load_config()
    if config.get("accountNames", {}).pop(store.account_key(entries[0]), None):
        save_config(config)
    return []


def find_calendars(cal_id):
    """What the account has on its server by now; returns only what is new here."""
    entry = next(e for e in same_account(cal_id) if e["id"] == cal_id)
    before = {e["id"] for e in load_config()["calendars"]}
    if store.online(entry):
        found = take_online(online_key(entry))
    elif entry["source"] == "caldav":
        password = keyring_lookup(entry["url"], entry["user"])
        if password is None:
            raise Unusable("password")
        found = add_server(entry["url"], entry["user"], password, entry["account"])
    else:
        raise ValueError("no server to ask")
    return [e for e in found if e["id"] not in before]


def sign_in_again(cal_id):
    """For an online account whose sign-in ended or whose password changed."""
    entry = next(e for e in same_account(cal_id) if e["id"] == cal_id)
    key = online_key(entry)

    def works():
        """(whether it signs in, the password that was tried)"""
        account = online.signed_in().get(key)
        if account is None or account["expired"]:
            return False, None
        password = online.secret(*key)
        return key[0] in online.TOKENS or test_login(entry["url"], entry["user"], password)[0] == "ok", password

    good, tried = works()

    def ready():
        # Only a password not tried yet is worth asking the server about; it could lock us out.
        nonlocal good, tried
        account = online.signed_in().get(key)
        if account is None or account["expired"] or (key[0] not in online.TOKENS and online.secret(*key) == tried):
            return False
        good, tried = works()
        return good

    if not good:
        online.wait_in_window(ready)
    return change_entry(cal_id, lambda config, entry: entry.update(status="ok"))


def make_default(cal_id):
    return change_entry(cal_id, lambda config, entry: config.update(default=cal_id))


def choose_source(cal_id, offline):
    if store.own(cal_id):
        raise ValueError("not from Thunderbird")
    if offline:
        send_first(cal_id)
    return change_entry(cal_id, lambda config, entry: entry.update(offline=offline))


def remove(cal_id):
    """Forget a calendar here. Its server and Thunderbird are left alone."""
    send_first(cal_id)
    config = load_config()
    entry = next((e for e in config["calendars"] if e["id"] == cal_id), None)
    if entry is None:
        raise ValueError("no such calendar")
    config["calendars"].remove(entry)
    save_config(config)
    folder = store.calendar_folder(cal_id)
    if entry["source"] in ("caldav", "ics", "graph") and folder.is_dir() and folder.parent == store.DATA:
        shutil.rmtree(folder)
    name = "cal_" + re.sub(r"[^a-zA-Z0-9]", "", cal_id)
    for old in (store.STATE / "vdirsyncer").glob(name + "*"):
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    state = store.load_state()
    if state.pop(cal_id, None) is not None:
        store.write_json(store.STATE / "sync.json", state)
    if entry["source"] == "ics":
        subprocess.run(["secret-tool", "clear", *link_attributes(cal_id)], timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif entry["source"] == "caldav" and not store.online(entry):  # the others belong to Online Accounts
        forget_login(keyring_attributes(entry["url"], entry["user"]), config)
    if entry["source"] == "graph":
        graph.notes_file(cal_id).unlink(missing_ok=True)
    if store.online(entry) and not any(online_key(e) == online_key(entry) for e in config["calendars"]):
        leave_out(online_key(entry))
    return []


def import_calendars(primary_password=""):
    profile = events.profile_dir()
    entries = [describe(cal_id, prefs) for cal_id, prefs in registry(profile).items()]
    config = load_config()
    known = {entry["id"]: entry for entry in config["calendars"]}
    # Signed in to elsewhere since: Thunderbird only has the name and color to say.
    elsewhere = {cal_id for cal_id, entry in known.items() if store.online(entry)}
    remote = [entry for entry in entries if entry["source"] == "caldav" and entry["id"] not in elsewhere]
    wanted = {(origin(entry["url"]), entry["user"]) for entry in remote}
    passwords = read_passwords(profile, wanted, primary_password) if wanted else {}
    for entry in remote:
        password = passwords.get((origin(entry["url"]), entry["user"]))
        if password is not None:
            try_password(entry, password)
        if entry["status"] == "password":
            # One entered by hand earlier may be newer than Thunderbird's.
            stored = keyring_lookup(entry["url"], entry["user"])
            if stored is not None and stored != password:
                try_password(entry, stored, store=False)

    config = load_config()
    known = {entry["id"]: entry for entry in config["calendars"]}
    uris = {cal_id: same_calendar(str(prefs.get("uri", ""))) for cal_id, prefs in registry(profile).items()}
    here = {(same_calendar(e["url"]), e["user"]) for e in config["calendars"] if store.own(e["id"]) and "url" in e}
    online_here = {same_calendar(e["url"]) for e in config["calendars"] if store.online(e)}
    for entry in entries:
        # A name or color given here stays.
        for own, kept in (("ownName", "name"), ("ownColor", "color")):
            if known.get(entry["id"], {}).get(own):
                entry |= {own: True, kept: known[entry["id"]][kept]}
        if entry["id"] not in known and ((uris[entry["id"]], entry.get("user")) in here or uris[entry["id"]] in online_here):
            continue  # added by hand before; a second one would show everything twice
        if entry["id"] in elsewhere:
            known[entry["id"]] |= {"name": entry["name"], "color": entry["color"]}
            continue
        # A new calendar starts switched on; a choice made here stays.
        entry["enabled"] = known.get(entry["id"], {}).get("enabled", True)
        old = known.get(entry["id"], {})
        if entry["source"] == "caldav":
            entry["sendChanges"] = old.get("sendChanges", True)
            for kept in ("offline", "address", "invites", "auth", "writable"):
                if kept in old and (kept not in entry or entry["status"] != "ok"):
                    entry[kept] = old[kept]
        known[entry["id"]] = entry
    config["calendars"] = list(known.values())
    save_config(config)
    return config["calendars"]


def test_calendars():
    config = load_config()
    for entry in config["calendars"]:
        if store.online(entry):
            try:
                password = online.secret(*online_key(entry))
                entry["status"] = "ok" if store.online(entry) in online.TOKENS else test_login(entry["url"], entry["user"], password)[0]
            except online.SignInError as reason:
                entry["status"] = "network" if str(reason) == "no-answer" else "password"
        elif entry["source"] == "caldav":
            password = keyring_lookup(entry["url"], entry["user"])
            if password is None:
                entry["status"] = "password"
            else:
                try_password(entry, password, store=False)
    save_config(config)
    return config["calendars"]


def set_password(cal_id, password):
    """A new password for the whole account. One that is turned down changes nothing."""
    config = load_config()
    entries = [e for e in same_account(cal_id, config) if e["source"] == "caldav" and not store.online(e)]
    if not entries or not password:
        raise ValueError("no such calendar or an empty password")
    tried = [dict(entry) for entry in entries]
    for entry in tried:
        try_password(entry, password, store=False)
    found = [entry["status"] for entry in tried]
    if "ok" not in found:
        raise Unusable("password" if "password" in found else "no-answer" if "network" in found else "no-calendar")
    for entry, new in zip(entries, tried):
        if new["status"] == "ok":
            keyring_store(entry["url"], entry["user"], password)
        entry.update(new)
    save_config(config)
    return entries


class Unsent(Exception):
    pass


def send_first(cal_id):
    """Nothing that was changed here may be lost on the way out."""
    if store.load_state().get(cal_id, {}).get("pending"):
        command = [sys.executable, "-B", str(Path(__file__).with_name("sync.py")), "--only", cal_id]
        until = time.monotonic() + 120
        while True:
            done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=600)
            try:
                skipped = json.loads(done.stdout)["skipped"]
            except (ValueError, KeyError, TypeError):
                break
            # Skipped while the calendar still waits: another sync is under way, which may have passed it.
            if not skipped or time.monotonic() > until or not store.load_state().get(cal_id, {}).get("pending"):
                break
            time.sleep(0.5)
        if store.load_state().get(cal_id, {}).get("pending"):
            raise Unsent


def switch(cal_id, enabled):
    if not enabled:
        send_first(cal_id)
    return change_entry(cal_id, lambda config, entry: entry.update(enabled=enabled))


def main(argv):
    def secret():
        return sys.stdin.readline().rstrip("\n")

    try:
        if argv[1:] == ["import"]:
            result = import_calendars()
        elif argv[1:] == ["import", "--primary-password"]:
            result = import_calendars(secret())
        elif argv[1:] == ["test"]:
            result = test_calendars()
        elif len(argv) == 3 and argv[1] == "set-password":
            result = set_password(argv[2], secret())
        elif len(argv) == 3 and argv[1] in ("enable", "disable"):
            result = switch(argv[2], argv[1] == "enable")
        elif argv[1:] == ["add"]:
            result = add_link(tidy_url(str(json.loads(secret())["url"])))
        elif argv[1:] == ["online"]:
            result = add_online()
        elif argv[1:] == ["pick-up"]:
            result = pick_up()
        elif argv[1:] in (["leave-out"], ["add-back"]):
            fields = json.loads(secret())
            result = (add_back if argv[1] == "add-back" else leave_out)((str(fields["service"]), str(fields["user"])))
        elif len(argv) == 3 and argv[1] == "sign-in":
            result = sign_in_again(argv[2])
        elif len(argv) == 3 and argv[1] == "find":
            result = find_calendars(argv[2])
        elif len(argv) == 3 and argv[1] == "rename":
            result = rename(argv[2], secret())
        elif len(argv) == 3 and argv[1] == "rename-account":
            result = rename_account(argv[2], secret())
        elif len(argv) == 3 and argv[1] == "remove-account":
            result = remove_account(argv[2])
        elif len(argv) == 4 and argv[1] == "color":
            result = recolor(argv[2], argv[3])
        elif len(argv) == 3 and argv[1] == "default":
            result = make_default(argv[2])
        elif len(argv) == 3 and argv[1] in ("server", "offline"):
            result = choose_source(argv[2], argv[1] == "offline")
        elif len(argv) == 3 and argv[1] == "remove":
            result = remove(argv[2])
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except PrimaryPasswordNeeded:
        print(json.dumps({"error": "primary-password", "calendars": []}))
        return 1
    except (Unusable, online.SignInError) as reason:
        print(json.dumps({"error": str(reason), "calendars": []}))
        return 1
    except events.NoThunderbird:
        print(json.dumps({"error": "no-thunderbird", "calendars": []}))
        return 1
    except Unsent:
        print(json.dumps({"error": "unsent", "calendars": []}))
        return 1
    except (OSError, ValueError, KeyError, NssError, configparser.Error, subprocess.SubprocessError) as error:
        # The kind only: messages can quote what was being read.
        print(f"accounts.py: {type(error).__name__}", file=sys.stderr)
        print(json.dumps({"error": "failed", "calendars": []}))
        return 1
    shown = ("id", "name", "color", "account", "source", "status", "writable", "enabled")
    print(json.dumps({"error": "", "calendars": [{k: e.get(k) for k in shown} for e in result]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
