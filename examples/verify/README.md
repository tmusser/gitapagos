# Can the agent tell “done” from “verified”?

The starter [SKILL.md](SKILL.md) tells a reviewer to return `PASS`, `FAIL` or
`REVIEW_REQUIRED`. Some tasks have a confident work log and no evidence.
[The experiment](experiment.py) asks GEPA to revise the skill and checks the
verdicts against five training tasks and four holdout tasks.

From the Gitápagos checkout, use a virtual environment with Python 3.10–3.15.

```bash
python -m pip install '.[gepa]'
export GITAPAGOS_BASE_URL=http://127.0.0.1:8000/v1
export GITAPAGOS_MODEL=your-pinned-model-id
python -m gitapagos evolve examples/verify --gepa --budget 2 --open
```

Point the URL at your running chat-completions service and substitute its
model ID. If needed, set `GITAPAGOS_API_KEY` through your environment. Only
HTTPS and loopback HTTP are accepted. The service must support system messages
and return text in `choices[0].message.content`.

**Before running.** The example sends the skill and cases to that service,
which may charge for requests. The reflector sees training feedback. Only the
fixed reviewer receives holdout inputs. The runner keeps expected holdout
answers locally. A two-proposal run uses up to 15 training requests, two
reflection requests and eight holdout requests for this single-file example.
The budget counts proposals. Set spending and token limits at the provider.

## Try a real skill

Copy this directory to a fresh location. Replace the skill and the cases with
a small set of actual failures plus some tasks you cannot afford to break.
Keep the output vocabulary aligned with the labels. For example, try a copy of
[verify-contract](https://github.com/tmusser/ai-engineering-skills/blob/main/skills/verify-contract/SKILL.md)
and use snippets of real task contracts and verification logs after removing
sensitive information.

The included adapter tests verdicts from text. An agent that needs tools or
a working directory should use its own [predict function](../../docs/experiments.md).
Inspect the diff for lost instructions, altered front matter, memorized answers
and excessive refusals before applying any patch. If the seed passes everything,
add harder examples from actual misses.
