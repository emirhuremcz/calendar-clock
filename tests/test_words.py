"""The languages: complete, with the same placeholders, and the notifications in them."""
import json, re, subprocess, sys, unittest
from datetime import date
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode = True
CODE = Path(__file__).parent.parent; sys.path.insert(0, str(CODE))
import events, reminders, system, words

ALL = {p.stem: json.loads(p.read_text()) for p in (CODE / "i18n").glob("*.json")}
SAME = {"kind.google", "kind.caldav", "kind.webdav", "kind.nextcloud", "kind.microsoft", "bookCount", "remind.minutes", "remind.hours", "remind.short", "remind.days"}  # may stay as in English
marks = lambda text: sorted(set(re.findall(r"%\d", text)))
said = lambda code: mock.patch.object(system, "language", lambda: code)


class Words(unittest.TestCase):
    def test_every_language_says_everything(self):
        english = ALL["en"]
        for code, texts in ALL.items():
            self.assertEqual((texts.keys() - english.keys(), english.keys() - texts.keys() - SAME), (set(), set()), code)
            for key, text in texts.items():
                self.assertEqual(type(text), type(english[key]), (code, key))
                for form in text.values() if isinstance(text, dict) else [text]:
                    self.assertTrue(form.strip()); self.assertEqual(marks(form), marks(english[key]["other"] if isinstance(text, dict) else english[key]), (code, key))
                if key in ("weekdays", "months"): self.assertEqual(len(text.split("|")), 7 if key == "weekdays" else 12, code)
                if isinstance(text, dict): self.assertLessEqual({words.plural(code, n) for n in range(130)}, text.keys(), (code, key))

    def test_the_same_forms_as_the_screens(self):
        shell = Path("/usr/share/omarchy/shell/Commons/Plural.js")
        if not shell.exists(): self.skipTest("no Omarchy")
        script = "const f=require('fs').readFileSync(process.argv[1],'utf8').replace(/^\\.pragma.*$/m,'');const m={exports:{}};new Function('module',f)(m);const o={};for(const l of process.argv.slice(2)){o[l]=[];for(let n=0;n<130;n++)o[l].push(m.exports.category(l,n))}console.log(JSON.stringify(o))"
        codes = [*ALL, "pt-BR"]; found = json.loads(subprocess.run(["node", "-e", script, str(shell), *codes], capture_output=True, text=True, check=True).stdout)
        for code in codes: self.assertEqual([words.plural(code, n) for n in range(130)], found[code], code)

    def test_notifications(self):
        day = date(2026, 12, 24)
        for code, text in (("en", "Thursday, 24 December"), ("hr", "četvrtak, 24. prosinca"), ("es", "jueves, 24 de diciembre"), ("pt-BR", "quinta-feira, 24 de dezembro"), ("ja", "Thursday, 24 December")):
            with said(code): self.assertEqual(words.day(day), text)
        for code, n, text in (("ru", 5, "5 событий"), ("ru", 22, "22 события"), ("hr", 3, "3 događaja"), ("en", 1, "1 event")):
            with said(code): self.assertEqual(words.t("notify.events", count=n), text)
        with said("de"): self.assertEqual(reminders.together([(str(n), "Morgen\nx") for n in range(9)])[1].splitlines()[-1], "+3 weitere")
        self.assertEqual(words.t("nema"), "nema")

    def test_language_file(self):
        import os, tempfile
        with tempfile.NamedTemporaryFile("w") as f, mock.patch.dict(os.environ, {"OMARCHY_LANGUAGE_FILE": f.name}):
            for text, code in (("pt-BR\n", "pt-BR"), ("../x", "en"), ("", "en")): f.seek(0); f.truncate(); f.write(text); f.flush(); self.assertEqual(system.language(), code)


class Times(unittest.TestCase):
    def test_the_region_decides(self):
        import locale
        for form, am, pm, evening in (("%T", "", "", "18:05"), ("%r", "AM", "PM", "6:05 PM"), ("%H.%M.%S", "", "", "18.05"), ("%H:%M:%S", "AM", "PM", "18:05")):
            with mock.patch.object(locale, "setlocale"), mock.patch.object(locale, "nl_langinfo", {locale.T_FMT: form, locale.AM_STR: am, locale.PM_STR: pm}.get): self.assertEqual(words.time("18:05"), evening)
        with mock.patch.object(locale, "setlocale", side_effect=locale.Error): self.assertEqual(words.time("09:00"), "09:00")


unittest.main()
