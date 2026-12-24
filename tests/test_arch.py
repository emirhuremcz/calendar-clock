"""Plain Arch's own parts offer what the shared code asks for, the same as Omarchy's."""
import ast, importlib.util, os, re, sys, tempfile, subprocess, unittest
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode = True
CODE = Path(__file__).parent.parent; ARCH = CODE / "arch"
spec = importlib.util.spec_from_file_location("arch_system", ARCH / "system.py"); system = importlib.util.module_from_spec(spec); spec.loader.exec_module(system)


class Arch(unittest.TestCase):
    def test_the_same_names(self):
        def names(path):
            tree = ast.parse(path.read_text()); return {n.name: [a.arg for a in n.args.args] for n in tree.body if isinstance(n, ast.FunctionDef)} | {t.id: [] for n in tree.body if isinstance(n, ast.Assign) for t in n.targets}
        ours, theirs = names(ARCH / "system.py"), names(CODE / "system.py"); self.assertEqual({k: ours.get(k) for k in theirs}, theirs)
        members = lambda path: set(re.findall(r"^  (?:readonly property \w+|function) (\w+)", path.read_text(), re.M))
        self.assertEqual(members(CODE / "kit/Theme.qml") - members(ARCH / "kit/Theme.qml"), set())
        parts = lambda path: set(re.findall(r"(\w+) 1\.0", path.read_text())); self.assertEqual(parts(CODE / "kit/qmldir") - parts(ARCH / "kit/qmldir"), set())
        self.assertEqual(set(system.MODULES), {"dateutil", "requests"})

    def test_nothing_of_omarchy(self):
        for path in [*ARCH.rglob("*.qml"), ARCH / "system.py", ARCH / "calendar-clock"]: self.assertNotRegex(path.read_text(), r"import qs\b|\"omarchy|omarchy-", path.name)

    def test_the_build_has_everything(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([ARCH / "build", folder], check=True); there = {p.relative_to(folder).as_posix() for p in Path(folder).rglob("*") if p.is_file()}
            self.assertLessEqual({"shell.qml", "Main.qml", "events.py", "system.py", "kit/Theme.qml", "i18n/hr.json", "LICENSE"}, there); self.assertNotIn("Panel.qml", there)
            self.assertEqual((Path(folder) / "system.py").read_text(), (ARCH / "system.py").read_text())
            words = set(re.findall(r'strings\.tn?\("([\w.]+)"', "".join(p.read_text() for p in Path(folder).glob("*.qml")))); import json
            self.assertEqual(words - set(json.loads((CODE / "i18n/en.json").read_text())), {"error.", "status."} & words)

    def test_the_kde_widget(self):
        import json; meta = json.loads((ARCH / "plasmoid/metadata.json").read_text()); self.assertEqual(meta["KPlugin"]["Id"], json.loads((CODE / "manifest.json").read_text())["id"])
        self.assertIn('"calendar-clock toggle "', (ARCH / "plasmoid/contents/ui/main.qml").read_text())

    def test_language(self):
        for env, code in (({"LANG": "hr_HR.UTF-8"}, "hr-HR"), ({"LANG": "pt_BR.UTF-8", "LC_ALL": "de_DE"}, "de-DE"), ({"LANGUAGE": "fr:en", "LANG": "en_US"}, "fr"), ({"LANG": "C"}, "en"), ({}, "en")):
            with mock.patch.dict(os.environ, env, clear=True): self.assertEqual(system.language(), code)


unittest.main()
