"""Phase3-v1: four unrun pilot tasks and two newly authored holdouts.

No compressor imports this module. Workloads/checks are authored before the
first compression replay and are not adjusted to improve measured savings.
"""
from dataclasses import asdict, dataclass

from .activation import ActivationTask
from .pilot_tasks import code, tasks as pilot_tasks


@dataclass(frozen=True)
class PhaseTask(ActivationTask):
    origin: str = "new-holdout"
    initial_markers: tuple[str, ...] = ("FAILED tests/test_public.py::test_regression",)
    success_marker: str = "121 passed"

    def files(self):
        result = super().files()
        if self.id == "phase3-compile-names":
            # Real compilation, not printed facsimiles of compiler output.
            result["workload.py"] = (
                "import compileall,sys\n"
                "ok=compileall.compile_dir('build_inputs',quiet=0)\n"
                "ok=compileall.compile_file('subject.py',quiet=0) and ok\n"
                "if not ok: sys.exit(1)\n"
                "import pytest\n"
                "raise SystemExit(pytest.main(['-v','--tb=short','-ra','-p','no:cacheprovider','tests/test_public.py']))\n")
            for i in range(120):
                result[f"build_inputs/source_module_{i:03d}.py"] = f"BUILD_UNIT = {i}\n"
        return result


def tasks():
    result = [PhaseTask(**asdict(t), origin="unrun-pilot-v1",
        initial_markers=(("FAILED tests/test_public.py::test_regression", "UnicodeDecodeError")
                         if t.id == "pilot-stream-lines" else ("FAILED tests/test_public.py::test_regression",)),
        success_marker="5 passed" if t.expected_unchanged else "121 passed")
        for t in pilot_tasks() if t.id != "pilot-junit-summary"]
    result.append(PhaseTask(
        id="phase3-byte-ranges", category="protocol-parser",
        instruction=("Repair subject.py. parse_range(header, size) parses exactly one HTTP-style bytes range. "
            "Return a half-open (start, stop) within a resource of nonnegative integer length size. "
            "Support bytes=a-b (inclusive end, clamped), bytes=a-, and bytes=-n (positive suffix length, clamped). "
            "Require ASCII decimal digits, lowercase bytes= and no whitespace or multiple ranges. "
            "Raise ValueError for malformed, reversed or unsatisfiable ranges, including any range for size zero. "
            "A negative size raises ValueError."),
        source=code('''
            def parse_range(header,size):
                start,end=header.removeprefix('bytes=').split('-')
                return int(start),int(end)+1
        '''),
        solution=code('''
            import re
            def parse_range(header,size):
                if size<0: raise ValueError('negative size')
                match=re.fullmatch(r'bytes=([0-9]*)-([0-9]*)',header)
                if not match or not size: raise ValueError('invalid range')
                left,right=match.groups()
                if not left:
                    if not right or int(right)==0: raise ValueError('invalid suffix')
                    return max(0,size-int(right)),size
                start=int(left)
                if start>=size: raise ValueError('unsatisfiable')
                end=int(right) if right else size-1
                if end<start: raise ValueError('reversed')
                return start,min(size,end+1)
        '''),
        public_check=code('''
            import pytest,subject
            @pytest.mark.parametrize('n',range(120))
            def test_exact_range(n):
                assert subject.parse_range(f'bytes={n}-{n+2}',200)==(n,n+3)
            def test_regression():
                assert subject.parse_range('bytes=7-99',10)==(7,10)
        '''),
        private_check=code('''
            # Independent expected positions, not the reference parser.
            import itertools
            for size in range(1,17):
                positions=list(range(size))
                for start,end in itertools.combinations_with_replacement(range(size+3),2):
                    expected=[p for p in positions if start<=p<=end]
                    if expected:
                        assert subject.parse_range(f'bytes={start}-{end}',size)==(expected[0],expected[-1]+1)
                    else:
                        try: subject.parse_range(f'bytes={start}-{end}',size)
                        except ValueError: pass
                        else: raise AssertionError('unsatisfiable must fail')
                for n in range(1,size+4):
                    suffix=positions[-n:]
                    assert subject.parse_range(f'bytes=-{n}',size)==(suffix[0],size)
                for n in range(size):
                    assert subject.parse_range(f'bytes={n}-',size)==(n,size)
            for header,size in [('bytes=0-0',0),('bytes=0-0',-1),('bytes=-0',4),('bytes=-',4),
                ('bytes=3-1',4),('bytes=0-1,3-4',9),('bytes= 1-2',9),('Bytes=1-2',9),
                ('bytes=+1-2',9),('bytes=١-2',9),('bytes=1-2'+chr(10),9),('0-1',9),('bytes=4-',4)]:
                try: subject.parse_range(header,size)
                except ValueError: pass
                else: raise AssertionError('invalid range accepted')
        '''), style="pilot-pytest"))
    result.append(PhaseTask(
        id="phase3-compile-names", category="compilation-and-unicode",
        instruction=("Repair subject.py so it compiles. unique_names(values) accepts a one-pass iterable of strings "
            "and returns the first spelling of each distinct name in input order, using Unicode casefold for equality. "
            "Do not sort or normalize Unicode. Empty strings are valid. Reject non-string elements with TypeError. "
            "The workload first compiles the project, then runs its tests."),
        source="def unique_names(values)\n    return sorted(set(values))\n",
        solution=code('''
            def unique_names(values):
                seen=set()
                result=[]
                for value in values:
                    if not isinstance(value,str): raise TypeError('names must be strings')
                    key=value.casefold()
                    if key not in seen:
                        seen.add(key)
                        result.append(value)
                return result
        '''),
        public_check=code('''
            import pytest,subject
            @pytest.mark.parametrize('n',range(120))
            def test_distinct_names(n):
                assert subject.unique_names([f'a{n}',f'b{n}'])==[f'a{n}',f'b{n}']
            def test_regression():
                assert subject.unique_names(['z','A','a','Z'])==['z','A']
        '''),
        private_check=code('''
            # Independent quadratic equivalence-class oracle.
            import random
            rng=random.Random(613)
            pool=['Straße','STRASSE','Σ','σ','ς','東京','','A','a','é','e\u0301']
            for _ in range(80):
                values=[rng.choice(pool) for _ in range(rng.randrange(24))]
                expected=[v for i,v in enumerate(values) if all(v.casefold()!=p.casefold() for p in values[:i])]
                assert subject.unique_names(iter(values))==expected
            assert subject.unique_names(iter([]))==[]
            for bad in (None,1,b'name'):
                try: subject.unique_names(iter(['ok',bad,'later']))
                except TypeError: pass
                else: raise AssertionError('non-string must fail')
        '''), style="pilot-pytest", initial_markers=("SyntaxError", "subject.py")))
    return result
