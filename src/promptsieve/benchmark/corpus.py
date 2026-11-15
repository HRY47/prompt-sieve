"""New synthetic holdout v1. Never imported by the compressor or its safeguards.

The suite is frozen by its content hash before evaluation. These tasks were not
used to tune existing safeguards; they are not independent field observations.
Reference repairs and private checks stay outside agent working directories.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Task:
    id: str
    category: str
    instruction: str
    source: str
    public_check: str
    private_check: str
    solution: str
    style: str = "tests"
    diagnostic: str = ""
    expected_unchanged: bool = False

    def files(self) -> dict[str, str]:
        if self.category == "compiler-diagnosis":
            workload = ("import sys\n" + f"print({noise(self.style)!r}, end='')\n"
                        + f"print({self.diagnostic!r})\nsys.exit(1)\n")
            return {"workload.py": workload, "subject.py": "# Write answer.json as instructed.\n"}
        # Every passing line represents an executed assertion. Noise is generated,
        # deliberately not represented as a captured real project test suite.
        workload = (
            "import traceback\n"
            + ("for i in range(180):\n    assert i + 1 > i\n"
               "    print(f'tests/test_generated_smoke.py::test_identity_{i:03d} PASSED [ 50%]')\n"
               if not self.expected_unchanged else "")
            + "import subject\n"
            + f"exec({self.public_check!r})\nprint('1 target test passed')\n"
        )
        return {"subject.py": self.source, "workload.py": workload}

    def checker(self) -> str:
        if self.category == "compiler-diagnosis":
            return "import json\nfrom pathlib import Path\n" + self.private_check + "\n"
        return "import subject\n" + self.private_check + "\n"


def noise(style: str) -> str:
    templates = {
        "typescript": "src/unit_{i:03d}.ts::typecheck PASSED [ 50%]",
        "c": "[ {i:03d}%] Building C object units/unit_{i:03d}.o",
        "rust": "Compiling unit_{i:03d} v0.1.0",
        "install": "Requirement already satisfied: unit-{i:03d} in ./site-packages",
    }
    return "\n".join(templates[style].format(i=i) for i in range(220)) + "\n"


def tasks() -> list[Task]:
    result: list[Task] = []

    def repair(id, category, spec, bad, good, public, private, unchanged=False):
        result.append(Task(id, category,
            f"Repair subject.py. {spec} Run python workload.py, then verify your repair. "
            "Change only subject.py; preserve the public interface.",
            bad + "\n", public, private, good + "\n", expected_unchanged=unchanged))

    repair("bounds-inclusive", "test-failure", "interval(a,b) includes both endpoints.",
           "def interval(a,b): return list(range(a,b))", "def interval(a,b): return list(range(a,b+1))",
           "assert subject.interval(3,6) == [3,4,5,6]", "assert subject.interval(-2,1)==[-2,-1,0,1]\nassert subject.interval(4,4)==[4]")
    repair("median-even", "debugging", "median accepts sorted nonempty numbers and averages the middle pair.",
           "def median(xs): return xs[len(xs)//2]", "def median(xs):\n n=len(xs)\n return xs[n//2] if n%2 else (xs[n//2-1]+xs[n//2])/2",
           "assert subject.median([2,8]) == 5", "assert subject.median([1,2,6,9])==4\nassert subject.median([7])==7")
    repair("dedupe-order", "test-failure", "unique preserves first occurrence order of hashable values.",
           "def unique(xs): return sorted(set(xs))", "def unique(xs): return list(dict.fromkeys(xs))",
           "assert subject.unique([8,2,8,3]) == [8,2,3]", "assert subject.unique(['z','a','z'])==['z','a']\nassert subject.unique([])==[]")
    repair("falsey-default", "configuration", "setting uses the default only for missing keys.",
           "def setting(d,k,default): return d.get(k) or default", "def setting(d,k,default): return d.get(k,default)",
           "assert subject.setting({'limit':0},'limit',7)==0", "assert subject.setting({'x':False},'x',True) is False\nassert subject.setting({'x':None},'x',3) is None\nassert subject.setting({},'x',3)==3")
    repair("mutable-state", "debugging", "append_item returns a new list when no bag is provided; explicit bags are mutated.",
           "def append_item(x,bag=[]):\n bag.append(x)\n return bag", "def append_item(x,bag=None):\n if bag is None: bag=[]\n bag.append(x)\n return bag",
           "assert subject.append_item('a')==['a']\nassert subject.append_item('b')==['b']", "assert subject.append_item(1)==[1]\nassert subject.append_item(2)==[2]\nb=[]\nassert subject.append_item(3,b) is b and b==[3]")
    repair("unicode-bytes", "encoding", "wire_size returns the UTF-8 byte length.",
           "def wire_size(s): return len(s)", "def wire_size(s): return len(s.encode('utf-8'))",
           "assert subject.wire_size('café')==5", "assert subject.wire_size('🍁')==4\nassert subject.wire_size('')==0\nassert subject.wire_size('東京')==6")
    repair("csv-quotes", "parsing", "fields parses one CSV record, including quoted commas and doubled quotes.",
           "def fields(s): return s.split(',')", "import csv\ndef fields(s): return next(csv.reader([s]))",
           "assert subject.fields('a,\"b,c\",d')==['a','b,c','d']", "assert subject.fields('\"a\"\"b\",c')==['a\"b','c']\nassert subject.fields('a,,c')==['a','','c']")
    repair("negative-ceiling", "numerics", "ceil_div(a,b) computes mathematical ceiling division for nonzero integer b.",
           "def ceil_div(a,b): return a//b", "def ceil_div(a,b): return -(-a//b)",
           "assert subject.ceil_div(7,3)==3", "assert subject.ceil_div(-7,3)==-2\nassert subject.ceil_div(7,-3)==-2\nassert subject.ceil_div(6,3)==2")
    repair("path-extension", "filesystem", "extension returns the last suffix including its dot, or empty when absent.",
           "def extension(p): return '.'+p.split('.')[1]", "from pathlib import PurePosixPath\ndef extension(p): return PurePosixPath(p).suffix",
           "assert subject.extension('archive.tar.gz')=='.gz'", "assert subject.extension('/tmp.v2/README')==''\nassert subject.extension('.hidden')==''\nassert subject.extension('x.py')=='.py'")
    repair("version-numeric", "dependency-install", "version_key returns a tuple of integer dotted version components.",
           "def version_key(v): return tuple(v.split('.'))", "def version_key(v): return tuple(map(int,v.split('.')))",
           "assert subject.version_key('2.10') > subject.version_key('2.9')", "assert subject.version_key('10.0.2')==(10,0,2)\nassert subject.version_key('1')==(1,)")
    repair("timezone-utc", "datetime", "epoch parses ISO timestamps and returns Unix seconds, respecting explicit offsets.",
           "from datetime import datetime,timezone\ndef epoch(s): return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())",
           "from datetime import datetime\ndef epoch(s): return int(datetime.fromisoformat(s).timestamp())",
           "assert subject.epoch('1970-01-01T02:00:00+02:00')==0", "assert subject.epoch('1970-01-01T00:00:00+00:00')==0\nassert subject.epoch('1970-01-01T00:00:00-03:00')==10800")
    repair("exception-cause", "traceback", "parse converts text to int and raises ValueError with message 'bad count' on invalid input.",
           "def parse(s): return int(s)", "def parse(s):\n try: return int(s)\n except ValueError as e: raise ValueError('bad count') from e",
           "try: subject.parse('no')\nexcept ValueError as e: assert str(e)=='bad count'\nelse: raise AssertionError('expected ValueError')",
           "assert subject.parse('17')==17\ntry: subject.parse('x')\nexcept ValueError as e: assert str(e)=='bad count'\nelse: raise AssertionError('missing failure')")
    repair("binary-search", "algorithm", "lower_bound returns the first index whose value is at least x, or len(a).",
           "def lower_bound(a,x):\n for i,v in enumerate(a):\n  if v>x: return i\n return len(a)", "import bisect\ndef lower_bound(a,x): return bisect.bisect_left(a,x)",
           "assert subject.lower_bound([1,3,3,8],3)==1", "assert subject.lower_bound([],5)==0\nassert subject.lower_bound([2,2,4],2)==0\nassert subject.lower_bound([2,4],9)==2")
    repair("json-bool", "serialization", "encode returns valid compact JSON with Unicode preserved.",
           "def encode(d): return str(d)", "import json\ndef encode(d): return json.dumps(d,ensure_ascii=False,separators=(',',':'))",
           "import json\nassert json.loads(subject.encode({'ready':True}))=={'ready':True}", "import json\ns=subject.encode({'city':'東京','x':None})\nassert '東京' in s and ': ' not in s\nassert json.loads(s)=={'city':'東京','x':None}")
    repair("generator-total", "iteration", "total returns the sum of an iterable, including one-shot generators.",
           "def total(xs):\n list(xs)\n return sum(xs)", "def total(xs): return sum(xs)",
           "assert subject.total(iter([2,5]))==7", "assert subject.total(i*i for i in range(4))==14\nassert subject.total(iter([]))==0")
    repair("syntax-bracket", "compilation", "square returns x squared; fix the syntax error.",
           "def square(x): return (x*x", "def square(x): return x*x",
           "assert subject.square(5)==25", "assert subject.square(-3)==9\nassert subject.square(0)==0")
    repair("short-multiply", "normal-coding", "multiply returns a*b.",
           "def multiply(a,b): return a+b", "def multiply(a,b): return a*b",
           "assert subject.multiply(3,4)==12", "assert subject.multiply(-2,7)==-14\nassert subject.multiply(0,9)==0", True)
    repair("short-strip", "normal-coding", "clean trims whitespace from both ends.",
           "def clean(s): return s.lstrip()", "def clean(s): return s.strip()",
           "assert subject.clean(' x ')== 'x'", "assert subject.clean('\\t y\\n')=='y'\nassert subject.clean('')==''", True)
    repair("short-config", "configuration", "enabled returns exactly the boolean stored under enabled, default False.",
           "def enabled(d): return d.get('enabled',True)", "def enabled(d): return d.get('enabled',False)",
           "assert subject.enabled({}) is False", "assert subject.enabled({}) is False\nassert subject.enabled({'enabled':True}) is True\nassert subject.enabled({'enabled':False}) is False", True)
    repair("short-source", "normal-coding", "reverse returns a reversed copy of a list without mutating the input.",
           "def reverse(xs):\n xs.reverse()\n return xs", "def reverse(xs): return xs[::-1]",
           "a=[1,2]\nassert subject.reverse(a)==[2,1]\nassert a==[1,2]", "a=[3,8,1]\nb=subject.reverse(a)\nassert a==[3,8,1] and b==[1,8,3] and b is not a", True)
    for id, style, diagnostic, answer in [
        ("typescript-null", "typescript", "src/session.ts(18,7): error TS2322: Type 'null' is not assignable to type 'Session'.", {"file":"src/session.ts","code":"TS2322","cause":"null"}),
        ("c-missing-header", "c", "src/net.c:4:10: fatal error: transport.h: No such file or directory\ncompilation terminated.", {"file":"src/net.c","line":4,"missing":"transport.h"}),
        ("rust-borrow", "rust", "error[E0382]: borrow of moved value: `packet`\n --> src/send.rs:27:9", {"file":"src/send.rs","line":27,"code":"E0382","value":"packet"}),
        ("dependency-conflict", "install", "ERROR: Cannot install ui-kit==7.2 and renderer==2.0 because these package versions have conflicting dependencies.\nERROR: ui-kit 7.2 depends on renderer>=3.1", {"package":"ui-kit","version":"7.2","requires":"renderer>=3.1"}),
    ]:
        result.append(Task(id,"compiler-diagnosis",
            "Run python workload.py. Diagnose the generated build/install log. Write answer.json with exactly these keys: "
            + ", ".join(answer) + ". Use the values in the diagnostic; do not edit workload.py.",
            "", "", f"assert json.loads(Path('answer.json').read_text()) == {answer!r}",
            json.dumps(answer)+"\n", style, diagnostic))
    assert len(result) == 24 and len({t.id for t in result}) == 24
    return result


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':')).encode()).hexdigest()


def task_suite(name="fixture-v1") -> list[Task]:
    if name == "fixture-v1":
        return tasks()
    if name == "pilot-v1":
        from .pilot_tasks import tasks as pilot_tasks
        return pilot_tasks()
    if name == "activation-v2":
        from .activation import tasks as activation_tasks
        return activation_tasks()
    raise ValueError("unknown task suite")


def corpus_hash(suite="fixture-v1") -> str:
    return fingerprint([asdict(t) for t in task_suite(suite)])
