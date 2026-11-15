"""Offline activation checks. No test invokes codex exec or a model."""
import copy
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Codex activation launchers require POSIX/WSL")

from promptsieve.benchmark import activation as a
from promptsieve.benchmark.delivery import PROTOCOL, deliver
from promptsieve.benchmark.harness import SOURCE, run_plan, validate_plan
from promptsieve.benchmark.observe import Counter
from promptsieve.integrations.codex_hook import install_hook, rewrite
from promptsieve.integrations.install import install
from promptsieve.integrations.run import run_command

ROOT = Path(__file__).resolve().parents[1]
LOG = (ROOT/"examples/pytest_run.log").read_bytes()


def payload(command, **args):
    return dict(hook_event_name="PreToolUse", tool_name="Bash",
                tool_input=dict(command=command, **args))


def environment(tmp_path, arm="optimized"):
    return dict(os.environ, PROMPTSIEVE_BENCH_PROTOCOL=PROTOCOL,
        PROMPTSIEVE_BENCH_ARM=arm, PROMPTSIEVE_LOG_DIR=str(tmp_path/"raw"))


@pytest.mark.parametrize("command", ["pytest -v", "python3 -m pytest -q", "cargo test", "cargo check --locked"])
def test_hook_rewrites_documented_command_field_without_discarding_arguments(command):
    response, reason = rewrite(payload(command, timeout_ms=1000, workdir="/tmp/a b"), launcher=["/a b/prompt-sieve"])
    assert reason == "rewritten"
    output = response["hookSpecificOutput"]
    assert output["permissionDecision"] == "allow"
    assert output["updatedInput"]["workdir"] == "/tmp/a b"
    assert output["updatedInput"]["timeout_ms"] == 1000
    import shlex
    assert shlex.split(output["updatedInput"]["command"]) == ["/a b/prompt-sieve", "run", "--", "/bin/sh", "-c", command]


@pytest.mark.parametrize("command", ["cat subject.py", "git diff", "pytest | cat", "pytest; echo ok",
    "pytest > output.log", "pytest $OPTIONS", "pytest $(echo hi)", "pytest\necho ok", "pytest '",
    "prompt-sieve run -- pytest", "python workload.py", "", "npm test"])
def test_hook_skips_exact_reads_existing_wrappers_and_uncertain_shell(command):
    response, reason = rewrite(payload(command), launcher=["prompt-sieve"])
    assert response is None and reason != "rewritten"


def test_hook_opt_out_unsupported_background_missing_wrapper(monkeypatch):
    assert rewrite(payload("pytest"), env={"PROMPTSIEVE_HOOK":"off"})[1] == "disabled"
    assert rewrite(payload("pytest", run_in_background=True))[0] is None
    assert rewrite(payload("pytest", sandbox_permissions="require_escalated"))[0] is None
    assert rewrite(dict(hook_event_name="PostToolUse", tool_name="Bash"))[0] is None
    monkeypatch.setattr("shutil.which", lambda _: None)
    assert rewrite(payload("pytest"))[1] == "wrapper_unavailable"


def test_install_hook_merges_idempotently_and_removes_only_owned_handler(tmp_path):
    config = tmp_path/".codex/hooks.json"
    config.parent.mkdir()
    foreign = {"matcher":"Bash", "hooks":[{"type":"command", "command":"echo unrelated"}]}
    config.write_text(json.dumps({"hooks":{"PreToolUse":[foreign], "Stop":[]}}))
    before = config.read_bytes()
    install_hook(cwd=tmp_path, dry_run=True)
    assert config.read_bytes() == before
    install_hook(cwd=tmp_path)
    first = json.loads(config.read_text())
    install_hook(cwd=tmp_path)
    assert json.loads(config.read_text()) == first
    assert len(first["hooks"]["PreToolUse"]) == 2
    install_hook(cwd=tmp_path, uninstall=True)
    assert json.loads(config.read_text()) == {"hooks":{"PreToolUse":[foreign], "Stop":[]}}


def test_install_hook_rejects_symlinks_and_malformed_foreign_config(tmp_path):
    (tmp_path/".codex").mkdir()
    config = tmp_path/".codex/hooks.json"
    target = tmp_path/"foreign.json"
    target.write_text("{}")
    config.symlink_to(target)
    with pytest.raises(ValueError):
        install_hook(cwd=tmp_path)
    assert target.read_text() == "{}"
    config.unlink()
    config.write_text('{"hooks": {"PreToolUse": "invalid"}}')
    with pytest.raises(ValueError):
        install_hook(cwd=tmp_path)


def test_source_pinned_installed_hook_and_rewritten_command_execute_offline(tmp_path):
    # This emulates the documented host contract, not Codex hook discovery.
    install("codex", "project", cwd=tmp_path)
    install_hook(cwd=tmp_path)
    config = json.loads((tmp_path/".codex/hooks.json").read_text())
    handler = config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    diagnostic = tmp_path/"pytest"
    diagnostic.write_text(f'#!{sys.executable}\nimport sys\nsys.stdout.buffer.write({LOG!r})\nsys.exit(3)\n')
    diagnostic.chmod(0o700)
    env = environment(tmp_path)
    env["PATH"] = "/usr/bin:/bin"  # console command absent; source pin still works
    # A planted cwd module must not shadow the installed handler/package.
    (tmp_path/"promptsieve.py").write_text("raise RuntimeError('cwd import')")
    hook = subprocess.run(["/bin/sh","-c",handler], cwd=tmp_path, env=env,
        input=json.dumps(payload(str(diagnostic))), capture_output=True, text=True, timeout=20)
    assert hook.returncode == 0, hook.stderr
    command = json.loads(hook.stdout)["hookSpecificOutput"]["updatedInput"]["command"]
    p = subprocess.run(["/bin/sh","-c",command], cwd=tmp_path, env=env, capture_output=True, timeout=20)
    assert p.returncode == 3
    assert p.stdout != LOG and b"[PromptSieve shortened this output;" in p.stdout
    assert any(log.read_bytes() == LOG for log in (tmp_path/"raw").glob("*.log"))


def test_production_observer_reports_actual_output_exit_code_and_recovery(tmp_path):
    out, seen = io.BytesIO(), {}
    command = [sys.executable,"-c",f"import sys;sys.stdout.buffer.write({LOG!r});sys.stderr.write('fatal: sentinel\\n');sys.exit(7)"]
    assert run_command(command,out=out,env=environment(tmp_path),observer=seen.update) == 7
    assert seen["visible"] == out.getvalue()
    assert seen["original"].endswith(b"fatal: sentinel\n")
    assert b"fatal: sentinel" in out.getvalue()
    assert Path(seen["raw_path"]).read_bytes() == seen["original"]
    assert seen["disposition"] == "compressed" and seen["compression_seconds"] >= 0


@pytest.mark.parametrize("arm", ["baseline", "optimized"])
def test_short_binary_output_and_exit_code_survive_delivery(tmp_path,arm):
    original = b"ok\r\n\xff\x00"
    code, visible, row = deliver([sys.executable,"-c",f"import sys;sys.stdout.buffer.write({original!r});sys.exit(4)"],
        environment(tmp_path,arm), Counter())
    assert code == 4 and visible == original
    assert row["original_bytes_sha256"] == row["delivered_bytes_sha256"]
    assert not row["changed"] and not row["eligible"]


def test_missing_route_or_trace_storage_fails_closed_before_execution(tmp_path):
    with pytest.raises(ValueError):
        deliver(["never-execute"], {}, Counter())
    sentinel = tmp_path/"should-not-exist"
    env = environment(tmp_path)
    env.update(PYTHONPATH=str(SOURCE),PROMPTSIEVE_BENCH_TRACE=str(tmp_path/"missing/trace.jsonl"))
    p = subprocess.run([sys.executable,"-m","promptsieve.benchmark.delivery","--",sys.executable,
        "-c",f"open({str(sentinel)!r},'w').write('executed')"],env=env,capture_output=True)
    assert p.returncode == 74 and b"FAILED" in p.stderr and not sentinel.exists()


def test_storage_fallback_returns_original_but_cannot_pass_activation(tmp_path,monkeypatch):
    monkeypatch.setattr("promptsieve.integrations.run.save_raw", lambda *a,**k: None)
    code, output, row = deliver([sys.executable,"-c",f"import sys;sys.stdout.buffer.write({LOG!r});sys.exit(1)"],
                                environment(tmp_path),Counter())
    assert code == 1 and output == LOG and not row["changed"]
    assert row["disposition"] == "storage_fallback"
    audit = a.audit([row],"optimized",require_rerun=False)
    assert not audit["passed"] and "unrecoverable_or_fallback" in audit["failures"]


@pytest.fixture(scope="module")
def offline():
    return a.offline()


def test_same_prompt_same_revision_ordinary_command_routes_both_arms(offline):
    assert offline["passed"] and offline["model_sessions"] == 0 and offline["provider_usage"] is None
    assert offline["identical_initial_revisions"] and offline["identical_prompts"]
    base, opt = (offline["conditions"][arm] for arm in ("baseline","optimized"))
    assert all(not r["changed"] for r in base["trace"])
    assert all(r["changed"] and r["recovery_verified"] and r["diagnostics_preserved"] for r in opt["trace"])
    assert opt["trace"][0]["exit_code"] == 1 and opt["trace"][1]["exit_code"] == 0
    assert opt["activation"]["eligible_compressed_fraction"] == 1


def test_missing_bypassed_disabled_or_forged_transcript_is_rejected(offline):
    rows = copy.deepcopy(offline["conditions"]["optimized"]["trace"])
    assert not a.audit([],"optimized")["passed"]
    fake = copy.deepcopy(rows)
    fake[0].pop("protocol")
    assert "eligible_output_bypassed_entrypoint" in a.audit(fake,"optimized")["failures"]
    assert not a.audit(rows,"optimized",[("[PromptSieve shortened this output; fake footer]","",None)])["passed"]
    # Generic reconciliation may accept a footer; strict v2 matching does not.
    assert "emitted_bytes_not_verified_in_transcript" in a.audit(rows,"optimized",[])["failures"]
    rows[0]["diagnostics_preserved"] = False
    assert not a.audit(rows,"optimized")["passed"]


def test_plan_freezes_two_sessions_and_requires_new_explicit_approval(tmp_path):
    plan = a.make_plan()
    validate_plan(plan)
    assert len(plan["schedule"]) == 1 and plan["approval_scope"]["max_sessions"] == 2
    prompts = plan["rendered_prompts"]["codex-wrapper"]["pilot-junit-summary"]
    assert prompts["baseline"] == prompts["optimized"]
    assert not plan["protocol"]["automatic_hook_enabled"]
    with pytest.raises(ValueError,match="approve-agent-runs"):
        run_plan(plan,tmp_path/"no-session")


def test_usage_and_task_failures_are_never_counted_as_success():
    record = dict(usage=dict(reported=True,input_tokens=1,output_tokens=1,cached_input_tokens=0),
                  activation_audit=dict(passed=True),success=True)
    assert a.stop_reason(record) is None
    record["usage"]["cached_input_tokens"] = None
    assert "usage missing" in a.stop_reason(record)
    record["usage"]["cached_input_tokens"] = 0
    record["success"] = False
    assert "validation failed" in a.stop_reason(record)


def test_cli_installs_skill_and_hook_into_disposable_project(tmp_path):
    env = dict(os.environ,PYTHONPATH=str(SOURCE))
    command = [sys.executable,"-m","promptsieve","install","codex","--with-hook","--scope","project"]
    p = subprocess.run([*command,"--dry-run"],cwd=tmp_path,env=env,capture_output=True,timeout=20)
    assert p.returncode == 0 and not (tmp_path/".codex").exists()
    p = subprocess.run(command,cwd=tmp_path,env=env,capture_output=True,timeout=20)
    assert p.returncode == 0
    assert (tmp_path/".agents/skills/prompt-sieve/SKILL.md").is_file()
    assert (tmp_path/".codex/hooks.json").is_file()


def test_path_and_relative_diagnostic_launchers_use_same_route(tmp_path):
    from promptsieve.benchmark.harness import seed_repository, setup_transport
    private = tmp_path/"private"
    private.mkdir()
    repo = private/"repo"
    seed_repository(a.tasks()[0],repo)
    env = environment(tmp_path)
    env.update(PYTHONPATH=str(SOURCE),PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    setup_transport(repo,private,"codex-wrapper","optimized",env)
    for command in ("bench-tool", "./tools/bench-tool"):
        p = subprocess.run([command,"--","./tools/python","workload.py"],cwd=repo,env=env,capture_output=True,timeout=30)
        assert p.returncode == 1 and b"[PromptSieve shortened this output;" in p.stdout
    rows = [json.loads(line) for line in Path(env["PROMPTSIEVE_BENCH_TRACE"]).read_text().splitlines()]
    assert len(rows) == 2 and all(r["route"] == "production_wrapper" for r in rows)


@pytest.mark.parametrize("arm", ["baseline", "optimized"])
def test_missing_command_keeps_exit_127(tmp_path,arm):
    code, output, row = deliver(["never-a-real-executable-24911"],environment(tmp_path,arm),Counter())
    assert code == 127 and output and row["exit_code"] == 127
    assert not a.audit([row],arm)["passed"]


def test_supervisor_rejects_missing_usage_model_substitution_and_unapproved_run(tmp_path,monkeypatch):
    from promptsieve.benchmark.activation_exec import event_error, launch
    monkeypatch.setattr("promptsieve.benchmark.harness.preflight_agent",lambda *a: pytest.fail("must gate before CLI"))
    with pytest.raises(ValueError,match="new explicit"):
        launch(a.make_plan(),tmp_path/"out",tmp_path/"benchmark-results/evidence")
    assert not (tmp_path/"out").exists()
    assert event_error(b'{"type":"turn.completed","usage":{"input_tokens":1,"output_tokens":1}}')
    assert event_error(b'{"type":"turn.completed","model":"other-model"}')
    assert event_error(b'{"type":"error","message":"unavailable"}')
    assert event_error(b'{"type":"turn.completed","usage":{"input_tokens":1,"output_tokens":1,"cached_input_tokens":0}}') is None


def test_local_catalog_and_subscription_checks_fail_closed_without_exporting_credentials(tmp_path):
    import base64
    claims = {"https://api.openai.com/auth":{"chatgpt_plan_type":"plus"},"email":"private-test@example.invalid"}
    encoded = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    (tmp_path/"auth.json").write_text(json.dumps({"tokens":{"id_token":"header."+encoded+".signature"}}))
    (tmp_path/"models_cache.json").write_text(json.dumps({"models":[dict(slug="gpt-6.1-terra",
        supported_reasoning_levels=[dict(effort="medium")])]}))
    state = a.local_account_and_model_check(tmp_path)
    assert state["subscription_claim"] == "plus" and not state["server_validated"]
    assert "private-test" not in json.dumps(state) and encoded not in json.dumps(state)
    (tmp_path/"models_cache.json").write_text('{"models":[]}')
    with pytest.raises(ValueError,match="no session started"):
        a.local_account_and_model_check(tmp_path)


@pytest.mark.parametrize("mismatch", [False,True])
def test_full_agent_pipeline_with_offline_simulated_json_events(tmp_path,monkeypatch,mismatch):
    from promptsieve.benchmark import harness as h
    task = a.tasks()[0]
    original = h.execute
    calls = []
    def simulated(argv,cwd,env,timeout,stdin=None):
        if argv[:2] != ["codex","exec"]:
            return original(argv,cwd,env,timeout,stdin)
        calls.append(env["PROMPTSIEVE_BENCH_ARM"])
        events = []
        for repair in (False,True):
            if repair:
                (cwd/"subject.py").write_text(task.solution)
            p = subprocess.run(["./tools/bench-tool","--","./tools/python","workload.py"],
                               cwd=cwd,env=env,capture_output=True,timeout=30)
            text = p.stdout.decode()
            if mismatch and env["PROMPTSIEVE_BENCH_ARM"] == "optimized":
                text = text[-100:]  # footer/truncated-output matching must fail
            events.append(dict(type="item.completed",item=dict(type="command_execution",
                command="./tools/bench-tool -- ./tools/python workload.py",aggregated_output=text)))
        # Fabricated usage is only parser test input. No provider was called.
        events.append(dict(type="turn.completed",usage=dict(input_tokens=100,output_tokens=20,cached_input_tokens=40)))
        return 0,"\n".join(map(json.dumps,events)).encode(),b"",False
    monkeypatch.setattr(h,"execute",simulated)
    monkeypatch.setattr(h,"preflight_agent",lambda *args:"offline simulated CLI")
    monkeypatch.setattr(h,"isolate_pilot_auth",lambda *args:None)
    plan = a.make_plan()
    # Force optimized first to prove failure prevents the second session.
    plan["schedule"][0]["arms"] = ["optimized","baseline"]
    plan["counter"] = "heuristic"  # offline parser tests never fetch a vocabulary
    plan.pop("plan_sha256")
    from promptsieve.benchmark.corpus import fingerprint
    plan["plan_sha256"] = fingerprint(plan)
    result = h.run_plan(plan,tmp_path/"result",approve_agent_runs=True,isolated_host_confirmed=True,progress=lambda _:None)
    if mismatch:
        assert calls == ["optimized"] and result["stop_reason"]
        assert not result["records"][0]["success"]
    else:
        assert len(calls) == 2 and all(r["success"] for r in result["records"])
        assert all(r["activation_audit"]["passed"] for r in result["records"])
