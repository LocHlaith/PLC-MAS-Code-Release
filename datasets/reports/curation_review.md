# Curation and requirements review

This evaluator-only review records the preferred interpretation, competing reading and engineering basis for each question. Residual design choices are identified where the supplied text does not determine them.

## CP-001: Automated Filling Line Control

Sequence and named outputs preserved. The source does not fully specify simultaneous confirmations, held bottle detection at reset, or power-up actuator defaults.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-001.md).

Question basis: An operator confirms completion after each physical operation.

Preferred interpretation: Use a fresh confirmation edge in the active stage, switch off the completed actuator, and advance one stage per call.

Competing reading: Accept a button already held before its stage, or leave earlier actuators running.

Engineering reason: A past acknowledgment is not evidence that a later operation has finished. Stage ownership prevents stale confirmations and overlapping cleaning/filling commands.

Remaining convention: The source does not explicitly say edge-triggered. Fresh acknowledgments are the preferred operator-interaction design; stage-entry latency is an evaluation convention.

Source: `course_json`; locator: `/easy/0/en`.
Source: `course_pdf`; locator: `[1, 2]`.

## CP-002: Dual-Word Edge Detection

DWORD outputs and counts preserved. Previous-word initialization is not specified by the source; first-call edge behavior must be frozen before scoring.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-002.md).

Question basis: The FB reports per-bit rising and falling transitions every cycle.

Preferred interpretation: Remember the complete previous DWORD, initially zero; report transition masks, population counts and their Boolean reductions.

Competing reading: Treat any changed bit as rising, or suppress all transitions on the first invocation.

Engineering reason: Separate directional masks preserve the stated meaning of each output. Zero initialization is the conventional non-retained PLC starting state.

Remaining convention: A first-sample baseline is also a possible acquisition policy; zero history is the selected initialization convention.

Source: `course_json`; locator: `/easy/1/en`.
Source: `course_pdf`; locator: `[3]`.

## CP-003: Alarm Handling

Strict threshold comparisons and both error codes preserved. Alarm retention on invalid parameters, initialization and negative hysteresis are not fully specified.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-003.md).

Question basis: The source gives strict comparisons and says to exit on a parameter error.

Preferred interpretation: Retain alarm state at equality and during rejected configuration; report 8001 before 8002 and clear status after valid recovery.

Competing reading: Clear an active alarm when configuration becomes invalid, or change state at equality.

Engineering reason: The strict switching conditions leave a hold region. Skipping the calculation preserves its previous result instead of reporting an unestablished normal condition.

Remaining convention: Negative hysteresis is outside the evaluated domain; the supplied error rules do not define it.

Source: `course_json`; locator: `/easy/2/en`.
Source: `course_pdf`; locator: `[3, 4]`.

## CP-004: Jam Pump Debouncing and Runtime Maintenance

Active-low emergency contact, 500-hour maintenance threshold and invocation interval retained. Check accumulator type/range and timer alignment in the eventual platform profile.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-004.md).

Question basis: Runtime uses the actual invocation interval; emergency stop clears incomplete qualification.

Preferred interpretation: Require fresh continuous viscosity qualification after a stop, accumulate only enabled runtime, and keep maintenance informational.

Competing reading: Reuse pre-stop debounce credit, wrap accumulated hours, or stop the pump at the maintenance threshold.

Engineering reason: Requalification avoids stale permissives; saturating diagnostic time preserves its monotonic maintenance meaning. The source explicitly separates maintenance from permission.

Remaining convention: Clearing completed qualification as well as incomplete timing is a conservative restart policy; the source only explicitly names incomplete timing.

Source: `course_json`; locator: `/easy/3/en`.
Source: `course_pdf`; locator: `[4, 5]`.

## CP-005: Weld Gap Alarm and Startup Inhibition

Five-second startup inhibition and emergency-stop priority retained. Whether startup time advances during an emergency stop is not explicitly stated.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-005.md).

Question basis: The inhibition indicates five seconds since power-up, not motor acceleration.

Preferred interpretation: Advance power-up age during an emergency stop while suppressing the alarm and clearing debounce history.

Competing reading: Restart or pause the power-up interval on each emergency stop.

Engineering reason: Time since power-up and permission to monitor are distinct quantities. A stop cannot make the equipment newly powered up.

Remaining convention: The first monitoring invocation is fixed by the evaluation clock; the wording alone does not select a scan-index convention.

Source: `course_json`; locator: `/easy/4/en`.
Source: `course_pdf`; locator: `[5, 6]`.

## CP-006: Aeration Blower Delayed Start

Five-second continuous-demand condition and rising run-transition count retained. UINT counter overflow is unspecified.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-006.md).

Question basis: The delay requires continuous demand and the counter records actual starts.

Preferred interpretation: Reset the delay on demand loss or emergency stop and increment a saturating count on each output rising transition.

Competing reading: Accumulate disconnected demand intervals or count a held run command repeatedly.

Engineering reason: Interrupted demand has not met a continuous delay. Start counts represent events and should not become small again through integer wraparound.

Remaining convention: UINT saturation is the selected diagnostic overflow policy; overflow behavior is not specified by the source.

Source: `course_json`; locator: `/easy/5/en`.
Source: `course_pdf`; locator: `[6, 7]`.

## CP-007: Multi-Pump Switching Control System

ST_Pump field definitions and higher-numeric-priority rule preserved. Equal-priority tie breaking, start/stop coincidence and mode-change behavior require a common evaluation convention.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-007.md).

Question basis: Start is a button, stop stops all pumps, and selections and priorities determine the running group.

Preferred interpretation: Latch a fresh start, give stop precedence, reevaluate selection while enabled, and resolve equal priorities by ascending index.

Competing reading: Restart from a held start after stop release, or choose an unstable set on equal priorities.

Engineering reason: An intentional restart and deterministic selection avoid unintended restart and arbitrary pump switching. Equal-priority ordering follows the stable array order.

Remaining convention: Live priority changes and lower-index ties are deterministic policies, not unique industrial rules. Rotation by accumulated runtime would require data absent from this interface.

Source: `course_json`; locator: `/medium/0/en`.
Source: `course_pdf`; locator: `[7]`.

## CP-008: Analog Batch Processing

Open-array lower bounds, ordinal pairing and ST_AnalogChannel definitions retained. Disabled-channel output retention, successful retVal and output values after error are not fully specified.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-008.md).

Question basis: Disabled channels are not converted; invalid channels skip conversion; configuration is read-only.

Preferred interpretation: Preserve caller-owned values on skipped channels, pair arrays by ordinal position, and apply the listed mode error before the limit error.

Competing reading: Zero skipped outputs, pair arrays by absolute index, or clamp raw input before scaling.

Engineering reason: Skipping a conversion leaves its destination alone. Ordinal pairing and scaling ranges are explicit; extra clamping changes the specified affine conversion.

Remaining convention: A successful retVal of zero and the listed validation order are selected status conventions.

Source: `course_json`; locator: `/medium/1/en`.
Source: `course_pdf`; locator: `[8, 9]`.

## CP-009: Calculate Moving Average

Window range 1..100 and the interface rule that cyclic mode ignores trigger are retained. Warm-up divisor, live window changes and reset-versus-sampling priority are not fully specified.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-009.md).

Question basis: Each new data point replaces the oldest; windowSizeReached distinguishes warm-up.

Preferred interpretation: Average available samples during warm-up, consume edges continuously, and clear history on reset, invalid size or a changed window size.

Competing reading: Treat missing samples as measured zeros, replay a trigger after reset, or reinterpret old history after resizing.

Engineering reason: Unmeasured values must not bias the mean. Reset abandons pending acquisition; restarting a changed window gives the full-window flag a coherent meaning.

Remaining convention: Preserving the newest history across a size change is also a reasonable design. Clearing it is the chosen reconfiguration policy and should be reported as such.

Source: `course_json`; locator: `/medium/2/en`.
Source: `course_pdf`; locator: `[10]`.

## CP-010: Temperature Logic Control

Five-second heating protection, three-second wait and sensor bounds retained. Equality with the setpoint and exact timer-boundary behavior are not fully specified.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-010.md).

Question basis: The heater switches below/above the setpoint, with continuous-on protection and a mandatory wait.

Preferred interpretation: Hold demand at equality, force off on sensor fault or protection, and measure cooling independently of continued heat demand.

Competing reading: Turn off at equality, pause the protection wait on sensor failure, or restart while protection is active.

Engineering reason: Only strict comparison events change the thermostat decision. The protection interval limits the actuator independently of the temperature controller.

Remaining convention: The prospective sixth-second command is suppressed after 500 on-scans. This exact discretization is a selected clock convention.

Source: `course_json`; locator: `/medium/3/en`.
Source: `course_pdf`; locator: `[11]`.

## CP-011: Automated Production Line Control

Three-station sequence and manual direction interlock retained. Mode transfer and same-call arrival/completion handling require a shared convention.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-011.md).

Question basis: Arrival stops the conveyor; the operator then confirms that processing is complete.

Preferred interpretation: Require a fresh station-button edge after arrival, stop both directions on conflicting manual commands, and abort travel on a mode transfer.

Competing reading: Reuse a button pressed during travel or select one direction arbitrarily when both are requested.

Engineering reason: Arrival and completion are different physical events. Requiring a new acknowledgment avoids moving an unprocessed part; a mode transfer withdraws the previous control authority.

Remaining convention: The one-call mode-transfer stop and sequence restart are selected transfer policies; the source does not specify recovery from a mid-route transfer.

Source: `course_json`; locator: `/medium/4/en`.
Source: `course_pdf`; locator: `[11, 12, 13]`.

## CP-012: Slab Thickness Alarm and Fault History

Five-entry newest-first history, 500 ms holding and invalid-signal override retained. Counter overflow and fault-edge rearming after invalidity require a common convention.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-012.md).

Question basis: Count rising valid faults, hold each triggered alarm, and cancel holding when validity is lost.

Preferred interpretation: Detect edges of valid AND fault, restart the hold for each such event, and keep the newest five timestamps with saturating diagnostics.

Competing reading: Count the raw fault while invalid, or resume a stale holding interval after signal loss.

Engineering reason: Only a valid observation can establish a fault. Restored validity with an asserted fault is a new valid-fault transition under that signal definition.

Remaining convention: Rearming on validity recovery and saturation are preferred observation policies; a plant might instead track physical fault identity across a signal outage.

Source: `course_json`; locator: `/medium/5/en`.
Source: `course_pdf`; locator: `[13, 14]`.

## CP-013: Office HVAC Multi-mode Energy-Saving Control

All four modes, thirty-second delay and setpoint offsets retained. Invalid mode values are outside the stated valid-mode domain.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-013.md).

Question basis: Occupancy and non-Night mode must remain true for the delay; only Auto uses energy saving.

Preferred interpretation: Reset timing on loss of either permissive, retain it across other mode changes, and compute the stated occupied/unoccupied offsets.

Competing reading: Restart the delay on every selector change or apply energy saving to all modes.

Engineering reason: A change between Auto, Comfort and Economy does not interrupt either stated timing condition. The source gives each adjustment directly.

Remaining convention: None beyond the shared execution profile.

Source: `course_json`; locator: `/medium/6/en`.
Source: `course_pdf`; locator: `[14, 15]`.

## CP-014: IPv4 Parsing with Format and Range Checks

Four-segment range checks and network byte order retained. Requirements do not explicitly limit digit count per segment, whereas the interface describes a valid address as at most 15 characters; long zero-padded segments need a shared convention. Invalid input and valid zero share the same output.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-014.md).

Question basis: Four decimal-digit segments with value 0..255; the interface description says a valid address needs at most 15 characters.

Preferred interpretation: Accept one to three decimal digits per octet, including leading zeros; reject signs, whitespace, missing segments, excessive padding and out-of-range values.

Competing reading: Accept arbitrarily padded decimal segments because their numeric values remain within range, or interpret leading zeros as octal.

Engineering reason: Bounded dotted-decimal octets fit the stated maximum address length and ordinary address-entry fields. The decimal-digit wording gives no basis for octal conversion.

Remaining convention: The numeric range alone does not bound leading zeros. The three-digit segment bound is the preferred engineering interpretation of the interface remark, rather than a logical consequence of the range alone.

Source: `course_json`; locator: `/medium/7/en`.
Source: `course_pdf`; locator: `[15]`.

## CP-015: Material Proportioning Process Control

Active-low stop, level transitions and two process modes retained. Drain completion, automatic restart after interruption and mode-transfer semantics are not fully specified.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-015.md).

Question basis: The sequence ends by opening D; no empty-level completion condition is specified.

Preferred interpretation: Use inclusive upward thresholds, latch the submitted recipe, and leave D open at terminal delivery until an abort or a fresh automatic start.

Competing reading: Invent a zero-level drain completion transition or silently change the recipe partway through a batch.

Engineering reason: The actuator state at the specified terminal action should persist unless another command changes it. A submitted batch recipe remains attached to that batch.

Remaining convention: Drain closure and automatic restart are absent from the source. Holding D is the minimal terminal interpretation; a physical drain-closure policy needs an additional requirement.

Source: `course_json`; locator: `/hard/0/en`.
Source: `course_pdf`; locator: `[16, 17]`.

## CP-016: Flexible Processing Control

Fixed eight-entry array, active length and final station 5 contract preserved. Repeated adjacent station entries, start-edge behavior and simultaneous station feedback need an evaluation convention.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-016.md).

Question basis: The part follows its process sequence and waits for the corresponding processing completion.

Preferred interpretation: Capture the route at start, use only the target sensor, and require a distinct completion event for each repeated station visit.

Competing reading: Reroute an in-flight part after an input edit or consume a held completion for several process entries.

Engineering reason: A route belongs to the submitted part. Two process entries require two operations, even when their station number is identical.

Remaining convention: None beyond the shared execution profile.

Source: `course_json`; locator: `/hard/1/en`.
Source: `course_pdf`; locator: `[17, 18]`.

## CP-017: Recipe Management System

ST_Recipe and all five status codes retained. Request-edge meaning, simultaneous CRUD priorities, zero-ID requests and success-flag duration remain unspecified.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-017.md).

Question basis: One recipeIn and one status serve four operations, listed as query, add, delete and modify.

Preferred interpretation: Treat requests as events; perform at most one transaction, using the listed order; clear per-call flags, preserve a previous query result on failure, and clear only the ID on deletion.

Competing reading: Execute multiple writes with a single ambiguous result, or repeatedly add a recipe while the request is held.

Engineering reason: Single-transaction admission keeps database updates and status atomic. The notes give a reproducible tie order, and deletion of only recipeID is explicit.

Remaining convention: Concurrent-operation precedence and the error for adding ID zero are not uniquely inferable. Listed-order arbitration and duplicate/invalid-ID code 8002 are explicit evaluator choices, not industrial standards.

Source: `course_json`; locator: `/hard/2/en`.
Source: `course_pdf`; locator: `[18, 19, 20]`.

## CP-018: FIFO First-In-First-Out Queue

Generic VARIANT buffer/item, actual capacity and reset priority retained. The concrete CODESYS generic-type representation and wrapper require platform qualification; no silent fixed-type substitution was made.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-018.md).

Question basis: Caller storage determines capacity/type; reset empties logical contents and need not overwrite data.

Preferred interpretation: Use a parametric circular FIFO, consume blocked edges, preserve item on rejected requests and preserve inactive storage.

Competing reading: Hard-code an INT array, use a fixed capacity, or expose private pointers as extra inputs.

Engineering reason: Those alternatives violate the supplied ownership and generic interface. Physical head/tail layout is an implementation detail.

Remaining convention: Reset-time clearing of unused buffer cells is allowed by the source. The preferred implementation preserves them, but that optional clearing must not be scored as a failure.

Source: `course_json`; locator: `/hard/3/en`.
Source: `course_pdf`; locator: `[20, 21]`.

## CP-019: Mechanical Arm Control

Four modes, active-low emergency stop and grip/release feedback retained. Conflicting manual commands, mode transfer and restart after emergency stop require an evaluation convention.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-019.md).

Question basis: Manual actions are held controls; single-step needs a new press; emergency stop stops all actions.

Preferred interpretation: Interlock opposing actions, gate each by its limit, consume Start edges, and require a new start at the home position after an automatic abort.

Competing reading: Resume a partially completed automatic motion merely because the emergency contact recovered.

Engineering reason: Recovery of a permissive is not an operator start. Requiring a known initial pose avoids advancing a sequence whose physical progress is no longer established.

Remaining convention: Abort-to-home restart is a selected recovery policy. The source does not provide homing outputs or specify how to recover a mid-cycle pose.

Source: `course_json`; locator: `/hard/4/en`.
Source: `course_pdf`; locator: `[21, 22, 23]`.

## CP-020: Production Control

Inclusive 100..200 acceptance range and 500..550 temperature mapping retained. Rejected-product removal, kick duration and mode-transfer behavior are not fully specified.

Changes: No changes to the supplied prompt. Added only external indexing and review metadata. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material.

Evaluation conventions and formal properties: [task package](../course_public/evaluation/CP-020.md).

Question basis: Qualified weight sets the later firing temperature; rejection has an output but no duration parameter.

Preferred interpretation: Capture accepted weight at completion, hold the resulting firing temperature, and keep rejection active until the weight-station sensor clears.

Competing reading: Continuously recalculate the temperature from an unrelated later reading or issue an arbitrary-duration rejection pulse.

Engineering reason: The firing setting belongs to the accepted product. Available removal feedback provides a completion condition without inventing a pulse duration.

Remaining convention: A pulse-operated ejector would need a pulse duration or device contract. Holding rejection and aborting on mode transfer are the selected device assumptions.

Source: `course_json`; locator: `/hard/5/en`.
Source: `course_pdf`; locator: `[24, 25]`.

## LP-001: Masked Equipment Status Comparator

Checked zero mask, all-bit disagreement and a mask that hides changed bits.

Changes: Combine masked comparison with a mismatch population count. Fix the width to DWORD and expose explicit outputs instead of a vendor return convention. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-001.md).

Question basis: Only selected equipment-status positions are compared.

Preferred interpretation: Mask the XOR and count the remaining bits; an empty comparison agrees.

Competing reading: Count unused differences or return a stale result for a zero mask.

Engineering reason: An unused contact cannot invalidate the selected status. A mismatch count of zero and agreement describe the same comparison.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_BinaryMaskCompare / line 2](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L2).
Source: [autoplc_lgf / LGF_BitCount / line 117](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L117).

## LP-002: Gray Encoder Position Decoder

Checked Width=1, Width=16, invalid widths, zero and the high unused bit.

Changes: Unify byte and DWORD conversion into a bounded WORD interface. Add unused-bit rejection and explicit error output. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-002.md).

Question basis: A selectable-width reflected Gray encoder produces an unsigned position.

Preferred interpretation: Validate width and unused bits, then decode the full reflected code.

Competing reading: Treat Gray as ordinary binary or silently discard high bits.

Engineering reason: Discarding unexpected register bits hides a malformed encoder reading; reflected Gray specifies a unique integer conversion.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_GrayToBinary / line 107](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L107).
Source: [autoplc_oscat / GRAY_TO_BYTE / line 403](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L403).

## LP-003: Signed Actuator Deadband

Checked symmetry, both exact boundaries and Band=0.

Changes: Use LREAL and define invalid-band behavior and equality at both limits. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-003.md).

Question basis: Only the correction outside the deadband is applied, without a step at the edge.

Preferred interpretation: Subtract the signed band width outside the interval and output zero inside it.

Competing reading: Pass through the entire original command once it crosses the threshold.

Engineering reason: Pass-through introduces the very step excluded by the actuator requirement. The continuous characteristic also fixes equality at zero.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_oscat / DEAD_BAND / line 298](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L298).

## LP-004: Resettable Cooling Demand Hysteresis

Checked strict comparisons, retained state inside the band and invalid configuration recovery.

Changes: Restrict the reversible generic source to cooling semantics. Add reset priority and invalid configuration handling. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-004.md).

Question basis: Cooling changes above the upper and below the lower limit.

Preferred interpretation: Retain demand inside the band and at equality; reset or invalid limits clear it.

Competing reading: Recompute demand from one threshold or switch at equality.

Engineering reason: Two strict switching events define hysteresis and leave the previous decision in force otherwise.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_oscat / HYST / line 419](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L419).

## LP-005: Sample-Gated Extrema Recorder

Checked first negative sample, held triggers, simultaneous reset and trigger, and first sample after reset.

Changes: Replace sampling on every call with rising-edge sampling. Define empty history explicitly without using a numeric sentinel. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-005.md).

Question basis: Sample announces a newly accepted measurement; reset leaves nothing pending.

Preferred interpretation: Use one sample per edge, consume an edge during reset, and seed both extrema from the first accepted value.

Competing reading: Count each held scan or retain zero as an extrema sentinel after a first nonzero sample.

Engineering reason: An event is not an acquisition enable. Only measured values belong in the statistics; Valid distinguishes empty history.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_StoreMinMax / line 4](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L4).

## LP-006: Five-Sample Median Filter

Checked even warm-up, duplicate values and oldest-value replacement after sorting.

Changes: Replace an arbitrary pointer and in-place sort with a fixed rolling window. Resolve the source size-in-bytes versus size-in-elements inconsistency by removing the size argument. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-006.md).

Question basis: A rolling median uses available measurements and preserves acquisition order.

Preferred interpretation: Average the middle pair for even warm-up counts and replace the oldest acquired sample when full.

Competing reading: Pad with zeros, choose an arbitrary middle element, or replace an element of the sorted order.

Engineering reason: The statistical median and rolling acquisition history determine the answer without prescribing an in-place sorting algorithm.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_oscat / _ARRAY_MEDIAN / line 614](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L614).

## LP-007: Asymmetric Setpoint Slew Limiter

Checked asymmetric rates, target clamping, no overshoot, invalid-rate hold and reset priority.

Changes: Remove the second-order acceleration profile. Use a fixed 10 ms invocation and positive rates in both directions. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-007.md).

Question basis: A bounded speed demand approaches its request at a rate per second.

Preferred interpretation: Convert rates using 0.01 seconds, clamp the target and stop at it without overshoot.

Competing reading: Apply the rate per scan or oscillate across the target with fixed-size steps.

Engineering reason: Units determine the increment; approaching a setpoint means settling there. Disable preserves the held demand and reset explicitly clears it.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_oscat / SRAMP / line 543](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L543).

## LP-008: Bounded CRC-16 Frame Checksum

Checked empty input, maximum length, overlength and a standard check vector.

Changes: Fix all CRC conventions instead of exposing ambiguous polynomial parameters. Use a bounded input array and a non-mutating interface. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-008.md).

Question basis: The frame format fixes polynomial, initial register, bit order and final operation.

Preferred interpretation: Apply the stated 16-bit recurrence to the active prefix; an empty payload leaves the initial register.

Competing reading: Use a reflected CRC variant, process inactive bytes or use zero initialization.

Engineering reason: CRC variants are protocol choices and therefore remain explicit in the question. The implementation algorithm can be derived from those parameters.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_CalcCRC16 / line 7](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L7).

## LP-009: Pause-Aware Flow Totalizer

Checked trapezoidal arithmetic, pause gaps, invalid samples and reset versus enable.

Changes: Replace CPU-time queries with a fixed 10 ms sample interval. Specify pause, restart, units and overflow behavior. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-009.md).

Question basis: Only intervals bounded by consecutive accepted measurements are integrated.

Preferred interpretation: Prime history without adding volume, use the trapezoid between successive valid samples, and discard continuity after a pause or rejected interval.

Competing reading: Bridge a disabled gap or assume a missing sample had zero flow.

Engineering reason: Neither missing measurement has been accepted; counting that interval would invent transferred volume.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_Integration / line 75](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L75).
Source: [autoplc_oscat / INTEGRATE / line 428](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L428).

## LP-010: Three-Segment Timed Setpoint Profile

Checked one-tick segments, exact boundaries, paused start and ignored edits during a run.

Changes: Reduce the source to three latched segments. Remove vendor interrupt-OB types and define endpoint, pause and start-scan timing. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-010.md).

Question basis: Start submits one profile; pause suspends progress and completion remains available.

Preferred interpretation: Capture configuration at acceptance, present its first point, advance only on later unpaused scans and latch completion.

Competing reading: Apply live configuration edits, charge time before the initial point is presented, or pulse Done for one scan.

Engineering reason: A submitted job has stable identity and timing. Pause stops its clock, not its admission, and a retained result supports a slower caller.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_RampCI / line 25](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L25).

## LP-011: Selectable Byte-Order Register Assembly

Checked zero, high bit and all-ones values independently of host byte order.

Changes: Combine fixed byte assembly/splitting concepts into a selectable wire-order operation. Avoid host-memory reinterpretation. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-011.md).

Question basis: Bytes arrive in a declared wire order and the register is unsigned.

Preferred interpretation: Assemble all 32 bits by position without altering caller storage.

Competing reading: Use host byte order or sign-extend individual bytes.

Engineering reason: Wire representation is independent of host memory layout. Unsigned assembly preserves the high bit.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_MergeBytesToDWord / line 66](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L66).
Source: [autoplc_lgf / LGF_SplitDWordToBytes / line 126](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L126).

## LP-012: Strict Signed Setpoint Parser

Checked both signed limits, long digit sequences, sign-only and trailing whitespace.

Changes: Replace a broad DINT conversion with a strict, bounded INT contract. Specify accepted grammar, leading zeros and safe overflow checking. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-012.md).

Question basis: The entire HMI field must be an integer; partial conversion is excluded.

Preferred interpretation: Consume every character, permit the optional sign and leading zeros, and reject range overflow before arithmetic wraps.

Competing reading: Accept a numeric prefix, ignore surrounding spaces or allow an intermediate overflow.

Engineering reason: An HMI validation result must describe the entered field, not a convenient prefix. The numeric domain explicitly includes -32768.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_StringToInt / line 27](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L27).

## LP-013: Fixed-Bin Inspection Histogram

Checked conservation of counts, the inclusive final endpoint and ignored inactive array entries.

Changes: Replace generated class widths and plotting data with fixed process bins. Remove in-place sorting and define all boundary memberships. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-013.md).

Question basis: A fresh batch summary accounts for every active measurement once.

Preferred interpretation: Clear counts each call, honor the displayed interval endpoints and ignore inactive array entries.

Competing reading: Accumulate across batches or count a boundary in two bins.

Engineering reason: The interface defines a disjoint partition. Count conservation follows from classifying each active observation exactly once.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_Histogram_DInt / line 32](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L32).

## LP-014: Validated Calibration Curve

Checked internal knots, non-monotonic Y, invalid unused segments and minimum spacing.

Changes: Add full table validation where the source explicitly omits it. Replace linear extrapolation with endpoint clamping and remove bypass modes. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-014.md).

Question basis: Use only a valid calibration table and clamp outside its range.

Preferred interpretation: Validate the whole table, interpolate between adjacent points and mark Clamped only strictly outside the endpoints.

Competing reading: Validate only the interval used by the current reading or mark an exact endpoint as clamped.

Engineering reason: A table-level configuration error is independent of the present sensor reading; an endpoint is a calibrated point.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_NonLinearInterpolation / line 150](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L150).

## LP-015: Validated Packed-BCD Batch Number

Checked all-zero, all-nine and invalid nibbles in each position.

Changes: Extend byte BCD to a four-digit WORD. Define rejection of non-decimal nibbles instead of relying on conversion behavior. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../library_primitives/evaluation/LP-015.md).

Question basis: The complete reading is four packed decimal thumbwheel digits.

Preferred interpretation: Validate every nibble, decode decimal place values and reject any digit A..F.

Competing reading: Ignore an invalid leading nibble or interpret the WORD as an ordinary binary integer.

Engineering reason: Every thumbwheel contributes a decimal digit, including a leading position; no digit can represent a hexadecimal letter.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_oscat / BCDC_TO_INT / line 217](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L217).

## PC-001: Cell Permissive Diagnostic Panel

Checked contact polarity, multiple open contacts and recovery without a latch.

Changes: Combine source polarity conversion and Boolean gating. Add ordered diagnostic selection and explicit run gating. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-001.md).

Question basis: A diagnostic panel reports the contact chain; restart authorization belongs to its caller.

Preferred interpretation: Use active-low stop indications, AND the healthy contacts and gate the current request without a latch.

Competing reading: Add restart memory or choose a changing fault index while the same contacts remain open.

Engineering reason: The panel supplies a current permissive, while the external controller owns restart. The lowest-index display is an explicit diagnostic convention.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_agents4plc / FB_Estop_Processor / line 5](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/agents4plc.jsonl#L5).
Source: [autoplc_agents4plc / LED_Control / line 9](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/agents4plc.jsonl#L9).

## PC-002: Maintenance Request Toggle

Checked held buttons, loss of permissive, and release/repress after recovery.

Changes: Add availability gating, reset and blocked-edge consumption. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-002.md).

Question basis: The operator presses once to request and again to withdraw; unavailable presses are discarded.

Preferred interpretation: Toggle on fresh presses and clear on reset or lost availability, consuming blocked edges.

Competing reading: Toggle every scan or replay a held press when availability returns.

Engineering reason: One gesture denotes one change. Restoring availability is not a new gesture.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_agents4plc / TOGGLE_OUTPUT / line 11](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/agents4plc.jsonl#L11).

## PC-003: Five-Pattern Service Stacklight

Checked the fifth-to-zero wrap and reset consuming an advance edge.

Changes: Add a visible pattern index, initialization and reset semantics. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-003.md).

Question basis: Each press selects the next service pattern; reset returns to off.

Preferred interpretation: Advance once per press, wrap after all-on and let reset cancel a simultaneous advance.

Competing reading: Advance while held or show lamps from the previous pattern.

Engineering reason: The display and reported pattern refer to the same selection. Reset establishes a known display rather than queuing a later change.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_competition / FB_ColorLightControl / line 28](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/competition.jsonl#L28).

## PC-004: Sampled Network Latency Monitor

Checked zero latency, unhealthy nodes with positive latency and saturation.

Changes: Replace per-call error counting with sample edges. Use explicit valid-history state and saturating counters instead of negative sentinels. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-004.md).

Question basis: A sample announces one observation; only usable observations enter extrema.

Preferred interpretation: Seed extrema with the first usable latency, count each rejected event once and saturate the diagnostic count.

Competing reading: Use zero as a measured minimum or repeatedly count a held invalid sample.

Engineering reason: Zero is outside the usable domain, and a held notification is still one observation.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_agents4plc / agents4plc_22 / line 22](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/agents4plc.jsonl#L22).

## PC-005: Four-Frame Input Snapshot Recorder

Checked one-based indexing, final-frame handling and no writes after completion.

Changes: Extract a self-contained acquisition task from the combined program. Replace shared IN_OUT storage with private output history and explicit frame counting. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-005.md).

Question basis: A finished recording is kept available until reset.

Preferred interpretation: Store four complete frames in chronological/channel order and ignore all later ticks.

Competing reading: Roll the buffer or overwrite the last frame after completion.

Engineering reason: The downstream diagnostic consumer needs a stable completed recording; the task specifies a finite capture rather than a rolling history.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_agents4plc / F_CollectInput / line 18](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/agents4plc.jsonl#L18).

## PC-006: Reversible Jog with Break-Before-Make

Checked simultaneous buttons, direction reversal, canceled pending requests and initial eligibility.

Changes: Replace independent active-low source motor commands with active-high mutually exclusive requests. Add the dead-time rule from INTERLOCK and specify scan accounting. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-006.md).

Question basis: Jog requests persist only while held and require the opposite command off for 100 ms.

Preferred interpretation: Use break-before-make timing, deenergize on conflict or lost permission, and cancel withdrawn requests.

Competing reading: Latch a pending reversal or count the scan that still had the opposite output on as released time.

Engineering reason: A canceled jog is no longer authorized. Release time starts when the old command is removed and continues while permission is absent.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_agents4plc / agents4plc_23 / line 23](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/agents4plc.jsonl#L23).
Source: [autoplc_oscat / INTERLOCK / line 430](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L430).

## PC-007: Transactional Nine-Slot Warehouse

Checked full/empty boundaries, reversed allocation/retrieval order and count conservation.

Changes: Replace caller-owned occupancy with initialized internal storage. Specify request edges, conflict rejection and per-call status clearing. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-007.md).

Question basis: Store and Retrieve are individual transactions and their result describes the current call.

Preferred interpretation: Reject simultaneous edges atomically, follow the stated shelf order and clear transient result fields on idle calls.

Competing reading: Retrieve first to make room for a simultaneous store or retain an old SelectedSlot as a new result.

Engineering reason: The conflict code specifies rejection; unchanged occupancy and a per-call result keep transaction status consistent.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_competition / FB_WarehouseManagement / line 24](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/competition.jsonl#L24).

## PC-008: Latched-Destination Conveyor Sorter

Checked in-flight edits, stale unload signals at entry, boundary arrival and reset during motion.

Changes: Replace three item databases with bounded delivery counters. Latch destination and add precise arrival/unload timeout and permit rules. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-008.md).

Question basis: A job has an assigned destination and up to a stated time to supply each feedback.

Preferred interpretation: Capture the destination, accept matching feedback at the deadline, enter unloading before consuming unload completion and count only completed deliveries.

Competing reading: Reroute from live input edits, fault before examining deadline feedback or use another station sensor.

Engineering reason: Job identity and causality fix the sensor association. A deadline includes a completion observed at that deadline.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_competition / ConveyorSystem / line 44](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/competition.jsonl#L44).

## PC-009: Leak-Latched Tank Refill Controller

Checked leak priority, interrupted debounce, timeout equality and safe acknowledgment conditions.

Changes: Combine explicit debounce and refill timeout behavior. Replace ESR messaging with deterministic cause codes and guarded edge acknowledgment. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-009.md).

Question basis: Acknowledge clears a fault once the leak and refill demand have cleared; it is not a refill command.

Preferred interpretation: Require a fresh acknowledgment under those conditions, give leak priority and close normally when low level clears at the deadline.

Competing reading: Clear an active leak, reopen on acknowledgment or time out despite completed filling.

Engineering reason: Acknowledgment cannot remove the physical fault or substitute for a demand qualification. Completion removes the timeout condition.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_oscat / TANK_LEVEL / line 160](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L160).
Source: [autoplc_oscat / DEBOUNCE / line 141](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L141).

## PC-010: Anti-Cycling Transfer Pump

Checked first-call readiness, minimum dwell, manual semantics and forced-stop restart timing.

Changes: Extract anti-cycling behavior and add explicit permissive priority. Remove implicit persistent hours, periodic exercise and vendor setup variables. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-010.md).

Question basis: Both request sources share minimum dwell; loss of permission stops immediately.

Preferred interpretation: Override minimum-on time for permission loss, restart minimum-off time at the actual stop and let it elapse during the outage.

Competing reading: Let manual bypass permission or restart immediately on permission recovery.

Engineering reason: The equipment dwell constraint belongs to the pump rather than the request source. It measures physical command transitions.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_oscat / ACTUATOR_PUMP / line 121](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L121).
Source: [autoplc_agents4plc / FB_Estop_Processor / line 5](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/agents4plc.jsonl#L5).

## PC-011: Unique-ID Pallet Bay Manager

Checked two-dimensional traversal, duplicate precedence and retrieval order across row boundaries.

Changes: Reduce the physical capacity and use zero ID as the occupancy representation. Add ID uniqueness, atomic request arbitration and deterministic validation priority. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-011.md).

Question basis: IDs identify pallets and each call handles one transaction.

Preferred interpretation: Validate ID before space, reject conflicts without mutation and allocate/retrieve in the stated row/column order.

Competing reading: Treat an existing ID as a new pallet or modify part of the inventory before discovering an error.

Engineering reason: Identity validation precedes reservation. An unsuccessful inventory transaction cannot consume or release a location.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_competition / TruckGarage / line 14](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/competition.jsonl#L14).

## PC-012: Priority Dispatch Queue with Stable Ties

Checked stable ties after removal, input latching, duplicate IDs and full/empty errors.

Changes: Turn minimum-value stack removal into stable job dispatch with explicit IDs. Add duplicate rejection, fixed capacity and atomic conflict semantics. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-012.md).

Question basis: Equal-priority jobs retain arrival order and accepted jobs keep their submitted values.

Preferred interpretation: Store ID/priority at enqueue, remove the earliest lowest-priority item and preserve remaining order.

Competing reading: Read current input fields at dispatch or reorder ties after an earlier removal.

Engineering reason: A queue entry denotes a particular submitted job. Stable ties apply throughout its waiting lifetime.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_competition / StackMin / line 1](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/competition.jsonl#L1).

## PC-013: Round-Robin Shared Utility Arbiter

Checked wraparound, unrequested stations, disable history and release without an owner.

Changes: Replace the source fixed/latest priority modes with a specified round-robin policy. Add a release handshake and a one-scan ownership gap. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-013.md).

Question basis: The rotation continues after the last owner, including across disable.

Preferred interpretation: Retain ownership until release/withdrawal, preserve the rotation marker and insert the stated unallocated scan.

Competing reading: Preempt an active owner or restart every reenable at station 1.

Engineering reason: Ownership must be stable during use. Restarting the rotation at each disable would systematically favor one requester; eventual service still depends on owners releasing.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_oscat / INTERLOCK_4 / line 688](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/oscat.jsonl#L688).

## PC-014: Mode-Dependent Timed Signal Tower

Checked periods, phase resets, ignored automatic ModeCode edits and invalid manual modes.

Changes: Resolve the source contradiction that calls a 1 s off/1 s on signal 1 Hz. Define 0.5 Hz as 100/100 ticks and 1 Hz as 50/50 ticks, with explicit mode-entry timing. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-014.md).

Question basis: Newly selected indications start from the beginning; ModeCode is manual-only.

Preferred interpretation: Reset phase on effective selection changes, ignore ModeCode edits in automatic mode and use the stated dark-first equal-duty blinks.

Competing reading: Restart automatic timing on an irrelevant manual-code edit or treat 0.5 Hz as a half-second period.

Engineering reason: Only the active selection determines the display. Frequency and equal duty determine the interval lengths.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_competition / LightsControl / line 13](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/competition.jsonl#L13).
Source: [autoplc_competition / PulseGenerator / line 42](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/competition.jsonl#L42).

## PC-015: Remote Device Activation Handshake

Checked conflicting commands, entry-scan feedback, timeout boundaries and repeated deactivation requests.

Changes: Replace hardware IDs, vendor APIs and nested diagnostics with an explicit command/feedback protocol. Use latched fault recovery and bounded activation/deactivation timeouts. Release 2.0 reviews the preferred engineering interpretation and keeps LTL, interpretation notes and acceptance cases in evaluator-only material. Rewrite procedural requirements as an engineering task; retain design parameters and interface, and move illustrative cases out of the generation input.

Evaluation conventions and formal properties: [task package](../process_control/evaluation/PC-015.md).

Question basis: Deactivation withdraws the command; repeated requests do not extend its deadline.

Preferred interpretation: Give deactivation precedence, accept boundary completion, ignore health during shutdown and latch protocol faults.

Competing reading: Delay shutdown for health recovery, restart its timer on each press or fault before checking due feedback.

Engineering reason: Removal of an activation command does not require a healthy device. A fixed deadline prevents repeated requests from keeping a failed handshake alive.

Remaining convention: None beyond the shared execution profile.

Source: [autoplc_lgf / LGF_ActDeactDevice / line 93](https://github.com/cangkui/AutoPLC/blob/be641cad8d3f8780497e0b540787b322d7b9ce53/data/benchmarks/lgf.jsonl#L93).
