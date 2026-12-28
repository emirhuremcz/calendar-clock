#!/usr/bin/env python3
"""Bring the local copy of the CalDAV calendars up to date with vdirsyncer.

    sync.py                  every calendar that is switched on
    sync.py --if-older 300   the same, unless the last try was under 300 s ago
    sync.py --only CALENDAR  just that one

Changes are sent only for a calendar with "sendChanges" in calendars.json. Any
other server is marked read_only: nothing is ever sent to it, and a change made
to its local copy is reverted. When an event changed on both sides since the
last sync, the server's version stays and a notification says so.
"""

import fcntl
import json
import os
import re
import subprocess
import sys
import time

import graph
import ics
import online
import store
import system
import words
from accounts import fetch_link, keyring_attributes, keyring_lookup, link_lookup

LIMIT = 300  # seconds for one calendar


def pair_name(cal_id):
    return "cal_" + re.sub(r"[^a-zA-Z0-9]", "", cal_id)


def config_text(entries):
    """vdirsyncer's settings. It asks the keyring for the passwords itself."""
    def section(title, values):
        return f"[{title}]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in values.items())

    parts = [section("general", {"status_path": str(store.STATE / "vdirsyncer")})]
    for entry in entries:
        name = pair_name(entry["id"])
        parts.append(section(f"pair {name}", {
            "a": f"{name}_local", "b": f"{name}_remote", "collections": None, "conflict_resolution": "b wins",
        }))
        parts.append(section(f"storage {name}_local", {
            "type": "filesystem", "path": str(store.calendar_folder(entry["id"])), "fileext": ".ics",
        }))
        parts.append(section(f"storage {name}_remote", {
            "type": "caldav", "url": entry["url"], "username": entry["user"],
            "password.fetch": ["command", "printenv", "CALENDAR_CLOCK_TOKEN"] if store.online(entry)
            else ["command", "secret-tool", "lookup", *keyring_attributes(entry["url"], entry["user"])],
            "auth": "bearer" if entry.get("auth") == "google" else entry.get("auth", "basic"), "item_types": ["VEVENT"], "read_only": entry.get("sendChanges") is not True,
        }))
    return "\n".join(parts)


def vdirsyncer(*arguments, token=None):
    program = ["vdirsyncer"] if token is None else [sys.executable, "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)), "vdir.py")]
    command = [*program, "-v", "ERROR", "-c", str(store.STATE / "vdirsyncer.conf"), *arguments]
    try:
        answer = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=LIMIT,
                                env=None if token is None else os.environ | {"CALENDAR_CLOCK_TOKEN": token})
    except subprocess.TimeoutExpired:
        return "network"
    return "ok" if answer.returncode == 0 else kind_of(answer.stdout.decode("utf-8", "replace"))


def kind_of(output):
    """What went wrong, in one word. The output itself can name events."""
    if re.search(r"vdirsyncer discover", output):
        return "discover"
    if re.search(r"\b401\b|Unauthorized", output):
        return "password"
    if re.search(r"Cannot connect|ClientConnect|ServerDisconnected|Timeout|timed out|resolution|resolve", output, re.I):
        return "network"
    return "server"


def sync_link(entry):
    """An ICS link: the whole calendar in one file, replaced once it is read."""
    link = link_lookup(entry["id"])
    if link is None:
        return "server"
    status, text = fetch_link(link)
    if status == "ok":
        folder = store.calendar_folder(entry["id"])
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        fresh = folder / ".new.tmp"
        fresh.write_bytes(text)
        fresh.replace(folder / "calendar.ics")
    return status


# One sign-in serves every calendar of that account during a run.
SECRETS = {}


def online_secret(key):
    """(password or token, status)"""
    if key not in SECRETS:
        try:
            SECRETS[key] = online.secret(*key), "ok"
        except online.SignInError as reason:
            SECRETS[key] = None, "network" if str(reason) == "no-answer" else "password"
    return SECRETS[key]


def sync_calendar(entry, emptied=False, dropped=None):
    """The status. dropped: a set for the uids of changes the server had something newer for."""
    if entry["source"] == "ics":
        return sync_link(entry)
    token = None
    if store.online(entry):
        token, status = online_secret((store.online(entry), entry["user"]))
        if token is None:
            return status
        if entry["source"] == "graph":
            return graph.sync(entry, token, emptied, dropped)
    elif keyring_lookup(entry["url"], entry["user"]) is None:
        return "password"
    name = pair_name(entry["id"])
    store.calendar_folder(entry["id"]).mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (store.STATE / "vdirsyncer" / f"{name}.collections").exists():
        status = vdirsyncer("discover", "--no-list", name, token=token)
        if status != "ok":
            return status
    # Only when the last event was deleted here on purpose; otherwise an empty
    # side means something is wrong, and vdirsyncer is right to stop.
    command = ["sync", "--force-delete", name] if emptied else ["sync", name]
    status = vdirsyncer(*command, token=token)
    if status == "discover":
        # Its settings changed, such as when sending was switched on.
        status = vdirsyncer("discover", "--no-list", name, token=token)
        if status == "ok":
            status = vdirsyncer(*command, token=token)
    return "server" if status == "discover" else status


def replaced(folder, before, changed):
    """The changed uids whose file is another one now. What the server took stays as it was sent; where
    it had something newer, that came instead, also in the place of what was deleted here."""
    now = graph.read_folder(folder)
    return {uid for uid in changed if uid in now and now[uid][1] != before.get(uid, (None, None))[1]}


def announce(entry, uids):
    """Nobody may think that a change was kept when it was not."""
    if not uids:
        return
    now = graph.read_folder(store.calendar_folder(entry["id"]))
    for uid in sorted(uids)[:3]:
        lines = (ics.main_event(now[uid][1]) or ([], []))[0] if uid in now else []
        title = next((ics.unescape(p[2]) for p in map(ics.split_line, lines) if p and p[0] == "SUMMARY"), "")
        try:
            system.notify(" ".join(title.split())[:120] or str(entry.get("name", "")), words.t("notify.dropped"), stays=True)
        except (OSError, subprocess.SubprocessError):
            pass


def sync_one(entry):
    """Sync one calendar and write down how it went."""
    dropped, folder = set(), store.calendar_folder(entry["id"])
    with store.changing():
        result = store.load_state().get(entry["id"], {})
        emptied = result.get("emptied") is True and not any(folder.glob("*.ics"))
        changed = result.get("changed", []) if entry["source"] == "caldav" else []
        before = graph.read_folder(folder) if changed else {}
        status = sync_calendar(entry, emptied, dropped)
        if status == "ok" and changed:
            dropped |= replaced(folder, before, changed)
        if status == "ok" and result.get("pending") and entry["source"] == "caldav":
            # Google rewrites what it was sent. Until that version is here too, the
            # next change would count as one made on both sides, and be lost.
            status = sync_calendar(entry)
        result |= {"status": status, "lastTry": int(time.time())}
        if status == "ok":
            result["lastSync"] = result["lastTry"]
            for done in ("emptied", "pending", "changed"):
                result.pop(done, None)
        if dropped:
            result["dropped"] = [*result.get("dropped", []), *sorted(dropped)][-50:]
            result["changed"] = [uid for uid in result.get("changed", []) if uid not in dropped]
        store.write_json(store.STATE / "sync.json", store.load_state() | {entry["id"]: result})
    announce(entry, dropped)


def main(argv):
    only = None
    if len(argv) == 3 and argv[1] == "--if-older" and argv[2].isdigit():
        minimum = int(argv[2])
    elif len(argv) == 3 and argv[1] == "--only":
        minimum, only = 0, argv[2]
    elif len(argv) == 1:
        minimum = 0
    else:
        print(__doc__, file=sys.stderr)
        return 2
    store.STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(store.STATE / "sync.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"skipped": True, "calendars": store.load_state()}))
            return 0
        state, now = store.load_state(), time.time()
        entries = [e for e in store.load_config()["calendars"] if store.on_server(e) and e.get("enabled", True)]
        # A clock set back must not hold syncing up, hence the abs().
        due = [e for e in entries if abs(now - state.get(e["id"], {}).get("lastTry", 0)) >= minimum and only in (None, e["id"])]
        if due:
            (store.STATE / "vdirsyncer.conf").write_text(config_text([e for e in entries if e["source"] == "caldav"]), encoding="utf-8")
        for number, entry in enumerate(due):
            if number:
                time.sleep(0.12)  # a change waiting in edit.py gets its turn
            sync_one(entry)
        state = store.load_state()
    print(json.dumps({"skipped": not due, "calendars": state}))
    return 0 if all(state.get(e["id"], {}).get("status") == "ok" for e in due) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
