"""Evaluator-only reasoning for the preferred task contracts, release 2.0.

These notes are generated into review packages, never into agent inputs.
An engineering preference is distinguished from a source requirement.
"""

REVIEWS = {}


def add(key, cue, preferred, alternative, basis, residual='None beyond the shared execution profile.'):
    REVIEWS[key] = dict(cue=cue, preferred=preferred, alternative=alternative,
                        basis=basis, residual=residual)


add('CP-001', 'An operator confirms completion after each physical operation.',
    'Use a fresh confirmation edge in the active stage, switch off the completed actuator, and advance one stage per call.',
    'Accept a button already held before its stage, or leave earlier actuators running.',
    'A past acknowledgment is not evidence that a later operation has finished. Stage ownership prevents stale confirmations and overlapping cleaning/filling commands.',
    'The source does not explicitly say edge-triggered. Fresh acknowledgments are the preferred operator-interaction design; stage-entry latency is an evaluation convention.')
add('CP-002', 'The FB reports per-bit rising and falling transitions every cycle.',
    'Remember the complete previous DWORD, initially zero; report transition masks, population counts and their Boolean reductions.',
    'Treat any changed bit as rising, or suppress all transitions on the first invocation.',
    'Separate directional masks preserve the stated meaning of each output. Zero initialization is the conventional non-retained PLC starting state.',
    'A first-sample baseline is also a possible acquisition policy; zero history is the selected initialization convention.')
add('CP-003', 'The source gives strict comparisons and says to exit on a parameter error.',
    'Retain alarm state at equality and during rejected configuration; report 8001 before 8002 and clear status after valid recovery.',
    'Clear an active alarm when configuration becomes invalid, or change state at equality.',
    'The strict switching conditions leave a hold region. Skipping the calculation preserves its previous result instead of reporting an unestablished normal condition.',
    'Negative hysteresis is outside the evaluated domain; the supplied error rules do not define it.')
add('CP-004', 'Runtime uses the actual invocation interval; emergency stop clears incomplete qualification.',
    'Require fresh continuous viscosity qualification after a stop, accumulate only enabled runtime, and keep maintenance informational.',
    'Reuse pre-stop debounce credit, wrap accumulated hours, or stop the pump at the maintenance threshold.',
    'Requalification avoids stale permissives; saturating diagnostic time preserves its monotonic maintenance meaning. The source explicitly separates maintenance from permission.',
    'Clearing completed qualification as well as incomplete timing is a conservative restart policy; the source only explicitly names incomplete timing.')
add('CP-005', 'The inhibition indicates five seconds since power-up, not motor acceleration.',
    'Advance power-up age during an emergency stop while suppressing the alarm and clearing debounce history.',
    'Restart or pause the power-up interval on each emergency stop.',
    'Time since power-up and permission to monitor are distinct quantities. A stop cannot make the equipment newly powered up.',
    'The first monitoring invocation is fixed by the evaluation clock; the wording alone does not select a scan-index convention.')
add('CP-006', 'The delay requires continuous demand and the counter records actual starts.',
    'Reset the delay on demand loss or emergency stop and increment a saturating count on each output rising transition.',
    'Accumulate disconnected demand intervals or count a held run command repeatedly.',
    'Interrupted demand has not met a continuous delay. Start counts represent events and should not become small again through integer wraparound.',
    'UINT saturation is the selected diagnostic overflow policy; overflow behavior is not specified by the source.')
add('CP-007', 'Start is a button, stop stops all pumps, and selections and priorities determine the running group.',
    'Latch a fresh start, give stop precedence, reevaluate selection while enabled, and resolve equal priorities by ascending index.',
    'Restart from a held start after stop release, or choose an unstable set on equal priorities.',
    'An intentional restart and deterministic selection avoid unintended restart and arbitrary pump switching. Equal-priority ordering follows the stable array order.',
    'Live priority changes and lower-index ties are deterministic policies, not unique industrial rules. Rotation by accumulated runtime would require data absent from this interface.')
add('CP-008', 'Disabled channels are not converted; invalid channels skip conversion; configuration is read-only.',
    'Preserve caller-owned values on skipped channels, pair arrays by ordinal position, and apply the listed mode error before the limit error.',
    'Zero skipped outputs, pair arrays by absolute index, or clamp raw input before scaling.',
    'Skipping a conversion leaves its destination alone. Ordinal pairing and scaling ranges are explicit; extra clamping changes the specified affine conversion.',
    'A successful retVal of zero and the listed validation order are selected status conventions.')
add('CP-009', 'Each new data point replaces the oldest; windowSizeReached distinguishes warm-up.',
    'Average available samples during warm-up, consume edges continuously, and clear history on reset, invalid size or a changed window size.',
    'Treat missing samples as measured zeros, replay a trigger after reset, or reinterpret old history after resizing.',
    'Unmeasured values must not bias the mean. Reset abandons pending acquisition; restarting a changed window gives the full-window flag a coherent meaning.',
    'Preserving the newest history across a size change is also a reasonable design. Clearing it is the chosen reconfiguration policy and should be reported as such.')
add('CP-010', 'The heater switches below/above the setpoint, with continuous-on protection and a mandatory wait.',
    'Hold demand at equality, force off on sensor fault or protection, and measure cooling independently of continued heat demand.',
    'Turn off at equality, pause the protection wait on sensor failure, or restart while protection is active.',
    'Only strict comparison events change the thermostat decision. The protection interval limits the actuator independently of the temperature controller.',
    'The prospective sixth-second command is suppressed after 500 on-scans. This exact discretization is a selected clock convention.')
add('CP-011', 'Arrival stops the conveyor; the operator then confirms that processing is complete.',
    'Require a fresh station-button edge after arrival, stop both directions on conflicting manual commands, and abort travel on a mode transfer.',
    'Reuse a button pressed during travel or select one direction arbitrarily when both are requested.',
    'Arrival and completion are different physical events. Requiring a new acknowledgment avoids moving an unprocessed part; a mode transfer withdraws the previous control authority.',
    'The one-call mode-transfer stop and sequence restart are selected transfer policies; the source does not specify recovery from a mid-route transfer.')
add('CP-012', 'Count rising valid faults, hold each triggered alarm, and cancel holding when validity is lost.',
    'Detect edges of valid AND fault, restart the hold for each such event, and keep the newest five timestamps with saturating diagnostics.',
    'Count the raw fault while invalid, or resume a stale holding interval after signal loss.',
    'Only a valid observation can establish a fault. Restored validity with an asserted fault is a new valid-fault transition under that signal definition.',
    'Rearming on validity recovery and saturation are preferred observation policies; a plant might instead track physical fault identity across a signal outage.')
add('CP-013', 'Occupancy and non-Night mode must remain true for the delay; only Auto uses energy saving.',
    'Reset timing on loss of either permissive, retain it across other mode changes, and compute the stated occupied/unoccupied offsets.',
    'Restart the delay on every selector change or apply energy saving to all modes.',
    'A change between Auto, Comfort and Economy does not interrupt either stated timing condition. The source gives each adjustment directly.')
add('CP-014', 'Four decimal-digit segments with value 0..255; the interface description says a valid address needs at most 15 characters.',
    'Accept one to three decimal digits per octet, including leading zeros; reject signs, whitespace, missing segments, excessive padding and out-of-range values.',
    'Accept arbitrarily padded decimal segments because their numeric values remain within range, or interpret leading zeros as octal.',
    'Bounded dotted-decimal octets fit the stated maximum address length and ordinary address-entry fields. The decimal-digit wording gives no basis for octal conversion.',
    'The numeric range alone does not bound leading zeros. The three-digit segment bound is the preferred engineering interpretation of the interface remark, rather than a logical consequence of the range alone.')
add('CP-015', 'The sequence ends by opening D; no empty-level completion condition is specified.',
    'Use inclusive upward thresholds, latch the submitted recipe, and leave D open at terminal delivery until an abort or a fresh automatic start.',
    'Invent a zero-level drain completion transition or silently change the recipe partway through a batch.',
    'The actuator state at the specified terminal action should persist unless another command changes it. A submitted batch recipe remains attached to that batch.',
    'Drain closure and automatic restart are absent from the source. Holding D is the minimal terminal interpretation; a physical drain-closure policy needs an additional requirement.')
add('CP-016', 'The part follows its process sequence and waits for the corresponding processing completion.',
    'Capture the route at start, use only the target sensor, and require a distinct completion event for each repeated station visit.',
    'Reroute an in-flight part after an input edit or consume a held completion for several process entries.',
    'A route belongs to the submitted part. Two process entries require two operations, even when their station number is identical.')
add('CP-017', 'One recipeIn and one status serve four operations, listed as query, add, delete and modify.',
    'Treat requests as events; perform at most one transaction, using the listed order; clear per-call flags, preserve a previous query result on failure, and clear only the ID on deletion.',
    'Execute multiple writes with a single ambiguous result, or repeatedly add a recipe while the request is held.',
    'Single-transaction admission keeps database updates and status atomic. The notes give a reproducible tie order, and deletion of only recipeID is explicit.',
    'Concurrent-operation precedence and the error for adding ID zero are not uniquely inferable. Listed-order arbitration and duplicate/invalid-ID code 8002 are explicit evaluator choices, not industrial standards.')
add('CP-018', 'Caller storage determines capacity/type; reset empties logical contents and need not overwrite data.',
    'Use a parametric circular FIFO, consume blocked edges, preserve item on rejected requests and preserve inactive storage.',
    'Hard-code an INT array, use a fixed capacity, or expose private pointers as extra inputs.',
    'Those alternatives violate the supplied ownership and generic interface. Physical head/tail layout is an implementation detail.',
    'Reset-time clearing of unused buffer cells is allowed by the source. The preferred implementation preserves them, but that optional clearing must not be scored as a failure.')
add('CP-019', 'Manual actions are held controls; single-step needs a new press; emergency stop stops all actions.',
    'Interlock opposing actions, gate each by its limit, consume Start edges, and require a new start at the home position after an automatic abort.',
    'Resume a partially completed automatic motion merely because the emergency contact recovered.',
    'Recovery of a permissive is not an operator start. Requiring a known initial pose avoids advancing a sequence whose physical progress is no longer established.',
    'Abort-to-home restart is a selected recovery policy. The source does not provide homing outputs or specify how to recover a mid-cycle pose.')
add('CP-020', 'Qualified weight sets the later firing temperature; rejection has an output but no duration parameter.',
    'Capture accepted weight at completion, hold the resulting firing temperature, and keep rejection active until the weight-station sensor clears.',
    'Continuously recalculate the temperature from an unrelated later reading or issue an arbitrary-duration rejection pulse.',
    'The firing setting belongs to the accepted product. Available removal feedback provides a completion condition without inventing a pulse duration.',
    'A pulse-operated ejector would need a pulse duration or device contract. Holding rejection and aborting on mode transfer are the selected device assumptions.')

add('LP-001', 'Only selected equipment-status positions are compared.',
    'Mask the XOR and count the remaining bits; an empty comparison agrees.',
    'Count unused differences or return a stale result for a zero mask.',
    'An unused contact cannot invalidate the selected status. A mismatch count of zero and agreement describe the same comparison.')
add('LP-002', 'A selectable-width reflected Gray encoder produces an unsigned position.',
    'Validate width and unused bits, then decode the full reflected code.',
    'Treat Gray as ordinary binary or silently discard high bits.',
    'Discarding unexpected register bits hides a malformed encoder reading; reflected Gray specifies a unique integer conversion.')
add('LP-003', 'Only the correction outside the deadband is applied, without a step at the edge.',
    'Subtract the signed band width outside the interval and output zero inside it.',
    'Pass through the entire original command once it crosses the threshold.',
    'Pass-through introduces the very step excluded by the actuator requirement. The continuous characteristic also fixes equality at zero.')
add('LP-004', 'Cooling changes above the upper and below the lower limit.',
    'Retain demand inside the band and at equality; reset or invalid limits clear it.',
    'Recompute demand from one threshold or switch at equality.',
    'Two strict switching events define hysteresis and leave the previous decision in force otherwise.')
add('LP-005', 'Sample announces a newly accepted measurement; reset leaves nothing pending.',
    'Use one sample per edge, consume an edge during reset, and seed both extrema from the first accepted value.',
    'Count each held scan or retain zero as an extrema sentinel after a first nonzero sample.',
    'An event is not an acquisition enable. Only measured values belong in the statistics; Valid distinguishes empty history.')
add('LP-006', 'A rolling median uses available measurements and preserves acquisition order.',
    'Average the middle pair for even warm-up counts and replace the oldest acquired sample when full.',
    'Pad with zeros, choose an arbitrary middle element, or replace an element of the sorted order.',
    'The statistical median and rolling acquisition history determine the answer without prescribing an in-place sorting algorithm.')
add('LP-007', 'A bounded speed demand approaches its request at a rate per second.',
    'Convert rates using 0.01 seconds, clamp the target and stop at it without overshoot.',
    'Apply the rate per scan or oscillate across the target with fixed-size steps.',
    'Units determine the increment; approaching a setpoint means settling there. Disable preserves the held demand and reset explicitly clears it.')
add('LP-008', 'The frame format fixes polynomial, initial register, bit order and final operation.',
    'Apply the stated 16-bit recurrence to the active prefix; an empty payload leaves the initial register.',
    'Use a reflected CRC variant, process inactive bytes or use zero initialization.',
    'CRC variants are protocol choices and therefore remain explicit in the question. The implementation algorithm can be derived from those parameters.')
add('LP-009', 'Only intervals bounded by consecutive accepted measurements are integrated.',
    'Prime history without adding volume, use the trapezoid between successive valid samples, and discard continuity after a pause or rejected interval.',
    'Bridge a disabled gap or assume a missing sample had zero flow.',
    'Neither missing measurement has been accepted; counting that interval would invent transferred volume.')
add('LP-010', 'Start submits one profile; pause suspends progress and completion remains available.',
    'Capture configuration at acceptance, present its first point, advance only on later unpaused scans and latch completion.',
    'Apply live configuration edits, charge time before the initial point is presented, or pulse Done for one scan.',
    'A submitted job has stable identity and timing. Pause stops its clock, not its admission, and a retained result supports a slower caller.')
add('LP-011', 'Bytes arrive in a declared wire order and the register is unsigned.',
    'Assemble all 32 bits by position without altering caller storage.',
    'Use host byte order or sign-extend individual bytes.',
    'Wire representation is independent of host memory layout. Unsigned assembly preserves the high bit.')
add('LP-012', 'The entire HMI field must be an integer; partial conversion is excluded.',
    'Consume every character, permit the optional sign and leading zeros, and reject range overflow before arithmetic wraps.',
    'Accept a numeric prefix, ignore surrounding spaces or allow an intermediate overflow.',
    'An HMI validation result must describe the entered field, not a convenient prefix. The numeric domain explicitly includes -32768.')
add('LP-013', 'A fresh batch summary accounts for every active measurement once.',
    'Clear counts each call, honor the displayed interval endpoints and ignore inactive array entries.',
    'Accumulate across batches or count a boundary in two bins.',
    'The interface defines a disjoint partition. Count conservation follows from classifying each active observation exactly once.')
add('LP-014', 'Use only a valid calibration table and clamp outside its range.',
    'Validate the whole table, interpolate between adjacent points and mark Clamped only strictly outside the endpoints.',
    'Validate only the interval used by the current reading or mark an exact endpoint as clamped.',
    'A table-level configuration error is independent of the present sensor reading; an endpoint is a calibrated point.')
add('LP-015', 'The complete reading is four packed decimal thumbwheel digits.',
    'Validate every nibble, decode decimal place values and reject any digit A..F.',
    'Ignore an invalid leading nibble or interpret the WORD as an ordinary binary integer.',
    'Every thumbwheel contributes a decimal digit, including a leading position; no digit can represent a hexadecimal letter.')
add('PC-001', 'A diagnostic panel reports the contact chain; restart authorization belongs to its caller.',
    'Use active-low stop indications, AND the healthy contacts and gate the current request without a latch.',
    'Add restart memory or choose a changing fault index while the same contacts remain open.',
    'The panel supplies a current permissive, while the external controller owns restart. The lowest-index display is an explicit diagnostic convention.')
add('PC-002', 'The operator presses once to request and again to withdraw; unavailable presses are discarded.',
    'Toggle on fresh presses and clear on reset or lost availability, consuming blocked edges.',
    'Toggle every scan or replay a held press when availability returns.',
    'One gesture denotes one change. Restoring availability is not a new gesture.')
add('PC-003', 'Each press selects the next service pattern; reset returns to off.',
    'Advance once per press, wrap after all-on and let reset cancel a simultaneous advance.',
    'Advance while held or show lamps from the previous pattern.',
    'The display and reported pattern refer to the same selection. Reset establishes a known display rather than queuing a later change.')
add('PC-004', 'A sample announces one observation; only usable observations enter extrema.',
    'Seed extrema with the first usable latency, count each rejected event once and saturate the diagnostic count.',
    'Use zero as a measured minimum or repeatedly count a held invalid sample.',
    'Zero is outside the usable domain, and a held notification is still one observation.')
add('PC-005', 'A finished recording is kept available until reset.',
    'Store four complete frames in chronological/channel order and ignore all later ticks.',
    'Roll the buffer or overwrite the last frame after completion.',
    'The downstream diagnostic consumer needs a stable completed recording; the task specifies a finite capture rather than a rolling history.')
add('PC-006', 'Jog requests persist only while held and require the opposite command off for 100 ms.',
    'Use break-before-make timing, deenergize on conflict or lost permission, and cancel withdrawn requests.',
    'Latch a pending reversal or count the scan that still had the opposite output on as released time.',
    'A canceled jog is no longer authorized. Release time starts when the old command is removed and continues while permission is absent.')
add('PC-007', 'Store and Retrieve are individual transactions and their result describes the current call.',
    'Reject simultaneous edges atomically, follow the stated shelf order and clear transient result fields on idle calls.',
    'Retrieve first to make room for a simultaneous store or retain an old SelectedSlot as a new result.',
    'The conflict code specifies rejection; unchanged occupancy and a per-call result keep transaction status consistent.')
add('PC-008', 'A job has an assigned destination and up to a stated time to supply each feedback.',
    'Capture the destination, accept matching feedback at the deadline, enter unloading before consuming unload completion and count only completed deliveries.',
    'Reroute from live input edits, fault before examining deadline feedback or use another station sensor.',
    'Job identity and causality fix the sensor association. A deadline includes a completion observed at that deadline.')
add('PC-009', 'Acknowledge clears a fault once the leak and refill demand have cleared; it is not a refill command.',
    'Require a fresh acknowledgment under those conditions, give leak priority and close normally when low level clears at the deadline.',
    'Clear an active leak, reopen on acknowledgment or time out despite completed filling.',
    'Acknowledgment cannot remove the physical fault or substitute for a demand qualification. Completion removes the timeout condition.')
add('PC-010', 'Both request sources share minimum dwell; loss of permission stops immediately.',
    'Override minimum-on time for permission loss, restart minimum-off time at the actual stop and let it elapse during the outage.',
    'Let manual bypass permission or restart immediately on permission recovery.',
    'The equipment dwell constraint belongs to the pump rather than the request source. It measures physical command transitions.')
add('PC-011', 'IDs identify pallets and each call handles one transaction.',
    'Validate ID before space, reject conflicts without mutation and allocate/retrieve in the stated row/column order.',
    'Treat an existing ID as a new pallet or modify part of the inventory before discovering an error.',
    'Identity validation precedes reservation. An unsuccessful inventory transaction cannot consume or release a location.')
add('PC-012', 'Equal-priority jobs retain arrival order and accepted jobs keep their submitted values.',
    'Store ID/priority at enqueue, remove the earliest lowest-priority item and preserve remaining order.',
    'Read current input fields at dispatch or reorder ties after an earlier removal.',
    'A queue entry denotes a particular submitted job. Stable ties apply throughout its waiting lifetime.')
add('PC-013', 'The rotation continues after the last owner, including across disable.',
    'Retain ownership until release/withdrawal, preserve the rotation marker and insert the stated unallocated scan.',
    'Preempt an active owner or restart every reenable at station 1.',
    'Ownership must be stable during use. Restarting the rotation at each disable would systematically favor one requester; eventual service still depends on owners releasing.')
add('PC-014', 'Newly selected indications start from the beginning; ModeCode is manual-only.',
    'Reset phase on effective selection changes, ignore ModeCode edits in automatic mode and use the stated dark-first equal-duty blinks.',
    'Restart automatic timing on an irrelevant manual-code edit or treat 0.5 Hz as a half-second period.',
    'Only the active selection determines the display. Frequency and equal duty determine the interval lengths.')
add('PC-015', 'Deactivation withdraws the command; repeated requests do not extend its deadline.',
    'Give deactivation precedence, accept boundary completion, ignore health during shutdown and latch protocol faults.',
    'Delay shutdown for health recovery, restart its timer on each press or fault before checking due feedback.',
    'Removal of an activation command does not require a healthy device. A fixed deadline prevents repeated requests from keeping a failed handshake alive.')
