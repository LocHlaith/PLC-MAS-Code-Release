"""Authored task definitions. Source indices are one-based JSONL line numbers.

These requirements are the editable input to tools/dataset.py, not solutions.
"""

TASKS = []


def add(key, title, difficulty, family, tags, sources, context, inputs, outputs,
        requirements, examples, changes, review, kind='adapted'):
    TASKS.append(dict(id=key, title=title, difficulty=difficulty, family=family,
                      tags=tags.split(), sources=sources, context=context,
                      inputs=inputs, outputs=outputs, requirements=requirements,
                      examples=examples, changes=changes, review=review, source_type=kind))


add('LP-001', 'Masked Equipment Status Comparator', 'easy', 'bit_logic',
    'bitwise masks diagnostics combinational', [('lgf', 2), ('lgf', 117)],
    'Compare a remote equipment status word with its expected pattern while ignoring unused bits.',
    [('Actual', 'DWORD', 'Received status'), ('Expected', 'DWORD', 'Required status'), ('Mask', 'DWORD', 'Bits to compare')],
    [('Match', 'BOOL', 'All selected bits agree'), ('MismatchCount', 'USINT', 'Number of selected bits that differ')],
    ['Compare the selected positions of the two 32-bit status words on every call.',
     'Report the number of mismatches and whether the selected equipment status agrees with the expected '
     'pattern.',
     'Unused bits do not participate in the comparison, including when no bits are selected.'],
    ['Actual=16#A5, Expected=16#A0, Mask=16#F0 gives TRUE and 0.',
     'Actual=16#A5, Expected=16#A0, Mask=16#FF gives FALSE and 2.'],
    ['Combine masked comparison with a mismatch population count.', 'Fix the width to DWORD and expose explicit outputs instead of a vendor return convention.'],
    'Checked zero mask, all-bit disagreement and a mask that hides changed bits.', 'synthesized')

add('LP-002', 'Gray Encoder Position Decoder', 'easy', 'encoding',
    'bitwise encoding validation combinational', [('lgf', 107), ('oscat', 403)],
    'Decode a selectable-width absolute encoder before the position enters a positioning controller.',
    [('Gray', 'WORD', 'Gray-coded position'), ('Width', 'USINT', 'Active width, 1..16')],
    [('Position', 'UINT', 'Decoded binary position'), ('Error', 'BOOL', 'Invalid width or nonzero unused bits')],
    ['The encoder has between 1 and 16 active bits. Treat an unsupported width or a set bit outside that width '
     'as a malformed reading.',
     'Convert the reflected binary Gray reading to the corresponding unsigned position.',
     'Report malformed readings through Error with Position zero; a valid reading clears Error.'],
    ['Width=4 and Gray=2#0110 gives Position=4.', 'Width=3 and Gray=16#0008 gives Error=TRUE and Position=0.'],
    ['Unify byte and DWORD conversion into a bounded WORD interface.', 'Add unused-bit rejection and explicit error output.'],
    'Checked Width=1, Width=16, invalid widths, zero and the high unused bit.')

add('LP-003', 'Signed Actuator Deadband', 'easy', 'numeric_transform',
    'analog deadband boundaries combinational', [('oscat', 298)],
    'Suppress small correction commands that would cause unnecessary actuator motion.',
    [('Command', 'LREAL', 'Requested signed correction'), ('Band', 'LREAL', 'Nonnegative deadband half-width')],
    [('Correction', 'LREAL', 'Correction outside the deadband'), ('Error', 'BOOL', 'Negative Band')],
    ['A negative deadband setting is a configuration error; report Error and suppress the correction.',
     'Within the deadband the actuator should remain still. Beyond either edge, apply only the part of the '
     'requested correction that lies outside the band, without a step at the edge.',
     'Inputs are finite with magnitude at most 1.0E6. This block has no hysteresis.'],
    ['Command=-7, Band=2 gives -5.', 'Command=2, Band=2 gives 0; Band=-1 gives Error=TRUE.'],
    ['Use LREAL and define invalid-band behavior and equality at both limits.'],
    'Checked symmetry, both exact boundaries and Band=0.')

add('LP-004', 'Resettable Cooling Demand Hysteresis', 'medium', 'signal_conditioning',
    'analog hysteresis persistent_state reset', [('oscat', 419)],
    'Convert a temperature measurement into a stable cooling demand signal.',
    [('Temperature', 'LREAL', 'Current measurement'), ('OnLimit', 'LREAL', 'Upper switching threshold'),
     ('OffLimit', 'LREAL', 'Lower switching threshold'), ('Reset', 'BOOL', 'Clear demand')],
    [('Demand', 'BOOL', 'Latched cooling request'), ('Error', 'BOOL', 'OnLimit is not greater than OffLimit')],
    ['Begin with no cooling demand. Report an error whenever the upper switching limit is not above the lower '
     'limit; all numeric inputs are finite.',
     'Reset clears the demand, as does an unusable limit configuration. Otherwise request cooling above OnLimit '
     'and withdraw the request below OffLimit.',
     'Use the current limits when settings change. Between the switching events, keep the existing cooling '
     'decision.'],
    ['With OnLimit=30, OffLimit=25, temperatures 30,31,30,25,24 produce demands FALSE,TRUE,TRUE,TRUE,FALSE.',
     'OnLimit=OffLimit forces Demand=FALSE and Error=TRUE even if demand was set.'],
    ['Restrict the reversible generic source to cooling semantics.', 'Add reset priority and invalid configuration handling.'],
    'Checked strict comparisons, retained state inside the band and invalid configuration recovery.')

add('LP-005', 'Sample-Gated Extrema Recorder', 'medium', 'stream_statistics',
    'sampling extrema edge persistent_state reset', [('lgf', 4)],
    'Track process measurement extrema only when a new accepted sample arrives.',
    [('Sample', 'BOOL', 'Rising edge accepts Value'), ('Value', 'LREAL', 'Finite measurement'), ('Reset', 'BOOL', 'Clear history')],
    [('Minimum', 'LREAL', 'Minimum accepted value'), ('Maximum', 'LREAL', 'Maximum accepted value'), ('Valid', 'BOOL', 'At least one sample accepted')],
    ['Reset clears the recorded history and its Valid indication. An empty record has zero extrema.',
     'Record the extrema of measurements accepted by Sample. Valid indicates that the record contains at least '
     'one accepted measurement.',
     'Sample is a notification of a newly accepted measurement, rather than a continuous acquisition enable. A '
     'reset must not leave a measurement waiting to be recorded.'],
    ['Accepting -3, then -5, then 2 gives Minimum=-5, Maximum=2, Valid=TRUE.',
     'Reset=TRUE with Sample=TRUE clears history; holding Sample TRUE on release does not add a sample.'],
    ['Replace sampling on every call with rising-edge sampling.', 'Define empty history explicitly without using a numeric sentinel.'],
    'Checked first negative sample, held triggers, simultaneous reset and trigger, and first sample after reset.')

add('LP-006', 'Five-Sample Median Filter', 'medium', 'stream_statistics',
    'median arrays sampling persistent_state reset', [('oscat', 614)],
    'Reject isolated sensor spikes without changing the stored chronological sample history.',
    [('Sample', 'BOOL', 'Rising edge accepts Value'), ('Value', 'LREAL', 'Finite sensor reading'), ('Reset', 'BOOL', 'Clear window')],
    [('Median', 'LREAL', 'Median of accepted samples'), ('Count', 'USINT', 'Active window length, 0..5')],
    ['Use the latest five accepted measurements as a rolling window; begin with an empty window.',
     'Report the statistical median of the available measurements during warm-up as well as after the window '
     'fills. Preserve the order of acquisition for later replacement.',
     'Reset clears the window and its outputs. Sample accepts one measurement per rising edge; other invocations '
     'leave the measurement history alone.',
     'Measurements lie in -1.0E6..1.0E6.'],
    ['Accepting 1,9 gives Median=5; accepting 2,3,100 next gives Median=3 with Count=5.',
     'Accepting 4 next replaces 1, so the window median becomes 4.'],
    ['Replace an arbitrary pointer and in-place sort with a fixed rolling window.', 'Resolve the source size-in-bytes versus size-in-elements inconsistency by removing the size argument.'],
    'Checked even warm-up, duplicate values and oldest-value replacement after sorting.')

add('LP-007', 'Asymmetric Setpoint Slew Limiter', 'medium', 'numeric_dynamics',
    'ramp timing bounds persistent_state reset', [('oscat', 543)],
    'Limit changes in a 0..100 percent speed demand per cyclic invocation.',
    [('Target', 'LREAL', 'Finite requested percentage'), ('UpPerSecond', 'LREAL', 'Positive upward rate'),
     ('DownPerSecond', 'LREAL', 'Positive downward rate'), ('Enable', 'BOOL', 'Advance ramp'), ('Reset', 'BOOL', 'Return to zero')],
    [('OutputValue', 'LREAL', 'Ramped value in 0..100'), ('Error', 'BOOL', 'Invalid rate')],
    ['Begin at zero. Each configured rate must be greater than zero and no greater than 10000 percent per '
     'second; Error reports an invalid rate.',
     'Reset returns the output to zero. Disable or an invalid rate freezes the current demand.',
     'While enabled, approach the requested speed at the configured upward or downward rate. Keep the demand '
     'within 0..100 percent and stop at the requested value.',
     'Use a linear slew limit; there is no acceleration profile.'],
    ['From zero, Target=10, UpPerSecond=100 gives 1 after one enabled call and 10 after ten.',
     'From 10, Target=9.5 and DownPerSecond=100 gives 9.5 on the next enabled call.'],
    ['Remove the second-order acceleration profile.', 'Use a fixed 10 ms invocation and positive rates in both directions.'],
    'Checked asymmetric rates, target clamping, no overshoot, invalid-rate hold and reset priority.')

add('LP-008', 'Bounded CRC-16 Frame Checksum', 'hard', 'communication_integrity',
    'crc arrays bitwise validation combinational', [('lgf', 7)],
    'Calculate a precisely specified checksum for a small PLC communication payload.',
    [('Data', 'ARRAY[0..31] OF BYTE', 'Read-only payload bytes'), ('Length', 'USINT', 'Number of bytes, 0..32')],
    [('Checksum', 'WORD', 'CRC-16 result'), ('Error', 'BOOL', 'Length exceeds 32')],
    ['Calculate the checksum of the active payload prefix on every call, including an empty prefix.',
     'The wire format uses CRC-16 with polynomial 16#1021, initial register 16#FFFF, no reflection and no final '
     'XOR.',
     'Process bytes in array order, most significant bit first, with a 16-bit CRC register.',
     'The payload is read-only. Length greater than 32 is an error and returns zero; otherwise Error is clear.'],
    ['The nine ASCII bytes of 123456789 give Checksum=16#29B1.', 'Length=0 gives 16#FFFF; Length=33 gives Error=TRUE and 0.'],
    ['Fix all CRC conventions instead of exposing ambiguous polynomial parameters.', 'Use a bounded input array and a non-mutating interface.'],
    'Checked empty input, maximum length, overlength and a standard check vector.')

add('LP-009', 'Pause-Aware Flow Totalizer', 'hard', 'numeric_dynamics',
    'integration units timing persistent_state reset', [('lgf', 75), ('oscat', 428)],
    'Integrate accepted flow samples into volume without integrating across a disabled period.',
    [('Flow', 'LREAL', 'Litres per second, 0..1000'), ('Enable', 'BOOL', 'Accept a flow sample every call'), ('Reset', 'BOOL', 'Clear total')],
    [('Volume', 'LREAL', 'Integrated litres'), ('Error', 'BOOL', 'Flow outside 0..1000 or volume would exceed 1.0E9')],
    ['Begin with an empty total. Reset clears the total and any integration history or error.',
     'Disabling acquisition preserves the total and clears Error. An enabled sample outside 0..1000 litres per '
     'second reports Error and leaves the total unchanged.',
     'Integrate only intervals bounded by consecutive accepted measurements. A pause or a rejected measurement '
     'breaks that continuity.',
     'Use trapezoidal integration at the cyclic sampling interval and report volume in litres.',
     'Do not accept an interval that would take the total above 1.0E9 litres. Report Error, preserve the total '
     'and break continuity; a later valid acquisition can resume it.'],
    ['Two consecutive enabled samples 2 and 4 produce Volume=0.03.',
     'After disabling, a valid 100 sample only primes history; a following 100 sample adds 1 litre.'],
    ['Replace CPU-time queries with a fixed 10 ms sample interval.', 'Specify pause, restart, units and overflow behavior.'],
    'Checked trapezoidal arithmetic, pause gaps, invalid samples and reset versus enable.', 'synthesized')

add('LP-010', 'Three-Segment Timed Setpoint Profile', 'hard', 'numeric_dynamics',
    'interpolation timing arrays latching persistent_state', [('lgf', 25)],
    'Execute a repeatable three-segment speed profile with a pause input.',
    [('Start', 'BOOL', 'Rising edge starts when idle'), ('Pause', 'BOOL', 'Freeze execution'), ('Reset', 'BOOL', 'Abort and clear'),
     ('Points', 'ARRAY[0..3] OF LREAL', 'Finite setpoints, -1000..1000'), ('DurationTicks', 'ARRAY[1..3] OF UINT', 'Segment durations, 1..60000 ticks')],
    [('Value', 'LREAL', 'Current setpoint'), ('Busy', 'BOOL', 'Profile running'), ('Done', 'BOOL', 'Latched completion'), ('Error', 'BOOL', 'Rejected start configuration')],
    ['Begin idle with zero outputs. Reset aborts the profile and clears its result and indications.',
     'An idle Start edge submits a profile. Accept only points in -1000..1000 and durations in 1..60000 ticks. A '
     'rejected submission sets Error, clears Done and leaves Value unchanged; an accepted submission clears both '
     'indications and presents the initial point.',
     'Run three linear segments, spending the submitted duration on each segment and reaching every submitted '
     'endpoint.',
     'Treat the submitted profile as one job. Keep Busy during execution and latch Done at completion. A running '
     'job does not accept another submission.',
     'Pause suspends progress, including a job submitted while paused. After completion, leave the last value '
     'and indications available until the next submission or Reset.'],
    ['Points=[0,10,0,20], durations=[2,1,2]: start gives 0, then five advances give 5,10,0,10,20; Done becomes TRUE on the fifth advance.',
     'A pause after the first advance holds 5; changing input points while busy does not change the latched trajectory.'],
    ['Reduce the source to three latched segments.', 'Remove vendor interrupt-OB types and define endpoint, pause and start-scan timing.'],
    'Checked one-tick segments, exact boundaries, paused start and ignored edits during a run.')

add('LP-011', 'Selectable Byte-Order Register Assembly', 'easy', 'encoding',
    'endianness bytes bitwise combinational', [('lgf', 66), ('lgf', 126)],
    'Assemble a four-byte register from a device that offers either byte ordering.',
    [('Bytes', 'ARRAY[0..3] OF BYTE', 'Bytes in reception order'), ('LittleEndian', 'BOOL', 'TRUE means byte 0 is least significant')],
    [('Value', 'DWORD', 'Assembled 32-bit register')],
    ['Interpret the received bytes according to the selected wire order: byte 0 is the least significant byte in '
     'little-endian mode and the most significant byte otherwise.',
     'Return the complete unsigned register on each call. The receive buffer belongs to the caller.'],
    ['Bytes=[16#12,16#34,16#56,16#78] yields 16#12345678 in big-endian mode and 16#78563412 in little-endian mode.',
     'Four bytes of 16#FF yield 16#FFFFFFFF in either mode.'],
    ['Combine fixed byte assembly/splitting concepts into a selectable wire-order operation.', 'Avoid host-memory reinterpretation.'],
    'Checked zero, high bit and all-ones values independently of host byte order.', 'synthesized')

add('LP-012', 'Strict Signed Setpoint Parser', 'hard', 'text_processing',
    'strings parsing overflow validation combinational', [('lgf', 27)],
    'Validate a numeric HMI setpoint before exposing it as an INT to the control program.',
    [('Text', 'STRING(16)', 'ASCII decimal text')],
    [('Value', 'INT', 'Parsed signed 16-bit value'), ('Error', 'BOOL', 'Invalid syntax or range')],
    ['The HMI sends an optional leading sign followed by decimal digits. Leading zeros are permitted.',
     'The entire field must be a signed 16-bit integer in -32768..32767; partial conversions and surrounding '
     'whitespace are not accepted.',
     'Return zero with Error for an unusable field; otherwise return the integer and clear Error.',
     'Text contains at most 16 ASCII characters. Validate long numeric entries without arithmetic wraparound.'],
    ['Text=-32768 is valid; Text=32768 is invalid.', 'Text=+00012 gives 12; Text=12 followed by a space is invalid.'],
    ['Replace a broad DINT conversion with a strict, bounded INT contract.', 'Specify accepted grammar, leading zeros and safe overflow checking.'],
    'Checked both signed limits, long digit sequences, sign-only and trailing whitespace.')

add('LP-013', 'Fixed-Bin Inspection Histogram', 'medium', 'array_statistics',
    'arrays histogram boundaries validation combinational', [('lgf', 32)],
    'Summarize inspection measurements in fixed engineering-unit bins for an HMI display.',
    [('Values', 'ARRAY[0..15] OF INT', 'Read-only measurements'), ('Count', 'USINT', 'Active prefix length, 0..16')],
    [('Bins', 'ARRAY[0..3] OF USINT', 'Counts for [0,10), [10,20), [20,30), [30,40]'),
     ('Outside', 'USINT', 'Number below zero or above forty'), ('Error', 'BOOL', 'Invalid Count')],
    ['Summarize the active prefix of the inspection batch on each call; this is a fresh batch summary, not a '
     'cumulative counter.',
     'Use the four displayed bin intervals. Measurements outside them belong in Outside.',
     'An empty batch has zero counts. Count above 16 reports Error and clears the counts; a usable batch clears '
     'Error.',
     'Account for every active measurement once and leave the inspection data in its original order.'],
    ['Active values [-1,0,9,10,20,30,40,41] give Bins=[2,1,1,2], Outside=2.',
     'Count=17 returns zero counts and Error=TRUE.'],
    ['Replace generated class widths and plotting data with fixed process bins.', 'Remove in-place sorting and define all boundary memberships.'],
    'Checked conservation of counts, the inclusive final endpoint and ignored inactive array entries.')

add('LP-014', 'Validated Calibration Curve', 'hard', 'numeric_transform',
    'arrays interpolation validation combinational', [('lgf', 150)],
    'Convert a sensor value through a five-point calibration curve with bounded extrapolation behavior.',
    [('InputValue', 'LREAL', 'Finite reading, magnitude at most 1.0E6'), ('X', 'ARRAY[0..4] OF LREAL', 'Strictly increasing abscissas'),
     ('Y', 'ARRAY[0..4] OF LREAL', 'Corresponding ordinates')],
    [('Value', 'LREAL', 'Interpolated or clamped result'), ('Clamped', 'BOOL', 'Input strictly outside the curve'), ('Error', 'BOOL', 'Invalid curve')],
    ['Table coordinates are finite with magnitude at most 1.0E6. Adjacent X values must be separated by at least '
     '0.001 in increasing order.',
     'Use only a valid calibration table. Report an invalid table with Error, Value zero and Clamped clear, even '
     'when the current reading would use an endpoint.',
     'Outside the calibrated range, use the nearest endpoint value and indicate Clamped. Clear Error for a valid '
     'table.',
     'Within the calibrated range, use piecewise linear interpolation. Ordinates may rise or fall; a reading at '
     'a calibration point is still within the calibrated range.'],
    ['X=[0,10,20,30,40], Y=[0,100,50,75,80], InputValue=15 gives 75.',
     'InputValue=-1 gives 0 and Clamped=TRUE; repeated X values make Error=TRUE.'],
    ['Add full table validation where the source explicitly omits it.', 'Replace linear extrapolation with endpoint clamping and remove bypass modes.'],
    'Checked internal knots, non-monotonic Y, invalid unused segments and minimum spacing.')

add('LP-015', 'Validated Packed-BCD Batch Number', 'easy', 'encoding',
    'bcd bitwise validation combinational', [('oscat', 217)],
    'Decode four thumbwheel digits presented as packed BCD into a batch number.',
    [('Packed', 'WORD', 'Thousands, hundreds, tens and units from most to least significant nibble')],
    [('BatchNumber', 'UINT', 'Decoded value 0..9999'), ('Error', 'BOOL', 'Any nibble exceeds nine')],
    ['Validate the complete four-digit packed-BCD reading, including its leading digit positions.',
     'Report the decimal batch number for a valid reading, allowing leading zeros, and clear Error.',
     'Report an invalid reading through Error with BatchNumber zero. Each call processes the current thumbwheel '
     'value.'],
    ['Packed=16#2048 gives 2048; 16#9999 gives 9999.', 'Packed=16#0A12 gives Error=TRUE and 0.'],
    ['Extend byte BCD to a four-digit WORD.', 'Define rejection of non-decimal nibbles instead of relying on conversion behavior.'],
    'Checked all-zero, all-nine and invalid nibbles in each position.')


add('PC-001', 'Cell Permissive Diagnostic Panel', 'easy', 'equipment_interlock',
    'polarity interlock diagnostics combinational', [('agents4plc', 5), ('agents4plc', 9)],
    'Produce a software run permissive and diagnostics for three normally closed field contacts.',
    [('ContactOK', 'ARRAY[1..3] OF BOOL', 'TRUE means contact circuit is healthy'), ('Request', 'BOOL', 'Run request')],
    [('ActiveStop', 'ARRAY[1..3] OF BOOL', 'Inverted contact indications'), ('Permit', 'BOOL', 'All three contacts healthy'),
     ('RunCommand', 'BOOL', 'Permitted request'), ('FirstOpen', 'USINT', 'Lowest unhealthy contact index, or zero')],
    ['Display which of the three normally closed contact circuits are open, and provide a permissive when the '
     'contact chain is healthy.',
     'Pass the run request through that permissive. Show the lowest numbered open contact, or zero when the '
     'chain is healthy.',
     'This panel reports the current contact state. Restart authorization is handled by the calling controller.'],
    ['ContactOK=[TRUE,FALSE,FALSE], Request=TRUE gives FirstOpen=2, Permit=FALSE and RunCommand=FALSE.',
     'All contacts healthy and Request=TRUE gives Permit=RunCommand=TRUE.'],
    ['Combine source polarity conversion and Boolean gating.', 'Add ordered diagnostic selection and explicit run gating.'],
    'Checked contact polarity, multiple open contacts and recovery without a latch.', 'synthesized')

add('PC-002', 'Maintenance Request Toggle', 'easy', 'operator_interaction',
    'edge toggle reset interlock persistent_state', [('agents4plc', 11)],
    'Latch an operator maintenance request only while the machine is available for maintenance.',
    [('Button', 'BOOL', 'Toggle on rising edge'), ('Available', 'BOOL', 'Maintenance permitted'), ('Reset', 'BOOL', 'Clear request')],
    [('Requested', 'BOOL', 'Latched maintenance request')],
    ['Begin with no maintenance request. Reset or loss of maintenance availability cancels the request.',
     'The operator presses the button once to request maintenance and again to withdraw it.',
     'A press made while maintenance is unavailable is discarded. Restoring availability must not itself create '
     'a request.'],
    ['Button sequence FALSE,TRUE,TRUE,FALSE,TRUE while available gives FALSE,TRUE,TRUE,TRUE,FALSE.',
     'Losing Available clears a request; recovering Available with Button still TRUE leaves it clear.'],
    ['Add availability gating, reset and blocked-edge consumption.'],
    'Checked held buttons, loss of permissive, and release/repress after recovery.')

add('PC-003', 'Five-Pattern Service Stacklight', 'easy', 'operator_interaction',
    'edge sequence indicators persistent_state', [('competition', 28)],
    'Cycle a maintenance stacklight through a fixed diagnostic display sequence.',
    [('Advance', 'BOOL', 'Advance on rising edge'), ('Reset', 'BOOL', 'Return to all off')],
    [('Green', 'BOOL', 'Green lamp'), ('Red', 'BOOL', 'Red lamp'), ('Yellow', 'BOOL', 'Yellow lamp'), ('Pattern', 'USINT', 'Pattern index, 0..4')],
    ['Begin with the display off. Reset returns the display to that condition.',
     'Each press of Advance selects the next service pattern: off, green, red, yellow, all three, then off '
     'again.',
     'Keep the selected pattern between presses and report its index together with the matching lamps.'],
    ['Five distinct edges after initialization produce green, red, yellow, all on, all off.',
     'An Advance held TRUE produces only one transition.'],
    ['Add a visible pattern index, initialization and reset semantics.'],
    'Checked the fifth-to-zero wrap and reset consuming an advance edge.')

add('PC-004', 'Sampled Network Latency Monitor', 'medium', 'equipment_monitoring',
    'sampling diagnostics saturation persistent_state', [('agents4plc', 22)],
    'Monitor accepted communication observations without counting the same observation repeatedly.',
    [('Sample', 'BOOL', 'New observation on rising edge'), ('LatencyMs', 'DINT', 'Observed latency'),
     ('NodeOK', 'BOOL', 'Observation reports a healthy node'), ('Reset', 'BOOL', 'Clear statistics')],
    [('ErrorCount', 'UINT', 'Saturating invalid-observation count'), ('MinLatencyMs', 'DINT', 'Minimum valid observation'),
     ('MaxLatencyMs', 'DINT', 'Maximum valid observation'), ('HaveValid', 'BOOL', 'At least one valid observation')],
    ['Begin with no recorded observations. Reset clears the statistics.',
     'An observation is usable when NodeOK is TRUE and latency is in 1..60000 ms. Count unusable observations in '
     'ErrorCount, up to 65535, without including them in the latency extrema.',
     'Sample announces one new observation per rising edge. Report the minimum and maximum of the usable '
     'observations received so far; HaveValid distinguishes an empty record from measured data.'],
    ['Valid observations 8 and 3 produce min=3 and max=8; an invalid zero-latency observation increments only ErrorCount.',
     'A held Sample with NodeOK=FALSE increments only once.'],
    ['Replace per-call error counting with sample edges.', 'Use explicit valid-history state and saturating counters instead of negative sentinels.'],
    'Checked zero latency, unhealthy nodes with positive latency and saturation.')

add('PC-005', 'Four-Frame Input Snapshot Recorder', 'medium', 'data_acquisition',
    'arrays sampling edge reset persistent_state', [('agents4plc', 18)],
    'Collect four ordered snapshots of five digital inputs for a downstream diagnostic analysis.',
    [('Tick', 'BOOL', 'Capture on rising edge'), ('Signals', 'ARRAY[1..5] OF BOOL', 'Current five-channel snapshot'), ('Reset', 'BOOL', 'Clear buffer')],
    [('Data', 'ARRAY[1..20] OF BOOL', 'Four frames in chronological order'), ('Frames', 'USINT', 'Number of frames, 0..4'), ('Finished', 'BOOL', 'Four frames captured')],
    ['Begin with an empty recording. Reset erases the recording and its completion indication.',
     'Each Tick rising edge records one five-channel frame. Place frames in Data in acquisition order, '
     'preserving the channel order within each frame.',
     'Finish after four frames. Keep that completed recording available until Reset, even if further ticks '
     'arrive.',
     'Frames reports the number captured; the block performs acquisition only.'],
    ['After four distinct Tick edges, Frames=4 and Finished=TRUE; a fifth edge changes nothing.',
     'First Signals=[TRUE,FALSE,TRUE,FALSE,TRUE] occupies Data[1..5], not Data[6..10].'],
    ['Extract a self-contained acquisition task from the combined program.', 'Replace shared IN_OUT storage with private output history and explicit frame counting.'],
    'Checked one-based indexing, final-frame handling and no writes after completion.')

add('PC-006', 'Reversible Jog with Break-Before-Make', 'medium', 'equipment_interlock',
    'direction interlock timing persistent_state', [('agents4plc', 23), ('oscat', 430)],
    'Control a reversible drive with explicit mutual exclusion and contactor release time.',
    [('Left', 'BOOL', 'Left jog request'), ('Right', 'BOOL', 'Right jog request'), ('Permit', 'BOOL', 'Drive permissive')],
    [('RunLeft', 'BOOL', 'Left contactor command'), ('RunRight', 'BOOL', 'Right contactor command'), ('Conflict', 'BOOL', 'Both buttons requested')],
    ['Begin with both contactors off and the drive ready for either direction.',
     'Before commanding one direction, require the opposite contactor command to have been off for 100 ms.',
     'Loss of Permit removes both commands. Conflicting requests also remove both commands and set Conflict.',
     'Jog in the requested direction while its button remains held and the interlock permits it. Releasing a '
     'button withdraws its request.',
     'The contactor release interval continues to elapse while permission is absent. Never command both '
     'directions together.'],
    ['Switching directly from running left to a right-only request first produces both off; right starts ten invocations later if still requested.',
     'Both buttons TRUE always gives Conflict=TRUE and both outputs FALSE.'],
    ['Replace independent active-low source motor commands with active-high mutually exclusive requests.', 'Add the dead-time rule from INTERLOCK and specify scan accounting.'],
    'Checked simultaneous buttons, direction reversal, canceled pending requests and initial eligibility.', 'synthesized')

add('PC-007', 'Transactional Nine-Slot Warehouse', 'medium', 'inventory_control',
    'arrays arbitration edge capacity persistent_state', [('competition', 24)],
    'Maintain nine logical shelf slots for a small automated store.',
    [('Store', 'BOOL', 'Store request on rising edge'), ('Retrieve', 'BOOL', 'Retrieve request on rising edge'), ('Reset', 'BOOL', 'Empty all slots')],
    [('Occupied', 'ARRAY[1..9] OF BOOL', 'Current occupancy'), ('Count', 'USINT', 'Occupied slots'), ('Free', 'USINT', 'Free slots'),
     ('SelectedSlot', 'USINT', 'Slot changed this call, otherwise zero'), ('Status', 'WORD', '0 success/idle, 8001 full, 8002 empty, 8003 conflict')],
    ['Begin with an empty nine-slot store. Reset empties it and clears the operation result.',
     'Store and Retrieve each request one operation per rising edge. Conflicting requests are rejected with '
     '16#8003; Status and SelectedSlot describe only the current call.',
     'Fill from slot 9 towards slot 1; retrieve from slot 1 towards slot 9. Report 16#8001 for a full store and '
     '16#8002 for an empty retrieval.',
     'Report the selected slot for a successful operation and keep occupancy unchanged on rejection. Count and '
     'Free describe the resulting store.'],
    ['Two Store edges allocate slots 9 and 8; the next Retrieve edge frees slot 8.',
     'Simultaneous request edges change no slot and return 16#8003.'],
    ['Replace caller-owned occupancy with initialized internal storage.', 'Specify request edges, conflict rejection and per-call status clearing.'],
    'Checked full/empty boundaries, reversed allocation/retrieval order and count conservation.')

add('PC-008', 'Latched-Destination Conveyor Sorter', 'hard', 'material_handling',
    'sequence latching sensors timeout capacity persistent_state', [('competition', 44)],
    'Route one workpiece at a time to one of three unloading stations and count completed deliveries.',
    [('Start', 'BOOL', 'Start on rising edge'), ('PartPresent', 'BOOL', 'Part at loading station'), ('Destination', 'USINT', 'Requested station, 1..3'),
     ('AtStation', 'ARRAY[1..3] OF BOOL', 'Arrival sensors'), ('Unloaded', 'ARRAY[1..3] OF BOOL', 'Unload-complete signals'),
     ('Permit', 'BOOL', 'Motion permissive'), ('Reset', 'BOOL', 'Clear job, faults and counts')],
    [('Conveyor', 'BOOL', 'Conveyor run command'), ('Unload', 'ARRAY[1..3] OF BOOL', 'Unloading request'),
     ('Delivered', 'ARRAY[1..3] OF UINT', 'Saturating completed-delivery counters'), ('State', 'USINT', '0 idle, 1 travel, 2 unload, 3 fault'), ('Fault', 'BOOL', 'Latched rejected-job or process fault')],
    ['Begin idle with no deliveries recorded. Reset clears the job and counters. Motion permission is required '
     'in every state; its absence trips the controller and removes all commands.',
     'An idle Start edge submits the present workpiece and its destination. A missing part or a destination '
     'outside 1..3 trips the controller. For an accepted job, run the conveyor towards the submitted station.',
     'Stop at the assigned station and request unloading there. Allow up to 5 seconds of travel to receive its '
     'arrival indication.',
     'Allow up to 2 seconds from the unloading request for completion. A completed unload adds one delivery to '
     'that station, up to 65535, and returns the controller to idle.',
     'Each job keeps its assigned destination. Ignore unrelated station signals and further starts during a job. '
     'A missed deadline or lost permission latches Fault until Reset; only completed deliveries affect the '
     'counters.'],
    ['Start destination 2, then change Destination to 1: only AtStation[2] stops travel and only Unloaded[2] completes it.',
     'Arrival on the 500th travel call succeeds; without arrival that call faults.'],
    ['Replace three item databases with bounded delivery counters.', 'Latch destination and add precise arrival/unload timeout and permit rules.'],
    'Checked in-flight edits, stale unload signals at entry, boundary arrival and reset during motion.')

add('PC-009', 'Leak-Latched Tank Refill Controller', 'hard', 'process_control',
    'debounce timeout latch priority persistent_state', [('oscat', 160), ('oscat', 141)],
    'Refill a tank after a stable low-level indication and stop on a leak or excessive filling time.',
    [('LowLevel', 'BOOL', 'TRUE means replenishment needed'), ('Leak', 'BOOL', 'Leak indication'), ('Acknowledge', 'BOOL', 'Attempt fault clearance on rising edge')],
    [('Valve', 'BOOL', 'Refill valve command'), ('Alarm', 'BOOL', 'Latched fault'), ('Cause', 'USINT', '0 none, 1 leak, 2 refill timeout')],
    ['Begin with the refill valve closed and no alarm.',
     'A leak immediately closes the valve and records leak Cause=1, even during acknowledgment or a refill '
     'timeout.',
     'After a fault, the operator acknowledges with a new button press once the leak has cleared and the tank no '
     'longer calls for refill.',
     'Before opening the valve, require 20 consecutive low-level samples. Withdrawal of the low-level demand '
     'closes the valve and cancels any pending refill.',
     'Allow up to 30 seconds after opening for the low-level indication to clear. If refilling has not cleared '
     'the indication in that time, close the valve and latch refill-timeout Cause=2.',
     'Keep the valve closed while an alarm remains uncleared. Acknowledgment clears the fault record; it is not '
     'a refill command.'],
    ['Nineteen low-level calls keep Valve off; the twentieth opens it. Any intervening FALSE restarts the debounce.',
     'Leak while filling closes immediately. Acknowledge with LowLevel still TRUE cannot restart filling.'],
    ['Combine explicit debounce and refill timeout behavior.', 'Replace ESR messaging with deterministic cause codes and guarded edge acknowledgment.'],
    'Checked leak priority, interrupted debounce, timeout equality and safe acknowledgment conditions.', 'synthesized')

add('PC-010', 'Anti-Cycling Transfer Pump', 'hard', 'equipment_control',
    'minimum_dwell timing override persistent_state', [('oscat', 121), ('agents4plc', 5)],
    'Honor minimum pump on/off durations while allowing a permissive loss to stop immediately.',
    [('Demand', 'BOOL', 'Automatic demand'), ('Manual', 'BOOL', 'Manual demand subject to timing'), ('Permit', 'BOOL', 'TRUE allows operation')],
    [('Pump', 'BOOL', 'Run command'), ('Starts', 'UINT', 'Saturating start count')],
    ['Begin stopped and ready to start, with zero recorded starts. Automatic and manual requests both call for '
     'pumping.',
     'Use minimum running and stopped periods of 2 seconds and 1 second respectively, measured from the '
     'corresponding output transition.',
     'Loss of Permit stops the pump immediately, including during the minimum running period.',
     'When permitted, satisfy a pending request once the minimum stopped period has elapsed. Count actual starts '
     'up to 65535.',
     'After the minimum running period, keep running only while a request remains. A manual request uses the '
     'same timing and permission conditions.',
     'Elapsed stopped time includes time without permission. No periodic exercise cycle is required.'],
    ['A request can start on the initial call. Dropping it immediately still keeps Pump on until the 200th later call.',
     'Permit loss stops immediately; recovery before 100 off ticks cannot restart the pump.'],
    ['Extract anti-cycling behavior and add explicit permissive priority.', 'Remove implicit persistent hours, periodic exercise and vendor setup variables.'],
    'Checked first-call readiness, minimum dwell, manual semantics and forced-stop restart timing.', 'synthesized')

add('PC-011', 'Unique-ID Pallet Bay Manager', 'hard', 'inventory_control',
    'matrix identifiers allocation edge persistent_state', [('competition', 14)],
    'Track pallet IDs in a two-row, three-column staging bay.',
    [('Put', 'BOOL', 'Store on rising edge'), ('Take', 'BOOL', 'Retrieve on rising edge'), ('PalletId', 'UINT', 'Positive pallet ID'), ('Reset', 'BOOL', 'Empty the bay')],
    [('Slots', 'ARRAY[1..2,1..3] OF UINT', 'Zero means empty'), ('TakenId', 'UINT', 'Retrieved ID this call, otherwise zero'),
     ('Count', 'USINT', 'Occupied slots'), ('Status', 'WORD', '0 OK; 8001 full; 8002 empty; 8003 conflict; 8004 zero ID; 8005 duplicate ID')],
    ['Begin with an empty bay. Reset empties it. Put and Take each request one transaction per rising edge; '
     'TakenId and Status report the current transaction only.',
     'Reject conflicting transactions with 16#8003. Check a submitted ID for zero and duplication before '
     'reserving space, using 16#8004 and 16#8005 respectively; lack of space is 16#8001.',
     'Fill the highest row first and the highest free column within it. Retrieve from the lowest occupied row '
     'and then the lowest occupied column, returning its ID.',
     'Report 16#8002 when taking from an empty bay. A rejected transaction must leave the inventory intact. '
     'Count reports occupied locations; Take does not use PalletId.'],
    ['Store IDs 7 and 8: Slots[2,3]=7 and Slots[2,2]=8. The next Take returns 8.',
     'Trying to store ID=7 again reports 16#8005 even when the bay is full.'],
    ['Reduce the physical capacity and use zero ID as the occupancy representation.', 'Add ID uniqueness, atomic request arbitration and deterministic validation priority.'],
    'Checked two-dimensional traversal, duplicate precedence and retrieval order across row boundaries.')

add('PC-012', 'Priority Dispatch Queue with Stable Ties', 'hard', 'scheduling',
    'queue priority stability edge capacity persistent_state', [('competition', 1)],
    'Dispatch the lowest-priority-number maintenance job, retaining FIFO order among equal priorities.',
    [('Enqueue', 'BOOL', 'Add on rising edge'), ('Dispatch', 'BOOL', 'Remove on rising edge'), ('JobId', 'UINT', 'Nonzero job identifier'),
     ('Priority', 'USINT', 'Smaller values dispatch first'), ('Reset', 'BOOL', 'Clear queue')],
    [('Count', 'USINT', 'Queue length, 0..4'), ('DispatchedId', 'UINT', 'Removed ID this call, otherwise zero'),
     ('Status', 'WORD', '0 OK; 8001 full; 8002 empty; 8003 conflict; 8004 invalid/duplicate ID')],
    ['Begin with an empty four-job queue. Reset clears it. DispatchedId and Status describe the current call.',
     'Enqueue and Dispatch each request one operation per rising edge. Conflicting requests return 16#8003. '
     'Validate a new ID before checking space: zero or duplicate is 16#8004, and a full queue is 16#8001.',
     'Dispatch the waiting job with the smallest priority number. Jobs with equal priority keep their arrival '
     'order.',
     'An empty dispatch returns 16#8002. Rejected requests leave the waiting jobs intact. Once accepted, a job '
     'keeps its submitted ID and priority.'],
    ['Enqueue (ID,Priority)=(10,2),(20,1),(30,1); three dispatches return 20,30,10.',
     'Simultaneous Enqueue and Dispatch edges on a full queue reject both without freeing space.'],
    ['Turn minimum-value stack removal into stable job dispatch with explicit IDs.', 'Add duplicate rejection, fixed capacity and atomic conflict semantics.'],
    'Checked stable ties after removal, input latching, duplicate IDs and full/empty errors.')

add('PC-013', 'Round-Robin Shared Utility Arbiter', 'medium', 'scheduling',
    'arbitration fairness interlock persistent_state', [('oscat', 688)],
    'Allocate one shared utility connection among four requesting production stations.',
    [('Request', 'ARRAY[1..4] OF BOOL', 'Station requests'), ('Release', 'BOOL', 'Current owner releases on rising edge'),
     ('Enable', 'BOOL', 'Permit allocation'), ('Reset', 'BOOL', 'Clear owner and priority history')],
    [('Owner', 'USINT', '0 none, otherwise station 1..4'), ('Grant', 'ARRAY[1..4] OF BOOL', 'One-hot allocation')],
    ['Begin unallocated, with station 1 first in the rotation. Reset restores that allocation order.',
     'Disable withdraws any grant without restarting the rotation.',
     'A station keeps the connection until it withdraws its request or submits Release. Leave one unallocated '
     'scan between successive owners.',
     'When unallocated and enabled, give the connection to the next requesting station after the last owner, '
     'wrapping from 4 to 1.',
     'Grant identifies the sole owner. Requests express current demand; Release is a rising-edge notification '
     'from the current owner.'],
    ['With all requests TRUE, successive grants separated by release calls are 1,2,3,4,1.',
     'An owner dropping its request produces one all-off invocation before another owner is selected.'],
    ['Replace the source fixed/latest priority modes with a specified round-robin policy.', 'Add a release handshake and a one-scan ownership gap.'],
    'Checked wraparound, unrequested stations, disable history and release without an owner.', 'synthesized')

add('PC-014', 'Mode-Dependent Timed Signal Tower', 'medium', 'operator_interaction',
    'modes timing sequence indicators persistent_state', [('competition', 13), ('competition', 42)],
    'Provide unambiguous manual blinking and automatic sequence indications for an operator station.',
    [('Automatic', 'BOOL', 'Select automatic sequence'), ('ModeCode', 'USINT', 'Manual code, 0..3'), ('Reset', 'BOOL', 'Turn all lamps off and reset phase')],
    [('Green', 'BOOL', 'Green lamp'), ('Red', 'BOOL', 'Red lamp'), ('Yellow', 'BOOL', 'Yellow lamp'), ('Error', 'BOOL', 'Invalid manual code')],
    ['Reset turns the tower off and restarts its timing.',
     'Start each newly selected indication from its beginning. ModeCode selects only a manual indication.',
     'In automatic mode show green, red and yellow in turn for one second each, repeating with one lamp on at a '
     'time.',
     'Manual code 0 is all off. Code 1 holds green and blinks red at 0.5 Hz; code 2 holds red and blinks yellow '
     'at 1 Hz; code 3 holds yellow and blinks green at 1 Hz. Blinks have equal dark and lit intervals, starting '
     'dark.',
     'An unsupported manual code sets Error and turns the tower off. A valid selection clears Error and starts '
     'its indication anew after an invalid selection.'],
    ['Entering manual code 2 turns red on and yellow off. Yellow first turns on after 50 subsequent calls.',
     'Entering automatic starts green; red begins after 100 subsequent calls.'],
    ['Resolve the source contradiction that calls a 1 s off/1 s on signal 1 Hz.', 'Define 0.5 Hz as 100/100 ticks and 1 Hz as 50/50 ticks, with explicit mode-entry timing.'],
    'Checked periods, phase resets, ignored automatic ModeCode edits and invalid manual modes.', 'synthesized')

add('PC-015', 'Remote Device Activation Handshake', 'hard', 'equipment_control',
    'handshake sequence feedback timeout persistent_state', [('lgf', 93)],
    'Coordinate a remote device through abstract command and feedback signals without a vendor network API.',
    [('Activate', 'BOOL', 'Activation request on rising edge'), ('Deactivate', 'BOOL', 'Deactivation request on rising edge'),
     ('ActiveFeedback', 'BOOL', 'Remote active state'), ('Healthy', 'BOOL', 'Remote health'), ('Reset', 'BOOL', 'Clear logical state')],
    [('Command', 'BOOL', 'Requested remote activation'), ('State', 'USINT', '0 idle, 1 activating, 2 active, 3 deactivating, 4 fault'), ('Fault', 'BOOL', 'Latched protocol fault')],
    ['Begin idle with no command or fault. Reset clears the protocol. A deactivation request enters '
     'deactivating, withdraws the activation command and takes precedence over a simultaneous activation request.',
     'An idle activation request is accepted only from a healthy, inactive device; otherwise latch a fault. An '
     'accepted request asserts Command and enters activating.',
     'Allow up to one second after asserting Command for active feedback. Loss of health during activation is a '
     'fault.',
     'Once active, keep the command asserted while the device remains healthy and active. Another activation '
     'request does not begin a new handshake.',
     'On deactivation, allow up to one second for inactive feedback; health does not inhibit shutdown. Further '
     'deactivation requests do not extend that deadline.',
     'Activate and Deactivate request operations on rising edges. Process completion on calls after the command '
     'transition, accepting feedback at the deadline. A timeout or protocol fault latches State=4 with Command '
     'off until Reset.'],
    ['Activate with healthy inactive feedback enters activating; a later active feedback enters active. Deactivate then requests command off until feedback clears.',
     'No activation feedback for 100 subsequent calls produces State=4 and Command=FALSE.'],
    ['Replace hardware IDs, vendor APIs and nested diagnostics with an explicit command/feedback protocol.', 'Use latched fault recovery and bounded activation/deactivation timeouts.'],
    'Checked conflicting commands, entry-scan feedback, timeout boundaries and repeated deactivation requests.')
