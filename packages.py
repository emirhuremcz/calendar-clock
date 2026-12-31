#!/usr/bin/env python3
"""The packages this widget needs. Uses nothing outside Python itself.

    packages.py            {"missing": [...], "keyring": whether one runs or would start} on stdout
    packages.py install    install them in a terminal, where the person confirms
"""

import importlib.util
import json
import shutil
import subprocess
import sys

import system


def missing():
    return [package for name, package in system.PROGRAMS.items() if shutil.which(name) is None] \
        + [package for name, package in system.MODULES.items() if importlib.util.find_spec(name) is None]


def keyring():
    """Whether anything keeps secrets here. Only looked at: switching one on is the person's to do."""
    for names in ("ListNames", "ListActivatableNames"):
        try:
            answer = subprocess.run(["busctl", "--user", "--json=short", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", names],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
            if "org.freedesktop.secrets" in json.loads(answer.stdout)["data"][0]:
                return True
        except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired):
            return True  # nobody to ask, so nothing to say
    return False


def main(argv):
    found = missing()
    if argv[1:] == ["install"] and found:
        system.install(found)
    elif argv[1:] not in ([], ["install"]):
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps({"missing": found, "keyring": keyring()}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
