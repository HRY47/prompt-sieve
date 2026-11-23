"""Pattern-audit public quality artifacts without printing sensitive matches.

Synthetic task paths (/app, /srv, /opt, /work) are reference evidence, not home
directories. This is an auditable pattern check, not a universal secret detector.
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "user_home_or_development_path": re.compile(r"/(?:home|Users)/[^/\s]+|/mnt/[a-z]/Users/|[A-Za-z]:[/\\]+Users[/\\]+"),
    "aws_access_key_shape": re.compile(r"\bAKIA[A-Z0-9]{16}\b"),
    "openai_key_shape": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
}


def audit():
    findings, scanned = [], []
    for directory in sorted((ROOT / "benchmarks").glob("answer-quality-*")):
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.suffix not in (".json", ".jsonl", ".md", ".txt", ".csv"):
                continue
            name = path.relative_to(ROOT).as_posix()
            scanned.append(name)
            text = path.read_text(encoding="utf-8")
            for category, pattern in PATTERNS.items():
                if pattern.search(text):
                    findings.append({"file": name, "category": category})
    return {"audit": "public-artifact path/key pattern audit; sensitive values never exported",
            "scanned_files": scanned, "findings": findings,
            "intentional_task_path_prefixes": ["/app/", "/srv/", "/opt/", "/work/"],
            "limits": "Pattern checks are not proof of absence of all secrets. Synthetic references and platform/Python measurements are retained."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if Path(args.output).exists():
        parser.error("output must be new")
    report = audit()
    with Path(args.output).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    print(f"Audited {len(report['scanned_files'])} public files; findings: {len(report['findings'])}")
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
