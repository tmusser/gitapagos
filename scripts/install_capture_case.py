"""Install just the capture-case companion in a chosen project."""

import argparse
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "skills/capture-case/SKILL.md"
TARGETS = {"claude": ".claude", "codex": ".agents"}


def install(project, agent):
    if not project.is_dir():
        raise ValueError("Choose an existing project directory.")
    paths = []
    data = SOURCE.read_bytes()
    for key, folder in TARGETS.items():
        if agent not in ("both", key):
            continue
        path = project
        for part in [folder, "skills", "capture-case", "SKILL.md"]:
            path = path / part
            if path.is_symlink():
                raise ValueError(f"Refusing symlink: {path}")
        if path.exists() and path.read_bytes() != data:
            raise ValueError(f"Already customized. Leaving it alone: {path}")
        paths.append(path)
    for path in paths:
        path.parent.mkdir(exist_ok=True, parents=True)
        if not path.exists():
            with path.open("xb") as f:
                f.write(data)
        print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--agent", choices=[*TARGETS, "both"], required=True)
    args = parser.parse_args()
    try:
        install(args.project, args.agent)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
