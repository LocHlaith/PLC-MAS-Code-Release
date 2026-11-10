"""Validate and report agent and functional results for each platform."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
from collections import Counter

from layout import ROOT, artifact_dir, condition_dir
from run import read_json, sha256, summarize, write_json
from tia.report import same_json


def tasks_by_id(dataset_directory=None):
    directory = ROOT / dataset_directory if dataset_directory else ROOT / "datasets"
    return {task["id"]: task for collection in ("course_public", "library_primitives", "process_control")
            for task in read_json(directory / collection / "tasks.json")}


def selected_candidate(folder, record):
    attempts = [a for a in record["attempts"] if a.get("compile", {}).get("status") == "pass"]
    if not attempts:
        return None
    return artifact_dir(folder / record["task_id"], attempts[-1]) / "solution.json"


def agent_data(platform, folder, dataset_directory=None):
    manifest = read_json(folder / "manifest.json")
    if manifest["status"] != "completed":
        raise ValueError("Complete the agent evaluation before reporting")
    assert manifest["codex_version"] == "codex-cli 0.166.0"
    assert manifest["codex_source_revision"] == "6ff1e1ca3b30fc8b914720681fcf5fe62e95f856"
    tasks = tasks_by_id(dataset_directory)
    if dataset_directory:
        for collection in manifest['config']['collections']:
            name = 'datasets/' + collection + '/tasks.json'
            assert sha256(ROOT / dataset_directory / collection / 'tasks.json') == manifest['files'][name]
    assert len(manifest["task_ids"]) == len(set(manifest["task_ids"]))
    records, exports, evidence = [], [], {}
    for task_id in manifest["task_ids"]:
        record = read_json(folder / task_id / "result.json")
        assert record["task_id"] == task_id
        task = tasks[task_id]
        if task_id in manifest.get('task_inputs', {}):
            input_path = folder / task_id / 'input-manifest.json'
            assert sha256(input_path) == manifest['task_inputs'][task_id]
            task_input = read_json(input_path)
            task_path = folder / task_id / 'task.json'
            assert sha256(task_path) == task_input['task_sha256']
            task = read_json(task_path)
            assert task['id'] == task_id
            evidence[input_path.relative_to(ROOT).as_posix()] = sha256(input_path)
            evidence[task_path.relative_to(ROOT).as_posix()] = sha256(task_path)
        for field in ("collection", "difficulty", "prompt_sha256", "evaluation_prompt_sha256"):
            assert record[field] == task[field], (task_id, field)
        for attempt in record["attempts"]:
            directory = artifact_dir(folder / task_id, attempt)
            if attempt["generation"]["status"] != "pass":
                continue
            candidate = directory / "solution.json"
            assert sha256(candidate) == attempt["generation"]["solution_sha256"], str(candidate)
            compiled = attempt.get("compile")
            if compiled:
                assert compiled["solution_sha256"] == sha256(candidate)
                if compiled["status"] == "pass":
                    assert compiled["error_count"] == 0
                native = directory / ("codesys" if platform == "codesys" else "tia") / "result.json"
                assert same_json(read_json(native), compiled), str(native)
                evidence[native.relative_to(ROOT).as_posix()] = sha256(native)
            evidence[candidate.relative_to(ROOT).as_posix()] = sha256(candidate)
        candidate = selected_candidate(folder, record)
        measured = record.get("generation_metrics_available", True)
        exports.append(dict(task_id=task_id, collection=record["collection"], difficulty=record["difficulty"],
                            status=record["status"],
                            initial_compile_pass=(record["attempts"][0].get("compile", {}).get("status") == "pass") if measured else None,
                            generation_attempts=len(record["attempts"]) if measured else None,
                            repair_attempts=max(0, len(record["attempts"]) - 1) if measured else None,
                            elapsed_seconds=record.get("elapsed_seconds") if measured else None,
                            candidate=candidate.relative_to(ROOT).as_posix() if candidate else None,
                            solution_sha256=sha256(candidate) if candidate else None,
                            evidence=(folder / task_id / "result.json").relative_to(ROOT).as_posix()))
        records.append(record)
    summary = summarize(records, len(manifest["task_ids"]))
    for field in ("collection", "difficulty"):
        summary["by_" + field] = {label: summarize([r for r in records if r[field] == label], sum(r[field] == label for r in records))
                                  for label in sorted({r[field] for r in records})}
    extras = {}
    if platform == "tia-portal":
        from tia.report import audit
        _, _, compiler_evidence, context = audit(folder)
        evidence.update(compiler_evidence)
        extras["context-audit.json"] = context
    extras["validation.json"] = dict(status="pass", task_count=len(records), evidence_hashes=evidence)
    return summary, exports, extras


def metrics(rows):
    cases = [case for row in rows for case in row["cases"]]
    assessed = [case for case in cases if case["status"] in ("pass", "fail")]
    full = [row for row in rows if row["cases"] and all(c["status"] in ("pass", "fail") for c in row["cases"])]
    passed = sum(all(c["status"] == "pass" for c in row["cases"]) for row in full)
    counts = Counter(c["status"] for c in assessed)
    return dict(planned_tasks=len(rows), assessed_tasks=len(full), passed_tasks=passed,
                planned_cases=len(cases), assessed_cases=len(assessed), passed_cases=counts["pass"],
                failed_cases=counts["fail"], task_pass_rate=passed / len(rows) if rows else None,
                case_pass_rate=counts["pass"] / len(cases) if cases else None,
                unassessed_cases=len(cases)-len(assessed),
                rate_denominator='planned',
                task_coverage=len(full) / len(rows) if rows else None,
                case_coverage=len(assessed) / len(cases) if cases else None,
                assertions=sum(row["assertions"] for row in rows),
                passed_assertions=sum(row["passed_assertions"] for row in rows))


def functional_data(platform, agent, folder):
    manifest = read_json(folder / "manifest.json")
    generation = read_json(agent / "manifest.json")
    assert manifest["status"] == "completed"
    assert manifest["task_ids"] == generation["task_ids"]
    assert manifest["generation_manifest_sha256"] == sha256(agent / "manifest.json")
    native_rows = None
    if platform == "tia-portal":
        from tia.functional_report import audit
        _, _, native_rows = audit(folder)
    rows, evidence = [], {}
    template_hashes = {sha256(p) for p in folder.glob("*/template.project")} if platform == "codesys" else set()
    for task_id in manifest["task_ids"]:
        record = read_json(agent / task_id / "result.json")
        candidate = selected_candidate(agent, record)
        path = folder / task_id / "result.json"
        result = read_json(path)
        checks = result.get("checks", [])
        if candidate is None:
            assert result["status"] == "no_compiled_candidate"
        else:
            assert sha256(candidate) == result["solution_sha256"], task_id
            if (path.parent / 'request.json').exists():
                assert result["request_sha256"] == sha256(path.parent / "request.json")
            else:
                assert result['status'] == 'infrastructure_error'
        assert [c["id"] for c in result["cases"]] == [t["id"] for t in record["tests"]]
        if result["status"] == "completed":
            assert (path.parent / 'request.json').is_file()
            assert result["process"]["status"] == "completed"
            if platform == "codesys":
                assert result["simulation"] is True
                request = read_json(path.parent / "request.json")
                assert result["template_sha256"] in template_hashes, (task_id, "template fingerprint")
                assert len(checks) == len(request["checks"])
                for planned, observed in zip(request["checks"], checks):
                    assert all(observed[key] == value for key, value in planned.items())
                assert (path.parent / "test.st").read_text(encoding="utf-8") == request["declaration"] + "\n" + request["implementation"]
            for case in result["cases"]:
                observed = [c for c in checks if c["case_id"] == case["id"]]
                assert observed and all(c["executed"] for c in observed)
                assert case["status"] == ("pass" if all(c["passed"] for c in observed) else "fail")
        else:
            assert all(c["status"] == "not_assessed" for c in result["cases"])
        if native_rows is not None:
            assert next(r for r in native_rows if r["task_id"] == task_id)["cases"] == result["cases"]
        rows.append(dict(task_id=task_id, collection=record["collection"], difficulty=record["difficulty"],
                         status=result["status"], solution_sha256=result.get("solution_sha256"),
                         candidate=candidate.relative_to(ROOT).as_posix() if candidate else None,
                         cases=result["cases"], assertions=sum(c["executed"] for c in checks),
                         passed_assertions=sum(c["executed"] and c["passed"] for c in checks),
                         failed_assertions=[c for c in checks if c["executed"] and not c["passed"]],
                         evidence=path.relative_to(ROOT).as_posix()))
        evidence[path.relative_to(ROOT).as_posix()] = sha256(path)
    summary = metrics(rows)
    for field in ("collection", "difficulty"):
        summary["by_" + field] = {label: metrics([r for r in rows if r[field] == label]) for label in sorted({r[field] for r in rows})}
    summary["infrastructure_errors"] = sum(r["status"] == "infrastructure_error" for r in rows)
    summary["harness_compile_errors"] = sum(r["status"] == "harness_compile_error" for r in rows)
    summary["formal_verification"] = "not_run"
    return summary, rows, {"validation.json": dict(status="pass", task_count=len(rows), evidence_hashes=evidence)}


def render(platform, kind, summary, rows, other_report, condition=None, check_command=None, functional_available=True):
    rate = lambda value: "unassessed" if value is None else f"{value:.2%}"
    number = lambda value: "unmeasured" if value is None else f"{value:.3f}"
    label = "CODESYS" if platform == "codesys" else "TIA Portal"
    condition = condition or "Codex CLI 0.166.0 with DeepSeek `deepseek-v4-pro`, high reasoning effort."
    lines = [f"# {label} {kind} results", "", condition, ""]
    if kind == "agent":
        measured = summary["generation_tasks_measured"]
        usage = summary["token_usage"] or {}
        lines += ["| Measure | Result |", "| --- | ---: |",
                  f"| Initial compilation passes / measured tasks | {summary['first_compile_passes']}/{measured} |",
                  f"| Final compilation passes / planned tasks | {summary['final_compile_passes']}/{summary['planned_tasks']} |",
                  f"| Generation attempts / repairs | {summary['generation_attempts']} / {summary['repair_attempts']} |",
                  f"| Task latency, median / total (s) | {number(summary['median_task_seconds'])} / {number(summary['total_task_seconds'])} |",
                  f"| Input / cached input / output tokens | {usage.get('input_tokens')} / {usage.get('cached_input_tokens')} / {usage.get('output_tokens')} |",
                  f"| Completed / failed tool calls | {summary['tool_calls']} / {summary['failed_tool_calls']} |",
                  f"| Infrastructure failures | {summary['infrastructure_errors']} |", "",
                  f"Generation, repair, latency and resource measures cover {measured}/{summary['planned_tasks']} tasks. "
                  "Unavailable task measurements are null in [tasks.json](tasks.json). Cached input is a subset of input tokens. "
                  "Latency includes model and engineering-process work. The budget allows one candidate and two compiler-guided repairs per task.", "",
                  (f"Functional outcomes are reported in [functional results]({other_report})." if functional_available
                   else "Functional testing is pending; no cases have been assessed.")]
    else:
        lines += ["| Measure | Result |", "| --- | ---: |",
                  f"| Cases passed / assessed / planned | {summary['passed_cases']} / {summary['assessed_cases']} / {summary['planned_cases']} |",
                  f"| Tasks passing all cases / assessed / planned | {summary['passed_tasks']} / {summary['assessed_tasks']} / {summary['planned_tasks']} |",
                  f"| Case pass rate | {rate(summary['case_pass_rate'])} |",
                  f"| Task pass rate | {rate(summary['task_pass_rate'])} |",
                  f"| Assertions passed / executed | {summary['passed_assertions']} / {summary['assertions']} |", "",
                  "Each task has ten cases with independent function-block instances. Inputs, invocation counts, checkpoints and tolerances follow the shared task contracts. "
                  "Pass rates use all planned cases and tasks, including missing candidates and runtime errors. "
                  f"Candidate SHA-256 values link these observations to the [agent results]({other_report}). "
                  "Formal verification is `not_run`; these results establish the listed finite traces."]
        if any(row["failed_assertions"] for row in rows):
            lines += ["", "## Failed checkpoints", "", "| Task | Case | Expression | Expected | Actual |", "| --- | --- | --- | --- | --- |"]
        escape = lambda v: str(v).replace("|", "\|").replace("\n", " ")
        for row in rows:
            for check in row["failed_assertions"]:
                lines.append(f"| {row['task_id']} | {check['case_id']} | `{escape(check['expression'])}` | `{escape(check['expected'])}` | `{escape(check['actual'])}` |")
    lines += ["", "## Evidence", "", "[summary.json](summary.json) includes collection and difficulty strata. "
              "[tasks.json](tasks.json) links task evidence; [validation.json](validation.json) records checked fingerprints.", "",
              "```powershell", check_command or f"py -3 -B evaluation/report.py --platform {platform} --check", "```", ""]
    return "\n".join(lines)


def export(folder, platform, kind, data, check, other_folder, dataset_directory=None):
    summary, rows, extras = data
    values = {"summary.json": summary, "tasks.json": rows, **extras}
    for name, value in values.items():
        if check:
            if not same_json(read_json(folder / name), value):
                raise ValueError("Stale report: " + str(folder / name))
        else:
            write_json(folder / name, value)
    agent = folder if kind == "agent" else other_folder
    functional = other_folder if kind == "agent" else folder
    manifest = read_json(agent / "manifest.json")
    config = manifest["config"]
    provider = {"chatgpt": "OpenAI", "kimi_api_key": "Kimi"}.get(config.get("authentication"), "DeepSeek")
    authentication = manifest.get("authentication_method")
    access = {"chatgpt": " (ChatGPT account)", "api_key": " (API key)"}.get(authentication, "")
    version = manifest["codex_version"].removeprefix("codex-cli ")
    condition = f"Codex CLI {version} with {provider} `{config['model']}`, {config['reasoning_effort']} reasoning effort{access}."
    condition += ' Formal specification: ' + ('visible' if manifest.get('formal_specification_visible', False) else 'hidden') + '; acceptance cases: private.'
    command = f"py -3 -B evaluation/report.py --platform {platform} --check"
    if dataset_directory:
        command += f' --dataset-directory "{Path(dataset_directory).as_posix()}"'
    if agent != condition_dir(platform) / "agent" or functional != condition_dir(platform) / "functional":
        command += f' --agent-directory "{agent.relative_to(ROOT).as_posix()}" --functional-directory "{functional.relative_to(ROOT).as_posix()}"'
        if kind == "agent" and not (functional / "manifest.json").exists():
            command += " --group agent"
    report = render(platform, kind, summary, rows, Path(os.path.relpath(other_folder / "report.md", folder)).as_posix(),
                    condition, command, functional_available=(functional / "manifest.json").exists())
    if check:
        assert (folder / "report.md").read_text(encoding="utf-8") == report
    else:
        (folder / "report.md").write_text(report, encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=["codesys", "tia-portal", "all"], default="all")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--group", choices=["agent", "functional", "all"], default="all")
    parser.add_argument("--agent-directory", type=Path)
    parser.add_argument("--functional-directory", type=Path)
    parser.add_argument("--dataset-directory", type=Path,
                        help="Use archived dataset files whose hashes match the generation manifest")
    args = parser.parse_args()
    if args.platform == "all" and (args.agent_directory or args.functional_directory):
        parser.error("Select one platform when supplying result directories")
    platforms = ["codesys", "tia-portal"] if args.platform == "all" else [args.platform]
    for platform in platforms:
        root = condition_dir(platform)
        agent = ROOT / args.agent_directory if args.agent_directory else root / "agent"
        functional = ROOT / args.functional_directory if args.functional_directory else root / "functional"
        if args.group in ("agent", "all"):
            export(agent, platform, "agent", agent_data(platform, agent, args.dataset_directory), args.check, functional, args.dataset_directory)
        if args.group in ("functional", "all"):
            export(functional, platform, "functional", functional_data(platform, agent, functional), args.check, agent, args.dataset_directory)
        print(platform + ": " + args.group + " evidence verified")


if __name__ == "__main__":
    main()
