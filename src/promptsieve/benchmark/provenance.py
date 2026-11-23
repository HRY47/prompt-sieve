"""Reproducible local source provenance; never runs a model or a network command."""
import hashlib
import json
import subprocess
from pathlib import Path


def content_digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def source_manifest(package=None):
    package = Path(package) if package else Path(__file__).resolve().parents[1]
    repository = package.parent.parent
    files = {}
    for path in sorted(package.rglob("*.py")):
        data = path.read_bytes()
        files[path.relative_to(repository).as_posix()] = {
            "raw_sha256": hashlib.sha256(data).hexdigest(),
            "lf_sha256": hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest(),
        }
    normalized = {path: value["lf_sha256"] for path, value in files.items()}
    def git(*args):
        result = subprocess.run(["git", *args], cwd=repository, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=10)
        if result.returncode:
            raise ValueError("Git provenance unavailable")
        return result.stdout.rstrip("\r\n")
    try:
        head = git("rev-parse", "HEAD")
        status = git("status", "--porcelain=v1", "--untracked-files=all")
        state = {"head": head, "dirty": bool(status), "status_porcelain": status.splitlines(),
                 "failure_reason": None}
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        state = {"head": None, "dirty": None, "status_porcelain": None,
                 "failure_reason": f"Git provenance unavailable ({type(exc).__name__})"}
    return {"format": "source-manifest-v1", "source_root": package.relative_to(repository).as_posix(),
            "normalization": "CRLF to LF; paths relative to repository, POSIX separators",
            "files": files, "normalized_sha256": content_digest(normalized), "git": state}


def verify_sources(manifest, repository):
    """Compare source bytes and normalized content; a later commit need not share HEAD."""
    repository = Path(repository).resolve()
    mismatches, line_endings_only = [], []
    expected = {path: hashes["lf_sha256"] for path, hashes in manifest["files"].items()}
    if content_digest(expected) != manifest["normalized_sha256"]:
        raise ValueError("source manifest integrity mismatch")
    package = (repository / manifest["source_root"]).resolve()
    if not package.is_relative_to(repository):
        raise ValueError("source root escapes repository")
    current_files = {p.relative_to(repository).as_posix() for p in package.rglob("*.py")}
    mismatches.extend(sorted(current_files - set(expected)))
    for name, hashes in manifest["files"].items():
        path = (repository / name).resolve()
        if not path.is_relative_to(repository):
            raise ValueError("source path escapes repository")
        try:
            data = path.read_bytes()
        except OSError:
            mismatches.append(name)
            continue
        if hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() != hashes["lf_sha256"]:
            mismatches.append(name)
        elif hashlib.sha256(data).hexdigest() != hashes["raw_sha256"]:
            line_endings_only.append(name)
    return {"passed": not mismatches, "source_mismatches": mismatches,
            "line_endings_only": line_endings_only}
