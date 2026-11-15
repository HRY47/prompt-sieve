"""Phase3 reports: no synthetic usage substituted for missing provider data."""
import csv
import json
from pathlib import Path

from .phase3 import required_usage
from .report import bootstrap, complete_sum


def paired(result):
    records={(r["task"],r["repeat"],r["arm"]):r for r in result["records"]}
    rows=[]
    for pair in result["schedule"]:
        row=dict(task=pair["task"],repeat=pair["repeat"],order=pair["arms"])
        row.update({arm:records.get((pair["task"],pair["repeat"],arm)) for arm in ("baseline","optimized")})
        row["complete"]=bool(row["baseline"] and row["optimized"])
        row["both_successful"]=bool(row["complete"] and row["baseline"]["success"] and row["optimized"]["success"])
        row["regression"]=bool(row["complete"] and row["baseline"]["success"] and not row["optimized"]["success"])
        row["improvement"]=bool(row["complete"] and not row["baseline"]["success"] and row["optimized"]["success"])
        rows.append(row)
    return rows


def savings(rows):
    b=complete_sum(p["baseline"].get("total_tokens") if p.get("baseline") else None for p in rows)
    o=complete_sum(p["optimized"].get("total_tokens") if p.get("optimized") else None for p in rows)
    return (1-o/b) if b and o is not None else None


def aggregate(result, rows):
    output=dict(planned_pairs=len(rows),observed_complete_pairs=sum(p["complete"] for p in rows),
        both_successful_pairs=sum(p["both_successful"] for p in rows),regressions=sum(p["regression"] for p in rows),
        improvements=sum(p["improvement"] for p in rows),
        both_failed_pairs=sum(p["complete"] and not p["baseline"]["success"] and not p["optimized"]["success"] for p in rows),
        missing_or_unstarted_pairs=sum(not p["complete"] for p in rows))
    for arm in ("baseline","optimized"):
        observed=[p[arm] for p in rows if p[arm] is not None]
        usage={key:complete_sum((p[arm].get("usage") or {}).get(key) if p[arm] else None for p in rows)
               for key in ("input_tokens","cached_input_tokens","output_tokens","reasoning_tokens","cache_write_tokens")}
        success=sum(r["success"] for r in observed)
        output[arm]=dict(planned_sessions=len(rows),recorded_attempts=len(observed),unstarted_sessions=len(rows)-len(observed),
            successful_attempts=success,observed_success_rate=success/len(observed) if observed else None,
            provider_reported_usage=usage,
            provider_total_input_plus_output=complete_sum(p[arm].get("total_tokens") if p[arm] else None for p in rows),
            missing_usage_attempts=sum(not required_usage(r.get("usage")) for r in observed),
            total_runtime_seconds=sum(r["metrics"]["wall_seconds"] for r in observed),
            compressor_seconds=sum(r["compressor_seconds"] for r in observed),
            wrapper_overhead_seconds=sum(r["wrapper_overhead_seconds"] for r in observed),
            activation_failures=sum(not r["activation"]["passed"] for r in observed),
            task_check_failures=sum(not r["task_check_success"] for r in observed),
            eligible_outputs=sum(r["activation"]["eligible_outputs"] for r in observed),
            verified_compressed_outputs=sum(r["activation"]["verified_compressed_outputs"] for r in observed),
            local_original_diagnostic_tokens=sum(r["local_original_tokens"] for r in observed),
            local_delivered_diagnostic_tokens=sum(r["local_delivered_tokens"] for r in observed))
    good=[p for p in rows if p["both_successful"]]
    complete=[p for p in rows if p["complete"]]
    output["all_scheduled_provider_total_savings_fraction"]=savings(rows)
    output["observed_complete_pairs_provider_total_savings_fraction"]=savings(complete)
    output["both_successful_pairs_provider_total_savings_fraction"]=savings(good)
    output["successful_optimizations"]=sum(p["both_successful"] and savings([p]) is not None and savings([p])>0 for p in rows)
    output["token_increase_pairs"]=sum(savings([p]) is not None and savings([p])<0 for p in complete)
    # Pair bootstrap samples task clusters, never individual trials or arms.
    def latency(sample):
        return sum(p["optimized"]["metrics"]["wall_seconds"]-p["baseline"]["metrics"]["wall_seconds"] for p in sample)/len(sample)
    def success_delta(sample):
        return sum(int(p["optimized"]["success"])-int(p["baseline"]["success"]) for p in sample)/len(sample)
    infer=result["mode"]=="agent" and len(complete)==len(rows)
    infer_usage=infer and all(required_usage(p[arm].get("usage")) and p[arm].get("total_tokens") is not None
                             for p in rows for arm in ("baseline","optimized"))
    output["task_cluster_bootstrap_95ci"]=dict(
        provider_total_savings=bootstrap(rows,savings,seed=613) if infer_usage else None,
        mean_latency_delta_seconds=bootstrap(rows,latency,seed=613) if infer else None,
        success_rate_delta=bootstrap(rows,success_delta,seed=613) if infer else None)
    output["actual_money_saved"]=None
    output["api_equivalent_cost_estimate"]=None
    return output


def summarize(result):
    rows=paired(result)
    origin=result.get("task_origins") or {r["task"]:r["origin"] for r in result["records"]}
    return dict(protocol=result["protocol"],mode=result["mode"],live_sessions_started=result["live_sessions_started"],
        aggregate=aggregate(result,rows),
        per_task={task:aggregate(result,[p for p in rows if p["task"]==task]) for task in sorted({p["task"] for p in rows})},
        by_origin={group:aggregate(result,[p for p in rows if origin.get(p["task"])==group]) for group in sorted(set(origin.values()))},
        stop_reason=result.get("stop_reason"),
        measurement="offline reference repairs; not agent accuracy or provider usage" if result["mode"]=="offline" else "actual fresh Codex sessions; no billing audit",
        uncertainty="2000 percentile task-cluster bootstrap draws, seed 613; each cluster retains repeats/arms. Only six constructed tasks, two trials each; not a representative field sample. Offline intervals are null.")


def write_reports(result,output):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    summary=summarize(result)
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    cols=["task","repeat","origin","arm","attempt","success","task_check_success","total_tokens","cli_session_wall_seconds","compressor_seconds","wrapper_overhead_seconds","local_original_tokens","local_delivered_tokens","evidence_boundary","error"]
    with (output/"per-session.csv").open("w",newline="") as stream:
        more=["reported_input_tokens","reported_cached_input_tokens","reported_output_tokens","reported_reasoning_tokens","runtime_seconds","activation_passed","activation_failures"]
        writer=csv.DictWriter(stream,fieldnames=cols+more)
        writer.writeheader()
        for r in result["records"]:
            row={k:r.get(k) for k in cols}
            row.update({"reported_"+k:(r.get("usage") or {}).get(k) for k in ("input_tokens","cached_input_tokens","output_tokens","reasoning_tokens")})
            row.update(runtime_seconds=r["metrics"]["wall_seconds"],activation_passed=r["activation"]["passed"],activation_failures=";".join(r["activation"]["failures"]))
            writer.writerow(row)
    with (output/"per-pair.csv").open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=["task","repeat","order","baseline_success","optimized_success","baseline_total_tokens","optimized_total_tokens","provider_savings_fraction","regression","complete"])
        writer.writeheader()
        for p in paired(result):
            writer.writerow(dict(task=p["task"],repeat=p["repeat"],order=" then ".join(p["order"]),
                baseline_success=p["baseline"]["success"] if p["baseline"] else None,
                optimized_success=p["optimized"]["success"] if p["optimized"] else None,
                baseline_total_tokens=p["baseline"].get("total_tokens") if p["baseline"] else None,
                optimized_total_tokens=p["optimized"].get("total_tokens") if p["optimized"] else None,
                provider_savings_fraction=savings([p]),regression=p["regression"],complete=p["complete"]))
    group=summary["aggregate"]
    lines=["# Phase3-v1 paired coding benchmark", "", "**"+summary["measurement"]+".**", "",
        f"Plan SHA-256: `{result['plan_sha256']}`. Actual live sessions started: {result['live_sessions_started']}.", "",
        "Local diagnostic counter: `"+str(result.get("counter",{}).get("spec","unavailable"))+"`. Target-model tokenizer mapping is unverified. Heuristic offline counts are estimates, not model tokens.", "",
        "| Task | Recorded B / O | Checks passed B / O | Activation failures B / O | Actual total tokens B / O | Local delivered diagnostic tokens B / O |", "|---|---:|---:|---:|---:|---:|"]
    for task,s in summary["per_task"].items():
        b,o=s["baseline"],s["optimized"]
        lines.append(f"| {task} | {b['recorded_attempts']} / {o['recorded_attempts']} | {b['successful_attempts']} / {o['successful_attempts']} | {b['activation_failures']} / {o['activation_failures']} | {b['provider_total_input_plus_output']} / {o['provider_total_input_plus_output']} | {b['local_delivered_diagnostic_tokens']} / {o['local_delivered_diagnostic_tokens']} |")
    lines += ["", "Actual total = provider-reported input + output. Cached input and reasoning are not added again. Null/None means unavailable, never zero. Offline reference repairs are not model trials.", "",
        f"Complete pairs: {group['observed_complete_pairs']}/{group['planned_pairs']}; both successful: {group['both_successful_pairs']}; regressions: {group['regressions']}; token-increase pairs: {group['token_increase_pairs']}.", "",
        f"All-scheduled provider-total savings fraction: `{group['all_scheduled_provider_total_savings_fraction']}`. Both-successful-pairs fraction: `{group['both_successful_pairs_provider_total_savings_fraction']}`. Successful optimizations: {group['successful_optimizations']}.", "",
        "Failed attempts and incomplete pairs remain in JSON/CSV. All-scheduled usage/savings remain null if any required usage/condition is missing. Observed-complete-pair figures are separate coverage-limited descriptions; failed tasks do not count as successful optimizations.", "",
        "| Condition | Measured runtime s | Compressor s | Wrapper overhead s | Eligible / verified compressed outputs |", "|---|---:|---:|---:|---:|"]
    for arm in ("baseline","optimized"):
        a=group[arm]
        lines.append(f"| {arm} | {a['total_runtime_seconds']:.3f} | {a['compressor_seconds']:.6f} | {a['wrapper_overhead_seconds']:.6f} | {a['eligible_outputs']} / {a['verified_compressed_outputs']} |")
    lines += ["", "Runtime includes process startup, diagnostic delivery and instrumentation; independent verification time/resources remain separate in JSON. Compressor timers exclude the command, tokenizer initialization and telemetry serialization. Local diagnostic counts include footers but omit repeated request context; they are never substituted for provider usage.", "",
        "## Negative and missing results", "", f"Stop reason: `{result.get('stop_reason')}`."]
    negatives=[r for r in result["records"] if not r["success"] or not r["activation"]["passed"] or r.get("error")]
    lines += [f"- {r['task']} trial {r['repeat']+1} {r['arm']}: task checks={r['task_check_success']}; activation={r['activation']['failures']}; error={r.get('error')}." for r in negatives]
    if not negatives:
        lines.append("No negative result in this replay. Failure/missing-evidence paths are exercised separately in automated tests and the negative-case report.")
    lines += ["", "## Uncertainty and limitations", "", summary["uncertainty"], "",
        "Task-cluster intervals: `"+json.dumps(group["task_cluster_bootstrap_95ci"])+"`.", "",
        "The four pilot tasks are exposed but not previously model-evaluated; two tasks were newly authored before compression replay and were not used to tune safeguards. They are now exposed evaluation fixtures, not an external blind field sample. Separate origin summaries are retained in JSON.", "",
        "Short-output control success means exact unchanged delivery, not missing activation. Long-output activation requires verified compression; fallback, absent telemetry and eligible bypasses remain failures. No hook/skill adoption is measured. Cache/order/model/service variability and differing agent trajectories remain confounders.", "",
        "Subscription usage may consume allowance/existing credits. Actual billing, actual money saved and API-equivalent cost estimates are unavailable. No dollar savings are claimed. Do not add offline savings or oracle pass rates to the README as real-agent evidence.", "",
        "No live execution or expansion is authorized by this report. A new explicit approval of the phase3-v1 plan is required.", ""]
    (output/"report.md").write_text("\n".join(lines))
    return summary
