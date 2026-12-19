# A small experiment

Pick one decision that recurs in your workflow. Capture a few failures and a
few correct outcomes. Set aside fresh cases **before** looking at candidate
scores. Vary the inputs across the split, including the easy cases.

An experiment folder has a trusted `experiment.py` and the files you let
Gitápagos change in memory. Run `python -m gitapagos init my-lab` for a
working local example. The [starter](../gitapagos/starter/experiment.py)
shows how a proposer can combine more than one fix.

## The contract

```python
from gitapagos import Case, Change, Experiment


def predict(files, item, model):
    # This miniature agent routes work using a comma-separated set of keywords.
    words = files["routing.txt"].strip().split(",")
    return "review" if any(word in item.split() for word in words) else "pass"


def propose(files, failures):
    for row in failures:
        if row["expected"] == "review":
            for word in row["item"].split():
                updated = files["routing.txt"].strip() + "," + word + "\n"
                yield Change("Check " + word, "A missed review contained this word.",
                             {"routing.txt": updated})


experiment = Experiment(
    name="Route sensitive edits",
    objective="Identify work that needs a second reviewer.",
    model="keyword-router-v1",
    files=("routing.txt",),
    train=[Case("Tax", "update tax", "review"),
           Case("Docs", "update docs", "pass")],
    holdout=[Case("Invoice", "change tax rules", "review"),
             Case("Formatting", "format docs", "pass")],
    predict=predict,
    propose=propose,
)
```

Save that code as `router/experiment.py`. Put the single word `payroll` in
`router/routing.txt`. Run `python -m gitapagos evolve router --open`. The
keyword `update` breaks the docs case. The keyword `tax` survives.

| Input | Meaning |
| --- | --- |
| `files` | Tuple of existing UTF-8 files under the experiment folder. Paths use ASCII letters, digits, dots, slashes, underscores and hyphens. No symlinks or traversal. |
| `Case(name, item, expected)` | Unique name, JSON input and expected string. The runner rejects repeated inputs across or within splits. |
| `predict(files, item, model)` | Receives copied file contents, one input and the fixed model ID. Return a string. Each exact match earns one pass. Convert structured outputs to a stable label if needed. |
| `propose(files, failures)` | Local search gets the current file map and missed training rows. Yield `Change(title, reason, edits)` with complete replacements for changed files. |
| `reflect(prompt)` | With `--gepa`, supply an LLM callable accepting text or chat messages and returning text. GEPA handles proposal generation. See the [verifier](../examples/verify/experiment.py). |

For a multi-file harness, list paths such as `prompt.md`, `tools.json`,
`skills/check/SKILL.md` and `plan.md` in `files`. In `predict`, give these
contents to your agent in their normal roles. Validate any generated schemas
and keep executable tools, credentials, permissions, model configuration and
the grader outside the edit surface. Run agents with side effects in an
isolated environment. The runner does not sandbox Python or enforce what a
custom callback does.

## Reading the results

- **Local search** scores siblings against their parent, keeps a strict
  improvement that preserves all previous passes, then proposes from the
  remaining misses. It stops on a plateau, perfect score or budget exhaustion.
- **GEPA** steers exploration with training feedback and its own selection
  policy. Gitápagos scores each distinct proposal on the full training set,
  caches those predictions for GEPA and chooses the best eligible candidate
  against the original. The finalist can differ from GEPA's preferred candidate.
- **Budget** defaults to eight proposal attempts. Duplicates count but reuse
  earlier results. For *B* attempts, *T* training cases and *H* holdout cases,
  allow up to `(B + 1) × T + 2 × H` predictor calls plus reflection. A predictor
  can itself make multiple requests.
- **Decision** requires a strict gain and no lost passes on both sets. A valid
  run exits zero even when the original wins. Inspect `ready` in `run.json`
  for automation. Invalid setup and execution errors produce no recommendation.

The report records candidate parents, per-case outcomes, diffs against the
original, content hashes, model ID and a fingerprint of the result. Archive
your experiment code, inputs, provider settings and original harness alongside
it for reproducibility. The fingerprint identifies the recorded run data. It
cannot guarantee a provider served identical weights.

Review the patch before using it. With the README's local example, run
`git apply --directory=my-lab first-run/candidate.patch` from the checkout
root to adopt it. A new experiment should use new holdout cases. A single
pass on a small sample is weak evidence for a stochastic model.

## Check the implementation

```bash
python -m unittest discover -v
python -m pip install '.[gepa]' playwright
python -m playwright install chromium --only-shell
GITAPAGOS_BROWSER_TESTS=1 python -m unittest discover -v
```

The first command needs only Python and Git. Optional checks run the real
GEPA package with a scripted reflector, a loopback chat service and a browser.
No provider key is used.
