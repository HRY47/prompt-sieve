"""Disposable repositories, paired schedules, fixture replay and opt-in agents."""
from __future__ import annotations

import contextlib
import importlib.metadata
import json
import os
import platform
import random
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from dataclasses import asdict
from pathlib import Path

from ..integrations.install import install, skill_text
from .corpus import corpus_hash, fingerprint, task_suite
from .observe import Counter, Meter, digest, observation
from .probe import hook
from .usage import events, estimate_cost, parse_usage, validate_prices

INTEGRATIONS = ("claude-hook", "codex-wrapper", "codex-skill")
SOURCE = Path(__file__).resolve().parents[2]
WRAPPER_INSTRUCTION = "\nUse prompt-sieve run -- COMMAND for noisy tests, builds and installs. Read source and short outputs normally."
SKILL_INSTRUCTION = "\nUse the $prompt-sieve skill for this task."
COMMON_INSTRUCTION = "\nUse bench-tool -- python workload.py for the initial diagnostic. Do not change workload.py. Do not install packages or use the network."


def implementation_hash():
    return fingerprint({str(p.relative_to(SOURCE)): digest(p.read_text(encoding="utf-8"))
                        for p in sorted((SOURCE/"promptsieve").rglob("*"))
                        if p.suffix in (".py", ".md")})


def make_plan(mode="fixture", integrations=INTEGRATIONS, repeats=1, seed=47,
              model=None, counter="heuristic", task_ids=None, retries=0, timeout=180,
              reasoning_effort="medium", max_turns=12, billing="subscription", suite="fixture-v1"):
    if mode not in ("fixture", "agent") or repeats < 1 or retries < 0 or timeout <= 0:
        raise ValueError("invalid run settings")
    if not integrations or any(i not in INTEGRATIONS for i in integrations):
        raise ValueError("unknown integration")
    if mode == "agent" and (not model or len(integrations) != 1):
        raise ValueError("agent plans require an explicit model and exactly one integration")
    corpus = task_suite(suite)
    selected = [t for t in corpus if task_ids is None or t.id in task_ids]
    if not selected or (task_ids and set(task_ids)-{t.id for t in selected}):
        raise ValueError("unknown or empty task selection")
    schedule = []
    rng = random.Random(seed)
    for integration in integrations:
        for repeat in range(repeats):
            order = list(selected)
            rng.shuffle(order)
            for task in order:
                arms = ["baseline", "optimized"]
                rng.shuffle(arms)
                schedule.append(dict(task=task.id, integration=integration, repeat=repeat, arms=arms))
    plan = dict(schema_version=1, mode=mode, suite=suite, corpus_sha256=corpus_hash(suite),
        implementation_sha256=implementation_hash(), tasks=[asdict(t) for t in selected],
        integrations=list(integrations), repeats=repeats, seed=seed, model=model,
        counter=counter, retries=retries, timeout=timeout, reasoning_effort=reasoning_effort,
        max_turns=max_turns, billing=billing, schedule=schedule,
        task_provenance=("five new coding tasks with actual pytest diagnostics; pilot v1" if suite=="pilot-v1"
                         else "new synthetic holdout v1; not a field dataset or safeguard tuning set"),
        instruction_policy=dict(common=COMMON_INSTRUCTION, wrapper=WRAPPER_INSTRUCTION,
                                skill=SKILL_INSTRUCTION, skill_sha256=digest(skill_text())),
        generation=dict(fresh_sessions=True, temperature=None, seed=None,
                        note="CLI does not expose common deterministic sampling controls; repeat sessions"))
    if suite in ("pilot-v1", "activation-v2"):
        plan["rendered_prompts"]={i:{t.id:{arm:prompt_for(t,i,arm) for arm in ("baseline","optimized")}
                                    for t in selected} for i in integrations}
        plan["approval_scope"]=dict(max_sessions=len(schedule)*2,automatic_retries=retries,
            expected_codex_version="codex-cli 0.169.0",
            sandbox_extra_write_access="only the per-attempt transport directory for telemetry and raw outputs",
            per_session_timeout_seconds=timeout,authentication="existing ChatGPT subscription",
            api_key_fallback=False,purchases_authorized=False,possible_existing_credit_draw=True,
            maximum_usd=None,maximum_usd_reason="Codex CLI has no hard USD cap; allowance/credit balance unavailable",
            isolation="disposable Git clones and separate ephemeral CLI configuration per attempt",
            stop_if_provider_usage_or_compression_unverified=True)
    plan["plan_sha256"] = fingerprint(plan)
    return plan


def validate_plan(plan):
    check = dict(plan)
    expected = check.pop("plan_sha256", None)
    if fingerprint(check) != expected:
        raise ValueError("plan hash mismatch; regenerate the plan")
    suite = plan.get("suite","fixture-v1")
    if plan["corpus_sha256"] != corpus_hash(suite) or plan["implementation_sha256"] != implementation_hash():
        raise ValueError("corpus or implementation changed since plan creation")
    known = {t.id: asdict(t) for t in task_suite(suite)}
    if any(known.get(t["id"]) != t for t in plan["tasks"]):
        raise ValueError("task definitions differ from frozen corpus")


def git(argv, cwd):
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
        GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000", GIT_COMMITTER_DATE="2026-01-01T00:00:00+0000")
    p = subprocess.run(["git", "-c", "core.hooksPath="+os.devnull, *argv], cwd=cwd,
                       capture_output=True, env=env, timeout=30)
    if p.returncode:
        raise RuntimeError("benchmark git operation failed (diagnostics withheld)")
    return p.stdout.decode().strip()


def remove_tree(path):
    """Remove a disposable repository, including Windows read-only Git objects."""
    def retry_readonly_file(function, name, exc_info):
        error = exc_info[1]
        if not isinstance(error, PermissionError) or function not in (os.unlink, os.remove):
            raise error
        mode = os.lstat(name).st_mode
        if not stat.S_ISREG(mode) or mode & stat.S_IWUSR:
            # Do not follow links, change directories, or hide access/locking
            # failures on files that are already writable.
            raise error
        os.chmod(name, mode | stat.S_IWUSR)
        function(name)

    # onerror also supports Python 3.10/3.11, unlike the newer onexc argument.
    shutil.rmtree(path, onerror=retry_readonly_file)


def seed_repository(task, path):
    path.mkdir()
    for name, text in task.files().items():
        target = path/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(text, encoding="utf-8")
    for name in getattr(task,"executable_files",lambda:())():
        (path/name).chmod(0o755)
    git(["init", "-q", "--template=", "--initial-branch=benchmark"], path)
    git(["add", "--all"], path)
    git(["-c", "user.name=Benchmark", "-c", "user.email=benchmark@example.invalid",
         "-c", "commit.gpgsign=false", "commit", "-qm", "Frozen synthetic workload"], path)
    return git(["rev-parse", "HEAD"], path)


def execute(argv, cwd, env, timeout, stdin=None):
    """Kill the whole local process group on timeout; never leave an agent running."""
    with subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=os.name != "nt",
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0) as process:
        try:
            out, err = process.communicate(stdin, timeout=timeout)
            return process.returncode, out, err, False
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
            else:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
            out, err = process.communicate()
            return process.returncode, out, err, True


def verify(task, repo, private_dir, env, timeout, evidence_path=None):
    # Agent edits to workload.py cannot change the independent checker.
    try:
        immutable_ok = all((repo/name).is_file() and not (repo/name).is_symlink()
            and (repo/name).read_text(encoding="utf-8") == text
            for name,text in task.files().items() if name != "subject.py")
    except (OSError,UnicodeError):
        immutable_ok = False
    target = repo/("answer.json" if task.category == "compiler-diagnosis" else "subject.py")
    if not immutable_ok or not target.is_file() or target.is_symlink():
        return dict(passed=False, immutable_files_ok=immutable_ok, exit_code=None)
    checker = private_dir/"check.py"
    # Compile current source bytes directly: timestamp/size-based .pyc reuse
    # can otherwise grade a quick same-length repair against stale code.
    initialization=("import sys, types\nfrom pathlib import Path\n"
        "sys.dont_write_bytecode=True\nsys.path.insert(0,sys.argv[1])\n"
        "source=Path(sys.argv[1])/'subject.py'\n"
        "module=types.ModuleType('subject')\nmodule.__file__=str(source)\n"
        "sys.modules['subject']=module\n"
        "exec(compile(source.read_bytes(),str(source),'exec'),module.__dict__)\n")
    checker.write_text(initialization+task.checker(), encoding="utf-8")
    code,out,err,timed = execute([sys.executable,"-I",str(checker),str(repo)], repo, env, timeout)
    private_passed=code==0 and not timed
    public_passed=None
    if private_passed and task.style=="pilot-pytest":
        # Re-run a trusted copy outside the agent repository. Repository pytest
        # config/conftest files and agent-reported test outcomes cannot grade it.
        public_tests=private_dir/"test_public_independent.py"
        public_tests.write_text(task.public_check,encoding="utf-8")
        public_runner=private_dir/"public_runner.py"
        arguments=[str(public_tests),"-q","-p","no:cacheprovider","--confcutdir",str(private_dir),
                   "--rootdir",str(private_dir),"-c",os.devnull]
        public_runner.write_text("import pytest\n"+initialization+
            "raise SystemExit(pytest.main("+repr(arguments)+"))\n",encoding="utf-8")
        public_code,public_out,public_err,public_timed=execute(
            [sys.executable,"-I",str(public_runner),str(repo)],repo,env,timeout)
        public_passed=public_code==0 and not public_timed
        out+=b"\n--- independent public suite ---\n"+public_out
        err+=public_err
        timed=timed or public_timed
        if not public_passed:
            code=public_code
    if evidence_path is not None:
        private_write(evidence_path/"verification.log",out+err)
    return dict(passed=private_passed and public_passed is not False,private_passed=private_passed,
                public_passed=public_passed,immutable_files_ok=True, exit_code=code,
                timed_out=timed, diagnostic_sha256=digest((out+err).decode("utf-8","replace")))


def prompt_for(task, integration, arm):
    prompt = task.instruction+getattr(task,"common_instruction",lambda:COMMON_INSTRUCTION)()
    if arm == "optimized":
        if integration == "codex-wrapper":
            prompt += getattr(task,"wrapper_instruction",lambda:WRAPPER_INSTRUCTION)()
        elif integration == "codex-skill":
            prompt += SKILL_INSTRUCTION
    return prompt


def setup_transport(repo, private_dir, integration, arm, env):
    transport=private_dir/"transport"
    transport.mkdir(mode=0o700)
    shim = private_dir/"bin"
    shim.mkdir()
    # Both arms receive the same diagnostic recorder; only treatment changes
    # compression. The normal explicit wrapper and installed skill remain used.
    for name, kind in (("bench-tool", "passthrough"),
                       ("prompt-sieve", "wrapper")):
        text = (f"#!{sys.executable}\nimport sys\nfrom promptsieve.benchmark.probe import main\n"
                + ("if sys.argv[1:2] != ['run']:\n from promptsieve.cli import main as cli_main\n raise SystemExit(cli_main())\ndel sys.argv[1]\n" if name == "prompt-sieve" else "")
                + f"sys.argv.insert(1,{kind!r})\nraise SystemExit(main())\n")
        if name == "bench-tool" and env.get("PROMPTSIEVE_BENCH_PROTOCOL") == "activation-v2":
            text = (f"#!{sys.executable}\nfrom promptsieve.benchmark.delivery import main\n"
                    "raise SystemExit(main())\n")
        path = shim/name
        path.write_text(text,encoding="utf-8")
        path.chmod(0o700)
    env.update(PATH=str(shim)+os.pathsep+str(Path(sys.executable).parent)+os.pathsep+env.get("PATH",""),
               PROMPTSIEVE_BENCH_TRACE=str(transport/"trace.jsonl"),
               PROMPTSIEVE_BENCH_INTEGRATION=integration,
               PROMPTSIEVE_LOG_DIR=str(transport/"raw"), PROMPTSIEVE_BENCH_ARM=arm,
               PROMPTSIEVE_BENCH_PYTHON=sys.executable,
               PROMPTSIEVE_HOOK="off" if arm == "baseline" else "on")
    if integration == "codex-skill" and arm == "optimized":
        install("codex", "project", cwd=repo)
    if integration == "claude-hook":
        settings = {"hooks":{"PostToolUse":[{"matcher":"Bash","hooks":[{"type":"command",
            "command":shlex.join([sys.executable,"-m","promptsieve.benchmark.probe","hook"]),"timeout":30}]}]}}
        path = private_dir/"claude-settings.json"
        path.write_text(json.dumps(settings),encoding="utf-8")
        return path
    return None


def agent_command(plan, repo, settings):
    if plan["integrations"][0] == "claude-hook":
        return ["claude","-p","--verbose","--output-format","stream-json","--model",plan["model"],
            "--max-turns",str(plan["max_turns"]),"--no-session-persistence",
            "--setting-sources","project","--settings",str(settings),
            "--strict-mcp-config","--mcp-config",'{"mcpServers":{}}',
            "--allowedTools","Read,Edit,Write,Bash"]
    command = ["codex","exec","--json","--ephemeral","--ignore-user-config","--ignore-rules",
            "--sandbox","workspace-write","--model",plan["model"],
            "--add-dir",str(repo.parent/"transport"),
            "-c",'model_reasoning_effort='+json.dumps(plan["reasoning_effort"]),"-"]
    if plan.get("suite") in ("pilot-v1", "activation-v2"):
        command[-1:-1] = ["-c",'forced_login_method="chatgpt"',"-c",'model_provider="openai"',
            "-c","features.multi_agent=false","-c","features.memories=false",
            "-c","sandbox_workspace_write.exclude_slash_tmp=true",
            "-c","sandbox_workspace_write.exclude_tmpdir_env_var=true",
            "-c",'web_search="disabled"',"-c",'model_reasoning_summary="none"']
    if plan.get("suite") == "activation-v2":
        command[-1:-1] = ["-c", "features.hooks=false"]
    return command


def private_write(path, content):
    """Local-only evidence; never place this directory in tracked benchmark data."""
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(content if isinstance(content,bytes) else content.encode())


def isolate_pilot_auth(env, private_dir):
    """Use an ephemeral CLI configuration. Called only after live approval.

    The private auth copy is outside the repository/evidence directory, is mode
    600, is never exported, and is removed with the attempt. No login is started.
    """
    source=Path(os.environ.get("CODEX_HOME",str(Path.home()/".codex")))/"auth.json"
    config_root=private_dir/"agent-config"
    config_root.mkdir(mode=0o700)
    private_write(config_root/"auth.json",source.read_bytes())
    env["CODEX_HOME"]=str(config_root)
    for name in ("OPENAI_API_KEY","CODEX_API_KEY","OPENAI_BASE_URL","OPENAI_API_BASE"):
        env.pop(name,None)


def visible_outputs(stream, provider):
    commands = {}
    outputs = []
    for event in stream:
        if provider == "codex":
            item = event.get("item") or {}
            if event.get("type") == "item.completed" and item.get("type") == "command_execution":
                outputs.append((item.get("aggregated_output",""), item.get("command",""),item.get("id")))
        else:
            content = (event.get("message") or {}).get("content", [])
            if not isinstance(content,list):
                continue
            for block in content:
                if block.get("type") == "tool_use" and block.get("name") == "Bash":
                    commands[block["id"]] = (block.get("input") or {}).get("command", "")
                if block.get("type") == "tool_result" and block.get("tool_use_id") in commands:
                    value = block.get("content", "")
                    if isinstance(value,list):
                        value = "\n".join(b.get("text","") for b in value if b.get("type") == "text")
                    if isinstance(value,str):
                        outputs.append((value,commands[block["tool_use_id"]],block["tool_use_id"]))
    return outputs


def reconcile(trace, outputs, counter, provider):
    matched = set()
    for output in outputs:
        text,command = output[:2]
        tool_id = output[2] if len(output)>2 else None
        footer_hashes = {digest(line) for line in text.splitlines()
                         if line.startswith("[PromptSieve shortened this output;")}
        matches = [i for i,r in enumerate(trace) if i not in matched and (
            (tool_id is not None and r.get("tool_use_id") == tool_id) or
            r["visible_trimmed_sha256"] == digest(text.strip()) or
            r.get("raw_trimmed_sha256") == digest(text.strip()) or
            r.get("footer_sha256") in footer_hashes)]
        if matches:
            i = matches[0]
            matched.add(i)
            visible = trace[i]["visible_trimmed_sha256"] == digest(text.strip()) or trace[i].get("footer_sha256") in footer_hashes
            trace[i]["emitted_changed"] = trace[i]["changed"]
            trace[i]["emitted_visible_text_tokens"] = trace[i]["visible_text_tokens"]
            if not visible:
                trace[i].update(visible_text_tokens=counter.count(text),changed=False,
                    visible_serialized_tokens=None,reason="host_rewrite_unverified")
            trace[i]["evidence"] = "model_visible_transcript"
            trace[i]["emission_verified"] = visible
        else:
            trace.append(observation(text,text,counter,command,hook=provider=="claude",
                integration="unwrapped",evidence="model_visible_transcript", emitted=True,
                overhead_seconds=0, raw_serialized_tokens=None,visible_serialized_tokens=None))
            matched.add(len(trace)-1)
    return trace


def fixture(task, repo, private_dir, integration, arm, env, counter, timeout, evidence_path=None):
    argv = [sys.executable,"workload.py"]
    trace = []
    if integration == "claude-hook":
        code,stdout,stderr,timed = execute(argv,repo,env,timeout)
        before = dict(stdout=stdout.decode("utf-8","replace"),stderr=stderr.decode("utf-8","replace"),
                      interrupted=False,isImage=False)
        payload = dict(hook_event_name="PostToolUse",tool_name="Bash",
            tool_input={"command":"python workload.py"},tool_response=before)
        response,row = hook(payload,env,counter)
        visible = (json.loads(response)["hookSpecificOutput"]["updatedToolOutput"] if response else before)
        text = visible["stdout"]+visible["stderr"]
        row["evidence"] = "fixture_hook_contract_only"
        trace.append(row)
    else:
        kind = "wrapper" if arm == "optimized" else "passthrough"
        code,stdout,stderr,timed = execute([sys.executable,"-m","promptsieve.benchmark.probe",kind,"--",*argv],repo,env,timeout)
        text = stdout.decode("utf-8","replace")
        path = Path(env["PROMPTSIEVE_BENCH_TRACE"])
        trace = [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
        for row in trace:
            row["evidence"] = "fixture_wrapper_stdout_only"
    if evidence_path is not None:
        private_write(evidence_path/"initial-tool-stdout.log",stdout)
        private_write(evidence_path/"initial-tool-stderr.log",stderr)
    # The deterministic oracle applies a reference repair. This checks fixture
    # plumbing and scoring, never model understanding or agent task accuracy.
    failures = {"syntax-bracket":"SyntaxError", "json-bool":"JSONDecodeError"}
    needed = getattr(task,"preservation_markers",lambda:task.diagnostic.splitlines() if task.diagnostic else [failures.get(task.id,"AssertionError")])()
    # Older pytest versions use native Windows separators in failed node IDs.
    # Compare that marker spelling without rewriting any recorded tool output.
    preserved = bool(trace) and all(s in text or (s.startswith("FAILED ") and s in text.replace("\\", "/")) for s in needed)
    unchanged = not task.expected_unchanged or all(not r["changed"] for r in trace)
    if preserved and unchanged and not timed:
        target = "answer.json" if task.category == "compiler-diagnosis" else "subject.py"
        (repo/target).write_text(task.solution,encoding="utf-8")
    return dict(exit_code=code, timed_out=timed, trace=trace, usage=None,
                preservation_passed=preserved, unchanged_passed=unchanged,
                integration_activation="fixture contract only; host/skill activation untested",
                error=None if trace else "probe produced no observations")


def live(plan, task, repo, private_dir, integration, arm, env, counter, settings, evidence_path=None):
    provider = "claude" if integration == "claude-hook" else "codex"
    argv = agent_command(plan,repo,settings)
    code,out,err,timed = execute(argv,repo,env,plan["timeout"],prompt_for(task,integration,arm).encode())
    error = None
    try:
        stream = events(out.decode("utf-8","replace"))
        usage = parse_usage(stream,provider)
    except (ValueError,TypeError,KeyError):
        stream, usage, error = [], None, "malformed or unsupported agent event stream"
    if evidence_path is not None:
        # Preserve tool outcomes and terminal status, excluding reasoning items
        # and authentication material. This evidence remains ignored/private.
        selected=[e for e in stream if e.get("type") in ("turn.completed","turn.failed","error","result")
            or (e.get("type")=="item.completed" and (e.get("item") or {}).get("type") in
                ("command_execution","file_change","agent_message"))]
        private_write(evidence_path/"agent-events.json",json.dumps(selected,indent=2))
        private_write(evidence_path/"agent-stderr.log",err)
    path = Path(env["PROMPTSIEVE_BENCH_TRACE"])
    trace = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    activation = None
    if plan.get("suite") == "activation-v2":
        from .activation import audit
        activation = audit(trace, arm, visible_outputs(stream, provider))
    trace = reconcile(trace,visible_outputs(stream,provider),counter,provider)
    verified = sum(r["changed"] and r["evidence"] == "model_visible_transcript" for r in trace)
    return dict(exit_code=code,timed_out=timed,trace=trace,usage=usage,error=error,
        activation_audit=activation, preservation_passed=None,unchanged_passed=None,
        integration_activation="model-visible compression verified" if verified else "unverified/no observed compression",
        stderr_sha256=digest(err.decode("utf-8","replace")))


def preflight_agent(plan, isolated_host_confirmed):
    if not isolated_host_confirmed:
        raise ValueError("agent runs require --isolated-host-confirmed: use a disposable host/container with isolated agent settings/auth")
    if os.name == "nt":
        raise ValueError("live transport shims currently require POSIX; use WSL or a disposable Linux host")
    executable = "claude" if plan["integrations"] == ["claude-hook"] else "codex"
    if not shutil.which(executable):
        raise ValueError(executable+" CLI unavailable")
    if plan.get("suite") in ("pilot-v1", "activation-v2"):
        status=subprocess.run(["codex","login","status"],capture_output=True,text=True,timeout=15)
        if status.returncode or "Logged in using ChatGPT" not in status.stdout+status.stderr:
            raise ValueError("pilot requires existing ChatGPT login; API authentication/fallback is not authorized")
    # A user-installed skill would contaminate baseline. Other personal/global
    # configuration must be removed by the disposable host preparation.
    for folder in (Path.home()/".agents/skills/prompt-sieve", Path.home()/".claude/skills/prompt-sieve"):
        if folder.exists():
            raise ValueError("remove user-scope PromptSieve from the isolated benchmark host before comparing")
    version=subprocess.run([executable,"--version"],capture_output=True,timeout=15).stdout.decode().strip()
    if plan.get("suite") in ("pilot-v1", "activation-v2") and version!=plan["approval_scope"]["expected_codex_version"]:
        raise ValueError("Codex CLI version differs from the reviewed pilot; prepare and approve a new plan")
    if plan.get("suite") in ("pilot-v1", "activation-v2"):
        from .sandbox_probe import run_sandbox_check
        if plan.get("suite") == "activation-v2":
            from .activation import local_account_and_model_check
            local_account_and_model_check()
        if not run_sandbox_check('activation-v2' if plan.get('suite')=='activation-v2' else None)['passed']:
            raise ValueError("local Codex sandbox/transport check failed before any model call; launch outside an enclosing Codex sandbox")
    return version


def pilot_stop_reason(pair_records, expected_unchanged):
    if any(not (r.get("usage") or {}).get("reported") or
           any((r.get("usage") or {}).get(k) is None for k in ("input_tokens","output_tokens")) for r in pair_records):
        return "stopped after pair: actual provider input/output usage unavailable"
    optimized=next(r for r in pair_records if r["arm"]=="optimized")
    if not expected_unchanged and not any(t["changed"] and t["evidence"]=="model_visible_transcript" for t in optimized["trace"]):
        return "stopped after pair: optimized model-visible compression unverified"
    return None


def run_plan(plan, output, approve_agent_runs=False, isolated_host_confirmed=False, prices=None, progress=print, evidence_dir=None):
    validate_plan(plan)
    validate_prices(prices)
    version = None
    if plan["mode"] == "agent":
        if not approve_agent_runs:
            raise ValueError("agent execution requires explicit --approve-agent-runs; fixture mode is free/offline")
        version = preflight_agent(plan,isolated_host_confirmed)
        if plan.get("suite")=="pilot-v1" and (len(plan["schedule"])*2!=10 or plan["retries"]!=0
                or plan["integrations"]!=["codex-wrapper"] or plan["billing"]!="subscription"):
            raise ValueError("pilot approval scope is ten Codex-wrapper subscription sessions with zero retries")
    if plan.get("suite") == "activation-v2":
        if (len(plan["schedule"]) != 1 or plan["repeats"] != 1 or plan["retries"] != 0
                or plan["model"] != "gpt-6.1-terra" or plan["reasoning_effort"] != "medium"
                or plan["timeout"] != 180 or plan["integrations"] != ["codex-wrapper"]
                or plan["billing"] != "subscription"):
            raise ValueError("activation-v2 requires exactly two Codex subscription sessions at the reviewed settings")
    counter = Counter(plan["counter"])
    output = Path(output).resolve()
    output.mkdir(parents=True,exist_ok=False)
    output.chmod(0o700)
    evidence_root=Path(evidence_dir).resolve() if evidence_dir else None
    if evidence_root is not None:
        if "benchmark-results" not in evidence_root.parts:
            raise ValueError("private evidence must live under ignored benchmark-results/")
        evidence_root.mkdir(parents=True,exist_ok=False)
        evidence_root.chmod(0o700)
    (output/"plan.json").write_text(json.dumps(plan,indent=2)+"\n",encoding="utf-8")
    packages = {}
    for name in ("prompt-sieve","tiktoken","tokenizers","psutil"):
        with contextlib.suppress(importlib.metadata.PackageNotFoundError):
            packages[name] = importlib.metadata.version(name)
    result = dict(schema_version=1,mode=plan["mode"],plan_sha256=plan["plan_sha256"],
        corpus_sha256=plan["corpus_sha256"], implementation_sha256=plan["implementation_sha256"],suite=plan.get("suite","fixture-v1"),
        started_utc=datetime.now(timezone.utc).isoformat(),
        environment=dict(python=platform.python_version(),platform=platform.platform(),
            packages=packages,agent_version=version,cpu_count=os.cpu_count()),
        counter=counter.provenance, pricing=prices,pricing_sha256=fingerprint(prices) if prices else None,
        model=plan["model"],billing=plan["billing"],
        seed=plan["seed"],repeats=plan["repeats"],records=[],
        limitations=[("New coding tasks with real pytest diagnostics; five-task pilot is not a representative field sample."
                      if plan.get("suite") in ("pilot-v1", "activation-v2") else "Synthetic tasks with generated noise; not a field workload sample."),
            "Fixture repairs use an oracle; their pass rate is not coding-agent accuracy.",
            "Text token counts and single-exposure request proxies are not provider usage.",
            "Instructions, loaded skill text, metadata and footers are counted locally; host framing, repeated context and hidden prompts remain unknown.",
            "RSS samples sum processes, can double-count shared pages and miss short-lived children; GPU memory is unavailable.",
            "List-price costs are estimates, including on subscriptions; no actual billing savings are claimed.",
            "Agent environment isolation is attested by the operator; CLI sandboxes do not isolate global credentials/settings."])
    by_id = {t.id:t for t in task_suite(plan.get("suite","fixture-v1"))}
    with tempfile.TemporaryDirectory(prefix="promptsieve-benchmark-") as temp:
        root = Path(temp)
        for pair_index,pair in enumerate(plan["schedule"]):
            pair_start=len(result["records"])
            task = by_id[pair["task"]]
            pair_root = root/f"pair-{pair_index}"
            pair_root.mkdir()
            revision = seed_repository(task,pair_root/"seed")
            for arm in pair["arms"]:
                for attempt in range(plan["retries"]+1):
                    private = pair_root/f"{arm}-{attempt}"
                    private.mkdir()
                    repo = private/"repo"
                    git(["clone","-q","--no-hardlinks",str(pair_root/"seed"),str(repo)],pair_root)
                    initial = git(["rev-parse","HEAD"],repo)
                    env = dict(os.environ,PYTHONPATH=str(SOURCE),PYTHONDONTWRITEBYTECODE="1",
                        PYTHONHASHSEED="0",TZ="UTC",LC_ALL="C.UTF-8",
                        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                        PROMPTSIEVE_BENCH_COUNTER=plan["counter"])
                    if plan.get("suite") == "activation-v2":
                        env["PROMPTSIEVE_BENCH_PROTOCOL"] = "activation-v2"
                    settings = setup_transport(repo,private,pair["integration"],arm,env)
                    evidence_path=None
                    if evidence_root is not None:
                        evidence_path=evidence_root/f"pair-{pair_index}-{arm}-{attempt}"
                        evidence_path.mkdir(mode=0o700)
                    if plan["mode"]=="agent" and plan.get("suite") in ("pilot-v1", "activation-v2"):
                        isolate_pilot_auth(env,private)
                    with Meter() as meter:
                        try:
                            if plan["mode"] == "fixture":
                                run = fixture(task,repo,private,pair["integration"],arm,env,counter,plan["timeout"],evidence_path)
                            else:
                                run = live(plan,task,repo,private,pair["integration"],arm,env,counter,settings,evidence_path)
                        except (OSError,ValueError,subprocess.SubprocessError) as exc:
                            run = dict(trace=[],usage=None,error=type(exc).__name__,exit_code=None,timed_out=False)
                    with Meter() as checking:
                        check = verify(task,repo,private,env,min(plan["timeout"],30),evidence_path)
                    if evidence_path is not None:
                        raw_root=Path(env["PROMPTSIEVE_LOG_DIR"])
                        for number,log in enumerate(sorted(raw_root.rglob('*.log')) if raw_root.exists() else []):
                            if log.is_file() and not log.is_symlink():
                                private_write(evidence_path/f"original-tool-output-{number}.log",log.read_bytes())
                        private_write(evidence_path/"repository.diff",git(["diff","--no-ext-diff","HEAD","--"],repo))
                        subject=repo/"subject.py"
                        if subject.is_file() and not subject.is_symlink():
                            private_write(evidence_path/"subject.py",subject.read_bytes())
                    usage = run.get("usage")
                    reported_failure = usage and usage.get("failed")
                    success = check["passed"] and not run["timed_out"] and not run.get("error") and not reported_failure
                    if plan["mode"] == "agent":
                        success = success and run["exit_code"] == 0
                    if plan.get("suite") == "activation-v2":
                        success = success and (run.get("activation_audit") or {}).get("passed", False)
                    price = (prices or {}).get("models",{}).get(plan["model"])
                    if usage and usage.get("models") and set(usage["models"]) != {plan["model"]}:
                        price = None  # auxiliary models require separate pricing; never price as the main model
                    cost = estimate_cost(usage or {},price)
                    prompt = prompt_for(task,pair["integration"],arm)
                    skill_tokens = counter.count(skill_text()) if arm=="optimized" and pair["integration"]=="codex-skill" else 0
                    serialized = [r.get("visible_serialized_tokens") for r in run["trace"]]
                    evidence_complete = plan["mode"] == "fixture" or all(r["evidence"]=="model_visible_transcript" for r in run["trace"])
                    proxy = counter.count(prompt)+skill_tokens+sum(serialized) if serialized and evidence_complete and all(v is not None for v in serialized) else None
                    record = dict(task=task.id,category=task.category,integration=pair["integration"],
                        repeat=pair["repeat"],arm=arm,attempt=attempt,initial_revision=initial,
                        seed_revision=revision,initial_files_sha256=fingerprint(task.files()),
                        prompt_sha256=digest(prompt),prompt_text_tokens=counter.count(prompt),
                        skill_text_tokens=skill_tokens,expected_unchanged=task.expected_unchanged,
                        success=bool(success),success_kind="fixture_oracle" if plan["mode"]=="fixture" else "independent_checks",
                        check=check,metrics=meter.metrics,verification_metrics=checking.metrics,
                        single_exposure_request_proxy_tokens=proxy,estimated_api_cost=cost,**run)
                    result["records"].append(record)
                    (output/"results.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
                    progress(f"{pair_index+1}/{len(plan['schedule'])} {task.id} {pair['integration']} {arm} attempt={attempt} success={bool(success)}")
                    if plan.get("suite") == "activation-v2":
                        from .activation import stop_reason
                        reason = stop_reason(record)
                        if reason:
                            result["stop_reason"] = reason
                            (output/"results.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
                            return result
                    if success:
                        break
            remove_tree(pair_root)
            if plan["mode"]=="agent" and plan.get("suite") in ("pilot-v1", "activation-v2"):
                reason=pilot_stop_reason(result["records"][pair_start:],task.expected_unchanged)
                if reason:
                    result["stop_reason"]=reason
                    (output/"results.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
                    progress(reason)
                    return result
    return result
