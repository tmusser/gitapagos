# Gitápagos

**Survival of the diffest.** Freeze the model. Evolve everything else.

Give Gitápagos a skill, a few tasks your agent missed, and a few it already gets
right. It tries edits, tests them against the same model, and offers a Git patch
only when the finalist improves on fresh cases without breaking a passing one.

## Take the finch for a spin

Python 3.10+. The demo runs locally with no install, API key, or network calls.

```bash
git clone https://github.com/tmusser/gitapagos.git
cd gitapagos
python -m gitapagos demo --open
```

**The denominator trap.** A reviewer sees 61 of 100 clicks and approves
“61% recall.” The division checks out. The population is wrong.

Select **Flag everything** and open **Training**. That edit lifts the score from
4/8 to 5/8 while breaking three valid claims. Gitápagos rejects it. Hit **Replay**
to see the two checks that survive.

[![Gitápagos field report showing the winning two-line patch and its training and holdout scores](docs/field-report.png)](docs/field-report.png)

The demo uses a deterministic reviewer and 14 synthetic cases. Its 3/6 → 6/6
holdout result shows how the selection rule works. Real model gains depend on
your cases, agent and evaluator.

**Can this claim ship?** [Test your reviewer on 24 analytical claims](examples/analytical-integrity/README.md)
covering denominator errors, forecast leakage, causal language and multiple
comparisons. Export a blind challenge and score the answers without an API key.

## Bring your own failures

| I want to… | Start here |
| --- | --- |
| Experiment offline | Run `python -m gitapagos init my-lab` and edit the starter cases. |
| Evolve a Markdown skill with an LLM | Try the [GEPA verifier](examples/verify/README.md) with a chat endpoint. |
| Inspect a skill library | [Link a repo](docs/skills.md) with `python -m gitapagos init --repo ../ai-engineering-skills`, then run `python -m gitapagos inspect`. |
| Connect an existing agent | Write [a small experiment](docs/experiments.md) for its prompts, tool definitions, skills or planning instructions. |

For a complete local run with a patch you can inspect, start from the repository root.

```bash
python -m gitapagos init my-lab
python -m gitapagos evolve my-lab --out first-run --open
git apply --check --directory=my-lab first-run/candidate.patch
```

Each run writes a standalone **report.html** and **run.json**. A qualifying
change also gets **candidate.patch**. The originals stay in place. You decide
what to apply. Omit `--out` for a new folder under `.gitapagos/` or omit
`--open` for a terminal-only run.

## What earns a patch?

1. **Search on the training cases.** A local proposer can compose rules from
   failures. Optional [GEPA](https://github.com/gepa-ai/gepa) uses model
   reflection to propose text edits. Both paths score each distinct harness.
2. **Choose one finalist.** It must fix a training miss and preserve every
   original pass. Ties favor the shorter patch.
3. **Check fresh cases once.** Compare the finalist with the original on the
   holdout. A tie or any lost pass keeps the original. No second chances on
   the same holdout within a run.

Gitápagos is a companion to [AI Engineering Skills](https://github.com/tmusser/ai-engineering-skills).
Use those skills to guide the agent. Use Gitápagos to test proposed changes
to a copy before editing the skills you depend on.

**Keep a good catch.** The [capture-case companion](docs/capture-case.md) turns
a correction or a successful review from Claude Code or Codex into a local,
sanitized example. Preview it or save it for a future evaluation.

**Trust boundary.** Only run experiments you trust. Each experiment is Python
code. Reports include inputs, expected answers, outputs and diffs. Review them
before sharing.

[Experiment guide](docs/experiments.md) · [Model setup](examples/verify/README.md) ·
[Research inspiration](https://arxiv.org/abs/2611.25380) · [MIT license](LICENSE)
