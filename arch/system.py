"""All that the scripts know of the system around them, here Arch, Fedora and Debian. The same names as
in Omarchy's system.py. Uses nothing outside Python itself."""

import os
import platform
import re
import shlex
import shutil
import subprocess

# How each system installs, and what it calls the packages of secret-tool, notify-send and Python's modules.
SYSTEMS = {"arch": ("sudo pacman -S --needed", "libsecret", "libnotify", "python-"),
           "fedora": ("sudo dnf install", "libsecret", "libnotify", "python3-"),
           "debian": ("sudo apt install", "libsecret-tools", "libnotify-bin", "python3-")}


def which_system():
    """The one this is or is made from; Arch where nothing tells."""
    try:
        release = platform.freedesktop_os_release()
    except OSError:
        return "arch"
    return next((name for name in (release["ID"], *release.get("ID_LIKE", "").split()) if name in SYSTEMS), "arch")


INSTALL, SECRET, NOTIFY, PYTHON = SYSTEMS[which_system()]
# What has to be there, and the package it comes in.
PROGRAMS = {"vdirsyncer": "vdirsyncer", "gnome-online-accounts-gtk": "gnome-online-accounts-gtk", "secret-tool": SECRET, "notify-send": NOTIFY}
MODULES = {"dateutil": PYTHON + "dateutil", "requests": PYTHON + "requests"}
TERMINALS = (("xdg-terminal-exec",), ("foot",), ("alacritty", "-e"), ("kitty",), ("ghostty", "-e"), ("konsole", "-e"), ("wezterm", "start", "--"), ("gnome-terminal", "--"), ("xterm", "-e"))


def language():
    """The one of the session, such as "en" or "pt-BR"."""
    names = (os.environ.get("LANGUAGE", "").split(":")[0], *(os.environ.get(name, "") for name in ("LC_ALL", "LC_MESSAGES", "LANG")))
    found = re.match(r"([a-z]{2,3})(?:[_-]([A-Za-z]{2}))?", next(filter(None, names), ""))
    return "en" if not found else found[1] + (f"-{found[2].upper()}" if found[2] else "")


def notify(title, text, stays=False):
    """A notification; one that stays waits until it is dismissed."""
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "--app-name=Calendar Clock", "--icon=x-office-calendar", f"--expire-time={0 if stays else 8000}", "--", title, text],
                       timeout=20, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def show_window(window_class):
    """Go to a window that is open already, where the desktop lets others do that."""
    if os.environ.get("SWAYSOCK"):
        command = ["swaymsg", f'[app_id="{window_class}"] focus']
    elif os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        command = ["hyprctl", "dispatch", "focuswindow", f"class:{window_class}"]
    else:
        return
    try:
        subprocess.run(command, timeout=5, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass


def install(packages):
    """In a terminal, where the person confirms."""
    own = shlex.split(os.environ.get("TERMINAL", ""))
    terminal = next((list(t) for t in ((*own, "-e") if own else (), *TERMINALS) if t and shutil.which(t[0])), None)
    if terminal is None or not shutil.which(INSTALL.split()[1]):
        notify("Calendar Clock", INSTALL + " " + " ".join(packages), stays=True)
        return
    line = INSTALL + " " + " ".join(map(shlex.quote, packages)) + '; echo; read -rp "Enter "'
    subprocess.Popen([*terminal, "bash", "-c", line], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
