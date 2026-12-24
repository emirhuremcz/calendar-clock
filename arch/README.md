# Calendar Clock on Arch

The calendar of the Omarchy plugin in a window of its own, for KDE, Sway and other Wayland desktops that let programs
place panels (GNOME does not). It takes colors and font from KDE, and light or dark from the others.

## Install

Download the package from [Releases](https://github.com/emirhuremcz/calendar-clock/releases) and install it:

```bash
sudo pacman -U calendar-clock-*-any.pkg.tar.zst
```

Or build it yourself first, from a checkout of this repository and as your own user, with `arch/package .`

Everything it needs comes from the Arch repositories.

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

## Accounts

Click the sliders in the calendar, then **Add account**. The table in the [main README](https://github.com/emirhuremcz/calendar-clock#set-up)
says which one to pick.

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

Dates and times follow `LC_TIME`.

## Remove

```bash
calendar-clock autostart off; calendar-clock stop
sudo pacman -Rs calendar-clock
rm -r ~/.config/calendar-clock ~/.local/share/calendar-clock ~/.local/state/calendar-clock
secret-tool clear service calendar-clock
```

Take the widget off the panel in KDE. Your servers keep everything; let waiting changes sync first, or they are lost.
