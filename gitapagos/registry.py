"""Read a skill tree as data. Discovery never imports repository code."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .engine import Case, digest

LOCAL = Path(".gitapagos")
CONFIG = LOCAL / "repo.json"
ROOTS = ("skills", ".agents/skills", ".claude/skills")
LABELS = {"PASS", "FAIL", "REVIEW_REQUIRED"}


def safe_path(root, name):
    path = root
    for part in name.split("/"):
        if not re.fullmatch(r"[\w.-]+", part, re.ASCII) or part.lower() in {
            ".",
            "..",
            ".git",
        }:
            raise ValueError(f"Unsafe path component in {name!r}")
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Refusing symlink at {path}")
    return path


def repository(override):
    if override is not None:
        root = override
    elif safe_path(Path.cwd(), CONFIG.as_posix()).is_file():
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        if not isinstance(config, dict) or not isinstance(config.get("repo"), str):
            raise ValueError("Invalid .gitapagos/repo.json. Supply --repo explicitly.")
        root = Path(config["repo"])
    else:
        root = Path.cwd()
    if not root.is_dir():
        raise ValueError(f"Skill repository not found: {root}")
    return root.resolve()


def register(root):
    rows = inspect_repo(root)
    safe_path(Path.cwd(), CONFIG.as_posix())
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    ignore = safe_path(Path.cwd(), ".gitapagos/.gitignore")
    if not ignore.exists():
        with ignore.open("x", encoding="utf-8") as f:
            f.write("*\n")
    with CONFIG.open("x", encoding="utf-8") as f:
        json.dump({"repo": str(root)}, f, indent=2)
        f.write("\n")
    return rows


def discover(root):
    found = {}
    for folder in ROOTS:
        parent = safe_path(root, folder)
        if not parent.is_dir():
            continue
        for child in sorted(parent.iterdir()):
            if child.is_symlink() or not child.is_dir():
                continue
            path = child / "SKILL.md"
            if path.is_symlink() or not path.is_file():
                continue
            slug = child.name
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
                continue
            relative = path.relative_to(root).as_posix()
            if slug in found:
                if (root / found[slug]).read_bytes() == path.read_bytes():
                    continue
                raise ValueError(
                    f"Ambiguous skill {slug}: {found[slug]} and {relative}"
                )
            found[slug] = relative
    if not found:
        raise ValueError(
            "No skills found. Expect skills/<name>/SKILL.md, .agents/skills or .claude/skills."
        )
    return dict(sorted(found.items()))


def headings(source):
    """Return (level, title, start, body start) for unfenced ATX headings."""
    fence = None
    pos = 0
    result = []
    metadata = source.startswith(("---\n", "---\r\n"))
    for line in source.splitlines(keepends=True):
        if metadata:
            if pos and line.rstrip("\r\n") in ("---", "..."):
                metadata = False
            pos += len(line)
            continue
        stripped = line.strip()
        if fence:
            if len(stripped) >= len(fence) and set(stripped) == {fence[0]}:
                fence = None
        elif match := re.match(r"^ {0,3}(\x60{3,}|~{3,})", line):
            fence = match.group(1)
        elif match := re.match(r"^ {0,3}(#{1,2})[ \t]+(.+)", line):
            title = re.sub(r"\s+#+$", "", match.group(2).strip())
            result.append((len(match.group(1)), title, pos, pos + len(line)))
        pos += len(line)
    if metadata:
        raise ValueError("Unclosed skill metadata.")
    if fence:
        raise ValueError("Unclosed Markdown fence in skill section.")
    return result


@dataclass(frozen=True)
class Section:
    path: str
    source: str
    start: int
    end: int

    @classmethod
    def select(cls, path, source, title):
        marks = headings(source)
        matches = [
            i
            for i, (level, name, *_) in enumerate(marks)
            if level == 2 and name == title
        ]
        if len(matches) != 1:
            raise ValueError(
                "Choose exactly one unique ## heading with --section. See gitapagos inspect."
            )
        index = matches[0]
        start = marks[index][3]
        end = marks[index + 1][2] if index + 1 < len(marks) else len(source)
        if not source[start:end].strip():
            raise ValueError("Choose a non-empty section.")
        return cls(path, source, start, end)

    def seed(self):
        return {self.path: self.source[self.start : self.end]}

    def expand(self, candidate):
        if set(candidate) != {self.path}:
            raise ValueError("Unexpected edit target.")
        body = candidate[self.path]
        if body == self.seed()[self.path]:
            return {self.path: self.source}
        if (
            not body.strip()
            or headings("\n" + body)
            or re.search(r"(?m)^ {0,3}(?:=+|-+)[ \t]*\r?$", body)
        ):
            raise ValueError("A replacement must stay inside its ## section.")
        newline = "\r\n" if "\r\n" in self.source else "\n"
        body = newline.join(body.strip("\r\n").splitlines())
        return {
            self.path: self.source[: self.start]
            + newline
            + body
            + newline * 2
            + self.source[self.end :]
        }


def read_cases(root, skill):
    """Public examples and private additions use the same two split directories."""
    splits = {"train": [], "holdout": []}
    names, inputs = set(), set()
    for base, folder in [(root, "evals"), (Path.cwd(), ".gitapagos/cases")]:
        for split, bucket in splits.items():
            directory = safe_path(base, f"{folder}/{skill}/{split}")
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.json")):
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"Not a regular case file: {path}")
                payload = json.loads(path.read_text(encoding="utf-8"))
                rows = payload if isinstance(payload, list) else [payload]
                for row in rows:
                    if (
                        not isinstance(row, dict)
                        or not isinstance(row.get("name"), str)
                        or not row["name"].strip()
                    ):
                        raise ValueError(f"Expected a named case in {path}")
                    item = row.get("item")
                    expected = row.get("expected")
                    if (
                        not isinstance(item, (str, dict))
                        or not item
                        or (isinstance(item, str) and not item.strip())
                        or not isinstance(expected, str)
                        or expected not in LABELS
                    ):
                        raise ValueError(f"Bad input or verdict in {path}")
                    normalized = (
                        " ".join(item.split()).casefold()
                        if isinstance(item, str)
                        else item
                    )
                    key = digest(normalized)
                    if row["name"] in names or key in inputs:
                        raise ValueError(
                            f"Duplicate name or input across cases in {path}"
                        )
                    names.add(row["name"])
                    inputs.add(key)
                    bucket.append(Case(row["name"], item, expected))
    return splits


def inspect_repo(root):
    rows = []
    for name, path in discover(root).items():
        splits = read_cases(root, name)
        source = (root / path).read_text(encoding="utf-8")
        rows.append(
            {
                "name": name,
                "path": path,
                "sections": [
                    title for level, title, *_ in headings(source) if level == 2
                ],
                "train": len(splits["train"]),
                "holdout": len(splits["holdout"]),
            }
        )
    return rows
