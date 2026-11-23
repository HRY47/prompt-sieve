"""Independent reference evaluation; offline preparation never calls a model.

Reuses the benchmark case loader and production optimizer. The judges below
deliberately do not import PromptSieve's preservation or log-verification code.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import platform
from collections import Counter
from pathlib import Path

from .. import __version__
from ..bench import load_cases
from ..counters import HeuristicCounter
from ..runtime import optimize
from .provenance import source_manifest, verify_sources

ARMS = ("baseline", "optimized")
SUITE = "answer-quality-v1"
SUITES = (SUITE, "answer-quality-holdout-v2")
EVALUATION_ROLES = ("regression_challenge", "post_fix_regression", "development_reproduction")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def strict_json(text):
    def invalid_constant(value):
        raise ValueError("nonfinite JSON number")
    return json.loads(text, object_pairs_hook=_object, parse_constant=invalid_constant)


def grade_answer(answer, expected, grading):
    """Exact, case-sensitive text or typed JSON; no substring/agreement judge."""
    if not isinstance(answer, str) or not answer.strip():
        return False
    if grading == "literal":
        return answer.strip() == expected.strip()
    if grading == "json":
        try:
            return canonical(strict_json(answer)) == canonical(strict_json(expected))
        except (ValueError, TypeError):
            return False
    raise ValueError("unknown answer grading rule")


def check_evidence(text, essential):
    """Independent exact-line, multiplicity and order check against author references."""
    lines = text.splitlines()
    counts = Counter(lines)
    missing = []
    position = 0
    order_ok = True
    for line in essential:
        if counts[line]:
            counts[line] -= 1
        else:
            missing.append(line)
        try:
            position = lines.index(line, position) + 1
        except ValueError:
            order_ok = False
    return {"passed": not missing and order_ok, "missing_lines": missing,
            "order_preserved": order_ok}


def load_suite(path):
    # Existing loader keeps prompt_file confined to the fixture directory.
    cases = load_cases(str(path))
    ids = set()
    for case in cases:
        if (not isinstance(case["id"], str) or not case["id"] or case["id"] in ids
                or case.get("suite_version") not in SUITES):
            raise ValueError("invalid suite version or duplicate/invalid case ID")
        ids.add(case["id"])
        if case.get("grading") not in ("literal", "json") or case["match"] != "exact":
            raise ValueError("quality cases require exact independent reference grading")
        for key in ("category", "reference_basis", "question"):
            if not isinstance(case.get(key), str) or not case[key].strip():
                raise ValueError("case needs category, reference basis and question")
        essential = case.get("essential_lines")
        if (not isinstance(essential, list) or not essential
                or any(not isinstance(s, str) or not s or "\n" in s or "\r" in s for s in essential)):
            raise ValueError("case needs nonempty essential lines")
        if not check_evidence(case["prompt"], essential)["passed"]:
            raise ValueError("reference evidence is absent or out of order in the source")
        if not grade_answer(case["expected"], case["expected"], case["grading"]):
            raise ValueError("invalid reference answer")
    if not cases:
        raise ValueError("empty suite")
    if len({c["suite_version"] for c in cases}) != 1:
        raise ValueError("mixed suite versions")
    freeze = Path(path).parent / "freeze.json"
    if freeze.exists():
        frozen = strict_json(freeze.read_text(encoding="utf-8"))
        for name, expected in frozen["files_sha256"].items():
            target = (freeze.parent / name).resolve()
            if not target.is_relative_to(freeze.parent.resolve()):
                raise ValueError("frozen fixture path escapes suite")
            if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
                raise ValueError("frozen holdout content changed")
    return cases


def _count(counter, text, missing, label):
    try:
        value = counter.count(text)
        if type(value) is not int or value < 0:
            raise ValueError("invalid count")
        return value
    except Exception as exc:
        missing.append(f"{label} tokens unavailable ({type(exc).__name__})")
        return None


def prepare(cases, counter=None, evaluation_role=None):
    """Freeze both complete prompts and observations, retaining every scheduled case."""
    if evaluation_role is not None and evaluation_role not in EVALUATION_ROLES:
        raise ValueError("evaluation role must describe a regression or development challenge")
    counter = counter or HeuristicCounter()
    settings = {"mode": "fast", "strategies": ["auto"], "cache": False,
                "counter": counter.name}
    rows = []
    for case in cases:
        source = case["prompt"]
        delivered, strategy, failed, reasons = source, "original", False, []
        warnings, candidates = [], []
        try:
            result = optimize(source, counter=counter, mode="fast", strategies=["auto"], cache=False)
            warnings = list(result.warnings)
            candidates = [{"name": c.name, "passed": c.passed, "reasons": list(c.reasons)}
                          for c in result.candidates]
            if result.best.passed:
                delivered, strategy = result.best.text, result.best.name
            else:
                failed = True
                reasons.append("unaccepted candidate; original retained")
            if warnings:
                failed = True
                reasons.extend(warnings)
        except Exception as exc:
            failed = True
            reasons.append(f"optimization failed ({type(exc).__name__}); original retained")
        changed = source != delivered
        safety_reasons = sorted({reason for c in candidates for reason in c["reasons"]
                                 if reason.startswith("safety fallback:")})
        reasons.extend(safety_reasons)
        if not changed and not failed and not safety_reasons:
            reasons.append("optimizer selected unchanged original; see candidate decisions")
        row = {"id": case["id"], "category": case["category"], "expected": case["expected"],
               "grading": case["grading"], "reference_basis": case["reference_basis"],
               "essential_lines": case["essential_lines"], "strategy": strategy,
               "compression_status": "compressed" if changed else "fallback" if failed or safety_reasons else "skipped",
               "optimization_failed": failed, "failure_reasons": reasons,
               "candidate_decisions": candidates, "missing_measurements": [], "arms": {}}
        for arm, text in (("baseline", source), ("optimized", delivered)):
            prompt = text + "\n\n" + case["question"]
            row["arms"][arm] = {
                "prompt": prompt, "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "tokens": _count(counter, prompt, row["missing_measurements"], arm),
                "evidence": check_evidence(text, case["essential_lines"]),
                "answer": None, "correct": None, "answer_status": "not_measured",
                "failure_reason": "model not run", "failure_type": None, "provider_usage": None,
            }
        before, after = (row["arms"][arm]["tokens"] for arm in ARMS)
        row["compression_ratio"] = after / before if before and after is not None else None
        row["comparison_group"] = ("compressed" if changed and before and after is not None and after < before
                                   else "changed_without_measured_reduction" if changed else "unchanged_control")
        rows.append(row)
    implementation = source_manifest()
    version = cases[0]["suite_version"]
    report = {"schema_version": 3, "suite_version": version, "suite_sha256": digest(cases),
              "evaluation_role": evaluation_role or "regression_challenge",
              "measurement_kind": "offline_information_preservation", "model": None,
              "provider_usage": None, "provider_usage_reason": "not collected by this evaluator",
              "version": __version__, "python": platform.python_version(),
              "implementation_sha256": implementation["normalized_sha256"],
              "implementation": implementation, "settings": settings,
              "token_measurement": "heuristic estimate" if isinstance(counter, HeuristicCounter) else counter.name,
              "cases": rows}
    return seal(report)


def _summary_core(report):
    rows = report["cases"]
    summary = {"scheduled_cases": len(rows), "regressions": [], "improvements": [],
               "both_correct": [], "both_wrong": [], "incomplete_pairs": [],
               "compression_status": dict(Counter(r["compression_status"] for r in rows)),
               "optimization_failures": sum(r["optimization_failed"] for r in rows),
               "missing_measurements": sum(bool(r["missing_measurements"]) for r in rows)}
    for arm in ARMS:
        observations = [r["arms"][arm] for r in rows]
        measured = [o for o in observations if o["correct"] is not None]
        counts = [o["tokens"] for o in observations]
        summary[arm] = {
            "correct": sum(o["correct"] is True for o in observations),
            "incorrect": sum(o["correct"] is False for o in observations),
            "unmeasured": len(rows) - len(measured),
            "accuracy": sum(o["correct"] for o in measured) / len(rows) if rows and len(measured) == len(rows) else None,
            "observed_accuracy": sum(o["correct"] for o in measured) / len(measured) if measured else None,
            "evidence_failures": [r["id"] for r in rows if not r["arms"][arm]["evidence"]["passed"]],
            "tokens": sum(counts) if all(n is not None for n in counts) else None,
            "answer_status": dict(Counter(o["answer_status"] for o in observations)),
        }
    for row in rows:
        a, b = (row["arms"][arm]["correct"] for arm in ARMS)
        key = ("incomplete_pairs" if a is None or b is None else "both_correct" if a and b
               else "regressions" if a else "improvements" if b else "both_wrong")
        summary[key].append(row["id"])
    before, after = (summary[arm]["tokens"] for arm in ARMS)
    summary["compression_ratio"] = after / before if before and after is not None else None
    return summary


def summarize(report):
    # Historical schema-1 observations retain their original scoring semantics.
    if report.get("schema_version", 1) == 1:
        return _summary_core(report)
    if "trials" in report:
        pooled = []
        for trial in report["trials"]:
            for row in trial["cases"]:
                row = copy.deepcopy(row)
                row["id"] = trial["trial_id"] + "/" + row["id"]
                pooled.append(row)
        return {"scheduled_trials": len(report["trials"]),
                "comparable_settings": len({canonical([t["model"], t["generation_settings"]]) for t in report["trials"]}) == 1,
                "trial_summaries": {t["trial_id"]: t["summary"] for t in report["trials"]},
                "pooled": summarize({"schema_version": report["schema_version"], "cases": pooled})}
    summary = _summary_core(report)
    states = ("answered", "unavailable", "provider_failure", "evaluation_failure", "not_measured")
    if report.get("schema_version", 1) >= 3:
        states += ("answered_empty",)
    for arm in ARMS:
        observations = [r["arms"][arm] for r in report["cases"]]
        summary[arm].update(
            graded_answers=sum(o["correct"] is not None for o in observations),
            reliability={state: sum(o["answer_status"] == state for o in observations)
                         for state in states},
            correctness_denominator="graded model answers only; failures and unavailable responses are unknown",
        )
        if report.get("schema_version", 1) >= 3:
            summary[arm]["provider_failure_types"] = {
                kind: sum(o.get("failure_type") == kind for o in observations)
                for kind in ("timeout", "provider_runtime", "unspecified_provider_failure")}
    summary["groups"] = {}
    for group in ("compressed", "unchanged_control", "changed_without_measured_reduction"):
        rows = [r for r in report["cases"] if r.get("comparison_group") == group]
        summary["groups"][group] = _summary_core({"cases": rows})
    return summary


def seal(report):
    report["summary"] = summarize(report)
    report.pop("artifact_sha256", None)
    report["artifact_sha256"] = digest(report)
    return report


def evaluate_answers(prepared, answers):
    """Grade imported generations only; provenance is supplied, not independently attested."""
    if not isinstance(prepared, dict) or not isinstance(answers, dict):
        raise ValueError("preparation and answers must be objects")
    unsigned = {k: v for k, v in prepared.items() if k != "artifact_sha256"}
    if prepared.get("artifact_sha256") != digest(unsigned):
        raise ValueError("prepared artifact integrity check failed")
    if prepared.get("measurement_kind") != "offline_information_preservation":
        raise ValueError("grade requires a fresh offline preparation")
    if prepared.get("schema_version") != 3:
        raise ValueError("historical grading semantics are immutable; prepare a schema-3 run for new grading")
    if (answers.get("prepared_sha256") != prepared["artifact_sha256"]
            or answers.get("measurement_kind") != "model_generated_answers"):
        raise ValueError("answer provenance must identify this preparation and model-generated answers")
    if "trials" in answers:
        if "responses" in answers:
            raise ValueError("provide either trials or single-trial responses, never both")
        if not isinstance(answers["trials"], list) or not answers["trials"]:
            raise ValueError("trials must be a nonempty list")
        seen, trials = set(), []
        for trial in answers["trials"]:
            if not isinstance(trial, dict) or not isinstance(trial.get("trial_id"), str) or not trial["trial_id"].strip():
                raise ValueError("each trial requires a nonempty trial_id")
            if trial["trial_id"] in seen or "trials" in trial:
                raise ValueError("duplicate or nested trial")
            seen.add(trial["trial_id"])
            value = dict(trial, prepared_sha256=answers["prepared_sha256"],
                         measurement_kind="model_generated_answers")
            trials.append(evaluate_answers(prepared, value))
        report = copy.deepcopy(prepared)
        report.update(measurement_kind="imported_model_answer_quality_trials", trials=trials,
                      prepared_sha256=prepared["artifact_sha256"], answers_sha256=digest(answers),
                      grading_implementation=source_manifest())
        return seal(report)
    if not isinstance(answers.get("trial_id", "trial-1"), str) or not answers.get("trial_id", "trial-1").strip():
        raise ValueError("trial_id must be a nonempty string")
    for field in ("model", "source"):
        if not isinstance(answers.get(field), str) or not answers[field].strip():
            raise ValueError("model and generation source are required")
    if not isinstance(answers.get("settings"), dict) or not answers["settings"]:
        raise ValueError("generation settings are required")
    if not isinstance(answers.get("responses"), list):
        raise ValueError("responses must be a list; an empty list preserves all missing slots")
    indexed = {}
    scheduled = {(r["id"], arm): r["arms"][arm] for r in prepared["cases"] for arm in ARMS}
    for response in answers["responses"]:
        if not isinstance(response, dict):
            raise ValueError("response must be an object")
        if not isinstance(response.get("id"), str) or not isinstance(response.get("arm"), str):
            raise ValueError("response ID and arm must be strings")
        key = (response.get("id"), response.get("arm"))
        if key not in scheduled or key in indexed:
            raise ValueError("unknown or duplicate response slot")
        if response.get("prompt_sha256") != scheduled[key]["prompt_sha256"]:
            raise ValueError("answer prompt hash does not match the scheduled arm")
        if ("answer" in response) == ("error" in response):
            raise ValueError("each response needs exactly one answer or error")
        if "error" in response and (not isinstance(response["error"], str) or not response["error"].strip()):
            raise ValueError("failed response needs a failure reason")
        if "error_type" in response and ("error" not in response or response["error_type"] not in ("timeout", "provider_runtime")):
            raise ValueError("error_type requires an error and must be timeout or provider_runtime")
        indexed[key] = response
    report = copy.deepcopy(prepared)
    report.update(measurement_kind="imported_model_answer_quality", model=answers["model"],
                  generation_settings=answers["settings"], generation_source=answers["source"],
                  generation_provenance="operator supplied; generation not independently verified",
                  prepared_sha256=prepared["artifact_sha256"], trial_id=answers.get("trial_id", "trial-1"),
                  answers_sha256=digest(answers), grading_implementation=source_manifest())
    for row in report["cases"]:
        for arm in ARMS:
            observation = row["arms"][arm]
            response = indexed.get((row["id"], arm))
            observation.update(answer_status="unavailable", failure_reason="response missing", correct=None,
                               failure_type="missing_response")
            if response is None:
                continue
            if "error" in response:
                observation.update(answer_status="provider_failure", failure_reason=response["error"],
                                   failure_type=response.get("error_type", "unspecified_provider_failure"))
            elif not isinstance(response["answer"], str):
                observation.update(answer_status="unavailable", failure_reason="malformed response: answer is not text",
                                   failure_type="malformed_response")
            elif not response["answer"].strip():
                observation.update(answer=response["answer"], correct=False, answer_status="answered_empty",
                                   failure_reason="completed response was empty; reference requires nonempty content",
                                   failure_type="empty_completion")
            else:
                observation["answer"] = response["answer"]
                try:
                    correct = grade_answer(response["answer"], row["expected"], row["grading"])
                    if type(correct) is not bool:
                        raise TypeError("grader must return bool")
                except Exception as exc:
                    observation.update(answer_status="evaluation_failure",
                                       failure_reason=f"grading failed ({type(exc).__name__})", failure_type="grading_failure")
                else:
                    observation.update(correct=correct, answer_status="answered",
                                       failure_reason=None if correct else "independent reference mismatch",
                                       failure_type=None if correct else "reference_mismatch")
    return seal(report)


def write_report(report, output):
    """A new directory is mandatory; historical measurements cannot be overwritten."""
    directory = Path(output)
    directory.mkdir(parents=True, exist_ok=False)
    with (directory / "results.json").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    with (directory / "requests.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for row in report["cases"]:
            for arm in ARMS:
                observation = row["arms"][arm]
                stream.write(json.dumps({"id": row["id"], "arm": arm, "prompt": observation["prompt"],
                                         "prompt_sha256": observation["prompt_sha256"]}, ensure_ascii=False) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    offline = sub.add_parser("offline", help="offline checks and frozen requests; no model execution")
    offline.add_argument("--cases", required=True)
    offline.add_argument("--output", required=True)
    offline.add_argument("--evaluation-role", choices=EVALUATION_ROLES,
                         default="regression_challenge")
    grade = sub.add_parser("grade", help="grade previously collected answers; no model execution")
    grade.add_argument("--prepared", required=True)
    grade.add_argument("--answers", required=True)
    grade.add_argument("--output", required=True)
    provenance = sub.add_parser("verify-provenance", help="verify normalized source hashes without running evaluation")
    provenance.add_argument("--report", required=True)
    provenance.add_argument("--repository", default=".")
    args = parser.parse_args(argv)
    try:
        if args.command == "verify-provenance":
            report = strict_json(Path(args.report).read_text(encoding="utf-8"))
            unsigned = {k: v for k, v in report.items() if k != "artifact_sha256"}
            if digest(unsigned) != report.get("artifact_sha256"):
                raise ValueError("report integrity mismatch")
            checked = verify_sources(report["implementation"], args.repository)
            print(json.dumps(checked, indent=2))
            return 0 if checked["passed"] else 1
        if args.command == "offline":
            report = prepare(load_suite(args.cases), evaluation_role=args.evaluation_role)
        else:
            report = evaluate_answers(strict_json(Path(args.prepared).read_text(encoding="utf-8")),
                                      strict_json(Path(args.answers).read_text(encoding="utf-8")))
        write_report(report, args.output)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(2, f"answer-quality: evaluation failed ({type(exc).__name__})\n")
    print(json.dumps(report["summary"], indent=2))
    summary = report["summary"].get("pooled", report["summary"])
    if (summary["optimized"]["evidence_failures"] or summary["regressions"]
            or summary["optimization_failures"] or summary["missing_measurements"]
            or (args.command == "grade" and (summary["incomplete_pairs"]
                or any(summary[arm]["incorrect"] for arm in ARMS)))):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
