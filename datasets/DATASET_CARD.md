# Dataset card

## Intended use

**PLC-MAS task collections, version 2.0, 3 November 2026.** The unit of evaluation is one PLC programming requirement with its public interface, private predicate-LTL specification and private test procedures. The release contains 20 supplied tasks and 30 adapted or synthesized tasks. Its intended use is comparative ST-generation evaluation under a fixed target platform and a shared task set.

The supplied collection is a fixed anchor. The two curated collections provide complementary capability coverage. All 50 tasks are evaluation tasks; there is no training/development/test partition in this release. A future experiment should use the same task version and prompt contents for every compared configuration. Record the prompt hash together with the task ID.

## Collection design

The primary distinction is **computational primitives versus equipment/process coordination**. This separates two different kinds of correctness obligation:

| Dimension | PLC Library Primitives | PLC Process Coordination |
| --- | --- | --- |
| Main object | Values, encodings, sample histories and numerical trajectories | Equipment states, commands, inventory and shared resources |
| Core obligation | Correct transformation, boundary handling and bounded local state | Correct interaction, ordering, priorities, interruption and completion |
| Representative tasks | Gray decoding, CRC, median filtering, totalization, calibration | Conveyor routing, tank refill, drive reversal, resource arbitration, device handshake |
| State and timing | Present where required by the primitive | Common because interactions extend across scans |
| Typical error | Overflow, off-by-one indexing, wrong units, incorrect endpoint handling | Conflicting commands, stale requests, premature completion, missed interruption |

Assignment follows the main behavioral obligation, not the presence of a timer or a particular source. For example, LP-010 generates an abstract numeric trajectory and therefore remains a primitive even though it has phases. PC-005 captures field-input frames for a device diagnostic workflow; PC-004 interprets node health and latency, while LP-005 only records generic extrema. These boundary cases make the operational definition explicit.

The split is a project design choice informed by the task breadth in [Agents4PLC](../references/catalog.md#agents4plc), the library and competition benchmarks released by [AutoPLC](../references/catalog.md#autoplc), and the behavioral checks discussed in the [literature review](../references/review.md).

The split supports reporting performance on computational building blocks and process coordination separately. Source family and difficulty remain additional analysis variables because they can be confounded with this split. Generalization and overlap are discussed below.

## Construction

The source pool consists of four public AutoPLC benchmark snapshots: OSCAT (718 records), LGF (151), competition (45), and Agents4PLC (23). These are **937 source records**, not 937 newly reviewed evaluation tasks. The snapshots share one distributing repository; OSCAT and LGF originate in function-library ecosystems, while the other two have task-benchmark origins. The precise delivery route is recorded in the [source register](sources/README.md).

Construction proceeded as follows:

1. Read the course requirements and all 20 supplied questions, including interfaces and custom record definitions. Preserve them as the public collection.
2. Screen source names and descriptions for PLC relevance, source traceability, feasible ST implementation and complementary capabilities. Select 38 distinct upstream records for detailed use. Do not treat library documentation as a ready-to-run CODESYS evaluation.
3. Extract a bounded behavior or combine related behaviors into a standalone task. Preserve exact source identifiers and line locations; record the nature of each change.
4. Rewrite interfaces using explicit IEC-style types, bounded arrays and named outputs. Remove source-specific hardware calls, pointer-size assumptions and undeclared external state where they are unnecessary to the selected behavior.
5. Preserve design parameters in the question. Derive initialization, edge history, reset priority, invalid-input handling, command conflicts and time boundaries in the evaluator contract; record the engineering basis and competing interpretations.
6. Inspect the question and contract together, retain illustrative cases as private tests, and validate source preservation, public/private exports and deterministic regeneration.

The final set contains 21 `adapted` and 9 `synthesized` tasks. Adaptation extracts, restricts, or extends a source behavior. Synthesis combines source behaviors or redesigns a requirement; the label describes construction rather than algorithmic novelty. Both retain source lineage. The [curation report](reports/curation_review.md) records changes and requirements-review observations.

Examples of substantive changes include defining CRC reflection and initialization in LP-008, handling pause gaps explicitly in LP-009, resolving the upstream median size-unit ambiguity in LP-006, and correcting the contradictory blink-frequency description in PC-014. PC-006 replaces independent motor-direction outputs with mutual exclusion and a fully specified dead time. These edits change the evaluation contract and are disclosed rather than presented as faithful reproductions of upstream tasks.

## Diversity and difficulty

| Collection | Tasks | Easy | Medium | Hard | Distinct primary families |
| --- | ---: | ---: | ---: | ---: | ---: |
| Course Public Tasks | 20 | 6 | 8 | 6 | 13 |
| PLC Library Primitives | 15 | 5 | 5 | 5 | 9 |
| PLC Process Coordination | 15 | 3 | 6 | 6 | 9 |

The 30 curated tasks cover 18 distinct primary families. Examples include encoding, numerical dynamics, text parsing, communication integrity, material handling, equipment control and scheduling. Multi-label tags capture additional requirements such as arrays, resets, edge detection, timing and saturation. The complete counts are in [coverage.json](reports/coverage.json).

Difficulty labels for the public collection are inherited. Curated labels use a requirements-based rubric:

- **Easy:** direct Boolean/bitwise transformation or a small finite-state rule with few interacting conditions.
- **Medium:** bounded history, indexing, command arbitration or one principal timing/state mechanism with explicit edge cases.
- **Hard:** multiple interacting time/state rules, nontrivial numerical or parsing conventions, transactional identity constraints, or sequence-dependent completion and failure behavior.

Difficulty is an ordinal judgment based on requirements. A parser or CRC task can be hard without controlling several devices; a small process indicator can be easy despite having state. The unequal distributions call for difficulty-stratified results when comparing collections.

## PLC context

Primitive tasks represent functions commonly needed around control programs: decoding field registers, checking frame integrity, processing measurements and forming bounded commands. Coordination tasks represent field feedback, operator events, interlocks, handshakes, inventory and shared-resource decisions. Every task supplies a concrete operational context.

The curated tasks evaluate control logic with typed interfaces, finite inputs, bounded collections, deterministic error behavior, and a synthetic 10 ms scan period. Vendor communication setup, plant dynamics, hardware configuration, and library installation lie outside the task contracts.

## Source overlap and model exposure

No exact duplicate prompt occurs among the 50 tasks. The validation report also lists the highest lexical similarities after removing the shared execution-contract text. This is an audit aid, not proof of semantic independence. The [screening and overlap review](reports/selection_review.md) documents source overlaps and retained related-task pairs.

The source benchmarks are public, and some course tasks overlap the AutoPLC competition subset. Exposure during model pretraining is unknown even after rewording or composition. The collections share source families and are not statistically independent. A source-independent holdout would need to group related records and behavior families before assigning partitions.

During generation, expose only the question, interface, public invocation environment and compiler feedback. The three `agent.jsonl` exports use an explicit public-field allowlist. Full task archives, formal semantics, interpretation notes, test procedures and source snapshots remain private. The runner disables shell, image and memory tools and rejects attempts that report tool activity. This changes the tool-access condition and must be recorded in comparisons. The [evaluation literature review](../references/review.md) discusses separation of repair context and assessment.

## Validation and limitations

The dataset validator checks structure, exact public-prompt preservation, source locations and hashes, and regeneration consistency. The archived PDF comparison found equal normalized character inventories for all 20 supplied tasks. It does not establish text-order or semantic equality. [PREPROCESSING.md](PREPROCESSING.md) describes the comparison and the available evidence.

All 50 tasks have LTL contracts over defined predicates and ten manual test designs, for 500 cases. Each evaluator package records the preferred interpretation and remaining design choices. An immutable question may support more than one reasonable recovery or arbitration policy; the local contract identifies the one used for assessment. The shared [specification semantics](FORMAL_SPECIFICATIONS.md) defines scan observations, state history, timing and numeric comparisons. The validator checks outer LTL syntax, property dictionaries, numbered requirement references, test records and package hashes. It does not prove satisfiability or predicate correctness. The concrete CODESYS adapter for CP-018's generic interface requires platform qualification.

Release 2.0 rewrites all 30 curated questions as engineering requests, retaining interfaces and numerical design choices. Algorithmic recurrences and acceptance examples move to private evaluator material. All 50 contracts have a separate interpretation review. The supplied PDF, JSON and 20 extracted prompts retain their source bytes. Authoring and semantic inspection used model assistance; no independent human approval is recorded. Course-contract revisions allow optional reset-time FIFO clearing, preserve the specified terminal drain state, and require fresh operator commands where stale commands would advance a process. The IPv4 contract retains bounded decimal octets and records the alternative interpretation of zero padding.

Compare identical public inputs and evaluator revisions across conditions. No generation, native execution or model-checking run has been performed for this release. The [requirements audit](reports/requirements_audit.md) maps the retained dataset artifacts to the assignment.

## Maintenance and attribution

IDs are stable within this release. Requirements or interface changes should update the version and prompt hash while retaining a change record. Regenerate all views from their editable inputs and rerun validation. Keep source snapshots and their license notice with the provenance records. Attribution and upstream-license scope are described in [sources/README.md](sources/README.md).
