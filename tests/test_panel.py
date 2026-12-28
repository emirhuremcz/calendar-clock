"""The files that need Omarchy's shell: they have to load in it, and the queue in Helper.qml has to work.
Nothing is shown, no calendar is read and the running bar is not touched."""
import os, shutil, subprocess, tempfile, unittest
from pathlib import Path
CODE = Path(__file__).parent.parent
SHELL = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy")) / "shell"
SCREEN = "WAYLAND_DISPLAY" in os.environ  # Panel.qml's window type exists only there; it is loaded, never opened
TEST = """import QtQuick
import Quickshell
import "app" as App
ShellRoot {
  App.Helper { id: helper }
  Timer {
    interval: 100; running: true
    onTriggered: {
      for (var name of ["Panel", "BarWidget", "WallClock"]) {
        var found = Qt.createComponent(Qt.resolvedUrl("app/" + name + ".qml"))
        console.log("LOADED", name, found.status === Component.Ready ? "ok" : found.errorString())
      }
      var said = []
      function hear(answer) { said.push(answer.line); if (said.length === 2) { console.log("HEARD", said.join(" ")); Qt.quit() } }
      helper.run(["echo.py"], "one", hear); helper.run(["echo.py"], "two", hear); helper.run(["echo.py"], "two", hear)
    }
  }
}
"""


@unittest.skipUnless(SHELL.is_dir() and shutil.which("quickshell"), "no Omarchy")
class Panel(unittest.TestCase):
    def test_it_loads(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder, "config"); config.mkdir()
            for item in SHELL.iterdir():
                if item.name != "shell.qml": (config / item.name).symlink_to(item)
            shutil.copytree(CODE, config / "app", ignore=shutil.ignore_patterns("*.py", "__pycache__", ".git", "arch", "tests", "*.png"))
            (config / "app/echo.py").write_text("import json, sys\nprint(json.dumps({'line': sys.stdin.readline().strip()}))\n"); (config / "shell.qml").write_text(TEST)
            env = {k: v for k, v in os.environ.items() if not k.startswith(("QML", "QT_"))} | {"HOME": folder, "XDG_CONFIG_HOME": folder + "/c", "XDG_CACHE_HOME": folder + "/k", "XDG_STATE_HOME": folder + "/s", "XDG_DATA_HOME": folder + "/d", "QT_QPA_PLATFORM": "wayland" if SCREEN else "offscreen", "QT_QUICK_BACKEND": "software"}
            out = subprocess.run(["timeout", "30", "quickshell", "-p", str(config), "--no-color"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        for name in ("BarWidget", "WallClock"): self.assertIn(f"LOADED {name} ok", out)
        self.assertIn("HEARD one two", out)
        if not SCREEN: self.skipTest("Panel.qml needs Wayland")
        self.assertIn("LOADED Panel ok", out)


unittest.main()
