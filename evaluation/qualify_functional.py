"""Qualify native CODESYS execution with positive and negative controls."""

import argparse
from copy import deepcopy

from functional import Case, execute_suite
from run import ROOT, compile_solution, read_json, sha256, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="evaluation/qualification/codesys/functional")
    args = parser.parse_args()
    root = ROOT / args.output
    root.mkdir(parents=True, exist_ok=False)
    config = read_json(ROOT / "evaluation/config.codesys.deepseek-v4-pro.json")
    fixture = dict(
        entry_point="FB_EnvironmentProbe",
        duts=[],
        notes="Independent environment qualification.",
        pous=[
            dict(
                name="FB_EnvironmentProbe",
                kind="function_block",
                declaration="FUNCTION_BLOCK FB_EnvironmentProbe\nVAR_INPUT\nSignal : BOOL;\nEND_VAR\nVAR_OUTPUT\nLength : INT;\nEdge : BOOL;\nElapsed : LTIME;\nEND_VAR\nVAR\nTrigger : R_TRIG;\nEND_VAR",
                implementation="Length := LEN('abc'); Trigger(CLK := Signal); Edge := Trigger.Q; Elapsed := LTIME#500H;",
            )
        ],
    )
    write_json(root / "standard/solution.json", fixture)
    outcomes = {}
    outcomes["compiler"] = compile_solution(
        root / "standard/solution.json", root / "standard/compiler", config
    )["status"]
    case = (
        Case("T01")
        .step(dict(Signal=True), dict(Length=3, Edge=True, Elapsed="LTIME#500H"))
        .step(dict(Signal=False), dict(Edge=False))
    )
    result = execute_suite(
        root / "standard/solution.json", root / "standard/execution", config, [case]
    )
    outcomes["execution"] = result["cases"][0]["status"]
    outcomes["task_interval"] = [task["interval"] for task in result["tasks"]]
    mutant = deepcopy(fixture)
    mutant["pous"][0]["implementation"] = "Length := 0; Edge := FALSE; Elapsed := LTIME#0S;"
    write_json(root / "mutant/solution.json", mutant)
    result = execute_suite(root / "mutant/solution.json", root / "mutant/execution", config, [case])
    outcomes["mutant"] = result["cases"][0]["status"]
    invalid = deepcopy(fixture)
    invalid["pous"][0]["implementation"] = "Length := UNDECLARED_TEST_SYMBOL;"
    write_json(root / "invalid/solution.json", invalid)
    result = execute_suite(
        root / "invalid/solution.json", root / "invalid/execution", config, [case]
    )
    outcomes["invalid"] = result["status"]
    expected = dict(
        compiler="pass",
        execution="pass",
        mutant="fail",
        invalid="harness_compile_error",
        task_interval=["t#10ms"],
    )
    write_json(
        root / "qualification.json",
        dict(
            status="pass" if outcomes == expected else "fail", outcomes=outcomes, expected=expected,
            config=config, template_sha256=sha256(ROOT / config["codesys_template"])
        ),
    )
    print(outcomes, flush=True)
    assert outcomes == expected


if __name__ == "__main__":
    main()
