"""The widget's own texts for the notifications, from the same i18n/ files the
screens use: the picked language, then its base language, then English."""

import json
import locale
import re
from pathlib import Path

import system

FOLDER = Path(__file__).with_name("i18n")


def plural(language, n):
    """The form of a word after n things, for the languages in i18n/."""
    base, ten, hundred = language.partition("-")[0], n % 10, n % 100
    if base in ("ru", "uk", "hr", "sr", "bs"):
        few = ten in (2, 3, 4) and hundred not in (12, 13, 14)
        rest = "many" if base in ("ru", "uk") else "other"
        return "one" if ten == 1 and hundred != 11 else "few" if few else rest
    if base == "pl":
        return "one" if n == 1 else "few" if ten in (2, 3, 4) and hundred not in (12, 13, 14) else "many"
    if base in ("cs", "sk"):
        return "one" if n == 1 else "few" if n in (2, 3, 4) else "other"
    if base == "fr" or language == "pt-BR":
        return "one" if n in (0, 1) else "other"
    return "one" if n == 1 else "other"


def catalogs():
    """[(language, texts)], the most fitting first."""
    code, found = system.language(), []
    for language in dict.fromkeys((code, code.partition("-")[0], "en")):
        try:
            found.append((language, json.loads((FOLDER / f"{language}.json").read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            pass
    return found


def t(key, *values, count=None):
    for language, texts in catalogs():
        text = texts.get(key)
        if isinstance(text, dict):
            text = text.get(plural(language, count or 0)) or text.get("other")
        if text:
            for number, value in enumerate(values if count is None else (count, *values), 1):
                text = text.replace(f"%{number}", str(value))
            return text
    return key


def day(date):
    """"Thursday, 24 December" the way the language writes it."""
    names = {"dddd": t("weekdays").split("|")[date.weekday()], "MMMM": t("months").split("|")[date.month - 1], "d": str(date.day)}
    return re.sub(r"'([^']*)'|dddd|MMMM|d", lambda m: names.get(m[0], m[1]), t("dayFormat"))


def time(clock):
    """"18:05" the way the region writes it, "6:05 PM" in some."""
    try:
        locale.setlocale(locale.LC_TIME, "")
        form, halves = locale.nl_langinfo(locale.T_FMT), (locale.nl_langinfo(locale.AM_STR), locale.nl_langinfo(locale.PM_STR))
    except locale.Error:
        return clock
    hour = int(clock[:2])
    if re.search(r"%[rIlp]", form) and all(halves):
        return f"{hour % 12 or 12}:{clock[3:]} {halves[hour >= 12]}"
    return clock.replace(":", ".") if "%H.%M" in form else clock
