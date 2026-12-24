#!/usr/bin/env python3
"""Names and mail addresses for the Guests field.

    contacts.py              what is kept here, as {"people": [{"name", "email"}], "books": [...]};
                             those from the default address book come first
    contacts.py refresh      ask the servers when the last time is a day ago, or when
                             an account was switched on or off since

    contacts.py default      read the id of the book that is to be the default from stdin

They come from every account in GNOME Online Accounts that shares its Contacts.
Servers are only asked, never written to. Only the name and the addresses are
kept, readable by their owner alone; an account that is switched off is dropped.
"""

import fcntl
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from urllib.parse import urljoin

import requests

import accounts
import graph
import ics
import online
import store

DAY = 86400
MOST = 10_000  # people from one account
MAX_ANSWER = 30_000_000
CARD = "{urn:ietf:params:xml:ns:carddav}"
MAIL = re.compile(r"[^\s@<>,;:\"\\()]+@[^\s@<>,;:\"\\()]+\.[^\s@<>,;:\"\\().]+")
ASK = ('<?xml version="1.0" encoding="utf-8"?><c:addressbook-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav"><d:prop><c:address-data>'
       '<c:prop name="VERSION"/><c:prop name="FN"/><c:prop name="N"/><c:prop name="EMAIL"/></c:address-data></d:prop>'
       '<c:filter><c:prop-filter name="EMAIL"/></c:filter></c:addressbook-query>').encode()
# For servers that know nothing but whole cards; the rest of each is thrown away here.
ASK_PLAIN = ('<?xml version="1.0" encoding="utf-8"?><c:addressbook-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav"><d:prop><c:address-data/></d:prop>'
             '<c:filter/></c:addressbook-query>').encode()


class Trouble(Exception):
    pass


def person(name, email):
    name = " ".join("".join(c if c.isprintable() else " " for c in str(name or "")).split())[:200]
    email = str(email or "").strip()
    return {"name": name if name.lower() != email.lower() else "", "email": email} if MAIL.fullmatch(email) and len(email) < 255 else None


def cards(text):
    """The people in vCards; one with two addresses is there twice."""
    name, mails, found = "", [], []
    for line in ics.unfold(text):
        parts = ics.split_line(line)
        if not parts:
            continue
        key, value = parts[0].rpartition(".")[2], ics.unescape(parts[2]).strip()  # item1.EMAIL
        if key == "BEGIN":
            name, mails = "", []
        elif key == "FN":
            name = value
        elif key == "N" and not name:
            family, given = (parts[2].split(";") + ["", ""])[:2]
            name = ics.unescape(f"{given} {family}").strip()
        elif key == "EMAIL":
            mails.append(re.sub(r"(?i)^mailto:", "", value))
        elif key == "END":
            found += filter(None, (person(name, mail) for mail in mails))
    return found


def from_carddav(account, secret):
    url = accounts.tidy_url(account["url"])
    auth = "google" if account["kind"] == "google" else accounts.find_auth(url, account["user"], secret)
    server = accounts.Server(url, account["user"], secret, auth)
    status = server.ask(url, "<d:current-user-principal/>")[0]
    principal = server.principal(url) or server.principal(urljoin(url, "/.well-known/carddav")) or server.principal(urljoin(url, "/"))
    home = server.link(principal, CARD + "addressbook-home-set", '<b:addressbook-home-set xmlns:b="urn:ietf:params:xml:ns:carddav"/>')[0] if principal else None
    if status == 401 and not principal:
        raise Trouble("password")
    _, _, listed, _ = server.ask(home or url, "<d:resourcetype/>", "1")
    books = [place for place, element in listed.items() if element.find(f".//{{DAV:}}resourcetype/{CARD}addressbook") is not None and accounts.same_site(url, place)]
    if not books:
        raise Trouble("no address book")
    people = []
    for book in books:
        for question in (ASK, ASK_PLAIN):
            with server.session.request("REPORT", book, data=question, auth=server.login, timeout=60, allow_redirects=False, stream=True,
                                        headers={"Depth": "1", "Content-Type": "application/xml; charset=utf-8"}) as answer:
                status, body = answer.status_code, answer.raw.read(MAX_ANSWER + 1, decode_content=True)
            if status == 207 or status == 401:
                break
        if status == 404 and len(server.ask(book, "<d:getetag/>", "1")[2]) == 1:
            continue  # Seznam's answer for an address book with nothing in it
        if status != 207 or len(body) > MAX_ANSWER:
            raise Trouble(f"answer {status}")
        for data in ET.fromstring(body).iter(CARD + "address-data"):
            people += cards(data.text or "")
    return people


def from_graph(token):
    with graph.open_session(token) as session:
        return [p for contact in graph.pages(session, graph.ME + "/contacts", {"$select": "displayName,emailAddresses", "$top": "250"})
                for mail in contact.get("emailAddresses") or [] if (p := person(contact.get("displayName"), mail.get("address")))]


def ask(key, account):
    secret = online.secret(*key, feature="Contacts")
    return (from_graph(secret) if account["kind"] == "microsoft" else from_carddav(account, secret))[:MOST]


def name_of(key):
    return " ".join(key)


def file():
    return store.STATE / "contacts.json"


def load():
    return {"accounts": {}, "tried": 0} | store.read_json(file(), {})


def books(kept):
    """The accounts with an address book, named as in the calendars list."""
    config = store.load_config()
    named = {name_of(accounts.online_key(e)): config.get("accountNames", {}).get(store.account_key(e)) for e in config["calendars"] if store.online(e)}
    chosen = config.get("addressBook")
    if chosen not in kept["accounts"]:
        chosen = next((key for key, people in kept["accounts"].items() if people), next(iter(kept["accounts"]), ""))
    result = []
    for key, people in kept["accounts"].items():
        where, _, user = key.rpartition(" ")
        result.append({"id": key, "name": named.get(key) or (user if where in online.TOKENS else where.partition(" ")[2]), "count": len(people or []), "isDefault": key == chosen})
    return result


def make_default(key):
    if key not in load()["accounts"]:
        raise ValueError("no such address book")
    config = store.load_config()
    config["addressBook"] = key
    store.save_config(config)


def everyone(kept):
    """Each address once, with a name if any account has one. The default book's first."""
    found = {}
    first = {p["email"].lower() for b in books(kept) if b["isDefault"] for p in kept["accounts"][b["id"]] or []}
    for people in kept["accounts"].values():
        for p in people or []:
            old = found.setdefault(p["email"].lower(), p)
            if p["name"] and not old["name"]:
                found[p["email"].lower()] = p
    return sorted(found.values(), key=lambda p: (p["email"].lower() not in first, (p["name"] or p["email"]).casefold()))


def refresh():
    store.STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(store.STATE / "contacts.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        kept = load()
        try:
            there = online.signed_in("Contacts")
        except online.SignInError:
            return kept
        wanted = {name_of(key) for key in there}
        if wanted == kept["accounts"].keys() and abs(time.time() - kept["tried"]) < DAY:
            return kept
        fresh, wait = {}, DAY
        for key, account in there.items():
            old = kept["accounts"].get(name_of(key))
            try:
                fresh[name_of(key)] = ask(key, account)
            except (Trouble, graph.Trouble, accounts.Unusable, online.SignInError, requests.RequestException, OSError, ET.ParseError, ValueError, KeyError, TypeError, AttributeError) as reason:
                # The kind only. What was known stays; None marks one that never answered.
                print(f"contacts.py: {account['kind']}: {type(reason).__name__}", file=sys.stderr)
                fresh[name_of(key)], wait = old, 3600
        kept = {"accounts": fresh, "tried": int(time.time()) - DAY + wait}
        store.write_json(file(), kept)
        return kept


def main(argv):
    if argv[1:] not in ([], ["refresh"], ["default"]):
        print(__doc__, file=sys.stderr)
        return 2
    if argv[1:] == ["default"]:
        make_default(sys.stdin.readline().rstrip("\n"))
    kept = refresh() if argv[1:] == ["refresh"] else load()
    print(json.dumps({"error": "", "people": everyone(kept), "books": books(kept)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
