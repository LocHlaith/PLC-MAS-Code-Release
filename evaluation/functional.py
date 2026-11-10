"""Build deterministic scan tests and execute unchanged ST in CODESYS simulation."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import math
import os
import re
import shutil
import time
from pathlib import Path

from run import ROOT, execute, now, read_json, sha256, write_json


@contextmanager
def simulator_lock():
    """Serialize simulator use across test runners on this Windows host."""
    import msvcrt

    lock_path = Path(os.environ["LOCALAPPDATA"]) / "PLC-MAS/runtime/simulator.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        while True:
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.5)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


class Case:
    """A fresh FB instance; assignments persist until the next explicit change."""

    def __init__(self, case_id, declarations="", bindings=""):
        self.id = case_id
        self.declarations = declarations
        self.bindings = bindings
        self.steps = []

    def step(self, inputs=None, expected=None, repeat=1, before="", checks=()):
        if repeat < 1:
            raise ValueError("A step requires at least one invocation")
        self.steps.append(
            dict(
                inputs=inputs or {},
                expected=expected or {},
                repeat=repeat,
                before=before,
                checks=list(checks),
            )
        )
        return self


def literal(value):
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(value)


def numeric_assertion(expression, expected, index, tia=False):
    """Emit the two numeric-erratum checks without arithmetic on nonfinite data."""
    kind = expected.get("kind")
    if (expected.get("erratum"), kind) not in {("E001", "REAL"), ("E002", "LREAL")}:
        raise ValueError("Unknown numeric assertion")
    reference = float(expected["value"])
    if not math.isfinite(reference):
        raise ValueError("Numeric assertions require a finite reference literal")
    number = expected["value"]
    if "." not in number and "e" not in number.lower():
        number += ".0"
    reference_literal = "LREAL#" + number
    word, mask = ("DWORD", "7F800000") if kind == "REAL" else ("LWORD", "7FF0000000000000")
    value, bits = f"numeric{index:04}_value", f"numeric{index:04}_bits"
    prefix = "#" if tia else ""
    declarations = [f"{value} : {kind};"]
    statements = [f"{prefix}{value} := {expression};"]
    if tia:
        declarations.append(f"{bits} AT {value} : {word};")
        raw = prefix + bits
    else:
        declarations.append(f"{bits} : POINTER TO {word};")
        statements.append(f"{bits} := ADR({value});")
        raw = bits + "^"
    value = prefix + value
    passed = f"{prefix}testPassed[{index}]"
    statements.append(f"IF ({raw} AND {word}#16#{mask}) <> {word}#16#{mask} THEN")
    if kind == "REAL":
        tolerance = dict(absolute=1e-4, relative=1e-6)
        comparison = (f"ABS(REAL_TO_LREAL({value}) - {reference_literal}) <= "
                      f"LREAL#1.0E-4 + LREAL#1.0E-6 * ABS({reference_literal})")
        statements.append(f"    {passed} := {comparison};")
    else:
        tolerance = 1e-6
        comparison = f"ABS({value} - {reference_literal}) <= LREAL#1.0E-6"
        # Opposite huge finite values could overflow their subtraction. Such
        # a value cannot be within this absolute tolerance in the first place.
        if abs(reference) > tolerance:
            opposite = "<" if reference > 0 else ">"
            statements += [f"    IF {value} {opposite} LREAL#0.0 THEN",
                           f"        {passed} := FALSE;", "    ELSE",
                           f"        {passed} := {comparison};", "    END_IF;"]
        else:
            statements.append(f"    {passed} := {comparison};")
    infinity = expected.get("infinity_bits")
    if infinity is not None and (kind != "REAL" or infinity not in (0x7f800000, 0xff800000)):
        raise ValueError("Only an eligible signed binary32 infinity can be allowed")
    special = f"{raw} = DWORD#16#{infinity:08X}" if infinity is not None else "FALSE"
    statements += ["ELSE", f"    {passed} := {special};", "END_IF;"]
    return dict(declarations=declarations, statements=statements, bits=raw,
                actual_type=word, tolerance=tolerance)


def build_program(entry, cases):
    checks, declarations, bodies = [], [], []
    max_tick = 0
    for index, case in enumerate(cases, 1):
        fb = "subject%d" % index

        # $ denotes this case's instance; @ denotes case-local external storage.
        def expand(value):
            return str(value).replace("$", fb).replace("@", "local%d_" % index)

        declarations += [fb + " : " + entry + ";", expand(case.declarations)]
        tick = 1
        parts = ["CASE testTick OF"]
        for step in case.steps:
            end = tick + step["repeat"] - 1
            parts.append(("%d" % tick if tick == end else "%d..%d" % (tick, end)) + ":")
            parts.append(expand(step["before"]))
            parts.extend(
                f"{fb}.{name} := {expand(literal(value))};"
                for name, value in step["inputs"].items()
            )
            parts.append(f"{fb}({expand(case.bindings)});")
            assertions = [(f"$.{name}", value) for name, value in step["expected"].items()]
            assertions += step["checks"]
            if assertions:
                parts.append("IF testTick = %d THEN" % end)
            for expression, expected in assertions:
                expression = expand(expression)
                number = len(checks) + 1
                if isinstance(expected, dict):
                    numeric = numeric_assertion(expression, expected, number)
                    declarations += numeric["declarations"]
                    checks.append(dict(case_id=case.id, tick=end, expression=expression,
                                       expected=expected, tolerance=numeric["tolerance"],
                                       numeric_erratum=expected["erratum"], actual_encoding=numeric["actual_type"]))
                    parts += numeric["statements"] + [
                        f"testExecuted[{number}] := TRUE;",
                        f"testActual[{number}] := TO_STRING({numeric['bits']});",
                    ]
                    continue
                expected = expand(literal(expected))
                # Numeric tolerances are explicit in the assertion expression.
                tolerance = (
                    1e-6 if re.fullmatch(r"-?\d+\.\d+(e[+-]?\d+)?", expected, re.I) else None
                )
                checks.append(
                    dict(
                        case_id=case.id,
                        tick=end,
                        expression=expression,
                        expected=expected,
                        tolerance=tolerance,
                    )
                )
                comparison = (
                    f"ABS(({expression}) - ({expected})) <= 1.0E-6"
                    if tolerance
                    else f"({expression}) = ({expected})"
                )
                parts += [
                    f"testPassed[{number}] := {comparison};",
                    f"testExecuted[{number}] := TRUE;",
                    f"testActual[{number}] := TO_STRING({expression});",
                ]
            if assertions:
                parts.append("END_IF;")
            tick = end + 1
        parts.append("END_CASE;")
        max_tick = max(max_tick, tick - 1)
        bodies.append("\n".join(parts))
    if not checks:
        raise ValueError("No assertions were defined")
    declaration = (
        "PROGRAM PLC_PRG\nVAR\n"
        + "\n".join(declarations)
        + f"\ntestTick : DINT;\ntestDone : BOOL;\n"
        f"testPassed : ARRAY[1..{len(checks)}] OF BOOL;\n"
        f"testExecuted : ARRAY[1..{len(checks)}] OF BOOL;\n"
        f"testActual : ARRAY[1..{len(checks)}] OF STRING(100);\nEND_VAR"
    )
    implementation = (
        "IF NOT testDone THEN\ntestTick := testTick + 1;\n"
        + "\n".join(bodies)
        + f"\nIF testTick >= {max_tick} THEN testDone := TRUE; END_IF;\nEND_IF;"
    )
    return dict(
        declaration=declaration,
        implementation=implementation,
        checks=checks,
        max_tick=max_tick,
        task_interval="t#10ms",
        runtime_timeout_seconds=max(60, max_tick * 0.03 + 30),
    )


def execute_suite(solution_path, output, config, cases, *, include_errata=True):
    started_at = now()
    output.mkdir(parents=True, exist_ok=False)
    solution = read_json(solution_path)
    program = build_program(solution["entry_point"], cases)
    errata = sorted({c['numeric_erratum'] for c in program['checks'] if 'numeric_erratum' in c})
    if not include_errata and errata:
        raise ValueError("Erratum assertions cannot be labeled as frozen 2.0")
    program.update(contract_profile='current' if include_errata else 'frozen-2.0',
                   specification_version='2.0.1' if errata else '2.0', numeric_errata=errata)
    template = ROOT / config["codesys_template"]
    shutil.copyfile(template, output / "template.project")
    adapter = output / "execute_tests.py"
    shutil.copyfile(ROOT / "evaluation/codesys/execute_tests.py", adapter)
    request = dict(
        program,
        solution=str(solution_path.resolve()),
        template=str((output / "template.project").resolve()),
        project=str((output / "test.project").resolve()),
        adapter_sha256=sha256(adapter),
    )
    write_json(output / "request.json", request)
    (output / "test.st").write_text(
        program["declaration"] + "\n" + program["implementation"], encoding="utf-8"
    )
    env = os.environ.copy()
    env.pop("DEEPSEEK_API_KEY", None)
    env["PLC_MAS_TEST_REQUEST"] = str((output / "request.json").resolve())
    env["PLC_MAS_TEST_RESULT"] = str((output / "result.json").resolve())
    args = (
        '"'
        + config["codesys_executable"]
        + '" --profile="'
        + config["codesys_profile"]
        + '" --noUI --culture=en --runscript="'
        + str(adapter.resolve())
        + '"'
    )
    with simulator_lock():
        process = execute(
            args,
            ROOT,
            env,
            output / "stdout.log",
            output / "stderr.log",
            config["compiler_timeout_seconds"] + program["runtime_timeout_seconds"],
        )
    result = (
        read_json(output / "result.json")
        if (output / "result.json").exists()
        else {"status": "infrastructure_error"}
    )
    result.update(
        started_at=started_at, finished_at=now(),
        process=process,
        contract_profile=program['contract_profile'], specification_version=program['specification_version'],
        numeric_errata=program['numeric_errata'],
        solution_sha256=sha256(solution_path),
        adapter_sha256=request["adapter_sha256"],
        template_sha256=sha256(template),
        request_sha256=sha256(output / "request.json"),
    )
    if process["status"] != "completed":
        result["status"] = "infrastructure_error"
    result["cases"] = []
    for case in cases:
        observed = [c for c in result.get("checks", []) if c["case_id"] == case.id]
        status = "not_assessed"
        if result["status"] == "completed" and observed and all(c["executed"] for c in observed):
            status = "pass" if all(c["passed"] for c in observed) else "fail"
        result["cases"].append(dict(id=case.id, status=status, assertions=len(observed)))
    write_json(output / "result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--tasks")
    parser.add_argument("--contract-profile", choices=("current", "frozen-2.0"), default="current")
    parser.add_argument("--allow-partial", action="store_true",
                        help="Assess saved candidates from a stopped generation run")
    args = parser.parse_args()
    include_errata = args.contract_profile == 'current'
    from functional_cases import cases_for
    from layout import artifact_dir

    source = ROOT / args.run
    manifest = read_json(source / "manifest.json")
    if manifest["status"] != "completed" and not (args.allow_partial and manifest["status"] == "failed"):
        raise ValueError("Complete the generation run before starting functional evaluation")
    output = ROOT / args.output
    output.mkdir(parents=True, exist_ok=False)
    ids = args.tasks.split(",") if args.tasks else manifest["task_ids"]
    metadata = dict(
        started_at=now(), status="running", role="evaluation",
        source_run=source.relative_to(ROOT).as_posix(),
        generation_manifest_sha256=sha256(source / "manifest.json"),
        generation_status=manifest["status"],
        contract_profile=args.contract_profile,
        numeric_errata=[e for key, e in [('CP-008', 'E001'), ('CP-009', 'E002')]
                        if include_errata and key in ids],
        task_ids=ids,
        files={
            name: sha256(ROOT / name)
            for name in [
                "evaluation/functional.py",
                "evaluation/functional_cases.py",
                "datasets/curation/additional_cases.py",
                "evaluation/codesys/execute_tests.py",
            ]
        },
    )
    for name in metadata["files"]:
        target = output / "sources" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    write_json(output / "manifest.json", metadata)
    results = []
    tasks = {task["id"]: task for collection in manifest["config"]["collections"]
             for task in read_json(ROOT / "datasets" / collection / "tasks.json")}
    for task_id in ids:
        record_path = source / task_id / "result.json"
        if record_path.exists():
            record = read_json(record_path)
        elif args.allow_partial:
            # A stopped run can leave an unrecorded but already compiled attempt.
            attempts = []
            for directory in sorted((source / task_id).glob("attempt-*")):
                native = directory / "codesys/result.json"
                if native.exists() and read_json(native).get("status") == "pass":
                    attempts.append(dict(attempt=int(directory.name.split("-")[-1]),
                                         compile=read_json(native)))
            record = dict(attempts=attempts, tests=tasks[task_id]["formal_specification"]["test_cases"])
        else:
            raise FileNotFoundError(record_path)
        successful = [a for a in record["attempts"] if a.get("compile", {}).get("status") == "pass"]
        if not successful:
            result = dict(
                status="no_compiled_candidate",
                cases=[dict(id=t["id"], status="not_assessed") for t in record["tests"]],
            )
            write_json(output / task_id / "result.json", result)
        else:
            solution = (
                artifact_dir(source / task_id, successful[-1]) / "solution.json"
            )
            cases = cases_for(task_id, read_json(solution), include_errata=include_errata)
            if [c.id for c in cases] != [t["id"] for t in record["tests"]]:
                raise ValueError("Test case IDs differ from the dataset: " + task_id)
            try:
                result = execute_suite(solution, output / task_id, manifest["config"], cases,
                                       include_errata=include_errata)
            except Exception as error:
                result = dict(status="infrastructure_error", error=str(error),
                              solution_sha256=sha256(solution),
                              cases=[dict(id=case.id, status="not_assessed") for case in cases])
                write_json(output / task_id / "result.json", result)
        results.append(dict(task_id=task_id, status=result["status"], cases=result["cases"]))
        write_json(output / "summary.json", dict(tasks=results))
        print(task_id, result["status"], [c["status"] for c in result["cases"]], flush=True)
    metadata.update(status="completed", finished_at=now())
    write_json(output / "manifest.json", metadata)


if __name__ == "__main__":
    main()
