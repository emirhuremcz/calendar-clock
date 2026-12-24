#!/usr/bin/env python3
"""The packages this widget needs. Uses nothing outside Python itself.

    packages.py            {"missing": [...]} on stdout
    packages.py install    install them in a terminal, where the person confirms
"""

import importlib.util
import json
import shutil
import sys

import system


def missing():
    return [package for name, package in system.PROGRAMS.items() if shutil.which(name) is None] \
        + [package for name, package in system.MODULES.items() if importlib.util.find_spec(name) is None]


def main(argv):
    found = missing()
    if argv[1:] == ["install"] and found:
        system.install(found)
    elif argv[1:] not in ([], ["install"]):
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps({"missing": found}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
