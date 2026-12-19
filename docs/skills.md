# Try one change to a skill

Start from the Gitápagos checkout, or install it with `python -m pip install .`
and work from a dedicated experiment folder. Keep using that same folder for
local cases and reports.

## Find a target

```bash
python -m gitapagos init --repo ../ai-engineering-skills
python -m gitapagos inspect
python -m gitapagos evolve --skill verify-contract
```

These commands need no API key. The last command previews a target and lists
headings. The first saves the resolved path in a new local
`.gitapagos/repo.json`. It leaves the linked repository untouched. For a
one-off inspection, pass `inspect --repo PATH --json` without initialization.
An explicit `--repo` takes precedence over the link, then the current folder
is the fallback.

Discovery reads one folder per skill under `skills/`, `.agents/skills/` and
`.claude/skills/`, in that order. The key is the lowercase, hyphenated
folder name. Identical copies share one entry pointing to the first file.
Different copies with the same key are ambiguous. Resolve the conflict before
running. Linked skill files and folders are skipped. Discovery never imports
another project's Python.

## Supply two sets of cases

For each skill, the inventory combines these locations by name.

| Purpose | Location |
| --- | --- |
| Shared fixtures in the linked repository | `evals/<skill>/{train,holdout}/*.json` |
| Private additions where you run the CLI | `.gitapagos/cases/<skill>/{train,holdout}/*.json` |

Use a separate working folder for unrelated projects with overlapping names.
Each JSON file holds one object or a list. Keep the answer out of the input.
Only `item` is sent to the reviewer. Optional fields such as `observed` and
`rationale` stay out of model prompts.

For example, save this training case as
`.gitapagos/cases/verify-contract/train/partial.json`.

```json
{"name":"Only lint ran","item":"Require lint and tests. Lint passed. Tests were skipped.","expected":"REVIEW_REQUIRED"}
```

Save an independent case in
`.gitapagos/cases/verify-contract/holdout/broken.json`.

```json
{"name":"Broken build","item":"Require a successful build. Build exited 1.","expected":"FAIL"}
```

Include clean PASS controls in both sets for a useful experiment. Use unique
names and inputs. The loader rejects duplicate examples across splits and
combines shared and private cases in a deterministic order. A ready inventory
row signals that headings and both sets exist. It says nothing about quality.

## Run and inspect

Use an approved chat-completions endpoint. The reviewer receives the full
skill text and each case input. GEPA receives the selected section and training
feedback. The provider may charge for both. Check your cases and model settings
before opting in.

```bash
python -m pip install '.[gepa]'
export GITAPAGOS_BASE_URL=http://127.0.0.1:8000/v1
export GITAPAGOS_MODEL=your-pinned-model-id
python -m gitapagos evolve --skill verify-contract --section Workflow --gepa --budget 2 --open
python -m gitapagos compare
```

Supply `GITAPAGOS_API_KEY` via the environment if the endpoint requires it.
The [verifier setup](../examples/verify/README.md) describes the protocol.
The adapter grades exact PASS, FAIL and REVIEW_REQUIRED verdicts from text.
It cannot exercise external tools or verify actual file edits. Use a
[custom experiment](experiments.md) for those tasks.

Choose a unique non-empty Markdown `##` heading by its exact text. Only that
body, including its subheadings, is editable. Front matter, the heading and
sibling sections are preserved. The parser handles conventional ATX headings
and fenced examples. Use that format for scope boundaries. Review the generated
text for changes in meaning even when the physical edit is small.

`compare` reads the most recent default run and lists fixes and regressions
against its original. Pass a run directory or `run.json` to inspect another
one, including a custom `--out` location. It checks the saved fingerprint and
makes no model calls. Qualifying patches are relative to the linked repository.
Inspect the diff and use `git -C ../ai-engineering-skills apply --check /absolute/path/to/candidate.patch`
before choosing whether to adopt it.
