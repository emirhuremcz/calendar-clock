#!/usr/bin/env python3
"""Print calendar events between two dates as JSON, for the clock's calendar.

    events.py 2026-12-01 2027-01-11        both dates are included
    events.py show CALENDAR UID            one event, for the form

CalDAV calendars come from the local copy that sync.py keeps. Everything else,
and a CalDAV calendar that has not been synced yet, comes from Thunderbird's
offline copy. Thunderbird's files are only ever copied and the copy is read;
nothing is written back to the profile.
"""

import configparser
import contextlib
import json
import os
import re
import shutil
import signal
import sqlite3
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

from dateutil.rrule import rruleset, rrulestr

import ics
import online
import store

THUNDERBIRD = Path(os.environ.get("CALENDAR_CLOCK_THUNDERBIRD", Path.home() / ".thunderbird"))
UTC = timezone.utc
EPOCH = datetime(1970, 1, 1)
ALL_DAY = 8  # CAL_ITEM_FLAG.EVENT_ALLDAY
MAX_TEXT = 2000
MAX_OCCURRENCES = 5000


def log(message):
    print(f"events.py: {message}", file=sys.stderr)


def local_zone():
    try:
        return ZoneInfo(os.readlink("/etc/localtime").split("/zoneinfo/", 1)[1])
    except (OSError, IndexError, KeyError, ValueError):
        return datetime.now().astimezone().tzinfo


LOCAL = local_zone()


def zone(name):
    """The zone of a stored time. Floating times follow this computer."""
    if not name or name == "floating":
        return LOCAL
    if name == "UTC":
        return UTC
    if name in ics.OWN_ZONES:
        return ics.OWN_ZONES[name]
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        log("unknown time zone, using the local one")
        return LOCAL


# ---- Thunderbird


class NoThunderbird(FileNotFoundError):
    pass


def profile_dir():
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(THUNDERBIRD / "profiles.ini", encoding="utf-8")
    choices = [ini[s]["Default"] for s in ini.sections() if s.startswith("Install") and "Default" in ini[s]]
    choices += [
        ini[s]["Path"]
        for s in ini.sections()
        if s.startswith("Profile") and ini[s].get("Default") == "1" and "Path" in ini[s]
    ]
    for choice in choices:
        path = THUNDERBIRD / choice
        if (path / "calendar-data").is_dir():
            return path
    raise NoThunderbird("no Thunderbird profile with calendars")


def copy_database(source, folder):
    target = Path(folder) / source.name
    for suffix in ("", "-wal"):
        try:
            shutil.copyfile(str(source) + suffix, str(target) + suffix)
        except FileNotFoundError:
            if not suffix:
                raise
            Path(str(target) + suffix).unlink(missing_ok=True)
    return target


def load_items(source):
    """Rows of one database as dicts, read from a private copy.

    Thunderbird may write while the files are being copied, which can leave a
    torn copy, so a copy that does not read cleanly is taken again.
    """
    for attempt in range(3):
        try:
            with tempfile.TemporaryDirectory(prefix="calendar-clock-", dir=os.environ.get("XDG_RUNTIME_DIR")) as folder:
                db = sqlite3.connect(copy_database(source, folder))
                try:
                    db.row_factory = sqlite3.Row
                    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise sqlite3.DatabaseError("torn copy")
                    return read_rows(db)
                finally:
                    db.close()
        except sqlite3.DatabaseError:
            if attempt == 2:
                raise
            time.sleep(0.3)


def read_rows(db):
    rules = {}
    for row in db.execute("SELECT cal_id, item_id, icalString FROM cal_recurrence"):
        rules.setdefault((row["cal_id"], row["item_id"]), []).append(row["icalString"])
    properties = {}
    wanted = "SELECT * FROM cal_properties WHERE key IN ('LOCATION', 'DESCRIPTION', 'URL', 'TRANSP')"
    for row in db.execute(wanted):
        value = row["value"]
        if isinstance(value, bytes):
            value = value.decode("utf-8", "replace")
        properties.setdefault((row["cal_id"], row["item_id"], row["recurrence_id"]), {})[row["key"]] = value
    alarms = {}
    for row in db.execute("SELECT cal_id, item_id, recurrence_id, icalString FROM cal_alarms"):
        alarms.setdefault((row["cal_id"], row["item_id"], row["recurrence_id"]), []).append(ics.unfold(row["icalString"]))
    people = {}
    for row in db.execute("SELECT cal_id, item_id, recurrence_id, icalString FROM cal_attendees"):
        people.setdefault((row["cal_id"], row["item_id"], row["recurrence_id"]), []).extend(ics.unfold(row["icalString"]))
    items = []
    for row in db.execute("SELECT * FROM cal_events"):
        if row["event_start"] is None:
            continue
        extra = properties.get((row["cal_id"], row["id"], row["recurrence_id"]), {})
        length = ((row["event_end"] or row["event_start"]) - row["event_start"]) // 1_000_000
        organizer, guests = ics.people(people.get((row["cal_id"], row["id"], row["recurrence_id"]), []))
        blocks = alarms.get((row["cal_id"], row["id"], row["recurrence_id"]), [])
        items.append(
            {
                "alarms": [alarm for alarm in (ics.read_alarm(block, length) for block in blocks) if alarm],
                "busy": extra.get("TRANSP") != "TRANSPARENT",
                "private": row["privacy"] in ("PRIVATE", "CONFIDENTIAL"),
                "organizer": organizer,
                "guests": guests,
                "calendar": row["cal_id"],
                "uid": row["id"],
                "title": row["title"],
                "location": extra.get("LOCATION"),
                "description": extra.get("DESCRIPTION"),
                "url": extra.get("URL"),
                "status": row["ical_status"],
                "all_day": bool((row["flags"] or 0) & ALL_DAY),
                "start": row["event_start"],
                "end": row["event_end"] if row["event_end"] is not None else row["event_start"],
                "tz": row["event_start_tz"],
                "end_tz": row["event_end_tz"],
                "recurrence_id": row["recurrence_id"],
                "recurrence_tz": row["recurrence_id_tz"],
                "rules": rules.get((row["cal_id"], row["id"]), []),
            }
        )
    return items


# ---- Times and recurrence
#
# Thunderbird stores microseconds since the epoch. For a floating time (every
# all-day event is one) those are the wall clock digits written as if UTC.


def wall_time(stamp, tz_name):
    """The naive wall clock time in the event's own zone."""
    naive = EPOCH + timedelta(microseconds=stamp)
    if not tz_name or tz_name == "floating":
        return naive
    return naive.replace(tzinfo=UTC).astimezone(zone(tz_name)).replace(tzinfo=None)


def parse_ical_time(text, source_zone, event_zone, end_of_day=False):
    """An iCalendar date or time as naive wall clock time in event_zone."""
    if "T" not in text:
        day = datetime.strptime(text, "%Y%m%d")
        return day + timedelta(days=1, seconds=-1) if end_of_day else day
    value = datetime.strptime(text.rstrip("Z"), "%Y%m%dT%H%M%S")
    if text.endswith("Z"):
        source_zone = UTC
    if source_zone is None or source_zone == event_zone:
        return value
    return value.replace(tzinfo=source_zone).astimezone(event_zone).replace(tzinfo=None)


def recurrence_set(item, start):
    """The rules of one series, on the wall clock so that a 9:00 meeting stays
    at 9:00 across daylight saving."""
    event_zone = UTC if item["all_day"] else zone(item["tz"])
    result = rruleset()
    has_rule = False
    for text in item["rules"]:
        for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
            head, _, value = line.strip().partition(":")
            name, *params = head.split(";")
            name = name.upper()
            if name in ("RRULE", "EXRULE"):
                parts = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
                until = parts.pop("UNTIL", None)
                if parts.get("FREQ", "").upper() in ("SECONDLY", "MINUTELY"):
                    raise ValueError("no meeting repeats like that")
                body = ";".join(f"{k}={v}" for k, v in parts.items())
                if until:
                    if item["all_day"]:
                        until = until[:8]
                    limit = parse_ical_time(until, None, event_zone, end_of_day=True)
                    body += ";UNTIL=" + limit.strftime("%Y%m%dT%H%M%S")
                rule = rrulestr(body, dtstart=start)
                if name == "RRULE":
                    result.rrule(rule)
                    has_rule = True
                else:
                    result.exrule(rule)
            elif name in ("EXDATE", "RDATE"):
                named = next((p[5:].strip('"') for p in params if p.upper().startswith("TZID=")), None)
                for part in value.split(","):
                    part = part.split("/")[0]
                    if item["all_day"]:
                        part = part[:8]
                    moment = parse_ical_time(part, zone(named) if named else None, event_zone)
                    if name == "RDATE":
                        result.rdate(moment)
                    elif "T" in part or item["all_day"]:
                        result.exdate(moment)
                    else:
                        result.exdate(datetime.combine(moment.date(), start.time()))
    if not has_rule:
        result.rdate(start)
    return result


def to_local(naive, tz_name):
    return naive.replace(tzinfo=zone(tz_name)).astimezone(LOCAL).replace(tzinfo=None)


def occurrences(item, overridden, first, last):
    """(start, end) pairs touching first..last; local wall clock, naive."""
    start = wall_time(item["start"], item["tz"])
    length = max(timedelta(0), timedelta(microseconds=item["end"] - item["start"]))
    window_start = datetime.combine(first, datetime.min.time())
    window_end = datetime.combine(last + timedelta(days=1), datetime.min.time())
    if item["rules"] and item["recurrence_id"] is None:
        # A day of slack on both sides covers any difference between zones.
        slack = timedelta(days=1)
        starts = []
        for moment in recurrence_set(item, start).xafter(window_start - length - slack, inc=True):
            if moment > window_end + slack or len(starts) >= MAX_OCCURRENCES:
                break
            if moment not in overridden:
                starts.append(moment)
    else:
        starts = [start]
    for moment in starts:
        if item["all_day"]:
            begin, end = moment, moment + max(length, timedelta(days=1))
        else:
            begin = to_local(moment, item["tz"])
            aware = moment.replace(tzinfo=zone(item["tz"])).astimezone(UTC) + length
            end = aware.astimezone(LOCAL).replace(tzinfo=None)
        if begin < window_end and (end > window_start or begin >= window_start):
            yield begin, end


def text(value):
    return str(value or "").strip()[:MAX_TEXT]


class Slow(ValueError):
    pass


@contextlib.contextmanager
def within(seconds):
    """Anyone can send an invitation, and some rules take forever to work out."""
    def stop(*_):
        raise Slow("too slow")

    before = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def collect(items, calendars, first, last):
    overrides = {}
    masters = {(i["calendar"], i["uid"]): i for i in items if i["recurrence_id"] is None}
    for item in items:
        key = (item["calendar"], item["uid"])
        if item["recurrence_id"] is not None:
            master = masters.get(key)
            stamp = EPOCH + timedelta(microseconds=item["recurrence_id"])
            if item["recurrence_tz"] in (None, "", "floating"):
                moment = stamp
            else:
                target = zone(master["tz"]) if master else zone(item["recurrence_tz"])
                moment = stamp.replace(tzinfo=UTC).astimezone(target).replace(tzinfo=None)
            overrides.setdefault(key, set()).add(moment)

    events, failed, patience = [], 0, 4.0  # seconds for all the slow ones together
    for item in items:
        if item["calendar"] not in calendars or item["status"] == "CANCELLED":
            continue
        try:
            began = time.monotonic()
            with within(max(0.05, min(1.0, patience))):
                found = list(occurrences(item, overrides.get((item["calendar"], item["uid"]), set()), first, last))
        except (ValueError, OverflowError, TypeError):
            patience -= time.monotonic() - began
            failed += 1
            continue
        for begin, end in found:
            # The end is exclusive: midnight does not reach into the next day.
            final = max(begin, end - timedelta(seconds=1)).date()
            events.append(
                {
                    "alarms": item.get("alarms", []),
                    "calendar": item["calendar"],
                    "uid": item["uid"],
                    "title": text(item["title"]),
                    "location": text(item["location"]),
                    "description": text(item["description"]),
                    "url": text(item["url"]),
                    "join": ics.meeting(item),
                    "answer": item.get("answer", ""),
                    "allDay": item["all_day"],
                    "firstDay": begin.date().isoformat(),
                    "lastDay": final.isoformat(),
                    "startTime": "" if item["all_day"] else begin.strftime("%H:%M"),
                    "endTime": "" if item["all_day"] else end.strftime("%H:%M"),
                    "recurring": bool(item["rules"]) or item["recurrence_id"] is not None,
                }
            )
    events.sort(key=lambda e: (e["firstDay"], not e["allDay"], e["startTime"], e["title"].casefold()))
    return events, failed


def thunderbird_items(profile, wanted):
    items = []
    for name in ("cache.sqlite", "local.sqlite"):
        source = profile / "calendar-data" / name
        if source.exists():
            items += [item for item in load_items(source) if item["calendar"] in wanted]
    return items


# Calendars that were to come from Thunderbird and could not.
UNREADABLE = set()


def load_all():
    """(calendars, items, unreadable files) for what is switched on."""
    entries = store.load_config()["calendars"]
    calendars, items, unread, rest = {}, [], 0, set()
    for entry in entries:
        if not entry.get("enabled", True):
            continue
        calendars[entry["id"]] = {"name": entry["name"], "color": entry["color"]}
        if store.on_server(entry) and store.synced(entry["id"]):
            found, bad = ics.read_folder(store.calendar_folder(entry["id"]), entry["id"])
            items += found
            unread += bad
        elif not store.own(entry["id"]):
            rest.add(entry["id"])
    if rest:
        try:
            items += thunderbird_items(profile_dir(), rest)
        except (OSError, sqlite3.Error, configparser.Error) as error:
            # Without Thunderbird the calendars from the servers still show.
            log(type(error).__name__)
            UNREADABLE.update(rest)
    return calendars, items, unread


def can_write(entry):
    return bool(entry["source"] in ("caldav", "graph") and store.on_server(entry) and entry.get("enabled", True) and entry.get("writable")
                and entry.get("sendChanges") and store.synced(entry["id"]))


def can_invite(entry):
    """Whether the server itself writes to guests, and in whose name."""
    return (entry.get("invites") is True or entry.get("auth") == "google") and "@" in sender(entry)


def sender(entry):
    """The organizer of what is made in this calendar. At Google each calendar has an address of its own."""
    if entry.get("auth") == "google":
        found = re.search(r"/caldav/v2/([^/]+)/", entry.get("url", ""))
        return unquote(found[1]) if found else ""
    return entry.get("address", "")


def answering(entry):
    """The address this calendar is invited by, or "" where an answer cannot be sent."""
    return sender(entry).lower() if can_write(entry) and can_invite(entry) else ""


def my_answer(item, me):
    """What was answered to somebody else's invitation, or "" when there is nothing to answer."""
    if not me or not item["guests"] or not item["organizer"] or item["organizer"].lower() == me:
        return ""
    return next((guest["answer"] for guest in item["guests"] if guest["email"].lower() == me), "")


def overview():
    """Every calendar with its switch and how its last sync went."""
    state, config = store.load_state(), store.load_config()
    writable = [entry["id"] for entry in config["calendars"] if can_write(entry)]
    default = config.get("default") if config.get("default") in writable else next(iter(writable), "")
    names, first = config.get("accountNames", {}), {}
    for entry in config["calendars"]:
        first.setdefault(store.account_key(entry), entry["id"])

    def status(entry):
        if entry["id"] in UNREADABLE:
            return "thunderbird"
        if not store.on_server(entry):
            return "ok"
        return state.get(entry["id"], {}).get("status", entry.get("status", "ok"))

    return [
        {
            "id": entry["id"], "name": entry["name"], "color": entry["color"],
            # An account goes by the id of its first calendar.
            "accountId": first[store.account_key(entry)], "kind": store.kind(entry), "user": entry.get("user", ""),
            "account": names.get(store.account_key(entry)) or (entry["user"] if store.online(entry) in online.TOKENS else entry["account"]),
            "isDefault": entry["id"] == default, "canInvite": can_write(entry) and can_invite(entry),
            "offline": not store.on_server(entry), "canChooseSource": entry["source"] == "caldav" and not store.own(entry["id"]),
            "enabled": entry.get("enabled", True), "source": entry["source"], "canWrite": can_write(entry),
            "status": status(entry),
            "pending": state.get(entry["id"], {}).get("pending") is True,
        }
        for entry in config["calendars"]
    ]


def show(cal_id, uid):
    """The fields edit.py takes, for the whole series, in local time."""
    _, items, _ = load_all()
    items = [item for item in items if item["calendar"] == cal_id and item["uid"] == uid]
    item = next((i for i in items if i["recurrence_id"] is None), items[0] if items else None)
    if item is None:
        return {"error": "not-found"}
    entry = next((e for e in store.load_config()["calendars"] if e["id"] == cal_id), None)
    start, end = wall_time(item["start"], item["tz"]), wall_time(item["end"], item["end_tz"])
    if item["all_day"]:
        end = max(start, end - timedelta(days=1))
    else:
        start, end = to_local(start, item["tz"]), to_local(end, item["end_tz"])
    form = "%Y-%m-%d" if item["all_day"] else "%Y-%m-%dT%H:%M"
    rules = [line[6:] for rule in item["rules"] for line in rule.splitlines() if line.startswith("RRULE:")]
    rule = rules[0].strip() if rules else ""
    until = re.search(r"UNTIL=(\d{8}(?:T\d{6}Z?)?)", rule)
    if until:
        day = parse_ical_time(until[1], None, LOCAL).strftime("%Y%m%d")
        rule = rule.replace(until[0], "UNTIL=" + day)
    locked = "" if entry and can_write(entry) else "read-only"
    me = sender(entry or {}).lower()
    if not locked and item["guests"] and (item["organizer"].lower() != me or not can_invite(entry)):
        locked = "invited"
    return {
        "error": "", "calendar": cal_id, "uid": uid,
        "title": text(item["title"]), "location": text(item["location"]), "url": text(item["url"]),
        "description": str(item["description"] or "")[:50_000],
        "allDay": item["all_day"], "start": start.strftime(form), "end": end.strftime(form),
        "rrule": rule, "busy": item["busy"], "private": item["private"],
        "reminders": sorted({-alarm["offset"] // 60 for alarm in item["alarms"] if "offset" in alarm}),
        "join": ics.meeting(item), "answer": my_answer(item, answering(entry)) if entry else "",
        "locked": locked, "organizer": item["organizer"],
        "guests": [guest for guest in item["guests"] if guest["email"].lower() not in (me, item["organizer"].lower())],
        "timesLocked": len(items) > 1 or len(rules) > 1 or any("DATE" in rule for rule in item["rules"]),
    }


def main(argv):
    if len(argv) == 4 and argv[1] == "show":
        try:
            answer = show(argv[2], argv[3])
        except (OSError, ValueError, KeyError, sqlite3.Error, configparser.Error) as error:
            log(type(error).__name__)
            answer = {"error": "failed"}
        json.dump(answer, sys.stdout)
        return 1 if answer["error"] else 0
    if len(argv) != 3:
        print("usage: events.py FIRST LAST  (YYYY-MM-DD)", file=sys.stderr)
        return 2
    first, last = date.fromisoformat(argv[1]), date.fromisoformat(argv[2])
    if last < first or (last - first).days > 800:
        print("events.py: bad date range", file=sys.stderr)
        return 2
    try:
        calendars, items, unread = load_all()
    except (OSError, ValueError, KeyError, sqlite3.Error, configparser.Error) as error:
        log(type(error).__name__)
        json.dump({"error": "Calendars could not be read", "calendars": {}, "events": []}, sys.stdout)
        return 1
    mine = {entry["id"]: answering(entry) for entry in store.load_config()["calendars"]}
    for item in items:
        item["answer"] = my_answer(item, mine.get(item["calendar"], ""))
    events, failed = collect(items, calendars, first, last)
    failed += unread
    if failed:
        log(f"{failed} events could not be read")
    for event in events:
        del event["alarms"]
    json.dump({"error": "", "calendars": calendars, "all": overview(), "refused": store.load_online()["refused"], "leftOut": store.load_online()["leftOut"], "events": events, "failed": failed}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
