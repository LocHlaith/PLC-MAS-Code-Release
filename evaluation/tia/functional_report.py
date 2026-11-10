"""Audit candidate identity, checkpoint coverage and native TIA snapshots."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import ROOT, read_json, sha256, write_json
from tia.functional import summarize
from tia.snapshot import read_result


def _contained_file(folder, path):
    path = Path(path).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError("Source or qualification snapshot is outside the functional directory")
    return path


def _provenance_snapshot(folder, entry):
    if not isinstance(entry, dict) or not isinstance(entry.get("snapshot"), str):
        raise ValueError("Malformed task provenance snapshot")
    relative = Path(entry["snapshot"])
    if relative.anchor:
        raise ValueError("Task provenance snapshots must use repository-relative paths")
    path = _contained_file(folder, ROOT / relative)
    if not path.is_file() or sha256(path) != entry.get("sha256"):
        raise ValueError("Task provenance snapshot changed: " + str(relative))
    return path


def _check_task_provenance(folder, manifest):
    if "task_sources" not in manifest and "task_qualifications" not in manifest:
        return
    ids = set(manifest["task_ids"])
    sources, qualifications = manifest.get("task_sources"), manifest.get("task_qualifications")
    if (not isinstance(sources, dict) or not isinstance(qualifications, dict)
            or set(sources) != ids or set(qualifications) != ids):
        raise ValueError("Task source and qualification provenance must cover every planned task")
    bridge_name = "evaluation/tia/StandardBridge.cs"
    for task_id in manifest["task_ids"]:
        bundle = sources[task_id]
        if not isinstance(bundle, dict) or bridge_name not in bundle:
            raise ValueError("Task source provenance has no native bridge: " + task_id)
        for name, entry in bundle.items():
            if not isinstance(name, str) or not name:
                raise ValueError("Malformed task source name: " + task_id)
            _provenance_snapshot(folder, entry)
        qualification = read_json(_provenance_snapshot(folder, qualifications[task_id]))
        if (qualification.get("status") != "pass"
                or qualification.get("bridge_sha256") != manifest["bridge_sha256"]):
            raise ValueError("Task execution uses an unqualified native bridge: " + task_id)
        if qualification.get("bridge_source_sha256") != bundle[bridge_name]["sha256"]:
            raise ValueError("Task qualification differs from its archived bridge source: " + task_id)


def _host_generation_failure(result):
    if result.get("phase") != "host_generation":
        return False
    if (result.get("status") != "infrastructure_error"
            or not isinstance(result.get("error"), str) or not result["error"].strip()
            or result.get("checks") != []
            or any(case.get("status") != "not_assessed" for case in result["cases"])):
        raise ValueError("Host-generation failure must contain an error and remain wholly unassessed")
    return True


def audit(folder):
    folder = Path(folder).resolve()
    manifest = read_json(folder / "manifest.json")
    generation = ROOT / manifest["source_run"]
    if sha256(generation / "manifest.json") != manifest["generation_manifest_sha256"]:
        raise ValueError("Generation manifest changed")
    for name, fingerprint in manifest["files"].items():
        if sha256(_contained_file(folder, folder / "sources" / name)) != fingerprint:
            raise ValueError("Archived evaluator source changed: " + name)
    if sha256(_contained_file(folder, folder / "qualification.json")) != manifest["qualification_sha256"]:
        raise ValueError("Qualification record changed")
    qualification = read_json(folder / "qualification.json")
    if qualification["status"] != "pass" or qualification["bridge_sha256"] != manifest["bridge_sha256"]:
        raise ValueError("Execution uses an unqualified native bridge")
    if qualification["bridge_source_sha256"] != manifest["files"]["evaluation/tia/StandardBridge.cs"]:
        raise ValueError("Qualified bridge source differs from the archived execution source")
    _check_task_provenance(folder, manifest)
    rows, task_export, planning = [], [], []
    planned_cases = 0
    for task_id in manifest["task_ids"]:
        original = read_json(generation / task_id / "result.json")
        planned_cases += len(original["tests"])
        planning.append(dict(task_id=task_id, collection=original["collection"], difficulty=original["difficulty"], cases=len(original["tests"])))
        path = folder / task_id / "result.json"
        if not path.exists():
            continue
        result = read_json(path)
        attempts = [a for a in original["attempts"] if a.get("compile", {}).get("status") == "pass"]
        host_failure = _host_generation_failure(result)
        if host_failure and not attempts:
            raise ValueError("Host-generation failure requires the original compiled candidate")
        if attempts:
            selected = attempts[-1]
            candidate = generation / task_id / f"attempt-{selected['attempt']:02d}" / "solution.json"
            expected = selected["compile"]["solution_sha256"]
            if sha256(candidate) != expected or result["solution_sha256"] != expected:
                raise ValueError("Functional candidate differs from the original final artifact: " + task_id)
            if host_failure:
                if "bridge_sha256" in result and result["bridge_sha256"] != manifest["bridge_sha256"]:
                    raise ValueError("Native bridge changed within the run")
            else:
                plan = read_json(folder / task_id / "plan.json")
                if plan["source_sha256"] != sha256(folder / task_id / "test.scl"):
                    raise ValueError("Native test source changed: " + task_id)
                if result["request_sha256"] != sha256(folder / task_id / "request.json"):
                    raise ValueError("Native execution request changed: " + task_id)
                if result["bridge_sha256"] != manifest["bridge_sha256"]:
                    raise ValueError("Native bridge changed within the run")
                if result["status"] == "completed":
                    native = read_json(folder / task_id / "native.json")
                    if native["status"] != "completed" or native["download_errors"] != 0 or native["online_state"] != "Online":
                        raise ValueError("Missing successful native download/online evidence")
                    request = read_json(folder / task_id / "request.json")
                    if native["hardware_errors"] != 0 or native["compiler_errors"] != 0:
                        raise ValueError("Native completion has compiler errors")
                    if native["generated_objects"] != request["expected_generated_objects"]:
                        raise ValueError("Native generated-object count differs from the complete test host")
                    if result["process"]["status"] != "completed" or result["process"]["exit_code"] != 0:
                        raise ValueError("Native process did not complete")
                    snapshot = folder / task_id / result["snapshot"]
                    if sha256(snapshot) != result["snapshot_sha256"]:
                        raise ValueError("Native snapshot changed")
                    observed = read_result(snapshot, plan)
                    if observed["cases"] != result["cases"] or observed["checks"] != result["checks"]:
                        raise ValueError("Saved case outcomes differ from the native snapshot")
        if [c["id"] for c in result["cases"]] != [c["id"] for c in original["tests"]]:
            raise ValueError("Case selection differs from the dataset")
        row = dict(task_id=task_id, collection=original["collection"], difficulty=original["difficulty"],
                   status=result["status"], cases=result["cases"])
        rows.append(row)
        task_export.append(dict(**row, solution_sha256=result.get("solution_sha256"),
                                assertions_executed=sum(c["executed"] for c in result.get("checks", [])),
                                assertions_passed=sum(c["executed"] and c["passed"] for c in result.get("checks", [])),
                                failed_assertions=[c for c in result.get("checks", []) if c["executed"] and not c["passed"]]))
    complete = manifest["status"] == "completed" and len(rows) == len(manifest["task_ids"])
    summary = summarize(rows, len(manifest["task_ids"]), planned_cases, complete)
    summary["status"] = manifest["status"]
    summary["assertions_executed"] = sum(r["assertions_executed"] for r in task_export)
    summary["assertions_passed"] = sum(r["assertions_passed"] for r in task_export)
    for field in ["collection", "difficulty"]:
        groups = {}
        for label in sorted({row[field] for row in planning}):
            selected = [row for row in planning if row[field] == label]
            observed = [row for row in rows if row[field] == label]
            measured = summarize(observed, len(selected), sum(row["cases"] for row in selected), len(observed) == len(selected))
            measured.pop("tasks")
            groups[label] = measured
        summary["by_" + field] = groups
    return manifest, summary, task_export
