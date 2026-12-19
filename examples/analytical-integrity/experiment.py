"""A deterministic reviewer over synthetic evidence. No model or network required."""

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from gitapagos import Case, Change, Experiment

DATA = Path(__file__).parent / "evals/analytical-integrity"
CHECKS = {
    "population": ("required_population", "measured_population"),
    "availability": ("prediction_at", "available_at"),
    "attribution": ("language", "design"),
    "multiplicity": ("procedure", "family_alpha", "tests", "raw_p"),
}
REASONS = {
    "population": "Match the measured population to the claim.",
    "availability": "Use publication time to check feature availability.",
    "attribution": "Separate descriptive comparisons from causal conclusions.",
    "multiplicity": "Check the declared familywise threshold before calling a win.",
}


def family(item):
    matches = [key for key, fields in CHECKS.items() if fields[0] in item]
    if len(matches) != 1:
        raise ValueError("Each fixture must target exactly one decision.")
    return matches[0]


def load_cases(split):
    rows = json.loads((DATA / split / "claims.json").read_text(encoding="utf-8"))
    return [Case(row["name"], row["item"], row["expected"]) for row in rows]


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Use timezone-aware timestamps.")
    return parsed


def predict(files, item, model):
    """Check structured facts. Claim wording is provided for human or agent review."""
    policy = json.loads(files["policy.json"])
    key = family(item)
    if not policy[key]:
        return "PASS"
    if any(item.get(f) is None for f in CHECKS[key]):
        return "REVIEW_REQUIRED"
    if key == "population":
        valid = item["required_population"] == item["measured_population"]
    elif key == "availability":
        valid = timestamp(item["available_at"]) <= timestamp(item["prediction_at"])
    elif key == "attribution":
        if item["language"] == "descriptive":
            return "PASS"
        if item["design"] not in ("before_after", "self_selected"):
            return "REVIEW_REQUIRED"
        valid = False
    else:
        if item["procedure"] != "Bonferroni" or item["tests"] < 1:
            return "REVIEW_REQUIRED"
        valid = Decimal(str(item["raw_p"])) * item["tests"] <= Decimal(
            str(item["family_alpha"])
        )
    return "PASS" if valid else "FAIL"


def propose(files, failures):
    """Offer two competing changes at a time, keeping the default budget small."""
    policy = json.loads(files["policy.json"])
    missed = dict.fromkeys(family(row["item"]) for row in failures)
    available = [key for key in missed if not policy[key]]
    for key in available[:2]:
        updated = json.dumps({**policy, key: True}, indent=2) + "\n"
        round_number = sum(policy.values()) + 1
        title = f"Round {round_number} · {key.title()}"
        yield Change(title, REASONS[key], {"policy.json": updated})


experiment = Experiment(
    name="Can this claim ship?",
    objective="Catch misleading claims while letting well-supported findings through.",
    model="structured-reviewer-v1",
    files=("policy.json",),
    train=load_cases("train"),
    holdout=load_cases("holdout"),
    predict=predict,
    propose=propose,
)
