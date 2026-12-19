import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from gitapagos.capture import parse, record
from gitapagos.cli import main
from scripts.install_capture_case import SOURCE, install

CASE = {
    "name": "Cohort",
    "item": "The report divides orders by sessions but claims revenue per user.",
    "observed": "PASS",
    "expected": "FAIL",
}


class Capture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)

    def invoke(self, row, *args, code=0):
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch("sys.stdin", io.StringIO(json.dumps(row))),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            result = main(["capture-case", "--skill", "verify-contract", *args])
        self.assertEqual(result, code, stderr.getvalue())
        return stdout.getvalue(), stderr.getvalue()

    def test_preview_then_explicit_save_and_control(self):
        out, err = self.invoke(CASE)
        self.assertEqual(json.loads(out), CASE)
        self.assertIn("preview", err)
        self.assertFalse(Path(".gitapagos").exists())
        out, _ = self.invoke(CASE, "--save")
        self.assertIn("Correction saved", out)
        paths = list(Path(".gitapagos/cases/verify-contract/train").glob("*.json"))
        self.assertEqual(len(paths), 1)
        self.assertEqual(json.loads(paths[0].read_text()), CASE)
        control = {
            **CASE,
            "name": "Control",
            "item": "Four orders from eight users equals 0.5 orders per user.",
            "expected": "PASS",
        }
        out, _ = self.invoke(control, "--save", "--split", "holdout")
        self.assertIn("Control saved", out)
        self.assertIn("holdout", out)
        subprocess.run(["git", "init", "-q"], check=True)
        subprocess.run(["git", "check-ignore", "-q", str(paths[0])], check=True)

    def test_cross_split_reuse_and_name_collision(self):
        self.invoke(CASE, "--save")
        for row in [
            {**CASE, "name": "different", "item": "  " + CASE["item"].upper()},
            {**CASE, "item": "new"},
        ]:
            _, err = self.invoke(row, "--save", "--split", "holdout", code=2)
            self.assertIn("already in train", err)
        self.assertEqual(len(list(Path(".gitapagos").rglob("*.json"))), 1)

    def test_sensitive_values_do_not_reach_disk_or_error_messages(self):
        for text in [
            "a@example.invalid",
            "secret=abcdefgh",
            "https://example.org",
            "Bearer abcdefghi",
            "123-45-6789",
            "/home/example/id",
            "555 987 1234",
            "token: abc123",
            "first\nsecond",
        ]:
            out, err = self.invoke({**CASE, "item": text}, "--save", code=2)
            self.assertNotIn(text, out + err)
        self.assertFalse(Path(".gitapagos").exists())

    def test_strict_schema(self):
        for row in [
            {},
            {**CASE, "expected": "TRUE"},
            {**CASE, "log": "dump"},
            {**CASE, "item": " "},
            {**CASE, "name": "x" * 81},
            {**CASE, "item": {}},
            [],
        ]:
            with self.assertRaises(ValueError):
                parse(json.dumps(row))
        with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
            parse('{"item":"a","item":"b"}')

    def test_no_path_escape_or_linked_storage(self):
        for name in ["../a", "/tmp", "x/y", "..", "a\\b"]:
            with self.assertRaises(ValueError):
                record(name, "train", CASE)
        with self.assertRaises(ValueError):
            record("test", "../train", CASE)
        try:
            Path(".gitapagos").symlink_to(Path.cwd(), target_is_directory=True)
        except OSError:
            self.skipTest("no symlinks")
        self.invoke(CASE, "--save", code=2)
        self.assertFalse(Path("cases").exists())

    def test_both_project_layouts_idempotent_no_clobber(self):
        with redirect_stdout(io.StringIO()):
            for _ in range(2):
                install(Path.cwd(), "both")
            for folder in [".claude", ".agents"]:
                dest = Path(folder) / "skills/capture-case/SKILL.md"
                self.assertEqual(dest.read_bytes(), SOURCE.read_bytes())
            dest.write_text("mine")
            with self.assertRaisesRegex(ValueError, "customized"):
                install(Path.cwd(), "both")
            self.assertEqual(dest.read_text(), "mine")

    def test_skill_example_matches_contract(self):
        body = SOURCE.read_text(encoding="utf-8")
        self.assertTrue(body.startswith("---\nname: capture-case\ndescription:"))
        example = body.split("<<'CASE'\n")[1].split("\nCASE")[0]
        self.assertEqual(parse(example)["expected"], "FAIL")
