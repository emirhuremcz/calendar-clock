"""The order of things around vdirsyncer, which is played by a function here."""
import fcntl, json, os, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode = True
CODE = Path(__file__).parent.parent
sys.path.insert(0, str(CODE))
import accounts, cli, edit, graph, store, sync

FIELDS = {"title": "Moje", "start": "2026-12-28T10:00", "end": "2026-12-28T11:00"}


class Sync(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); t = Path(tmp.name); self.runs, self.server, self.told = [], lambda folder: None, []
        def play(entry, emptied=False, dropped=None): self.runs.append(entry["id"]); self.server(store.calendar_folder(entry["id"])); return self.status
        self.status = "ok"
        for p in (mock.patch.object(store, "CONFIG", t / "c.json"), mock.patch.object(store, "DATA", t / "d"), mock.patch.object(store, "STATE", t / "s"), mock.patch.object(sync, "sync_calendar", play),
                  mock.patch.object(sync.system, "notify", lambda title, text, stays=False: self.told.append(title))):
            p.start(); self.addCleanup(p.stop)
        store.save_config({"calendars": [{"id": i, "name": i, "source": "caldav", "url": "https://a/", "user": "ja", "writable": True, "sendChanges": True} for i in "ab"]})
        store.write_json(store.STATE / "sync.json", {i: {"lastSync": 1} for i in "ab"}); [store.calendar_folder(i).mkdir(parents=True) for i in "ab"]
        self.folder = store.calendar_folder("a")

    def sync(self, *arguments):
        with mock.patch("builtins.print") as out: sync.main(["sync.py", *arguments])
        return json.loads(out.call_args[0][0])

    def edit(self, *arguments, **fields):
        with mock.patch("builtins.print") as out, mock.patch.object(edit.sys, "stdin", mock.Mock(readline=lambda: json.dumps(fields))): edit.main(["edit.py", *arguments])
        return json.loads(out.call_args[0][0])

    def replace(self, uid, title): return lambda folder: (folder / f"{uid}.ics").write_text(edit.new_text(uid, FIELDS | {"title": title}), newline="")

    def test_a_change_the_server_had_something_newer_for(self):
        uid = self.edit("create", "a", **FIELDS)["uid"]; self.sync(); self.assertEqual((self.told, "changed" in store.load_state()["a"]), ([], False))
        # Taken: the file stays as it was sent. What comes back afterwards, rewritten, is no conflict.
        self.edit("update", "a", uid, title="Drugo"); self.server = lambda folder: self.runs[-2:] == ["a", "a"] and self.replace(uid, "Google")(folder); self.runs.clear(); self.sync("--only", "a"); self.assertEqual(self.told, [])
        self.server = self.replace(uid, "Njihovo"); self.edit("update", "a", uid, title="Trece"); self.status = "network"; self.server = lambda folder: None; self.sync(); self.assertEqual(self.told, [])
        self.status, self.server = "ok", self.replace(uid, "Njihovo"); self.sync(); self.assertEqual((self.told, store.load_state()["a"]["dropped"]), (["Njihovo"], [uid])); self.sync(); self.assertEqual(len(self.told), 1)
        self.server = lambda folder: None; self.edit("delete", "a", uid); self.assertEqual(store.load_state()["a"]["dropped"], []); self.assertTrue(store.load_state()["a"]["emptied"])
        self.server = self.replace(uid, "Vraceno"); self.sync(); self.assertEqual(self.told, ["Njihovo", "Vraceno"])

    def test_the_command_says_so(self):
        uid = self.edit("create", "a", **FIELDS)["uid"]; self.sync(); self.edit("update", "a", uid, title="x"); self.server = self.replace(uid, "Njihovo")
        args = mock.Mock(no_sync=False)
        with mock.patch.object(cli, "send", lambda c: self.sync("--only", c) and True), self.assertRaises(cli.Trouble) as no: cli.finish(args, {"id": "a", "name": "A"}, uid, "Changed")
        self.assertEqual(no.exception.code, "dropped")

    def test_a_change_waits_for_one_calendar_only(self):
        entered, go = threading.Event(), threading.Event()
        def slow(folder):
            if folder.name == "a": entered.set(); go.wait(5)
            else: time.sleep(0.3)
        self.server = slow; run = threading.Thread(target=lambda: sync.main(["sync.py"])); order = []
        with mock.patch("builtins.print"):
            run.start(); entered.wait(5)
            with self.assertRaises(TimeoutError), store.changing(patience=0.1): pass
            def change():
                with store.changing(patience=5): order.append(list(self.runs))
            wait = threading.Thread(target=change); wait.start(); time.sleep(0.1); go.set(); wait.join(5); run.join(5)
        self.assertEqual((order, self.runs), ([["a"]], ["a", "b"]))

    def test_age_and_one_at_a_time(self):
        self.sync(); self.assertEqual(self.runs, ["a", "b"]); self.assertTrue(self.sync("--if-older", "300")["skipped"]); self.assertFalse(self.sync("--if-older", "0")["skipped"])
        with open(store.STATE / "sync.lock", "w") as lock: fcntl.flock(lock, fcntl.LOCK_EX); self.runs.clear(); self.assertTrue(self.sync()["skipped"])
        self.assertEqual(self.runs, [])

    def test_switching_off_waits_for_a_sync_under_way(self):
        store.write_json(store.STATE / "sync.json", {"a": {"pending": True}}); answers = [True, True, False]
        def run(command, **k):
            skipped = answers.pop(0)
            if not skipped: store.write_json(store.STATE / "sync.json", {"a": {}})
            return mock.Mock(stdout=json.dumps({"skipped": skipped}).encode())
        with mock.patch.object(accounts.subprocess, "run", run), mock.patch.object(accounts.time, "sleep"): accounts.send_first("a")
        self.assertEqual(answers, [])

    def test_the_command_waits_its_turn(self):
        store.write_json(store.STATE / "sync.json", {"a": {"pending": True}}); answers = [True, False]
        def run(*a, **k):
            skipped = answers.pop(0)
            if not skipped: store.write_json(store.STATE / "sync.json", {"a": {}})
            return mock.Mock(stdout=json.dumps({"skipped": skipped}))
        with mock.patch.object(cli.subprocess, "run", run), mock.patch.object(cli.time, "sleep"): self.assertTrue(cli.send("a"))


unittest.main()
