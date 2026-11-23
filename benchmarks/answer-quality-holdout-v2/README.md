# Review challenge set v2 (historical directory name)

This eight-case set was authored in the same development effort, from categories
already identified in review. It is a regression/challenge set, **not an
independent prospective holdout**. Freezing inputs before execution establishes
immutability, not independence from the design process. The directory and fixture
version retain their historical names so reference answers and observations do
not change.

`freeze.json`, `evaluation-lock.json` and the first observation retain their raw
legacy terminology as immutable history. The non-mutating
[classification correction](../answer-quality-review-v3/classification-corrections.json)
supersedes that terminology. Fresh evaluations default to `regression_challenge`;
no rerun of this exposed set is labeled unseen or independent.

Formats include compiler output, Python exception chains, services, CI, tracing,
payment/numerical IDs and implicit historical configuration. The public synthetic
scenarios and padding do not represent a production population. Judges use exact
authored references, independently of compressor verification; authorship was not
independent.

The [first observation](../answer-quality-review-v2/holdout-first-observation/results.json)
preserved evidence in 7/8 optimized cases. The unkeyed earlier destination was
omitted and remains a negative result. The multi-service workload passed through
unchanged because the automatic detector did not select compression. No fixture,
reference answer or observation is replaced. These results do not establish model
accuracy or generalization. See the [current review](../answer-quality-review-v3/README.md).
