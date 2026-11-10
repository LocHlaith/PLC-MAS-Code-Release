"""Authored predicate-LTL contracts and manual test procedures, release 2.0.

Edit this source, then run datasets/tools/dataset.py build and validate.
Predicates are mathematical definitions, not executable ST or free Booleans.
"""

SPECS = {}


def add(key, conventions, state, rules, cases):
    properties = [dict(id='P00', name='Initialization', formula='initial',
                       predicate='initial', definition=state, covers='Initialization')]
    for index, (name, definition, covers) in enumerate(rules, 1):
        atom = f'p{index:02}'
        properties.append(dict(id=f'P{index:02}', name=name, formula=f'G({atom})',
                               predicate=atom, definition=definition, covers=covers))
    SPECS[key] = dict(version='2.0', semantics='predicate-ltl-scan-v1',
                      conventions=conventions, properties=properties,
                      test_cases=[dict(id=f'T{i:02}', procedure=p, expected=e)
                                  for i, (p, e) in enumerate(cases, 1)])


add('LP-001', 'Use unsigned 32-bit XOR, AND and population count.', 'No persistent state.', [
    ('Masked difference', 'd = (Actual XOR Expected) AND Mask; MismatchCount = popcount(d).', 'R1,R2'),
    ('Match equivalence', 'Match <-> (MismatchCount = 0).', 'R2'),
    ('Zero mask', 'Mask = 0 -> (Match AND MismatchCount = 0).', 'R3'),
    ('Range', '0 <= MismatchCount <= 32.', 'R2')], [
    ('Set Actual=16#FFFFFFFF, Expected=0, Mask=16#FFFFFFFF; then set Mask=0.', 'First: Match=FALSE, MismatchCount=32. Next: TRUE, 0.')])

add('LP-002', 'Bits are indexed from zero; all arithmetic is unsigned.', 'No persistent state.', [
    ('Input validation', 'valid <-> (1 <= Width <= 16 AND Gray < 2^Width); Error <-> NOT valid.', 'R1,R3'),
    ('Gray decoding', 'valid -> (b[Width-1]=bit(Gray,Width-1); b[i]=b[i+1] XOR bit(Gray,i) for i=Width-2 down to 0; Position=sum(b[i]*2^i, i=0..Width-1)).', 'R2'),
    ('Rejection', 'NOT valid -> Position=0.', 'R3')], [
    ('Call with Width=1, Gray=1; then Width=0; then Width=16, Gray=16#8000.', 'Position=1/Error=FALSE; 0/TRUE; 65535/FALSE.')])

add('LP-003', 'The stated finite input domain |Command|, |Band| <= 1e6 applies.', 'No persistent state.', [
    ('Error flag', 'Error <-> (Band < 0).', 'R1'),
    ('Invalid band', 'Band < 0 -> Correction=0.', 'R1'),
    ('Deadband', 'Band >= 0 -> Correction = if Command>Band then Command-Band else if Command < -Band then Command+Band else 0.', 'R2,R3')], [
    ('With Band=2 apply Command=-2, 0, 2, 3.', 'Correction=0,0,0,1; Error=FALSE throughout.')])

add('LP-004', 'Use current thresholds on every scan, including after changes.', 'pre(Demand)=FALSE.', [
    ('Validation', 'Error <-> (OnLimit <= OffLimit).', 'R1'),
    ('Reset and error priority', '(Reset OR Error) -> NOT Demand.', 'R2'),
    ('Switching and hold', 'NOT Reset AND NOT Error -> Demand = if Temperature>OnLimit then TRUE else if Temperature<OffLimit then FALSE else pre(Demand).', 'R2,R3')], [
    ('Set demand with Temperature=31, OnLimit=30, OffLimit=25; assert Reset while Temperature stays 31; release Reset.', 'Demand=TRUE,FALSE,TRUE.')])

add('LP-005', 'rise(Sample) uses the common edge observer.', 'pre(Minimum)=pre(Maximum)=0; pre(Valid)=FALSE.', [
    ('Reset', 'Reset -> (Minimum=0 AND Maximum=0 AND NOT Valid).', 'R1'),
    ('First sample', 'NOT Reset AND rise(Sample) AND NOT pre(Valid) -> (Minimum=Value AND Maximum=Value AND Valid).', 'R2'),
    ('Further sample', 'NOT Reset AND rise(Sample) AND pre(Valid) -> (Minimum=min(pre(Minimum),Value) AND Maximum=max(pre(Maximum),Value) AND Valid).', 'R2'),
    ('No sample', 'NOT Reset AND NOT rise(Sample) -> hold(Minimum,Maximum,Valid).', 'R2,R3')], [
    ('Reset with Sample=TRUE; release Reset keeping Sample=TRUE; then release and repress Sample with Value=-7.', 'Empty state persists through the held input; the new edge sets both extrema to -7 and Valid=TRUE.')])

add('LP-006', 'H is a chronological observer list of accepted values, oldest first. Values are in [-1e6,1e6].', 'H0=[]; pre(Median)=pre(Count)=0.', [
    ('Window update', 'H = if Reset then [] else if rise(Sample) then suffix5(H0 ++ [Value]) else H0.', 'R1,R3'),
    ('Median and length', 'Count=len(H); Median=0 if Count=0, otherwise median(sort(copy(H))); for even Count use the mean of the two central entries.', 'R2,R3'),
    ('Bound', '0 <= Count <= 5 AND (Count>0 -> min(H)<=Median<=max(H)).', 'R1,R4')], [
    ('Accept -2,-2,8 on separate rising edges; hold Sample=TRUE while changing Value to 100; then reset.', 'Median=-2, Count=3 before reset, including the held scan; reset gives 0,0.')])

add('LP-007', 'c=clamp(Target,0,100); dt=0.01 seconds.', 'pre(OutputValue)=0.', [
    ('Rate validation', 'Error <-> NOT (0<UpPerSecond<=10000 AND 0<DownPerSecond<=10000).', 'R1'),
    ('Reset', 'Reset -> OutputValue=0.', 'R2'),
    ('Hold', 'NOT Reset AND (Error OR NOT Enable) -> hold(OutputValue).', 'R2'),
    ('Ramp', 'NOT Reset AND NOT Error AND Enable -> OutputValue = if c>=pre(OutputValue) then min(c,pre(OutputValue)+0.01*UpPerSecond) else max(c,pre(OutputValue)-0.01*DownPerSecond).', 'R3,R4'),
    ('Output bounds', '0<=OutputValue<=100.', 'R3')], [
    ('From OutputValue=10, disable and set Target=100; then enable with UpPerSecond=0; then assert Reset.', 'Output stays 10 through disable and invalid rate; Error=TRUE with zero rate; Reset produces 0 while Error remains TRUE.')])

add('LP-008', 'crc(data,n) is the finite recurrence below; each shift is masked to 16 bits.', 'No persistent state.', [
    ('Length validation', 'Error <-> Length>32; Error -> Checksum=0.', 'R4'),
    ('CRC recurrence', 'Length<=32 -> (Checksum is the final c of this finite recurrence: start c=16#FFFF; for each of the first Length bytes set c=c XOR (byte<<8), then repeat eight times c=((c<<1) AND 16#FFFF) XOR (16#1021 if old bit15(c)=1 else 0). For Length=0 use the initial c).', 'R1,R2,R3'),
    ('Input preservation', 'Data_after=Data_before.', 'R4')], [
    ('Call with Length=1, Data[0]=0; change all inactive bytes and repeat; then use Length=0.', 'Checksum=16#E1F0 on both one-byte calls; then 16#FFFF. Error=FALSE.')])

add('LP-009', 'v0 is the previous accepted Flow, h0 its validity. Observer post-state is v,h. a=0.005*(v0+Flow).', 'pre(Volume)=0; h0=FALSE; v0=0.', [
    ('Reset', 'Reset -> (Volume=0 AND NOT Error AND NOT h).', 'R1'),
    ('Disabled', 'NOT Reset AND NOT Enable -> (hold(Volume) AND NOT Error AND NOT h).', 'R2'),
    ('Invalid flow', 'NOT Reset AND Enable AND NOT (0<=Flow<=1000) -> (hold(Volume) AND Error AND NOT h).', 'R2'),
    ('Prime', 'NOT Reset AND Enable AND 0<=Flow<=1000 AND NOT h0 -> (hold(Volume) AND NOT Error AND h AND v=Flow).', 'R3'),
    ('Integrate', 'NOT Reset AND Enable AND 0<=Flow<=1000 AND h0 -> if pre(Volume)+a>1e9 then (hold(Volume) AND Error AND NOT h) else (Volume=pre(Volume)+a AND NOT Error AND h AND v=Flow).', 'R4,R5'),
    ('Volume bounds', '0<=Volume<=1e9.', 'R5')], [
    ('Enable with Flow=2, then Flow=-1, then Flow=4, then Flow=4.', 'Volume=0,0,0,0.04; Error=FALSE,TRUE,FALSE,FALSE. The invalid sample breaks integration history.')])

add('LP-010', 'Observer C stores accepted Points and DurationTicks. j in 1..3 and t track the active segment. valid means all points in [-1000,1000] and all durations in 1..60000.', 'pre(Value)=0; pre(Busy)=pre(Done)=pre(Error)=FALSE; C empty; j0=1; t0=0.', [
    ('Reset', 'Reset -> (Value=0 AND NOT Busy AND NOT Done AND NOT Error AND C empty AND j=1 AND t=0).', 'R1'),
    ('Start', 'NOT Reset AND NOT pre(Busy) AND rise(Start) -> if valid then (C=current configuration AND j=1 AND t=0 AND Value=Points[0] AND Busy AND NOT Done AND NOT Error) else (hold(Value) AND NOT Busy AND NOT Done AND Error).', 'R2'),
    ('Pause', 'NOT Reset AND pre(Busy) AND Pause -> hold(Value,Busy,Done,Error,C,j,t).', 'R5'),
    ('Advance', 'NOT Reset AND pre(Busy) AND NOT Pause -> (let u=t0+1, d=C0.DurationTicks[j0]: Value=C0.Points[j0-1]+(C0.Points[j0]-C0.Points[j0-1])*u/d; C=C0; Error=FALSE; if u<d then (j=j0 AND t=u AND Busy AND NOT Done) else if j0<3 then (j=j0+1 AND t=0 AND Busy AND NOT Done) else (NOT Busy AND Done AND j=j0 AND t=d)).', 'R3,R4'),
    ('Idle hold', 'NOT Reset AND NOT pre(Busy) AND NOT rise(Start) -> hold(Value,Busy,Done,Error,C,j,t).', 'R5')], [
    ('Start while Pause=TRUE using Points=[1,2,3,4], durations=[1,1,1]; hold Pause for two scans; unpause for three.', 'Value starts at 1, holds 1 twice, then 2,3,4; Busy clears and Done sets on the third advance.')])

add('LP-011', 'Unsigned byte arithmetic; input memory is observed before and after invocation.', 'No persistent state.', [
    ('Byte assembly', 'Value=sum(Bytes[i]*2^(8*i),i=0..3) if LittleEndian else sum(Bytes[i]*2^(8*(3-i)),i=0..3).', 'R1,R2'),
    ('Read only', 'Bytes_after=Bytes_before.', 'R2')], [
    ('Use Bytes=[16#80,0,0,1]; switch LittleEndian from FALSE to TRUE.', 'Value changes from 16#80000001 to 16#01000080 without changing Bytes.')])

add('LP-012', 'Parse using unbounded mathematical integers in the predicate; an implementation must check before machine-integer overflow. ASCII grammar is [+-]?[0-9]+ over the complete string.', 'No persistent state.', [
    ('Acceptance', 'valid <-> (Text matches the complete grammar AND its signed decimal integer n satisfies -32768<=n<=32767); Error <-> NOT valid.', 'R1,R2,R4'),
    ('Value', 'Value=n if valid else 0.', 'R3')], [
    ('Apply Text="-0", "+", "9999999999999999", "-32769" on successive calls.', 'Value=0 for all; Error=FALSE,TRUE,TRUE,TRUE.')])

add('LP-013', 'Intervals B0=[0,10), B1=[10,20), B2=[20,30), B3=[30,40].', 'No persistent state.', [
    ('Validation', 'Error <-> Count>16; Error -> (all Bins=0 AND Outside=0).', 'R3'),
    ('Bin membership', 'Count<=16 -> (for j=0..3: Bins[j]=cardinality({i:0<=i<Count AND Values[i] in Bj}); Outside=cardinality({i:0<=i<Count AND (Values[i]<0 OR Values[i]>40)})).', 'R1,R2'),
    ('Conservation and preservation', 'Count<=16 -> sum(Bins)+Outside=Count; Values_after=Values_before.', 'R4')], [
    ('Set Count=1 and Values[0]=40; then Count=0; then Count=17.', 'Bins=[0,0,0,1], Outside=0; then all counts zero/Error=FALSE; then all counts zero/Error=TRUE.')])

add('LP-014', 'All numeric inputs are finite and bounded as in the task. Exact inequalities apply to table validation.', 'No persistent state.', [
    ('Table validation', 'Error <-> exists i in 0..3: X[i+1]-X[i]<0.001.', 'R1,R2'),
    ('Invalid result', 'Error -> (Value=0 AND NOT Clamped).', 'R2'),
    ('Endpoints', 'NOT Error -> (Clamped <-> (InputValue<X[0] OR InputValue>X[4])); InputValue<X[0] AND NOT Error -> Value=Y[0]; InputValue>X[4] AND NOT Error -> Value=Y[4].', 'R3'),
    ('Interpolation', 'NOT Error AND X[0]<=InputValue<=X[4] -> for any interval i with X[i]<=InputValue<=X[i+1]: Value=Y[i]+(Y[i+1]-Y[i])*(InputValue-X[i])/(X[i+1]-X[i]).', 'R4'),
    ('Read only', 'X_after=X_before AND Y_after=Y_before.', 'Interface')], [
    ('Use X=[0,1,2,3,3], Y=[0,1,2,3,4], InputValue=-1; then repair X[4]=4 and use InputValue=4.', 'Invalid far-end interval still gives Error=TRUE, Value=0, Clamped=FALSE; repaired exact knot gives 4,FALSE,FALSE.')])

add('LP-015', 'd[i]=(Packed >> (4*i)) AND 15 for i=0..3.', 'No persistent state.', [
    ('Digit validation', 'Error <-> exists i in 0..3: d[i]>9.', 'R1'),
    ('Decimal value', 'BatchNumber=0 if Error else sum(d[i]*10^i,i=0..3).', 'R2,R3')], [
    ('Use Packed=16#A000,16#0000,16#0009 on successive calls.', 'BatchNumber=0,0,9; Error=TRUE,FALSE,FALSE.')])

add('PC-001', 'Contacts are normally closed and TRUE means healthy.', 'No persistent state.', [
    ('Contact indications', 'For i=1..3: ActiveStop[i]=NOT ContactOK[i].', 'R1'),
    ('Permissive', 'Permit=AND(ContactOK[1..3]); RunCommand=Request AND Permit.', 'R1,R2'),
    ('First fault', 'FirstOpen=min({i:NOT ContactOK[i]}) if any contact is open, otherwise 0.', 'R2,R3')], [
    ('Request continuously with all contacts healthy; open contact 1; restore it.', 'RunCommand=TRUE,FALSE,TRUE; FirstOpen=0,1,0 with immediate recovery.')])

add('PC-002', 'Button history updates on every scan.', 'pre(Requested)=FALSE.', [
    ('Clear priority', 'Reset OR NOT Available -> NOT Requested.', 'R1'),
    ('Toggle', 'NOT Reset AND Available -> Requested = pre(Requested) XOR rise(Button).', 'R2,R3')], [
    ('Press Button while Available=FALSE; recover Available while holding Button; release then press.', 'Requested stays FALSE until the final fresh edge, when it becomes TRUE.')])

add('PC-003', 'All outputs derive from the post-update Pattern.', 'pre(Pattern)=0; all previous lamps FALSE.', [
    ('Pattern recurrence', 'Pattern=0 if Reset else (pre(Pattern)+1) mod 5 if rise(Advance) else pre(Pattern).', 'R1,R2,R3'),
    ('Lamp decoding', 'Green <-> Pattern in {1,4}; Red <-> Pattern in {2,4}; Yellow <-> Pattern in {3,4}.', 'R2,R3')], [
    ('Reach Pattern=4; assert Reset and Advance together; release Reset while holding Advance.', 'Pattern=0 and lamps off on both scans; the blocked edge is consumed.')])

add('PC-004', 'ok = NodeOK AND 1<=LatencyMs<=60000.', 'All previous outputs zero/FALSE.', [
    ('Reset', 'Reset -> all outputs zero/FALSE.', 'R1'),
    ('Invalid observation', 'NOT Reset AND rise(Sample) AND NOT ok -> (ErrorCount=min(65535,pre(ErrorCount)+1) AND hold(MinLatencyMs,MaxLatencyMs,HaveValid)).', 'R2'),
    ('Valid observation', 'NOT Reset AND rise(Sample) AND ok -> (hold(ErrorCount) AND HaveValid AND MinLatencyMs=(min(pre(MinLatencyMs),LatencyMs) if pre(HaveValid) else LatencyMs) AND MaxLatencyMs=(max(pre(MaxLatencyMs),LatencyMs) if pre(HaveValid) else LatencyMs)).', 'R3'),
    ('Hold', 'NOT Reset AND NOT rise(Sample) -> hold(ErrorCount,MinLatencyMs,MaxLatencyMs,HaveValid).', 'R3')], [
    ('Accept LatencyMs=1 and 60000 with NodeOK=TRUE; then accept 60001; then reset.', 'Extrema 1 and 60000, HaveValid=TRUE, ErrorCount=1 before reset; reset clears all outputs.')])

add('PC-005', 'Use pre(Frames) when choosing the destination slice.', 'All Data FALSE; pre(Frames)=0; pre(Finished)=FALSE.', [
    ('Reset', 'Reset -> (all Data FALSE AND Frames=0 AND NOT Finished).', 'R1'),
    ('Capture', 'NOT Reset AND rise(Tick) AND pre(Frames)<4 -> (Data[5*pre(Frames)+i]=Signals[i] for i=1..5; every other Data element holds; Frames=pre(Frames)+1).', 'R2'),
    ('Hold', 'NOT Reset AND (NOT rise(Tick) OR pre(Frames)=4) -> hold(Data,Frames).', 'R3'),
    ('Completion', 'Finished <-> Frames=4; 0<=Frames<=4.', 'R3,R4')], [
    ('Capture one all-TRUE frame; capture a second all-FALSE frame on a new edge; reset with Tick=TRUE.', 'Frames=2, Data[1..5]=TRUE, Data[6..20]=FALSE before reset; reset clears all data and consumes the edge.')])

add('PC-006', 'Observer l,r counts off-time in ticks. Updated counters are used immediately in the output rule.', 'pre(RunLeft)=pre(RunRight)=FALSE; l0=r0=10.', [
    ('Off counters', 'l=0 if pre(RunLeft) else min(10,l0+1); r=0 if pre(RunRight) else min(10,r0+1).', 'R1,R2,R5'),
    ('Conflict', 'Conflict=Left AND Right.', 'R3'),
    ('Commands', 'RunLeft=Permit AND Left AND NOT Right AND r>=10; RunRight=Permit AND Right AND NOT Left AND l>=10.', 'R3,R4'),
    ('Exclusion', 'NOT (RunLeft AND RunRight).', 'R5')], [
    ('Run left; switch to right only for five scans; cancel both requests through another ten scans.', 'Both commands stay FALSE after the left command ends; cancellation prevents any deferred right start.')])

add('PC-007', 'O0 is pre(Occupied). s=rise(Store), r=rise(Retrieve).', 'O0 all FALSE; pre(Count)=0; pre(Free)=9; pre(SelectedSlot)=pre(Status)=0.', [
    ('Reset', 'Reset -> (all Occupied FALSE AND SelectedSlot=0 AND Status=0).', 'R1'),
    ('Conflict', 'NOT Reset AND s AND r -> (Occupied=O0 AND SelectedSlot=0 AND Status=16#8003).', 'R2'),
    ('Store', 'NOT Reset AND s AND NOT r -> if all O0 then (Occupied=O0 AND SelectedSlot=0 AND Status=16#8001) else (SelectedSlot=max({i:NOT O0[i]}) AND Occupied=O0 with that slot TRUE AND Status=0).', 'R3'),
    ('Retrieve', 'NOT Reset AND r AND NOT s -> if no O0 then (Occupied=O0 AND SelectedSlot=0 AND Status=16#8002) else (SelectedSlot=min({i:O0[i]}) AND Occupied=O0 with that slot FALSE AND Status=0).', 'R3'),
    ('Idle and counts', 'NOT Reset AND NOT s AND NOT r -> (Occupied=O0 AND SelectedSlot=Status=0); Count=popcount(Occupied); Free=9-Count.', 'R2,R4')], [
    ('Issue nine Store edges separated by FALSE scans, then a tenth; retrieve once; call idle.', 'Full store reports 8001 without change; retrieval selects slot 1 and Count=8; idle clears Status and SelectedSlot.')])

add('PC-008', 'q0=pre(State); d is latched destination; t,u count later travel/unload calls. Rules below apply in priority order: Reset, loss of Permit, then the q0 branch. Each branch executes once.', 'All previous outputs zero/FALSE; d0=t0=u0=0.', [
    ('Overrides', 'Reset -> (State=0 AND NOT Fault AND NOT Conveyor AND all Unload FALSE AND all Delivered=0 AND d=t=u=0); NOT Reset AND NOT Permit -> (State=3 AND Fault AND NOT Conveyor AND all Unload FALSE AND hold(Delivered,d,t,u)).', 'R1'),
    ('Idle', 'NOT Reset AND Permit AND q0=0 -> if rise(Start) then if PartPresent AND 1<=Destination<=3 then (State=1 AND d=Destination AND t=u=0) else State=3 else State=0.', 'R2'),
    ('Travel', 'NOT Reset AND Permit AND q0=1 -> (if AtStation[d0] then (State=2 AND u=0) else (t=t0+1 AND State=(3 if t>=500 else 1)); d=d0).', 'R3'),
    ('Unload', 'NOT Reset AND Permit AND q0=2 -> (if Unloaded[d0] then (State=0 AND Delivered[d0]=min(65535,pre(Delivered[d0])+1) AND all other Delivered entries hold) else (u=u0+1 AND State=(3 if u>=200 else 2)); d=d0).', 'R4'),
    ('Fault latch', 'NOT Reset AND Permit AND q0=3 -> State=3.', 'R5'),
    ('Output decoding and frame', 'NOT Reset AND Permit -> (Fault <-> State=3; Conveyor <-> State=1; Unload[i] <-> (State=2 AND i=d) for i=1..3); except for Reset or the successful q0=2 branch, Delivered holds; all unassigned observer values hold.', 'R3,R4,R5')], [
    ('Start destination 1; reach unload; leave Unloaded[1]=FALSE for 199 later calls then set it TRUE on call 200.', 'No fault; delivery count increments once; State=0 and all commands off. Repeat without completion on call 200 to obtain State=3.')])

add('PC-009', 'a0=pre(Alarm); b counts consecutive low-level scans before opening; t counts later open-valve scans. Process branches in the listed priority order.', 'All previous outputs zero/FALSE; b0=t0=0.', [
    ('Leak', 'Leak -> (NOT Valve AND Alarm AND Cause=1 AND b=t=0).', 'R2'),
    ('Alarm recovery', 'NOT Leak AND a0 -> if rise(Acknowledge) AND NOT LowLevel then (NOT Valve AND NOT Alarm AND Cause=0 AND b=t=0) else (NOT Valve AND Alarm AND Cause=pre(Cause) AND b=t=0).', 'R3,R6'),
    ('No demand', 'NOT Leak AND NOT a0 AND NOT LowLevel -> (NOT Valve AND NOT Alarm AND Cause=0 AND b=t=0).', 'R4,R5'),
    ('Debounce', 'NOT Leak AND NOT a0 AND LowLevel AND NOT pre(Valve) -> (b=min(20,b0+1) AND Valve=(b=20) AND t=0 AND NOT Alarm AND Cause=0).', 'R4'),
    ('Refill deadline', 'NOT Leak AND NOT a0 AND LowLevel AND pre(Valve) -> (t=t0+1 AND b=b0 AND Valve=(t<3000) AND Alarm=(t>=3000) AND Cause=(2 if t>=3000 else 0)).', 'R5'),
    ('Alarm exclusion', 'Alarm -> NOT Valve.', 'R1,R6')], [
    ('Debounce for 20 low scans, then hold low for 3000 more. Acknowledge while low; release acknowledge, clear low, then press acknowledge.', 'Timeout closes valve with Cause=2; first acknowledgment fails; final fresh acknowledgment clears alarm with valve closed.')])

add('PC-010', 'e0 is elapsed ticks in the previous pump state. Before decision e=min(threshold,e0+1), threshold=200 when pre(Pump), otherwise 100. request=Demand OR Manual.', 'pre(Pump)=FALSE; pre(Starts)=0; e0=100.', [
    ('Pump decision', 'Pump=FALSE if NOT Permit else (request OR e<200) if pre(Pump) else (request AND e>=100).', 'R3,R4,R5'),
    ('Timer recurrence', 'post elapsed=0 if Pump differs from pre(Pump), otherwise e; use this as next scan e0.', 'R1,R2,R6'),
    ('Starts', 'Starts=min(65535,pre(Starts)+1) if Pump AND NOT pre(Pump) else pre(Starts).', 'R4'),
    ('Permissive', 'NOT Permit -> NOT Pump.', 'R3')], [
    ('Start with Demand=TRUE; lose Permit next scan; recover Permit with demand for 99 later scans, then one more.', 'Pump stops on loss; remains off for 99 later scans and starts on the 100th; Starts=2.')])

add('PC-011', 'S0=pre(Slots); flatten indices in row-major order. p=rise(Put), t=rise(Take).', 'All S0 and previous outputs zero.', [
    ('Reset', 'Reset -> (all Slots=0 AND TakenId=Status=0).', 'R1'),
    ('Arbitration', 'NOT Reset AND p AND t -> (Slots=S0 AND TakenId=0 AND Status=16#8003).', 'R2'),
    ('Put', 'NOT Reset AND p AND NOT t -> (TakenId=0; if PalletId=0 then (Slots=S0 AND Status=16#8004) else if PalletId in nonzero S0 then (Slots=S0 AND Status=16#8005) else if all S0 nonzero then (Slots=S0 AND Status=16#8001) else (Slots=S0 with highest empty row-major index set to PalletId AND Status=0)).', 'R2,R3'),
    ('Take', 'NOT Reset AND t AND NOT p -> if all S0 zero then (Slots=S0 AND TakenId=0 AND Status=16#8002) else (TakenId=S0 at lowest nonzero row-major index AND Slots=S0 with that index zero AND Status=0).', 'R3,R4'),
    ('Idle and invariant', 'NOT Reset AND NOT p AND NOT t -> (Slots=S0 AND TakenId=Status=0); Count=number of nonzero Slots; all nonzero IDs are pairwise distinct.', 'R1,R4')], [
    ('Put six distinct positive IDs, then try a duplicate, then zero, then a seventh distinct ID.', 'Rejections are 8005,8004,8001 respectively; Count=6 and slots remain unchanged.')])

add('PC-012', 'Q is an observer list in acceptance order of (ID,priority). e=rise(Enqueue), d=rise(Dispatch).', 'Q0=[]; all previous outputs zero.', [
    ('Reset', 'Reset -> (Q=[] AND DispatchedId=Status=0).', 'R1'),
    ('Conflict', 'NOT Reset AND e AND d -> (Q=Q0 AND DispatchedId=0 AND Status=16#8003).', 'R2'),
    ('Enqueue', 'NOT Reset AND e AND NOT d -> (DispatchedId=0; if JobId=0 OR JobId in Q0 IDs then (Q=Q0 AND Status=16#8004) else if len(Q0)=4 then (Q=Q0 AND Status=16#8001) else (Q=Q0++[(JobId,Priority)] AND Status=0)).', 'R2,R4'),
    ('Dispatch', 'NOT Reset AND d AND NOT e -> (if Q0=[] then (Q=[] AND DispatchedId=0 AND Status=16#8002) else (let j be the earliest index having minimum priority: DispatchedId=Q0[j].ID; Q=Q0 with only entry j removed; Status=0)).', 'R3,R4'),
    ('Idle and count', 'NOT Reset AND NOT e AND NOT d -> (Q=Q0 AND DispatchedId=Status=0); Count=len(Q); 0<=Count<=4; IDs in Q are nonzero and unique.', 'R1,R4')], [
    ('Enqueue (7,0), change inputs to (8,255) without a new edge, then dispatch on a separate edge.', 'Count remains 1 until dispatch; DispatchedId=7 and Count=0.')])

add('PC-013', 'l0 is last owner, o0=pre(Owner). No unconditional fairness is assumed: an owner may keep its request forever.', 'pre(Owner)=0; all previous Grant FALSE; l0=4.', [
    ('Reset', 'Reset -> (Owner=0 AND l=4).', 'R1'),
    ('Disable', 'NOT Reset AND NOT Enable -> (Owner=0 AND l=(o0 if o0>0 else l0)).', 'R2'),
    ('Retain or release', 'NOT Reset AND Enable AND o0>0 -> (Owner=(o0 if Request[o0] AND NOT rise(Release) else 0) AND l=o0).', 'R3'),
    ('Allocate', 'NOT Reset AND Enable AND o0=0 -> (Owner=first requested index in cyclic order l0+1,...,4,1,...,l0, or 0 if none; l=Owner if Owner>0 else l0).', 'R4'),
    ('Grant', 'For i=1..4: Grant[i] <-> Owner=i; 0<=Owner<=4.', 'R5')], [
    ('All stations request. Grant 1; disable; re-enable; release station 2; keep all requests.', 'Owners=1,0,2,0,3. Disable preserves rotation history and release leaves one unowned scan.')])

add('PC-014', 'Observer phase p and valid-history h. Relevant change is Automatic changing or ModeCode changing while manual. Period=300 automatic, 200 manual code 1, 100 manual codes 2/3, 1 manual code 0.', 'h0=FALSE; p0=0; all previous outputs FALSE.', [
    ('Reset and invalid', 'Reset -> (all outputs FALSE AND NOT h AND p=0); NOT Reset AND NOT Automatic AND ModeCode>3 -> (NOT Green AND NOT Red AND NOT Yellow AND Error AND NOT h AND p=0).', 'R1,R5'),
    ('Phase', 'NOT Reset AND (Automatic OR ModeCode<=3) -> (NOT Error AND h AND p=(0 if NOT h0 OR relevant change else (p0+1) mod Period)).', 'R2,R5'),
    ('Automatic lamps', 'NOT Reset AND Automatic -> (Green <-> p<100; Red <-> 100<=p<200; Yellow <-> 200<=p<300).', 'R3'),
    ('Manual lamps', 'NOT Reset AND NOT Automatic AND ModeCode<=3 -> (Green=(ModeCode=1 OR (ModeCode=3 AND p>=50)); Red=(ModeCode=2 OR (ModeCode=1 AND p>=100)); Yellow=(ModeCode=3 OR (ModeCode=2 AND p>=50))).', 'R4')], [
    ('Enter manual code 1; make 99 further calls, then one more; change ModeCode to 0 then 1.', 'Red first turns on at elapsed tick 100. Re-entering code 1 starts green on/red off at phase zero.')])

add('PC-015', 'q0=pre(State); a=rise(Activate), d=rise(Deactivate); t counts calls after entry. Branch priority is Reset, deactivation in states 0..2, then state processing.', 'pre(State)=0; pre(Command)=pre(Fault)=FALSE; t0=0.', [
    ('Reset', 'Reset -> (State=0 AND t=0).', 'R1'),
    ('Deactivate priority', 'NOT Reset AND q0 in {0,1,2} AND d -> (State=3 AND t=0).', 'R1'),
    ('Idle', 'NOT Reset AND q0=0 AND NOT d -> (State=(1 if Healthy AND NOT ActiveFeedback else 4) if a else 0; accepted activation sets t=0).', 'R2'),
    ('Activating', 'NOT Reset AND q0=1 AND NOT d -> if NOT Healthy then State=4 else if ActiveFeedback then State=2 else (t=t0+1 AND State=(4 if t>=100 else 1)).', 'R3'),
    ('Active', 'NOT Reset AND q0=2 AND NOT d -> State=(2 if Healthy AND ActiveFeedback else 4).', 'R4'),
    ('Deactivating', 'NOT Reset AND q0=3 -> if NOT ActiveFeedback then State=0 else (t=t0+1 AND State=(4 if t>=100 else 3)).', 'R5'),
    ('Latch and outputs', 'NOT Reset AND q0=4 -> State=4; Fault <-> State=4; Command <-> State in {1,2}; all otherwise unassigned t holds.', 'R6')], [
    ('Activate, keep healthy feedback inactive for 99 later calls, then set ActiveFeedback=TRUE on call 100; subsequently lose Healthy.', 'Boundary feedback completes activation to State=2 without fault; loss of health produces State=4, Fault=TRUE, Command=FALSE immediately.')])

add('CP-001', 'Evaluation convention: q=0 idle, 1 clean, 2 fill, 3 cap, 4 pack, 5 complete. Confirmations are rising edges accepted only in their current phase; edges in other phases are consumed. One transition per call. A held bottleSensor can start the next bottle on the call after finishedButton resets completion. Earlier actuators switch off when their stage ends.', 'q0=0; all previous outputs FALSE.', [
    ('Sequence', 'q = 1 if q0=0 AND bottleSensor else 2 if q0=1 AND rise(cleaningConfirmButton) else 3 if q0=2 AND rise(fillingConfirmButton) else 4 if q0=3 AND rise(cappingConfirmButton) else 5 if q0=4 AND rise(packingConfirmButton) else 0 if q0=5 AND rise(finishedButton) else q0.', 'Cleaning, filling, capping, packing, pickup'),
    ('Stage commands', 'Pump_Motor <-> q=1; Filling_Valve <-> q=2; Capping_Machine <-> q=3; Packing_Machine <-> q=4; Completion_Light <-> q=5.', 'All output behavior'),
    ('Exclusion', 'popcount(Pump_Motor,Filling_Valve,Capping_Machine,Packing_Machine,Completion_Light)<=1.', 'Sequence integrity')], [
    ('From fresh state, assert bottleSensor; on successive calls assert only cleaningConfirmButton, fillingConfirmButton, cappingConfirmButton, packingConfirmButton, finishedButton.', 'Exactly pump, fill, cap, pack, completion, then all off on successive calls.'),
    ('In idle assert packingConfirmButton without bottleSensor; then assert bottleSensor and all confirmations together; hold them for one further scan.', 'First all off; both following scans have only pump on. A confirmation pressed before stage entry cannot complete that stage.'),
    ('Reach completion, keep bottleSensor TRUE, assert finishedButton then release it.', 'Completion clears on finishedButton; the next call starts cleaning.')])

add('CP-002', 'Evaluation convention: previous input word starts at zero. Bitwise complement is limited to 32 bits.', 'pre(value)=0; previous outputs zero/FALSE.', [
    ('Edge masks', 'risingBits=value AND NOT pre(value); fallingBits=pre(value) AND NOT value.', 'Per-bit rising and falling edges'),
    ('Counts', 'noOfRisingBits=popcount(risingBits); noOfFallingBits=popcount(fallingBits).', 'Edge counts'),
    ('Flags', 'hasRisingEdges <-> risingBits<>0; hasFallingEdges <-> fallingBits<>0; hasChanged <-> value<>pre(value).', 'Change flags')], [
    ('Fresh instance: value=5, then 5, then 2.', 'Rising masks 5,0,2; falling masks 0,0,5; counts (2,0),(0,0),(1,2).'),
    ('Fresh instance: value=16#FFFFFFFF then 0.', '32 rising edges then 32 falling edges; no opposite-direction edges.'),
    ('Hold zero for three scans.', 'All masks/counts zero and all flags FALSE.')])

add('CP-003', 'Evaluation convention: finite REAL inputs; hystWindow>=0 is an environmental assumption. Invalid configuration preserves alarm outputs; status resets to zero when valid. Error 8001 takes priority over 8002. Negative hysteresis is outside the evaluation domain because the source assigns no behavior to it.', 'pre(hiAlarm)=pre(loAlarm)=FALSE; previous error FALSE/status zero.', [
    ('Status priority', 'status=16#8001 if loLevel>=hiLevel else 16#8002 if hystWindow>=hiLevel-loLevel else 0; error <-> status<>0.', 'Parameter errors'),
    ('Invalid hold', 'error -> hold(hiAlarm,loAlarm).', 'Invalid configuration convention'),
    ('High alarm', 'NOT error -> hiAlarm=(TRUE if Value>hiLevel else FALSE if Value<hiLevel-hystWindow else pre(hiAlarm)).', 'High alarm hysteresis'),
    ('Low alarm', 'NOT error -> loAlarm=(TRUE if Value<loLevel else FALSE if Value>loLevel+hystWindow else pre(loAlarm)).', 'Low alarm hysteresis')], [
    ('Use loLevel=10, hiLevel=20, hystWindow=2; apply Value=21,20,18,17.', 'hiAlarm=TRUE,TRUE,TRUE,FALSE; no errors.'),
    ('Same limits, Value=9,10,12,13.', 'loAlarm=TRUE,TRUE,TRUE,FALSE.'),
    ('Set a high alarm, then set loLevel=hiLevel; then restore limits with hystWindow=10.', 'Alarm holds; statuses 8001 then 8002, error TRUE on both calls.')])

add('CP-004', 'CycleTime and DebounceTime are positive. b accumulates represented valid intervals, including the current call. Emergency stop clears b even after completion. Use mathematical elapsed time bounded by LTIME maximum, saturating on overflow.', 'b0=0; pre(VFD_RUN)=pre(PUMP_MAINT_DUE)=FALSE; pre(PUMP_RUNTIME_ACC)=0.', [
    ('Debounce', 'b=0 if NOT VISCOSITY_OK OR NOT PASTE_E_STOP_NC else min(DebounceTime,b0+CycleTime).', 'R1,R2'),
    ('Run command', 'VFD_RUN <-> (PASTE_E_STOP_NC AND VISCOSITY_OK AND b>=DebounceTime).', 'R1,R2'),
    ('Runtime', 'PUMP_RUNTIME_ACC=min(LTIME_MAX,pre(PUMP_RUNTIME_ACC)+CycleTime) if VFD_RUN else pre(PUMP_RUNTIME_ACC).', 'R3,R5'),
    ('Maintenance', 'PUMP_MAINT_DUE <-> PUMP_RUNTIME_ACC>=500h.', 'R4')], [
    ('Fresh instance, CycleTime=10ms, DebounceTime=30ms, both Boolean inputs TRUE for three calls; then VISCOSITY_OK=FALSE.', 'Run=FALSE,FALSE,TRUE,FALSE; runtime=0,0,10ms,10ms.'),
    ('Accumulate 20ms debounce then assert emergency stop; recover with valid viscosity for three calls.', 'Stop resets debounce; run becomes TRUE only on the third recovery call.'),
    ('Set CycleTime=1h, DebounceTime=1ms, both Boolean inputs TRUE for 500 calls.', 'Runtime=500h, maintenance first TRUE on call 500; run remains TRUE.')])

add('CP-005', 'Evaluation convention: 10ms cyclic invocation. age is wall-time since power-up and advances during emergency stop. Calls whose pre-age is below 5s are inhibited. First monitoring call is 501. b is accumulated valid monitoring time; current call contributes 10ms.', 'age0=b0=0; pre(Operator_Alert)=FALSE; pre(Weld_Soft_Start_Active)=TRUE.', [
    ('Startup timer', 'age=min(5s,age0+10ms); Weld_Soft_Start_Active <-> age0<5s.', 'R2,R5'),
    ('Debounce', 'b=0 if Weld_Soft_Start_Active OR NOT Weld_E_Stop_NC OR NOT Gap_Exceeded else min(DebounceTime,b0+10ms).', 'R2,R3,R4'),
    ('Alert', 'Operator_Alert <-> (NOT Weld_Soft_Start_Active AND Weld_E_Stop_NC AND Gap_Exceeded AND b>=DebounceTime).', 'R1,R3,R4')], [
    ('Fresh instance, DebounceTime=20ms, Gap_Exceeded=Weld_E_Stop_NC=TRUE for 502 calls.', 'Soft-start TRUE through call 500, FALSE from 501; alert first TRUE at 502.'),
    ('Keep emergency stop active through call 500, then recover with Gap_Exceeded=TRUE and DebounceTime=20ms.', 'Inhibition expires despite stop; alert remains off on 501 and turns on at 502.'),
    ('During normal alarm, clear Gap_Exceeded for one call then set it TRUE.', 'Alert clears immediately and requires the full debounce again.')])

add('CP-006', 'Evaluation convention: 10ms scans; current qualifying invocation contributes 10ms. UINT start count saturates at 65535.', 'b0=0; pre(BLOWER_RUN)=FALSE; pre(AERATION_BLOWER_CYCLE_COUNT)=0.', [
    ('Demand timer', 'b=min(500,b0+1) if DO_LOW AND AERATION_E_STOP_NC else 0.', 'R1,R2'),
    ('Run output', 'BLOWER_RUN <-> b=500.', 'R1,R2,R4'),
    ('Start count', 'AERATION_BLOWER_CYCLE_COUNT=min(65535,pre(AERATION_BLOWER_CYCLE_COUNT)+1) if BLOWER_RUN AND NOT pre(BLOWER_RUN) else pre(AERATION_BLOWER_CYCLE_COUNT).', 'R3')], [
    ('Both Boolean inputs TRUE for 499 calls, then two more.', 'Run FALSE through 499, TRUE at 500 and 501; count exactly 1.'),
    ('Interrupt demand after 499 qualifying calls; restore it for 500.', 'First attempt never starts; recovered demand starts only after another 500 calls.'),
    ('After one start, assert emergency stop then recover for 500 qualifying scans.', 'Immediate stop; count holds at 1 while waiting and becomes 2 on restart.')])

add('CP-007', 'Evaluation convention: start is a rising-edge request; stop is a dominant level. Observer enabled latches an accepted start until stop. Mode, selection and priorities are reevaluated each scan while enabled. Priority ties favor lower indices. Only RunComd may be written.', 'enabled0=FALSE; previous RunComd all FALSE.', [
    ('Enable latch', 'enabled=FALSE if stop else TRUE if rise(start) else enabled0.', 'Start and stop'),
    ('Manual commands', 'NOT mode -> for i=1..5: pumpGroup[i].RunComd=enabled AND pumpGroup[i].selection.', 'Manual mode'),
    ('Automatic commands', 'mode -> for i=1..5: pumpGroup[i].RunComd=enabled AND i is in the first three indices sorted by descending priority then ascending index.', 'Automatic selection'),
    ('Input preservation', 'All priority and selection fields after invocation equal their entry values.', 'Interface')], [
    ('Manual: select pumps 2 and 4, pulse start, then release start.', 'Only pumps 2 and 4 run on both calls.'),
    ('Automatic: all priorities equal, pulse start.', 'Pumps 1,2,3 run; pumps 4,5 remain off.'),
    ('While running assert start and stop together; release stop while holding start; then release and repress start.', 'All pumps stop, stay stopped through the held start, and restart only on the fresh start edge.')])

add('CP-008', 'Caller obeys count bounds and supplies finite REAL configuration. Evaluation convention: disabled or unselected channels preserve both outputs. Unsupported mode precedes invalid limits; successful retVal=0. Error preserves outputValue. No clamping of raw values. Limits are validated for all three modes.', 'Caller-owned arrays keep supplied initial values.', [
    ('Unselected channels', 'For ordinal i>=count or channels[i].enable=FALSE: hold_entry(channels[i].retVal,channels[i].outputValue).', 'R1,R2'),
    ('Status', 'For selected enabled channel c: c.retVal=16#8001 if c.measuringMode not in {0,1,2} else 16#8002 if c.hiLIM<=c.loLIM else 0.', 'R6,R7'),
    ('Scaling', 'For selected enabled c with retVal=0 and ordinal raw a: c.outputValue=c.loLIM+(a+27648)*(c.hiLIM-c.loLIM)/55296 if c.measuringMode=0 AND c.bipolar else c.loLIM+a*(c.hiLIM-c.loLIM)/27648 if c.measuringMode=0 else a/10 if c.measuringMode=1 else a/100.', 'R3,R4,R5'),
    ('Errors and read only', 'Error channel outputValue equals its entry value; analogValues and all channel configuration fields are unchanged.', 'R1,R2,R6,R7')], [
    ('Use raw array bounds 5..6 with [0,27648], channel bounds -2..-1, count=2, enabled unipolar mode 0, lo=10, hi=20.', 'Channel -2 outputs 10 and channel -1 outputs 20, both statuses zero; source arrays/configuration unchanged.'),
    ('Enabled channel with invalid mode 3 and hi=lo; outputValue initially 7.', 'retVal=8001, outputValue=7.'),
    ('count=0 with sentinel output values; then process mode 1 and mode 2 with raw=1234 and valid limits.', 'count=0 preserves sentinels; mode 1 yields 123.4 and mode 2 yields 12.34.')])

add('CP-009', 'H is chronological accepted samples. Convention: reset wins and clears errors. Invalid window clears history and average with 8200. A valid window-size change clears history before optional sampling on that call. Warm-up averages only existing samples. Track trigger even while cyclic/reset/error.', 'H0=[]; n0=0; all previous outputs zero/FALSE.', [
    ('Reset', 'reset -> (H=[] AND average=0 AND NOT windowSizeReached AND NOT error AND status=0 AND n=0).', 'Reset'),
    ('Invalid size', 'NOT reset AND NOT (1<=windowSize<=100) -> (H=[] AND average=0 AND NOT windowSizeReached AND error AND status=16#8200 AND n=0).', 'Window validation'),
    ('Accepted history', 'NOT reset AND 1<=windowSize<=100 -> (let B=[] if n0<>windowSize else H0: H=suffix(windowSize,B++[value]) if cyclicExecution OR rise(trigger) else B; n=windowSize; error=FALSE; status=0).', 'Cyclic and trigger sampling'),
    ('Mean', 'NOT reset AND 1<=windowSize<=100 -> (average=sum(H)/len(H) if H nonempty else 0; windowSizeReached <-> len(H)=windowSize).', 'Moving average and full-window flag')], [
    ('windowSize=3, cyclicExecution=TRUE, values 3,6,9,12.', 'Averages 3,4.5,6,9; reached FALSE,FALSE,TRUE,TRUE.'),
    ('Trigger mode: accept 5, hold trigger TRUE with value=99; reset while trigger remains TRUE, then release reset.', 'Average stays 5 before reset and 0 after reset; held trigger does not resample.'),
    ('windowSize=101 then 2, cyclicExecution=TRUE, value=8.', 'First error=TRUE/status=8200/average=0; next error=FALSE/status=0/average=8/reached=FALSE.')])

add('CP-010', 'Convention: 10ms scans; equality holds the heater demand. q0 is previous protection. r0 counts completed on-scans; c0 counts completed cooling scans. More than 5s means trip before a further on-command when r0>=500 (the prospective interval exceeds 5s). Cooling lasts 300 complete off-scans including the trip scan. Fault forces off but cooling continues.', 'pre(HeaterOutput)=pre(OverheatProtection)=FALSE; r0=c0=0.', [
    ('Displays', 'CurrentTemperature=TemperatureSensorInput; SetTempDisplay=SetTemperature; HeaterStatus=HeaterOutput.', 'R1,R2,R6'),
    ('Protection', 'trip=NOT q0 AND pre(HeaterOutput) AND r0>=500; OverheatProtection=trip OR (q0 AND c0<300); c=c0+1 if q0 AND c0<300 else 1 if trip else 0.', 'R5'),
    ('Heater', 'HeaterOutput=FALSE if OverheatProtection OR TemperatureSensorInput<0 OR TemperatureSensorInput>100 else TRUE if TemperatureSensorInput<SetTemperature else FALSE if TemperatureSensorInput>SetTemperature else pre(HeaterOutput).', 'R3,R4,R5,R7'),
    ('On time', 'r=r0+1 if HeaterOutput AND pre(HeaterOutput) else 1 if HeaterOutput else 0; q=OverheatProtection.', 'Continuous heating')], [
    ('Fresh instance with TemperatureSensorInput=20 and SetTemperature=30 for 801 calls.', 'Heater on calls 1..500, protection/off 501..800, permitted to restart at 801.'),
    ('Turn heater on with 20<30, then set temperature to 30, then 31.', 'Heater TRUE,TRUE,FALSE; displays follow inputs.'),
    ('Use sensor=-1 then 101 then 20 with setpoint 30.', 'Heater FALSE,FALSE,TRUE unless already cooling.')])

add('CP-011', 'Convention: q=0 wait at A, 1 move to B, 2 wait at B, 3 move to C, 4 wait at C, 5 complete. Buttons are rising-edge acknowledgments used only in their phase; earlier presses are consumed. Mode changes clear sequence/light and force both motors off for one call. First invocation is normal processing, not a mode change. Manual conflicting directions stop both. One phase transition per scan.', 'q0=0; all previous outputs FALSE.', [
    ('Mode transition', 'changed(Mode) -> (q=0 AND NOT MotorForward AND NOT MotorReverse AND NOT CompletionLight).', 'Mode switching convention'),
    ('Manual', 'NOT changed(Mode) AND NOT Mode -> (q=0 AND MotorForward=(ForwardButton AND NOT ReverseButton) AND MotorReverse=(ReverseButton AND NOT ForwardButton) AND NOT CompletionLight).', 'Manual interlock'),
    ('Automatic sequence', 'NOT changed(Mode) AND Mode -> q=1 if q0=0 AND SensorA AND rise(ButtonA) else 2 if q0=1 AND SensorB else 3 if q0=2 AND rise(ButtonB) else 4 if q0=3 AND SensorC else 5 if q0=4 AND rise(ButtonC) else 0 if q0=5 AND NOT SensorC else q0.', 'Automatic station progression'),
    ('Automatic outputs', 'NOT changed(Mode) AND Mode -> (MotorForward <-> q in {1,3}; NOT MotorReverse; CompletionLight <-> q=5).', 'Travel, stop and completion'),
    ('Mutual exclusion', 'NOT (MotorForward AND MotorReverse).', 'Direction interlock')], [
    ('Automatic from fresh state: SensorA+ButtonA, then SensorB+ButtonB, hold ButtonB, release it, press it again, then SensorC, ButtonC, clear SensorC.', 'Forward TRUE,FALSE,FALSE,FALSE,TRUE,FALSE,FALSE,FALSE; light turns on at the accepted ButtonC edge and clears when SensorC clears.'),
    ('Manual: both direction buttons TRUE, then forward only.', 'Both off, then forward only.'),
    ('During automatic travel switch to manual with ReverseButton TRUE; hold mode and button one further call.', 'Mode-change call stops all outputs; next call runs reverse.')])

add('CP-012', 'CycleTime>0. f=THICKNESS_SIGNAL_VALID AND THICKNESS_FAULT; previous f starts FALSE and updates even on invalid scans. Rising valid faults restart a 500ms hold with age zero; later calls advance age by CycleTime. Invalid signal cancels hold immediately. Counters saturate at their type maxima. h is hold-active, a is hold-age.', 'f0=FALSE; h0=FALSE; a0=0; all previous outputs/history zero/FALSE.', [
    ('Alarm timing', 'NOT THICKNESS_SIGNAL_VALID -> (NOT h AND a=0 AND NOT THICKNESS_ALARM); THICKNESS_SIGNAL_VALID -> (a=0 if f AND NOT f0 else min(500ms,a0+CycleTime); h=(f OR (h0 AND a<500ms)); THICKNESS_ALARM=h).', 'R1,R4'),
    ('Fault records', 'f AND NOT f0 -> (Slab_Fault_Counter=min(65535,pre(Slab_Fault_Counter)+1); Slab_Fault_History[0]=FaultTimestamp; Slab_Fault_History[i]=pre(Slab_Fault_History[i-1]) for i=1..4); NOT (f AND NOT f0) -> hold(Slab_Fault_Counter,Slab_Fault_History).', 'R2,R5'),
    ('Normal runtime', 'Slab_Runtime_Accumulator=min(LTIME_MAX,pre(Slab_Runtime_Accumulator)+CycleTime) if CUTTING_RUN AND THICKNESS_SIGNAL_VALID AND NOT THICKNESS_FAULT else pre(Slab_Runtime_Accumulator).', 'R3'),
    ('History observer', 'f=THICKNESS_SIGNAL_VALID AND THICKNESS_FAULT; statistics do not change input signals.', 'R4,R5')], [
    ('CycleTime=100ms, valid TRUE. Pulse fault once with timestamp 7, then keep fault FALSE for five calls.', 'Alarm TRUE on trigger and four later calls, FALSE on fifth later call; count=1 and history=[7,0,0,0,0].'),
    ('Fault TRUE/valid TRUE, then valid FALSE, then valid TRUE while fault remains TRUE.', 'Invalid scan cancels alarm; restored valid fault counts a new event and restarts hold.'),
    ('Generate six separated valid fault edges at timestamps 1..6. Then run normal cutting for two 100ms calls.', 'History=[6,5,4,3,2], count=6; runtime increases by 200ms during the final two normal calls.')])

add('CP-013', 'Valid mode domain 0..3 is an environmental assumption. Convention: 10ms scans with each qualifying call contributing 10ms; mode changes among 0,1,2 do not reset occupancy timing.', 'b0=0; pre(SUPPLY_FAN_RUN)=FALSE; pre(TEMP_SETPOINT_ADJUST)=0.', [
    ('Fan delay', 'b=min(3000,b0+1) if OCCUPANCY_DETECTED AND HVAC_MODE_SELECTOR<>3 else 0; SUPPLY_FAN_RUN <-> b=3000.', 'R1,R2,R7'),
    ('Setpoint adjustment', 'TEMP_SETPOINT_ADJUST=4 if HVAC_MODE_SELECTOR=3 else 0 if OCCUPANCY_DETECTED else (3 if ENERGY_SAVING_MODE else 2) if HVAC_MODE_SELECTOR=0 else 1 if HVAC_MODE_SELECTOR=1 else 4.', 'R3,R4,R5'),
    ('Bounds', '-4<=TEMP_SETPOINT_ADJUST<=4.', 'R6')], [
    ('Auto, occupied TRUE for 2999 then 3000 calls; select Night next call.', 'Fan starts only at call 3000, stops immediately in Night; adjustments 0 then 4.'),
    ('Unoccupied: Auto standard, Auto saving, Comfort, Economy, Night.', 'Adjustments 2,3,1,4,4; fan always off.'),
    ('Accumulate 2999 occupied non-Night calls, lose occupancy for one, then recover.', 'Timer resets; fan needs another full 3000 calls.')])

add('CP-014', 'Each segment contains 1..3 ASCII digits and has decimal value 0..255. Leading zeros are decimal. No whitespace or signs. The bounded dotted-decimal grammar follows the interface remark that a valid address needs at most 15 characters.', 'No persistent state.', [
    ('Grammar and range', 'valid <-> ipText consists of exactly four dot-separated segments of 1..3 digits, each with decimal value a[i] in 0..255.', 'R1 and interface length remark'),
    ('Encoding', 'ipValue=sum(a[i]*256^(4-i),i=1..4) if valid else 0.', 'R2,R3')], [
    ('Use ipText="192.168.1.2" then "001.002.003.004".', 'ipValue=16#C0A80102 then 16#01020304.'),
    ('Try "256.1.1.1", "1..2.3", "1.2.3.4 ", "0000.0.0.1", and an address with 247 leading zeros before "1.0.0.1" (254 characters total).', 'Every input returns zero: excessive zero padding does not bypass the segment-length bound.'),
    ('Use "0.0.0.0" then "255.255.255.255".', 'Returns 0 then 4294967295.')])

add('CP-015', 'Convention: q=0 idle,1 fill A,2 fill B,3 fill C,4 mix,5 drain. Latch processMode at auto start. Thresholds use >=. The sequence ends with D open; do not add an unstated empty-level shutdown. A fresh autoStart edge in this terminal state closes D and starts a new batch. Emergency stop or mode change aborts, clears outputs, and requires a fresh start. Manual toggle edges are consumed in all modes; one transition per scan.', 'q0=0; modeLatch0=FALSE; all previous outputs FALSE.', [
    ('Abort', 'NOT estop OR changed(opeMode) -> (q=0 AND all commands FALSE AND modeLatch=FALSE).', 'Emergency stop and mode transfer'),
    ('Manual toggles', 'estop AND NOT changed(opeMode) AND NOT opeMode -> (q=0; for each pair (valveAStart,valveARun),(valveBStart,valveBRun),(valveCStart,valveCRun),(valveDStart,valveDRun),(mixMotorStart,mixMotorRun): output=pre(output) XOR rise(button); hold(modeLatch)).', 'Manual operation'),
    ('Automatic phases', 'estop AND NOT changed(opeMode) AND opeMode -> (q=1 if q0 in {0,5} AND rise(autoStart) else 2 if q0=1 AND levelSensor>=50 else (3 if modeLatch0 else 4) if q0=2 AND levelSensor>=80 else 4 if q0=3 AND levelSensor>=100 else 5 if q0=4 AND mixMotorComplete else q0; modeLatch=processMode on accepted start, otherwise modeLatch0).', 'Automatic recipe sequence'),
    ('Automatic commands', 'estop AND NOT changed(opeMode) AND opeMode -> (valveARun <-> q=1; valveBRun <-> q=2; valveCRun <-> q=3; mixMotorRun <-> q=4; valveDRun <-> q=5).', 'Actuator sequencing')], [
    ('Automatic, processMode=FALSE: start edge, level=50, level=80, mixing complete, level=0; finally submit a fresh autoStart edge.', 'Commands A,B,mixer,D,D,then A. Reaching zero level does not invent an extra terminal transition.'),
    ('Automatic, processMode=TRUE: start; later change processMode=FALSE, reach levels 50,80,100.', 'Latched recipe still uses A,B,C,mixer in order.'),
    ('Run any actuator, trigger estop=FALSE, then recover while holding autoStart TRUE.', 'All outputs off on stop; no automatic restart from the consumed edge.')])

add('CP-016', 'Sequence validity is the stated caller assumption. Convention: latch length/sequence on station1Start rising edge with sensor1. q=idle,travel,wait; position pos starts 1; j is sequence index. Repeated adjacent stations require a fresh completion edge and no motion. Accept only the target sensor; one transition per call. Completion inputs use edges consumed on all scans. New jobs require a fresh start at station 1.', 'q0=idle; pos0=1; j0=0; S0=[]; both previous conveyor outputs FALSE.', [
    ('Start', 'q0=idle -> if sensor1 AND rise(station1Start) then (S=active processSequence; j=1; pos=1; q=travel) else (q=idle AND hold(S,j,pos)).', 'Start and sequence capture'),
    ('Travel', 'q0=travel -> (if sensor[S0[j0]] OR pos0=S0[j0] then (pos=S0[j0] AND q=(idle if S0[j0]=5 else wait)) else (pos=pos0 AND q=travel); hold(S,j)).', 'Arrival and direction'),
    ('Processing', 'q0=wait -> (if rise(stationComplete[pos0]) then (j=j0+1 AND q=(wait if S0[j0+1]=pos0 else travel)) else (j=j0 AND q=wait); hold(S,pos)).', 'Processing order and repeated stations'),
    ('Commands', 'conveyorLeft <-> (q=travel AND S[j]<pos); conveyorRight <-> (q=travel AND S[j]>pos); NOT (conveyorLeft AND conveyorRight).', 'Direction interlock')], [
    ('Sequence=[3,2,5], length=3: start at 1; sensor3; new station3Complete edge; sensor2; new station2Complete edge; sensor5.', 'Conveyors right,off,left,off,right,off.'),
    ('Sequence=[2,2,5]: arrive at 2; pulse station2Complete, hold it, release and press again.', 'First edge advances to repeated station without motion; held edge does nothing; second fresh edge starts right toward 5.'),
    ('Start sequence [4,5], then change input sequence to [2,5] while traveling and assert sensor2.', 'Travel continues right toward latched station 4; sensor2 cannot advance the job.')])

add('CP-017', 'Convention: requests are rising edges, priority query > add > delete > modify; all edges consumed. Caller-owned database initially has unique nonzero IDs or zero slots; no external writes during evaluation. ID zero is excluded from match; add zero returns 8002, query/delete/modify zero use their not-found codes. Success flags and status clear each call. Query result holds except successful query. Deletion clears only recipeID.', 'Previous flags FALSE, error FALSE/status zero, recipeQueryResult zero record; database remains caller supplied.', [
    ('Operation selection', 'op is first rising request in order queryRecipe,addRecipe,deleteRecipe,modifyRecipe, otherwise idle. m is index of matching nonzero recipeID in entry database, or none; e is smallest empty index or none.', 'Coincident requests convention'),
    ('Query', 'op=query -> (if m exists then (recipeQueryResult=entry recipe[m] AND status=0) else (hold(recipeQueryResult) AND status=16#8001); database unchanged).', 'Query'),
    ('Add', 'op=add -> if recipeIn.recipeID=0 OR m exists then (status=16#8002 AND database unchanged) else if e absent then (status=16#8003 AND database unchanged) else (status=0 AND recipe=entry database with slot e replaced by recipeIn).', 'Add, duplicate, capacity, allocation'),
    ('Delete and modify', 'op=delete -> if m absent then (status=16#8004 AND database unchanged) else (status=0 AND only recipe[m].recipeID set to 0); op=modify -> if m absent then (status=16#8005 AND database unchanged) else (status=0 AND only recipe[m] replaced by recipeIn).', 'Delete and modify'),
    ('Status and frame', 'op=idle -> (status=0 AND database unchanged); error <-> status<>0; recipeAdded <-> op=add AND status=0; recipeDeleted <-> op=delete AND status=0; recipeModified <-> op=modify AND status=0; unless successful query, recipeQueryResult holds.', 'Success flags and untouched fields')], [
    ('Empty database: add recipe ID=7/type=2/ratio=0.25/temp=500; release requests; query ID=7.', 'Slot 1 contains the full record; add success pulses; query returns all four fields, status=0.'),
    ('With ID=7 present, add ID=7 again, then query/delete/modify absent ID=8 on separate edges.', 'Statuses 8002,8001,8004,8005; database unchanged.'),
    ('Fill all ten slots with distinct IDs, try a new ID; then assert query and delete together for an existing ID.', 'Full add gives 8003; query wins over delete, returns the record and preserves it.')])

add('CP-018', 'Caller assumptions: nonempty fixed buffer association; scalar item type equals element type; no simultaneous enqueue/dequeue requests or external buffer writes. Convention: Q observer is FIFO logical content, h and t are zero-based offsets with initial zero, modulo actual capacity N. First call initializes an empty queue before normal processing. Edges update even during reset. Reset may preserve or clear inactive buffer cells. Generic contract is parametric in type and N; CODESYS binding is a platform concern.', 'Q0=[]; h0=t0=0; pre(elementCount)=pre(status)=0; caller buffer/item contents preserved.', [
    ('Reset', 'reset -> (Q=[] AND h=t=0 AND elementCount=0 AND status=0 AND item_after=item_before); buffer contents on reset are unconstrained.', 'R3'),
    ('Enqueue', 'NOT reset AND rise(enqueue) -> (if len(Q0)=N then (Q=Q0 AND hold(h,t) AND status=16#8002 AND buffer_after=buffer_before) else (Q=Q0++[item_before] AND h=h0 AND t=(t0+1) mod N AND buffer_after=buffer_before with offset t0 assigned item_before AND status=0); item_after=item_before).', 'R1,R5'),
    ('Dequeue', 'NOT reset AND rise(dequeue) -> (if Q0=[] then (Q=[] AND hold(h,t) AND item_after=item_before AND status=16#8001) else (item_after=Q0[0] AND Q=Q0[1:] AND h=(h0+1) mod N AND t=t0 AND status=0); buffer_after=buffer_before).', 'R2,R5'),
    ('Idle and count', 'NOT reset AND NOT rise(enqueue) AND NOT rise(dequeue) -> (Q=Q0 AND hold(h,t) AND item_after=item_before AND buffer_after=buffer_before AND status=0); elementCount=len(Q); 0<=elementCount<=N.', 'R4,R6')], [
    ('N=2, INT buffer, enqueue 7 then 9 on separated edges; attempt enqueue 11; dequeue twice.', 'Counts 1,2,2,1,0; full error 8002; dequeues yield 7 then 9.'),
    ('N=1, BOOL buffer initially TRUE. Reset with enqueue TRUE and item=FALSE; release reset holding enqueue; then release/repress enqueue.', 'Count remains 0 through the held edge. Reset-time storage clearing is permitted. A fresh edge stores FALSE and count becomes 1.'),
    ('N=2 with nonzero lower bound: enqueue 1,2; dequeue 1; enqueue 3; dequeue twice, then once more with item sentinel 99.', 'Circular wrap preserves FIFO 2,3; final empty dequeue gives 8001 and preserves item=99.')])

add('CP-019', 'Mode inputs are mutually exclusive (all FALSE allowed). Convention: mode change or EmergencyStop=FALSE aborts and deenergizes all actions; fresh Start edge plus upper-left feedback required to begin automatic operation. Manual opposite buttons suppress both commands; independent axes may move together. Automatic actions A=[down,grip,up,right,down,release,up,left]. q=waiting/running, j=0..7; one completion per scan; matching limit immediately removes its action output. In single-step a new edge is needed after completion; cycle mode stops after j=7; continuous repeats. Edge histories always update.', 'q0=waiting; j0=0; all previous commands FALSE.', [
    ('Abort', 'NOT EmergencyStop OR changed(mode vector) OR no mode selected -> (q=waiting AND j=0 AND all commands FALSE).', 'Emergency and mode behavior'),
    ('Manual', 'EmergencyStop AND NOT changed(mode vector) AND ManualMode -> (q=waiting AND j=0; for each opposing pair down/up,left/right,grip/release: command=button AND NOT opposite_button AND NOT matching_limit).', 'Manual controls and limits'),
    ('Start or wait', 'Automatic permitted AND q0=waiting -> (j=j0; q=running if rise(Start) AND (j0<>0 OR (UpLimitSwitch AND LeftLimitSwitch)) else waiting).', 'Single-step and cycle start'),
    ('Automatic completion', 'Automatic permitted AND q0=running -> if NOT completion_feedback(A[j0]) then (q=running AND j=j0) else if SingleStepMode then (q=waiting AND j=(j0+1) mod 8) else if j0=7 AND SingleCycleMode then (q=waiting AND j=0) else (q=running AND j=(j0+1) mod 8).', 'Eight-action sequence and repeat'),
    ('Automatic outputs', 'Automatic permitted -> (for every command c: c is TRUE exactly when q=running AND A[j] names c AND NOT matching_limit(c)). Automatic permitted means EmergencyStop AND no mode change AND one of SingleStepMode,SingleCycleMode,ContinuousMode.', 'Completion feedback and action exclusion')], [
    ('SingleStepMode from upper-left: pulse Start, then assert DownLimitSwitch; hold Start TRUE without a fresh edge, then release/repress.', 'Down runs until limit, then all off; fresh Start begins grip if GripLimitSwitch=FALSE.'),
    ('SingleCycleMode: pulse Start at upper-left, then supply successive action feedback down,grip,up,right,down,release,up,left, clearing prior incompatible limits.', 'Commands follow the eight-action sequence and stop at upper-left; another cycle needs a new Start.'),
    ('Manual: DownButton and UpButton both TRUE; then down only; trigger EmergencyStop=FALSE.', 'Both vertical commands off, then down if not at limit, then every command off immediately.')])

add('CP-020', 'Convention: q=idle,toWash,wash,toWeight,weigh,toFire,fire,toOutput,done,reject. One transition per scan; completion signals are levels used only in their waiting phase. Mode change aborts, clears temperature/light/kick and stops motors for one call. Conflicting manual directions stop both. Accepted weight latches temperature; rejection holds kick until SensorWeight clears, then returns idle. A new job can start on a later SensorFeed level. Finite weight input.', 'q0=idle; pre(firingTemp)=0; all previous Boolean outputs FALSE.', [
    ('Mode and manual', 'changed(Mode) -> (q=idle AND firingTemp=0 AND all Boolean outputs FALSE); NOT changed(Mode) AND NOT Mode -> (q=idle AND firingTemp=0 AND NOT kick AND NOT CompletionLight AND MotorForward=(ForwardButton AND NOT ReverseButton) AND MotorReverse=(ReverseButton AND NOT ForwardButton)).', 'Manual and mode transfer'),
    ('Automatic phases', 'NOT changed(Mode) AND Mode -> q=toWash if q0=idle AND SensorFeed else wash if q0=toWash AND SensorWash else toWeight if q0=wash AND washComplete else weigh if q0=toWeight AND SensorWeight else (toFire if 100<=weight<=200 else reject) if q0=weigh AND weightComplete else fire if q0=toFire AND SensorFiring else toOutput if q0=fire AND firingComplete else done if q0=toOutput AND SensorOutput else idle if q0=done AND NOT SensorOutput else idle if q0=reject AND NOT SensorWeight else q0.', 'Automatic workflow'),
    ('Weight and temperature', 'NOT changed(Mode) AND Mode -> firingTemp=500+0.5*(weight-100) if q0=weigh AND weightComplete AND 100<=weight<=200 else 0 if q0=idle AND SensorFeed else pre(firingTemp).', 'Inclusive acceptance and scaling'),
    ('Outputs', 'NOT changed(Mode) AND Mode -> (MotorForward <-> q in {toWash,toWeight,toFire,toOutput}; NOT MotorReverse; kick <-> q=reject; CompletionLight <-> q=done).', 'Motion, rejection and completion')], [
    ('Automatic: feed, wash arrival, wash complete, weight arrival, weightComplete with weight=150, firing arrival, firing complete, output arrival, remove output.', 'Travel stops at each station; firingTemp=525 after acceptance; completion light turns on at output and off on removal.'),
    ('Repeat weighing with fresh jobs at weights 100,200,99,201.', '100/200 accepted with temperatures 500/550; 99/201 rejected with kick TRUE and conveyor stopped.'),
    ('Reject a product, keep SensorWeight TRUE then clear it; separately request both manual directions.', 'Kick holds until removal then clears; both manual direction outputs are FALSE on conflict.')])
