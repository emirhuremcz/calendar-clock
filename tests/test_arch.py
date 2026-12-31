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
            tree = ast.parse(path.read_text()); return {n.name: [a.arg for a in n.args.args] for n in tree.body if isinstance(n, ast.FunctionDef)} | {t.id: [] for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
        ours, theirs = names(ARCH / "system.py"), names(CODE / "system.py"); self.assertEqual({k: ours.get(k) for k in theirs}, theirs)
        members = lambda path: set(re.findall(r"^  (?:readonly property \w+|function) (\w+)", path.read_text(), re.M))
        self.assertEqual(members(CODE / "kit/Theme.qml") - members(ARCH / "kit/Theme.qml"), set())
        parts = lambda path: set(re.findall(r"(\w+) 1\.0", path.read_text())); self.assertEqual(parts(CODE / "kit/qmldir") - parts(ARCH / "kit/qmldir"), set())
        self.assertEqual(set(system.MODULES), {"dateutil", "requests"})

    def test_nothing_of_omarchy(self):
        for path in [*(p for p in ARCH.rglob("*.qml") if p.parent.name != "test"), ARCH / "system.py", ARCH / "calendar-clock"]: self.assertNotRegex(path.read_text(), r"import qs\b|\"omarchy|omarchy-", path.name)

    def test_the_build_has_everything(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([ARCH / "build", folder], check=True); there = {p.relative_to(folder).as_posix() for p in Path(folder).rglob("*") if p.is_file()}
            self.assertLessEqual({"shell.qml", "Main.qml", "events.py", "system.py", "kit/Theme.qml", "i18n/hr.json", "LICENSE"}, there); self.assertNotIn("Panel.qml", there)
            self.assertEqual((Path(folder) / "system.py").read_text(), (ARCH / "system.py").read_text())
            words = set(re.findall(r'strings\.tn?\("([\w.]+)"', "".join(p.read_text() for p in Path(folder).glob("*.qml")))); import json
            self.assertEqual(words - set(json.loads((CODE / "i18n/en.json").read_text())), {"error.", "status."} & words)

    def test_an_update_leaves_what_runs_alone(self):
        for path in (ARCH / "shell.qml", ARCH / "cosmic/shell.qml"): self.assertIn("Quickshell.watchFiles = false", path.read_text())

    def test_the_kde_widget(self):
        import json; meta = json.loads((ARCH / "plasmoid/metadata.json").read_text()); self.assertEqual(meta["KPlugin"]["Id"], json.loads((CODE / "manifest.json").read_text())["id"])
        self.assertIn('"calendar-clock toggle "', (ARCH / "plasmoid/contents/ui/main.qml").read_text())

    def test_every_system(self):
        found = {}
        for text in ({"ID": "arch"}, {"ID": "fedora"}, {"ID": "debian"}, {"ID": "linuxmint", "ID_LIKE": "ubuntu debian"}, {"ID": "other"}):
            with mock.patch.object(system.platform, "freedesktop_os_release", lambda: text): found[text["ID"]] = system.which_system()
        with mock.patch.object(system.platform, "freedesktop_os_release", side_effect=OSError): self.assertEqual(system.which_system(), "arch")
        self.assertEqual(found, {"arch": "arch", "fedora": "fedora", "debian": "debian", "linuxmint": "debian", "other": "arch"})
        with mock.patch.object(system, "INSTALL", "sudo apt install"), mock.patch.object(system.shutil, "which", lambda name: None), mock.patch.object(system, "notify") as told:
            system.install(["a", "b"]); self.assertEqual(told.call_args.args[1], "sudo apt install a b")

    def test_the_recipes(self):
        import json; version = json.loads((CODE / "manifest.json").read_text())["version"]; read = lambda name: (CODE / name).read_text()
        self.assertEqual([re.search(r, read(f), re.M)[1] for f, r in (("arch/PKGBUILD", r"^pkgver=(.+)$"), ("rpm/calendar-clock.spec", r"^Version: +(.+)$"), ("deb/control", r"^Version: (.+)-1$"))], [version] * 3)
        # Each asks for all that the scripts look for, by that system's name.
        for name, recipe in (("arch", "arch/PKGBUILD"), ("fedora", "rpm/calendar-clock.spec"), ("debian", "deb/control")):
            _, secret, notify, python = system.SYSTEMS[name]; asked = set(re.findall(r"[\w.+-]+", read(recipe)))
            self.assertLessEqual({"quickshell", "vdirsyncer", "xdg-utils", "gnome-online-accounts-gtk", secret, notify, python + "dateutil", python + "requests"}, asked, recipe)

    def test_the_guide_in_every_language(self):
        import json; blocks = lambda path: re.findall(r"```.*?```", path.read_text(), re.S); english = ARCH / "README.md"; codes = {p.stem for p in (CODE / "i18n").glob("*.json")} - {"en"}
        self.assertEqual({p.name.split(".")[1] for p in (ARCH / "i18n").glob("README.*.md")}, codes); desktop, widget = (ARCH / "calendar-clock.desktop").read_text(), json.loads((ARCH / "plasmoid/metadata.json").read_text())["KPlugin"]
        for code in codes:
            guide = ARCH / f"i18n/README.{code}.md"; text = guide.read_text(); self.assertEqual(blocks(guide), blocks(english), code); self.assertEqual(text.count("\n#"), english.read_text().count("\n#"), code)
            self.assertIn(f"**{json.loads((CODE / f'i18n/{code}.json').read_text())['addAccount']}**", text)
            self.assertIn(f"Comment[{code}]=", desktop); self.assertIn(f"Keywords[{code}]=", desktop); self.assertIn(f"Description[{code}]", widget)
            for link in re.findall(r"\]\(([^)#:]+)\)", text): self.assertTrue((guide.parent / link).exists(), link)
        for link in re.findall(r"\]\(([^)#:]+)\)", english.read_text()): self.assertTrue((ARCH / link).exists(), link)

    def test_the_clock_in_cosmics_panel(self):
        ours, own, place = "io.github.emirhuremcz.CalendarClock", "com.system76.CosmicAppletTime", "cosmic/com.system76.CosmicPanel.Panel/v1"
        self.assertTrue((ARCH / f"cosmic/{ours}.desktop").exists()); self.assertIn("X-CosmicApplet=true", (ARCH / f"cosmic/{ours}.desktop").read_text())
        with tempfile.TemporaryDirectory() as folder:
            t = Path(folder); usual, mine = t / "data" / place, t / "config" / place; usual.mkdir(parents=True); (t / "app").mkdir(); (t / "app/shell.qml").touch()
            wings = 'Some((["a"], ["b"]))'; (usual / "plugins_center").write_text(f'Some(["x", "{own}"])'); (usual / "plugins_wings").write_text(wings)
            run = lambda word: subprocess.run([ARCH / "calendar-clock", "cosmic", word], env={**os.environ, "CALENDAR_CLOCK_HOME": str(t / "app"), "XDG_DATA_DIRS": f"{t}/none:{t}/data", "XDG_CONFIG_HOME": str(t / "config")}, capture_output=True).returncode
            for _ in range(2): self.assertEqual((run("on"), (mine / "plugins_center").read_text()), (0, f'Some(["x", "{ours}"])'))
            self.assertEqual([p.name for p in mine.iterdir()], ["plugins_center"])
            for _ in range(2): self.assertEqual((run("off"), (mine / "plugins_center").read_text()), (0, f'Some(["x", "{own}"])'))
            (mine / "plugins_center").write_text("None"); self.assertEqual((run("on"), run("off"), run("x")), (1, 0, 2)); (mine / "plugins_wings").write_text(f'Some(([], ["{own}", "b"]))')
            self.assertEqual((run("on"), (mine / "plugins_wings").read_text(), (mine / "plugins_center").read_text()), (0, f'Some(([], ["{ours}", "b"]))', "None"))
            # What cannot be read or written is not passed off as done.
            if os.getuid():
                (mine / "plugins_wings").chmod(0); self.assertEqual(run("off"), 1); (mine / "plugins_wings").chmod(0o644)
                mine.chmod(0o500); self.assertEqual(run("off"), 1); mine.chmod(0o700); self.assertEqual(run("off"), 0)

    def test_whether_a_keyring_runs(self):
        sys.path.insert(0, str(CODE)); import json, packages
        def says(*names): return mock.patch.object(packages.subprocess, "run", side_effect=[mock.Mock(stdout=json.dumps({"data": [n]})) for n in names])
        with says(["a"], ["b"]): self.assertFalse(packages.keyring())
        with says(["org.freedesktop.secrets"]): self.assertTrue(packages.keyring())
        with says(["a"], ["org.freedesktop.secrets"]): self.assertTrue(packages.keyring())
        with mock.patch.object(packages.subprocess, "run", side_effect=OSError): self.assertTrue(packages.keyring())

    def test_language(self):
        for env, code in (({"LANG": "hr_HR.UTF-8"}, "hr-HR"), ({"LANG": "pt_BR.UTF-8", "LC_ALL": "de_DE"}, "de-DE"), ({"LANGUAGE": "fr:en", "LANG": "en_US"}, "fr"), ({"LANG": "C"}, "en"), ({}, "en")):
            with mock.patch.dict(os.environ, env, clear=True): self.assertEqual(system.language(), code)


unittest.main()
