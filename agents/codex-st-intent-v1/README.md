# Intent clarification

`codex-st-intent-v1` extends Compiler context with source-based behavior planning and one bounded clarification round. The planner identifies interpretations and distinguishing input sequences before a fresh coder generates Structured Text. The compiler interface and two-repair limit are inherited.

## Planning and answers

`planning.py`, `interface.py` and the JSON schemas validate the planner's output. `prompts/evidence.md` asks for eight behavior dimensions, source excerpts, competing readings and distinguishing sequences. Source matching establishes that an excerpt exists, while semantic entailment remains a separate question. Invalid plans retain their recorded fallback behavior.

`clarification.py` routes at most three questions through the fixed answer bank in `evaluation/clarifications/`. Each reply is bounded to 600 characters. Both experimental conditions hide the formal document. The unanswered condition receives unavailable replies; the answered condition receives selected natural-language contract clauses. The answer router is deterministic, not another model agent.

The pair shares the identical pre-answer plan and questions. Each condition invokes a fresh coder and never receives the other condition's candidate. `audit.py` checks input projection, paired-plan identity, disclosure hashes and candidate provenance. Clarification delivery does not establish correct use of an answer.

## Run a pair

Configure local tool and authentication paths as described in the root README. CODESYS configurations are under `configs/`; TIA configurations are under `tia/configs/`. Run the no-answer condition first, then supply that completed planner source to its answered partner. Use fresh output directories.

```powershell
py -3 -B agents/codex-st-intent-v1/runner.py --config agents/codex-st-intent-v1/configs/no-answer-gpt-6.1-sol.json --preflight
py -3 -B agents/codex-st-intent-v1/runner.py --config agents/codex-st-intent-v1/configs/no-answer-gpt-6.1-sol.json --run-id generation
```

The answered invocation uses its matching `answered-*.json` configuration and `--planning-source` pointing to the completed no-answer generation directory. `experiment.py` and the launchers manage complete pairs; `runner.py --help` lists options. `parent-lock.json` identifies the inherited implementation in this package, with distribution adaptations recorded in `evaluation/package-adaptations.json`.

Historical comparisons are available in `evaluation/analysis/data/results.json`, `clarifications.csv` and the evidence index. Resource accounting allocates a reused planner to each condition but counts its execution once when summing a pair. The statistical analysis preserves that dependence.
