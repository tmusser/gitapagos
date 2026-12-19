"""Create local, reviewable cases from deliberately minimized input on stdin."""

import json
import os
import re
import sys
from pathlib import Path

from .engine import digest

LABELS = {"PASS", "FAIL", "REVIEW_REQUIRED"}
FIELDS = {"name", "item", "expected", "observed"}
SENSITIVE = re.compile(
    r"@|://|www\.|(?:^|\s)(?:~/|/(?:home|Users|mnt|var)/|[A-Z]:\\)"
    r"|\b(?:password|passwd|token|secret|api[-_ ]?key|authorization)\s*[:=]"
    r"|\b(?:bearer\s+|sk-|gh[pousr]_|github_pat_|AKIA)[a-z0-9_.-]{6,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY|\b\d{7,}\b|(?:\d[ .()-]*){10}"
    r"|\b\d{3}-\d{2}-\d{4}\b",
    re.IGNORECASE,
)


def parse(raw):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate JSON field.")
        return dict(pairs)

    if len(raw) > 8192:
        raise ValueError("Use one short synthetic example.")
    try:
        row = json.loads(raw, object_pairs_hook=unique)
    except json.JSONDecodeError as exc:
        raise ValueError("Supply one JSON case on stdin.") from exc
    if not isinstance(row, dict) or set(row) != FIELDS:
        raise ValueError("Supply only name, item, expected and observed.")
    if any(
        not isinstance(v, str) or not v.strip() or not v.isprintable()
        for v in row.values()
    ):
        raise ValueError("Use non-empty, single-line text fields.")
    row = {k: v.strip() for k, v in row.items()}
    if len(row["name"]) > 80 or len(row["item"]) > 1200:
        raise ValueError("Limit the name to 80 characters and the input to 1200.")
    if any(row[k] not in LABELS for k in ("expected", "observed")):
        raise ValueError("Use PASS, FAIL or REVIEW_REQUIRED for both verdicts.")
    if any(SENSITIVE.search(row[k]) for k in ("name", "item")):
        raise ValueError(
            "Possible private data. Replace identifiers and secrets with synthetic facts."
        )
    return row


def fingerprint(item):
    return digest(" ".join(item.split()).casefold())


def record(skill, split, row):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", skill) or len(skill) > 64:
        raise ValueError("Use the skill folder name, e.g. verify-contract.")
    if split not in ("train", "holdout"):
        raise ValueError("Choose train or holdout.")
    path = Path(".gitapagos")
    for part in ("", "cases", skill):
        path = path / part
        if path.is_symlink():
            raise ValueError("Refusing a symlink in the local case library.")
        path.mkdir(mode=0o700, exist_ok=True)
    ignore = Path(".gitapagos/cases/.gitignore")
    if ignore.is_symlink():
        raise ValueError("Refusing a symlink for the ignore file.")
    if not ignore.exists():
        with ignore.open("x", encoding="utf-8") as f:
            f.write("*\n")
    if ignore.read_text(encoding="utf-8").strip() != "*":
        raise ValueError(
            "Expected a private cases directory with a wildcard .gitignore."
        )
    key = fingerprint(row["item"])
    # Serialize duplicate checks across both splits, including concurrent agents.
    lock = path / ".capture.lock"
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise ValueError(
            "Another capture has the lock. Check .capture.lock and retry."
        ) from exc
    try:
        for bucket in ("train", "holdout"):
            folder = path / bucket
            if folder.is_symlink():
                raise ValueError("Refusing a linked case folder.")
            for file in folder.glob("*.json"):
                if file.is_symlink() or not file.is_file():
                    raise ValueError("Refusing a linked or non-regular case.")
                previous = json.loads(file.read_text(encoding="utf-8"))
                for old in previous if isinstance(previous, list) else [previous]:
                    if (
                        not isinstance(old, dict)
                        or not isinstance(old.get("name"), str)
                        or "item" not in old
                    ):
                        raise ValueError(
                            "Invalid existing case. Check your local library."
                        )
                    if old["name"] == row["name"] or (
                        isinstance(old["item"], str) and fingerprint(old["item"]) == key
                    ):
                        raise ValueError(
                            f"Duplicate case name or input already in {bucket}."
                        )
        dest = path / split
        dest.mkdir(mode=0o700, exist_ok=True)
        target = dest / f"{key[:20]}.json"
        with (lock / "case.tmp").open("x", encoding="utf-8") as f:
            json.dump(row, f, indent=2, ensure_ascii=False, sort_keys=True)
            f.write("\n")
        os.link(lock / "case.tmp", target)
        return target
    finally:
        (lock / "case.tmp").unlink(missing_ok=True)
        lock.rmdir()


def configure(sub):
    cmd = sub.add_parser(
        "capture-case", help="preview or save a sanitized review from stdin"
    )
    cmd.add_argument("--skill", required=True, help="target skill folder name")
    cmd.add_argument("--split", choices=("train", "holdout"), default="train")
    cmd.add_argument(
        "--save", action="store_true", help="persist one sanitized case locally"
    )


def capture(args):
    row = parse(sys.stdin.read(8193))
    kind = "Control" if row["observed"] == row["expected"] else "Correction"
    if not args.save:
        print(json.dumps(row, indent=2, ensure_ascii=False))
        print(
            f"{kind} · {args.split} · preview only. Check for private data before --save.",
            file=sys.stderr,
        )
    else:
        target = record(args.skill, args.split, row)
        print(f"{kind} saved · {target}")
    return 0
