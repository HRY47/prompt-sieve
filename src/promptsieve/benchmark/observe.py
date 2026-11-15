"""Offline token measurement and integration boundary observations."""
from __future__ import annotations

import hashlib
import importlib.metadata
import os
import time
from pathlib import Path

from ..counters import HeuristicCounter
from ..integrations.claude_hook import should_skip
from ..integrations.shrink import DEFAULT_MIN_CHARS
from ..strategies.logs import looks_like_log


class Counter:
    def __init__(self, spec="heuristic"):
        self.spec = spec
        self.provenance = {"spec": spec, "provider_usage": False}
        if spec == "heuristic":
            self.count = HeuristicCounter().count
            self.provenance.update(kind="estimate", target_model_verified=False)
        elif spec.startswith("tiktoken:"):
            import tiktoken
            encoding = tiktoken.get_encoding(spec.split(":",1)[1])
            self.count = lambda s: len(encoding.encode(s, disallowed_special=()))
            ranks = sorted((k.hex(), v) for k,v in encoding._mergeable_ranks.items())
            self.provenance.update(kind="text_tokenizer", target_model_verified=False,
                package_version=importlib.metadata.version("tiktoken"),
                vocabulary_sha256=hashlib.sha256(repr(ranks).encode()).hexdigest())
        elif spec.startswith("tokenizer-file:"):
            from tokenizers import Tokenizer
            path = Path(spec.split(":",1)[1]).resolve()
            tokenizer = Tokenizer.from_file(str(path))
            self.count = lambda s: len(tokenizer.encode(s, add_special_tokens=False).ids)
            self.provenance.update(kind="text_tokenizer", target_model_verified=False,
                vocabulary_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                package_version=importlib.metadata.version("tokenizers"))
        else:
            # In particular, never let a counter option silently send text to
            # Anthropic or download/execute remote tokenizer code.
            raise ValueError("use heuristic, tiktoken:ENCODING, or tokenizer-file:LOCAL_JSON")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def eligibility(text, command="", hook=False):
    if hook and should_skip(command):
        return False, "exact_command_or_uncertain_shell"
    if len(text) < DEFAULT_MIN_CHARS:
        return False, "below_min_chars"
    if not looks_like_log(text):
        return False, "not_log_like"
    return True, "eligible"


def observation(before, after, counter, command="", hook=False, **extra):
    eligible, reason = eligibility(before, command, hook)
    changed = before != after
    if eligible:
        reason = "compressed" if changed else "safeguard_or_no_gain_or_storage_fallback"
    footers = [line for line in after.splitlines() if line.startswith("[PromptSieve shortened this output;")]
    return dict(raw_sha256=digest(before), raw_trimmed_sha256=digest(before.strip()), visible_sha256=digest(after),
                visible_trimmed_sha256=digest(after.strip()),
                footer_sha256=digest(footers[0]) if footers else None,
                raw_bytes=len(before.encode()), visible_bytes=len(after.encode()),
                raw_text_tokens=counter.count(before), visible_text_tokens=counter.count(after),
                eligible=eligible, changed=changed, reason=reason,
                footer_present="[PromptSieve shortened this output;" in after, **extra)


class Meter:
    """Harness CPU and child CPU deltas; optional sampled process-tree RSS.

    RSS is process-tree sum (shared pages can be counted twice). Short-lived
    children between samples may be missed. No target GPU claims are made.
    """
    def __enter__(self):
        import threading
        self.start = time.perf_counter()
        self.cpu = time.process_time()
        self.children = os.times().children_user + os.times().children_system
        self.peak = None
        self.stop = threading.Event()
        try:
            import psutil
            parent = psutil.Process()
            def sample():
                while not self.stop.is_set():
                    rss = 0
                    for process in [parent, *parent.children(recursive=True)]:
                        try:
                            rss += process.memory_info().rss
                        except psutil.Error:
                            pass
                    self.peak = max(self.peak or 0, rss)
                    self.stop.wait(.02)
            self.thread = threading.Thread(target=sample, daemon=True)
            self.thread.start()
        except ImportError:
            self.thread = None
        return self

    def __exit__(self, *args):
        seconds = time.perf_counter()-self.start
        self.stop.set()
        if self.thread:
            self.thread.join()
        self.metrics = dict(wall_seconds=seconds, harness_cpu_seconds=time.process_time()-self.cpu,
            child_cpu_seconds=os.times().children_user+os.times().children_system-self.children,
            sampled_tree_rss_bytes=self.peak, gpu_vram_bytes=None)
