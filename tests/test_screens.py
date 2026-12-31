"""The screens in plain Qt, without a line of Omarchy, and nobody going around the layer.

    test_screens.py FILE.png     also keep the picture
"""
import os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).parent; CODE = HERE.parent
PICTURE = sys.argv.pop(1) if len(sys.argv) > 1 and sys.argv[1].endswith(".png") else None
BAR = {"Panel.qml", "BarWidget.qml", "WallClock.qml"}  # these belong to Omarchy's shell
RUNS = {"Calendar.qml", "Helper.qml"}  # these start the scripts, so they know Quickshell, on every system


class Screens(unittest.TestCase):
    maxDiff = None

    def test_only_the_layer_knows_omarchy(self):
        for path in CODE.glob("*.qml"):
            if path.name not in BAR: self.assertNotRegex(path.read_text(), (r"import qs\b" if path.name in RUNS else r"import (qs|Quickshell)\b") + r"|\b(Style|Commons|Border)\.", path.name)
        # What they ask of Theme is in the layer of every system.
        asked = {name for path in CODE.glob("*.qml") if path.name not in BAR for name in re.findall(r"\bTheme\.(\w+)", path.read_text())}
        for kit in (CODE / "kit", CODE / "arch/kit", HERE / "kit"): self.assertEqual(asked - set(re.findall(r"(?:property \w+|function) (\w+)", (kit / "Theme.qml").read_text())), set(), kit)
        # Both windows leave the thinking to Calendar.qml.
        for window in (CODE / "Panel.qml", CODE / "arch/Main.qml"): self.assertNotRegex(window.read_text(), r"\b(Process|Helper) \{|\.py\b", window.name)
        for path in CODE.glob("*.py"):
            if path.name != "system.py": self.assertNotRegex(path.read_text(), r"\"(omarchy|hyprctl|pacman)", path.name)
        names = lambda folder: (folder / "qmldir").read_text()
        self.assertEqual(names(CODE / "kit"), names(HERE / "kit"))
        members = lambda folder: set(re.findall(r"(?:readonly property \w+|function) (\w+)", (folder / "kit/Theme.qml").read_text()))
        self.assertEqual(members(CODE), members(HERE))

    def test_they_run_outside(self):
        qml = shutil.which("qml6") or shutil.which("qml")
        if qml is None: self.skipTest("no qml program")
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder, "app"); shutil.copytree(CODE, app, ignore=shutil.ignore_patterns("*.py", "__pycache__", "kit", *BAR, *RUNS)); shutil.copytree(HERE / "kit", app / "kit"); shutil.copy(HERE / "screens.qml", folder)
            env = {k: v for k, v in os.environ.items() if not k.startswith(("QML", "QT_"))} | {"QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software", "QML_XHR_ALLOW_FILE_READ": "1", "QT_FORCE_STDERR_LOGGING": "1"}
            out = subprocess.run([qml, "screens.qml"], cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=40).stderr
            self.assertIn('GUESTS ["ana@example.com"] AGENDA 1', out); self.assertIn("DONE", out); self.assertIn("GOOGLE true [] [-540]", out)
            self.assertEqual([line for line in out.splitlines() if not any(mark in line for mark in ("GUESTS", "DONE", "GOOGLE"))], [])
            if PICTURE: shutil.copy(Path(folder, "screens.png"), PICTURE)


unittest.main()
