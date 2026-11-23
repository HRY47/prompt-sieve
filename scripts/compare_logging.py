"""Compare main, the reviewed snapshot and proposed code on identical offline inputs.

Each timing trial uses a fresh subprocess; peak RSS includes interpreter/input
construction. Linux reports KiB. No tracemalloc is enabled in timing trials.
Snapshots are trusted repository Python code, not benchmark prompt data.
"""
import argparse
import gc
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
import types
from pathlib import Path

from logging_workloads import logger_log

ROOT = Path(__file__).resolve().parents[1]


def workload(style, size):
    if style == "plain":
        rows = [f"2026-11-24T09:00:00Z INFO processed item {i}" for i in range(size)]
        rows[4 * size // 5] = "ERROR: database connection refused"
        return "\n".join(rows) + "\n", [rows[4 * size // 5]]
    return logger_log(style, size)


def load_logger(source):
    name = "promptsieve.strategies._comparison_snapshot"
    module = types.ModuleType(name)
    module.__package__ = "promptsieve.strategies"
    sys.modules[name] = module
    exec(compile(source, "<trusted-logging-snapshot>", "exec"), module.__dict__)
    return module


def run_optimizer(module, text):
    import promptsieve.optimizer as optimizer
    from promptsieve import optimize
    from promptsieve.counters import HeuristicCounter
    saved = optimizer.LogCompressor, optimizer.looks_like_log
    optimizer.LogCompressor, optimizer.looks_like_log = module.LogCompressor, module.looks_like_log
    try:
        return optimize(text, counter=HeuristicCounter(), cache=False)
    finally:
        optimizer.LogCompressor, optimizer.looks_like_log = saved


def worker():
    settings = json.load(sys.stdin)
    module = load_logger(settings["source"])
    text, essential = workload(settings["style"], settings["size"])
    # Equal warm-up/instrumentation in all variants; source/input generation and
    # imports are excluded from wall time but included in process peak RSS.
    run_optimizer(module, workload(settings["style"], 100)[0])
    gc.collect()
    start = time.perf_counter()
    result = run_optimizer(module, text)
    elapsed = time.perf_counter() - start
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_bytes = peak if sys.platform == "darwin" else peak * 1024
    except ImportError:
        peak_bytes = None
    visible = set(result.best.text.splitlines())
    print(json.dumps({"seconds": elapsed, "peak_process_rss_bytes": peak_bytes,
                      "original_tokens": result.original_tokens, "output_tokens": result.best.tokens,
                      "strategy": result.best.name, "input_sha256": hashlib.sha256(text.encode()).hexdigest(),
                      "missing_essential_lines": [line for line in essential if line not in visible]}))


def compare(args):
    snapshots = json.loads(Path(args.snapshots).read_text(encoding="utf-8"))
    trials = []
    for style in args.styles.split(","):
        for size in map(int, args.sizes.split(",")):
            for repeat in range(args.repeats):
                # Rotate ordering; separate processes prevent caches and heap
                # history from carrying over between variants or repetitions.
                names = list(snapshots["sources"])
                names = names[repeat % len(names):] + names[:repeat % len(names)]
                for variant in names:
                    source = snapshots["sources"][variant]["text"]
                    settings = dict(source=source, style=style, size=size)
                    child = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker"],
                                           input=json.dumps(settings), text=True, capture_output=True, check=True)
                    row = json.loads(child.stdout)
                    row.update(style=style, lines=size, repeat=repeat + 1, variant=variant)
                    trials.append(row)
            print(f"measured {style}, {size} lines, {args.repeats} trials per variant", flush=True)
    summaries = []
    for style in args.styles.split(","):
        for size in map(int, args.sizes.split(",")):
            for variant in snapshots["sources"]:
                rows = [r for r in trials if r["style"] == style and r["lines"] == size and r["variant"] == variant]
                rss = [r["peak_process_rss_bytes"] for r in rows]
                summaries.append({"style": style, "lines": size, "variant": variant,
                                  "median_seconds": statistics.median(r["seconds"] for r in rows),
                                  "min_seconds": min(r["seconds"] for r in rows),
                                  "max_seconds": max(r["seconds"] for r in rows),
                                  "median_peak_rss_bytes": statistics.median(rss) if all(v is not None for v in rss) else None,
                                  "output_tokens": rows[0]["output_tokens"],
                                  "missing_essential_lines": rows[0]["missing_essential_lines"]})
    return {"measurement": "offline synthetic logging workloads; heuristic text tokens; no LLM accuracy",
            "instrumentation": "fresh processes, identical warm-up, rotating order, wall time of optimize(cache=False), process peak RSS; no tracemalloc",
            "python": platform.python_version(), "platform": sys.platform, "repeats": args.repeats,
            "source_snapshot_sha256": hashlib.sha256(Path(args.snapshots).read_bytes()).hexdigest(),
            "workload_source_sha256": hashlib.sha256((ROOT / "scripts/logging_workloads.py").read_bytes()).hexdigest(),
            "trials": trials, "summaries": summaries}


def corpus(args):
    from promptsieve.bench import load_cases
    from promptsieve.benchmark.answer_quality import check_evidence
    snapshots = json.loads(Path(args.snapshots).read_text(encoding="utf-8"))
    rows = []
    for suite in ("answer-quality-v1", "answer-quality-holdout-v2"):
        for case in load_cases(str(ROOT / "benchmarks" / suite / "cases.jsonl")):
            for variant, value in snapshots["sources"].items():
                result = run_optimizer(load_logger(value["text"]), case["prompt"])
                rows.append({"suite": suite, "id": case["id"], "variant": variant,
                             "source_tokens": result.original_tokens, "output_tokens": result.best.tokens,
                             "strategy": result.best.name,
                             "evidence": check_evidence(result.best.text, case["essential_lines"])})
    return {"evaluation_role": "regression_challenge", "measurement": "exposed corpus comparisons, not generalization or model accuracy",
            "source_snapshot_sha256": hashlib.sha256(Path(args.snapshots).read_bytes()).hexdigest(), "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--snapshots")
    parser.add_argument("--output")
    parser.add_argument("--corpus", action="store_true")
    parser.add_argument("--styles", default="logback,spring,python-name,plain")
    parser.add_argument("--sizes", default="1000,10000,100000")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.worker:
        worker()
        return
    if not args.snapshots or not args.output or args.repeats < 3:
        parser.error("snapshots, new output and at least three repeats required")
    if Path(args.output).exists():
        parser.error("output already exists")
    value = corpus(args) if args.corpus else compare(args)
    with Path(args.output).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2) + "\n")


if __name__ == "__main__":
    main()
