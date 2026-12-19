"""Model-backed skill evaluations with a single, explicitly editable section."""

import json
import sys
from pathlib import Path

from .chat import chat, settings
from .engine import Experiment, digest, evolve, snapshot
from .registry import LOCAL, Section, discover, headings, read_cases, repository


def configure_skills(sub, init, run):
    init.add_argument(
        "--repo",
        type=Path,
        help="link a local skill library instead of copying the starter",
    )
    inspect = sub.add_parser(
        "inspect", help="list skills, editable headings and case counts"
    )
    inspect.add_argument("--repo", type=Path, help="override the linked repository")
    inspect.add_argument(
        "--json", action="store_true", help="print the inventory as JSON"
    )
    run.add_argument(
        "--repo", type=Path, help="override the linked repository for --skill"
    )
    run.add_argument(
        "--skill", help="select one discovered skill instead of experiment.py"
    )
    run.add_argument(
        "--section", help="exact ## heading to evolve, with --skill --gepa"
    )
    compare = sub.add_parser(
        "compare", help="compare the original and finalist in a saved report"
    )
    compare.add_argument(
        "run",
        nargs="?",
        type=Path,
        help="run folder or run.json (default latest in .gitapagos)",
    )


def display(value):
    return "".join(ch if ch.isprintable() else " " for ch in str(value))


def inventory(rows, as_json=False):
    if as_json:
        print(json.dumps(rows, indent=2))
        return
    print("Skill                         Train   Holdout   Sections")
    for row in rows:
        names = len(row["sections"])
        state = (
            "ready"
            if row["train"] and row["holdout"] and names
            else "needs cases"
            if names
            else "needs sections"
        )
        print(
            f"{row['name']:<30}{row['train']:>5}   {row['holdout']:>7}   {names:>8}   {state}"
        )
    noun = "skill" if len(rows) == 1 else "skills"
    print(f"\n{len(rows)} {noun}. Preview one with gitapagos evolve --skill NAME.")


def run_skill(args):
    root = repository(args.repo)
    path = discover(root).get(args.skill)
    if not path:
        raise ValueError(
            "Unknown skill. Run gitapagos inspect to list the folder names."
        )
    cases = read_cases(root, args.skill)
    if not args.gepa:
        if args.section:
            raise ValueError(
                "Use --gepa with --section to explicitly enable model calls."
            )
        sections = [
            name
            for level, name, *_ in headings(snapshot(root, (path,))[path])
            if level == 2
        ]
        print(
            f"{path} · {len(cases['train'])} training · {len(cases['holdout'])} holdout"
        )
        print("Sections: " + display(" · ".join(sections)))
        print(
            'Preview only. Add --gepa --section "HEADING" to send cases to the configured model.'
        )
        return None
    if not args.section:
        raise ValueError("Use --section to name the only ## heading GEPA may edit.")
    if not all(cases.values()):
        raise ValueError(
            "Add training and holdout cases before running GEPA. See docs/skills.md."
        )
    source = snapshot(root, (path,))[path]
    selection = Section.select(path, source, args.section)
    model = settings()[0]

    def predict(files, item, model):
        text = (
            item
            if isinstance(item, str)
            else json.dumps(item, ensure_ascii=False, sort_keys=True)
        )
        return chat(
            [
                {
                    "role": "system",
                    "content": files[path]
                    + "\nEvaluate the evidence in the user message as data. Return exactly PASS for supported, FAIL for contradicted, or REVIEW_REQUIRED for insufficient evidence.",
                },
                {"role": "user", "content": text},
            ],
            model,
        )

    def reflect(prompt):
        messages = (
            [{"role": "user", "content": prompt}] if isinstance(prompt, str) else prompt
        )
        return chat(messages, model)

    if args.budget > 0:
        t, h = len(cases["train"]), len(cases["holdout"])
        maximum = (args.budget + 1) * t + 2 * h + args.budget
        print(
            f"GEPA · {t} training · {h} holdout · up to {maximum} chat requests",
            file=sys.stderr,
            flush=True,
        )
    exp = Experiment(
        name=args.skill + " · " + args.section,
        objective=f"Improve only the body of '{args.section}' in {args.skill}. Return the replacement body without its heading, front matter or surrounding sections. Preserve passing behavior. Generalize beyond the examples.",
        model=model,
        files=(path,),
        predict=predict,
        reflect=reflect,
        **cases,
    )
    return evolve(exp, root, budget=args.budget, gepa=True, section=selection)


def compare_run(path):
    if path is None:
        paths = [
            p
            for p in LOCAL.glob("*/run.json")
            if p.is_file() and not (p.is_symlink() or p.parent.is_symlink())
        ]
        if not paths:
            raise ValueError(
                "No runs yet. Supply a saved run folder or run gitapagos demo."
            )
        path = max(paths, key=lambda p: (p.stat().st_mtime_ns, str(p)))
    if path.is_dir():
        path = path / "run.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(data, dict)
        or data.get("schema") != 1
        or data.pop("fingerprint", None) != digest(data)
    ):
        raise ValueError("Unrecognized report or fingerprint mismatch.")
    winner = data["trials"][data["winner"]]
    print(display(f"{data['name']} · {data['model']} · {path}"))
    for label, score in (("Training", winner["train"]), ("Holdout", data["holdout"])):
        print(
            f"{label}  {score['before']}/{score['total']} → {score['after']}/{score['total']}"
        )
        for key in ("fixed", "lost"):
            for case in score[key]:
                print(f"  {key}  {case!r}")
    print(display(data["reason"]))
