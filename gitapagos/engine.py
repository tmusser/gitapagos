"""Score immutable copies of a harness. Only the finalist gets a holdout run."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import asdict, dataclass
from difflib import unified_diff
from hashlib import sha256
from itertools import islice
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Case:
    name: str
    item: Any  # JSON input passed to the agent, without the answer key
    expected: str


@dataclass(frozen=True)
class Change:
    title: str
    reason: str
    edits: dict[str, str]  # relative file name -> complete replacement text


@dataclass(frozen=True)
class Experiment:
    name: str
    objective: str
    model: str
    files: tuple[str, ...]
    train: list[Case]
    holdout: list[Case]
    predict: Callable[[dict[str, str], Any, str], str]
    propose: Callable[[dict[str, str], list[dict]], Iterable[Change]] | None = None
    reflect: Callable | None = None  # GEPA language model


def digest(value):
    data = json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False)
    return sha256(data.encode()).hexdigest()


def snapshot(root: Path, names: tuple[str, ...]) -> dict[str, str]:
    """Allow only unambiguous, repo-relative patch paths and regular UTF-8 files."""
    if not names or len(set(names)) != len(names):
        raise ValueError("Choose at least one unique harness file.")
    files = {}
    for name in names:
        path = root
        for part in name.split("/"):
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", part) or part.lower() in {
                ".",
                "..",
                ".git",
            }:
                raise ValueError(f"Unsafe harness path: {name!r}")
            path = path / part
            if path.is_symlink():
                raise ValueError(f"Symlink in harness path: {name!r}")
        if not path.is_file():
            raise ValueError(f"Missing harness file: {name}")
        files[name] = path.read_bytes().decode("utf-8")
        if "\0" in files[name]:
            raise ValueError(f"Expected a text file: {name}")
    return files


def git_lines(text):
    # Git splits only on LF. Keep CRLF and Unicode line separators intact.
    *rows, last = text.split("\n")
    return [line + "\n" for line in rows] + ([last] if last else [])


def patch(before, after):
    """A portable git apply patch, including unterminated last lines."""
    lines = []
    for name in sorted(before):
        if before[name] == after[name]:
            continue
        lines.append(f"diff --git a/{name} b/{name}\n")
        for line in unified_diff(
            git_lines(before[name]),
            git_lines(after[name]),
            fromfile=f"a/{name}",
            tofile=f"b/{name}",
        ):
            lines.append(
                line
                if line.endswith("\n")
                else line + "\n\\ No newline at end of file\n"
            )
    return "".join(lines)


def check_cases(exp):
    if not exp.train or not exp.holdout:
        raise ValueError("Both training and holdout cases are required.")
    if not exp.model.strip() or not exp.objective.strip():
        raise ValueError("Set a fixed model ID and objective.")
    names = set()
    items = set()
    for case in [*exp.train, *exp.holdout]:
        if not isinstance(case, Case) or not isinstance(case.expected, str):
            raise TypeError("Each Case needs an expected string.")
        if not case.name or case.name in names or digest(case.item) in items:
            raise ValueError(
                f"Duplicate or empty case name, or repeated input: {case.name}"
            )
        names.add(case.name)
        items.add(digest(case.item))


def compare(before, after):
    good = {r["name"] for r in before if r["pass"]}
    now = {r["name"] for r in after if r["pass"]}
    return {
        "before": len(good),
        "after": len(now),
        "total": len(before),
        "fixed": sorted(now - good),
        "lost": sorted(good - now),
    }


class Search:
    def __init__(self, exp, files):
        self.exp = exp
        self.files = []
        self.trials = []
        self.seen = {}
        self.add(
            None, "Original harness", "The starting point for every comparison.", files
        )

    def evaluate(self, files, cases):
        results = []
        for case in cases:
            actual = self.exp.predict(files.copy(), deepcopy(case.item), self.exp.model)
            if not isinstance(actual, str):
                raise TypeError(f"predict must return a string for {case.name}")
            results.append(
                {**asdict(case), "actual": actual, "pass": actual == case.expected}
            )
        return results

    def add(self, parent, title, reason, files):
        if self.files and files.keys() != self.files[0].keys():
            raise ValueError("A proposal changed the allowed file list.")
        if any(not isinstance(v, str) or "\0" in v for v in files.values()):
            raise ValueError("Harness replacements must be text.")
        key = digest(files)
        if key in self.seen:
            return self.seen[key]
        rows = self.evaluate(files, self.exp.train)
        index = len(self.trials)
        self.seen[key] = index
        self.files.append(files.copy())
        self.trials.append(
            {
                "id": index,
                "parent": parent,
                "title": title,
                "reason": reason,
                "sha256": key,
                "patch": patch(self.files[0], files),
                "cases": rows,
                "train": compare(self.trials[0]["cases"] if index else rows, rows),
            }
        )
        return index

    def best(self, parent, candidates):
        """Require a strict gain with zero lost passes. Prefer a smaller patch on ties."""
        viable = [parent]
        for index in candidates:
            delta = compare(self.trials[parent]["cases"], self.trials[index]["cases"])
            if delta["fixed"] and not delta["lost"]:
                viable.append(index)
        return max(
            viable,
            key=lambda i: (
                self.trials[i]["train"]["after"],
                -len(self.trials[i]["patch"]),
                -i,
            ),
        )

    def local(self, budget):
        current = 0
        while budget:
            misses = [r for r in self.trials[current]["cases"] if not r["pass"]]
            if not misses:
                break
            batch = self.exp.propose(self.files[current].copy(), deepcopy(misses))
            children = []
            for change in islice(batch, budget):
                budget -= 1
                new = {**self.files[current], **change.edits}
                children.append(self.add(current, change.title, change.reason, new))
            winner = self.best(current, children)
            if winner == current:
                break
            current = winner
        return current


def evolve(exp: Experiment, root: Path, *, budget=8, gepa=False, section=None) -> dict:
    """Run one search. No source file is ever written by the engine."""
    if type(budget) is not int or budget < 1:
        raise ValueError("Use a positive integer for --budget.")
    check_cases(exp)
    original = snapshot(Path(root), exp.files)
    if section is not None and (not gepa or {section.path: section.source} != original):
        raise ValueError("A scoped edit needs GEPA and the unchanged source skill.")
    # Check the selected engine before even a baseline model call can incur cost.
    if gepa:
        from .reflection import optimize, preflight

        oa = preflight(exp)
    elif not callable(exp.propose):
        raise TypeError("Define propose or use --gepa with a reflection model.")
    search = Search(exp, original)
    winner = optimize(search, budget, oa, section) if gepa else search.local(budget)

    # Lock selection before the first holdout call. Never try a runner-up here.
    baseline = search.evaluate(original, exp.holdout)
    final = search.evaluate(search.files[winner], exp.holdout) if winner else baseline
    holdout = compare(baseline, final)
    if all(row["pass"] for row in search.trials[0]["cases"]):
        reason = "The original already passed every training case."
    elif not winner:
        reason = "No change improved training without breaking a passing case."
    elif holdout["lost"]:
        reason = "The finalist broke a previously passing holdout case."
    elif not holdout["fixed"]:
        reason = "The finalist did not improve the holdout score."
    else:
        reason = "The finalist improved both sets without losing a passing case."
    ready = bool(winner and holdout["fixed"] and not holdout["lost"])
    if snapshot(Path(root), exp.files) != original:
        raise ValueError(
            "Harness files changed during the run. Rerun on a stable copy."
        )
    report = {
        "schema": 1,
        "name": exp.name,
        "objective": exp.objective,
        "model": exp.model,
        "engine": "GEPA" if gepa else "Local search",
        "budget": budget,
        "files": list(exp.files),
        "trials": search.trials,
        "winner": winner,
        "holdout": {**holdout, "baseline": baseline, "final": final},
        "ready": ready,
        "reason": reason,
    }
    report["fingerprint"] = digest(report)
    return report
