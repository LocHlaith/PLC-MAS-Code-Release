# Evaluation

The evaluation harness generates Structured Text, validates its artifact interface, invokes native compilation and assesses retained candidates with ten acceptance cases per task. CODESYS and TIA Portal use separate bindings of the same task requirements. The initial submission permits at most two compiler-guided repairs. Functional cases run after candidate retention and are not returned to the coder.

## Inspect historical observations

`analysis/data/results.json` contains 40 condition records and 1,880 task records. `analysis/data/conditions.csv` and `tasks.csv` provide tabular views. The primary metrics retain planned-task and planned-case denominators. `evidence/index.json` locates compact generation receipts, functional summaries and original candidate JSON bytes, connected by SHA-256. Each functional summary lists the ten case outcomes and assertion counts available in the retained record.

The formal table in `analysis/data/formal.csv` distinguishes native verdict, review, combined outcome and website status. `evidence/formal/` contains both CP-003 positive candidates and the CP-006 and CP-013 examples discussed in the report. Each example retains its original candidate, fixed contract, local binding, native result/archive, review where available and website record. A native lemma and a full source-level contract are distinct claims.

Run `py -3 -B evaluation/verify_package.py` to check package hashes and evidence joins. The analysis README gives the numerical reconstruction commands. These operations do not require PLC installations or provider access.

## New executions

Configure a local engineering installation in one of the `config.*.json` files. Model identifiers are `gpt-6.1-sol`, `deepseek-v4-pro` and `kimi-k3.1-pro`; reasoning levels are retained in the configurations. Set executable and authentication-cache paths before running preflight. Credential instructions are in `secrets/README.md`.

For a CODESYS condition, run compiler and functional controls into new directories.
Both qualification scripts read `evaluation/config.codesys.deepseek-v4-pro.json`
directly: configure its engineering paths even when generation uses another model.
Qualification itself makes no model-provider call.

```powershell
py -3 -B evaluation/qualify.py --output evaluation/qualification/codesys/compiler
py -3 -B evaluation/qualify_functional.py --output evaluation/qualification/codesys/functional
py -3 -B evaluation/run.py --config evaluation/config.codesys.gpt-6.1-sol.json --login
py -3 -B evaluation/run.py --config evaluation/config.codesys.gpt-6.1-sol.json --preflight
```

After qualification and authentication, the launcher accepts the selected configuration and a fresh run identifier:

```powershell
powershell -ExecutionPolicy Bypass -File evaluation/start.ps1 -Config evaluation/config.codesys.gpt-6.1-sol.json -RunId replication
```

Use `functional.py` on the new generation directory and `report.py` on the resulting generation/functional pair. TIA Portal uses `tia/Bridge.cs` for Openness compilation and `tia/StandardBridge.cs` for PLCSIM execution. Configure its local API installation, Openness access and runtime credentials, then qualify the corresponding adapters before launch. Runtime credentials remain in local DPAPI storage.

The retained compact observations support numerical reconstruction and source inspection. A fresh compiler/simulator/verifier run requires the local installation and newly generated qualification evidence. Tools such as the historical `closeout*.py` scripts operate on full batch archives produced by an execution, rather than on the compact evidence layout.

## Input and scoring rules

`run.py` selects public question text and invocation semantics. A visible-specification condition additionally receives defined formal fields and shared semantics; evaluator interpretations and test cases stay separate. Generation workspaces are isolated from the complete dataset and model tool access is disabled for planning/coding. The host writes artifacts and runs the compiler.

All-ten-case task success, planned-case pass rate and assessment coverage are separate metrics. Initial compilation uses original first submissions; final compilation includes permitted repairs. The statistical archive preserves numerical-contract revisions, original-versus-retained TIA accounting and separately labeled availability/exclusion sensitivities.
