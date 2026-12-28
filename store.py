"""Where the clock's calendar keeps its things. None of it holds a password.

    ~/.config/calendar-clock/calendars.json     the calendars and their switches
    ~/.local/share/calendar-clock/<id>/         one .ics file for each event
    ~/.local/state/calendar-clock/              what vdirsyncer and sync.py remember
"""

import contextlib
import fcntl
import json
import os
import tempfile
import time
from pathlib import Path


def base(variable, fallback):
    return Path(os.environ.get(variable) or Path.home() / fallback) / "calendar-clock"


CONFIG = base("XDG_CONFIG_HOME", ".config") / "calendars.json"
DATA = base("XDG_DATA_HOME", ".local/share")
STATE = base("XDG_STATE_HOME", ".local/state")


def write_json(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # mkstemp makes the file readable by its owner only.
    handle, name = tempfile.mkstemp(prefix=".new-", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as target:
            json.dump(value, target, ensure_ascii=False, indent=2)
            target.write("\n")
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise


def read_json(path, fallback):
    try:
        with open(path, encoding="utf-8") as source:
            return json.load(source)
    except FileNotFoundError:
        return fallback


def load_config():
    config = read_json(CONFIG, {"version": 1, "calendars": []})
    if not isinstance(config, dict) or not isinstance(config.get("calendars"), list) or not all(isinstance(e, dict) for e in config["calendars"]):
        raise ValueError("calendars.json holds something else")
    return config


def save_config(config):
    write_json(CONFIG, config)


def own(cal_id):
    """Added here by hand, so Thunderbird knows nothing about it."""
    return cal_id.startswith("own-")


def on_server(entry):
    """Synced by us, rather than read from Thunderbird's copy."""
    return entry["source"] in ("caldav", "ics", "graph") and not entry.get("offline")


def kind(entry):
    """google, microsoft, nextcloud, webdav, caldav, ics or thunderbird"""
    return online(entry).partition(" ")[0] or entry["source"]


def online(entry):
    """Which of GNOME's Online Accounts it signs in with, or nothing; see online.py."""
    return "google" if entry.get("auth") == "google" else entry.get("online", "")


def account_key(entry):
    """The same for all calendars of one login. Every ICS link stands alone."""
    if kind(entry) == "ics":
        return "ics " + entry["id"]
    return " ".join((kind(entry), entry["account"], entry.get("user", "")))


def calendar_folder(cal_id):
    return DATA / cal_id


def load_state():
    """{calendar id: {"lastSync": epoch seconds, "status": "ok"}}"""
    state = read_json(STATE / "sync.json", {})
    return state if isinstance(state, dict) else {}


@contextlib.contextmanager
def changing(patience=None):
    """Held while events or sync.json change: by edit.py for one change, by sync.py for one
    calendar at a time, so a change does not wait for all of them. TimeoutError after patience seconds."""
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(STATE / "change.lock", "w") as lock:
        until = None if patience is None else time.monotonic() + patience
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | (0 if until is None else fcntl.LOCK_NB))
                break
            except BlockingIOError:
                if time.monotonic() > until:
                    raise TimeoutError from None
                time.sleep(0.05)
        yield


def synced(cal_id):
    """Whether the local copy has ever been completed."""
    return bool(load_state().get(cal_id, {}).get("lastSync")) and calendar_folder(cal_id).is_dir()


def load_online():
    """Accounts from Online Accounts that are not here: refused by their server, or
    removed here on purpose. {"refused": [{"service", "user", "status"}], "leftOut": [...]}"""
    notes = read_json(STATE / "online.json", {})
    return {"refused": [], "leftOut": []} | (notes if isinstance(notes, dict) else {})


def save_online(notes):
    write_json(STATE / "online.json", notes)
