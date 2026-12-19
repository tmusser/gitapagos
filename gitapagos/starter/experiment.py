"""A synthetic analytics reviewer. Change a case, then rerun the experiment."""

import json

from gitapagos import Case, Change, Experiment

BASES = {
    "recall": "actual positives",
    "precision": "predicted positives",
    "conversion": "eligible visitors",
}


def predict(files, item, model):
    """The fixed reviewer always checks arithmetic. The harness chooses extra checks."""
    rules = json.loads(files["checks.json"])
    if rules["flag_all"]:
        return "review"
    base, total, hits = item["base"], item["total"], item["hits"]
    if rules["require_evidence"] and (not base or not total or hits is None):
        return "review"
    if rules["check_denominator"] and base and base != BASES[item["metric"]]:
        return "review"
    if total and hits is not None and round(100 * hits / total) != item["percent"]:
        return "review"
    return "pass"


def propose(files, failures):
    """Translate observed failures into competing, composable rule changes."""
    rules = json.loads(files["checks.json"])
    items = [r["item"] for r in failures if r["expected"] == "review"]

    def enable(key, title, why):
        if title == "Combine both checks":
            why = (
                "Require complete counts and verify which population each metric uses."
            )
        updated = json.dumps({**rules, key: True}, indent=2) + "\n"
        return Change(title, why, {"checks.json": updated})

    if items and not any(rules.values()):
        yield enable(
            "flag_all",
            "Flag everything",
            "Send every metric to review. Can we catch every error this way?",
        )
    if any(x["base"] and x["base"] != BASES[x["metric"]] for x in items):
        title = (
            "Combine both checks"
            if rules["require_evidence"]
            else "Check the denominator"
        )
        yield enable(
            "check_denominator",
            title,
            "Check who was counted, even when the arithmetic is correct.",
        )
    if any(not x["base"] or not x["total"] or x["hits"] is None for x in items):
        title = (
            "Combine both checks" if rules["check_denominator"] else "Require evidence"
        )
        yield enable(
            "require_evidence",
            title,
            "Ask for the counts and the population behind each percentage.",
        )


def claim(name, metric, percent, hits, total, base, expected):
    return Case(
        name,
        {
            "metric": metric,
            "percent": percent,
            "hits": hits,
            "total": total,
            "base": base,
        },
        expected,
    )


experiment = Experiment(
    name="The denominator trap",
    objective="Catch misleading percentages without flagging valid claims.",
    model="rule-based-reviewer-v1",
    files=("checks.json",),
    predict=predict,
    propose=propose,
    train=[
        claim(
            "Click share called recall", "recall", 61, 61, 100, "all clicks", "review"
        ),
        claim(
            "Precision on the wrong base",
            "precision",
            80,
            8,
            10,
            "actual positives",
            "review",
        ),
        claim("Unknown population", "conversion", 30, 3, 10, None, "review"),
        claim(
            "Missing numerator",
            "precision",
            45,
            None,
            20,
            "predicted positives",
            "review",
        ),
        claim("Arithmetic error", "recall", 90, 8, 10, "actual positives", "review"),
        claim("Rounded recall", "recall", 67, 2, 3, "actual positives", "pass"),
        claim("Valid precision", "precision", 80, 8, 10, "predicted positives", "pass"),
        claim(
            "Valid conversion", "conversion", 5, 10, 200, "eligible visitors", "pass"
        ),
    ],
    holdout=[
        claim(
            "Visits instead of visitors", "conversion", 12, 12, 100, "visits", "review"
        ),
        claim(
            "Missing sample size", "recall", 78, 39, None, "actual positives", "review"
        ),
        claim(
            "Swapped recall base", "recall", 40, 2, 5, "predicted positives", "review"
        ),
        claim("Zero conversions", "conversion", 0, 0, 200, "eligible visitors", "pass"),
        claim("Correct recall", "recall", 16, 61, 381, "actual positives", "pass"),
        claim(
            "Bad precision math", "precision", 99, 3, 4, "predicted positives", "review"
        ),
    ],
)
