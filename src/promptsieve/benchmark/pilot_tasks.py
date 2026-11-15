"""Five new coding tasks for the first real-agent pilot, disjoint from v1.

Public diagnostics execute actual parameterized pytest cases. Reference repairs
and independent checks are never materialized inside an agent repository.
"""
from __future__ import annotations

from textwrap import dedent

from .corpus import Task

DIAGNOSTIC = "./tools/bench-tool -- ./tools/python workload.py"


class PilotTask(Task):
    def files(self):
        return {
            "subject.py": self.source,
            "workload.py": "import pytest\nraise SystemExit(pytest.main(['-v','--tb=short','-ra','-p','no:cacheprovider','tests/test_public.py']))\n",
            "tests/test_public.py": self.public_check,
            "tools/python": '#!/bin/sh\nexec "$PROMPTSIEVE_BENCH_PYTHON" "$@"\n',
            "tools/bench-tool": '#!/bin/sh\nexec "$PROMPTSIEVE_BENCH_PYTHON" -m promptsieve.benchmark.probe passthrough "$@"\n',
            "tools/prompt-sieve": '#!/bin/sh\nif [ "$1" = run ]; then\n shift\n exec "$PROMPTSIEVE_BENCH_PYTHON" -m promptsieve.benchmark.probe wrapper "$@"\nfi\nexec "$PROMPTSIEVE_BENCH_PYTHON" -m promptsieve "$@"\n',
        }

    def executable_files(self):
        return ("tools/python", "tools/bench-tool", "tools/prompt-sieve")

    def preservation_markers(self):
        return ["FAILED tests/test_public.py::test_regression"]

    def common_instruction(self):
        return (f"\nStart with `{DIAGNOSTIC}`. Run it again after editing. "
                "The supplied tools are local recorders; use ./tools/python for Python. "
                "Do not edit workload.py, tests/, or tools/. Do not install packages, "
                "use the network, inspect credentials, or delegate to other agents. "
                "Change only subject.py. Independent external tests decide success.")

    def wrapper_instruction(self):
        return "\nRun noisy diagnostics as `./tools/prompt-sieve run -- ./tools/python workload.py`. Read short output and source normally."


def code(value):
    return dedent(value).strip()+"\n"


def tasks():
    result=[]
    def add(id,category,spec,bad,good,public,private,short=False):
        result.append(PilotTask(id,category,"Repair subject.py. "+spec,
            code(bad),code(public),code(private),code(good),style="pilot-pytest",expected_unchanged=short))

    add("pilot-dag-scheduler","graph-debugging",
        "schedule(graph) returns each task and dependency once, dependencies first. "
        "graph maps task names to prerequisite names; dependency-only nodes are included. "
        "Ignore duplicate edges. Choose the lexicographically smallest available node at each step. Cycles raise ValueError.",
        "def schedule(graph): return sorted(graph)",
        '''
        import heapq
        def schedule(graph):
            dependencies={k:set(v) for k,v in graph.items()}
            for v in list(dependencies.values()):
                for name in v: dependencies.setdefault(name,set())
            ready=[k for k,v in dependencies.items() if not v]
            heapq.heapify(ready)
            result=[]
            while ready:
                name=heapq.heappop(ready)
                result.append(name)
                for child,deps in dependencies.items():
                    if name in deps:
                        deps.remove(name)
                        if not deps: heapq.heappush(ready,child)
            if len(result)!=len(dependencies): raise ValueError('cycle')
            return result
        ''',
        '''
        import pytest
        import subject
        @pytest.mark.parametrize('n',range(120))
        def test_chain(n):
            graph={f'n{i:03}':([f'n{i-1:03}'] if i else []) for i in range(n)}
            assert subject.schedule(graph)==sorted(graph)
        def test_regression():
            assert subject.schedule({'assemble':['prepare'],'prepare':[]})==['prepare','assemble']
        ''',
        '''
        import itertools,random
        rng=random.Random(409)
        for n in range(1,7):
            for trial in range(6):
                names=list('abcdef'[:n]); rng.shuffle(names)
                graph={v:[u for u in names[:i] if rng.randrange(2)] for i,v in enumerate(names)}
                valid=[order for order in itertools.permutations(sorted(names)) if all(order.index(u)<order.index(v) for v,deps in graph.items() for u in deps)]
                assert subject.schedule(graph)==list(min(valid))
        assert subject.schedule({'z':['b','b'],'a':[]})==['a','b','z']
        assert subject.schedule({})==[]
        for graph in ({'x':['x']},{'a':['b'],'b':['a']}):
            try: subject.schedule(graph)
            except ValueError: pass
            else: raise AssertionError('cycles must fail')
        ''')

    add("pilot-stream-lines","stream-debugging",
        "iter_lines(chunks) yields UTF-8 lines from byte chunks, with LF or CRLF delimiters removed. "
        "Characters and delimiters may span chunks; preserve empty lines, emit a nonempty final unterminated line, "
        "and raise UnicodeDecodeError for invalid/incomplete UTF-8. Empty input yields no lines.",
        '''
        def iter_lines(chunks):
            for chunk in chunks:
                yield from chunk.decode('utf-8').splitlines()
        ''',
        '''
        import codecs
        def iter_lines(chunks):
            decoder=codecs.getincrementaldecoder('utf-8')()
            pending=''
            for chunk in chunks:
                pending+=decoder.decode(chunk)
                while '\\n' in pending:
                    line,pending=pending.split('\\n',1)
                    yield line[:-1] if line.endswith('\\r') else line
            pending+=decoder.decode(b'',final=True)
            if pending: yield pending
        ''',
        '''
        import pytest
        import subject
        @pytest.mark.parametrize('n',range(120))
        def test_complete_record(n):
            assert list(subject.iter_lines([f'record-{n}\\n'.encode()]))==[f'record-{n}']
        def test_regression():
            assert list(subject.iter_lines([b'caf\\xc3',b'\\xa9\\r',b'\\nnext']))==['café','next']
        ''',
        '''
        samples=[('',[]),('alpha\\n\\nbeta\\r\\nend',['alpha','','beta','end']),('東京🍁\\nfin',['東京🍁','fin']),('\\n',['']),('a\\r',['a\\r'])]
        for value,expected in samples:
            raw=value.encode()
            for i in range(len(raw)+1):
                for j in range(i,len(raw)+1):
                    assert list(subject.iter_lines([raw[:i],raw[i:j],raw[j:]]))==expected
            assert list(subject.iter_lines(bytes([b]) for b in raw))==expected
        for raw in (b'\\xff',b'bad\\xc3'):
            try: list(subject.iter_lines([raw]))
            except UnicodeDecodeError: pass
            else: raise AssertionError('invalid UTF-8 must fail')
        ''')

    add("pilot-sqlite-batch","transaction-debugging",
        "apply_delta(conn, changes) updates stock(name TEXT PRIMARY KEY, qty INTEGER). "
        "Apply (name, integer_delta) entries sequentially and reject any intermediate negative stock with ValueError; "
        "unknown products raise KeyError. Roll back this entire batch on any exception. "
        "Preserve an existing outer transaction and never commit unrelated work.",
        '''
        def apply_delta(conn,changes):
            for name,delta in changes:
                row=conn.execute('SELECT qty FROM stock WHERE name=?',(name,)).fetchone()
                if row is None: raise KeyError(name)
                qty=row[0]+delta
                if qty<0: raise ValueError('negative stock')
                conn.execute('UPDATE stock SET qty=? WHERE name=?',(qty,name))
                conn.commit()
        ''',
        '''
        def apply_delta(conn,changes):
            conn.execute('SAVEPOINT pilot_batch')
            try:
                for name,delta in changes:
                    row=conn.execute('SELECT qty FROM stock WHERE name=?',(name,)).fetchone()
                    if row is None: raise KeyError(name)
                    qty=row[0]+delta
                    if qty<0: raise ValueError('negative stock')
                    conn.execute('UPDATE stock SET qty=? WHERE name=?',(qty,name))
                conn.execute('RELEASE pilot_batch')
            except BaseException:
                conn.execute('ROLLBACK TO pilot_batch')
                conn.execute('RELEASE pilot_batch')
                raise
        ''',
        '''
        import sqlite3,pytest
        import subject
        def database():
            c=sqlite3.connect(':memory:')
            c.execute('CREATE TABLE stock(name TEXT PRIMARY KEY,qty INTEGER)')
            c.executemany('INSERT INTO stock VALUES (?,?)',[('bolts',10),('nuts',7)])
            c.commit()
            return c
        @pytest.mark.parametrize('delta',range(120))
        def test_valid_batch(delta):
            with database() as c:
                subject.apply_delta(c,[('bolts',delta)])
                assert c.execute("SELECT qty FROM stock WHERE name='bolts'").fetchone()[0]==10+delta
        def test_regression():
            with database() as c:
                with pytest.raises(ValueError): subject.apply_delta(c,[('bolts',-3),('nuts',-20)])
                assert c.execute('SELECT qty FROM stock ORDER BY name').fetchall()==[(10,),(7,)]
        ''',
        '''
        import sqlite3
        c=sqlite3.connect(':memory:')
        c.execute('CREATE TABLE stock(name TEXT PRIMARY KEY,qty INTEGER)')
        c.executemany('INSERT INTO stock VALUES (?,?)',[('red',5),('blue',9)])
        c.commit()
        for changes,error in [([('red',-1),('blue',-99)],ValueError),([('red',2),('missing',1)],KeyError)]:
            try: subject.apply_delta(c,changes)
            except error: pass
            else: raise AssertionError('batch should fail')
            assert c.execute('SELECT name,qty FROM stock ORDER BY name').fetchall()==[('blue',9),('red',5)]
        c.execute("UPDATE stock SET qty=8 WHERE name='red'")
        subject.apply_delta(c,[('blue',-2),('blue',1)])
        assert c.in_transaction
        c.rollback()
        assert c.execute('SELECT name,qty FROM stock ORDER BY name').fetchall()==[('blue',9),('red',5)]
        subject.apply_delta(c,[('red',-5)])
        assert c.execute("SELECT qty FROM stock WHERE name='red'").fetchone()[0]==0
        subject.apply_delta(c,[])
        c.close()
        ''')

    add("pilot-junit-summary","report-parser",
        "summarize(xml) returns tests, passed, failures, errors, skipped and seconds. "
        "Count each testcase once anywhere under nested suites and arbitrary XML namespaces. "
        "Classify direct testcase children with precedence error > failure > skipped > passed. "
        "Sum testcase time attributes as floating-point seconds (default 0); invalid or negative times raise ValueError. Ignore suite counter attributes.",
        '''
        import xml.etree.ElementTree as ET
        def summarize(xml):
            cases=ET.fromstring(xml).findall('testcase')
            result=dict(tests=len(cases),passed=0,failures=0,errors=0,skipped=0,seconds=0.0)
            for case in cases:
                status='errors' if case.find('error') is not None else 'failures' if case.find('failure') is not None else 'skipped' if case.find('skipped') is not None else 'passed'
                result[status]+=1
                result['seconds']+=int(float(case.get('time','0')))
            return result
        ''',
        '''
        import math
        import xml.etree.ElementTree as ET
        def summarize(xml):
            local=lambda tag: tag.rsplit('}',1)[-1]
            result=dict(tests=0,passed=0,failures=0,errors=0,skipped=0,seconds=0.0)
            for case in ET.fromstring(xml).iter():
                if local(case.tag)!='testcase': continue
                result['tests']+=1
                children={local(c.tag) for c in case}
                status=next((s for name,s in [('error','errors'),('failure','failures'),('skipped','skipped')] if name in children),'passed')
                result[status]+=1
                value=float(case.get('time','0'))
                if not math.isfinite(value) or value<0: raise ValueError('invalid duration')
                result['seconds']+=value
            return result
        ''',
        '''
        import pytest
        import subject
        @pytest.mark.parametrize('n',range(120))
        def test_simple_suite(n):
            assert subject.summarize(f'<testsuite><testcase time="{n}"/></testsuite>')==dict(tests=1,passed=1,failures=0,errors=0,skipped=0,seconds=float(n))
        def test_regression():
            xml='<testsuites xmlns="urn:pilot"><testsuite tests="999"><testcase time="0.25"><failure/></testcase></testsuite></testsuites>'
            assert subject.summarize(xml)==dict(tests=1,passed=0,failures=1,errors=0,skipped=0,seconds=0.25)
        ''',
        '''
        import math
        xml='<root xmlns="urn:results"><testsuite tests="999"><testcase time="0.125"><failure/><error/></testcase><testcase time="2"><skipped/></testcase><testsuite><testcase/><testcase time="0.25"><failure/><failure/></testcase></testsuite></testsuite></root>'
        assert subject.summarize(xml)==dict(tests=4,passed=1,failures=1,errors=1,skipped=1,seconds=2.375)
        assert subject.summarize('<testsuite/>')==dict(tests=0,passed=0,failures=0,errors=0,skipped=0,seconds=0.0)
        for value in ('-1','nan','inf','invalid'):
            try: subject.summarize(f'<testsuite><testcase time="{value}"/></testsuite>')
            except ValueError: pass
            else: raise AssertionError('bad durations must fail')
        ''')

    add("pilot-shell-quoting","short-output-control",
        "quote_argv(argv) returns a POSIX shell command string whose shlex.split roundtrip equals the list of strings argv. "
        "Support empty arguments, whitespace, Unicode, apostrophes, and literal metacharacters. Empty argv produces an empty string. Do not execute a shell.",
        "def quote_argv(argv): return ' '.join(argv)",
        "import shlex\ndef quote_argv(argv): return shlex.join(argv)",
        '''
        import shlex,pytest
        import subject
        @pytest.mark.parametrize('argv',[[],['python'],['a','b'],['one','two','three']])
        def test_simple(argv):
            assert shlex.split(subject.quote_argv(argv))==argv
        def test_regression():
            argv=['','a b','東京','x;y']
            assert shlex.split(subject.quote_argv(argv))==argv
        ''',
        '''
        import shlex,random
        rng=random.Random(701)
        cases=[[],[''],['a b',"c'd",'$(printf x)','*','東京','line\\nbreak'],['semi;colon','a"b','back\\\\slash']]
        alphabet=' abCD012'+chr(9)+chr(10)+chr(92)+chr(34)+chr(39)+';$*東京'
        cases += [[''.join(rng.choice(alphabet) for _ in range(rng.randrange(16))) for _ in range(rng.randrange(6))] for i in range(80)]
        for argv in cases:
            assert isinstance(subject.quote_argv(argv),str)
            assert shlex.split(subject.quote_argv(argv))==argv
        assert subject.quote_argv([])==''
        ''',short=True)
    return result
