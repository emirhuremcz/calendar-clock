"""Read .ics files into the same items events.py makes of Thunderbird's rows."""

import hashlib
import io
import html
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from dateutil import tz as dateutil_tz

UTC = timezone.utc
EPOCH = datetime(1970, 1, 1)
MAX_FILE = 20_000_000

# Zones a file defines for itself under a name this computer does not know.
OWN_ZONES = {}


def unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def split_line(line):
    """NAME;PARAM="a:b":value as (name, {param: value}, value)."""
    match = re.match(r'([^:;"]+)((?:;[^=:;"]+=(?:"[^"]*"|[^:;"]*)(?:,(?:"[^"]*"|[^:;"]*))*)*):(.*)$', line, re.S)
    if not match:
        return None
    params = {}
    for name, value in re.findall(r';([^=:;"]+)=((?:"[^"]*"|[^:;"]*)(?:,(?:"[^"]*"|[^:;"]*))*)', match[2]):
        params[name.upper()] = value.strip('"')
    return match[1].upper(), params, match[3]


def unescape(value):
    return re.sub(r"\\(.)", lambda m: "\n" if m[1] in "nN" else m[1], value, flags=re.S)


def duration(value):
    match = re.fullmatch(r"([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value.strip())
    if not match:
        raise ValueError("bad duration")
    weeks, days, hours, minutes, seconds = (int(part or 0) for part in match.groups()[1:])
    length = timedelta(weeks=weeks, days=days, hours=hours, minutes=minutes, seconds=seconds)
    return -length if match[1] == "-" else length


def known_zone(name):
    """The usual name of a zone, also for ones like /mozilla.org/x/Europe/Prague."""
    parts = name.strip("/").split("/")
    for start in range(len(parts)):
        candidate = "/".join(parts[start:])
        try:
            ZoneInfo(candidate)
            return candidate
        except (KeyError, ValueError, OSError):
            continue
    return None


def zone_names(lines):
    """{TZID in the file: name events.zone() understands}"""
    names, block = {}, None
    for line in lines:
        upper = line.strip().upper()
        if upper == "BEGIN:VTIMEZONE":
            block = []
        if block is not None:
            block.append(line)
        if upper == "END:VTIMEZONE":
            tzid = next((p[2] for p in map(split_line, block) if p and p[0] == "TZID"), "")
            known = known_zone(tzid)
            if known is None and tzid:
                text = "\r\n".join(block)
                known = "own:" + hashlib.sha256(text.encode()).hexdigest()[:16]
                if known not in OWN_ZONES:
                    try:
                        OWN_ZONES[known] = dateutil_tz.tzical(io.StringIO(text)).get()
                    except (ValueError, AttributeError):
                        known = None
            names[tzid] = known or "floating"
            block = None
    return names


def stamp(value, params, names):
    """(microseconds, zone name, is a date) the way Thunderbird stores them."""
    value = value.strip()
    if "T" not in value.upper():
        return micro(datetime.strptime(value, "%Y%m%d")), "floating", True
    moment = datetime.strptime(value.rstrip("Zz"), "%Y%m%dT%H%M%S")
    if value[-1] in "Zz":
        return micro(moment), "UTC", False
    name = resolve(params.get("TZID"), names)
    if name == "floating":
        return micro(moment), name, False
    zone = UTC if name == "UTC" else OWN_ZONES.get(name) or ZoneInfo(name)
    return micro(moment.replace(tzinfo=zone).astimezone(UTC).replace(tzinfo=None)), name, False


def resolve(tzid, names):
    if not tzid:
        return "floating"
    return names.get(tzid) or known_zone(tzid) or "floating"


def micro(naive):
    return (naive - EPOCH) // timedelta(microseconds=1)


def read_alarm(lines, length):
    """{"offset": seconds from the start} or {"at": seconds since the epoch}."""
    parts = {p[0]: p for p in map(split_line, lines) if p}
    if "TRIGGER" not in parts or parts.get("ACTION", ("", {}, ""))[2].strip().upper() == "NONE":
        return None
    _, params, value = parts["TRIGGER"]
    try:
        if params.get("VALUE", "").upper() == "DATE-TIME" or not re.match(r"[+-]?P", value.strip()):
            return {"at": stamp(value, params, {})[0] // 1_000_000}
        offset = int(duration(value).total_seconds())
    except ValueError:
        return None
    return {"offset": offset + (length if params.get("RELATED", "").upper() == "END" else 0)}


def address(value):
    return re.sub(r"(?i)^\s*mailto:", "", value).strip()


def people(lines):
    """(organizer, [{"email", "answer"}]) from ORGANIZER and ATTENDEE lines."""
    organizer, guests = "", []
    for parts in filter(None, map(split_line, lines)):
        if parts[0] == "ORGANIZER":
            organizer = address(parts[2])
        elif parts[0] == "ATTENDEE":
            guests.append({"email": address(parts[2]), "answer": parts[1].get("PARTSTAT", "NEEDS-ACTION").upper()})
    return organizer, guests


# Where online meetings are, so that a link in a description can be told from any other.
MEETING = re.compile(r"https://(?:[\w-]+\.)*(?:zoom\.us/(?:j|w|s|my)/|zoomgov\.com/j/|meet\.google\.com/[a-z]|teams\.microsoft\.com/(?:l/meetup-join|meet)/"
                     r"|teams\.live\.com/meet/|webex\.com/|whereby\.com/|meet\.jit\.si/|kmeet\.infomaniak\.com/)[^\s\"'<>\\)\]]*", re.I)
CONFERENCES = ("CONFERENCE", "X-GOOGLE-CONFERENCE", "X-MICROSOFT-SKYPETEAMSMEETINGURL", "X-MICROSOFT-ONLINEMEETINGEXTERNALLINK")


def meeting(item):
    """The address of an event's online meeting, or ""."""
    named = str(item.get("conference") or "")
    if re.fullmatch(r"https://[^\s\"'<>\\]+", named):
        return named
    for field in ("url", "location", "description"):
        found = MEETING.search(str(item.get(field) or "")[:50_000])
        if found:
            return html.unescape(found[0]).rstrip(".,;")
    return ""


def main_event(text):
    """(its own lines, the lines of its alarms) of the one event that is not a changed day, or None."""
    found, own, alarms, inside, depth = [], [], [], False, 0
    for line in unfold(text):
        upper = line.strip().upper()
        if upper == "BEGIN:VEVENT":
            own, alarms, inside, depth = [], [], True, 0
        elif upper == "END:VEVENT":
            if not any(re.match(r"RECURRENCE-ID[:;]", part, re.I) for part in own):
                found.append((own, alarms))
            inside = False
        elif inside:
            depth += upper.startswith("BEGIN:")
            (alarms if depth else own).append(line)
            depth -= upper.startswith("END:")
    return found[0] if len(found) == 1 else None


def read_event(lines, names, calendar, alarms=()):
    single, rules = {}, []
    for line in lines:
        parts = split_line(line)
        if not parts:
            continue
        name, params, value = parts
        if name in ("RRULE", "EXRULE"):
            rules.append(f"{name}:{value.strip()}")
        elif name in ("EXDATE", "RDATE"):
            zone = resolve(params.get("TZID"), names)
            rules.append(name + (f";TZID={zone}" if zone != "floating" else "") + ":" + value.strip())
        else:
            single.setdefault(name, (value, params))
    start, tz, all_day = stamp(*single["DTSTART"], names)
    end_tz = tz
    if "DTEND" in single:
        end, end_tz, _ = stamp(*single["DTEND"], names)
    elif "DURATION" in single:
        end = start + duration(single["DURATION"][0]) // timedelta(microseconds=1)
    else:
        end = start + (86_400_000_000 if all_day else 0)
    recurrence_id = recurrence_tz = None
    if "RECURRENCE-ID" in single:
        recurrence_id, recurrence_tz, _ = stamp(*single["RECURRENCE-ID"], names)

    def words(name):
        return unescape(single[name][0]) if name in single else None

    length = (end - start) // 1_000_000
    organizer, guests = people(lines)
    return {
        "alarms": [alarm for alarm in (read_alarm(block, length) for block in alarms) if alarm],
        "busy": single.get("TRANSP", ("", {}))[0].strip().upper() != "TRANSPARENT",
        "private": single.get("CLASS", ("", {}))[0].strip().upper() in ("PRIVATE", "CONFIDENTIAL"),
        "organizer": organizer,
        "guests": guests,
        "calendar": calendar,
        "uid": single.get("UID", ("", {}))[0].strip(),
        "title": words("SUMMARY"),
        "location": words("LOCATION"),
        "description": words("DESCRIPTION"),
        "url": single["URL"][0].strip() if "URL" in single else None,
        "conference": next((single[name][0].strip() for name in CONFERENCES if name in single), None),
        "status": single["STATUS"][0].strip().upper() if "STATUS" in single else None,
        "all_day": all_day,
        "start": start,
        "end": end,
        "tz": tz,
        "end_tz": end_tz,
        "recurrence_id": recurrence_id,
        "recurrence_tz": recurrence_tz,
        "rules": rules,
    }


def read_text(text, calendar):
    """Every VEVENT in one file. Alarms and other parts inside it are skipped."""
    lines = unfold(text.lstrip("\ufeff"))
    names = zone_names(lines)
    items, stack, event, alarms = [], [], [], []
    for line in lines:
        name, _, value = line.strip().partition(":")
        if name.upper() == "BEGIN":
            stack.append(value.upper())
            if value.upper() == "VEVENT":
                event, alarms = [], []
            elif value.upper() == "VALARM":
                alarms.append([])
        elif name.upper() == "END":
            if stack and stack.pop() == "VEVENT":
                items.append(read_event(event, names, calendar, alarms))
        elif stack and stack[-1] == "VEVENT":
            event.append(line)
        elif stack[-2:] == ["VEVENT", "VALARM"]:
            alarms[-1].append(line)
    return items


def read_folder(folder, calendar):
    """(items, how many files could not be read)"""
    items, bad = [], 0
    for path in sorted(folder.glob("*.ics")):
        try:
            if path.stat().st_size > MAX_FILE:
                raise ValueError("too big")
            items += read_text(path.read_text(encoding="utf-8", errors="replace"), calendar)
        except FileNotFoundError:
            continue  # removed by a sync just now
        except (OSError, ValueError, KeyError, OverflowError):
            bad += 1
    return items, bad
