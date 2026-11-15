"""Paired aggregation, task-cluster bootstrap, CSV and Markdown exports."""
from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path


def complete_sum(values):
    values = list(values)
    return sum(values) if values and all(v is not None for v in values) else None


def fraction_saved(baseline, optimized):
    return 1-optimized/baseline if baseline and optimized is not None else None


def pairs(records):
    grouped = defaultdict(lambda: defaultdict(list))
    for r in records:
        grouped[(r["integration"],r["task"],r["repeat"])][r["arm"]].append(r)
    result = []
    for (integration,task,repeat),arms in sorted(grouped.items()):
        if set(arms) != {"baseline","optimized"}:
            continue
        pair = dict(integration=integration,task=task,repeat=repeat)
        for arm,attempts in arms.items():
            last = max(attempts,key=lambda r:r["attempt"])
            traces = [t for r in attempts for t in r["trace"]]
            usage = {key:complete_sum((r.get("usage") or {}).get(key) for r in attempts)
                for key in ("input_tokens","output_tokens","reasoning_tokens","cached_input_tokens","cache_write_tokens")}
            pair[arm] = dict(success=last["success"],attempts=len(attempts),
                wall_seconds=sum(r["metrics"]["wall_seconds"] for r in attempts),
                overhead_seconds=sum(t["overhead_seconds"] for t in traces),
                visible_text_tokens=complete_sum(t["visible_text_tokens"] if r["success_kind"]=="fixture_oracle" or t["evidence"]=="model_visible_transcript" else None for r in attempts for t in r["trace"]),
                raw_text_tokens=sum(t["raw_text_tokens"] for t in traces),
                proxy_tokens=complete_sum(r["single_exposure_request_proxy_tokens"] for r in attempts),
                estimated_cost_usd=complete_sum(r["estimated_api_cost"]["usd"] for r in attempts),
                usage=usage,trace=traces)
        pair["regression"] = pair["baseline"]["success"] and not pair["optimized"]["success"]
        pair["improvement"] = not pair["baseline"]["success"] and pair["optimized"]["success"]
        pair["both_successful"] = pair["baseline"]["success"] and pair["optimized"]["success"]
        result.append(pair)
    return result


def bootstrap(rows, statistic, seed=47, samples=2000):
    """Resample tasks, keeping repeats/arms together; no trial independence claim."""
    clusters = defaultdict(list)
    for row in rows:
        clusters[row["task"]].append(row)
    if len(clusters) < 2:
        return None
    keys = sorted(clusters)
    rng = random.Random(seed)
    values = []
    for _ in range(samples):
        sample = [r for key in rng.choices(keys,k=len(keys)) for r in clusters[key]]
        value = statistic(sample)
        if value is not None:
            values.append(value)
    values.sort()
    if not values:
        return None
    return [values[int(.025*(len(values)-1))],values[int(.975*(len(values)-1))]]


def summarize(result):
    all_pairs = pairs(result["records"])
    summary = {}
    for integration in sorted({p["integration"] for p in all_pairs}):
        rows = [p for p in all_pairs if p["integration"] == integration]
        if not rows:
            continue
        group = dict(pairs=len(rows),unique_tasks=len({p["task"] for p in rows}),
            regressions=sum(p["regression"] for p in rows),improvements=sum(p["improvement"] for p in rows),
            both_failed=sum(not p["baseline"]["success"] and not p["optimized"]["success"] for p in rows),
            both_successful=sum(p["both_successful"] for p in rows))
        for arm in ("baseline","optimized"):
            successes = sum(p[arm]["success"] for p in rows)
            traces = [t for p in rows for t in p[arm]["trace"]]
            costs = complete_sum(p[arm]["estimated_cost_usd"] for p in rows)
            group[arm] = dict(successes=successes, success_rate=successes/len(rows),
                total_wall_seconds=sum(p[arm]["wall_seconds"] for p in rows),
                mean_wall_seconds=sum(p[arm]["wall_seconds"] for p in rows)/len(rows),
                total_overhead_seconds=sum(p[arm]["overhead_seconds"] for p in rows),
                retries=sum(p[arm]["attempts"]-1 for p in rows),
                visible_text_tokens=complete_sum(p[arm]["visible_text_tokens"] for p in rows),
                single_exposure_request_proxy_tokens=complete_sum(p[arm]["proxy_tokens"] for p in rows),
                reported_usage={k:complete_sum(p[arm]["usage"][k] for p in rows) for k in rows[0][arm]["usage"]},
                estimated_api_cost_usd=costs,
                estimated_api_cost_per_success_usd=costs/successes if costs is not None and successes else None,
                observed_outputs=len(traces),eligible_outputs=sum(t["eligible"] for t in traces),
                changed_outputs=sum(t["changed"] for t in traces),
                model_visible_compressed_outputs=sum(t["changed"] and t["evidence"]=="model_visible_transcript" for t in traces),
                skip_reasons=dict(Counter(t["reason"] for t in traces if not t["changed"])),
                fallback_or_no_gain_outputs=sum(t["reason"]=="safeguard_or_no_gain_or_storage_fallback" for t in traces))
        b,o = group["baseline"],group["optimized"]
        group["observed_text_savings_fraction"] = fraction_saved(b["visible_text_tokens"],o["visible_text_tokens"])
        good = [p for p in rows if p["both_successful"]]
        group["successful_pairs_text_savings_fraction"] = fraction_saved(
            complete_sum(p["baseline"]["visible_text_tokens"] for p in good),
            complete_sum(p["optimized"]["visible_text_tokens"] for p in good))
        group["single_exposure_request_proxy_savings_fraction"] = fraction_saved(
            b["single_exposure_request_proxy_tokens"],o["single_exposure_request_proxy_tokens"])
        group["reported_input_savings_fraction"] = fraction_saved(b["reported_usage"]["input_tokens"],o["reported_usage"]["input_tokens"])
        group["reported_output_savings_fraction"] = fraction_saved(b["reported_usage"]["output_tokens"],o["reported_usage"]["output_tokens"])
        group["estimated_api_cost_savings_fraction"] = fraction_saved(b["estimated_api_cost_usd"],o["estimated_api_cost_usd"])
        group["successful_optimizations"] = sum(p["both_successful"] and p["optimized"]["proxy_tokens"] is not None
            and p["baseline"]["proxy_tokens"] is not None and p["optimized"]["proxy_tokens"]<p["baseline"]["proxy_tokens"] for p in rows)
        eligible = o["eligible_outputs"]
        group["eligible_compression_fraction"] = o["changed_outputs"]/eligible if eligible else None
        verified = all(t["evidence"]=="model_visible_transcript" for p in rows for t in p["optimized"]["trace"])
        group["eligible_model_visible_compression_fraction"] = o["model_visible_compressed_outputs"]/eligible if eligible and verified else None
        savings = lambda sample: fraction_saved(complete_sum(p["baseline"]["visible_text_tokens"] for p in sample),complete_sum(p["optimized"]["visible_text_tokens"] for p in sample))
        latency = lambda sample: sum(p["optimized"]["wall_seconds"]-p["baseline"]["wall_seconds"] for p in sample)/len(sample)
        success_delta = lambda sample: sum(int(p["optimized"]["success"])-int(p["baseline"]["success"]) for p in sample)/len(sample)
        actual = lambda sample: fraction_saved(complete_sum(p["baseline"]["usage"]["input_tokens"] for p in sample),complete_sum(p["optimized"]["usage"]["input_tokens"] for p in sample))
        group["task_cluster_bootstrap_95ci"] = dict(text_savings=bootstrap(rows,savings),
            mean_latency_delta_seconds=bootstrap(rows,latency),success_rate_delta=bootstrap(rows,success_delta),
            reported_input_savings=bootstrap(rows,actual))
        summary[integration] = group
    return summary


def fmt(value, percent=False):
    return "unavailable" if value is None else (f"{value:.1%}" if percent else f"{value:.3f}")


def markdown(result, summary):
    fixture = result["mode"] == "fixture"
    task_count=len({r['task'] for r in result['records']})
    lines = ["# PromptSieve paired coding workload benchmark", "",
        "**Deterministic synthetic fixture validation; no coding-agent evaluation.**" if fixture else "**Opt-in coding-agent evaluation on synthetic held-out workloads.**", "",
        f"Corpus SHA-256: `{result['corpus_sha256']}`  ",
        f"Plan SHA-256: `{result['plan_sha256']}`  ",
        f"Implementation SHA-256: `{result['implementation_sha256']}`", "",
        f"Tokenizer: `{result['counter']['spec']}` ({result['counter']['kind']}); target model mapping is unverified. "
        "These are local text counts, not billed tokens. Null provider fields mean unavailable, never zero.", "",
        "| Integration | Paired runs | Baseline checks | Optimized checks | Text reduction | Request proxy reduction | Regressions | Eligible changed | Host-visible verified |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name,s in summary.items():
        b,o=s["baseline"],s["optimized"]
        lines.append(f"| {name} | {s['pairs']} | {b['successes']}/{s['pairs']} | {o['successes']}/{s['pairs']} | {fmt(s['observed_text_savings_fraction'],True)} | {fmt(s['single_exposure_request_proxy_savings_fraction'],True)} | {s['regressions']} | {fmt(s['eligible_compression_fraction'],True)} | {o['model_visible_compressed_outputs']} |")
    lines += ["", "Fixture checks use predefined reference repairs after diagnostic preservation checks. Their success rate measures the harness, not agent ability. "
        "The skill arm counts full skill text and tests its wrapper transport; autonomous skill discovery and use require an actual agent run." if fixture else
        "Success requires the independent checker, immutable workload files, a successful CLI exit, and no recorded agent failure. Costs of retries and failures are retained.", "",
        "## Usage, cost and latency", "",
        "| Integration | Baseline reported input/output | Optimized reported input/output | Baseline mean s | Optimized mean s | Optimized compressor pipeline s | API cost per success B / O |",
        "|---|---:|---:|---:|---:|---:|---:|"]
    for name,s in summary.items():
        b,o=s["baseline"],s["optimized"]
        usage = lambda a: f"{a['reported_usage']['input_tokens']} / {a['reported_usage']['output_tokens']}" if a['reported_usage']['input_tokens'] is not None else "unavailable"
        lines.append(f"| {name} | {usage(b)} | {usage(o)} | {fmt(b['mean_wall_seconds'])} | {fmt(o['mean_wall_seconds'])} | {fmt(o['total_overhead_seconds'])} | {fmt(b['estimated_api_cost_per_success_usd'])} / {fmt(o['estimated_api_cost_per_success_usd'])} |")
    lines += ["", "Compressor pipeline overhead includes storage/footer handling and excludes the wrapped command; total execution includes instrumentation, tokenizer loading and oracle repair in fixture mode. "
        "Independent verification time is recorded separately. Resource samples and per-category reported reasoning/cache tokens are in JSON/CSV.", "",
        "API list-price estimates are not invoices or money saved. Subscription runs report usage reductions only. "
        "Missing categories, cache TTLs, or auxiliary model prices leave costs unavailable. Reasoning tokens are included in output and never charged twice.", "",
        "Pricing assumptions: `"+json.dumps(result.get("pricing"),sort_keys=True)+"`", "",
        "## Uncertainty", "",
        "95% percentile bootstrap intervals resample tasks with all repeats and paired arms together (2,000 samples, seed 47). "
        "Fixture intervals describe variation across this constructed suite; they do not estimate agent stochasticity or real-world generalization. "
        "Repeated fixture runs measure local timing variation. Small samples and all-pass fixtures cannot establish zero failure risk.", ""]
    for name,s in summary.items():
        ci=s['task_cluster_bootstrap_95ci']
        lines.append(f"- {name}: text savings CI `{ci['text_savings']}`; mean optimized-minus-baseline latency CI (seconds) `{ci['mean_latency_delta_seconds']}`; success-rate delta CI `{ci['success_rate_delta']}`; provider-input savings CI `{ci['reported_input_savings']}`.")
    lines += ["", "## Per-task pairs", "", "| Task | Integration | Repeat | Checks B / O | Visible text tokens B / O | Wall seconds B / O | Regression |", "|---|---|---:|---|---:|---:|---|"]
    for p in pairs(result["records"]):
        b,o=p["baseline"],p["optimized"]
        lines.append(f"| {p['task']} | {p['integration']} | {p['repeat']} | {b['success']} / {o['success']} | {b['visible_text_tokens']} / {o['visible_text_tokens']} | {fmt(b['wall_seconds'])} / {fmt(o['wall_seconds'])} | {p['regression']} |")
    lines += ["", "## Skips and fallback", ""]
    for name,s in summary.items():
        lines.append(f"- {name}: optimized skip reasons `{json.dumps(s['optimized']['skip_reasons'],sort_keys=True)}`. Safeguard/no-gain/storage-fallback cases: {s['optimized']['fallback_or_no_gain_outputs']}. Production integrations do not expose finer skip reasons.")
    lines += ["", "## Limitations", ""] + ["- "+s for s in result["limitations"]]
    lines += ["", "## README recommendation", "",
        f"Credible now: describe the reproducible {task_count}-task harness and local production-wrapper/hook contract checks. "
        "Do not advertise these fixture percentages as real-world token, task-success, latency, subscription or dollar savings. "
        "Publish agent savings only after repeated paired runs with provider usage, independent successes, model-visible evidence, pinned settings and stated uncertainty; disclose all regressions.", ""]
    return "\n".join(lines)


def write_reports(result, output):
    output=Path(output)
    summary=summarize(result)
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    (output/"report.md").write_text(markdown(result,summary),encoding="utf-8")
    rows=[]
    for r in result["records"]:
        row={k:r[k] for k in ("task","integration","repeat","arm","attempt","success","success_kind","single_exposure_request_proxy_tokens")}
        row.update(r["metrics"])
        row.update({"reported_"+k:(r.get("usage") or {}).get(k) for k in
            ("input_tokens","output_tokens","reasoning_tokens","cached_input_tokens","cache_write_tokens")})
        row.update(estimated_api_cost_usd=r["estimated_api_cost"]["usd"],
            emitted_visible_text_tokens=sum(t["visible_text_tokens"] for t in r["trace"]),
            observed_visible_text_tokens=complete_sum(t["visible_text_tokens"] if r["success_kind"]=="fixture_oracle" or t["evidence"]=="model_visible_transcript" else None for t in r["trace"]),
            raw_text_tokens=sum(t["raw_text_tokens"] for t in r["trace"]),
            eligible_outputs=sum(t["eligible"] for t in r["trace"]),
            changed_outputs=sum(t["changed"] for t in r["trace"]),
            overhead_seconds=sum(t["overhead_seconds"] for t in r["trace"]))
        rows.append(row)
    with (output/"results.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ["task"])
        writer.writeheader()
        writer.writerows(rows)
    return summary
