# LTL specifications

Release 2.0 gives each of the 50 tasks a preferred predicate-LTL contract, an interpretation record and ten manual test designs. This document and the `evaluation/` packages are evaluator-only. The editable definitions are formal_specs.py (`curation/formal_specs.py`) and interpretations.py (`curation/interpretations.py`). Generation uses the separate question and invocation environment (`EXECUTION_CONTRACT.md`).

## Interpretation method

Read the question and interface first. Preserve explicit signal polarity, numeric bounds, priorities and ownership rules. Resolve omitted details using the purpose of the device: acknowledgments represent distinct operator events, submitted jobs keep their identity, rejected transactions preserve inventory, and interlocks withdraw incompatible commands. Wording and enumeration order supply secondary evidence. Numeric policy parameters, status codes, allocation order and device-specific deadlines remain explicit in the curated questions.

Each review records the supporting wording, preferred behavior, a competing reading and the reason for preferring one. Some immutable course questions still leave genuine design choices, including pump tie order, moving-window resizing, recipe-request arbitration and terminal drain behavior. Their selected policies are stated beside the affected contract. Assessment against these policies measures agreement with the selected engineering interpretation; it does not establish that every alternative is unreasonable.

The vendor documentation describes [rising-edge detection](https://content.helpme-codesys.com/en/libs/Standard/3.5.18.0/Trigger/R_TRIG.html), [reset-dominant latching](https://content.helpme-codesys.com/en/libs/Standard/3.5.18.0/Bistable-Function-Blocks/RS.html) and [on-delay reset behavior](https://content.helpme-codesys.com/en/libs/Standard/3.5.18.0/Timer/TON.html). These support the underlying control patterns. Choosing them for an omitted requirement, and choosing a discrete clock convention, remain project inferences. The pages were consulted on 3 November 2026.

## Trace and scan semantics

A trace is an infinite sequence of invocation records. Record k contains inputs sampled for invocation k, caller-owned values at entry, outputs after that invocation, and specification observer values. Thus an immediate command uses the input and output in the same record. This agrees with the curated tasks' existing execution contract. It differs in indexing from an example that puts the input in one state and the resulting output in the next state; that example uses `X` for the same physical response.

`G p` requires p at every record; `X p` requires p at the next record; `F p` requires p at some current or future record; `p U q` requires q eventually and p at every earlier record. Boolean operators are `!`, `&`, `|`, `->`, and `<->`. These are ordinary infinite-trace LTL operators; see the [Spot temporal logic reference](https://spot.lre.epita.fr/tl.pdf), sections 1 and 2. Local observation and timing conventions are project choices.

Each task has the LTL contract `initial & G(p01) & ... & G(pNN)`. The dictionary gives each proposition a fixed predicate over the invocation record. For example, LP-001 defines `p01` as `MismatchCount = popcount((Actual XOR Expected) AND Mask)`, computed from the recorded inputs and outputs. Auxiliary definitions use substitution. Semicolons conjoin equations or guarded clauses at the enclosing parenthesis level. A top-level semicolon ends the preceding implication; use parentheses to group multiple consequences under one guard. `if ... then ... else ...` denotes a piecewise expression. Named local helpers such as `valid`, `op`, or `trip` are visible throughout that task's dictionary.

The dictionaries contain arithmetic, array, string and transition predicates. To use PLCverif or NuSMV, an adapter must encode these predicates, their data types and their observers in the tool's modeling language.

## State observers

`pre(v)` denotes the output or sampled input v in the preceding invocation. Before the first invocation it has the stated initial value. `v0` denotes the preceding value of an explicitly declared observer v. Observer lists and counters are mathematical specification state reconstructed from input history; an implementation need not expose these variables or use the same algorithm. `hold(v,...)` means each named post-value equals its previous value. `hold_entry(v,...)` uses the value supplied by the caller on entry to this invocation. `changed(mode)` is FALSE on the first invocation and subsequently compares the current input with its previous sampled value.

For every observed finite-typed value v and every value a in its domain, this shared axiom links consecutive records:

```text
G(value_v_is_a -> X(previous_v_is_a))
```

Here `value_v_is_a` is exactly the predicate v=a in record k, and `previous_v_is_a` is exactly pre(v)=a in record k+1. Both are encoded with the same finite type. The family over all values a expands to a finite conjunction. Array and record equalities are componentwise. Observer-state histories use the identical axiom with v0 in place of pre(v). Initial observer values are constrained by `initial`; a stateless task's `initial` is TRUE. Public IN_OUT storage keeps the caller's initial contents unless a specific reset rule changes them.

For every edge-sensitive Boolean input b, `rise(b) = b & !pre(b)`, with pre(b)=FALSE before the first invocation. The history axiom applies on **every** invocation, including reset, error, disabled and busy states. An edge consumed while blocked is not replayed later. Initial output values are pre-invocation values; the first normal invocation may immediately update them.

Output and observer transitions are described by the task's guarded rules and frame clauses. An observer component not assigned by an applicable rule holds its previous value. Encode the observer recurrences before checking outputs. Environmental assumptions constrain the input domain; the response predicates constrain outputs.

## Time and numeric predicates

The two curated collections retain their exact 10 ms period. Public tasks without a period input use the separately disclosed 10 ms evaluation convention when timing matters. CP-004 and CP-012 use the supplied positive `CycleTime`. Each dictionary specifies timer entry scans, equality boundaries, emergency priority and resets.

Finite sums, minima, cardinalities, indexing and bounded recurrences are mathematical predicate definitions. Bit arithmetic uses the stated width. `suffixN` keeps the last N list elements. `++` appends lists. `LTIME_MAX` is 2^63-1 nanoseconds. Observer arithmetic uses mathematical integers before stated saturation. Input type bounds and task-specific finite numeric domains apply. REAL/LREAL arithmetic predicates describe ideal arithmetic; concrete comparisons use tolerance 1e-4 + 1e-6*abs(expected) for REAL and absolute tolerance 1e-6 for LREAL in expected numeric outputs. Boolean thresholds, status codes, integers, timer decisions and exact discrete boundaries have no tolerance. Tests should use representable boundary inputs and must not reinterpret a strict inequality using tolerance.

## Coverage and tests

The specification includes initialization, normal response, persistence, arbitration, error handling, timing and completion where relevant. `G` over precise transition predicates constrains both prohibited actions and required responses, including progress when specified inputs occur. Response equations require the specified actions as well as interlocks. Completion of operator-dependent processes is conditional on their feedback: the filling line advances when the operator confirms the current stage.

Manual test procedures start from a fresh instance unless they explicitly continue a previous step. Unmentioned Boolean inputs are FALSE, numeric inputs zero, and arrays zero-filled; override these defaults to satisfy each task's valid-domain assumptions and the procedure's stated configuration. Separate requested rising edges with a FALSE invocation; held levels remain unchanged until the procedure changes them. Observe outputs after each invocation carrying an assertion. A repeated step checks its final invocation; explicit preceding steps check the scan before a timing boundary. A sequence named as one test may exercise several assertions.

Every task has ten private cases. T01..T03 retain the initial designs, with corrected expectations where the contract changed. T04..T10 come from additional_cases.py (`curation/additional_cases.py`). The same authored trace supplies the manual procedure and both platforms' executable test hosts. These traces cover numerical endpoints, rejected inputs, held commands, concurrent events, reset, state retention, circular storage and deadline feedback. They assign only public inputs and caller-owned storage; private controller state is never seeded to manufacture an unreachable situation.

## Revision and validation

Release 2.0 reviews all 50 interpretations. CP-001 and CP-011 use fresh operator acknowledgments; CP-007 requires a fresh start after stop. CP-014 uses bounded decimal octets, following the interface's 15-character remark, and documents the alternative reading of zero padding. CP-015 retains the specified terminal D-open state rather than adding a zero-level shutdown. CP-018 permits optional reset-time clearing of unused buffer storage. The native test definitions follow these contracts. Source question bytes remain unchanged.

The validator checks task/specification correspondence, nonempty predicate definitions, outer LTL syntax, property IDs, test procedures, requirement references for curated tasks, checksums, and deterministic regeneration. A separate validation test exercises rejection of malformed or missing specifications. Results and deliverable coverage appear in the requirements audit (`reports/requirements_audit.md`). The dataset card (`DATASET_CARD.md#validation-and-limitations`) states the validation scope and implementation dependencies.
