"""Validate one review change set over a read-only HEAD archive, without commits."""
import argparse
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subset", choices=("benchmark", "production"))
    args = parser.parse_args()
    archive = subprocess.run(["git", "archive", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory(prefix="promptsieve-review-") as directory:
        target = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
            # The archive is generated from this trusted repository, not input
            # supplied by a benchmark case or downloaded from a remote source.
            if hasattr(tarfile, "data_filter"):
                stream.extractall(target, filter="data")
            else:
                stream.extractall(target)
        if args.subset == "benchmark":
            paths = [*ROOT.glob("src/promptsieve/benchmark/answer_quality.py"),
                     *ROOT.glob("src/promptsieve/benchmark/provenance.py"),
                     *ROOT.glob("tests/test_answer_quality*.py"),
                     *ROOT.glob("benchmarks/answer-quality-*")]
            tests = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.glob("tests/test_answer_quality*.py"))
        else:
            paths = [ROOT / "src/promptsieve/strategies/logs.py", *ROOT.glob("tests/test_log_context*.py"),
                     ROOT / "tests/test_logger_metadata.py", ROOT / "tests/fixtures/log-context-review.jsonl",
                     ROOT / "scripts/logging_workloads.py"]
            tests = [p.relative_to(ROOT).as_posix() for p in paths if p.name.startswith("test_")]
        for source in paths:
            destination = target / source.relative_to(ROOT)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, destination, dirs_exist_ok=True)
            else:
                shutil.copyfile(source, destination)
        git_dir = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=ROOT,
                                 capture_output=True, text=True, check=True).stdout.strip()
        env = dict(os.environ, PYTHONPATH=str(target / "src"), GIT_DIR=git_dir,
                   GIT_WORK_TREE=str(target), GIT_OPTIONAL_LOCKS="0")
        result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
                                cwd=target, env=env, capture_output=True, text=True)
        # Keep public validation output portable. On failure, detailed traces
        # remain available in the caller's console, not public JSON artifacts.
        if result.returncode:
            print(result.stdout.replace(str(target), "<isolated-checkout>"))
            print(result.stderr.replace(str(target), "<isolated-checkout>"))
        else:
            for line in result.stdout.splitlines():
                if " passed" in line:
                    print(args.subset + ": " + line)
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
