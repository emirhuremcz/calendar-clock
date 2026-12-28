#!/usr/bin/python3
"""Calendar Clock from the command line: read, add, change and delete events.

A thin layer over the scripts the clock itself runs, with the same accounts and
the same rules. COMMAND.md has all of it with examples.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
WAIT = 60  # seconds for a sync that is under way already
REPEATS = ("daily", "weekly", "monthly", "yearly")


class Trouble(Exception):
    """(code, text); the codes are those of the scripts."""

    def __init__(self, code, text=""):
        super().__init__(code)
        self.code, self.text = code, text or message(code)


def message(code):
    if code == "google-guests":
        return "Google is told of an event with guests at once, so --no-sync cannot hold it back. Nothing was changed."
    if code == "dropped":
        return "The event was changed or deleted on the server meanwhile, so this change was not kept."
    texts = json.loads((HERE / "i18n/en.json").read_text(encoding="utf-8"))
    return texts.get(f"error.{code}", texts["error.failed"]) + (" (--notify)" if code == "ask-guests" else "")


def run(script, *arguments, fields=None):
    """The JSON answer of one of the scripts. What was typed goes through stdin, as in the clock."""
    done = subprocess.run([sys.executable, "-B", str(HERE / script), *arguments], input=json.dumps(fields or {}) + "\n",
                          stdout=subprocess.PIPE, text=True, check=False)
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        raise Trouble("failed") from None
    if answer.get("error"):
        code = answer["error"]
        raise Trouble(code, code if " " in code else "")
    return answer


# ---- What was typed


def when(value, base=None):
    """A date for a whole day, a datetime for a time. A time alone falls on the base day."""
    text = value.strip().lower()
    found = re.fullmatch(r"(today|tomorrow|\d{4}-\d\d-\d\d)?(?:(?:^|t|\s+)(\d{1,2}:\d\d))?", text)
    if not text or not found:
        raise Trouble("bad-time", f"Not a date or time: {value}")
    day, clock = found.groups()
    try:
        if day in ("today", "tomorrow"):
            day = date.today() + timedelta(days=day == "tomorrow")
        else:
            day = date.fromisoformat(day) if day else base or date.today()
        return datetime.combine(day, datetime.strptime(clock, "%H:%M").time()) if clock else day
    except ValueError:
        raise Trouble("bad-time", f"Not a date or time: {value}") from None


def day_only(value):
    found = when(value)
    if isinstance(found, datetime):
        raise Trouble("bad-time", f"Only a date goes here: {value}")
    return found


def times(start, end, old=None):
    """The three time fields. Without an end the event keeps its length, or gets an hour or a day."""
    before = [when(old[name]) for name in ("start", "end")] if old else None
    if start:
        first = when(start, before[0].date() if before and not old["allDay"] else before[0] if before else None)
    else:
        first = before[0]
    whole = not isinstance(first, datetime)
    if end:
        last = when(end, first if whole else first.date())
        if isinstance(last, datetime) == whole:
            raise Trouble("bad-time", "Start and end must both be dates, or both have a time")
    elif before and old["allDay"] == whole:
        last = first + (before[1] - before[0])
    else:
        last = first if whole else first + timedelta(hours=1)
    form = "%Y-%m-%d" if whole else "%Y-%m-%dT%H:%M"
    return {"allDay": whole, "start": first.strftime(form), "end": last.strftime(form)}


def reminder(value, whole):
    """Minutes before the start; a time of day, for whole days, comes after it."""
    clock = re.fullmatch(r"(\d{1,2}):(\d\d)", value)
    if clock and whole and int(clock[1]) < 24 and int(clock[2]) < 60:
        return -(int(clock[1]) * 60 + int(clock[2]))
    length = re.fullmatch(r"(\d{1,5})([mhd]?)", value)
    if not length:
        raise Trouble("bad-reminder", f"Not a reminder: {value}. Use 15m, 2h, 1d, or 09:00 for a whole day.")
    return int(length[1]) * {"": 1, "m": 1, "h": 60, "d": 1440}[length[2]]


def rule(repeat, until):
    if repeat is None:
        if until:
            raise Trouble("bad-repeat", "--until needs --repeat")
        return None
    if repeat == "none":
        if until:
            raise Trouble("bad-repeat", "--until needs a repeat")
        return ""
    text = f"FREQ={repeat.upper()}" if repeat.lower() in REPEATS else repeat.upper().removeprefix("RRULE:")
    if until:
        if re.search(r"(UNTIL|COUNT)=", text):
            raise Trouble("bad-repeat", "The rule already says when it ends")
        text += f";UNTIL={day_only(until):%Y%m%d}"
    return text


def fields_of(args, old=None):
    """Only what was given, so that a change leaves the rest alone."""
    fields = {}
    for name, field in (("title", "title"), ("location", "location"), ("notes", "description"), ("url", "url")):
        if getattr(args, name) is not None:
            fields[field] = getattr(args, name)
    if args.start or args.end:
        fields |= times(args.start, args.end, old)
    whole = fields.get("allDay", old["allDay"] if old else False)
    repeat = rule(args.repeat, args.until)
    if repeat is not None:
        fields["rrule"] = repeat
    if args.remind:
        fields["reminders"] = [] if args.remind == ["none"] else [reminder(value, whole) for value in args.remind]
    if args.guest:
        fields["guests"] = [] if args.guest == ["none"] else args.guest
    if args.busy is not None:
        fields["busy"] = args.busy
    if args.private is not None:
        fields["private"] = args.private
    if not fields:
        raise Trouble("nothing", "Nothing to change was given")
    return fields | how(args)


def how(args):
    """What edit.py has to know besides the event itself."""
    return ({"notify": True} if args.notify else {}) | ({"local": True} if args.no_sync else {})


# ---- Calendars


def calendars():
    import events
    return events.overview()


def pick(wanted, known):
    """A calendar by its id, or by its name where only one has it."""
    found = [c for c in known if c["id"] == wanted] or [c for c in known if c["name"].casefold() == wanted.casefold()]
    if not found:
        raise Trouble("no-such-calendar", f"No calendar is called {wanted}. See: calendar-clock calendars")
    if len(found) > 1:
        raise Trouble("many-calendars", f"More than one calendar is called {wanted}. Use an id: " + ", ".join(c["id"] for c in found))
    return found[0]


def target(wanted):
    """The calendar to write to."""
    known = calendars()
    found = pick(wanted, known) if wanted else next((c for c in known if c["isDefault"]), None)
    if not found:
        raise Trouble("read-only", "There is no calendar to write to")
    if not found["enabled"]:
        raise Trouble("read-only", f"{found['name']} is switched off")
    if not found["canWrite"]:
        raise Trouble("read-only", f"{found['name']} is read only, or has not been synced yet")
    return found


def send(cal_id):
    """Sync one calendar; whether the change is on the server now."""
    import store
    until = time.monotonic() + WAIT
    while True:
        done = subprocess.run([sys.executable, "-B", str(HERE / "sync.py"), "--only", cal_id], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, text=True, check=False)
        try:
            skipped = json.loads(done.stdout)["skipped"]
        except (ValueError, KeyError):
            return False
        if not skipped or time.monotonic() > until:
            return not store.load_state().get(cal_id, {}).get("pending")
        time.sleep(0.5)


# ---- Commands. Each returns (answer for --json, lines for people, exit code).


def plain(value):
    """Titles come from other people too; nothing in them may steer the terminal."""
    return "".join(c if c.isprintable() else " " for c in str(value)).strip()


def do_calendars(args):
    known = calendars()
    lines = [f"{'*' if c['isDefault'] else ' '} {plain(c['name'])}  ({plain(c['account'])}, "
             f"{'off' if not c['enabled'] else 'read and write' if c['canWrite'] else 'read only'})  {c['id']}" for c in known]
    return {"error": "", "calendars": known}, lines or ["No calendars yet"], 0


def do_list(args):
    first = day_only(args.first) if args.first else date.today()
    last = day_only(args.last) if args.last else first
    if last < first or (last - first).days > 800:
        raise Trouble("bad-time", "The last day must follow the first, by 800 days at most")
    answer = run("events.py", first.isoformat(), last.isoformat())
    names, found = {c["id"]: c["name"] for c in answer["all"]}, answer["events"]
    if args.calendar:
        wanted = pick(args.calendar, answer["all"])["id"]
        found = [e for e in found if e["calendar"] == wanted]
    lines, day = [], None
    for event in found:
        event["calendarName"] = names.get(event["calendar"], "")
        begins = max(event["firstDay"], first.isoformat())
        if begins != day:
            day = begins
            lines.append(f"{date.fromisoformat(day):%A} {day}")
        clock = "all day" if event["allDay"] else f"{event['startTime']}-{event['endTime']}"
        span = f" (until {event['lastDay']})" if event["lastDay"] > begins else ""
        place = f", {plain(event['location'])}" if event["location"] else ""
        lines.append(f"  {clock:<11}  {plain(event['title'])}{place}{span}  [{plain(event['calendarName'])}]")
        if args.ids:
            lines.append(f"               {event['calendar']} {plain(event['uid'])}")
    if answer["failed"]:
        print(f"{answer['failed']} events could not be read", file=sys.stderr)
    return {"error": "", "events": found, "failed": answer["failed"]}, lines or ["No events"], 0


def do_get(args):
    event = run("events.py", "show", pick(args.calendar, calendars())["id"], args.uid)
    lines = []
    for name, value in event.items():
        if name == "guests":
            value = ", ".join(guest["email"] for guest in value)
        elif isinstance(value, list):
            value = ", ".join(map(str, value))
        elif isinstance(value, bool):
            value = "yes" if value else "no"
        if value != "":
            lines.append(f"{name}: " + "\n  ".join(map(plain, str(value).split("\n"))))
    return event, lines, 0


def finish(args, cal, uid, done):
    sent = not args.no_sync and send(cal["id"])
    if not args.no_sync:
        import store
        if uid in store.load_state().get(cal["id"], {}).get("dropped", []):
            raise Trouble("dropped")
    state = "" if sent else ", waiting to be sent"
    return {"error": "", "calendar": cal["id"], "uid": uid, "sent": sent}, [f"{done} in {plain(cal['name'])}{state}", f"{cal['id']} {uid}"], 0


def do_add(args):
    fields = {"busy": True} | fields_of(args)
    cal = target(args.calendar)
    if fields.get("guests") and not cal["canInvite"]:
        raise Trouble("no-invites")
    return finish(args, cal, run("edit.py", "create", cal["id"], fields=fields)["uid"], "Added")


def do_edit(args):
    cal = target(args.calendar)
    old = run("events.py", "show", cal["id"], args.uid)
    if old["locked"]:
        raise Trouble(old["locked"])
    fields = fields_of(args, old)
    if old["timesLocked"] and {"start", "rrule"} & fields.keys():
        raise Trouble("has-exceptions")
    run("edit.py", "update", cal["id"], args.uid, fields=fields)
    return finish(args, cal, args.uid, "Changed")


def do_delete(args):
    cal = target(args.calendar)
    run("edit.py", "delete", cal["id"], args.uid, fields=how(args))
    return finish(args, cal, args.uid, "Deleted")


def do_sync(args):
    answer = run("sync.py")
    names = {c["id"]: c for c in calendars()}
    state = {key: value.get("status", "ok") for key, value in answer["calendars"].items() if key in names and names[key]["enabled"]}
    bad = [key for key, status in state.items() if status != "ok"]
    lines = [f"{plain(names[key]['name'])}: {state[key]}" for key in bad]
    if answer["skipped"] and state:
        lines.append("Another sync is under way")
    return {"error": "", "skipped": answer["skipped"], "calendars": state}, lines or ["Everything is up to date"], 1 if bad else 0


def parser():
    top = argparse.ArgumentParser(prog="calendar-clock", description="Your calendars from the command line.", allow_abbrev=False,
                                  epilog="calendar-clock COMMAND --help tells the options of one command. CALENDAR is a name or an id.")
    commands = top.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name, run_it, text):
        made = commands.add_parser(name, help=text, description=text, allow_abbrev=False)
        made.set_defaults(run=run_it)
        made.add_argument("--json", action="store_true", help="answer in JSON, for programs")
        return made

    def writes(made):
        made.add_argument("--notify", action="store_true", help="let the server write to the guests; needed when there are any")
        made.add_argument("--no-sync", action="store_true", help="do not send now; the next sync does. Refused for an event with guests in a Google calendar")

    def options(made, new):
        made.add_argument("--start", metavar="WHEN", required=new, help='2026-12-28T10:00, "tomorrow 10:00" or 10:00; a date alone is a whole day')
        made.add_argument("--end", metavar="WHEN", help="the same; for whole days the last day. Without it an hour, a day, or the length it had")
        made.add_argument("--location")
        made.add_argument("--notes")
        made.add_argument("--url")
        made.add_argument("--repeat", metavar="RULE", help="daily, weekly, monthly, yearly, none, or an RRULE such as FREQ=WEEKLY;BYDAY=MO,WE")
        made.add_argument("--until", metavar="DATE", help="the last day of the repeat")
        made.add_argument("--remind", metavar="TIME", action="append", help="15m, 2h or 1d before; 09:00 on a whole day itself; none. Can be repeated")
        made.add_argument("--guest", metavar="EMAIL", action="append", help="can be repeated; the list replaces the old one; none removes all")
        shown = made.add_mutually_exclusive_group()
        shown.add_argument("--busy", action="store_true", default=None)
        shown.add_argument("--free", action="store_false", dest="busy")
        seen = made.add_mutually_exclusive_group()
        seen.add_argument("--private", action="store_true", default=None)
        seen.add_argument("--public", action="store_false", dest="private")
        writes(made)

    command("calendars", do_calendars, "the calendars; * is the default for new events")
    made = command("list", do_list, "events from FIRST to LAST, today without them")
    made.add_argument("first", metavar="FIRST", nargs="?")
    made.add_argument("last", metavar="LAST", nargs="?")
    made.add_argument("--calendar", help="only this one")
    made.add_argument("--ids", action="store_true", help="also CALENDAR and UID, for get, edit and delete")
    made = command("get", do_get, "everything about one event")
    made.add_argument("calendar", metavar="CALENDAR")
    made.add_argument("uid", metavar="UID")
    made = command("add", do_add, "a new event")
    made.add_argument("title", metavar="TITLE")
    made.add_argument("--calendar", help="instead of the default one")
    options(made, True)
    made = command("edit", do_edit, "change an event, a repeating one as a whole; only what is given changes")
    made.add_argument("calendar", metavar="CALENDAR")
    made.add_argument("uid", metavar="UID")
    made.add_argument("--title")
    options(made, False)
    made = command("delete", do_delete, "delete an event, a repeating one as a whole")
    made.add_argument("calendar", metavar="CALENDAR")
    made.add_argument("uid", metavar="UID")
    writes(made)
    command("sync", do_sync, "bring all calendars up to date")
    return top


def main(argv):
    args = parser().parse_args(argv[1:])
    try:
        answer, lines, code = args.run(args)
    except Trouble as trouble:
        if args.json:
            print(json.dumps({"error": trouble.code, "message": trouble.text}, ensure_ascii=False))
        else:
            print(f"calendar-clock: {trouble.text}", file=sys.stderr)
        return 1
    print(json.dumps(answer, ensure_ascii=False) if args.json else "\n".join(lines))
    return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except ImportError as missing:
        print(f"calendar-clock: {missing.name} is not installed", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
