"""Qualify a locally built standard-PLCSIM bridge using retained native fixtures."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from functional import simulator_lock
from run import ROOT, execute, now, read_json, runtime_directory, sha256, write_json
from tia.functional import keep_awake
from tia.snapshot import read_result


def credentials_file(path):
    """Create private Windows-account-bound credentials once; reuse for this CPU."""
    path = path.resolve()
    if path == ROOT or ROOT in path.parents:
        raise ValueError("Keep private runtime credentials outside the publishable project")
    if path.exists():
        if not path.stat().st_size:
            raise ValueError("Runtime credential file is empty")
        return
    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_ubyte))]
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    protect = crypt.CryptProtectData
    protect.argtypes = [ctypes.POINTER(Blob), ctypes.c_wchar_p, ctypes.c_void_p,
                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Blob)]
    protect.restype = ctypes.c_int
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    payload = json.dumps(dict(full_access="Plc9!" + secrets.token_hex(12),
                              master_secret="Cfg7!" + secrets.token_hex(12))).encode("utf-8")
    buffer = ctypes.create_string_buffer(payload)
    plain = Blob(len(payload), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    encrypted = Blob()
    if not protect(ctypes.byref(plain), None, None, None, None, 0, ctypes.byref(encrypted)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(ctypes.string_at(encrypted.data, encrypted.size))
    finally:
        ctypes.memset(buffer, 0, len(buffer))
        kernel.LocalFree(ctypes.cast(encrypted.data, ctypes.c_void_p))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bridge", required=True, type=Path)
    parser.add_argument("--credentials-file", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--config", type=Path, default=ROOT / "evaluation/config.tia-portal.deepseek-v4-pro.json")
    parser.add_argument("--fixtures", type=Path, default=ROOT / "evaluation/qualification/tia-portal/functional")
    args = parser.parse_args()
    credentials_file(args.credentials_file)
    config = read_json(args.config)
    output = (ROOT / args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    bridge_hash = sha256(args.bridge)
    record = dict(status="running", started_at=now(), role="qualification",
                  bridge_sha256=bridge_hash, bridge_source_sha256=sha256(ROOT / "evaluation/tia/StandardBridge.cs"),
                  controls=[], characterized_limitations=[dict(instruction="MOVE_BLK_VARIANT", unsupported="BOOL source", hex_ret_val="16#8154")])
    for relative in ["evaluation/tia/qualify_functional.py", "evaluation/tia/StandardBridge.cs",
                     "evaluation/tia/snapshot.py", "evaluation/tia/functional.py", "evaluation/run.py"]:
        archived = output / "sources" / relative
        archived.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, archived)
    write_json(output / "qualification.json", record)
    controls = [("positive", ["pass"]), ("mutant", ["fail"]), ("invalid", "harness_compile_error"),
                ("binding-move-characterization", ["fail", "pass", "pass"]), ("binding-bool", ["pass"])]
    for name, expected in controls:
        target = output / name
        target.mkdir()
        fixture = args.fixtures / name
        plan = read_json(fixture / "plan.json")
        previous = plan["run_id"]
        token = str(uuid.uuid4())
        source = (fixture / "test.scl").read_text(encoding="utf-8-sig")
        if source.count(previous) != 1 or source.count("run_" + previous.replace("-", "")) != 1:
            raise ValueError("Unexpected retained control structure")
        source = source.replace(previous, token).replace("run_" + previous.replace("-", ""), "run_" + token.replace("-", ""))
        source_path = target / "test.scl"
        source_path.write_text(source, encoding="utf-8-sig", newline="\n")
        plan.update(run_id=token, source_sha256=sha256(source_path))
        write_json(target / "plan.json", plan)
        cache = ROOT.parent / "log/tia-runtime"
        cache.mkdir(parents=True, exist_ok=True)
        environment = os.environ.copy()
        environment.pop("DEEPSEEK_API_KEY", None)
        environment.pop("KIMI_API_KEY", None)
        with simulator_lock(), runtime_directory(cache) as working:
            template = ROOT / config["tia_template"]
            shutil.copytree(template.parent, working / "template")
            request = read_json(fixture / "request.json")
            request.update(template=str(working / "template" / template.name), project_directory=str(working / "project"),
                           source=str(source_path.resolve()), credentials_file=str(args.credentials_file.resolve()))
            write_json(target / "request.json", request)
            process = execute([str(args.bridge.resolve()), config["tia_api_directory"], str((target / "request.json").resolve()),
                               str((target / "native.json").resolve())], ROOT, environment,
                              target / "stdout.log", target / "stderr.log", 240)
        native = read_json(target / "native.json") if (target / "native.json").exists() else dict(status="infrastructure_error")
        actual = native["status"]
        observations = None
        if process["status"] != "completed" or process["exit_code"] != 0:
            actual = "infrastructure_error"
        elif actual == "completed":
            observations = read_result(Path(native["last_snapshot"]), plan)
            write_json(target / "execution.json", observations)
            actual = [case["status"] for case in observations["cases"]]
        passed = actual == expected
        if name == "binding-move-characterization" and observations:
            rejection = [c for c in observations["checks"] if c["case_id"] == "T01" and c["expression"].endswith(".ReturnCode")]
            passed = passed and len(rejection) == 1 and rejection[0]["actual"] == "-32428"
        if sha256(args.bridge) != bridge_hash:
            raise ValueError("Native executable changed during qualification")
        record["controls"].append(dict(name=name, status="pass" if passed else "fail", expected=expected, actual=actual, process=process))
        write_json(output / "qualification.json", record)
        print(name, actual, flush=True)
        if not passed:
            break
    record.update(status="pass" if len(record["controls"]) == len(controls) and all(c["status"] == "pass" for c in record["controls"]) else "fail",
                  finished_at=now(),
                  files={path.relative_to(output).as_posix(): sha256(path) for path in sorted(output.rglob("*"))
                         if path.is_file() and path.name != "qualification.json"})
    write_json(output / "qualification.json", record)
    if record["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    with keep_awake():
        main()
