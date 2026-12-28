#!/usr/bin/env python3
"""Add, change or delete one event in the local copy; sync.py then sends it.

    edit.py create CALENDAR          the fields come as one line of JSON on stdin
    edit.py update CALENDAR UID      only the fields given are changed
    edit.py delete CALENDAR UID
    edit.py answer CALENDAR UID      {"answer": "ACCEPTED"}, TENTATIVE or DECLINED

Fields: title, allDay, start, end, location, description, url, rrule,
reminders (minutes before the start; -540 is 9:00 on a whole day), busy, private. Times are local,
"2026-12-24" for whole days, with the last day included, or "2026-12-24T18:00".

guests is a list of addresses. The server writes to them by itself as soon as
the change arrives, so an event with guests needs "notify": true, also to be
deleted; the form sets it once the question was answered.

"local": true refuses a change that could not wait for the next sync: Google is
told of an event with guests at once.

A change touches the whole series. Everything in the file this does not know
about is kept as it was.
"""

import json
import os
import re
import sys
import tempfile
import uuid
from datetime import date, datetime, timedelta, timezone

import events
import ics
import store

UTC = timezone.utc
RRULE = re.compile(r"FREQ=(DAILY|WEEKLY|MONTHLY|YEARLY)(;(INTERVAL|COUNT|UNTIL|BYDAY|BYMONTHDAY|BYMONTH|BYSETPOS|WKST)=[A-Z0-9,+-]+)*")


class Refused(Exception):
    """A change that cannot be made; the text is a short code for the widget."""


# ---- Lines


def escape(value):
    value = str(value).replace("\r\n", "\n").replace("\r", "\n")
    value = "".join(c for c in value if c == "\n" or c == "\t" or ord(c) >= 32)
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    """At most 75 bytes to a line, never cutting a character in two."""
    parts, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 74:
            parts.append(current)
            current, size = "", 0
        current += char
        size += width
    return "\r\n ".join(parts + [current])


def name_of(line):
    return re.split(r"[:;]", line, maxsplit=1)[0].upper()


def utc_now():
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


# ---- The local time zone, spelled out the way the format wants it


def offset(zone, moment):
    return moment.replace(tzinfo=UTC).astimezone(zone).utcoffset()


def offset_text(value):
    minutes = int(value.total_seconds()) // 60
    return f"{'-' if minutes < 0 else '+'}{abs(minutes) // 60:02}{abs(minutes) % 60:02}"


def timezone_lines(zone, year):
    """VTIMEZONE from the two clock changes of that year, as yearly rules."""
    lines, changes = ["BEGIN:VTIMEZONE", f"TZID:{zone.key}"], []
    hour = datetime(year, 1, 1)
    before = offset(zone, hour)
    while hour.year == year:
        hour += timedelta(hours=1)
        after = offset(zone, hour)
        if after != before:
            changes.append((hour + before, before, after))
            before = after
    if len(changes) != 2:
        now = offset_text(offset(zone, datetime(year, 1, 1)))
        lines += ["BEGIN:STANDARD", "DTSTART:19700101T000000", f"TZOFFSETFROM:{now}", f"TZOFFSETTO:{now}", "END:STANDARD"]
        return lines + ["END:VTIMEZONE"]
    for wall, old, new in changes:
        kind = "DAYLIGHT" if new > old else "STANDARD"
        last = (wall + timedelta(days=7)).month != wall.month
        week = -1 if last else (wall.day - 1) // 7 + 1
        day = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")[wall.weekday()]
        lines += [f"BEGIN:{kind}", f"DTSTART:{wall:%Y%m%dT%H%M%S}", f"RRULE:FREQ=YEARLY;BYMONTH={wall.month};BYDAY={week}{day}",
                  f"TZOFFSETFROM:{offset_text(old)}", f"TZOFFSETTO:{offset_text(new)}", f"END:{kind}"]
    return lines + ["END:VTIMEZONE"]


# ---- Fields to lines


def foreign_zone(own, name):
    """(TZID, zone) of a time kept in another zone than the local one, or None."""
    parts = next((ics.split_line(line) for line in own if name_of(line) == name), None)
    tzid = parts[1].get("TZID", "") if parts else ""
    known = ics.known_zone(tzid) if tzid else None
    return (tzid, events.zone(known)) if known and known != getattr(events.LOCAL, "key", None) else None


def time_lines(fields, zones=(None, None)):
    """DTSTART and DTEND, and whether they need the local VTIMEZONE. zones: what they were in; a
    meeting at 9:00 in New York has to follow the clocks there, also after it was moved from here."""
    try:
        if fields["allDay"]:
            first, last = date.fromisoformat(fields["start"]), date.fromisoformat(fields["end"])
            if last < first:
                raise Refused("end-before-start")
            return [f"DTSTART;VALUE=DATE:{first:%Y%m%d}", f"DTEND;VALUE=DATE:{last + timedelta(days=1):%Y%m%d}"], first.year, False
        start, end = datetime.fromisoformat(fields["start"]), datetime.fromisoformat(fields["end"])
    except (ValueError, TypeError, KeyError):
        raise Refused("bad-time") from None
    if start.tzinfo or end.tzinfo:
        raise Refused("bad-time")
    if end < start:
        raise Refused("end-before-start")
    key = getattr(events.LOCAL, "key", None)
    lines, local = [], False
    for name, moment, other in (("DTSTART", start, zones[0]), ("DTEND", end, zones[1])):
        if other:
            lines.append(f"{name};TZID={other[0]}:{moment.replace(tzinfo=events.LOCAL).astimezone(other[1]):%Y%m%dT%H%M%S}")
        elif key is None or key == "UTC":
            lines.append(f"{name}:{moment.replace(tzinfo=events.LOCAL).astimezone(UTC):%Y%m%dT%H%M%S}Z")
        else:
            lines.append(f"{name};TZID={key}:{moment:%Y%m%dT%H%M%S}")
            local = True
    return lines, start.year, local


def alarm_lines(minutes, title):
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not -1440 <= minutes <= 60 * 24 * 60:
        raise Refused("bad-reminder")
    return ["BEGIN:VALARM", "ACTION:DISPLAY", f"TRIGGER:-PT{minutes}M" if minutes > 0 else f"TRIGGER:PT{-minutes}M",
            f"DESCRIPTION:{escape(title) or 'Reminder'}", "END:VALARM"]


TEXTS = {"title": "SUMMARY", "location": "LOCATION", "description": "DESCRIPTION"}


MAIL = re.compile(r"[^\s@<>,;:\"\\()]+@[^\s@<>,;:\"\\()]+\.[^\s@<>,;:\"\\().]+")


def guest_lines(own, guests, me):
    """ORGANIZER and ATTENDEE lines. Guests who stay keep their answer."""
    if not isinstance(guests, list) or len(guests) > 100 or not all(isinstance(g, str) and MAIL.fullmatch(g) for g in guests):
        raise Refused("bad-guest")
    old = {}
    for line in own:
        if name_of(line) == "ATTENDEE":
            old[ics.address(ics.split_line(line)[2]).lower()] = line
    wanted = {guest.lower(): guest for guest in guests if guest.lower() != me.lower()}
    if not wanted:
        return []
    organizer = [line for line in own if name_of(line) == "ORGANIZER"] or [f"ORGANIZER:mailto:{me}"]
    mine = [old[me.lower()]] if me.lower() in old else []
    return organizer + mine + [
        old.get(key, f"ATTENDEE;ROLE=REQ-PARTICIPANT;PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:{guest}") for key, guest in wanted.items()
    ]


def ask_again(line, me):
    """After a move, an earlier yes says nothing about the new time."""
    if name_of(line) != "ATTENDEE" or ics.address(ics.split_line(line)[2]).lower() == me.lower():
        return line
    head, _, value = line.rpartition(":mailto:") if ":mailto:" in line else line.rpartition(":MAILTO:")
    head = re.sub(r";(PARTSTAT|RSVP|SCHEDULE-STATUS)=[^;:]*", "", head)
    return f"{head};PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:{value}" if head else line


def involves_guests(lines, fields=None):
    return bool((fields or {}).get("guests")) or any(name_of(line) == "ATTENDEE" for line in lines)


def check_guests(lines, fields, me):
    """Only the organizer may change an event with guests, and only knowingly."""
    if not involves_guests(lines, fields):
        return
    if not me:
        raise Refused("no-invites")
    for line in lines:
        if name_of(line) == "ORGANIZER" and ics.address(ics.split_line(line)[2]).lower() != me.lower():
            raise Refused("invited")
    if any(name_of(line) == "ATTENDEE" for line in lines) and not any(name_of(line) == "ORGANIZER" for line in lines):
        raise Refused("invited")
    told = {ics.address(ics.split_line(line)[2]).lower() for line in lines if name_of(line) == "ATTENDEE"} | {str(g).lower() for g in fields.get("guests") or []}
    if told - {me.lower()} and fields.get("notify") is not True:
        raise Refused("ask-guests")


def apply(event, fields, me=""):
    """New lines of a VEVENT (without BEGIN and END), and a zone year or None."""
    own, nested, depth = [], [], 0
    for line in event:
        if name_of(line) == "BEGIN":
            depth += 1
        (nested if depth else own).append(line)
        if name_of(line) == "END":
            depth -= 1

    def replace(name, new):
        own[:] = [line for line in own if name_of(line) != name] + new

    zone_year = None
    for field, name in TEXTS.items():
        if field in fields:
            value = str(fields[field] or "").strip()
            replace(name, [f"{name}:{escape(value)}"] if value else [])
    if "description" in fields:
        # Another program's HTML copy of the old description would win over it.
        replace("X-ALT-DESC", [])
    if "url" in fields:
        value = str(fields["url"] or "").strip()
        if value and not re.fullmatch(r"https?://[^\s\"<>\\^`{|}]+", value):
            raise Refused("bad-url")
        replace("URL", [f"URL:{value}"] if value else [])
    if "start" in fields or "end" in fields or "allDay" in fields:
        fields = {"allDay": False} | fields
        first = foreign_zone(own, "DTSTART")
        last = foreign_zone(own, "DTEND") if any(name_of(line) == "DTEND" for line in own) else first
        times, year, needs_zone = time_lines(fields, (first, last))
        replace("DTSTART", [])
        replace("DTEND", [])
        replace("DURATION", times)
        zone_year = year if needs_zone else None
    if "rrule" in fields:
        value = str(fields["rrule"] or "").strip().upper()
        if value and not RRULE.fullmatch(value):
            raise Refused("bad-repeat")
        replace("RRULE", [f"RRULE:{value}"] if value else [])
        if not value:
            replace("EXDATE", [])
            replace("RDATE", [])
    if zone_year or "rrule" in fields or "allDay" in fields:
        own[:] = [until_line(line, own) if name_of(line) == "RRULE" else line for line in own]
    if {"start", "end", "allDay", "rrule"} & fields.keys():
        own[:] = [ask_again(line, me) for line in own]
    if "guests" in fields:
        people = guest_lines(own, fields["guests"], me)
        replace("ORGANIZER", [])
        replace("ATTENDEE", people)
    if "busy" in fields:
        replace("TRANSP", ["TRANSP:OPAQUE" if fields["busy"] else "TRANSP:TRANSPARENT"])
    if "private" in fields:
        replace("CLASS", ["CLASS:PRIVATE"] if fields["private"] else [])
    if "reminders" in fields:
        title = next((ics.unescape(line.partition(":")[2]) for line in own if name_of(line) == "SUMMARY"), "")
        nested = without(nested, "VALARM", keep=fixed_alarm)  # the form cannot show those, so it must not drop them
        for minutes in sorted(set(fields["reminders"] or [])):
            nested += alarm_lines(minutes, title)
    sequence = next((line.partition(":")[2] for line in own if name_of(line) == "SEQUENCE"), None)
    replace("SEQUENCE", [f"SEQUENCE:{int(sequence) + 1 if sequence and sequence.isdigit() else 0}"])
    replace("DTSTAMP", [f"DTSTAMP:{utc_now()}"])
    replace("LAST-MODIFIED", [f"LAST-MODIFIED:{utc_now()}"])
    return own + nested, zone_year


def until_line(line, own):
    """UNTIL has to be a date for whole days and UTC for the rest."""
    found = re.search(r"UNTIL=(\d{8})(T\d{6}Z?)?", line)
    if not found:
        return line
    start = next(entry for entry in own if name_of(entry) == "DTSTART")
    if "VALUE=DATE" in start.upper():
        limit = found[1]
    elif found[2]:
        return line
    else:
        try:
            last = datetime.strptime(found[1] + "235959", "%Y%m%d%H%M%S").replace(tzinfo=events.LOCAL)
        except ValueError:
            raise Refused("bad-repeat") from None
        limit = f"{last.astimezone(UTC):%Y%m%dT%H%M%S}Z"
    return line.replace(found[0], f"UNTIL={limit}")


def fixed_alarm(block):
    """A reminder at one moment, rather than some time before the start."""
    return "at" in (ics.read_alarm(block, 0) or {})


def without(lines, component, keep=lambda block: False):
    result, block = [], None
    for line in lines:
        if line.strip().upper() == f"BEGIN:{component}":
            block = []
        (result if block is None else block).append(line)
        if block is not None and line.strip().upper() == f"END:{component}":
            result += block if keep(block) else []
            block = None
    return result


def with_zone(lines, year):
    """Put the local VTIMEZONE in, unless the file has one by that name."""
    if year is None or f"TZID:{events.LOCAL.key}" in lines:
        return lines
    at = next(i for i, line in enumerate(lines) if line.upper().startswith("BEGIN:VEVENT"))
    return lines[:at] + timezone_lines(events.LOCAL, year) + lines[at:]


def join(lines):
    return "".join(fold(line) + "\r\n" for line in lines)


def new_text(uid, fields, me=""):
    if not str(fields.get("title") or "").strip():
        raise Refused("no-title")
    check_guests([], fields, me)
    fields = {"allDay": False} | fields
    body, year = apply([f"UID:{uid}", f"CREATED:{utc_now()}"], fields, me)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Calendar Clock//EN", "BEGIN:VEVENT", *body, "END:VEVENT", "END:VCALENDAR"]
    return join(with_zone(lines, year))


def changed_text(text, fields, me=""):
    lines = [line for line in ics.unfold(text.lstrip("\ufeff")) if line.strip()]
    if "title" in fields and not str(fields["title"] or "").strip():
        raise Refused("no-title")
    check_guests(lines, fields, me)
    blocks, begin = [], None
    for number, line in enumerate(lines):
        if line.strip().upper() == "BEGIN:VEVENT":
            begin = number
        elif line.strip().upper() == "END:VEVENT":
            blocks.append((begin, number))
    masters = [(a, b) for a, b in blocks if not any(name_of(line) == "RECURRENCE-ID" for line in lines[a:b])]
    if len(masters) != 1:
        raise Refused("unusual-event")
    if len(blocks) > 1 and {"start", "end", "allDay", "rrule", "guests"} & fields.keys():
        # Moved single days hang on the old times and would come loose.
        raise Refused("has-exceptions")
    begin, end = masters[0]
    if {"start", "end", "allDay"} & fields.keys() and any(name_of(line) == "EXDATE" for line in lines[begin:end]):
        raise Refused("has-exceptions")
    body, year = apply(lines[begin + 1:end], fields, me)
    return join(with_zone(lines[:begin + 1] + body + lines[end:], year))


# ---- Files


def find(folder, uid):
    for path in folder.glob("*.ics"):
        text = path.read_text(encoding="utf-8", errors="strict")
        if any(line.strip() == f"UID:{uid}" for line in ics.unfold(text)):
            return path, text
    raise Refused("not-found")


def write(path, text):
    handle, name = tempfile.mkstemp(prefix=".new-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as target:
            target.write(text)
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise


def writable(cal_id):
    """(folder, the address invitations go out from, or "", the calendar's entry)"""
    entry = next((e for e in store.load_config()["calendars"] if e["id"] == cal_id), None)
    if not entry or entry["source"] not in ("caldav", "graph") or entry.get("offline") or not entry.get("enabled", True) or not entry.get("writable") or not entry.get("sendChanges"):
        raise Refused("read-only")
    if not store.synced(cal_id):
        raise Refused("not-synced")
    return store.calendar_folder(cal_id), events.sender(entry) if events.can_invite(entry) else "", entry


def tell_google(entry, action, uid, old, new, local=False):
    """An event with guests goes to Google at once; the next sync brings it back."""
    if local:
        raise Refused("google-guests")
    import gcal  # only here, since most changes do without it
    try:
        return gcal.send(entry, action, uid, old, new)
    except gcal.Trouble as reason:
        raise Refused(str(reason)) from None


def remember(cal_id, uid, **more):
    """For sync.py: whether the server took this change can be told by the file staying as it is."""
    state = store.load_state()
    mine = state.setdefault(cal_id, {})
    mine["changed"] = sorted({*mine.get("changed", []), uid})
    store.write_json(store.STATE / "sync.json", state | {cal_id: mine | more})


def change(action, cal_id, uid, fields):
    folder, me, entry = writable(cal_id)
    if action == "create":
        uid = str(uuid.uuid4())
        text = new_text(uid, fields, me)
        if entry.get("auth") == "google" and fields.get("guests"):
            return tell_google(entry, action, uid, "", text, fields.get("local"))
        write(folder / f"{uid}.ics", text)
        return uid
    path, text = find(folder, uid)
    if action == "update":
        new = changed_text(text, fields, me)
        if entry.get("auth") == "google" and involves_guests(ics.unfold(text), fields):
            return tell_google(entry, action, uid, text, new, fields.get("local"))
        write(path, new)
        remember(cal_id, uid)
        return uid
    check_guests(ics.unfold(text), fields, me)
    told = entry.get("auth") == "google" and involves_guests(ics.unfold(text))
    if told:
        tell_google(entry, action, uid, text, "", fields.get("local"))
    path.unlink()
    # vdirsyncer takes an empty calendar for an accident and stops; "emptied"
    # tells sync.py that it was meant.
    emptied = {} if any(folder.glob("*.ics")) else {"emptied": True}
    if not told:
        remember(cal_id, uid, **emptied)
    elif emptied:
        state = store.load_state()
        state.setdefault(cal_id, {}).update(emptied)
        store.write_json(store.STATE / "sync.json", state)
    return uid


def answered_text(text, me, value):
    """The same event with my answer in it, on every changed day too; the server tells the organizer."""
    found, lines = False, []
    for line in ics.unfold(text.lstrip("\ufeff")):
        if name_of(line) == "ATTENDEE" and ics.address(ics.split_line(line)[2]).lower() == me.lower():
            head, mail, address = re.fullmatch(r"(.*)(:mailto:)(.*)", line, re.I).groups()
            line = re.sub(r";(PARTSTAT|RSVP|SCHEDULE-STATUS)=[^;:]*", "", head, flags=re.I) + f";PARTSTAT={value}{mail}{address}"
            found = True
        if line.strip():
            lines.append(line)
    if not found:
        raise Refused("not-found")
    return join(lines)


def answer(cal_id, uid, value):
    """Reply to an invitation. Google and Microsoft are told at once, CalDAV with the next sync."""
    folder, me, entry = writable(cal_id)
    path, text = find(folder, uid)
    if value not in ("ACCEPTED", "TENTATIVE", "DECLINED") or not me:
        raise Refused("failed")
    if not any(events.my_answer(item, me.lower()) for item in ics.read_text(text, cal_id)):
        raise Refused("not-found")
    if entry.get("auth") == "google":
        return tell_google(entry, "answer", uid, "", {"ACCEPTED": "accepted", "TENTATIVE": "tentative", "DECLINED": "declined"}[value])
    if entry["source"] == "graph":
        import graph
        import online
        try:
            graph.reply(entry, online.secret("microsoft", entry["user"]), uid, text, value)
        except online.SignInError as reason:
            raise Refused(str(reason)) from None
        except graph.Trouble as reason:
            raise Refused({"password": "signin-refused", "network": "no-answer"}.get(str(reason), "failed")) from None
        return uid
    write(path, answered_text(text, me, value))
    remember(cal_id, uid)
    return uid


def main(argv):
    if len(argv) not in (3, 4) or argv[1] not in ("create", "update", "delete", "answer") or (argv[1] == "create") != (len(argv) == 3):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        fields = json.loads(sys.stdin.readline().strip() or "{}")
        if not isinstance(fields, dict):
            raise Refused("failed")
        with store.changing(patience=30):
            if argv[1] == "answer":
                uid = answer(argv[2], argv[3], fields.get("answer"))
            else:
                uid = change(argv[1], argv[2], argv[3] if len(argv) == 4 else None, fields)
            state = store.load_state()
            mine = state.setdefault(argv[2], {})
            mine["pending"] = True
            mine["dropped"] = [old for old in mine.get("dropped", []) if old != uid]  # it has a new chance
            store.write_json(store.STATE / "sync.json", state)
    except Refused as reason:
        print(json.dumps({"error": str(reason)}))
        return 1
    except TimeoutError:
        print(json.dumps({"error": "busy"}))
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"edit.py: {type(error).__name__}", file=sys.stderr)
        print(json.dumps({"error": "failed"}))
        return 1
    print(json.dumps({"error": "", "uid": uid}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
