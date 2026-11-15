"""Offline checks of measurement semantics, isolation and independent scoring."""
import copy
import json
import os
import stat
from pathlib import Path

import pytest

from promptsieve.benchmark.corpus import corpus_hash, fingerprint, tasks
from promptsieve.benchmark.harness import make_plan, reconcile, remove_tree, run_plan, seed_repository, validate_plan, verify
from promptsieve.benchmark.observe import Counter, observation
from promptsieve.benchmark.probe import hook
from promptsieve.benchmark.probe import wrapper
from promptsieve.benchmark.report import pairs, summarize, write_reports
from promptsieve.benchmark.usage import estimate_cost, events, normalize, parse_usage, validate_prices


def test_codex_usage_optional_reasoning_and_multiple_turns():
    stream=events('\n'.join(json.dumps(e) for e in [
        {"type":"item.completed","item":{"type":"reasoning","text":"must not be retained"}},
        {"type":"turn.completed","usage":{"input_tokens":100,"cached_input_tokens":40,"output_tokens":10,"reasoning_output_tokens":4}},
        {"type":"turn.completed","usage":{"input_tokens":200,"cached_input_tokens":70,"output_tokens":20}},
    ]))
    usage=parse_usage(stream,"codex")
    assert usage["input_tokens"]==300 and usage["cached_input_tokens"]==110
    assert usage["uncached_input_tokens"]==190 and usage["output_tokens"]==30
    assert usage["reasoning_tokens"] is None
    assert usage["cache_write_tokens"] is None
    assert parse_usage([],"codex")["input_tokens"] is None
    with pytest.raises(ValueError):
        events('{broken')
    with pytest.raises(ValueError):
        normalize({"input_tokens":10,"cached_input_tokens":20},"codex")


def test_claude_result_only_no_double_count_or_cost_as_invoice():
    raw=dict(input_tokens=10,output_tokens=8,cache_read_input_tokens=50,cache_creation_input_tokens=30,
             cache_creation={"ephemeral_5m_input_tokens":20,"ephemeral_1h_input_tokens":10})
    result={"type":"result","usage":raw,"total_cost_usd":.25,"num_turns":3}
    usage=parse_usage([{"type":"assistant","message":{"usage":raw}},result],"claude")
    assert usage["input_tokens"]==90 and usage["output_tokens"]==8
    assert usage["uncached_input_tokens"]==10
    assert usage["client_estimated_cost_usd"]==.25
    assert usage["reasoning_tokens"] is None
    cost=estimate_cost(usage,dict(input=3,output=15,cached_input=.3,cache_write_5m=3.75,cache_write_1h=6))
    assert cost["usd"]==pytest.approx((30+120+15+75+60)/1e6)
    assert cost["basis"]=="estimated_api_list_price"
    with pytest.raises(ValueError,match="fresh"):
        parse_usage([result,result],"claude")


def test_cost_missing_categories_and_reasoning_subset():
    usage=dict(reported=True,uncached_input_tokens=60,cached_input_tokens=40,output_tokens=10,
               reasoning_tokens=8,cache_write_tokens=None)
    price=dict(input=2,output=10,cached_input=.2)
    assert estimate_cost(usage,price)["usd"] is None
    price["missing_cache_write_is_zero"]=True
    assert estimate_cost(usage,price)["usd"]==pytest.approx(.000228)
    usage["cached_input_tokens"]=None
    assert estimate_cost(usage,price)["usd"] is None
    assert estimate_cost({},price)["usd"] is None
    usage=dict(reported=True,uncached_input_tokens=1,cached_input_tokens=1,output_tokens=1,cache_write_tokens=4)
    assert estimate_cost(usage,price)["usd"] is None


def test_nullable_details_and_price_snapshot_validation():
    assert normalize({"output_tokens_details":None},"codex")["reasoning_tokens"] is None
    with pytest.raises(ValueError):
        normalize({"output_tokens_details":[]},"codex")
    with pytest.raises(ValueError):
        normalize("invalid","claude")
    validate_prices(json.loads((Path(__file__).resolve().parents[1]/"benchmarks/prices.example.json").read_text()))
    with pytest.raises(ValueError,match="per_1000000"):
        validate_prices({"currency":"USD","unit":"per_token"})


def test_frozen_corpus_24_unique_controls_and_plan_tampering():
    suite=tasks()
    assert len(suite)==24 and len({t.id for t in suite})==24
    assert sum(t.expected_unchanged for t in suite)==4
    assert corpus_hash()==corpus_hash()
    plan=make_plan(repeats=2)
    assert len(plan["schedule"])==144
    assert {tuple(p["arms"]) for p in plan["schedule"]}=={("baseline","optimized"),("optimized","baseline")}
    validate_plan(plan)
    plan["tasks"][0]["instruction"]="tampered"
    with pytest.raises(ValueError,match="hash"):
        validate_plan(plan)


def test_agent_gate_precedes_any_execution(tmp_path,monkeypatch):
    plan=make_plan(mode="agent",integrations=["codex-wrapper"],model="pinned-model",task_ids=[tasks()[0].id])
    def forbidden(*a,**k):
        pytest.fail("agent was started without approval")
    monkeypatch.setattr("promptsieve.benchmark.harness.preflight_agent",forbidden)
    with pytest.raises(ValueError,match="approve-agent-runs"):
        run_plan(plan,tmp_path/"output")
    assert not (tmp_path/"output").exists()
    with pytest.raises(ValueError):
        Counter("anthropic:remote-counter")


def test_all_bad_sources_fail_and_reference_repairs_pass_private_checks(tmp_path):
    # The independent checker is never copied into the agent repository.
    env=dict(os.environ)
    for task in tasks():
        root=tmp_path/task.id
        repo=root/"repo"
        repo.mkdir(parents=True)
        for name,text in task.files().items():
            (repo/name).write_text(text)
        assert not verify(task,repo,root,env,10)["passed"],task.id
        target="answer.json" if task.category=="compiler-diagnosis" else "subject.py"
        (repo/target).write_text(task.solution)
        assert verify(task,repo,root,env,10)["passed"],task.id
        (repo/"workload.py").write_text("raise SystemExit(0)")
        assert not verify(task,repo,root,env,10)["passed"]


def test_hook_contract_metadata_footer_disabled_and_exact_commands(tmp_path):
    counter=Counter()
    raw='\n'.join(f'tests/new_holdout.py::test_ok_{i} PASSED [ 50%]' for i in range(220))
    raw+='\nERROR: independently generated failure at unit.py:17\n'
    payload=dict(tool_name="Bash",tool_input={"command":"python workload.py"},
                 tool_response=dict(stdout=raw,stderr="",isImage=False,interrupted=False,exitCode=9))
    env={"PROMPTSIEVE_LOG_DIR":str(tmp_path/"logs")}
    output,row=hook(payload,env,counter)
    assert row["changed"] and row["footer_present"] and row["eligible"]
    assert json.loads(output)["hookSpecificOutput"]["updatedToolOutput"]["exitCode"]==9
    assert row["visible_text_tokens"]<row["raw_text_tokens"]
    assert row["visible_serialized_tokens"]>row["visible_text_tokens"]
    assert "independently generated" not in json.dumps(row)
    output,row=hook(payload,dict(env,PROMPTSIEVE_HOOK="off"),counter)
    assert not output and not row["changed"] and row["reason"]=="disabled"
    payload["tool_input"]["command"]="cat captured.log"
    output,row=hook(payload,env,counter)
    assert not output and not row["eligible"] and row["reason"]=="exact_command_or_uncertain_shell"
    payload["tool_input"]["command"]="python workload.py"
    payload["tool_response"]["isImage"]=True
    output,row=hook(payload,env,counter)
    assert not output and not row["eligible"] and row["reason"]=="unsupported_tool_event_image_or_background"


def test_emitted_hook_is_not_proof_host_accepted_replacement():
    counter=Counter()
    after='ERROR: diagnostic\n[PromptSieve shortened this output; full output fixture.]\n'
    row=observation('raw',after,counter,evidence="hook_response_emitted",overhead_seconds=.1)
    rejected=reconcile([dict(row)],[("raw","python workload.py")],counter,"claude")
    assert len(rejected)==1
    assert rejected[0]["evidence"]=="model_visible_transcript"
    assert not rejected[0]["emission_verified"] and not rejected[0]["changed"]
    assert rejected[0]["emitted_changed"]
    accepted=reconcile([dict(row)],[(after,"python workload.py")],counter,"claude")
    assert accepted[0]["evidence"]=="model_visible_transcript"


def test_fixture_matrix_export_and_isolation(tmp_path):
    selected=["bounds-inclusive","json-bool","short-source","typescript-null"]
    plan=make_plan(task_ids=selected)
    result=run_plan(plan,tmp_path/"results",progress=lambda _:None)
    assert len(result["records"])==24
    assert all(r["success"] for r in result["records"])
    assert all(r["usage"] is None and r["estimated_api_cost"]["usd"] is None for r in result["records"])
    assert all(r["initial_revision"]==r["seed_revision"] for r in result["records"])
    for pair in pairs(result["records"]):
        assert pair["both_successful"]
    for record in result["records"]:
        if record["expected_unchanged"]:
            assert all(not t["changed"] for t in record["trace"])
    summary=write_reports(result,tmp_path/"results")
    assert all(s["regressions"]==0 for s in summary.values())
    assert all(s["optimized"]["model_visible_compressed_outputs"]==0 for s in summary.values())
    assert "not agent ability" in (tmp_path/"results/report.md").read_text()
    assert len((tmp_path/"results/results.csv").read_text().splitlines())==25
    # A token-saving failure must never become a successful optimization.
    broken=copy.deepcopy(result)
    victim=next(r for r in broken["records"] if r["arm"]=="optimized" and r["integration"]=="codex-wrapper")
    victim["success"]=False
    changed=summarize(broken)["codex-wrapper"]
    assert changed["regressions"]==1
    assert changed["both_successful"]==3


def test_disposable_repository_cleanup_removes_readonly_git_objects(tmp_path):
    repo=tmp_path/'repo'
    seed_repository(tasks()[0],repo)
    objects=[p for p in (repo/'.git/objects').glob('*/*') if p.is_file()]
    assert objects
    for path in objects:
        path.chmod(stat.S_IRUSR)
    remove_tree(repo)
    assert not repo.exists()


def test_readonly_cleanup_retries_windows_unlink_failure_on_any_host(tmp_path,monkeypatch):
    repo=tmp_path/'repo'
    repo.mkdir()
    target=repo/'readonly-object'
    target.write_bytes(b'git object')
    target.chmod(stat.S_IRUSR)
    original_unlink=os.unlink
    blocked=[]
    def windows_unlink(path,*,dir_fd=None):
        mode=os.stat(path,dir_fd=dir_fd,follow_symlinks=False).st_mode
        if stat.S_ISREG(mode) and not mode & stat.S_IWUSR:
            blocked.append(str(path))
            raise PermissionError('simulated Windows read-only object')
        return original_unlink(path,dir_fd=dir_fd)
    monkeypatch.setattr(os,'unlink',windows_unlink)
    remove_tree(repo)
    assert len(blocked)==1 and not repo.exists()


@pytest.mark.parametrize('error',[PermissionError('file is locked'),OSError('other cleanup failure')])
def test_cleanup_propagates_errors_for_writable_files(tmp_path,monkeypatch,error):
    repo=tmp_path/'repo'
    repo.mkdir()
    target=repo/'writable-object'
    target.write_bytes(b'git object')
    with monkeypatch.context() as patch:
        def blocked_unlink(path,*,dir_fd=None):
            raise error
        patch.setattr(os,'unlink',blocked_unlink)
        with pytest.raises(type(error)) as raised:
            remove_tree(repo)
        assert raised.value is error
    assert target.read_bytes()==b'git object'


@pytest.mark.skipif(os.name == "nt",reason="live shims require POSIX")
def test_opt_in_adapter_with_fake_local_cli_records_usage_and_wrapper_evidence(tmp_path,monkeypatch):
    task=tasks()[0]
    fake=tmp_path/"fake_cli.py"
    # A local deterministic protocol fixture, not a model or a remote agent.
    fake.write_text("import json,subprocess,sys\nfrom pathlib import Path\n"
        "prompt=sys.stdin.read()\n"
        "argv=['bench-tool','--',sys.executable,'workload.py']\n"
        "if 'Use prompt-sieve run' in prompt: argv=['prompt-sieve','run','--',*argv]\n"
        "p=subprocess.run(argv,capture_output=True,text=True)\n"
        "print(json.dumps({'type':'item.completed','item':{'type':'command_execution','command':'diagnostic','aggregated_output':p.stdout}}))\n"
        + f"Path('subject.py').write_text({task.solution!r})\n"
        "print(json.dumps({'type':'turn.completed','usage':{'input_tokens':100,'cached_input_tokens':20,'output_tokens':10,'reasoning_output_tokens':3,'cache_write_input_tokens':0}}))\n")
    import sys
    monkeypatch.setattr("promptsieve.benchmark.harness.preflight_agent",lambda *a:"fake-local-protocol")
    monkeypatch.setattr("promptsieve.benchmark.harness.agent_command",lambda *a:[sys.executable,str(fake)])
    plan=make_plan(mode="agent",integrations=["codex-wrapper"],model="fake-local-model",task_ids=[task.id])
    result=run_plan(plan,tmp_path/"out",approve_agent_runs=True,isolated_host_confirmed=True,progress=lambda _:None)
    assert all(r["success"] for r in result["records"])
    assert all(r["usage"]["input_tokens"]==100 for r in result["records"])
    optimized=next(r for r in result["records"] if r["arm"]=="optimized")
    assert len(optimized["trace"])==1  # nested recorders must not double count
    assert optimized["trace"][0]["changed"]
    assert optimized["trace"][0]["evidence"]=="model_visible_transcript"
    assert optimized["integration_activation"]=="model-visible compression verified"


def test_incomplete_costs_include_failed_attempts_and_never_fake_zero(tmp_path):
    result=run_plan(make_plan(integrations=["codex-wrapper"],task_ids=[tasks()[0].id]),
                    tmp_path/"out",progress=lambda _:None)
    baseline=next(r for r in result["records"] if r["arm"]=="baseline")
    baseline["estimated_api_cost"]["usd"]=.1
    failed=copy.deepcopy(baseline)
    failed.update(attempt=0,success=False)
    failed["estimated_api_cost"]["usd"]=.2
    baseline["attempt"]=1
    result["records"].append(failed)
    summary=summarize(result)["codex-wrapper"]
    assert summary["baseline"]["estimated_api_cost_per_success_usd"]==pytest.approx(.3)
    assert summary["baseline"]["retries"]==1
    assert summary["optimized"]["estimated_api_cost_per_success_usd"] is None


def test_emission_only_is_excluded_from_live_text_savings(tmp_path):
    result=run_plan(make_plan(integrations=["claude-hook"],task_ids=[tasks()[0].id]),
                    tmp_path/"out",progress=lambda _:None)
    result["mode"]="agent"
    for record in result["records"]:
        record["success_kind"]="independent_checks"
        record["single_exposure_request_proxy_tokens"]=None
        for trace in record["trace"]:
            trace["evidence"]="hook_response_emitted"
    summary=summarize(result)["claude-hook"]
    assert summary["observed_text_savings_fraction"] is None
    assert summary["successful_pairs_text_savings_fraction"] is None
    assert summary["eligible_model_visible_compression_fraction"] is None
    assert summary["single_exposure_request_proxy_savings_fraction"] is None


def test_measurement_records_storage_fallback_without_hiding_output(tmp_path,monkeypatch):
    import sys
    monkeypatch.setattr("promptsieve.integrations.run.save_raw",lambda *a,**k:None)
    code,visible,row=wrapper([sys.executable,"-c",
        "import sys\nfor i in range(220): print(f'tests/holdout.py::test_smoke_{i} PASSED [ 50%]')\nprint('ERROR: unique diagnostic')\nsys.exit(3)"],
        {"PROMPTSIEVE_LOG_DIR":str(tmp_path/"raw")},Counter())
    assert code==3 and row["eligible"] and not row["changed"]
    assert row["reason"]=="safeguard_or_no_gain_or_storage_fallback"
    assert b"unique diagnostic" in visible and b"PASSED" in visible
    assert not row["footer_present"]
