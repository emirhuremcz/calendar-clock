# Calendar Clock on Arch, Fedora and Debian

English · [Hrvatski](i18n/README.hr.md) · [Deutsch](i18n/README.de.md) · [Français](i18n/README.fr.md) · [Español](i18n/README.es.md) · [Italiano](i18n/README.it.md) · [Português](i18n/README.pt.md) · [Polski](i18n/README.pl.md) · [Čeština](i18n/README.cs.md) · [Русский](i18n/README.ru.md)

The calendar of the Omarchy plugin in a window of its own, for KDE, Sway, COSMIC and other Wayland desktops that let
programs place panels. **GNOME does not, so it cannot work there.** It takes colors and font from KDE, light, dark
and accent from COSMIC, and light or dark from the others.

## Before you install

**You need a keyring that runs.** It is your system's safe for passwords: programs keep their sign-ins in it, encrypted, and it
opens when you sign in to the computer. GNOME Online Accounts, which signs you in to Google, Microsoft and others, keeps
them there, and so does Calendar Clock. **Without a keyring no account can be added.**

| System | Keyring |
|---|---|
| KDE | runs already |
| COSMIC on Fedora | installed, but switched off |
| Sway and others | often none; install one, such as `gnome-keyring` |

See whether one runs. No answer means that none does:

```bash
busctl --user list | grep org.freedesktop.secrets
```

On COSMIC on Fedora you switch it on yourself. Then restart the computer:

```bash
systemctl --user enable oo7-daemon
```

Calendar Clock never switches it on for you. Bitwarden does not take its place, it uses one itself. KeePassXC can, with its
**Secret Service Integration** switched on, but that was not tried with Calendar Clock.

## Install

On Fedora and Debian, `sha256sum` first checks that the download is the very package of version 2.1.0. If it is not, nothing is
installed.

### Fedora 44 or newer

```bash
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock-2.1.0-1.noarch.rpm
echo '084d67a4f1dcd02310da9e71046e42f6c554314f8db6dbe42bfc44140bc596fc  calendar-clock-2.1.0-1.noarch.rpm' | sha256sum -c &&
  sudo dnf install ./calendar-clock-2.1.0-1.noarch.rpm
```

The package is not signed, so `dnf` says that it skipped that check, and plain `rpm` may refuse it.

### Debian 13 or newer

Debian 13 has Quickshell, which draws the window, in its backports. Skip the first line on newer ones:

```bash
echo 'deb http://deb.debian.org/debian trixie-backports main' | sudo tee /etc/apt/sources.list.d/backports.list
sudo apt update
curl -LO https://github.com/emirhuremcz/calendar-clock/releases/download/v2.1.0/calendar-clock_2.1.0-1_all.deb
echo 'a27eef489eed3e6b29ffb56b0daef4bbbddcad41a9bd689133f4197488a40140  calendar-clock_2.1.0-1_all.deb' | sha256sum -c &&
  sudo apt install ./calendar-clock_2.1.0-1_all.deb
```

**Then sign out and in again**, before you add an account. This may have brought a new keyring, which opens with your
sign-in. If a password still is not saved, sign out and in once more: the first time only creates it.

The same package installs on Ubuntu 26.10, but the window was not tried there. Older ones have no Quickshell.

### Arch

Build the package yourself, as your own user, from the exact commit of version 2.1.0:

```bash
sudo pacman -S --needed base-devel git
git clone https://github.com/emirhuremcz/calendar-clock.git
cd calendar-clock
git checkout --detach bf171cec3a3b44dea109e30b202066172eee4f36
arch/package .
sudo pacman -U calendar-clock-2.1.0-1-any.pkg.tar.zst
```

The package is made only from the files of that commit; nothing else is downloaded to build it. `rpm/package` and
`deb/package` make the other two the same way.

Everything else it needs comes from your system's own repositories.

## KDE

Right-click the clock in the panel, **Show Alternatives**, **Calendar Clock**. Or add it like any other widget. A click
on it opens the calendar beside it. For reminders and syncing from the start of the session:

```bash
calendar-clock autostart on
```

## Sway

In `~/.config/sway/config`:

```
exec calendar-clock start
bindsym $mod+c exec calendar-clock toggle
```

And in waybar's `clock`:

```json
"on-click": "calendar-clock toggle"
```

Reminders need a program that shows notifications, such as `mako`, and sign-ins need a keyring, such as
`gnome-keyring`. Hyprland and others work the same way with their own `exec` and key settings.

## COSMIC

COSMIC's own clock has a month but no accounts or events. This puts Calendar Clock in its place in the panel; `off` instead
of `on` brings COSMIC's back:

```bash
calendar-clock cosmic on
```

A keyboard shortcut for `calendar-clock toggle` can be added in COSMIC's settings. For reminders and syncing from the start of the session:

```bash
calendar-clock autostart on
```

## Accounts

Click the sliders in the calendar, then **Add account**. The table in the [main README](https://github.com/emirhuremcz/calendar-clock#set-up)
says which one to pick.

If the Online Accounts window stays open after you signed in, close it; the calendars then appear by themselves.

## From the terminal

`calendar-clock list`, `add`, `edit` and others read and change events.
[All of it](https://github.com/emirhuremcz/calendar-clock/blob/master/COMMAND.md), with examples.

## Settings

`~/.config/calendar-clock/settings.json`, all optional:

| Name | Values |
|---|---|
| `edge` | `"top"` or `"bottom"` |
| `position` | `"left"`, `"center"` or `"right"` |
| `weekStart` | `0` for Sunday, `1` for Monday |
| `agendaDays` | `1`, `7` or `30`; the calendar writes it when you pick one |
| `theme` | your own look, any of `background`, `foreground`, `accent`, `urgent`, `dark`, `font`, `fontSize`, `radius` and `animations`, such as `{"dark": true, "accent": "#d79921"}` |

Dates and times follow `LC_TIME`.

## Update

Install the newer package the same way. What runs stays the old one until you sign in again, or until:

```bash
calendar-clock stop; calendar-clock start
```

## Remove

```bash
calendar-clock cosmic off; calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock   # Fedora: sudo dnf remove calendar-clock, Debian: sudo apt purge calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

Take the widget off the panel in KDE. Your servers keep everything; let waiting changes sync first, or they are lost.
