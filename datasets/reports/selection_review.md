# Source screening and overlap review

## Selection decisions

The source pool supports PLC-specific tasks with inspectable interfaces. Selected records are traceable to pinned JSONL lines. The curated collections use 38 distinct upstream rows; several tasks combine two rows and some rows support more than one task. Source rows are not independent samples once adapted into related tasks.

The following decisions prevent straightforward duplication of the public question bank:

| AutoPLC competition record | Public counterpart | Decision |
| --- | --- | --- |
| FB_BottleProcessing | CP-001 | Do not add another filling-line version |
| BitEdgeDetector | CP-002 | Do not add another DWORD edge detector |
| AlarmProcess | CP-003 | Do not copy the two-alarm task; LP-004 is a smaller resettable cooling-demand primitive with one output state |
| MultiPumpCtrl | CP-007 | Exclude another multi-pump priority-selection task |
| AIConvert | CP-008 | Exclude another batch analog-conversion task |
| FloatingAverage | CP-009 | Use a median window for LP-006, with different replacement and order-statistic behavior |
| TempCtrl | CP-010 | Exclude another temperature-protection scenario |
| FB_ProductionLineControl | CP-011 | Exclude the three-station forward/reverse scenario |
| MaterialMixing | CP-015 | Exclude another three-material batching task |
| FlexibleProduction | CP-016 | Exclude another station-route sequence task |
| FB_RecipeManager | CP-017 | Exclude another recipe CRUD task |
| FIFO | CP-018 | Exclude another generic FIFO; PC-012 instead specifies stable priority dispatch with unique IDs |
| MechanicalArm | CP-019 | Exclude another mechanical-arm mode controller |
| ProductionControl | CP-020 | Exclude another five-station weighing/firing line |

These similarities establish content overlap with the distributed benchmark, not the historical origin of the supplied course questions.

## Defects and portability changes

| Inspected source | Issue or mismatch | Curated treatment |
| --- | --- | --- |
| OSCAT DEBOUNCE, ACTUATOR_PUMP, TANK_LEVEL | Stateful descriptions labeled FUNCTION in the distributed records | Use explicit FUNCTION_BLOCK contracts with initialized state |
| OSCAT _ARRAY_MEDIAN | Description uses size in bytes, interface description says elements; in-place sorting changes input | LP-006 removes pointer/size inputs and sorts a private copy of a five-item history |
| LGF_RampCI | Vendor-specific cyclic-OB input and multiple interacting modes | LP-010 uses three latched segments and exact ticks |
| LGF_Integration | System-time access and unit dependence | LP-009 fixes litres/second, a 10 ms interval and pause-history invalidation |
| LGF_NonLinearInterpolation | Original text explicitly omits parameter validation | LP-014 validates every adjacent abscissa and clamps outside endpoints |
| Competition LightsControl | A 1 Hz description also specifies one second off and one second on | PC-014 distinguishes 0.5 Hz and 1 Hz with exact half-period counts |
| Agents4PLC FB_MonitorStartStop | Written behavior mutates ON_OFF while it is declared as input | Exclude that row; PC-002 uses the separate TOGGLE_OUTPUT row and a proper output state |
| Agents4PLC agents4plc_23 | Independent active-low direction requests can command both directions | PC-006 defines active-high requests, conflict inhibition and break-before-make timing |
| Agents4PLC F_CollectInput | Combined collection and downstream expression program increases unrelated scope | PC-005 extracts only the four-frame input collection contract |
| LGF_ActDeactDevice | Hardware IDs and Siemens device-management calls | PC-015 defines an abstract command/feedback handshake with explicit timeout and reset behavior |

## Related tasks retained deliberately

The largest lexical-similarity pairs are listed in [validation.json](validation.json). Their shared terms were reviewed at requirement level:

- **PC-007 and PC-011:** both allocate storage, but one manages nine Boolean shelf slots while the other manages a two-dimensional bay with identity uniqueness and explicit validation precedence.
- **LP-005 and PC-004:** both track extrema; the second additionally models node validity, event sampling, invalid-observation counting and counter saturation.
- **PC-008 and PC-015:** both use timed states, but one latches a route and coordinates travel/unloading while the other negotiates device activation/deactivation with health feedback.
- **PC-011 and PC-012:** both track unique IDs, but the former selects spatial slots and the latter dispatches by priority with stable ties.
- **LP-005 and LP-006:** both accept sampled measurements; one maintains extrema over all accepted history and the other computes a median over the most recent five values.

Related tasks are useful for decomposing capability coverage but must not be treated as independent evidence of source-generalization. Shared source references and behavior families should be grouped if a later study constructs held-out partitions.

## Review corrections

The final requirement pass clarified that LP-010 accepts a start while paused, assigns its initial point, and only then freezes advancement. It also restricted the high-priority deactivation transition in PC-015 to states 0, 1 and 2 so repeated deactivation requests cannot reset its existing timeout. These corrections are included in the released prompts.

All per-task review statements describe requirements inspection. No physical plant, CODESYS compiler, generated ST solution or model checker was used to certify the tasks in this release.
