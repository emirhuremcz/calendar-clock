"""Microsoft 365 calendars through Microsoft Graph, both ways.

There is no CalDAV there, so this does what vdirsyncer does for the others: one
.ics file for each event, which edit.py changes, and a note of what the server
had at the last sync. Only what differs from that note is sent. When an event
changed on both sides, the server's version stays.

Graph gives a series as one event plus every day it falls on. The days say which
of them were moved or left out, and whether the rule was understood here. A series
that was not is shown day by day and cannot be changed.
"""

import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

import requests
from dateutil.rrule import rrulestr

import edit
import events
import ics
import store

ME = "https://graph.microsoft.com/v1.0/me"
ROOT = ME + "/calendars"
UTC = timezone.utc
FIELDS = "id,subject,location,body,isAllDay,start,end,isCancelled,isReminderOn,reminderMinutesBeforeStart,showAs,sensitivity,type,seriesMasterId,originalStart,isOrganizer,organizer,attendees,onlineMeeting"
MASTER = "id,subject,location,body,isAllDay,start,end,isCancelled,isReminderOn,reminderMinutesBeforeStart,showAs,sensitivity,type,isOrganizer,organizer,attendees,onlineMeeting,recurrence,originalStartTimeZone"
BEFORE, AFTER = 366, 731  # days around today
PAGES = 100
TIMEOUT = 20
MAX_ANSWER = 20_000_000
SECONDS = 240  # for one calendar
DAYS = {"sunday": "SU", "monday": "MO", "tuesday": "TU", "wednesday": "WE", "thursday": "TH", "friday": "FR", "saturday": "SA"}
PLACES = {"first": 1, "second": 2, "third": 3, "fourth": 4, "last": -1}
ANSWERS = {"accepted": "ACCEPTED", "organizer": "ACCEPTED", "declined": "DECLINED", "tentativelyAccepted": "TENTATIVE"}


class Trouble(Exception):
    """password, network or server"""


class Unlike(Exception):
    """Something the other side has no word for."""


# ---- Asking


def open_session(token):
    session = requests.Session()
    session.trust_env = False
    session.headers.update({"Authorization": "Bearer " + token,
                            "Prefer": 'outlook.timezone="UTC", outlook.body-content-type="text", IdType="ImmutableId"'})
    return session


def ask(session, method, url, **more):
    """(status, answer). The token goes to Graph only, whatever an answer names as its next part."""
    if urlsplit(url)[:2] != urlsplit(ROOT)[:2]:
        raise Trouble("server")
    try:
        with session.request(method, url, timeout=TIMEOUT, allow_redirects=False, stream=True, **more) as answer:
            status, body = answer.status_code, answer.raw.read(MAX_ANSWER + 1, decode_content=True)
    except (requests.RequestException, OSError):
        raise Trouble("network") from None
    if status == 401:
        raise Trouble("password")
    if status == 429 or status >= 500:
        raise Trouble("network")  # busy; the next sync tries again
    if len(body) > MAX_ANSWER:
        raise Trouble("server")
    try:
        return status, json.loads(body) if body else {}
    except ValueError:
        raise Trouble("server") from None


def pages(session, url, params=None):
    """Everything in a list Graph hands out in parts."""
    until = time.monotonic() + SECONDS
    for _ in range(PAGES):
        if time.monotonic() > until:
            raise Trouble("network")
        status, data = ask(session, "GET", url, params=params)
        if status != 200 or not isinstance(data.get("value"), list):
            raise Trouble("server")
        yield from data["value"]
        url, params = data.get("@odata.nextLink"), None
        if not url:
            return
    raise Trouble("server")  # never a part of a calendar as if it were all of it


def calendars(token):
    """[(id, name, color, is the main one, writable)]"""
    with open_session(token) as session:
        return [(str(c["id"]), str(c.get("name") or "")[:200], str(c.get("hexColor") or ""), c.get("isDefaultCalendar") is True, c.get("canEdit") is True)
                for c in pages(session, ROOT, {"$select": "id,name,hexColor,isDefaultCalendar,canEdit", "$top": "50"})]


# ---- From Graph to .ics


def moment(value):
    """Graph answers in UTC, as asked. A whole day is a midnight to be read as a date."""
    return datetime.strptime(str(value["dateTime"])[:19], "%Y-%m-%dT%H:%M:%S")


def stamp(name, when, whole_day, zone):
    if whole_day:
        return f"{name};VALUE=DATE:{when:%Y%m%d}"
    if zone is None:
        return f"{name}:{when:%Y%m%dT%H%M%S}Z"
    return f"{name};TZID={zone.key}:{when.replace(tzinfo=UTC).astimezone(zone):%Y%m%dT%H%M%S}"


def local_zone():
    return events.LOCAL if getattr(events.LOCAL, "key", "UTC") != "UTC" else None


def zones(name):
    """The zones a series may be in, likely ones first; the days it falls on decide."""
    found = [local_zone()]
    try:
        table = json.loads(Path(__file__).with_name("windows-zones.json").read_text(encoding="utf-8"))
        found.append(ZoneInfo(ics.known_zone(table.get(name, name)) or "UTC"))
    except (OSError, ValueError):
        pass
    return [zone for zone in found if zone is not None and zone.key != "UTC"] + [None]


def people(event, me):
    guests = [a for a in event.get("attendees") or [] if (a.get("emailAddress") or {}).get("address")]
    organizer = str(((event.get("organizer") or {}).get("emailAddress") or {}).get("address") or "")
    if event.get("isOrganizer") is True:
        organizer = me  # Outlook may name another address of the same account
        guests = [a for a in guests if a["emailAddress"]["address"].lower() != me.lower()]
    lines = [f"ORGANIZER:mailto:{line_safe(organizer)}"] if organizer and guests else []
    return lines + [f"ATTENDEE;ROLE=REQ-PARTICIPANT;PARTSTAT={ANSWERS.get((a.get('status') or {}).get('response'), 'NEEDS-ACTION')}:mailto:{line_safe(a['emailAddress']['address'])}"
                    for a in guests]


def line_safe(value):
    return "".join(c for c in str(value) if c.isprintable())


def event_lines(event, uid, me, zone, extra=()):
    whole_day = event.get("isAllDay") is True
    lines = ["BEGIN:VEVENT", "UID:" + uid, stamp("DTSTART", moment(event["start"]), whole_day, zone), stamp("DTEND", moment(event["end"]), whole_day, zone), *extra]
    texts = (("SUMMARY", event.get("subject")), ("LOCATION", (event.get("location") or {}).get("displayName")),
             ("DESCRIPTION", str((event.get("body") or {}).get("content") or "").strip()))
    lines += [f"{name}:{edit.escape(value)}" for name, value in texts if value]
    if event.get("showAs") == "free":
        lines.append("TRANSP:TRANSPARENT")
    if event.get("sensitivity") in ("private", "confidential"):
        lines.append("CLASS:PRIVATE")
    lines += people(event, me)
    join = str((event.get("onlineMeeting") or {}).get("joinUrl") or "")
    if join.startswith("https://"):
        lines.append("X-MICROSOFT-SKYPETEAMSMEETINGURL:" + line_safe(join))
    if event.get("isReminderOn") is True:
        minutes = int(event.get("reminderMinutesBeforeStart") or 0)
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"TRIGGER:{'-' if minutes > 0 else ''}PT{abs(minutes)}M", "DESCRIPTION:Reminder", "END:VALARM"]
    return lines + ["END:VEVENT"]


def rule_of(recurrence, first, whole_day, zone):
    """RRULE for a pattern. What only repeats the first day is left out, as the form does."""
    pattern, span = recurrence["pattern"], recurrence["range"]
    kind, days = pattern["type"], [DAYS[d] for d in pattern.get("daysOfWeek") or []]
    freq = {"daily": "DAILY", "weekly": "WEEKLY", "absoluteMonthly": "MONTHLY", "relativeMonthly": "MONTHLY", "absoluteYearly": "YEARLY", "relativeYearly": "YEARLY"}[kind]
    parts, interval = ["FREQ=" + freq], int(pattern.get("interval") or 1)
    if interval > 1:
        parts.append(f"INTERVAL={interval}")
    weekday = list(DAYS.values())[(first.weekday() + 1) % 7]
    if kind == "weekly" and days != [weekday]:
        parts.append("BYDAY=" + ",".join(days))
        if interval > 1:
            parts.append("WKST=" + DAYS.get(pattern.get("firstDayOfWeek"), "SU"))
    if kind.endswith("Yearly") and (kind == "relativeYearly" or (pattern["month"], pattern["dayOfMonth"]) != (first.month, first.day)):
        parts.append(f"BYMONTH={int(pattern['month'])}")
    if kind == "absoluteMonthly" and pattern["dayOfMonth"] != first.day or kind == "absoluteYearly" and "BYMONTH" in parts[-1]:
        parts.append(f"BYMONTHDAY={int(pattern['dayOfMonth'])}")
    if kind.startswith("relative"):
        parts += ["BYDAY=" + ",".join(days), f"BYSETPOS={PLACES[pattern.get('index') or 'first']}"]
    if span["type"] == "numbered":
        parts.append(f"COUNT={int(span['numberOfOccurrences'])}")
    elif span["type"] == "endDate":
        last = datetime.strptime(span["endDate"], "%Y-%m-%d")
        if whole_day:
            parts.append(f"UNTIL={last:%Y%m%d}")
        else:
            parts.append(f"UNTIL={(last + timedelta(hours=23, minutes=59, seconds=59)).replace(tzinfo=zone or UTC).astimezone(UTC):%Y%m%dT%H%M%S}Z")
    return ";".join(parts)


def expected(rule, first, whole_day, zone, begin, end):
    """{day: start} the rule gives, on the clock of its zone."""
    until = re.search(r"UNTIL=(\d{8})(T\d{6}Z)?", rule)
    if until and until[2]:
        last = datetime.strptime(until[0][6:], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).astimezone(zone or UTC)
        rule = rule.replace(until[0], f"UNTIL={last:%Y%m%dT%H%M%S}")
    return {when.date(): when for when in rrulestr("RRULE:" + rule, dtstart=first).between(begin, end, inc=True)}


def series_text(master, instances, uid, me, begin, end):
    """The series with its moved and left out days, or None when no zone explains them."""
    whole_day = master.get("isAllDay") is True
    for zone in [None] if whole_day else zones(master.get("originalStartTimeZone") or ""):
        def wall(value):
            when = moment(value if isinstance(value, dict) else {"dateTime": value})
            return when if whole_day or zone is None else when.replace(tzinfo=UTC).astimezone(zone).replace(tzinfo=None)

        first = wall(master["start"])
        try:
            rule = rule_of(master["recurrence"], first, whole_day, zone)
            days = expected(rule, first, whole_day, zone, begin, end)
        except (KeyError, ValueError, TypeError):
            return None
        found = {wall(i["originalStart"]).date(): i for i in instances}
        # The days at both ends of the stretch may be cut off on either side.
        inner = {day for day in days if begin.date() + timedelta(days=2) < day < end.date() - timedelta(days=2)}
        if any(day not in days for day in found if begin.date() + timedelta(days=2) < day < end.date() - timedelta(days=2)) \
                or any(day in days and wall(i["originalStart"]) != days[day] for day, i in found.items()):
            continue

        def mark(name, when):
            if whole_day:
                return f"{name};VALUE=DATE:{when:%Y%m%d}"
            return f"{name}:{when:%Y%m%dT%H%M%S}Z" if zone is None else f"{name};TZID={zone.key}:{when:%Y%m%dT%H%M%S}"

        lines = event_lines(master, uid, me, zone, ["RRULE:" + rule] + [mark("EXDATE", days[day]) for day in sorted(inner - found.keys())] + [f"X-GRAPH-ID:{master['id']}"])
        for day, instance in sorted(found.items()):
            if instance["type"] == "exception" and day in days:
                lines += event_lines(instance, uid, me, zone, [mark("RECURRENCE-ID", days[day])])
        return lines
    return None


def far_ids(texts, limit):
    """Graph's ids of events that start after limit, where calendarView no longer looks."""
    found = set()
    for text in texts:
        try:
            start = min(item["start"] for item in ics.read_text(text, "") if item["recurrence_id"] is None)
        except (ValueError, KeyError, OverflowError):
            continue
        if start >= ics.micro(limit) and graph_id(text):
            found.add(graph_id(text))
    return found


def fetch(session, entry, names, me, texts=()):
    """{uid: {"id", "etag", "text"}} of what the server has. names: {Graph's id: our uid}. texts: what is
    here or was at the last sync; events further ahead than the server is asked for are looked up one by one."""
    today = datetime.combine(datetime.now(UTC).date(), datetime.min.time())
    begin, end = today - timedelta(days=BEFORE), today + timedelta(days=AFTER)
    root, found, series = f"{ROOT}/{quote(entry['graphId'], safe='')}", {}, {}

    def keep(event, lines, uid):
        # A made-up Graph id could otherwise end up in a file name.
        found[uid] = {"id": event["id"], "etag": event.get("@odata.etag", ""), "text": edit.join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Calendar Clock//EN", *lines, "END:VCALENDAR"])}

    def uid_of(identity):
        return names.get(identity) or "ms-" + hashlib.sha256(identity.encode()).hexdigest()[:32]

    for event in pages(session, root + "/calendarView", {"startDateTime": f"{begin:%Y-%m-%dT%H:%M:%S}Z", "endDateTime": f"{end:%Y-%m-%dT%H:%M:%S}Z", "$select": FIELDS, "$top": "250"}):
        if event["type"] in ("occurrence", "exception"):
            series.setdefault(event["seriesMasterId"], []).append(event)
        elif event.get("isCancelled") is not True:
            uid = uid_of(event["id"])
            keep(event, event_lines(event, uid, me, local_zone(), [f"X-GRAPH-ID:{event['id']}"]), uid)
    if series:
        for master in pages(session, root + "/events", {"$filter": "type eq 'seriesMaster'", "$select": MASTER, "$top": "100"}):
            days = series.pop(master["id"], None)
            if days is None or master.get("isCancelled") is True:
                continue
            uid = uid_of(master["id"])
            lines = series_text(master, [d for d in days if d.get("isCancelled") is not True], uid, me, begin, end)
            if lines is None:
                # Days without the event they belong to: edit.py leaves such a file alone.
                lines = []
                for day in days:
                    start = stamp("RECURRENCE-ID", moment(day["start"]), day.get("isAllDay") is True, None)
                    lines += event_lines(day, uid, me, None, [start, f"X-GRAPH-ID:{master['id']}"])
            keep(master, lines, uid)
    if series:
        raise Trouble("server")  # days of a series that was not in the list
    for identity in sorted(far_ids(texts, end - timedelta(days=2)) - {there["id"] for there in found.values()}):
        status, event = ask(session, "GET", f"{ME}/events/{quote(identity, safe='')}", params={"$select": MASTER})
        if status in (404, 410) or status == 200 and event.get("isCancelled") is True:
            continue
        if status != 200:
            raise Trouble("server")
        # The id stays the same when an event is moved to another calendar, which may not be synced.
        status, calendar = ask(session, "GET", f"{ME}/events/{quote(identity, safe='')}/calendar", params={"$select": "id"})
        if status in (404, 410) or status == 200 and calendar["id"] != entry["graphId"]:
            continue
        if status != 200:
            raise Trouble("server")
        uid = uid_of(event["id"])
        lines = series_text(event, [], uid, me, begin, end) if event.get("type") == "seriesMaster" else event_lines(event, uid, me, local_zone(), [f"X-GRAPH-ID:{event['id']}"])
        if lines is None:
            raise Trouble("server")
        keep(event, lines, uid)
    return found


# ---- From .ics to Graph


def pattern_of(rule, first):
    parts = dict(part.split("=", 1) for part in rule.upper().split(";") if part)
    freq, days = parts.pop("FREQ", ""), parts.pop("BYDAY", "")
    pattern = {"interval": int(parts.pop("INTERVAL", 1))}
    names = {short: name for name, short in DAYS.items()}
    place = parts.pop("BYSETPOS", None)
    single = re.fullmatch(r"([+-]?\d)([A-Z]{2})", days)
    if single:
        place, days = single[1], single[2]
    if days and not all(day in names for day in days.split(",")):
        raise Unlike
    week = [names[day] for day in days.split(",")] if days else []
    month, date = int(parts.pop("BYMONTH", first.month)), int(parts.pop("BYMONTHDAY", first.day))
    start_of_week = parts.pop("WKST", None)
    if freq == "DAILY" and not week and not place:
        pattern["type"] = "daily"
    elif freq == "WEEKLY" and not place:
        pattern |= {"type": "weekly", "daysOfWeek": week or [names[list(DAYS.values())[(first.weekday() + 1) % 7]]], "firstDayOfWeek": names.get(start_of_week or "MO", "monday")}
    elif freq in ("MONTHLY", "YEARLY") and week and place and int(place) in PLACES.values():
        pattern |= {"type": "relative" + freq.capitalize(), "daysOfWeek": week, "index": next(name for name, number in PLACES.items() if number == int(place))}
    elif freq in ("MONTHLY", "YEARLY") and not week and not place and 1 <= date <= 31:
        pattern |= {"type": "absolute" + freq.capitalize(), "dayOfMonth": date}
    else:
        raise Unlike
    if freq == "YEARLY":
        pattern["month"] = month
    span = {"type": "noEnd", "startDate": f"{first:%Y-%m-%d}"}
    return pattern, span, parts


def payload(text):
    """The main event of a file the way Graph takes it."""
    main = ics.main_event(text)
    if main is None:
        raise Unlike
    lines, alarms = main
    own = [p for p in map(ics.split_line, lines) if p]
    one = {name: (params, value) for name, params, value in reversed(own)}

    def words(name):
        return ics.unescape(one[name][1]).strip() if name in one else ""

    def when(name):
        params, value = one[name]
        whole = "T" not in value
        start = datetime.strptime(value.rstrip("Zz"), "%Y%m%d" if whole else "%Y%m%dT%H%M%S")
        zone = "UTC" if whole or value[-1] in "Zz" else ics.known_zone(params.get("TZID", "")) or getattr(events.LOCAL, "key", "UTC")
        return start, zone, whole

    start, zone, whole = when("DTSTART")
    end = when("DTEND")[0] if "DTEND" in one else start + (timedelta(days=1) if whole else timedelta())
    end_zone = when("DTEND")[1] if "DTEND" in one else zone
    notes, link = words("DESCRIPTION"), words("URL")
    if link and link not in notes:
        notes = (notes + "\n\n" + link).strip()  # there is no field for it there
    result = {
        "subject": words("SUMMARY"), "location": {"displayName": words("LOCATION")}, "body": {"contentType": "text", "content": notes},
        "isAllDay": whole, "start": {"dateTime": f"{start:%Y-%m-%dT%H:%M:%S}", "timeZone": zone}, "end": {"dateTime": f"{end:%Y-%m-%dT%H:%M:%S}", "timeZone": end_zone},
        "showAs": "free" if words("TRANSP").upper() == "TRANSPARENT" else "busy", "sensitivity": "private" if words("CLASS").upper() == "PRIVATE" else "normal",
        "recurrence": None,
    }
    if "RRULE" in one:
        pattern, span, rest = pattern_of(one["RRULE"][1], start)
        if "COUNT" in rest:
            span |= {"type": "numbered", "numberOfOccurrences": int(rest.pop("COUNT"))}
        elif "UNTIL" in rest:
            until = rest.pop("UNTIL")
            last = datetime.strptime(until[:15].rstrip("Z"), "%Y%m%dT%H%M%S" if "T" in until else "%Y%m%d")
            if until.endswith("Z") and zone != "UTC":
                last = last.replace(tzinfo=UTC).astimezone(ZoneInfo(zone))
            span |= {"type": "endDate", "endDate": f"{last:%Y-%m-%d}"}
        if rest:
            raise Unlike
        result["recurrence"] = {"pattern": pattern, "range": span}
    # One reminder is all it has: the last one before the start.
    offsets = [ics.duration(p[2]) for p in map(ics.split_line, alarms) if p and p[0] == "TRIGGER" and re.match(r"[+-]?P", p[2])]
    minutes = sorted((-int(o.total_seconds()) // 60 for o in offsets), key=lambda m: (m < 0, abs(m)))
    result["isReminderOn"] = bool(minutes)
    result["reminderMinutesBeforeStart"] = minutes[0] if minutes else 0
    organizer, guests = ics.people(lines)
    result["attendees"] = [{"emailAddress": {"address": g["email"]}, "type": "required"} for g in guests if g["email"].lower() != organizer.lower()]
    return result


def difference(old, new):
    """Only what changed, so a text with formatting or an answer of a guest stays."""
    changed = {key: value for key, value in new.items() if value != old[key]}
    if {"start", "end", "isAllDay"} & changed.keys():
        changed |= {key: new[key] for key in ("start", "end", "isAllDay")}
        if new["recurrence"]:
            changed["recurrence"] = new["recurrence"]
    if {"isReminderOn", "reminderMinutesBeforeStart"} & changed.keys():
        changed |= {key: new[key] for key in ("isReminderOn", "reminderMinutesBeforeStart")}
    return changed


# ---- Both ways


def notes_file(cal_id):
    return store.STATE / "graph" / f"{cal_id}.json"


def read_folder(folder):
    """{uid: (path, text)}, with line ends as they are."""
    found = {}
    for path in folder.glob("*.ics"):
        text = path.read_bytes().decode("utf-8", "replace")
        uid = next((line[4:].strip() for line in ics.unfold(text) if line.startswith("UID:")), None)
        if uid:
            found[uid] = path, text
    return found


def graph_id(text):
    return next((line[11:].strip() for line in ics.unfold(text) if line.startswith("X-GRAPH-ID:")), "")


def with_id(text, identity):
    lines = ics.unfold(text)
    at = next(i for i, line in enumerate(lines) if line.strip().upper() == "BEGIN:VEVENT")
    return edit.join(lines[:at + 1] + [f"X-GRAPH-ID:{identity}"] + lines[at + 1:])


def push(session, entry, local, notes, remote, save, dropped):
    """Send what changed here. ({uid} the server would not take, {uid} new there, whether anything was sent).
    dropped gets the uids of changes given up because the event changed there as well."""
    failed, made, sent = set(), set(), False
    here = {entry_["id"]: entry_ for entry_ in remote.values()}

    def same(there, note):
        """Its etag also moves when Microsoft only tidies up, so what it says counts."""
        return there is not None and (there["etag"] == note["etag"] or there["text"] == note["text"])

    def send(method, url, **more):
        nonlocal sent
        status, answer = ask(session, method, url, **more)
        sent = sent or status < 300
        return status, answer

    for uid, (path, text) in local.items():
        note, identity = notes.get(uid), graph_id(text)
        if note and note["text"] == text or identity and not note:
            continue  # as it was, or nothing to compare it with: the server's stays
        try:
            now = payload(text)
            if not identity:
                # Asked again after a lost answer, Graph knows it by the transactionId.
                body = {key: value for key, value in now.items() if value not in (None, [])} | {"transactionId": uid}
                status, answer = send("POST", f"{ROOT}/{quote(entry['graphId'], safe='')}/events", json=body)
                if status not in (200, 201) or not answer.get("id"):
                    failed.add(uid)
                    continue
                text = with_id(text, answer["id"])
                edit.write(path, text)
                made.add(uid)
                notes[uid] = {"id": answer["id"], "etag": answer.get("@odata.etag", ""), "text": text}
            else:
                there = here.get(identity)
                if not same(there, note):
                    dropped.add(uid)
                    continue  # changed or gone there as well
                changed = difference(payload(note["text"]), now)
                if changed:
                    status, answer = send("PATCH", f"{ME}/events/{quote(identity, safe='')}", json=changed, headers={"If-Match": there["etag"]})
                    if status in (404, 412):
                        dropped.add(uid)
                        continue
                    if status != 200:
                        failed.add(uid)
                        continue
                    note["etag"] = answer.get("@odata.etag", "")
                note["text"] = text
        except (Unlike, ValueError, KeyError, StopIteration):
            failed.add(uid)
            continue
        save()
    for uid in set(notes) - set(local):
        there = here.get(notes[uid]["id"])
        if same(there, notes[uid]):
            status, _ = send("DELETE", f"{ME}/events/{quote(there['id'], safe='')}", headers={"If-Match": there["etag"]})
            if status not in (204, 404, 412):
                raise Trouble("server")
            if status == 412:
                dropped.add(uid)
        elif there is not None:
            dropped.add(uid)
        del notes[uid]
        save()
    return failed, made, sent


def reply(entry, token, uid, text, answer):
    """Answer an invitation; Graph writes to the organizer. What was declined it takes out of the calendar."""
    identity = graph_id(text) or store.read_json(notes_file(entry["id"]), {}).get(uid, {}).get("id", "")
    if not identity:
        raise Trouble("server")
    word = {"ACCEPTED": "accept", "TENTATIVE": "tentativelyAccept", "DECLINED": "decline"}[answer]
    with open_session(token) as session:
        status, _ = ask(session, "POST", f"{ME}/events/{quote(identity, safe='')}/{word}", json={"sendResponse": True})
    if status not in (200, 202, 204):
        raise Trouble("server")


def sync(entry, token, emptied=False, dropped=None):
    """ok, password, network or server. Local files stay as they are unless all of it came."""
    folder, file = store.calendar_folder(entry["id"]), notes_file(entry["id"])
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    (folder / "calendar.ics").unlink(missing_ok=True)  # how it was kept while it was read only
    notes, local = store.read_json(file, {}), read_folder(folder)
    dropped = set() if dropped is None else dropped
    if notes and not local and not emptied:
        notes = {}  # the files were lost, which is no wish to delete everything
    me = entry.get("address") or entry["user"]
    names = {note["id"]: uid for uid, note in notes.items()} | {graph_id(text): uid for uid, (_, text) in local.items() if graph_id(text)}

    def save():
        store.write_json(file, notes)

    def texts():
        return [note["text"] for note in notes.values()] + [text for _, text in local.values()]

    try:
        with open_session(token) as session:
            remote, failed, made = fetch(session, entry, names, me, texts()), set(), set()
            if entry.get("sendChanges") is True:
                failed, made, sent = push(session, entry, local, notes, remote, save, dropped)
                if sent:
                    names |= {note["id"]: uid for uid, note in notes.items()}
                    remote = fetch(session, entry, names, me, texts())
    except Trouble as reason:
        return str(reason)
    except (KeyError, ValueError, TypeError, AttributeError):
        return "server"
    local = read_folder(folder)
    kept = failed | (made - remote.keys())  # a new one may take a moment to be listed
    for uid, there in remote.items():
        if uid not in failed and (uid not in local or local[uid][1] != there["text"]):
            edit.write(local[uid][0] if uid in local else folder / f"{uid}.ics", there["text"])
    for uid, (path, _) in local.items():
        if uid not in remote and uid not in kept:
            path.unlink()
    # What was refused keeps its old note, so it counts as changed the next time too.
    notes = remote | {uid: notes[uid] for uid in kept if uid in notes}
    save()
    return "server" if failed else "ok"
