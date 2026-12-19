"""Exercise a linked skills tree without executing its code or writing source files."""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from gitapagos.cli import main
from gitapagos.registry import Section, discover, inspect_repo, read_cases

SEED = """---
name: verify-contract
description: |
  ## Not a section
---
# Verification
## Workflow

Require review when unsure.

~~~example
## Sample only
~~~

## Stop

No writes.
"""


class Skills(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.root = Path("repo")
        self.skill = self.root / "skills/verify-contract/SKILL.md"
        self.skill.parent.mkdir(parents=True)
        self.skill.write_bytes(SEED.encode())
        (self.root / "experiment.py").write_text(
            "raise AssertionError('unexpected execution')"
        )
        self.saved = self.root / "evals/verify-contract/train/cases.json"
        self.private = Path(".gitapagos/cases/verify-contract/holdout/private.json")
        for path, item in [
            (self.saved, "training evidence"),
            (self.private, "fresh evidence"),
        ]:
            path.parent.mkdir(parents=True)
            example = {
                "name": item,
                "item": item,
                "expected": "FAIL",
                "observed": "PASS",
            }
            path.write_text(json.dumps([example] if path == self.saved else example))

    def cli(self, *args, code=0):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            actual = main(list(args))
        self.assertEqual(actual, code, output.getvalue())
        return output.getvalue()

    def test_register_and_inspect_public_and_private(self):
        self.cli("init", "--repo", "repo")
        before = Path(".gitapagos/repo.json").read_bytes()
        self.cli("init", "--repo", "repo", code=2)
        self.assertEqual(before, Path(".gitapagos/repo.json").read_bytes())
        rows = json.loads(self.cli("inspect", "--json"))
        self.assertEqual(
            rows,
            [
                {
                    "name": "verify-contract",
                    "sections": ["Workflow", "Stop"],
                    "path": "skills/verify-contract/SKILL.md",
                    "train": 1,
                    "holdout": 1,
                }
            ],
        )
        self.assertEqual(
            read_cases(self.root, "verify-contract")["train"][0].item,
            "training evidence",
        )
        with patch("gitapagos.skills.chat", side_effect=AssertionError("model called")):
            result = self.cli("evolve", "--skill", "verify-contract")
            self.assertIn("Preview only", result)
            self.assertIn("Workflow", result)

    def test_fail_closed_before_billing(self):
        args = ["evolve", "--skill", "verify-contract", "--repo", "repo", "--gepa"]
        with patch("gitapagos.skills.chat", side_effect=AssertionError("model called")):
            self.assertIn("--section", self.cli(*args, code=2))
            self.assertIn("heading", self.cli(*args, "--section", "Unknown", code=2))
            self.private.unlink()
            self.assertIn("holdout", self.cli(*args, "--section", "Workflow", code=2))
            self.cli("evolve", "repo", "--repo", "repo", code=2)
            self.cli("evolve", "repo", "--skill", "verify-contract", code=2)

    def test_same_name_distinct_files_and_duplicate_inputs(self):
        for folder in [".claude/skills", ".agents/skills"]:
            copy = self.root / folder / "verify-contract/SKILL.md"
            copy.parent.mkdir(parents=True)
            shutil.copyfile(self.skill, copy)
        self.assertEqual(len(discover(self.root)), 1)
        copy.write_text("different")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            discover(self.root)
        self.private.write_text(
            json.dumps(
                {"name": "fresh", "item": "TRAINING  evidence ", "expected": "PASS"}
            )
        )
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_cases(self.root, "verify-contract")

    def test_symlinks_cannot_redirect_reads(self):
        try:
            (self.saved.parent / "leak.json").symlink_to(self.private.resolve())
        except OSError:
            self.skipTest("no symlink support")
        with self.assertRaisesRegex(ValueError, "regular case"):
            inspect_repo(self.root)
        self.skill.unlink()
        self.skill.symlink_to(self.private.resolve())
        with self.assertRaisesRegex(ValueError, "No skills"):
            discover(self.root)

    def test_scoping_preserves_metadata_siblings_and_crlf(self):
        path = "skills/s/SKILL.md"
        text = SEED.replace("\n", "\r\n")
        section = Section.select(path, text, "Workflow")
        self.assertEqual(section.expand(section.seed()), {path: text})
        changed = section.expand({path: "Use evidence."})[path]
        self.assertTrue(changed.startswith(text[: section.start]))
        self.assertTrue(changed.endswith(text[section.end :]))
        self.assertIn("\r\nUse evidence.\r\n", changed)
        for body in [
            "# New",
            "## Other",
            "~~~\n",
            "  ",
            "Next\n===",
            "---\n## Other\n---",
        ]:
            with self.assertRaises(ValueError):
                section.expand({path: body})
        with self.assertRaises(ValueError):
            section.expand({"other.md": "a"})
        with self.assertRaises(ValueError):
            Section.select(path, text + "\n## Workflow\nx", "Workflow")

    def test_compare_validates_saved_result(self):
        self.cli("demo")
        result = self.cli("compare")
        self.assertIn("3/6 → 6/6", result)
        path = next(Path(".gitapagos").glob("*/run.json"))
        self.assertEqual(self.cli("compare", str(path.parent)), result)
        path.write_text(path.read_text().replace("trap", "trip"))
        self.assertIn("fingerprint", self.cli("compare", str(path), code=2))

    @unittest.skipUnless(importlib.util.find_spec("gepa"), "install GEPA")
    def test_gepa_only_rewrites_selected_body_and_hides_holdout(self):
        prompts = []

        def chat(messages, model):
            self.assertEqual(model, "frozen")
            if len(messages) == 1:
                prompts.append(str(messages))
                return "```\nCheck source facts.\n```"
            self.assertIn("No writes.", messages[0]["content"])
            self.assertIn(
                messages[1]["content"], ["training evidence", "fresh evidence"]
            )
            return "FAIL" if "Check source facts." in messages[0]["content"] else "PASS"

        with (
            patch("gitapagos.skills.chat", side_effect=chat),
            patch("gitapagos.skills.settings", return_value=("frozen", "url")),
        ):
            self.cli(
                "evolve",
                "--repo",
                "repo",
                "--skill",
                "verify-contract",
                "--section",
                "Workflow",
                "--gepa",
                "--budget",
                "1",
                "--out",
                "result",
            )
        self.assertEqual(len(prompts), 1)
        self.assertIn("training evidence", prompts[0])
        self.assertNotIn("fresh evidence", prompts[0])
        self.assertNotIn("No writes.", prompts[0])
        self.assertEqual(self.skill.read_bytes(), SEED.encode())
        patchfile = Path("result/candidate.patch").resolve()
        subprocess.run(
            ["git", "apply", "--check", str(patchfile)], cwd=self.root, check=True
        )
        self.assertIn("+Check source facts.", patchfile.read_text())
