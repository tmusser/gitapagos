"""Export a blind challenge or score one complete set of reviewer verdicts."""

import argparse
import hashlib
import json
from pathlib import Path

DATA = Path(__file__).parent / "evals/analytical-integrity"
LABELS = {"PASS", "FAIL", "REVIEW_REQUIRED"}


def cases(split):
    rows = json.loads((DATA / split / "claims.json").read_text(encoding="utf-8"))
    result = {}
    for row in rows:
        text = json.dumps(row["item"], sort_keys=True).encode()
        key = hashlib.sha256(text).hexdigest()[:12]
        if key in result:
            raise ValueError("Duplicate input in the pack.")
        result[key] = row
    return dict(sorted(result.items()))


def score(key, answers):
    if not isinstance(answers, dict) or answers.keys() != key.keys():
        raise ValueError("Supply exactly one verdict for every exported ID.")
    errors = []
    for ident, row in key.items():
        actual = answers[ident]
        if not isinstance(actual, str) or actual not in LABELS:
            raise ValueError(f"Invalid verdict for {ident}.")
        if actual != row["expected"]:
            errors.append(
                {
                    "id": ident,
                    "name": row["name"],
                    "observed": actual,
                    "expected": row["expected"],
                    "why": row["rationale"],
                }
            )
    return {
        "correct": len(key) - len(errors),
        "total": len(key),
        "false_approvals": sum(e["observed"] == "PASS" for e in errors),
        "false_alarms": sum(e["expected"] == "PASS" for e in errors),
        "errors": errors,
    }


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Repeated answer ID.")
    return dict(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("train", "holdout"), default="train")
    parser.add_argument(
        "--answers", type=Path, help="JSON mapping of exported IDs to verdicts"
    )
    args = parser.parse_args()
    key = cases(args.split)
    try:
        if args.answers:
            answers = json.loads(
                args.answers.read_text(encoding="utf-8"), object_pairs_hook=unique
            )
            result = score(key, answers)
        else:
            result = {ident: row["item"] for ident, row in key.items()}
        print(json.dumps(result, indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
