"""Execute unchanged final candidates in standard S7-PLCSIM V21."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from functional import simulator_lock
from layout import artifact_dir
from run import ROOT, execute, now, read_json, runtime_directory, sha256, write_json
from tia.adapter import render_solution
from tia.harness import build_host
from tia.snapshot import read_result
from tia.resume import retain


MAIN_OB = '''
ORGANIZATION_BLOCK "Main"
{ S7_Optimized_Access := 'TRUE' }
VERSION : 0.1
VAR_TEMP
END_VAR
BEGIN
    "PLC_MAS_TestDB"();
END_ORGANIZATION_BLOCK
'''


@contextmanager
def keep_awake():
    """Prevent idle system sleep for this runner, restoring the thread state."""
    if os.name != "nt":
        yield
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    setter = kernel.SetThreadExecutionState
    setter.argtypes = [ctypes.c_uint]
    setter.restype = ctypes.c_uint
    previous = setter(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    if not previous:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        setter(previous | 0x80000000)


def prepare(task_id, solution, *, include_errata=True):
    """Preserve checkpoints while giving every download a fresh DB structure."""
    plan = build_host(task_id, solution, include_errata=include_errata)
    token = str(uuid.uuid4())
    marker = "testTick : DInt;"
    source = plan.pop("source")
    if source.count(marker) != 1:
        raise ValueError("Expected one native test-state declaration")
    source = source.replace(
        marker,
        f"testRunId : String[36] := '{token}';\n"
        f"run_{token.replace('-', '')} : Bool;\n" + marker,
    )
    plan.update(run_id=token, runtime_timeout_seconds=max(60, plan["max_tick"] * 0.03 + 30))
    return render_solution(solution) + "\n" + source + MAIN_OB, plan


def execute_suite(task_id, solution_path, output, config, bridge, credentials, *, include_errata=True):
    output.mkdir(parents=True, exist_ok=False)
    bridge_fingerprint = sha256(bridge)
    solution = read_json(solution_path)
    source, plan = prepare(task_id, solution, include_errata=include_errata)
    source_path = output / "test.scl"
    source_path.write_text(source, encoding="utf-8-sig", newline="\n")
    plan.update(solution_sha256=sha256(solution_path), source_sha256=sha256(source_path))
    write_json(output / "plan.json", plan)
    template = ROOT / config["tia_template"]
    cache = ROOT.parent / "log/tia-runtime"
    cache.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment.pop("DEEPSEEK_API_KEY", None)
    environment.pop("KIMI_API_KEY", None)
    with simulator_lock(), runtime_directory(cache) as working:
        shutil.copytree(template.parent, working / "template")
        shutil.copyfile(source_path, working / "test.scl")
        request = dict(
            template=str(working / "template" / template.name),
            project_directory=str(working / "project"),
            source=str(working / "test.scl"),
            expected_generated_objects=len(solution["pous"]) + len(solution["duts"]) + 3,
            discovered_device_name="S7-1500 CPU:192.168.0.1",
            discovered_device_address="192.168.0.1",
            virtual_cpu_address="192.168.0.1",
            download_route="project_address",
            configure_test_credentials=True,
            credentials_file=str(credentials.resolve()),
            anonymous_local_test_access=True,
            check_online_before_download=False,
            runtime_timeout_seconds=plan["runtime_timeout_seconds"],
        )
        write_json(output / "request.json", request)
        process = execute(
            [str(bridge.resolve()), config["tia_api_directory"],
             str((output / "request.json").resolve()), str((output / "native.json").resolve())],
            ROOT, environment, output / "stdout.log", output / "stderr.log",
            config["compiler_timeout_seconds"] + plan["runtime_timeout_seconds"],
        )
    native = read_json(output / "native.json") if (output / "native.json").exists() else {}
    result = dict(
        status=native.get("status", "infrastructure_error"), process=process,
        solution_sha256=plan["solution_sha256"], source_sha256=plan["source_sha256"],
        request_sha256=sha256(output / "request.json"), bridge_sha256=bridge_fingerprint,
        template_sha256=sha256(template), run_id=plan["run_id"], checks=[],
        contract_profile=plan['contract_profile'], specification_version=plan['specification_version'],
        numeric_errata=plan['numeric_errata'],
        cases=[dict(id=case_id, status="not_assessed", assertions=sum(c["case_id"] == case_id for c in plan["checks"]))
               for case_id in plan["case_ids"]],
    )
    if process["status"] != "completed" or process.get("exit_code") != 0:
        result["status"] = "infrastructure_error"
    elif result["status"] == "completed":
        try:
            snapshot = Path(native["last_snapshot"]).resolve()
            if snapshot.parent != output.resolve():
                raise ValueError("Snapshot is outside this execution's evidence directory")
            result.update(read_result(snapshot, plan), snapshot=snapshot.name, snapshot_sha256=sha256(snapshot))
        except (ValueError, KeyError, OSError) as error:
            result.update(status="infrastructure_error", observation_error=str(error))
    if sha256(solution_path) != plan["solution_sha256"]:
        raise ValueError("Original candidate changed during execution")
    if sha256(bridge) != bridge_fingerprint:
        raise ValueError("Native executable changed during execution")
    write_json(output / "result.json", result)
    return result


def summarize(results, planned_tasks, planned_cases, complete):
    cases = [case for row in results for case in row["cases"]]
    assessed = sum(case["status"] in {"pass", "fail"} for case in cases)
    passed = sum(case["status"] == "pass" for case in cases)
    full = [row for row in results if row["cases"] and all(c["status"] in {"pass", "fail"} for c in row["cases"])]
    passed_tasks = sum(all(c["status"] == "pass" for c in row["cases"]) for row in full)
    return dict(
        status="completed" if complete else "running", tasks=results,
        planned_tasks=planned_tasks, completed_tasks=len(results), tests_planned=planned_cases,
        tests_assessed=assessed, tests_passed=passed,
        test_case_pass_rate=passed / assessed if assessed else None,
        functional_tasks_assessed=len(full), functional_tasks_passed=passed_tasks,
        functional_task_pass_rate=passed_tasks / len(full) if full else None,
        case_coverage=assessed / planned_cases, task_coverage=len(full) / planned_tasks,
        case_pass_rate_all_planned=passed / planned_cases if complete else None,
        task_pass_rate_all_planned=passed_tasks / planned_tasks if complete else None,
        infrastructure_errors=sum(row["status"] == "infrastructure_error" for row in results),
        harness_compile_errors=sum(row["status"] == "harness_compile_error" for row in results),
        formal_verification="not_run",
    )


def run(args):
    if bool(args.resume) != bool(args.archive):
        raise ValueError('Use --resume and --archive together')
    if args.resume and (args.tasks or args.role != 'evaluation'):
        raise ValueError('Resume restores the complete evaluation task list')
    include_errata = args.contract_profile == 'current'
    qualification_path = (ROOT / args.qualification).resolve()
    qualification_bytes = qualification_path.read_bytes()
    qualification_hash = sha256(qualification_path)
    qualification = read_json(qualification_path)
    bridge = (ROOT / args.bridge).resolve()
    credentials = (ROOT / args.credentials_file).resolve()
    if qualification["status"] != "pass" or qualification["bridge_sha256"] != sha256(bridge):
        raise ValueError("Qualify this exact native bridge executable before model evaluation")
    if qualification["bridge_source_sha256"] != sha256(ROOT / "evaluation/tia/StandardBridge.cs"):
        raise ValueError("Bridge source differs from the qualified implementation")
    source = (ROOT / args.run).resolve()
    generation = read_json(source / "manifest.json")
    if generation["config"]["platform"] != "tia" or (generation["status"] != "completed" and not
            (args.allow_partial and generation["status"] == "failed")):
        raise ValueError("Complete the TIA generation run or use --allow-partial for a failed run")
    ids = args.tasks.split(",") if args.tasks else generation["task_ids"]
    if not ids or len(ids) != len(set(ids)) or not set(ids) <= set(generation["task_ids"]):
        raise ValueError("Invalid task selection")
    tasks = {task["id"]: task for collection in generation["config"]["collections"]
             for task in read_json(ROOT / "datasets" / collection / "tasks.json")}
    records = {}
    for task_id in ids:
        path = source / task_id / "result.json"
        if path.exists():
            records[task_id] = read_json(path)
        elif args.allow_partial:
            attempts = []
            for directory in sorted((source / task_id).glob("attempt-*")):
                native = directory / "tia/result.json"
                if native.exists() and read_json(native).get("status") == "pass":
                    attempts.append(dict(attempt=int(directory.name.split("-")[-1]), compile=read_json(native)))
            task = tasks[task_id]
            records[task_id] = dict(collection=task["collection"], difficulty=task["difficulty"],
                                   tests=task["formal_specification"]["test_cases"], attempts=attempts)
        else:
            raise FileNotFoundError(path)
    output = (ROOT / args.output).resolve()
    retained = dict(results={}, task_sources={}, task_qualifications={})
    if args.resume:
        retained = retain(ROOT, output, ROOT / args.archive, source, generation, records, ids,
                          args.contract_profile, sha256(bridge))
    else:
        output.mkdir(parents=True, exist_ok=False)
    names = ["evaluation/functional.py", "evaluation/functional_cases.py", "evaluation/tia/adapter.py",
             "evaluation/tia/harness.py", "evaluation/tia/snapshot.py", "evaluation/tia/functional.py",
             "evaluation/tia/StandardBridge.cs", "evaluation/run.py", "datasets/curation/additional_cases.py",
             "datasets/curation/formal_errata.py", "evaluation/tia/resume.py"]
    metadata = dict(
        started_at=retained.get('started_at') or now(), status="running", pid=os.getpid(),
        source_run=source.relative_to(ROOT).as_posix(), role=args.role,
        generation_manifest_sha256=sha256(source / "manifest.json"), task_ids=ids,
        generation_status=generation["status"],
        contract_profile=args.contract_profile,
        numeric_errata=[e for key, e in [('CP-008', 'E001'), ('CP-009', 'E002')]
                        if include_errata and key in ids],
        files={name: sha256(ROOT / name) for name in names},
        bridge_sha256=sha256(bridge), qualification_sha256=qualification_hash,
        config=generation["config"], runtime="Standard S7-PLCSIM V21",
        execution=dict(cycle="OB1 with 10 ms configured minimum cycle", timing_claim="Invocation-based checks; no real-time timing guarantee",
                       access="FullAccess on the local virtual CPU; confidential configuration protected",
                       isolation="Separate instances per case; unique DB member and run token per download",
                       idle_sleep="ES_SYSTEM_REQUIRED for the runner lifetime; manual sleep is not blocked"),
    )
    for name in names:
        target = output / "sources" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        if sha256(target) != metadata['files'][name]:
            raise ValueError('Evaluator source changed during archiving: ' + name)
    (output / "qualification.json").write_bytes(qualification_bytes)
    current_sources = {name: dict(snapshot=(output / 'sources' / name).relative_to(ROOT).as_posix(),
                                  sha256=metadata['files'][name]) for name in names}
    current_qualification = dict(snapshot=(output / 'qualification.json').relative_to(ROOT).as_posix(),
                                 sha256=qualification_hash)
    metadata['task_sources'] = {task_id: retained['task_sources'].get(task_id, current_sources) for task_id in ids}
    metadata['task_qualifications'] = {
        task_id: retained['task_qualifications'].get(task_id, current_qualification) for task_id in ids}
    if args.resume:
        metadata.update(resumed_at=now(), archive=retained['archive'],
                        previous_manifest_sha256=retained['previous_manifest_sha256'],
                        retained_result_hashes=retained['retained_result_hashes'])
    write_json(output / "manifest.json", metadata)
    planned = sum(len(record["tests"]) for record in records.values())
    results = {task_id: dict(task_id=task_id, collection=records[task_id]['collection'],
                            difficulty=records[task_id]['difficulty'], status=result['status'], cases=result['cases'])
               for task_id, result in retained['results'].items()}
    ordered = lambda: [results[task_id] for task_id in ids if task_id in results]
    write_json(output / 'summary.json', summarize(ordered(), len(ids), planned, False))
    try:
        for task_id in retained.get('pending_task_ids', ids):
            record = records[task_id]
            if task_id in results:
                continue
            if sha256(bridge) != metadata['bridge_sha256']:
                raise ValueError('Qualified native bridge changed before task execution')
            write_json(output / "status.json", dict(status='running', phase="native_functional_execution", task_id=task_id,
                       completed_tasks=len(results), planned_tasks=len(ids)))
            attempts = [attempt for attempt in record["attempts"] if attempt.get("compile", {}).get("status") == "pass"]
            if not attempts:
                result = dict(status="no_compiled_candidate", cases=[dict(id=case["id"], status="not_assessed") for case in record["tests"]])
                write_json(output / task_id / "result.json", result)
            else:
                selected = attempts[-1]
                candidate = artifact_dir(source / task_id, selected) / "solution.json"
                expected = selected["compile"]["solution_sha256"]
                if sha256(candidate) != expected:
                    raise ValueError("Candidate differs from the original compiled artifact")
                try:
                    host = build_host(task_id, read_json(candidate), include_errata=include_errata)
                except Exception as error:
                    if sha256(candidate) != expected:
                        raise ValueError('Original candidate changed during host generation') from error
                    result = host_failure(record, candidate, error)
                    write_json(output / task_id / 'result.json', result)
                else:
                    if host["case_ids"] != [case["id"] for case in record["tests"]]:
                        raise ValueError("Functional case IDs differ from the original task record")
                    try:
                        result = execute_suite(task_id, candidate, output / task_id, generation["config"], bridge,
                                               credentials, include_errata=include_errata)
                    except Exception as error:
                        if sha256(candidate) != expected:
                            raise ValueError('Original candidate changed during execution') from error
                        if sha256(bridge) != metadata['bridge_sha256']:
                            raise ValueError('Qualified native bridge changed during execution') from error
                        result = host_failure(record, candidate, error)
                        task_output = output / task_id
                        if (task_output / 'request.json').exists():
                            result.update(phase='native_execution', bridge_sha256=sha256(bridge),
                                          request_sha256=sha256(task_output / 'request.json'))
                        write_json(task_output / 'result.json', result)
            results[task_id] = dict(task_id=task_id, collection=record["collection"], difficulty=record["difficulty"],
                                    status=result["status"], cases=result["cases"])
            write_json(output / "summary.json", summarize(ordered(), len(ids), planned, len(results) == len(ids)))
            print(task_id, result["status"], [case["status"] for case in result["cases"]], flush=True)
            if result["status"] == "infrastructure_error" and not args.keep_going:
                metadata.update(status="interrupted", interrupted_at=now(), interruption="Native infrastructure failure at " + task_id)
                write_json(output / "manifest.json", metadata)
                write_json(output / "status.json", dict(status="interrupted", task_id=task_id,
                           completed_tasks=len(results), planned_tasks=len(ids), reason="native_infrastructure_failure"))
                return
    except Exception as error:
        metadata.update(status='failed', finished_at=now(), error=str(error))
        write_json(output / 'manifest.json', metadata)
        write_json(output / 'status.json', dict(status='failed', completed_tasks=len(results), planned_tasks=len(ids), error=str(error)))
        raise
    write_json(output / 'summary.json', summarize(ordered(), len(ids), planned, True))
    metadata.update(status="completed", finished_at=now())
    write_json(output / "manifest.json", metadata)
    write_json(output / "status.json", dict(status="completed", completed_tasks=len(results), planned_tasks=len(ids)))


def host_failure(record, candidate, error):
    return dict(status='infrastructure_error', phase='host_generation', error=str(error) or type(error).__name__,
                error_type=type(error).__name__, solution_sha256=sha256(candidate), checks=[],
                cases=[dict(id=case['id'], status='not_assessed') for case in record['tests']])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--bridge', required=True, type=Path)
    parser.add_argument('--credentials-file', required=True, type=Path)
    parser.add_argument('--qualification', required=True, type=Path)
    parser.add_argument('--tasks')
    parser.add_argument('--allow-partial', action='store_true')
    parser.add_argument('--resume', action='store_true', help='Archive the prior run and retain assessed task evidence')
    parser.add_argument('--archive', type=Path, help='Unused directory under the workspace log directory')
    parser.add_argument('--keep-going', action='store_true', help='Record native or host failures and continue later tasks')
    parser.add_argument('--contract-profile', choices=('current', 'frozen-2.0'), default='current')
    parser.add_argument('--role', choices=('evaluation', 'qualification'), default='evaluation')
    run(parser.parse_args())


if __name__ == "__main__":
    with keep_awake():
        main()
