"""Offline review reproductions and large-log retention; no compiler/model/API runs.

Rust is a synthetic compiler-format fixture. Python chained exceptions were
captured from Python itself when the development fixtures were created.
"""
import argparse
import hashlib
import json
import time
import tracemalloc
from pathlib import Path

from promptsieve import optimize
from promptsieve.counters import HeuristicCounter
from promptsieve.strategies.logs import LogCompressor

ROOT = Path(__file__).resolve().parents[1]


def measure(sizes):
    counter = HeuristicCounter()
    rows = []
    fixture = ROOT / "tests/fixtures/log-context-review.jsonl"
    for line in fixture.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        result = optimize(case["prompt"], counter=counter, cache=False)
        rows.append({"id": case["id"], "input_sha256": hashlib.sha256(case["prompt"].encode()).hexdigest(),
                     "original_tokens": result.original_tokens, "optimized_tokens": result.best.tokens,
                     "strategy": result.best.name,
                     "apply_verification_missing": LogCompressor.verify(case["prompt"], result.best.text)})
    performance = []
    for size in sizes:
        for fanout in (False, True):
            prefix = "INFO job_id=601 state=" if fanout else "2026-11-23T18:00:00Z INFO partition state="
            source = "\n".join(prefix + str(i) for i in range(size)) + "\nERROR: job 601 terminated\n"
            tracemalloc.start()
            start = time.perf_counter()
            output = LogCompressor(context=0).apply(source)
            elapsed = time.perf_counter() - start
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            performance.append({"input_lines": size + 1, "input_bytes": len(source.encode()),
                                "shared_id_on_every_line": fanout, "delivered_lines": len(output.splitlines()),
                                "seconds_with_tracemalloc": elapsed, "python_peak_traced_bytes": peak,
                                "output_identical": output == source})
    return {"measurement": "offline production regressions and synthetic scaling; heuristic text tokens; not model accuracy",
            "fixture_sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
            "production_source_sha256": hashlib.sha256((ROOT / "src/promptsieve/strategies/logs.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
            "cases": rows, "performance": performance}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--sizes", default="1000,10000,50000")
    args = parser.parse_args()
    value = measure([int(size) for size in args.sizes.split(",")])
    with Path(args.output).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2) + "\n")
    print(json.dumps(value, indent=2))


if __name__ == "__main__":
    main()
