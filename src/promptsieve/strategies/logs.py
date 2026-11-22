"""Rule-based compressor for logs and coding-agent tool output.

Designed for the common case where a 20k-token test or build log contains a
handful of lines that matter (failures, errors, stack traces, the summary)
buried under thousands of lines of noise (passing tests, dependency
installation, progress bars, repeated lines).

Guarantees, checked by :meth:`LogCompressor.verify` and
:meth:`LogCompressor.altered` and enforced in the optimizer:

* every line matching an error/failure marker (including exception class
  names such as ``KeyError``) and every echoed shell command is kept;
* every line that is kept is kept verbatim and in its original order. Notes
  that PromptSieve adds (omitted-line counts, repeat counts, the footer) are
  always lines of their own, never appended to a kept line, so a command,
  path or error message is never altered.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Set

from .normalize import normalize

NOISE: Dict[str, re.Pattern] = {
    "passing-test": re.compile(
        r"(^\S+::\S+\s+PASSED(?:\s+\[\s*\d+%\])?\s*$"
        r"|^\s*[✓✔√]\s"
        r"|^\s*--- PASS:"
        r"|^=== (RUN|PAUSE|CONT)\s"
        r"|^ok\s+\S+\s+(\(cached\)|[\d.]+s)"
        r"|^\s*PASS\s+\S+"
        r"|^\S+\.(py|js|ts)\s+\.+\s*(\[\s*\d+%\])?\s*$"
        r"|^\[\s*OK\s*\]|^\[\s+PASSED\s+\]|^test \S+ \.\.\. ok$)"
    ),
    "dependency-install": re.compile(
        r"^\s*(Requirement already satisfied|Collecting\s|Downloading\s|Using cached\s|"
        r"Obtaining\s|Installing collected packages|Building wheel|Created wheel|Stored in directory|"
        r"npm (http|timing|sill|verb)\b|added \d+ packages|Resolving dependencies|"
        r"Downloaded\s|Compiling\s\S+\sv\d|Fetching\s|Get:\d+\s|Hit:\d+\s|Unpacking\s|Setting up\s|"
        r"Preparing to unpack|Selecting previously unselected)"
    ),
    "progress": re.compile(
        r"(^\s*\d{1,3}%\s*\||\[[=#>\-. ]{5,}\]\s*\d{1,3}%|^\s*[\d.]+\s*[kMG]?B/s|"
        r"^\s*\|[█▉▊▋▌▍▎▏ ]+\|)"
    ),
}

IMPORTANT = re.compile(
    r"(\berror\b|\berrors?:|exception|traceback|\bfail(ed|ure|ures|ing)?\b|\bfatal\b|\bpanic\b|"
    r"\bassert(ion)?\b|\bwarn(ing)?\b|denied|not found|no such file|segmentation fault|"
    r"timed? ?out|\bundefined\b|cannot|could not|unable to|^E\s{2,}|^>\s|\bERR!)",
    re.I,
)
# A raised exception: `KeyError: 'id'`, `KeyboardInterrupt`, `app.py:12: TypeError`,
# `java.lang.IllegalStateException: boom`. IMPORTANT's `\berror\b` cannot match
# such names because the class name runs into the word. A CamelCase name must
# start the line or follow ": " and be followed by ":" or the end of the line,
# so test IDs such as `test_raises_error PASSED` or `TestKeyError::test_a` are
# not mistaken for one.
EXCEPTION_LINE = re.compile(
    r"(?:^|:\s)(?:[A-Za-z_][\w$]*\.)*[A-Z]\w*(?:Error|Exception|Warning|Interrupt|Exit|Failure)(?::|$)"
)
SUMMARY = re.compile(
    r"(^=+ .*\b(passed|failed|error|errors|skipped)\b.*=+$|^Tests?:\s|^Test Suites:|"
    r"^Ran \d+ tests?|^(FAILED|OK)( \(|$)|\b\d+ (passed|failed)(,| in )|BUILD (SUCCESS|FAILURE)|"
    r"^Tests run: \d+)",
    re.I,
)
TIMESTAMP = re.compile(
    r"^\[?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?\]?\s*"
)
JAVA_FRAME = re.compile(r"^\s+at\s+[\w$.<>]+\(.*\)\s*$")
# Prefixes that CI systems and container runtimes put before every line:
# GitHub Actions timestamps, `docker compose` service names (`web-1  | `).
# Only one separating space is removed: the indentation after it is what marks
# a traceback frame.
LINE_PREFIX = re.compile(
    r"^\[?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?\]? ?"
    r"|^[\w.-]+\s+\| ?"
)
# An echoed shell command: `$ pytest -q`, or `set -x` tracing (`+ make`, `++ id -u`).
# These say what produced the output, so they are kept and never altered.
COMMAND = re.compile(r"^(?:\$|\++) \S")
# Lines PromptSieve itself writes. They are the only lines allowed in the
# output that are not verbatim lines of the input.
REPEAT_NOTE = re.compile(r"^\.\.\. \[previous line repeated \d+ more times?\]$")
ANNOTATION = re.compile(
    r"^(?:\.\.\. \[\d+ lines omitted\]|\t\.\.\. \d+ more frames \.\.\.|\[PromptSieve removed: [^\n]*\])$"
    r"|" + REPEAT_NOTE.pattern
)
# Lines that were evidently produced by a program. Text before the first such
# line and after the last one (a user's instructions or question around a pasted
# log) is kept verbatim: only the log body is compressed.
LOG_LINE = re.compile(
    r"^\s*\[?(?:TRACE|DEBUG|INFO|NOTICE|WARN|WARNING|ERROR|ERR|FATAL|CRITICAL|SEVERE)\b"
    r"|^\s*\[?(?:trace|debug|info|notice|warn|warning|error|fatal|critical)[\]:]"
    r"|^\s*\d{1,2}:\d\d:\d\d|^\[\s*\d+(?:[./]\d+)?\s*[%\]]"
    r"|^\S+::\S+|^(?:PASSED|FAILED|ERROR|XFAIL|XPASS|SKIPPED)\s|^E\s{2,}|^>\s"
    r"|^\s*File \".*\", line \d+|^Traceback \(most recent call last\)|^\s*Caused by:"
    r"|^[=_\-*#~]{5,}|^\S+\.[A-Za-z]\w*:\d+(?::\d+)?:|^(?:error|warning|note)(?:\[\w+\])?:"
    r"|^npm (?:ERR!|WARN)|^\s*at\s"
    r"|^[A-Za-z_][\w.$]*(?:Error|Exception|Warning|Exit|Interrupt|Failure)\b(?::|$)"
)


@dataclass
class LogStats:
    dropped: Counter = field(default_factory=Counter)
    duplicates_collapsed: int = 0
    lines_omitted: int = 0
    frames_collapsed: int = 0
    important_lines: int = 0


def looks_like_log(text: str) -> bool:
    lines = text.splitlines()
    if len(lines) < 20:
        return False
    hits = sum(
        1 for l in lines[:2000]
        if TIMESTAMP.match(l) or IMPORTANT.search(l) or SUMMARY.search(l)
        or any(p.search(l) for p in NOISE.values())
    )
    return hits / min(len(lines), 2000) > 0.15


class LogCompressor:
    name = "logs"

    def __init__(self, context: int = 3, head: int = 5, tail: int = 15,
                 max_lines: int = 300, max_frames: int | None = None,
                 strip_timestamps: bool = False, footer: bool = True):
        if min(context, head, tail, max_lines) < 0 or (max_frames is not None and max_frames < 2):
            raise ValueError("log limits must be nonnegative and max_frames >= 2")
        self.context, self.head, self.tail = context, head, tail
        self.max_lines, self.max_frames = max_lines, max_frames
        self.strip_timestamps, self.footer = strip_timestamps, footer
        self.last_stats = LogStats()

    # -- public -----------------------------------------------------------
    def apply(self, text: str) -> str:
        st = self.last_stats = LogStats()
        preamble, lines, epilogue = _split_surrounding_text(normalize(text).split("\n"))
        if self.strip_timestamps:
            lines = [TIMESTAMP.sub("", l) for l in lines]

        lines = self._drop_noise(lines, st)
        lines = self._collapse_frames(lines, st)
        lines = self._dedupe(lines, st)
        lines = self._focus(lines, st)

        out = "\n".join(preamble + lines + epilogue).strip("\n")
        if self.footer:
            notes = [f"{n} {k} lines" for k, n in st.dropped.most_common()]
            if st.duplicates_collapsed:
                notes.append(f"{st.duplicates_collapsed} repeated lines")
            if st.frames_collapsed:
                notes.append(f"{st.frames_collapsed} stack frames")
            if st.lines_omitted:
                notes.append(f"{st.lines_omitted} other lines far from any error")
            if notes:
                out += "\n[PromptSieve removed: " + ", ".join(notes) + "]"
        return out + "\n"

    @staticmethod
    def verify(original: str, compressed: str) -> List[str]:
        """Return important lines, echoed commands, and non-log text
        surrounding the log, that are missing from the compressed output."""
        comp = Counter(l.strip() for l in normalize(compressed).split("\n"))
        missing = []
        lines = normalize(original).split("\n")
        preamble, _, epilogue = _split_surrounding_text(lines)
        surrounding = {id(l) for l in preamble + epilogue}
        commands = set()
        for line in lines:
            s = line.strip()
            if s and (id(line) in surrounding or _diagnostic(s)):
                key = s if comp[s] else TIMESTAMP.sub("", s)
                if not comp[key]:
                    missing.append(s)
                else:
                    comp[key] -= 1
            elif s and _is_command(line):
                commands.add(s)
        # A repeated command may be collapsed to one copy plus a repeat note,
        # and repeats differ only in their timestamps, so compare without them
        # and require each command to survive once.
        present = {TIMESTAMP.sub("", l.strip()) for l in normalize(compressed).split("\n")}
        missing += sorted(s for s in commands if TIMESTAMP.sub("", s) not in present)
        return missing

    @staticmethod
    def altered(original: str, compressed: str) -> List[str]:
        """Return output lines that are neither PromptSieve's own notes nor
        verbatim lines of ``original`` in their original order.

        An empty list means the output is the input with whole lines removed
        and notes inserted, nothing else. Leading timestamps may be stripped
        (``strip_timestamps``); no other change to a line is accepted.
        """
        source = normalize(original).split("\n")
        changed, pos = [], 0
        for line in compressed.split("\n"):
            if not line or ANNOTATION.match(line):
                continue
            k = pos
            while k < len(source) and line != source[k] and line != TIMESTAMP.sub("", source[k]):
                k += 1
            if k == len(source):
                changed.append(line)
            else:
                pos = k + 1
        return changed

    # -- steps ------------------------------------------------------------
    def _drop_noise(self, lines: List[str], st: LogStats) -> List[str]:
        kept = []
        for l in lines:
            cat = _noise_category(l)
            if cat and not (_diagnostic(l) or _is_command(l)):
                st.dropped[cat] += 1
            else:
                kept.append(l)
        return kept

    def _collapse_frames(self, lines: List[str], st: LogStats) -> List[str]:
        out, run = [], []

        def flush():
            if self.max_frames is not None and len(run) > self.max_frames and not any(IMPORTANT.search(l) for l in run):
                keep = self.max_frames // 2
                out.extend(run[:keep])
                out.append(f"\t... {len(run) - 2 * keep} more frames ...")
                out.extend(run[-keep:])
                st.frames_collapsed += len(run) - 2 * keep
            else:
                out.extend(run)
            run.clear()

        for l in lines:
            if JAVA_FRAME.match(l):
                run.append(l)
            else:
                flush()
                out.append(l)
        flush()
        return out

    def _dedupe(self, lines: List[str], st: LogStats) -> List[str]:
        out: List[str] = []
        prev_key, run = None, []
        for l in lines + [None]:  # sentinel
            key = TIMESTAMP.sub("", l).strip() if l is not None else None
            if l is not None and _diagnostic(l):
                key = object()  # retain diagnostic occurrences and timestamps
            if key == prev_key and key:
                run.append(l)
                continue
            if len(run) > 1:
                # The count goes on a line of its own: appending it to the kept
                # line would turn `make install` into `make install  [x3]`.
                extra = len(run) - 1
                note = f"... [previous line repeated {extra} more time{'s' if extra > 1 else ''}]"
                if len(note) < sum(len(r) + 1 for r in run[1:]):
                    out.append(note)
                    st.duplicates_collapsed += extra
                else:  # the note would be longer than what it replaces
                    out.extend(run[1:])
            if l is not None:
                out.append(l)
            prev_key, run = key, [l]
        return out

    def _focus(self, lines: List[str], st: LogStats) -> List[str]:
        # With no recognized diagnostic or summary there is nothing to focus
        # on; keeping only the head and tail would discard the log blindly.
        if not any(_diagnostic(l) for l in lines):
            return lines
        # Failed pytest sections can contain arbitrary captured output and
        # assertion diffs. Keep those sections in full, even beyond max_lines.
        if any(re.search(r"^=+\s+(?:FAILURES|ERRORS)\s+=+|^-+ Captured ", l) for l in lines):
            st.important_lines = sum(1 for l in lines if IMPORTANT.search(l))
            return lines
        if len(lines) <= self.max_lines:
            st.important_lines = sum(1 for l in lines if IMPORTANT.search(l))
            return lines
        keep: Set[int] = set(range(min(self.head, len(lines))))
        keep |= set(range(max(0, len(lines) - self.tail), len(lines)))
        in_tb = False
        for i, l in enumerate(lines):
            # CI and container logs prefix every line (timestamps, service
            # names); judge the traceback structure on the text after that.
            body = _line_body(l)
            if body.startswith("Traceback") or body.lstrip().startswith("Caused by:"):
                in_tb = True
            if in_tb:
                keep.add(i)
                if body and not body[0].isspace() and not body.startswith(("Traceback", "Caused by")):
                    in_tb = False  # the exception line itself ends the block
                continue
            if _diagnostic(l):
                st.important_lines += 1
                keep |= set(range(max(0, i - self.context), min(len(lines), i + self.context + 1)))
            elif JAVA_FRAME.match(l) or l.startswith("\t... ") or _is_command(l):
                keep.add(i)
        # A repeat note and the line it counts are shown together or not at all.
        for i in range(1, len(lines)):
            if (i in keep or i - 1 in keep) and REPEAT_NOTE.match(lines[i]):
                keep.update((i - 1, i))
        out, gap = [], 0
        for i, l in enumerate(lines):
            if i in keep:
                if gap:
                    out.append(f"... [{gap} lines omitted]")
                    st.lines_omitted += gap
                    gap = 0
                out.append(l)
            else:
                gap += not REPEAT_NOTE.match(l)  # its repeats are already counted as repeated lines
        if gap:
            out.append(f"... [{gap} lines omitted]")
            st.lines_omitted += gap
        return out


def _diagnostic(line: str) -> bool:
    return bool(IMPORTANT.search(line) or SUMMARY.search(line)
                or EXCEPTION_LINE.search(_line_body(line).strip()))


def _line_body(line: str) -> str:
    """The line without a CI timestamp or container prefix."""
    return LINE_PREFIX.sub("", line, count=1)


def _is_command(line: str) -> bool:
    return bool(COMMAND.match(_line_body(line).lstrip()))


def _is_log_line(line: str) -> bool:
    return bool(TIMESTAMP.match(line) or LOG_LINE.search(line) or JAVA_FRAME.match(line)
                or SUMMARY.search(line) or _noise_category(line))


def _split_surrounding_text(lines: List[str]):
    """Split into (text before the log, log body, text after the log)."""
    idx = [i for i, l in enumerate(lines) if l.strip() and _is_log_line(l)]
    if not idx:
        return lines, [], []
    return lines[:idx[0]], lines[idx[0]:idx[-1] + 1], lines[idx[-1] + 1:]


def _noise_category(line: str):
    for cat, pat in NOISE.items():
        if pat.search(line):
            return cat
    return None


def _is_noise(line: str) -> bool:
    return _noise_category(line) is not None and not SUMMARY.search(line)
