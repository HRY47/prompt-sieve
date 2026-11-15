# Phase3-v1 assessment

The campaign completed exactly **24 sessions** under the approved plan. All
24 passed independent correctness and activation checks. The observed aggregate
provider input-plus-output reduction was **53,535 tokens (7.19%)**, including all
integration overhead. The earlier activation-v2 result was not pooled into it.

The task-cluster 95% interval is **-2.89% to 17.09%**. It includes
increased consumption, so these data do not establish a reliable general savings
rate. Six constructed tasks and two paired trials offer limited precision.

| Predeclared origin | Baseline total | Optimized total | Observed change |
|---|---:|---:|---:|
| Four remaining pilot tasks | 494,454 | 418,323 | 15.40% fewer tokens |
| Two new holdout tasks | 250,375 | 272,971 | **9.02% more tokens** |
| All tasks | 744,829 | 691,294 | 7.19% fewer tokens |

Both new tasks used more tokens overall: byte ranges +10.95%, compilation/names
+7.25%. At the individual-pair level, the adverse second trials used 29.46% and
16.42% more tokens respectively. All conditions still solved the tasks.

The short-output control used 11.29% fewer session tokens in aggregate despite
transforming no text. Its difference cannot be credited to compression. This,
the holdout increases and the wide interval demonstrate the importance of agent
trajectory and other session variability. The weighted aggregate remains useful
as a description of these runs; it is not an isolated causal compressor effect.

Compression delivery itself is verified: **18/18 eligible optimized diagnostic
outputs** changed, preserved required diagnostics, matched the Codex transcript
exactly, and have byte-verified original backups. All 48 routed outputs matched
the transcript; baseline originals and short controls remained unchanged.

Summed CLI runtime was **257.63 s baseline versus 254.59 s optimized**, a 3.04 s
(1.18%) observed decrease. The paired mean latency-difference interval spans
zero. Compression work totaled **273.31 ms**, and measured wrapper delivery
overhead totaled **275.39 ms**. These results do not establish a latency benefit.

No final task regressions, activation failures, missing required usage, reported
CLI retries or billing warnings occurred. There were 24 explicitly permitted
helper-alias warnings. An offline exporter metadata-path error was corrected and
recorded; no live session or frozen experiment file was changed or repeated.
Actual billing and cash savings remain unknown. There were no API fallbacks,
purchases, top-ups, additional sessions, pushes, publications, releases or issue
closures.

The credible result is verified wrapper activation with complete, mixed
real-agent measurements. A broad README savings percentage, guaranteed accuracy,
speedup or subscription cash-savings claim is not justified. If another phase is
approved, prioritize more repetitions on genuinely new tasks and retain the
unchanged-output controls. No such phase is authorized or started.

The [complete report](report.md), [raw provider usage](provider-usage.json),
[per-session CSV](per-session.csv), [per-pair CSV](per-pair.csv),
[verification](verification.json) and [final integrity audit](final-audit.json)
retain the evidence, including adverse results. All 146 snapshotted frozen files
remain unchanged, and a second hash-verified copy of all 138 private evidence
files is retained under `/tmp/benchmark-results/promptsieve-phase3-v1-evidence`.
