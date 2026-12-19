"""Selection must improve behavior, not just the average."""

import contextlib
import io
import itertools
import json
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch as mock

from gitapagos import Case, Change, Experiment, evolve
from gitapagos.cli import STARTER, main
from gitapagos.engine import digest, patch, snapshot
from gitapagos.report import render, save
from gitapagos.starter.experiment import experiment as demo


def change(value):
    return Change("Edit", "Fix observed misses", {"skill.md": value})


def simple():
    return Experiment(
        name="Small",
        objective="get labels right",
        model="frozen",
        files=("skill.md",),
        train=[Case("train", "alpha", "new")],
        holdout=[Case("test", "beta", "new")],
        predict=lambda files, item, model: files["skill.md"].strip(),
        propose=lambda files, failures: [change("new")],
    )


class Local(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.skill = self.root / "skill.md"
        self.skill.write_text("old")

    def test_demo_reproducible_with_real_dud_and_second_generation(self):
        original = (STARTER / "checks.json").read_bytes()
        report = evolve(demo, STARTER)
        self.assertEqual(report, evolve(demo, STARTER))
        self.assertEqual(original, (STARTER / "checks.json").read_bytes())
        self.assertEqual(report.pop("fingerprint"), digest(report))
        self.assertTrue(report["ready"])
        scores = [t["train"]["after"] for t in report["trials"]]
        self.assertEqual(scores, [4, 5, 6, 6, 8])
        self.assertEqual(len(report["trials"][1]["train"]["lost"]), 3)
        self.assertIn(report["trials"][4]["parent"], (2, 3))
        self.assertEqual(
            (report["holdout"]["before"], report["holdout"]["after"]), (3, 6)
        )

    def test_training_regression_blocks_higher_score(self):
        report = evolve(demo, STARTER, budget=1)
        self.assertEqual(report["winner"], 0)
        self.assertFalse(report["ready"])
        self.assertFalse((save(report, self.root / "out") / "candidate.patch").exists())

    def test_no_holdout_improvement_no_patch(self):
        exp = replace(
            simple(), predict=lambda f, x, m: f["skill.md"] if x == "alpha" else "new"
        )
        report = evolve(exp, self.root)
        self.assertEqual(report["winner"], 1)
        self.assertFalse(report["ready"])
        self.assertIn("did not improve", report["reason"])

    def test_holdout_regression_vetoes_net_gain_without_fallback(self):
        calls = []

        def predict(files, item, model):
            calls.append((files["skill.md"], item, model))
            return files["skill.md"]

        exp = replace(
            simple(),
            predict=predict,
            propose=lambda f, misses: [change("bad"), change("new")],
            holdout=[
                Case("a", "a", "new"),
                Case("b", "b", "new"),
                Case("c", "c", "old"),
            ],
        )
        r = evolve(exp, self.root)
        self.assertFalse(r["ready"])
        self.assertEqual(r["holdout"]["lost"], ["c"])
        self.assertEqual((r["holdout"]["before"], r["holdout"]["after"]), (1, 2))
        self.assertEqual(
            [item for _, item, _ in calls], ["alpha"] * 3 + ["a", "b", "c"] * 2
        )
        self.assertTrue(all(model == exp.model for _, _, model in calls))
        self.assertEqual({f for f, x, _ in calls if x != "alpha"}, {"old", "new"})

    def test_proposer_gets_only_training_misses_and_predictor_gets_copies(self):
        def propose(files, misses):
            self.assertEqual([m["name"] for m in misses], ["train"])
            self.assertEqual(misses[0]["actual"], "old")
            misses[0]["expected"] = "spoiled"
            files["skill.md"] = "spoiled"
            return [change("new")]

        def predict(files, item, model):
            value = files.pop("skill.md")
            if isinstance(item, dict):
                item["x"] = 99
            return value

        exp = replace(
            simple(),
            propose=propose,
            predict=predict,
            train=[Case("train", {"x": 1}, "new")],
        )
        r = evolve(exp, self.root)
        self.assertTrue(r["ready"])
        self.assertEqual(r["trials"][0]["cases"][0]["item"], {"x": 1})
        self.assertEqual(r["trials"][0]["cases"][0]["expected"], "new")
        self.assertIn("-old", r["trials"][1]["patch"])

    def test_duplicate_attempts_still_consume_budget(self):
        exp = replace(
            simple(), propose=lambda f, misses: itertools.repeat(change("old"))
        )
        self.assertEqual(len(evolve(exp, self.root, budget=2)["trials"]), 1)

    def test_ties_choose_shorter_patch_then_stable_order(self):
        exp = replace(
            simple(),
            predict=lambda f, x, m: f["skill.md"][:3],
            propose=lambda f, misses: [
                change("new long"),
                change("newa"),
                change("newb"),
            ],
        )
        self.assertEqual(evolve(exp, self.root)["winner"], 2)

    def test_duplicate_inputs_and_bad_splits_fail_before_inference(self):
        exp = replace(simple(), predict=lambda *args: self.fail("unexpected inference"))
        for holdout in [
            [],
            [Case("another", "alpha", "same")],
            [Case("train", "else", "same")],
        ]:
            with self.assertRaises(ValueError):
                evolve(replace(exp, holdout=holdout), self.root)
        for budget in [0, -1, True, 1.5]:
            with self.assertRaises(ValueError):
                evolve(exp, self.root, budget=budget)

    def test_scope_and_file_validation(self):
        for name in ["../skill.md", "/etc/hosts", ".git/config", "x\\file", "foo//bar"]:
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                snapshot(self.root, (name,))
        bad = replace(
            simple(), propose=lambda *a: [Change("escape", "", {"other": "text"})]
        )
        with self.assertRaisesRegex(ValueError, "allowed file"):
            evolve(bad, self.root)
        self.skill.write_bytes(b"binary\x00file")
        with self.assertRaisesRegex(ValueError, "text file"):
            evolve(simple(), self.root)

    def test_reject_symlink(self):
        try:
            (self.root / "alias").symlink_to(self.skill)
        except OSError:
            self.skipTest("symlink creation unavailable")
        with self.assertRaisesRegex(ValueError, "Symlink"):
            snapshot(self.root, ("alias",))

    def test_source_drift_aborts_publication(self):
        def propose(*args):
            self.skill.write_text("different checkout")
            return [change("new")]

        with self.assertRaisesRegex(ValueError, "changed during"):
            evolve(replace(simple(), propose=propose), self.root)

    def test_report_does_not_execute_generated_markup(self):
        payload = "</script><script>alert(1)</script><img src=x onerror=alert(2)>"
        page = render(evolve(replace(simple(), name=payload), self.root))
        self.assertNotIn(payload, page)
        self.assertIn(r"\u003c/script>", page)
        self.assertNotIn("innerHTML", page)
        self.assertNotIn("{{script}}", page)

    @unittest.skipUnless(shutil.which("git"), "needs Git")
    def test_patch_round_trip(self):
        before = {
            "skill.md": "old",
            "tools.json": "{}\r\n",
            "plan.md": "\n",
            "prompt.txt": "",
        }
        after = {
            "skill.md": "new\nlines",
            "tools.json": "[]\r\n",
            "plan.md": "",
            "prompt.txt": "☀\u2028x\n",
        }
        for name, text in before.items():
            (self.root / name).write_bytes(text.encode())
        data = patch(before, after).encode()
        for args in [["--check"], []]:
            subprocess.run(
                ["git", "apply", *args, "-"], input=data, cwd=self.root, check=True
            )
        self.assertEqual(snapshot(self.root, tuple(after)), after)

    def test_cli_from_starter_to_output_and_no_overwrite(self):
        lab = self.root / "lab"
        out = self.root / "results"
        with (
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
            mock("webbrowser.open", return_value=True) as browser,
        ):
            self.assertEqual(main(["init", str(lab)]), 0)
            self.assertEqual(main(["init", str(lab)]), 2)
            self.assertEqual(main(["evolve", str(lab), "--open", "--out", str(out)]), 0)
            browser.assert_called_once_with((out / "report.html").resolve().as_uri())
            self.assertEqual(main(["demo", "--out", str(out)]), 2)
        self.assertEqual(
            {p.name for p in out.iterdir()},
            {"report.html", "run.json", "candidate.patch"},
        )
        result = json.loads((out / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(result, evolve(demo, STARTER))
        self.assertEqual(
            (out / "candidate.patch").read_text(),
            result["trials"][result["winner"]]["patch"],
        )

    def test_missing_proposer_fails_before_billing(self):
        exp = replace(
            simple(),
            propose=None,
            predict=lambda *_: self.fail("unexpected model call"),
        )
        with self.assertRaisesRegex(TypeError, "propose"):
            evolve(exp, self.root)

    def test_perfect_baseline_never_requests_edits(self):
        self.skill.write_text("new")
        exp = replace(simple(), propose=lambda *_: self.fail("unnecessary proposal"))
        r = evolve(exp, self.root)
        self.assertEqual(len(r["trials"]), 1)
        self.assertFalse(r["ready"])
        self.assertIn("already passed", r["reason"])
