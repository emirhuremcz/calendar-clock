"""All that the scripts know of Omarchy and Arch. Another system needs its own
version of this file and nothing else. Uses nothing outside Python itself."""

import os
import re
import subprocess
from pathlib import Path

# What has to be there, and the package it comes in.
PROGRAMS = {"vdirsyncer": "vdirsyncer", "gnome-online-accounts-gtk": "gnome-online-accounts-gtk", "secret-tool": "libsecret"}
MODULES = {"dateutil": "python-dateutil", "requests": "python-requests"}


def language():
    """The one picked for the desktop, such as "en" or "pt-BR"."""
    file = os.environ.get("OMARCHY_LANGUAGE_FILE") or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config", "omarchy", "language")
    try:
        code = Path(file).read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return "en"
    return code if re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{2,4})?", code) else "en"


def notify(title, text, stays=False):
    """A notification; one that stays waits until it is dismissed."""
    if title.startswith("-"):
        title = "\u200b" + title  # it would be taken for an option
    subprocess.run(["omarchy-notification-send", "-g", "󰃭", "-u", "normal", "--app-name", "Calendar", *(["--sticky"] if stays else []), title, text],
                   timeout=20, check=False)


def show_window(window_class):
    """Go to a window that is open already, maybe on another workspace."""
    try:
        subprocess.run(["hyprctl", "dispatch", f'hl.dsp.focus({{ window = "class:{window_class}" }})'], timeout=5,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass


def install(packages):
    """In a terminal, where the person confirms."""
    subprocess.Popen(["omarchy-launch-floating-terminal-with-presentation", "omarchy pkg add " + " ".join(packages)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
