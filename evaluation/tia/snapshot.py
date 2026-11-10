"""Read native Openness snapshots without treating missing evidence as a pass."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def snapshot_values(path):
    root = ET.parse(path).getroot()
    blocks = [e for e in root.iter() if local_name(e.tag) == "SW.Blocks.InterfaceSnapshot"]
    if len(blocks) != 1:
        raise ValueError("Expected one native DB snapshot")
    attributes = next(e for e in blocks[0] if local_name(e.tag) == "AttributeList")
    name = next(e.text for e in attributes if local_name(e.tag) == "Name")
    if name != "PLC_MAS_TestDB":
        raise ValueError("Snapshot belongs to a different DB")
    containers = [e for e in attributes.iter() if local_name(e.tag) == "SnapshotValues"]
    if len(containers) != 1:
        raise ValueError("Missing or ambiguous actual-value snapshot")
    values = {}
    for value in containers[0]:
        if local_name(value.tag) != "Value":
            continue
        if value.attrib.get("Type") == "Section":
            continue
        key = value.attrib["Path"]
        if key in values:
            raise ValueError("Duplicate observation: " + key)
        values[key] = dict(value=(value.text or "").strip(), type=value.attrib["Type"])
    return values


def observe_bool(values, name):
    row = values[name]
    if row["type"].lower() != "bool" or row["value"].upper() not in {"TRUE", "FALSE"}:
        raise ValueError("Expected native Boolean observation: " + name)
    return row["value"].upper() == "TRUE"


def read_result(path, plan):
    values = snapshot_values(path)
    if "run_id" in plan:
        raw = values["testRunId"]["value"]
        if raw not in {plan["run_id"], "'" + plan["run_id"] + "'"}:
            raise ValueError("Snapshot does not belong to this execution")
    if not observe_bool(values, "testDone"):
        raise ValueError("Native test has not completed")
    tick = int(values["testTick"]["value"])
    if tick != plan["max_tick"]:
        raise ValueError("Native invocation count differs from the shared plan")
    checks = []
    for index, checkpoint in enumerate(plan["checks"], 1):
        observed = values[f"actual{index:04}"]
        if observed["type"].lower() != checkpoint["actual_type"].lower():
            raise ValueError("Native observation type differs from the test plan")
        checks.append({
            **checkpoint,
            "executed": observe_bool(values, f"testExecuted[{index}]"),
            "passed": observe_bool(values, f"testPassed[{index}]"),
            "actual": observed["value"],
        })
    cases = []
    for case_id in plan["case_ids"]:
        rows = [c for c in checks if c["case_id"] == case_id]
        status = "not_assessed"
        if rows and all(c["executed"] for c in rows):
            status = "pass" if all(c["passed"] for c in rows) else "fail"
        cases.append(dict(id=case_id, status=status, assertions=len(rows)))
    return dict(status="completed", observed_tick=tick, checks=checks, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = read_result(args.snapshot, json.loads(args.plan.read_text(encoding="utf-8-sig")))
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
