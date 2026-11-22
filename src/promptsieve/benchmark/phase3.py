"""Phase3-v1 paired experiment. Offline reference replay is the default.

The activation-v2 transport/production wrapper are reused without edits. This
protocol adds task-specific audits, pass-through controls and balanced repeats.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import random
import shutil
import sys
import tempfile
from datetime import datetime,timezone
from collections import Counter as Counts
from dataclasses import asdict
from pathlib import Path

from . import harness as h
from .corpus import fingerprint
from .delivery import PROTOCOL as DELIVERY
from .observe import Counter, Meter, eligibility
from .phase3_tasks import tasks
from .usage import events, parse_usage

PROTOCOL = "phase3-v1"
MODEL = "gpt-6.1-terra"
PRESERVATION = h.SOURCE.parent/"benchmarks/phase3-v1/preservation.json"


def sha(value):
    return hashlib.sha256(value).hexdigest()


def frozen_tasks():
    return json.loads(json.dumps([asdict(t) for t in tasks()]))


def environment():
    packages={}
    for name in ("prompt-sieve","pytest","tiktoken","psutil"):
        try: packages[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: packages[name]=None
    return dict(python=platform.python_version(),platform=platform.platform(),
                executable=sys.executable,packages=packages)


def make_plan():
    rng = random.Random(613)
    ids = [t.id for t in tasks()]
    first = ["baseline", "optimized"] * (len(ids)//2)
    rng.shuffle(first)
    first_for = dict(zip(ids, first))
    schedule = []
    for repeat in range(2):
        order = ids[:]
        rng.shuffle(order)
        for task_id in order:
            lead = first_for[task_id] if repeat == 0 else ("optimized" if first_for[task_id]=="baseline" else "baseline")
            schedule.append(dict(task=task_id, repeat=repeat,
                arms=[lead, "optimized" if lead=="baseline" else "baseline"]))
    value = dict(protocol=PROTOCOL, schema_version=1, mode="agent", model=MODEL,
        reasoning_effort="medium", timeout=180, repeats=2, retries=0, counter="tiktoken:o200k_base",
        seed=613, tasks=frozen_tasks(), corpus_sha256=fingerprint(frozen_tasks()),
        environment=environment(), generation=dict(temperature=None,model_seed=None,speed="default/standard",
            fresh_sessions=True,automatic_hooks=False,skill_installed=False),
        implementation_sha256=h.implementation_hash(), schedule=schedule,
        preservation_sha256=fingerprint(json.loads(PRESERVATION.read_text())),
        rendered_prompts={t.id:{arm:h.prompt_for(t,"codex-wrapper",arm) for arm in ("baseline","optimized")} for t in tasks()},
        delivery_protocol=DELIVERY, delivery_sha256=sha(Path(__file__).with_name("delivery.py").read_bytes()),
        approval_scope=dict(max_sessions=24, maximum_session_seconds=4320, per_session_seconds=180,
            authentication="existing ChatGPT Plus only", expected_codex_version="codex-cli 0.169.0",
            api_key_fallback=False, purchases=False, topups=False, claude_sessions=0,
            maximum_usd=None, maximum_usd_reason="CLI hard USD/token cap and balance unavailable; allowance/existing credits may be consumed",
            automatic_retries=0, replacement_models=False, approval_required=True),
        policy=dict(experiment="controlled explicit-wrapper effectiveness; no skill/hook adoption claim",
            randomization="task order shuffled by seed; 3 baseline-first/3 optimized-first per trial; each task reverses condition order on trial 2",
            task_failure="retain both conditions and subsequent planned trials; never count a failed optimization as successful",
            stop="missing usage/activation, timeout, CLI error/retry, safety/config/auth/billing warning; preserve partial and unstarted slots",
            usage="actual input/output/cache only from completed Codex usage events; total=input+output; reasoning/cache not added again",
            local_counts="diagnostic text only, include footers; tokenizer mapping unverified; never substituted for provider usage",
            holdout="two newly authored tasks unused in prior agent evaluations or safeguard design; now exposed fixtures, not external field data",
            uncertainty="task-cluster paired bootstrap retaining both trials; small corpus, two model trials, order/cache/service confounders remain"))
    value["plan_sha256"] = fingerprint(value)
    return value


def validate(plan):
    body = dict(plan)
    expected = body.pop("plan_sha256", None)
    if fingerprint(body) != expected or plan.get("protocol") != PROTOCOL:
        raise ValueError("phase3 plan hash/protocol mismatch")
    if plan != make_plan():
        raise ValueError("phase3 corpus, schedule, settings or implementation changed; prepare a new plan")


def history_check(manifest):
    for name, expected in manifest.items():
        if not Path(name).is_file() or sha(Path(name).read_bytes()) != expected:
            raise ValueError("preserved experiment evidence or validated implementation changed")


def audit(task, trace, outputs, arm, originals):
    """Audit exact model-visible bytes, all bypasses and task-specific diagnostics.

    outputs is the local boundary in offline mode and actual Codex tool results
    in live mode. Eligibility of routed output always uses its original text.
    """
    failures, verified, routed, matched = [], 0, [], set()
    for row in trace:
        if row.get("protocol") != DELIVERY:
            failures.append("unknown_delivery_protocol")
            continue
        routed.append(row)
        found = next((i for i,o in enumerate(outputs) if i not in matched and sha(o[0].encode())==row.get("delivered_bytes_sha256")), None)
        text = outputs[found][0] if found is not None else ""
        if found is None:
            failures.append("exact_model_visible_output_missing")
        else:
            matched.add(found)
        if row.get("arm") != arm or row.get("route") != ("production_wrapper" if arm=="optimized" else "baseline_passthrough"):
            failures.append("wrong_route_or_condition")
        if not row.get("diagnostics_preserved") or any(m not in text for m in row.get("required_markers", [])):
            failures.append("diagnostics_lost")
        if row.get("disposition") in ("storage_fallback", "compression_fallback", "compressed_without_recovery", "execution_error"):
            failures.append("fallback_or_execution_error")
        changed = row.get("original_bytes_sha256") != row.get("delivered_bytes_sha256")
        if changed != bool(row.get("changed")):
            failures.append("inconsistent_change_telemetry")
        if arm=="baseline" or task.expected_unchanged:
            if changed:
                failures.append("expected_original_changed")
        elif changed:
            raw = originals.get(row.get("original_bytes_sha256"))
            valid = (found is not None and raw is not None and sha(raw)==row["original_bytes_sha256"]
                and row.get("recovery_verified") and row.get("footer_present")
                and row.get("disposition")=="compressed" and len(raw)==row["raw_bytes"]
                and row["visible_bytes"]<row["raw_bytes"] and row["visible_text_tokens"]<row["raw_text_tokens"])
            if valid:
                verified += 1
            else:
                failures.append("compression_or_raw_recovery_unverified")
    eligible = sum(bool(r.get("eligible")) for r in routed)
    bypass = sum(eligibility(text,command,True)[0] for i,(text,command,*_) in enumerate(outputs) if i not in matched)
    if bypass:
        failures.append("eligible_output_bypassed_delivery")
    if len(routed)<2:
        failures.append("initial_or_post_edit_diagnostic_missing")
    if routed:
        first = next((o[0] for o in outputs if sha(o[0].encode())==routed[0].get("delivered_bytes_sha256")), "")
        if routed[0].get("exit_code")!=1 or any(m not in first for m in task.initial_markers):
            failures.append("initial_task_diagnostic_missing")
        for row in routed:
            if row.get("exit_code")==0:
                text = next((o[0] for o in outputs if sha(o[0].encode())==row.get("delivered_bytes_sha256")), "")
                if task.success_marker not in text:
                    failures.append("success_summary_missing")
    if task.expected_unchanged:
        if eligible:
            failures.append("short_control_unexpectedly_eligible")
    elif not eligible:
        failures.append("no_eligible_diagnostic")
    elif arm=="optimized" and not verified:
        failures.append("eligible_outputs_never_verified_compressed")
    return dict(passed=not failures, failures=sorted(set(failures)),
        control=task.expected_unchanged, exact_matches=len(matched), diagnostic_outputs=len(routed),
        eligible_outputs=eligible+bypass, verified_compressed_outputs=verified,
        eligible_compressed_fraction=verified/(eligible+bypass) if eligible+bypass else None,
        bypassed_eligible_outputs=bypass, ineligible_unrouted_outputs=len(outputs)-len(matched)-bypass,
        skip_reasons=dict(Counts(r.get("reason","unknown") for r in routed)))


def required_usage(usage):
    return bool(usage and usage.get("reported") and all(isinstance(usage.get(k),int)
        and not isinstance(usage[k],bool) and usage[k]>=0 for k in ("input_tokens","cached_input_tokens","output_tokens")))


def stop_reason(record, guard_reason=None):
    if guard_reason:
        return guard_reason
    if not record.get("check",{}).get("immutable_files_ok"):
        return "immutable-file safety check failed"
    if not required_usage(record.get("usage")):
        return "required actual provider usage unavailable"
    if not record.get("activation",{}).get("passed"):
        return "activation failed: " + ",".join(record.get("activation",{}).get("failures", []))
    if record.get("timed_out") or record.get("exit_code")!=0 or record.get("error") or record["usage"].get("failed"):
        return "agent transport/session failure; no further session"
    return None  # Ordinary task failure remains a negative result; do not retry.


def prepare_environment(repo, private, arm, counter):
    env = dict(os.environ, PYTHONPATH=str(h.SOURCE), PYTHONDONTWRITEBYTECODE="1",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONHASHSEED="0", TZ="UTC", LC_ALL="C.UTF-8",
        PROMPTSIEVE_BENCH_PROTOCOL=DELIVERY, PROMPTSIEVE_BENCH_COUNTER=counter)
    h.setup_transport(repo,private,"codex-wrapper",arm,env)
    return env


def record_attempt(plan, task, repo, private, arm, mode, env, executor=None):
    usage, error, timed, code = None, None, False, 0
    outputs, stream = [], []
    evidence = private/"evidence"
    evidence.mkdir(mode=0o700)
    with Meter() as meter:
        if mode=="offline":
            initial_check = h.verify(task,repo,private,env,30)
            for repaired in (False,True):
                if repaired:
                    (repo/"subject.py").write_text(task.solution,encoding="utf-8")
                status,out,err,expired = h.execute(["/bin/bash","-lc","./tools/bench-tool -- ./tools/python workload.py"],repo,env,30)
                outputs.append((out.decode("utf-8","replace"),"./tools/bench-tool -- ./tools/python workload.py",None))
                h.private_write(evidence/("repaired.log" if repaired else "initial.log"),out+err)
                if status!=(0 if repaired else 1) or expired:
                    error="unexpected local diagnostic exit or timeout"
                timed |= expired
            if initial_check.get("passed"):
                error="original bug unexpectedly passed independent checks"
            h.private_write(evidence/"agent-stderr.log",b"")
        else:
            # Use exactly the validated activation-v2 CLI configuration, while
            # the outer plan/schedule/ledger remain phase3-v1.
            cli = h.agent_command(dict(suite=DELIVERY,model=plan["model"],reasoning_effort=plan["reasoning_effort"],integrations=["codex-wrapper"]),repo,None)
            code,out,err,timed = executor(cli,repo,env,plan["timeout"],h.prompt_for(task,"codex-wrapper",arm).encode())
            try:
                stream = events(out.decode("utf-8","replace"))
                usage = parse_usage(stream,"codex")
            except (ValueError,TypeError,KeyError):
                error="unsupported or malformed Codex events"
            outputs = h.visible_outputs(stream,"codex")
            selected=[e for e in stream if e.get("type") in ("turn.completed","turn.failed","error")
                or (e.get("type")=="item.completed" and (e.get("item") or {}).get("type") in ("command_execution","file_change","agent_message"))]
            h.private_write(evidence/"agent-events.json",json.dumps(selected,indent=2))
            h.private_write(evidence/"agent-stderr.log",err)
        trace_path=Path(env["PROMPTSIEVE_BENCH_TRACE"])
        try:
            trace=[json.loads(line) for line in trace_path.read_text().splitlines()] if trace_path.exists() else []
            required={"protocol","raw_text_tokens","visible_text_tokens","delivered_bytes_sha256","original_bytes_sha256","raw_bytes","visible_bytes","exit_code"}
            if any(not isinstance(r,dict) or not required.issubset(r) for r in trace):
                raise ValueError("malformed telemetry row")
        except (ValueError,OSError):
            trace=[]
            error="missing or malformed delivery telemetry"
        originals={}
        for n,path in enumerate(sorted(Path(env["PROMPTSIEVE_LOG_DIR"]).glob("*.log"))):
            if path.is_file() and not path.is_symlink():
                raw=path.read_bytes()
                originals[sha(raw)]=raw
                h.private_write(evidence/f"original-{n}.log",raw)
        activation=audit(task,trace,outputs,arm,originals)
    with Meter() as checking:
        check=h.verify(task,repo,private,env,30,evidence)
    h.private_write(evidence/"subject.py",(repo/"subject.py").read_bytes())
    h.private_write(evidence/"repository.diff",h.git(["diff","--no-ext-diff","HEAD","--"],repo))
    return dict(task=task.id,origin=task.origin,category=task.category,arm=arm,attempt=0,
        expected_unchanged=task.expected_unchanged,usage=usage,
        total_tokens=usage["input_tokens"]+usage["output_tokens"] if required_usage(usage) else None,
        trace=trace,activation=activation,check=check,
        success=bool(check.get("passed") and activation["passed"] and not error and not timed and code==0
                     and (mode=="offline" or required_usage(usage) and not usage.get("failed"))),
        task_check_success=bool(check.get("passed")),error=error,exit_code=code,timed_out=timed,
        metrics=meter.metrics,verification_metrics=checking.metrics,
        local_original_tokens=sum(r["raw_text_tokens"] for r in trace),
        local_delivered_tokens=sum(r["visible_text_tokens"] for r in trace),
        compressor_seconds=sum(r.get("compression_seconds",0) for r in trace),
        wrapper_overhead_seconds=sum(r.get("overhead_seconds",0) for r in trace),
        evidence_boundary="local_process_only" if mode=="offline" else "exact_Codex_command_transcript")


def run(plan, output, *, mode="offline", approved=False, approved_sha=None, preservation=None, progress=print):
    # Nothing creates a process, reads auth or reserves a ledger before this gate.
    if mode not in ("offline","agent"):
        raise ValueError("unknown execution mode")
    if mode=="agent" and (not approved or approved_sha!=plan.get("plan_sha256")):
        raise ValueError("new explicit 24-session approval and exact plan SHA required")
    validate(plan)
    preservation=json.loads(PRESERVATION.read_text()) if preservation is None else preservation
    if fingerprint(preservation)!=plan["preservation_sha256"]:
        raise ValueError("preservation manifest differs from reviewed plan")
    history_check(preservation)
    output=Path(output).resolve()
    if "benchmark-results" not in output.parts:
        raise ValueError("run data must use an ignored benchmark-results/ path")
    output.mkdir(parents=True,exist_ok=False)
    output.chmod(0o700)
    evidence_root=output/"private-evidence"
    evidence_root.mkdir(mode=0o700)
    guard=None
    if mode=="agent":
        from .phase3_exec import Guard
        guard=Guard(plan,output)
    counter=Counter(plan["counter"] if mode=="agent" else "heuristic")
    result=dict(protocol=PROTOCOL,mode=mode,plan_sha256=plan["plan_sha256"],
        started_utc=datetime.now(timezone.utc).isoformat(),environment=environment(),
        task_origins={t.id:t.origin for t in tasks()},
        model_requested=plan["model"],provider_usage=None,live_sessions_started=0,
        planned_sessions=24,planned_pairs=12,schedule=plan["schedule"],counter=counter.provenance,
        records=[],stop_reason=None,reference_repair=mode=="offline")
    def save():
        (output/"results.json").write_text(json.dumps(result,indent=2)+"\n")
    (output/"plan.json").write_text(json.dumps(plan,indent=2)+"\n")
    try:
        if guard:
            guard.preflight()
        by_id={t.id:t for t in tasks()}
        with tempfile.TemporaryDirectory(prefix="promptsieve-phase3-") as temporary:
            root=Path(temporary)
            for index,pair in enumerate(plan["schedule"]):
                task=by_id[pair["task"]]
                pair_dir=root/f"pair-{index}"
                pair_dir.mkdir()
                revision=h.seed_repository(task,pair_dir/"seed")
                for arm in pair["arms"]:
                    if guard:
                        validate(plan)
                        if preservation:
                            history_check(preservation)
                    private=pair_dir/arm
                    private.mkdir(mode=0o700)
                    repo=private/"repo"
                    h.git(["clone","-q","--no-hardlinks",str(pair_dir/"seed"),str(repo)],pair_dir)
                    env=prepare_environment(repo,private,arm,counter.spec)
                    if guard:
                        h.isolate_pilot_auth(env,private)
                    record=record_attempt(plan,task,repo,private,arm,mode,env,guard.execute if guard else None)
                    record["cli_session_wall_seconds"]=guard.started[-1].get("wall_seconds") if guard else None
                    current_revision=h.git(["rev-parse","HEAD"],repo)
                    if current_revision!=revision:
                        record["check"]["immutable_files_ok"]=False
                        record["success"]=False
                    record.update(pair_index=index,repeat=pair["repeat"],initial_revision=revision,
                        seed_revision=revision,initial_files_sha256=fingerprint(task.files()),
                        prompt_sha256=sha(h.prompt_for(task,"codex-wrapper",arm).encode()))
                    backup=evidence_root/f"pair-{index}-{arm}"
                    shutil.copytree(private/"evidence",backup)
                    for path in [backup,*backup.rglob('*')]:
                        path.chmod(0o700 if path.is_dir() else 0o600)
                    result["records"].append(record)
                    result["live_sessions_started"]=len(guard.started) if guard else 0
                    save()
                    progress(f"{index+1}/12 {task.id} trial={pair['repeat']+1} {arm} checks={record['task_check_success']} activation={record['activation']['passed']}")
                    if guard:
                        reason=stop_reason(record,guard.reason)
                        if reason:
                            guard.reason=reason
                            result["stop_reason"]=reason
                            save()
                            return result
                shutil.rmtree(pair_dir)
    except (OSError,ValueError,RuntimeError) as exc:
        result["stop_reason"]="execution/preflight failed: "+type(exc).__name__
        if guard:
            guard.reason=guard.reason or result["stop_reason"]
        result["live_sessions_started"]=len(guard.started) if guard else 0
        save()
    finally:
        if guard:
            guard.save()
    result["offline_validation_passed"]=(mode=="offline" and len(result["records"])==24
        and all(r["success"] for r in result["records"])) if mode=="offline" else None
    save()
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("plan","offline","run","report"))
    parser.add_argument("--plan")
    parser.add_argument("--results")
    parser.add_argument("--output",required=True)
    parser.add_argument("--preservation")
    parser.add_argument("--approve-agent-runs",action="store_true")
    parser.add_argument("--approved-plan-sha256")
    args=parser.parse_args(argv)
    try:
        if args.command=="plan":
            with Path(args.output).open("x") as f:
                json.dump(make_plan(),f,indent=2);f.write("\n")
            return 0
        from .phase3_report import write_reports
        if args.command=="report":
            result=json.loads(Path(args.results).read_text())
            write_reports(result,Path(args.output))
        else:
            plan=json.loads(Path(args.plan).read_text())
            preservation=json.loads(Path(args.preservation).read_text()) if args.preservation else None
            result=run(plan,args.output,mode="agent" if args.command=="run" else "offline",
                approved=args.approve_agent_runs,approved_sha=args.approved_plan_sha256,preservation=preservation)
            write_reports(result,Path(args.output))
        return 1 if result.get("stop_reason") or result.get("offline_validation_passed") is False else 0
    except (OSError,ValueError) as exc:
        parser.exit(2,"phase3-v1: "+str(exc)+"\n")


if __name__=="__main__":
    raise SystemExit(main())
