"""Small command surface for Gitápagos."""

import argparse
import os
import runpy
import sys
import webbrowser
from pathlib import Path
from shutil import copyfile

from .capture import capture, configure
from .engine import Experiment, evolve
from .registry import inspect_repo, register, repository
from .report import save
from .skills import compare_run, configure_skills, inventory, run_skill

STARTER = Path(__file__).parent / "starter"


def parser():
    cli = argparse.ArgumentParser(
        prog="gitapagos",
        description="Survival of the diffest. Test changes to an agent harness.",
    )
    sub = cli.add_subparsers(dest="command", required=True)
    configure(sub)
    demo = sub.add_parser("demo", help="run the offline metrics challenge")
    init = sub.add_parser("init", help="copy the editable starter to a new folder")
    init.add_argument("directory", nargs="?", type=Path, default=None)
    run = sub.add_parser("evolve", help="run a trusted folder's experiment.py")
    run.add_argument("directory", nargs="?", type=Path)
    configure_skills(sub, init, run)
    run.add_argument(
        "--gepa", action="store_true", help="use the experiment's GEPA reflector"
    )
    for cmd in (demo, run):
        cmd.add_argument(
            "--open", action="store_true", help="open the field report in your browser"
        )
        cmd.add_argument(
            "--budget", type=int, default=8, help="maximum proposals (default 8)"
        )
        cmd.add_argument(
            "--out", type=Path, help="new output directory (default .gitapagos/<run>)"
        )
    return cli


def printable(value):
    return "".join(c if c.isprintable() else " " for c in str(value))


def summary(report, out):
    def score(data):
        return f"{data['before']}/{data['total']} → {data['after']}/{data['total']}"

    train = report["trials"][report["winner"]]["train"]
    print(f"\n  Gitápagos   /   {printable(report['name'])}")
    print(f"  {report['engine']}   ·   {printable(report['model'])}\n")
    for t in report["trials"]:
        metrics = t["train"]
        status = ""
        if metrics["lost"]:
            status = f"   lost {len(metrics['lost'])}"
        elif t["id"] and t["id"] == report["winner"]:
            status = "   finalist"
        print(
            f"  {t['id']:>2}   {printable(t['title']):<28} {metrics['after']}/{metrics['total']}{status}"
        )
    print(f"\n  Training  {score(train)}    Holdout  {score(report['holdout'])}")
    print(
        "  "
        + ("Ready for review" if report["ready"] else "Keep original")
        + "   ·   "
        + report["reason"]
    )
    print(f"\n  Report   {out / 'report.html'}")
    if report["ready"]:
        print(f"  Patch    {out / 'candidate.patch'}")
    print(f"  Data     {out / 'run.json'}\n")


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "capture-case":
            return capture(args)
        if args.command == "init":
            if args.repo is not None:
                if args.directory is not None:
                    raise ValueError("Choose a starter directory or --repo, not both.")
                inventory(register(repository(args.repo)))
                return 0
            args.directory = args.directory or Path("my-lab")
            args.directory.mkdir(parents=True, exist_ok=False)
            for name in ("experiment.py", "checks.json"):
                copyfile(STARTER / name, args.directory / name)
            print(
                f'Starter ready. Try python -m gitapagos evolve "{args.directory}" --open'
            )
            return 0
        if args.command == "inspect":
            inventory(inspect_repo(repository(args.repo)), args.json)
            return 0
        if args.command == "compare":
            compare_run(args.run)
            return 0
        if args.out is not None and os.path.lexists(args.out):
            raise ValueError(
                f"Output already exists. Choose a new directory: {args.out}"
            )
        demo = args.command == "demo"
        if not demo and args.skill:
            if args.directory:
                raise ValueError("Choose an experiment directory or --skill.")
            report = run_skill(args)
            if report is None:
                return 0
        else:
            if not demo and (not args.directory or args.repo or args.section):
                raise ValueError("Provide a directory or select --skill NAME.")
            root = STARTER if demo else args.directory.resolve()
            exp = runpy.run_path(str(root / "experiment.py")).get("experiment")
            if not isinstance(exp, Experiment):
                raise TypeError("Define experiment = Experiment(...) in experiment.py.")
            if not demo and args.gepa:
                print(
                    f"Running GEPA with up to {args.budget} proposals...",
                    file=sys.stderr,
                    flush=True,
                )
            report = evolve(exp, root, budget=args.budget, gepa=not demo and args.gepa)
        out = save(report, args.out, demo=demo)
        summary(report, out)
        if args.open and not webbrowser.open((out / "report.html").resolve().as_uri()):
            print("Open the report path above in your browser.", file=sys.stderr)
        return 0
    except (OSError, TypeError, ValueError, RuntimeError, ImportError) as exc:
        print(f"gitapagos: {printable(exc)}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
