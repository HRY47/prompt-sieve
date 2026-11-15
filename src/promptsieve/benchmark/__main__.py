"""python -m promptsieve.benchmark {plan,run,report}."""
import argparse
import json
from pathlib import Path

from .harness import INTEGRATIONS, make_plan, run_plan
from .report import write_reports


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="command",required=True)
    plan=commands.add_parser("plan",help="freeze tasks/settings without running any model")
    plan.add_argument("--mode",choices=("fixture","agent"),default="fixture")
    plan.add_argument("--suite",choices=("fixture-v1","pilot-v1"),default="fixture-v1")
    plan.add_argument("--integration",choices=(*INTEGRATIONS,"all"),default="all")
    plan.add_argument("--repeats",type=int,default=1)
    plan.add_argument("--seed",type=int,default=47)
    plan.add_argument("--model")
    plan.add_argument("--counter",default="heuristic")
    plan.add_argument("--tasks",help="comma separated task IDs; default all 24")
    plan.add_argument("--retries",type=int,default=0)
    plan.add_argument("--timeout",type=float,default=180)
    plan.add_argument("--reasoning-effort",default="medium")
    plan.add_argument("--max-turns",type=int,default=12)
    plan.add_argument("--billing",choices=("subscription","api","local"),default="subscription")
    plan.add_argument("--output",required=True)
    run=commands.add_parser("run",help="fixture by default; agents require explicit approval")
    run.add_argument("plan")
    run.add_argument("--output",required=True)
    run.add_argument("--prices")
    run.add_argument("--evidence-dir",help="private ignored benchmark-results/ directory for success/failure evidence")
    run.add_argument("--approve-agent-runs",action="store_true")
    run.add_argument("--isolated-host-confirmed",action="store_true")
    report=commands.add_parser("report",help="regenerate JSON summary, CSV and Markdown offline")
    report.add_argument("results")
    report.add_argument("--output",required=True)
    args=parser.parse_args(argv)
    try:
        if args.command == "plan":
            integrations=INTEGRATIONS if args.integration=="all" else (args.integration,)
            value=make_plan(args.mode,integrations,args.repeats,args.seed,args.model,args.counter,
                args.tasks.split(',') if args.tasks else None,args.retries,args.timeout,
                args.reasoning_effort,args.max_turns,args.billing,args.suite)
            with Path(args.output).open("x",encoding="utf-8") as f:
                f.write(json.dumps(value,indent=2)+"\n")
            print(f"Frozen {len(value['tasks'])} tasks, {len(value['schedule'])*2} sessions before retries; no agent started. Plan {value['plan_sha256']}")
        elif args.command == "run":
            prices=json.loads(Path(args.prices).read_text()) if args.prices else None
            value=run_plan(json.loads(Path(args.plan).read_text()),args.output,
                args.approve_agent_runs,args.isolated_host_confirmed,prices,evidence_dir=args.evidence_dir)
            write_reports(value,args.output)
        else:
            value=json.loads(Path(args.results).read_text())
            Path(args.output).mkdir(parents=True,exist_ok=True)
            write_reports(value,args.output)
    except (ValueError,OSError,KeyError) as exc:
        parser.exit(2,f"benchmark: {exc}\n")


if __name__ == "__main__":
    main()
