import json
import runpy
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

from gitapagos import evolve

PACK = Path(__file__).resolve().parents[1] / "examples" / "analytical-integrity"
ENGINE = runpy.run_path(str(PACK / "experiment.py"))
EXP = ENGINE["experiment"]
SCORER = runpy.run_path(str(PACK / "score.py"))


class Integrity(unittest.TestCase):
    def test_balanced_distinct_cases_and_no_answers_in_model_input(self):
        seen = set()
        for split in (EXP.train, EXP.holdout):
            counts = Counter()
            for case in split:
                self.assertFalse(
                    {"expected", "observed", "rationale", "name"} & case.item.keys()
                )
                text = json.dumps(case.item, sort_keys=True)
                self.assertNotIn(text, seen)
                seen.add(text)
                counts[ENGINE["family"](case.item), case.expected] += 1
            for family in ENGINE["CHECKS"]:
                for label in ["PASS", "FAIL", "REVIEW_REQUIRED"]:
                    self.assertEqual(counts[family, label], 1)

    def test_rule_search_uses_real_engine_and_preserves_seed(self):
        seed = (PACK / "policy.json").read_bytes()
        r = evolve(EXP, PACK)
        self.assertTrue(r["ready"])
        self.assertEqual(r["holdout"]["before"], 4)
        self.assertEqual(r["holdout"]["after"], 12)
        self.assertEqual(r["holdout"]["lost"], [])
        final = r["trials"][r["winner"]]
        self.assertEqual(final["train"]["after"], 12)
        self.assertIn("diff --git a/policy.json", final["patch"])
        self.assertNotIn("claims.json", final["patch"])
        self.assertEqual((PACK / "policy.json").read_bytes(), seed)

    def test_rules_change_verdict_with_evidence(self):
        files = {"policy.json": json.dumps(dict.fromkeys(ENGINE["CHECKS"], True))}
        for item, expected in [
            (
                {
                    "prediction_at": "2026-01-01T10:00Z",
                    "available_at": "2026-01-01T11:00+01:00",
                },
                "PASS",
            ),
            (
                {
                    "prediction_at": "2026-01-01T10:00Z",
                    "available_at": "2026-01-01T10:00:01Z",
                },
                "FAIL",
            ),
            (
                {"required_population": "visitors", "measured_population": "visits"},
                "FAIL",
            ),
            (
                {"required_population": "visitors", "measured_population": None},
                "REVIEW_REQUIRED",
            ),
            ({"language": "descriptive", "design": "before_after"}, "PASS"),
            ({"language": "causal", "design": "before_after"}, "FAIL"),
            (
                {
                    "procedure": "Bonferroni",
                    "tests": 5,
                    "raw_p": 0.0100001,
                    "family_alpha": 0.05,
                },
                "FAIL",
            ),
            (
                {
                    "procedure": "Bonferroni",
                    "tests": 5,
                    "raw_p": 0.01,
                    "family_alpha": 0.05,
                },
                "PASS",
            ),
        ]:
            self.assertEqual(EXP.predict(files, item, EXP.model), expected)

    def test_blind_export_scores_both_directions(self):
        key = SCORER["cases"]("holdout")
        output = subprocess.check_output(
            [sys.executable, str(PACK / "score.py"), "--split", "holdout"]
        )
        self.assertEqual(json.loads(output), {k: v["item"] for k, v in key.items()})
        always_pass = SCORER["score"](key, dict.fromkeys(key, "PASS"))
        always_block = SCORER["score"](key, dict.fromkeys(key, "FAIL"))
        self.assertEqual(always_pass["false_approvals"], 8)
        self.assertEqual(always_block["false_alarms"], 4)
        self.assertEqual(
            SCORER["score"](key, {k: v["expected"] for k, v in key.items()})["correct"],
            12,
        )

    def test_incomplete_duplicate_or_invalid_verdicts_rejected(self):
        key = SCORER["cases"]("train")
        for answers in [
            {},
            [],
            dict.fromkeys(key, "pass"),
            {**dict.fromkeys(key, "PASS"), "extra": "FAIL"},
        ]:
            with self.assertRaises(ValueError):
                SCORER["score"](key, answers)
        with self.assertRaises(ValueError):
            json.loads('{"id":"PASS","id":"FAIL"}', object_pairs_hook=SCORER["unique"])
