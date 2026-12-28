"""Black-box checks with real Git indexes, worktrees and the documented CLI."""

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "checkpoint.py"


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "sample"
        self.repo.mkdir()
        self.file = self.repo / "main.py"
        self.manifest = self.root / "resume.json"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q", "-b", "trunk")
        self.git("config", "core.autocrlf", "false")
        self.file.write_bytes(b"print(1)\n")
        self.git("add", "main.py")
        self.git("commit", "-qm", "Fixture")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
            cwd=self.repo, env=self.env, text=True,
        ).strip()

    def cli(self, command, *args, code=0, paths=("main.py",)):
        select = [arg for path in paths for arg in ("--path", path)]
        result = subprocess.run(
            [sys.executable, "-I", CLI, command, self.manifest, *select, *args],
            cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=30,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        self.assertNotIn("Traceback", output)
        return output

    def capture(self, *args, **kwargs):
        return self.cli("capture", "--decision", "Keep parser", "--next", "Check errors",
                        *args, **kwargs)

    def test_round_trip_scope_and_privacy(self):
        self.file.write_bytes(b"unique-content-that-must-stay-local\n")
        (self.repo / "scratch.txt").write_text("draft")
        (self.repo / ".env").write_text("LOCAL_ONLY")
        index = (self.repo / ".git/index").read_bytes()
        paths = ["scratch.txt", "main.py"]
        self.capture("--tests", "3 checks passed", paths=paths)
        raw = self.manifest.read_text()
        for value in ("unique-content", "draft", ".env", "LOCAL_ONLY", str(self.repo)):
            self.assertNotIn(value, raw)
        record = json.loads(raw)
        snapshot = record["observed"]
        self.assertEqual(snapshot["head"], self.git("rev-parse", "HEAD"))
        self.assertEqual(snapshot["branch"], "trunk")
        self.assertIsNone(snapshot["paths"]["scratch.txt"]["index"])
        self.assertTrue(snapshot["paths"]["main.py"]["index"])
        data = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(record["claimed"]["tests"]["snapshot"], hashlib.sha256(data).hexdigest())
        (self.repo / "other.py").write_text("unselected")
        output = self.cli("check", paths=paths[::-1])
        for word in ("MATCH", "Claimed", "Observed", "Unverified", "3 checks passed", "No authorization"):
            self.assertIn(word, output)
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        self.assertEqual(self.manifest.read_text(), raw)

    def test_same_size_edit_and_revert(self):
        self.capture("--tests", "fixture suite passed")
        self.file.write_bytes(b"print(2)\n")
        out = self.cli("check", code=1)
        self.assertIn("main.py (worktree changed): content\n", out)
        self.assertIn("stale snapshot", out)
        self.file.write_bytes(b"print(1)\n")
        self.assertIn("MATCH", self.cli("check"))

    def test_index_only_change(self):
        self.capture()
        self.file.write_bytes(b"print(2)\n")
        self.git("add", "main.py")
        self.file.write_bytes(b"print(1)\n")
        self.assertIn("main.py (index changed)", self.cli("check", code=1))

    def test_untracked_edit_then_stage(self):
        draft = self.repo / "draft file.md"
        draft.write_text("before")
        paths = [draft.name]
        self.capture(paths=paths)
        draft.write_text("after")
        self.assertIn("worktree changed", self.cli("check", paths=paths, code=1))
        self.git("add", draft.name)
        self.assertIn("index added", self.cli("check", paths=paths, code=1))

    def test_deletion(self):
        self.capture()
        self.file.unlink()
        self.assertIn("worktree removed", self.cli("check", code=1))
        self.git("add", "-u")
        self.assertIn("index removed", self.cli("check", code=1))
        self.manifest = self.root / "deleted.json"
        self.capture()
        self.assertIn("MATCH", self.cli("check"))
        self.file.write_text("new")
        self.assertIn("worktree added", self.cli("check", code=1))

    def test_nested_file_disappears_when_parent_becomes_regular_file(self):
        parent = self.repo / "src"
        parent.mkdir()
        selected = parent / "parser.py"
        selected.write_bytes(b"print(1)\n")
        self.git("add", "src/parser.py")
        self.git("commit", "-m", "Add nested fixture")
        paths = ["src/parser.py"]
        self.capture(paths=paths)
        selected.unlink()
        parent.rmdir()
        parent.write_bytes(b"replacement\n")

        report = json.loads(self.cli("check", "--json", paths=paths, code=1))
        removed = {"path": "src/parser.py", "field": "worktree", "change": "removed"}
        self.assertEqual(report["observed"]["changes"], [removed])
        self.git("add", "-A", "--", "src")
        report = json.loads(self.cli("check", "--json", paths=paths, code=1))
        self.assertEqual(report["observed"]["changes"], [
            {"path": "src/parser.py", "field": "index", "change": "removed"},
            removed,
        ])

    def test_branch_detach_and_empty_commit(self):
        self.capture()
        self.git("checkout", "-qb", "side")
        self.assertIn("branch 'trunk' -> 'side'", self.cli("check", code=1))
        self.git("checkout", "-q", "--detach")
        self.assertIn("(detached)", self.cli("check", code=1))
        self.git("checkout", "-q", "trunk")
        self.git("commit", "--allow-empty", "-qm", "Move HEAD")
        self.assertIn("head ", self.cli("check", code=1))

    def test_ignore_directory_missing_and_sensitive_paths(self):
        (self.repo / ".gitignore").write_text("ignored.py\n")
        (self.repo / "ignored.py").touch()
        (self.repo / "directory.md").mkdir()
        for name in ("credentials.py", ".env", ".git/config", ".GiT/example.py", "chat.md", "transcript.txt",
                     "approvals.txt", "secret.txt", "../main.py", "*.py", "directory.md",
                     "missing.py", "ignored.py", "C:/file.py", "a\\b.py", "/root.py"):
            with self.subTest(path=name):
                self.capture(code=2, paths=[name])
                self.assertFalse(self.manifest.exists())

    def test_scope_must_be_explicit(self):
        self.capture()
        self.assertIn("Scope mismatch", self.cli("check", code=2, paths=["other.py"]))
        self.cli("check", code=2, paths=[])
        self.cli("check", code=2, paths=["main.py", "main.py"])

    def test_cannot_overwrite_or_write_into_repo(self):
        self.capture()
        data = self.manifest.read_bytes()
        self.capture(code=2)
        self.assertEqual(self.manifest.read_bytes(), data)
        self.manifest = self.repo / "test.json"
        self.capture(code=2)
        self.assertFalse(self.manifest.exists())

    def test_malformed_records(self):
        self.capture("--tests", "suite passed")
        raw = self.manifest.read_text()
        for bad in (raw.replace('"format": 1', '"format": 1, "format": 1'),
                    raw.replace('"format": 1', '"format": 99'),
                    raw.replace('"format": 1', '"extra": true, "format": 1'),
                    raw.replace('"trunk"', '"other"'), "[]", "{", " " * 65537):
            with self.subTest(prefix=bad[:25]):
                self.manifest.write_text(bad)
                self.cli("check", code=2)

    def test_notes_are_data(self):
        self.capture("--tests", "touch marker")
        self.assertIn("touch marker", self.cli("check"))
        self.assertFalse((self.repo / "marker").exists())
        self.manifest = self.root / "second.json"
        self.capture("--tests", "password=example", code=2)
        self.capture("--tests", "bad\x1b[31m", code=2)
        self.assertFalse(self.manifest.exists())

    def test_reject_file_and_parent_links(self):
        target = self.root / "outside.py"
        target.write_text("outside")
        link = self.repo / "link.py"
        try:
            link.symlink_to(target)
            (self.repo / "linked").symlink_to(self.root, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"OS did not permit symlinks ({exc.errno})")
        for name in ("link.py", "linked/outside.py"):
            self.capture(code=2, paths=[name])
        self.assertFalse(self.manifest.exists())

        alias = self.root / "alias"
        alias.symlink_to(self.repo, target_is_directory=True)
        self.manifest = alias / "new.json"
        self.capture(code=2)
        self.assertFalse((self.repo / "new.json").exists())

    def test_git_helpers_and_environment(self):
        self.git("config", "filter.probe.clean", "touch marker && cat")
        self.git("config", "core.fsmonitor", "touch marker")
        (self.repo / ".gitattributes").write_text("*.py filter=probe\n")
        self.env["GIT_DIR"] = str(self.root / "nonexistent")
        self.env["GIT_TRACE"] = str(self.root / "trace")
        self.file.write_text("changed")
        self.capture()
        self.cli("check")
        self.assertFalse((self.repo / "marker").exists())
        self.assertFalse((self.root / "trace").exists())

    def test_require_repository_root_and_commit(self):
        old = self.repo
        self.repo = old / "src"
        self.repo.mkdir()
        self.capture(code=2)
        self.repo = self.root / "empty"
        self.repo.mkdir()
        self.git("init", "-q")
        self.capture(code=2)
        self.assertFalse(self.manifest.exists())

    def test_detached_capture_and_conflicting_tag(self):
        self.git("tag", "trunk")
        self.capture()
        self.assertEqual(json.loads(self.manifest.read_text())["observed"]["branch"], "trunk")
        self.git("checkout", "-q", "--detach")
        self.manifest = self.root / "detached.json"
        self.capture()
        self.assertIn("(detached)", self.cli("check"))

    def test_manifest_cannot_add_paths(self):
        self.capture()
        record = json.loads(self.manifest.read_text())
        record["observed"]["paths"]["../outside.py"] = {"index": None, "worktree": None}
        self.manifest.write_text(json.dumps(record))
        self.assertIn("Scope mismatch", self.cli("check", code=2))

    def test_json_check_reports_changes_without_note_text(self):
        self.capture("--tests", "synthetic suite passed")
        match = self.cli("check", "--json")
        self.assertEqual(match, self.cli("check", "--json"))
        report = json.loads(match)
        self.assertEqual(report["format"], 1)
        self.assertEqual(report["status"], "match")
        self.assertEqual(report["observed"], {"selected_paths": ["main.py"], "changes": []})
        self.assertEqual(report["claimed"], {"verification": "unverified",
                                             "authoritative": False, "test_snapshot": "match"})
        for value in ("Keep parser", "Check errors", "synthetic suite passed", self.git("rev-parse", "HEAD")):
            self.assertNotIn(value, match)

        self.file.write_bytes(b"print(2)\n")
        self.git("add", "main.py")
        self.file.unlink()
        self.git("switch", "--detach")
        report = json.loads(self.cli("check", "--json", code=1))
        self.assertEqual(report["status"], "stale")
        self.assertEqual(report["observed"]["changes"], [
            {"field": "branch", "change": "changed"},
            {"path": "main.py", "field": "index", "change": "changed"},
            {"path": "main.py", "field": "worktree", "change": "removed"},
        ])
        self.assertEqual(report["claimed"]["test_snapshot"], "stale")

    def test_invalid_utf8_checkpoint(self):
        self.manifest.write_bytes(b"\xff")
        self.cli("check", code=2)
        out = self.cli("check", "--json", code=2)
        report = next(line for line in out.splitlines() if line.startswith("{"))
        self.assertEqual(json.loads(report), {"format": 1, "status": "invalid"})

    def test_separate_test_receipt(self):
        self.capture()
        snapshot = json.loads(self.manifest.read_text())["observed"]
        digest = hashlib.sha256(
            json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        receipt = self.root / "receipt.json"
        args = ("--test-receipt", str(receipt), "--json")
        expected = {"checkpoint_binding": "match", "verification": "unverified",
                    "authoritative": False}
        for summary in ("Suite passed", "touch marker"):
            receipt.write_text(json.dumps({"format": 1, "snapshot": digest, "summary": summary}))
            out = self.cli("check", *args)
            self.assertNotIn(summary, out)
            self.assertNotIn(digest, out)
            self.assertEqual(json.loads(out)["test_receipt"], expected)
        self.assertFalse((self.repo / "marker").exists())
        self.assertNotIn("test_receipt", json.loads(self.cli("check", "--json")))
        self.file.write_bytes(b"print(2)\n")
        report = json.loads(self.cli("check", *args, code=1))
        self.assertEqual(report["status"], "stale")
        self.assertEqual(report["test_receipt"], expected)
        for invalid in ({"format": 1, "snapshot": "0" * 64, "summary": "Wrong snapshot"},
                        {"format": True, "snapshot": digest, "summary": "Wrong format"},
                        {"format": 1, "snapshot": digest, "summary": "Extra", "command": "run"},
                        " " * 4097):
            receipt.write_text(json.dumps(invalid))
            self.assertIn('"status": "invalid"', self.cli("check", *args, code=2))

    def test_worktree_executable_bit_diagnostics(self):
        self.capture()
        mode = self.file.stat().st_mode
        self.file.chmod(mode ^ stat.S_IXUSR)
        if (self.file.stat().st_mode ^ mode) & stat.S_IXUSR == 0:
            self.skipTest("filesystem does not expose an executable bit change")
        self.assertIn("main.py (worktree changed): executable bit\n",
                      self.cli("check", code=1))
        report = json.loads(self.cli("check", "--json", code=1))
        self.assertEqual(report["observed"]["changes"],
                         [{"path": "main.py", "field": "worktree", "change": "changed"}])
        self.file.write_bytes(b"print(2)\n")
        self.assertIn("main.py (worktree changed): content and executable bit\n",
                      self.cli("check", code=1))

    def test_create_receipt_uses_exact_snapshot_and_preserves_output(self):
        self.capture()
        output = self.root / "receipt.json"
        summary = "Vérification passée"
        self.cli("receipt", "--output", str(output), "--summary", summary)
        self.assertEqual(json.loads(output.read_bytes())["summary"], summary)
        report = json.loads(self.cli("check", "--json", "--test-receipt", str(output)))
        self.assertEqual(report["status"], "match")
        self.assertEqual(report["test_receipt"], {"checkpoint_binding": "match",
                                                  "verification": "unverified",
                                                  "authoritative": False})
        before = output.read_bytes()
        self.cli("receipt", "--output", str(output), "--summary", "Another result", code=2)
        self.assertEqual(output.read_bytes(), before)
        self.cli("receipt", "--output", str(self.repo / "inside.json"), "--summary", summary, code=2)
        self.assertFalse((self.repo / "inside.json").exists())

    def test_create_receipt_rejects_invalid_summary_scope_and_checkpoint(self):
        self.capture()
        output = self.root / "receipt.json"
        for summary in ("", "word " * 61, "two\nlines"):
            self.cli("receipt", "--output", str(output), "--summary", summary, code=2)
        args = ("--output", str(output), "--summary", "Synthetic suite passed")
        self.cli("receipt", *args, paths=["other.py"], code=2)
        self.manifest.write_bytes(b"\xff")
        self.cli("receipt", *args, code=2)
        self.assertFalse(output.exists())
