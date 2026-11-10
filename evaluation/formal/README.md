# Fixed-contract verification engine

The engine prepares a PLC candidate and a selected task contract, checks immutable inputs, runs the configured native backend and packages its evidence. `native.py` invokes PLCverif; `decomposed.py` handles explicit proof obligations; `sat_induction.py` supports the recorded induction checks. `runtime.scl` supplies the modeled execution support.

`blind.py` exports an isolated candidate-verification workspace containing the supplied program, public properties, common engine and proof-construction instructions. It excludes reference solutions, solved proof packages and private tests from that workspace. The formal agent invokes this interface after retaining a candidate. See `agents/codex-st-formal-v1/README.md` for role coordination and source correspondence.

`cases/` contains evaluator reference packages used to qualify interfaces and test the engine. They are not generation input. Two small historical packages under `evaluation/results/reference/formal/reference-v21/` exercise regression checks that reject using a proof for a different contract version. They remain distinct from the current reported candidate evidence in `evaluation/evidence/formal/`.

The selected candidate packages retain original source, contract, SCL binding, proof plan, native model/log archive and written review where available. Native, source-review and combined assessments are separate. A proof result transfers to the original source only under its recorded correspondence argument and assumptions.

Use Python 3.12 or later for the native workflow and configure tools as described under `third_party/`. `python -m evaluation.formal --help` lists preparation, execution, reporting and evidence-packaging commands. New jobs use fresh directories and a fixed contract.
