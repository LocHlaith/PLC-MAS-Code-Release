"""Build frozen, evaluator-owned natural-language clauses without reading test fields."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).with_name('plc-intent-v1.json')
POLICY = ROOT / 'agents/codex-st-intent-v1/clarification-policy.json'

# task, generic topic, lexical scope (all groups, any term within a group), answer.
# These clauses are authored from requirements and interpretation records, not
# extracted from candidates, execution traces, acceptance cases or test answers.
CLAUSES = [
    ('CP-001', 'completion_event', [['cleaningConfirmButton', 'fillingConfirmButton', 'cappingConfirmButton', 'packingConfirmButton', 'finishedButton']],
     'Confirmation buttons are rising-edge acknowledgments accepted only in their current phase. An early press is consumed and must be released and pressed again in the appropriate phase. Advance at most one phase per invocation.'),
    ('CP-002', 'initialization', [['value', 'risingBits', 'fallingBits']],
     'The previous input word starts at zero. Compare the first supplied value against that zero word.'),
    ('CP-003', 'invalid_input', [['status', 'error', 'hiAlarm', 'loAlarm']],
     'An invalid configuration preserves both alarm outputs. If both specified errors apply, status 8001 has priority over 8002. A valid configuration clears status to zero. Negative hysteresis is outside the specified input domain.'),
    ('CP-004', 'timer_boundary', [['CycleTime', 'DebounceTime', 'PUMP_RUNTIME_ACC']],
     'Each qualifying invocation contributes its represented CycleTime, including the current invocation. Emergency stop clears debounce progress even after qualification.'),
    ('CP-005', 'timer_boundary', [['Gap_Exceeded', 'Weld_Soft_Start_Active', 'DebounceTime']],
     'Power-up inhibition uses elapsed wall time and continues during emergency stop. With 10 ms invocations, monitoring first becomes eligible on invocation 501. Each eligible qualifying invocation contributes its current 10 ms interval to debounce.'),
    ('CP-006', 'timer_boundary', [['DO_LOW', 'BLOWER_RUN']],
     'Each qualifying invocation, including the current one, contributes 10 ms toward the delay.'),
    ('CP-006', 'numeric_boundary', [['AERATION_BLOWER_CYCLE_COUNT']],
     'The UINT blower start counter saturates at 65535 instead of wrapping to zero.'),
    ('CP-007', 'request_sampling', [['start', 'stop']],
     'A rising start request enables operation until the dominant stop level withdraws it. A continuously held start does not create repeated starts.'),
    ('CP-007', 'configuration_capture', [['mode', 'pumpGroup']],
     'While enabled, reevaluate mode, pump selection and priorities on every invocation. Equal priorities favor the lower pump index. Only RunComd may be changed in caller-owned pump records.'),
    ('CP-008', 'output_retention', [['enable', 'outputValue', 'retVal', 'channels']],
     'Disabled or unselected channels preserve both outputValue and retVal. On a channel error, preserve outputValue and report its error; successful processing clears retVal to zero.'),
    ('CP-009', 'configuration_capture', [['windowSize']],
     'Changing to a valid windowSize clears the previous sample history before optional sampling in that same invocation. During warm-up, average only the samples already accepted.'),
    ('CP-009', 'request_sampling', [['trigger', 'cyclicExecution', 'reset']],
     'Track trigger history on every invocation, including cyclic execution, reset and error. A trigger held across those conditions does not become a fresh edge when normal triggered operation resumes.'),
    ('CP-010', 'timer_boundary', [['OverheatProtection', 'HeaterOutput']],
     'Permit 500 complete 10 ms on-intervals. Trip before issuing another on-command that would exceed five seconds. Cooling occupies 300 complete off-intervals including the trip invocation; a fault forces the heater off while cooling continues.'),
    ('CP-011', 'mode_transfer', [['Mode', 'MotorForward', 'MotorReverse']],
     'A change of Mode clears the automatic sequence and completion light and forces both motors off for one invocation. The first invocation is ordinary processing, not a mode change.'),
    ('CP-011', 'completion_event', [['ButtonA', 'ButtonB', 'ButtonC']],
     'Use fresh button edges in the corresponding phase. Presses made during travel or another phase are consumed, so arrival still requires a new acknowledgment.'),
    ('CP-012', 'request_sampling', [['THICKNESS_FAULT', 'THICKNESS_SIGNAL_VALID']],
     'Detect a rising edge of the conjunction of validity and fault, with its previous value initially false and updated on every invocation. Restoring validity while the fault remains asserted is a new valid-fault event.'),
    ('CP-012', 'timer_boundary', [['THICKNESS_ALARM', 'CycleTime']],
     'A new valid fault starts or restarts the 500 ms hold at age zero. Later invocations advance its age by CycleTime. Losing signal validity cancels the hold immediately.'),
    ('CP-013', 'mode_transfer', [['HVAC_MODE_SELECTOR', 'OCCUPANCY_DETECTED']],
     'Changing among Auto, Comfort and Economy does not reset occupancy timing while occupancy and the non-Night permissive remain true. Loss of either permissive resets that timing.'),
    ('CP-014', 'numeric_boundary', [['ipText']],
     'Each dotted-decimal segment contains one to three ASCII digits and has value zero through 255. Leading zeros remain decimal; signs, whitespace and longer padded segments are invalid.'),
    ('CP-015', 'output_retention', [['valveDRun']],
     'Leave valve D open in terminal delivery. Do not invent an empty-level shutdown. Emergency stop or a mode change aborts and clears it; a fresh automatic start closes D and starts a new batch.'),
    ('CP-015', 'configuration_capture', [['processMode', 'autoStart']],
     'Capture processMode when an automatic start is accepted and keep that recipe for the batch. Later input edits do not change the active batch.'),
    ('CP-016', 'configuration_capture', [['processSequence', 'processLength', 'station1Start']],
     'Capture processLength and processSequence when a fresh station1Start is accepted with sensor1. The accepted route belongs to that job and does not change during travel.'),
    ('CP-016', 'completion_event', [['station2Complete', 'station3Complete', 'station4Complete', 'processSequence']],
     'Repeated adjacent visits to one station require separate fresh completion edges and no conveyor motion between them. Completion edges are consumed on all invocations, and only the target arrival sensor advances travel.'),
    ('CP-017', 'simultaneous_requests', [['queryRecipe', 'addRecipe', 'deleteRecipe', 'modifyRecipe']],
     'When multiple operation requests rise together, accept only the first in this order: queryRecipe, addRecipe, deleteRecipe, modifyRecipe. Consume all request edges, including those not selected. This is the task-specific arbitration policy.'),
    ('CP-017', 'invalid_input', [['recipeID', 'recipeIn', 'addRecipe']],
     'Recipe ID zero denotes an empty slot and cannot match a stored recipe. Adding ID zero reports 8002. Querying, deleting or modifying zero uses the respective not-found error.'),
    ('CP-017', 'output_retention', [['recipeQueryResult', 'status', 'recipeAdded', 'recipeDeleted', 'recipeModified']],
     'Clear status and the per-call success flags each invocation. Preserve recipeQueryResult unless a query succeeds. Deletion clears only the stored recipeID, preserving the other record fields.'),
    ('CP-018', 'platform_compatibility', [['VARIANT', 'buffer', 'item']],
     'The generic caller-owned interface remains required. Replacing it with a fixed INT buffer or fixed capacity changes the task. If the pinned platform cannot represent that interface, report the incompatibility; clarification does not authorize a replacement interface.'),
    ('CP-018', 'reset_priority', [['reset', 'buffer']],
     'Reset empties the logical queue. Inactive buffer cells may be preserved or cleared. Request edge histories continue updating during reset.'),
    ('CP-019', 'mode_transfer', [['EmergencyStop', 'Start', 'ManualMode', 'SingleStepMode', 'SingleCycleMode', 'ContinuousMode']],
     'A mode change or an open emergency-stop contact aborts automatic operation and deenergizes all actions. Restart requires a fresh Start edge and upper-left feedback; restoring the permissive alone does not resume a partial cycle.'),
    ('CP-020', 'output_retention', [['kick', 'SensorWeight']],
     'For a rejected product, hold kick until SensorWeight clears, then return to idle. No arbitrary-duration rejection pulse is specified.'),
    ('CP-020', 'configuration_capture', [['weight', 'weightComplete', 'firingTemp']],
     'Capture the accepted weight when weighing completes and retain its resulting firingTemp for that product. Later weight changes do not retune the accepted product.'),
    ('LP-001', 'numeric_boundary', [['Mask', 'MismatchCount', 'Match']],
     'A zero Mask selects no comparisons: MismatchCount is zero and Match is true.'),
    ('LP-002', 'invalid_input', [['Gray', 'Width']],
     'Reject a width outside the stated domain or set bits above that width. Do not silently discard unexpected high bits before decoding.'),
    ('LP-003', 'numeric_boundary', [['Band', 'Command', 'Correction']],
     'At either deadband boundary Correction is zero. Outside the band, subtract the signed band width so the correction remains continuous at the boundary.'),
    ('LP-004', 'numeric_boundary', [['Temperature', 'OnLimit', 'OffLimit', 'Demand']],
     'At equality with either threshold, retain the previous Demand. Switching uses strictly above OnLimit and strictly below OffLimit. Use the current thresholds on every invocation.'),
    ('LP-005', 'reset_priority', [['Sample', 'Reset']],
     'Reset takes priority and consumes a coincident Sample edge. A Sample held through reset does not capture on release; the next capture needs a fresh edge.'),
    ('LP-006', 'numeric_boundary', [['Median', 'Count']],
     'During warm-up, use only accepted samples. With an even number of samples, Median is the arithmetic mean of the two middle values; do not pad the history with zeros.'),
    ('LP-007', 'timer_boundary', [['UpPerSecond', 'DownPerSecond', 'OutputValue']],
     'Convert each per-second rate using a 0.01 second invocation interval. Stop at the bounded target without overshooting it.'),
    ('LP-008', 'array_bounds', [['Length', 'Data', 'Checksum']],
     'Process only the active Data prefix selected by Length. A zero-length payload leaves Checksum at the specified initial CRC register value.'),
    ('LP-009', 'mode_transfer', [['Enable', 'Flow', 'Volume']],
     'Discard sampling continuity after disable or a rejected interval. The first accepted Flow after that gap only primes history; do not integrate across the unobserved gap.'),
    ('LP-010', 'configuration_capture', [['Points', 'DurationTicks', 'Start']],
     'Capture Points and DurationTicks when Start is accepted. Present the first point at acceptance, and advance time only on later unpaused invocations. Live configuration edits do not alter the accepted profile.'),
    ('LP-011', 'array_bounds', [['Bytes', 'LittleEndian']],
     'Assemble the complete unsigned 32-bit value according to the selected wire byte order. Do not modify the caller-owned Bytes array.'),
    ('LP-012', 'invalid_input', [['Text']],
     'The whole Text must match an optional leading sign followed by one or more ASCII decimal digits. Leading zeros are permitted; spaces, trailing characters and machine-integer overflow are invalid.'),
    ('LP-013', 'numeric_boundary', [['Bins', 'Values']],
     'The four bins are 0 inclusive to 10 exclusive, 10 inclusive to 20 exclusive, 20 inclusive to 30 exclusive, and 30 through 40 inclusive. Each active measurement belongs to at most one bin.'),
    ('LP-014', 'numeric_boundary', [['Clamped', 'InputValue', 'X']],
     'An input exactly at a calibration endpoint is not clamped. Set Clamped only for inputs strictly outside the valid table range.'),
    ('LP-015', 'invalid_input', [['Packed', 'BatchNumber']],
     'Validate all four decimal nibbles, including leading positions. Any nibble above nine makes the packed decimal input invalid.'),
    ('PC-001', 'output_retention', [['Request', 'RunCommand', 'Permit']],
     'This panel reports the current contact-chain permissive and gates the current Request. It does not latch a restart authorization; the calling controller owns restart policy.'),
    ('PC-002', 'request_sampling', [['Button', 'Available', 'Reset']],
     'Consume Button edges even during reset or unavailability. A held unavailable press is discarded and cannot toggle Requested merely because availability returns.'),
    ('PC-003', 'reset_priority', [['Advance', 'Reset']],
     'Reset wins over a simultaneous Advance edge. Consume that edge and derive the lamp outputs from the resulting post-update Pattern.'),
    ('PC-004', 'initialization', [['MinLatencyMs', 'MaxLatencyMs', 'HaveValid']],
     'The first accepted usable sample seeds both minimum and maximum. Zero is an empty-history value, not a measured minimum; HaveValid distinguishes the two states.'),
    ('PC-005', 'output_retention', [['Finished', 'Tick', 'Data']],
     'After four complete frames, keep the completed recording unchanged until reset. Further Tick events neither roll the buffer nor overwrite its last frame.'),
    ('PC-006', 'simultaneous_requests', [['Left', 'Right', 'Conflict']],
     'Simultaneous Left and Right requests deenergize both directions and report Conflict. No arbitrary winning direction is selected.'),
    ('PC-007', 'simultaneous_requests', [['Store', 'Retrieve']],
     'Simultaneous Store and Retrieve edges are a conflict: leave occupancy unchanged, set SelectedSlot to zero, and report status 8003. Consume both edges instead of executing either operation.'),
    ('PC-008', 'configuration_capture', [['Destination', 'Start']],
     'Latch Destination when a valid Start is accepted. Input edits during travel do not reroute the accepted part.'),
    ('PC-009', 'reset_priority', [['Acknowledge', 'Alarm', 'Leak']],
     'Acknowledge clears an existing latched alarm only when its clearing conditions hold. It does not mask a newly detected hazardous condition in the same invocation.'),
    ('PC-010', 'timer_boundary', [['Demand', 'Manual', 'Pump']],
     'The request is Demand or Manual, and both obey the same minimum on/off dwell. Update elapsed time for the previous pump state before deciding the current command.'),
    ('PC-011', 'queue_order', [['Put', 'Take', 'Slots']],
     'Treat slot order as row-major order when selecting a storage or retrieval position. Slot coordinates retain that ordering throughout a transaction.'),
    ('PC-012', 'queue_order', [['Priority', 'Dispatch', 'Enqueue']],
     'Among jobs with equal priority, dispatch the one accepted earliest. Preserve that acceptance order when another equal-priority job is enqueued.'),
    ('PC-013', 'output_retention', [['Owner', 'Request', 'Release']],
     'An owner may retain ownership while it keeps requesting and does not release. Do not promise unconditional round-robin progress against an owner that never relinquishes the resource.'),
    ('PC-014', 'mode_transfer', [['Automatic', 'ModeCode']],
     'Automatic changing restarts the lamp phase. ModeCode changing restarts it only while manual; changes to an unused manual code during automatic operation do not restart the automatic cycle.'),
    ('PC-015', 'simultaneous_requests', [['Activate', 'Deactivate']],
     'Deactivation takes precedence over activation in states zero through two. Reset has higher priority than both, and request histories still consume coincident edges.'),
]


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'))


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def build():
    tasks = {}
    for collection in ('course_public', 'library_primitives', 'process_control'):
        path = ROOT / 'datasets' / collection / 'tasks.json'
        for task in json.loads(path.read_text(encoding='utf-8')):
            tasks[task['id']] = (task, path.relative_to(ROOT).as_posix())
    entries = []
    for task_id, topic, terms, answer in CLAUSES:
        task, path = tasks[task_id]
        spec = task['formal_specification']
        projection = {k: spec[k] for k in ('version', 'semantics', 'conventions', 'properties', 'interpretation')}
        entries.append(dict(id=task_id + '/' + topic, task_id=task_id, topic=topic,
                            match_terms=terms, answer=answer, information_class='selected_contract_clause',
                            prompt_sha256=task['prompt_sha256'], contract_sha256=sha(canonical(projection)),
                            provenance=dict(path=path, fields=['formal_specification.conventions',
                                                              'formal_specification.interpretation',
                                                              'formal_specification.properties'],
                                            conventions=spec['conventions'], interpretation=spec['interpretation'])))
    return dict(version='plc-intent-clarifications-v1', authored_on='2026-11-07',
                source_policy='Prewritten natural-language clauses from frozen requirements and interpretation records. No test fields, candidate code, or execution results are used to construct answers.',
                review_status='Agent-authored and source-reviewed; no independent human review or runtime validation yet.',
                entries=entries)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    value = build()
    text = json.dumps(value, ensure_ascii=True, indent=2) + '\n'
    policy = json.dumps(dict(protocol='single-round-paired-plans-v1', bank=OUTPUT.relative_to(ROOT).as_posix(),
                             bank_sha256=sha(text), max_questions=3, max_answer_characters=600,
                             disclosure='Selected natural-language contract clauses; full specification and tests remain hidden.'), indent=2) + '\n'
    if args.check:
        if OUTPUT.read_text(encoding='utf-8') != text or POLICY.read_text(encoding='utf-8') != policy:
            raise SystemExit('The frozen answer bank differs from its authored source')
    else:
        OUTPUT.write_text(text, encoding='utf-8', newline='\n')
        POLICY.write_text(policy, encoding='utf-8', newline='\n')
    print(json.dumps(dict(entries=len(value['entries']), tasks=len({e['task_id'] for e in value['entries']}))))
