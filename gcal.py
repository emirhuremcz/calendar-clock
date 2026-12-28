"""Events with guests in a Google calendar, sent through Google's Calendar API.

Everything else goes over CalDAV. Google does not say there whether it writes to
guests, and here it is told to: sendUpdates=all. What was sent comes back with
the next sync, like any change made elsewhere.
"""

import json
import re
import uuid
from datetime import datetime, timedelta
from urllib.parse import quote

import requests

import events
import ics
import online

ROOT = "https://www.googleapis.com/calendar/v3/calendars/"
TIMEOUT = 20
MAX_ANSWER = 5_000_000
LONGEST = 40320  # minutes before the start, and five to an event, is what it takes


class Trouble(Exception):
    """The text is a code for the widget."""


def ask(session, method, url, **more):
    """(status, answer)"""
    try:
        with session.request(method, url, timeout=TIMEOUT, allow_redirects=False, stream=True, **more) as answer:
            status, body = answer.status_code, answer.raw.read(MAX_ANSWER + 1, decode_content=True)
    except (requests.RequestException, OSError):
        raise Trouble("no-answer") from None
    if status == 401:
        raise Trouble("signin-refused")
    if status == 429 or status >= 500:
        raise Trouble("no-answer")
    try:
        return status, json.loads(body) if body else {}
    except ValueError:
        raise Trouble("failed") from None


def done(status, answer):
    if status in (404, 410):
        raise Trouble("not-found")
    if status not in (200, 204):
        raise Trouble("failed")
    return answer


# ---- From .ics to Google


def body(text):
    """The main event of a file the way the API takes it."""
    main = ics.main_event(text)
    if main is None:
        raise Trouble("unusual-event")
    lines, alarms = main
    one = {name: (params, value) for name, params, value in reversed([p for p in map(ics.split_line, lines) if p])}

    def words(name):
        return ics.unescape(one[name][1]).strip() if name in one else ""

    def when(name):
        params, value = one[name]
        if "T" not in value:
            return {"date": f"{datetime.strptime(value, '%Y%m%d'):%Y-%m-%d}", "dateTime": None, "timeZone": None}
        zone = "UTC" if value[-1] in "Zz" else ics.known_zone(params.get("TZID", "")) or getattr(events.LOCAL, "key", "UTC")
        return {"date": None, "dateTime": f"{datetime.strptime(value.rstrip('Zz'), '%Y%m%dT%H%M%S'):%Y-%m-%dT%H:%M:%S}", "timeZone": zone}

    start = when("DTSTART")
    if "DTEND" in one:
        end = when("DTEND")
    elif start["date"]:
        end = start | {"date": f"{datetime.fromisoformat(start['date']) + timedelta(days=1):%Y-%m-%d}"}
    else:
        end = start
    notes, link = words("DESCRIPTION"), words("URL")
    if link and link not in notes:
        notes = (notes + "\n\n" + link).strip()  # there is no field for it there
    offsets = [ics.duration(p[2]) for p in map(ics.split_line, alarms) if p and p[0] == "TRIGGER" and re.match(r"[+-]?P", p[2])]
    return {
        "summary": words("SUMMARY"), "location": words("LOCATION"), "description": notes, "start": start, "end": end,
        "recurrence": [line for line in lines if re.match(r"(RRULE|EXDATE|RDATE)[:;]", line, re.I)],
        "transparency": "transparent" if words("TRANSP").upper() == "TRANSPARENT" else "opaque",
        "visibility": "private" if words("CLASS").upper() == "PRIVATE" else "default",
        "reminders": sorted({-int(o.total_seconds()) // 60 for o in offsets}),
        "guests": [g["email"] for g in ics.people(lines)[1]],
    }


def reminders(minutes):
    if len(minutes) > 5 or not all(0 <= m <= LONGEST for m in minutes):
        raise Trouble("google-reminder")
    return {"useDefault": False, "overrides": [{"method": "popup", "minutes": m} for m in minutes]}


def attendees(guests, there, me, moved):
    """Guests who stay keep what Google knows of them; after a move they are asked again."""
    known = {str(a.get("email", "")).lower(): a for a in there}
    result = [a for a in there if a.get("organizer") or a.get("self") or str(a.get("email", "")).lower() == me.lower()] if guests else []
    mine = {str(a.get("email", "")).lower() for a in result}
    for guest in guests:
        if guest.lower() not in mine:
            result.append(known.get(guest.lower(), {"email": guest}) | ({"responseStatus": "needsAction"} if moved or guest.lower() not in known else {}))
    return result


# ---- Sending


def send(entry, action, uid, old, new):
    """Do it on the server, which writes to the guests. The event's UID."""
    me = events.sender(entry)
    place = f"{ROOT}{quote(me, safe='')}/events"
    tell = {"sendUpdates": "all"}
    try:
        token = online.secret("google", entry["user"])
    except online.SignInError as reason:
        raise Trouble(str(reason)) from None
    with requests.Session() as session:
        session.trust_env = False
        session.headers["Authorization"] = "Bearer " + token
        if action == "create":
            event = body(new)
            identity = uuid.uuid4().hex
            event |= {"id": identity, "attendees": attendees(event.pop("guests"), [], me, False), "reminders": reminders(event["reminders"])}
            for side in ("start", "end"):
                event[side] = {key: value for key, value in event[side].items() if value is not None}
            try:
                answer = done(*ask(session, "POST", place, params=tell, json=event))
            except Trouble as reason:
                if str(reason) != "no-answer":
                    raise
                # It may have arrived all the same; saving again would invite everybody twice.
                status, answer = ask(session, "GET", f"{place}/{identity}")
                if status != 200:
                    raise reason from None
            return str(answer.get("iCalUID") or identity + "@google.com")
        listed = done(*ask(session, "GET", place, params={"iCalUID": uid, "showDeleted": "false"})).get("items") or []
        there = next((e for e in listed if not e.get("recurringEventId")), None)
        if action == "answer":
            there = there or next(iter(listed), None)  # invited to one day of a series only
        if there is None:
            raise Trouble("not-found")
        url = f"{place}/{quote(str(there['id']), safe='')}"
        if action == "answer":
            mine = next((a for a in there.get("attendees") or [] if a.get("self") or str(a.get("email", "")).lower() == me.lower()), None)
            if mine is None:
                raise Trouble("not-found")
            # attendeesOmitted: this says nothing about the other guests.
            done(*ask(session, "PATCH", url, params=tell, json={"attendeesOmitted": True, "attendees": [mine | {"responseStatus": new}]}))
            return uid
        if action == "delete":
            done(*ask(session, "DELETE", url, params=tell))
            return uid
        before, after = body(old), body(new)
        change = {key: value for key, value in after.items() if value != before[key]}
        moved = bool({"start", "end", "recurrence"} & change.keys())
        if moved:
            change |= {"start": after["start"], "end": after["end"]}
        if "reminders" in change:
            change["reminders"] = reminders(after["reminders"])
        if change.pop("guests", None) is not None or moved:
            change["attendees"] = attendees(after["guests"], there.get("attendees") or [], me, moved)
        if change:
            done(*ask(session, "PATCH", url, params=tell, json=change))
        return uid
