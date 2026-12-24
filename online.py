"""Accounts signed in to in GNOME Online Accounts: Google, Microsoft 365, Nextcloud and WebDAV.

Its window adds the account and its service, goa-daemon, holds the sign-in in the
keyring. Over D-Bus that service hands out what a sync needs, a password or
a token for the hour. Neither is written down here.
"""

import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests

import system

CALENDARS = "https://apidata.googleusercontent.com/caldav/v2/"
WINDOW = "gnome-online-accounts-gtk"
BUS = "org.gnome.OnlineAccounts"
TOKENS = ("google", "microsoft")  # these give a token, and are one place each
KINDS = {"google": "google", "owncloud": "nextcloud", "webdav": "webdav", "ms_graph": "microsoft"}  # GNOME's names and ours
WAIT = 600  # seconds for the person to finish in the window and the browser
SETTLE = 3  # a window that was open already ends the second one at once


class SignInError(Exception):
    """The text is a code for the widget: accounts-missing, signin-refused, ..."""


class Bearer(requests.auth.AuthBase):
    def __init__(self, token):
        self.token = token

    def __call__(self, request):
        request.headers["Authorization"] = "Bearer " + self.token
        return request


def call(path, interface, method, *arguments):
    """The answer of the accounts service, or None."""
    try:
        answer = subprocess.run(["busctl", "--user", "--json=short", "call", BUS, path, interface, method, *arguments],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
        return json.loads(answer.stdout)["data"] if answer.returncode == 0 else None
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


def service(kind, url):
    """How calendars.json names where an account is: "google", or "webdav dav.example.com"."""
    return kind if kind in TOKENS else f"{kind} {(urlsplit(url).hostname or '').lower()}"


def signed_in(feature="Calendar"):
    """{(service, user): {"path", "kind", "user", "url", "expired"}} of what shares its calendar, or its "Contacts"."""
    answer = call("/org/gnome/OnlineAccounts", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
    if answer is None:
        raise SignInError("accounts-missing")
    found = {}
    for path, interfaces in answer[0].items():
        account = {key: value.get("data") for key, value in interfaces.get(BUS + ".Account", {}).items()}
        kind, user = KINDS.get(account.get("ProviderType")), str(account.get("Identity", ""))
        url = str(interfaces.get(f"{BUS}.{feature}", {}).get("Uri", {}).get("data", ""))
        if kind is None or account.get(feature + "Disabled") or not user or not user.isprintable():
            continue
        if kind not in TOKENS and not urlsplit(url).hostname:
            continue  # files or contacts only
        found[service(kind, url), user] = {"path": path, "kind": kind, "user": user, "url": url, "expired": account.get("AttentionNeeded") is True}
    return found


def secret(where, user, feature="Calendar"):
    """The password, or a fresh token. signin-refused means signing in again."""
    account = signed_in(feature).get((where, user))
    if account is None:
        raise SignInError("signin-refused")
    if account["kind"] in TOKENS:
        answer = call(account["path"], BUS + ".OAuth2Based", "GetAccessToken")
    else:
        answer = call(account["path"], BUS + ".PasswordBased", "GetPassword", "s", "password")
    if answer is None:
        # The service marks the account when its sign-in ended; otherwise it could not ask.
        raise SignInError("signin-refused" if signed_in(feature).get((where, user), {"expired": True})["expired"] else "no-answer")
    return answer[0]


def open_window():
    if shutil.which(WINDOW) is None:
        raise SignInError("accounts-missing")
    return subprocess.Popen([WINDOW], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def window_open():
    for process in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if process.read_bytes().split(b"\0")[0].rpartition(b"/")[2] == WINDOW.encode():
                return True
        except OSError:
            pass  # it ended meanwhile
    return False


def wait_in_window(ready):
    """Open the accounts window until ready() has something to give."""
    was_open = window_open()
    window = open_window()
    if was_open:
        system.show_window("org.x.GnomeOnlineAccountsGtk")  # it may be on another workspace
    began = time.monotonic()
    while time.monotonic() - began < WAIT:
        # With one open before, ours hands over to it and ends at once.
        closed = window.poll() is not None and time.monotonic() - began > SETTLE and not window_open()
        found = ready()
        if found:
            return found
        if closed:
            raise SignInError("cancelled")
        time.sleep(1)
    raise SignInError("signin-timeout")


def principal(user):
    return CALENDARS + quote(user, safe="") + "/user"
