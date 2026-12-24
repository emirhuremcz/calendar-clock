#!/usr/bin/env python3
"""Send the reminders that are due and say when to be run again.

    reminders.py             {"next": seconds since the epoch, or 0}

While Thunderbird is open it shows its own, so due ones are passed over. The
bars of several screens may all run this: it takes a lock and remembers how
far it got, so each reminder is sent once.
"""

import fcntl
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta

import events
import store
import system
import words

AHEAD = 24 * 3600
LATE = 15 * 60  # an event this far in is no longer worth a reminder


def epoch(day, clock):
    return datetime.fromisoformat(f"{day}T{clock or '00:00'}").replace(tzinfo=events.LOCAL).timestamp()


def plan(found, after, until):
    """[(when, event start, event)] for reminders after `after`, up to `until`."""
    result = []
    for event in found:
        start = epoch(event["firstDay"], event["startTime"])
        for alarm in event["alarms"]:
            if "at" in alarm and event["recurring"]:
                continue  # one fixed moment cannot belong to every repeat
            when = alarm["at"] if "at" in alarm else start + alarm["offset"]
            if after < when <= until:
                result.append((when, start, event))
    return sorted(result, key=lambda entry: entry[:2])


def due_now(planned, now):
    """What to show: after a sleep, nothing that is already over."""
    shown = {}
    for when, start, event in planned:
        limit = start + (24 * 3600 if event["allDay"] else LATE)
        if when <= now and max(limit, when + LATE) > now:
            shown[(event["calendar"], event["uid"], start)] = (start, event)
    return list(shown.values())


def escape(value):
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def message(start, event, now):
    # The body is shown as styled text, so what could be markup is escaped.
    begin, today = datetime.fromtimestamp(start, events.LOCAL), datetime.fromtimestamp(now, events.LOCAL).date()
    distance = (begin.date() - today).days
    day = words.t("today") if distance == 0 else words.t("tomorrow") if distance == 1 else words.day(begin)
    parts = [day if event["allDay"] else f"{day} {words.time(f'{begin:%H:%M}')} – {words.time(event['endTime'])}", event["location"][:120]]
    body = "\n".join(part for part in parts if part)
    return " ".join(event["title"].split())[:120] or words.t("details"), escape(body)


def together(messages):
    """One card for many at once, such as every birthday on the first of January."""
    lines = [f"{escape(title)} · {body.splitlines()[0]}" for title, body in messages[:6]]
    if len(messages) > 6:
        lines.append(words.t("notify.more", len(messages) - 6))
    return words.t("notify.events", count=len(messages)), "\n".join(lines)


def thunderbird_open():
    return any(subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", name], stdout=subprocess.DEVNULL).returncode == 0
               for name in ("thunderbird", "thunderbird-bin"))


def main():
    store.STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(store.STATE / "reminders.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = time.time()
        path = store.STATE / "reminders.json"
        # The first run starts from now. After a long break, one day back is
        # enough, and a clock that was set back must not repeat anything.
        after = min(max(store.read_json(path, {}).get("until", now), now - AHEAD), now)
        calendars, items, _ = events.load_all()
        today = date.fromtimestamp(now)
        # Only events with a reminder, looking ahead for ones that come weeks early.
        items = [item for item in items if item["alarms"] or item["recurrence_id"] is not None]
        found, _ = events.collect(items, calendars, today - timedelta(days=2), today + timedelta(days=62))
        planned = plan(found, after, now + AHEAD)
        due = due_now(planned, now)
        store.write_json(path, {"until": now})
        if due and not thunderbird_open():
            messages = [message(start, event, now) for start, event in due]
            for title, body in messages if len(messages) <= 3 else [together(messages)]:
                system.notify(title, body, stays=True)
    print(json.dumps({"next": next((when for when, _, _ in planned if when > now), 0)}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, events.sqlite3.Error, events.configparser.Error) as error:
        print(f"reminders.py: {type(error).__name__}", file=sys.stderr)
        print(json.dumps({"next": 0}))
        sys.exit(1)
