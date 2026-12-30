# The `calendar-clock` command

Read, add, change and delete events from a terminal, a script, a shortcut or another program. It uses the accounts set up
in Calendar Clock and keeps to the same rules. There is no server and no open port.

The packages for Arch, Fedora and Debian bring the command. On Omarchy, link it once:

```bash
mkdir -p ~/.local/bin
ln -s ~/.config/omarchy/plugins/io.github.emirhuremcz.calendar-clock/cli.py ~/.local/bin/calendar-clock
```

## Commands

| Command | What it does |
|---|---|
| `calendar-clock calendars` | The calendars, whether each can be written to, and its id. `*` is the default one. |
| `calendar-clock list [FIRST] [LAST]` | Events from the first to the last day; today without them. |
| `calendar-clock get CALENDAR UID` | Everything about one event. |
| `calendar-clock add TITLE --start WHEN [options]` | A new event. |
| `calendar-clock edit CALENDAR UID [options]` | Changes only what is given. |
| `calendar-clock delete CALENDAR UID` | Deletes an event. |
| `calendar-clock sync` | Brings all calendars up to date. |

`CALENDAR` is a name, in upper or lower case, or an id where two calendars share a name. `list --ids` shows the
calendar's id and the event's `UID` under each event. Every command knows `--help`.

## Dates and times

| Written | Means |
|---|---|
| `2026-12-28T10:00` or `"2026-12-28 10:00"` | that day at that time, in your time zone |
| `2026-12-28` | the whole day |
| `today`, `tomorrow`, `"tomorrow 10:00"` | counted from now |
| `10:00` | for `--start` today, or the day the event is on; for `--end` the day it starts |

## Options

For `add` and `edit`:

| Option | Value |
|---|---|
| `--start WHEN` | needed for `add` |
| `--end WHEN` | for whole days the last day, included. Without it: an hour, one day, or with `edit` the length it had |
| `--location`, `--notes`, `--url` | text; `""` removes it |
| `--repeat RULE` | `daily`, `weekly`, `monthly`, `yearly`, `none`, or an RRULE such as `"FREQ=WEEKLY;BYDAY=MO,WE"` |
| `--until DATE` | the last day of the repeat, together with `--repeat` |
| `--remind TIME` | before the start: `15m`, `2h`, `1d`. For a whole day also `09:00`, on the day itself. Can be repeated. `none` removes all |
| `--guest EMAIL` | can be repeated. With `edit` the list replaces the old one; `none` removes all |
| `--busy`, `--free` | how the time shows to others; busy by default |
| `--private`, `--public` | private hides the details in a shared calendar |

Others:

| Option | For | What it does |
|---|---|---|
| `--calendar CALENDAR` | `list`, `add` | only this calendar; or this one instead of the default |
| `--title TEXT` | `edit` | the new title |
| `--ids` | `list` | also shows calendar ids and UIDs |
| `--notify` | `add`, `edit`, `delete` | lets the server write to the guests |
| `--no-sync` | `add`, `edit`, `delete` | keeps the change here until the next sync; good for many changes in a row. Refused for an event with guests in a Google calendar |
| `--json` | all | answers in JSON |

## Examples

```bash
calendar-clock list today 2026-12-31
calendar-clock add "Dentist" --start "tomorrow 10:00" --end 10:30 --remind 1h
calendar-clock add "Holiday" --start 2026-12-28 --end 2026-12-31 --calendar Family --free
calendar-clock add "Stand-up" --start 2027-01-04T09:00 --end 09:15 --repeat "FREQ=WEEKLY;BYDAY=MO,WE" --until 2027-06-30
calendar-clock add "Lunch" --start 2026-12-29T12:00 --guest ana@example.com --notify

calendar-clock list tomorrow --ids
calendar-clock edit Work 5f0c2a7e-… --start 12:00
calendar-clock delete Work 5f0c2a7e-…
```

## In scripts

With `--json` every answer is one line on standard output with `error`, empty when all went well:

```bash
calendar-clock list today --json | jq -r '.events[] | "\(.startTime) \(.title)"'
uid=$(calendar-clock add "Backup" --start 22:00 --json | jq -r .uid)
```

| Command | JSON |
|---|---|
| `calendars` | `calendars`: `id`, `name`, `account`, `isDefault`, `canWrite`, `enabled`, … |
| `list` | `events`: `calendar`, `calendarName`, `uid`, `title`, `allDay`, `firstDay`, `lastDay`, `startTime`, `endTime`, `location`, `description`, `url`, `join`, `recurring`, … |
| `get` | `title`, `start`, `end`, `allDay`, `location`, `description`, `url`, `rrule`, `reminders` (minutes before the start), `guests`, `busy`, `private`, `locked`, … |
| `add`, `edit`, `delete` | `calendar`, `uid`, and `sent`: `false` while the change waits for a sync |
| `sync` | `calendars`: `ok`, or what went wrong, by id |
| when refused | `error`, a short code such as `read-only`, and `message`; `dropped` when the server had something newer |

| Exit code | Means |
|---|---|
| 0 | done; a change is saved, even if it could not be sent yet |
| 1 | refused, or `sync` could not reach every calendar |
| 2 | the command was written wrong; the message is on standard error, without JSON |

## Good to know

- A change is sent at once. Offline it waits and goes with a later sync; only an event with guests in a Google calendar
  needs a connection right away. Google is told of that one at once, so `--no-sync` refuses it and changes nothing.
- A repeating event is changed or deleted as a whole series.
- An event with guests is refused without `--notify`, because the server writes to them as soon as the change arrives.
- When the event changed on the server meanwhile, the server's version stays and the command fails with `dropped`. After
  `--no-sync` a notification says so instead.
- Events others invited you to, read-only calendars and calendars that are switched off cannot be changed.
- There is no reminder unless `--remind` is given.
- The clock shows a change when its popup is opened next, or after its next sync.
