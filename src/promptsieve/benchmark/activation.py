"""Versioned explicit-wrapper effectiveness protocol; no remote calls by default."""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from . import harness as h
from .corpus import fingerprint
from .delivery import PROTOCOL
from .observe import Counter, digest
from .pilot_tasks import PilotTask, tasks as pilot_tasks


class ActivationTask(PilotTask):
    def files(self):
        files = super().files()
        files["tools/bench-tool"] = ('#!/bin/sh\nexec "$PROMPTSIEVE_BENCH_PYTHON" '
                                     '-m promptsieve.benchmark.delivery "$@"\n')
        return files

    def wrapper_instruction(self):
        return ""  # Same prompt bytes in both arms; routing is controller-owned.


def tasks():
    return [ActivationTask(**asdict(t)) for t in pilot_tasks() if t.id == "pilot-junit-summary"]


def local_account_and_model_check(config_root=None):
    """Read only the necessary local claims; never export tokens or identities.

    An unverified cached claim/catalog is a precondition, not server-side proof.
    """
    root = Path(config_root or os.environ.get("CODEX_HOME", str(Path.home()/".codex")))
    try:
        auth = json.loads((root/"auth.json").read_text())
        token = auth["tokens"]["id_token"].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(token + "="*((-len(token)) % 4)))
        subscription = claims["https://api.openai.com/auth"]["chatgpt_plan_type"]
        catalog = json.loads((root/"models_cache.json").read_text())
        model = next(m for m in catalog["models"] if m.get("slug") == "gpt-6.1-terra")
        medium = any(level.get("effort") == "medium" for level in model["supported_reasoning_levels"])
    except (OSError, ValueError, KeyError, IndexError, TypeError, StopIteration):
        raise ValueError("local Plus authentication/model catalog could not be verified; no session started") from None
    if subscription != "plus" or not medium:
        raise ValueError("reviewed Plus subscription or model reasoning level unavailable locally")
    return dict(subscription_claim="plus", model_cached=True, medium_reasoning_cached=True,
                server_validated=False)


def stop_reason(record):
    usage = record.get("usage") or {}
    if not usage.get("reported") or any(not isinstance(usage.get(k), int) or isinstance(usage[k], bool)
            or usage[k] < 0 for k in ("input_tokens", "output_tokens", "cached_input_tokens")):
        return "required actual provider input/output/cached usage missing"
    if not (record.get("activation_audit") or {}).get("passed"):
        return "activation failed: " + ", ".join((record.get("activation_audit") or {}).get("failures", ["no audit"]))
    if not record.get("success"):
        return "session or independent task validation failed; no further session"
    return None


def make_plan():
    plan = h.make_plan("agent", ("codex-wrapper",), model="gpt-6.1-terra",
        counter="tiktoken:o200k_base", suite=PROTOCOL)
    plan.pop("plan_sha256")
    plan["protocol"] = dict(kind="controlled explicit-wrapper effectiveness",
        automatic_hook_enabled=False, agent_selected_adoption_measured=False,
        task_provenance="Reuses the first failed-activation pilot task unchanged; not a fresh held-out effectiveness task.",
        changed_variable="Routing behind the existing bench-tool diagnostic entrypoint only",
        prompts_identical=True, original_pilot_results_unchanged=True,
        acceptance="exact emitted-output hash in Codex command transcript, preserved diagnostics, recoverable original, independent tests")
    plan["task_provenance"] = plan["protocol"]["task_provenance"]
    plan["instruction_policy"].update(wrapper="", skill="", common=tasks()[0].common_instruction())
    plan["approval_scope"]["max_sessions"] = 2
    plan["approval_scope"]["approval_required"] = True
    plan["plan_sha256"] = fingerprint(plan)
    return plan


def audit(trace, arm, outputs=None, require_rerun=True):
    """Fail closed on bypass, fallback, absent eligible output or host mismatch.

    outputs=None audits a local process boundary only, never a model session.
    A footer alone or a telemetry claim is insufficient for transcript proof.
    """
    failures = []
    verified = []
    remaining = list(outputs or [])
    for row in trace:
        matched = None
        if outputs is not None:
            for i, (text, *_rest) in enumerate(remaining):
                if digest(text.strip()) == row.get("visible_trimmed_sha256"):
                    matched = remaining.pop(i)[0]
                    break
        boundary = outputs is None or matched is not None
        if row.get("protocol") != PROTOCOL:
            # Ordinary source reads are allowed. Unrouted eligible diagnostics
            # are a bypass, never a compression success.
            if row.get("eligible"):
                failures.append("eligible_output_bypassed_entrypoint")
            continue
        if not boundary:
            failures.append("emitted_bytes_not_verified_in_transcript")
        expected_route = "production_wrapper" if arm == "optimized" else "baseline_passthrough"
        if row.get("arm") != arm or row.get("route") != expected_route:
            failures.append("wrong_condition_or_route")
        if not row.get("diagnostics_preserved"):
            failures.append("diagnostics_missing")
        if matched is not None and any(m not in matched for m in row.get("required_markers", [])):
            failures.append("model_visible_diagnostics_missing")
        if row.get("disposition") in ("storage_fallback", "compression_fallback", "compressed_without_recovery"):
            failures.append("unrecoverable_or_fallback")
        if arm == "baseline":
            if row.get("changed") or row.get("original_bytes_sha256") != row.get("delivered_bytes_sha256"):
                failures.append("baseline_changed")
        elif row.get("eligible") and row.get("changed"):
            good = (boundary and row.get("recovery_verified") and row.get("diagnostics_preserved")
                    and row.get("disposition") == "compressed"
                    and row["visible_bytes"] < row["raw_bytes"]
                    and row["visible_text_tokens"] < row["raw_text_tokens"])
            if good:
                verified.append(row)
            else:
                failures.append("invalid_compression_evidence")
    routed = [r for r in trace if r.get("protocol") == PROTOCOL]
    eligible = [r for r in routed if r.get("eligible")]
    if not eligible:
        failures.append("no_eligible_diagnostic_observed")
    if not any(r.get("exit_code") == 1 and r.get("required_markers") for r in routed):
        failures.append("initial_failing_diagnostic_missing")
    if require_rerun and not any(r.get("exit_code") == 0 for r in routed):
        failures.append("post_repair_diagnostic_missing")
    if arm == "optimized" and not verified:
        failures.append("eligible_outputs_never_verified_compressed")
    return dict(passed=not failures, failures=sorted(set(failures)),
        boundary="Codex_command_transcript" if outputs is not None else "local_process_only",
        eligible_outputs=len(eligible), verified_compressed_outputs=len(verified),
        eligible_compressed_fraction=len(verified)/len(eligible) if eligible else None,
        skip_reasons={reason: sum(r.get("reason") == reason for r in routed)
                      for reason in sorted({r.get("reason", "unknown") for r in routed})})


def offline(counter_spec="heuristic"):
    """Real subprocesses, actual pytest, reference repair; zero model sessions."""
    task = tasks()[0]
    result = dict(protocol=PROTOCOL, model_sessions=0, provider_usage=None,
                  counter=Counter(counter_spec).provenance,
                  boundary="local_process_only", reference_repair=True, conditions={})
    with tempfile.TemporaryDirectory(prefix="promptsieve-activation-offline-") as temporary:
        root = Path(temporary)
        revision = h.seed_repository(task, root/"seed")
        for arm in ("baseline", "optimized"):
            private = root/arm
            private.mkdir()
            repo = private/"repo"
            h.git(["clone", "-q", "--no-hardlinks", str(root/"seed"), str(repo)], root)
            env = dict(os.environ, PYTHONPATH=str(h.SOURCE), PYTHONDONTWRITEBYTECODE="1",
                       PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONHASHSEED="0", TZ="UTC", LC_ALL="C.UTF-8",
                       PROMPTSIEVE_BENCH_PROTOCOL=PROTOCOL, PROMPTSIEVE_BENCH_COUNTER=counter_spec)
            h.setup_transport(repo, private, "codex-wrapper", arm, env)
            checks = []
            outputs = []
            for repair in (False, True):
                if repair:
                    (repo/"subject.py").write_text(task.solution)
                command = ["/bin/bash", "-lc", "./tools/bench-tool -- ./tools/python workload.py"]
                p = subprocess.run(command, cwd=repo, env=env, capture_output=True, timeout=30)
                checks.append(dict(exit_code=p.returncode, expected=0 if repair else 1,
                                   stdout_sha256=digest(p.stdout.decode()), stderr_bytes=len(p.stderr)))
                outputs.append((p.stdout.decode(), "./tools/bench-tool -- ./tools/python workload.py", None))
            trace = [json.loads(line) for line in Path(env["PROMPTSIEVE_BENCH_TRACE"]).read_text().splitlines()]
            result["conditions"][arm] = dict(initial_revision=h.git(["rev-parse", "HEAD"],repo),
                seed_revision=revision, initial_files_sha256=fingerprint(task.files()),
                prompt_sha256=digest(h.prompt_for(task,"codex-wrapper",arm)), executions=checks, trace=trace,
                activation=audit(trace,arm),
                transcript_match_contract=audit(trace,arm,outputs),
                independent_checks=h.verify(task,repo,private,env,30))
            result["conditions"][arm]["transcript_match_contract"]["boundary"] = "synthetic_transcript_contract_only"
    values = result["conditions"].values()
    result["passed"] = all(c["activation"]["passed"] and c["independent_checks"]["passed"]
        and c["transcript_match_contract"]["passed"] and all(e["exit_code"]==e["expected"] for e in c["executions"])
        for c in values)
    result["identical_initial_revisions"] = len({c["initial_revision"] for c in values}) == 1
    result["identical_prompts"] = len({c["prompt_sha256"] for c in values}) == 1
    result["passed"] &= result["identical_initial_revisions"] and result["identical_prompts"]
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "offline"))
    parser.add_argument("--output", required=True)
    parser.add_argument("--counter", default="heuristic", help="offline counts only; tiktoken requires a cached vocabulary")
    args = parser.parse_args(argv)
    result = make_plan() if args.command == "plan" else offline(args.counter)
    with Path(args.output).open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2)+"\n")
    print(json.dumps({k: result[k] for k in ("passed", "model_sessions", "plan_sha256") if k in result}))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
