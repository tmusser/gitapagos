"""Optional GEPA integration. GEPA only sees training examples."""

from .engine import digest


def preflight(exp):
    try:
        from gepa import optimize_anything as oa
    except ImportError as exc:
        raise ValueError("Install GEPA with python -m pip install '.[gepa]'") from exc
    if not callable(exp.reflect):
        raise TypeError(
            "Define a reflect(prompt) callable in your Experiment for --gepa."
        )
    return oa


def optimize(search, budget, oa, section=None):
    exp = search.exp
    if all(row["pass"] for row in search.trials[0]["cases"]):
        return 0

    def expand(candidate):
        return section.expand(candidate) if section else candidate

    class Parents:
        index = 0

        def on_proposal_start(self, event):
            self.index = search.seen[digest(expand(event["parent_candidate"]))]

    class Quiet:
        # The default logger prints the full, untrusted candidate to the terminal.
        def log(self, message):
            pass

    parents = Parents()

    def evaluate(candidate, example):
        # Cache a complete training pass even when GEPA requests a minibatch.
        # This gives every distinct proposal a comparable score in the report.
        idx = search.add(
            parents.index,
            f"Reflection {len(search.trials)}",
            "GEPA proposed a revision from training feedback.",
            expand(candidate),
        )
        row = search.trials[idx]["cases"][example]
        return float(row["pass"]), {
            "case": row["item"],
            "expected": row["expected"],
            "observed": row["actual"],
        }

    config = oa.GEPAConfig(
        engine=oa.EngineConfig(
            max_candidate_proposals=budget,
            parallel=False,
            use_cloudpickle=False,
            seed=0,
            raise_on_exception=True,
        ),
        reflection=oa.ReflectionConfig(
            reflection_lm=exp.reflect,
            reflection_minibatch_size=min(3, len(exp.train)),
        ),
        callbacks=[parents],
        tracking=oa.TrackingConfig(logger=Quiet()),
    )
    oa.optimize_anything(
        seed_candidate=section.seed() if section else search.files[0].copy(),
        evaluator=evaluate,
        dataset=list(range(len(exp.train))),
        objective=exp.objective,
        config=config,
    )
    # GEPA steers the exploration. The same strict promotion policy applies
    # across engines even if GEPA's own highest-scoring revision lost a case.
    return search.best(0, range(1, len(search.trials)))
