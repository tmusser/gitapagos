# Can this claim ship?

A forecast feature arrived one minute after the prediction. A promotion
started on the same day sales rose. Can your reviewer tell which conclusions
the evidence supports?

**24 synthetic cases.** Training and holdout each contain one supported claim,
one contradiction and one missing-evidence case for each decision below.

| Decision | What to check |
| --- | --- |
| Denominator | The reported population matches the metric definition. |
| Forecast leakage | A feature must be available at or before the inclusive prediction cutoff. |
| Causal language | A descriptive difference can stand. Before/after and self-selection alone cannot establish causation. |
| Multiple comparisons | For this pack's predeclared Bonferroni rule, compare raw p to family alpha divided by the number of tests, including equality. |

## Try your own reviewer without an API

From the repository root, export a set of unlabeled inputs.

```bash
python examples/analytical-integrity/score.py > challenge.json
```

Give your reviewer only the challenge and your chosen instructions. You can
use the [included Markdown skill](skills/analytical-integrity/SKILL.md).
For a blind trial, use a session without access to the checkout or answer key.

> Review each claim against the provided facts. Return a single JSON object
> mapping every input ID to PASS for a supported claim, FAIL for a demonstrated
> contradiction, or REVIEW_REQUIRED for missing evidence. Keep the IDs intact.
> Return only the JSON.

Save that response as `answers.json` and score it.

```bash
python examples/analytical-integrity/score.py --answers answers.json
```

The scorer distinguishes false approvals from false alarms. A mix-up between
FAIL and REVIEW_REQUIRED counts as an error too. Every miss includes a reason.
Incomplete answers, unknown IDs, duplicate IDs and invalid verdicts fail validation.

Add `--split holdout` to both commands only after choosing your instructions.
Use a fresh session and separate files. These examples and their answer keys
are public. Avoid treating repeated scores as independent evidence.

## Watch the offline search

```bash
python -m gitapagos evolve examples/analytical-integrity --open
```

A deliberately permissive reviewer starts with four checks disabled.
The local proposer enables one rule per candidate based on training misses.
The engine tests competing edits to [policy.json](policy.json). With the
default budget the fixture moves from 4/12 to 12/12 in each split. The
deterministic reviewer reads structured facts and does not parse claim prose.
This demonstrates the selection rule. It says nothing about a live model's lift.

## Reuse the cases

Each [training](evals/analytical-integrity/train/claims.json) and
[holdout](evals/analytical-integrity/holdout/claims.json) row contains a case
name, the item to show a reviewer, the expected label and a rationale.
The [experiment](experiment.py) converts rows to Gitápagos cases and keeps
names, answers and rationales out of the reviewer input.

Use this folder as a skill repository with a compatible runner. The skill
is named `analytical-integrity` and its decision instructions live under
`## Workflow`. For [custom agents](../../docs/experiments.md), reuse the two
case lists, replace the predictor and choose a real skill file as the target.
The offline simulator covers only the specified synthetic scenarios.

When your CLI includes `inspect`, preview the pack and count any additional
local cases with the following commands.

```bash
python -m gitapagos inspect --repo examples/analytical-integrity
python -m gitapagos evolve --repo examples/analytical-integrity --skill analytical-integrity
```

The named skill accepts both text and structured examples. The offline rule
demo and blind scorer use the 24 bundled examples only.
