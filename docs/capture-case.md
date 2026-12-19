# Catch one decision while it is fresh

A reviewer approved a denominator mismatch. Preserve a small, synthetic
example of that decision. Capture a clean claim as well, so a reviewer that
flags everything has something to lose.

## Use in an agent session

From the Gitápagos checkout, install the CLI in the environment your agent
uses and copy the companion into the project where you work.

```bash
python -m pip install .
python scripts/install_capture_case.py ../my-project --agent both
```

Use `--agent claude` or `--agent codex` for one project layout. The installer
writes only the [skill](../skills/capture-case/SKILL.md) under the chosen
project's `.claude/skills/` or `.agents/skills/`. It refuses conflicting copies.
No user-wide configuration is changed.

In [Claude Code](https://code.claude.com/docs/en/skills) use
`/capture-case`. In [Codex](https://developers.openai.com/codex/skills/)
invoke `$capture-case`. For example, from the project root, ask the agent to do this.

> Capture this verify-contract miss. The review passed a report claiming
> 10% of invitees responded. The calculation used 5 responses from 50
> openers but we invited 200 people. The reviewer should have failed it.
> Keep a synthetic version in training.

The skill constructs a minimal analogue, preserves the correct decision and
saves only on an explicit request. Ask for a preview to inspect it first.
There is no background watcher.

## Use from a terminal

Run from your experiment workspace. Omit `--save` to preview without writing.

```bash
python -m gitapagos capture-case --skill verify-contract --save <<'CASE'
{"name":"Invite response","item":"The report claims 20% of invitees responded. It used 6 responses and 30 openers. There were 90 invitees.","observed":"PASS","expected":"FAIL"}
CASE
```

Cases live under `.gitapagos/cases/<skill>/<split>/` in the working folder.
Keep using this folder when you evaluate. Training is the default. Use
`--split holdout` only for independent cases reserved for final evaluation.
A corrected example has different observed and expected verdicts. A control
has matching verdicts. Allowed values are PASS, FAIL and REVIEW_REQUIRED.
Duplicate local names and equivalent text inputs across both splits are rejected.

The CLI expects exactly those four fields on stdin. It blocks common secret,
URL, contact and identifier patterns. That check can miss private information
and flag harmless text. Construct synthetic inputs **before** invoking the CLI.
Avoid raw logs, real account identifiers and confidential metrics. A local
ignore file helps keep new cases out of Git. Check your project's own sharing,
backup and retention settings. Capture never calls a model or uploads cases.

## Use in a Python experiment

For a custom [experiment](experiments.md), extract only the intended input
and answer. Keep the previous verdict out of the prediction.

```python
import json
from pathlib import Path
from gitapagos import Case

def captured(skill, split):
    folder = Path(".gitapagos/cases") / skill / split
    for path in sorted(folder.glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        yield Case(row["name"], row["item"], row["expected"])
```

Pass separate lists for training and holdout. Review the cases before sending
them to a model provider.
