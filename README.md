# Calendar Clock

Omarchy's clock, with your calendars in it. It takes the place of the built-in clock, looks the same on the
bar, and adds your events to its popup.

![Agenda, a new event and the accounts](preview.png)

- **Both ways:** Google, Microsoft 365, Nextcloud, and CalDAV servers such as iCloud or Fastmail. ICS links and
  Thunderbird's local calendars can be read.
- **Month, day and agenda:** dots on the days, a tooltip with what is on, a click for the day's list under the month, the right button for a new event, and a table for
  today, 7 or 30 days.
- **Events:** repeats, reminders, location, link, notes, private, and guests suggested from your address book.
- **Invitations and meetings:** accept, maybe or decline in the event, and **Join** for Meet, Teams, Zoom and others.
- **Dates and times** the way your region writes them, picked from a small month and a list, or typed.
- **Works offline:** changes wait and are sent later.
- **Accounts your way:** names, colors, switches, a default calendar and a default address book.
- **From the terminal:** a `calendar-clock` command to read and change events, for scripts and shortcuts. [How to use it](COMMAND.md).
- **Ten languages**, following the one Omarchy is set to.

## Install

Needs Omarchy 4.6 or newer. For Arch, Fedora and Debian without it see [below](#other-systems).

```bash
omarchy pkg add gnome-online-accounts-gtk vdirsyncer python-dateutil python-requests libsecret
omarchy plugin add https://github.com/emirhuremcz/calendar-clock.git --enable
```

Without the packages it still shows the time, and offers to install what is missing under the gear in its popup.

## Set up

Click the clock, then the gear, then **Add account**.

| Account | How |
|---|---|
| Google | Online Accounts > Google |
| Microsoft 365, work or school | Online Accounts > Microsoft 365. Your organisation may have to approve it. |
| Microsoft, private | The same, but turn on **Use Organisation Account**, leave the Client ID empty and enter `consumers` as the Tenant ID. |
| Nextcloud | Online Accounts > Nextcloud |
| iCloud, Fastmail and other CalDAV | Online Accounts > WebDAV, with an app password where the server wants one |
| A shared or public calendar | ICS link, read only |
| Thunderbird | Imports its calendars and the logins of its CalDAV ones |

Accounts already in GNOME Online Accounts with **Calendar** switched on **are added by themselves**. Switch off
Calendar there, or remove the account here, if you do not want one; **Add back** under the gear undoes that. **Contacts**, switched on there too, feeds the
suggestions for guests.

Tried with Google, a private Microsoft account, Nextcloud, Infomaniak and Seznam. The others should work the same way;
please tell if one does not.

## Good to know

- Changing or deleting a repeating event changes the whole series.
- When an event changed here and on the server between two syncs, the server's version stays, and a notification tells you.
- It syncs every ten minutes, when the popup opens and right after a change.
- The server emails guests, not this plugin. You are always asked first.
- An event with guests in a Google calendar goes to Google at once, so that one needs a connection. Its link goes to the
  end of the notes. Google takes at most five reminders for such an event, and none for nine o'clock on the day itself
  of a whole-day event; the form leaves those out and says so.
- Microsoft keeps one reminder for an event, and a link goes to the end of its notes. Its events are shown from one
  year back to two years ahead; one made here for later stays too.
- Reminders stay quiet while Thunderbird is open, so that you do not get them twice.

## Your data

Omarchy plugins run with all of your user's rights, so here is what this one touches:

- **Passwords and sign-ins** are kept by GNOME Online Accounts, or in your keyring for logins imported from
  Thunderbird and for ICS links. They are never written to a file, a log or a command line.
- **It talks to** your calendar and address book servers only, over https. There is no server of ours and no telemetry.
- **On disk**, readable by you alone: settings in `~/.config/calendar-clock`, events in `~/.local/share/calendar-clock`,
  sync state and the names and addresses of your contacts in `~/.local/state/calendar-clock`.
- **Address books** are only read. **Thunderbird's files** are copied and only the copy is read.

## Remove

```bash
omarchy plugin remove io.github.emirhuremcz.calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

The built-in clock comes back. Your servers keep everything. Accounts stay in Online Accounts until you remove them
there. Let waiting changes sync first, or they are lost.

## Other systems

The same calendar in a window of its own, for KDE, Sway and COSMIC on Arch, Fedora and Debian, with a clock for KDE's panel.
**You need a keyring that runs**, or no account can be added; COSMIC on Fedora has one that is switched off.
[Its README](arch/README.md) tells about that first, then how to install it. The Omarchy plugin does not load anything from `arch/`, `rpm/` and `deb/`.

## Help out

Translations are in `i18n/`, one file for each language. Apart from English they have not been checked by native
speakers, so corrections are very welcome.

```bash
for t in tests/test_*.py; do python3 "$t"; done; for t in tests/*.js; do node "$t"; done
```

The tests use made-up accounts and servers. A few are skipped where `qml6`, Quickshell or Omarchy is missing, and say so.
Omarchy's window with real clicks is tried by `arch/test/omarchy`, the other one by `arch/test/run`, on Arch, Fedora and Debian, from the package itself; it needs `podman`. The screens know Omarchy only through `kit/`, and the scripts through
`system.py`.

## License

MIT. Built on the clock of [Omarchy](https://github.com/omacom/omarchy) by David Heinemeier Hansson.
`windows-zones.json` is made from [Unicode CLDR](https://cldr.unicode.org) data, © Unicode, Inc., under the
[Unicode License](https://www.unicode.org/license.txt).
