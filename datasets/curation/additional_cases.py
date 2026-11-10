"""Private boundary and interaction traces, T04..T10, for release 2.0.

Only public inputs and caller-owned storage are assigned. Each case starts with
a fresh instance. A repeated step checks its final scan; explicit preceding
steps distinguish the scan before a boundary from the boundary itself.
"""
import binascii
import json

CASES = {}


class Trace:
    def __init__(self, key, purpose, declarations='', bindings=''):
        rows = CASES.setdefault(key, [])
        self.row = dict(id=f'T{len(rows)+4:02}', purpose=purpose,
                        declarations=declarations, bindings=bindings, steps=[])
        rows.append(self.row)

    def step(self, inputs=None, expected=None, repeat=1, before='', checks=()):
        self.row['steps'].append(dict(inputs=inputs or {}, expected=expected or {},
                                     repeat=repeat, before=before, checks=list(checks)))
        return self

    def edge(self, name, inputs=None, expected=None, **kwargs):
        return self.step({name: False}).step(dict(inputs or {}, **{name: True}), expected, **kwargs)


def arr(name, values, start=0):
    return {f'{name}[{i}]': value for i, value in enumerate(values, start)}


def manual_case(row):
    def display(value):
        if isinstance(value, dict) and value.get('erratum') in ('E001', 'E002'):
            if value['kind'] == 'LREAL':
                return f"finite LREAL within absolute 1e-6 of RN64(exact mean)={value['value']}"
            result = f"finite REAL x with abs(x-({value['value']})) <= 1e-4+1e-6*abs({value['value']})"
            if value.get('infinity_bits') is not None:
                result += f" OR exact signed infinity bits 16#{value['infinity_bits']:08X}"
            return result
        if isinstance(value, dict):
            return {key:display(v) for key,v in value.items()}
        if isinstance(value, (list, tuple)):
            return [display(v) for v in value]
        return value

    steps, assertions = [], []
    tick = 0
    for s in row['steps']:
        end = tick + s['repeat']
        label = f'Call {end}' if s['repeat'] == 1 else f'Calls {tick+1}..{end}'
        action = json.dumps(s['inputs'], sort_keys=True) if s['inputs'] else 'keep previous inputs'
        if s['before']:
            action += '; caller setup: ' + s['before']
        steps.append(label + ': ' + action + '.')
        if s['expected'] or s['checks']:
            assertions.append(f'After call {end}: ' + json.dumps(display(s['expected']), sort_keys=True)
                              + ('; storage assertions: ' + json.dumps(display(s['checks'])) if s['checks'] else '') + '.')
        tick = end
    setup = (' Caller storage: ' + row['declarations'] + ' Bindings: ' + row['bindings'] + '.') if row['declarations'] else ''
    return dict(id=row['id'], procedure=row['purpose'] + '. Fresh instance.' + setup + ' ' + ' '.join(steps),
                expected=' '.join(assertions))


# Library primitives: independent numerical vectors and history interactions.
for actual, expected, mask in [(0xffffffff,0xffffffff,0xffffffff),(0x80000000,0,0x80000000),
        (0xaaaaaaaa,0x55555555,0xffffffff),(0,0xffffffff,1),(0xffffffff,0,0),
        (0x12345678,0x12345679,0xfffffffe),(0x01010101,0,0x01000100)]:
    n = ((actual ^ expected) & mask).bit_count()
    Trace('LP-001','Mask boundary and stale-result recovery').step(
        dict(Actual=actual,Expected=expected,Mask=mask),dict(Match=n==0,MismatchCount=n)).step(
        dict(Actual=0,Expected=0,Mask=0xffffffff),dict(Match=True,MismatchCount=0))
for width, gray, position, error in [(0,0,0,True),(17,0,0,True),(1,2,0,True),(16,0xffff,43690,False),
        (15,0x8000,0,True),(16,0,0,False),(8,0x80,255,False)]:
    Trace('LP-002','Width, unused bits and recovery').step(dict(Width=width,Gray=gray),dict(Position=position,Error=error)).step(
        dict(Width=1,Gray=1),dict(Position=1,Error=False))
for command, band, correction in [(0,0,0),(1000000,0,1000000),(-1000000,0,-1000000),
        (2.00001,2,0.00001),(-2.00001,2,-0.00001),(1000000,1000000,0),(5,-1,0)]:
    Trace('LP-003','Signed deadband boundary').step(dict(Command=command,Band=band),dict(Correction=correction,Error=band<0)).step(
        dict(Command=-4,Band=1),dict(Correction=-3,Error=False))
for mode in range(7):
    t=Trace('LP-004','Hysteresis equality, live limits and dominant clear')
    t.step(dict(Temperature=31,OnLimit=30,OffLimit=25),dict(Demand=True,Error=False))
    updates=[dict(Temperature=30),dict(Temperature=25),dict(Temperature=24),dict(OffLimit=30),
             dict(OnLimit=40,OffLimit=32),dict(Reset=True),dict(OnLimit=20,OffLimit=10)][mode]
    t.step(updates,dict(Demand=mode in (0,1,6),Error=mode==3))
for values in [[7],[-7],[0],[3,3],[-1000000,1000000],[9,8,7],[1,-1,1]]:
    t=Trace('LP-005','First sample, extrema and held notification')
    for i,v in enumerate(values):
        t.edge('Sample',dict(Value=v),dict(Minimum=min(values[:i+1]),Maximum=max(values[:i+1]),Valid=True))
    t.step(dict(Value=999999),dict(Minimum=min(values),Maximum=max(values),Valid=True),repeat=3)
    t.step(dict(Reset=True),dict(Minimum=0,Maximum=0,Valid=False)).step(dict(Reset=False),dict(Valid=False))
import statistics
for values in [[-8],[-8,-2],[5,5,5,5,5,5],[9,8,7,6,5,4,3],[0,100,0,-100,0,100],
               [-1000000,1000000,0,1],[8,1,7,2,6,3,5,4]]:
    t=Trace('LP-006','Warm-up and chronological eviction')
    for i,v in enumerate(values):
        h=values[max(0,i-4):i+1]
        t.edge('Sample',dict(Value=v),dict(Count=len(h),Median=statistics.median(h)))
    t.step(dict(Reset=True),dict(Count=0,Median=0))
for target, up, down, enable, reset, value, error in [(-1,100,100,True,False,0,False),
        (200,10000,1,True,False,100,False),(0.5,100,100,True,False,0.5,False),
        (100,0,100,True,False,0,True),(100,100,10001,True,False,0,True),
        (100,100,100,False,False,0,False),(100,0,0,True,True,0,True)]:
    Trace('LP-007','Clamping, invalid rates and override').step(dict(Target=target,UpPerSecond=up,DownPerSecond=down,
          Enable=enable,Reset=reset),dict(OutputValue=value,Error=error))
for data in [bytes(32),bytes([255]*32),bytes(range(32)),b'\x80',b'\xff',b'\x00\xff\x80\x01',b'']:
    crc=binascii.crc_hqx(data,0xffff)
    Trace('LP-008','CRC width, high bits and inactive-byte exclusion').step(dict(Length=len(data),**arr('Data',data)),
        dict(Checksum=crc,Error=False)).step(dict(Length=255),dict(Checksum=0,Error=True)).step(dict(Length=0),dict(Checksum=65535,Error=False))
for gap in [dict(Enable=False),dict(Flow=-1),dict(Flow=1001),dict(Reset=True),dict(Enable=False,Flow=-1),
            dict(Reset=True,Flow=1001),dict(Enable=False,Reset=True)]:
    t=Trace('LP-009','Discontinuity must not integrate a missing interval')
    t.step(dict(Enable=True,Flow=2),dict(Volume=0)).step(dict(Flow=4),dict(Volume=0.03))
    cleared=gap.get('Reset',False)
    err=not cleared and gap.get('Enable',True) and gap.get('Flow',4) not in range(1001)
    t.step(gap,dict(Volume=0 if cleared else 0.03,Error=err)).step(dict(Enable=True,Reset=False,Flow=100),
        dict(Volume=0 if cleared else 0.03,Error=False)).step(expected=dict(Volume=1 if cleared else 1.03))
profile=dict(**arr('Points',[0,10,-10,5]),**arr('DurationTicks',[1,1,1],1))
for mode in range(7):
    t=Trace('LP-010','Submission validation, capture and interruption')
    if mode<3:
        invalid=[{'DurationTicks[1]':0},{'DurationTicks[3]':60001},{'Points[2]':1001}][mode]
        t.step(dict(profile,Start=True,**invalid),dict(Busy=False,Done=False,Error=True,Value=0))
    else:
        t.step(dict(profile,Start=True,Pause=mode==3),dict(Busy=True,Value=0,Done=False,Error=False))
        if mode==3: t.step(expected=dict(Value=0,Busy=True),repeat=5).step(dict(Pause=False),dict(Value=10))
        elif mode==4: t.step(dict(Reset=True),dict(Value=0,Busy=False,Done=False,Error=False)).step(dict(Reset=False),dict(Busy=False))
        elif mode==5: t.step({'Points[3]':999,'DurationTicks[3]':100},dict(Value=10)).step(expected=dict(Value=-10)).step(expected=dict(Value=5,Done=True,Busy=False))
        else: t.step(dict(Start=False),dict(Value=10)).step(dict(Start=True),dict(Value=-10)).step(expected=dict(Value=5,Done=True,Busy=False)).step(expected=dict(Value=5,Done=True,Busy=False))
for data in [[0,0,0,0],[255,0,0,0],[0,0,0,255],[128,128,128,128],[1,2,4,8],[255,254,253,252],[0,255,0,255]]:
    t=Trace('LP-011','Wire order independent of sign and previous calls')
    for little in [False,True,False]:
        t.step(dict(LittleEndian=little,**arr('Bytes',data)),dict(Value=int.from_bytes(bytes(data),'little' if little else 'big')))
for raw,value,error in [('',0,True),('+',0,True),(' 1',0,True),('1e2',0,True),
        ('0000000000032767',32767,False),('-000000000032768',-32768,False),('0000000000032768',0,True)]:
    Trace('LP-012','Whole-field grammar and overflow boundary').step(dict(Text=repr(raw)),dict(Value=value,Error=error)).step(dict(Text="'-0'"),dict(Value=0,Error=False))
for values in [[-32768,32767],[0,10,20,30,40],[9,19,29,39],[40]*16,[],[0]*16,[-1,41,10,10]]:
    bins=[sum((a<=v<b if j<3 else a<=v<=b) for v in values) for j,(a,b) in enumerate([(0,10),(10,20),(20,30),(30,40)])]
    Trace('LP-013','Bin endpoints, capacity and fresh-batch clearing').step(dict(Count=len(values),**arr('Values',values)),
        dict(**arr('Bins',bins),Outside=sum(v<0 or v>40 for v in values),Error=False)).step(dict(Count=17),dict(**arr('Bins',[0]*4),Outside=0,Error=True)).step(dict(Count=0),dict(**arr('Bins',[0]*4),Outside=0,Error=False))
for x,y,v,w,clamp,error in [([0,1,2,3,4],[0,10,-10,20,0],2,-10,False,False),
        ([0,1,2,3,4],[0,10,-10,20,0],4,0,False,False),([0,1,2,3,4],[0,10,-10,20,0],5,0,True,False),
        ([0,1,2,3,4],[0,10,-10,20,0],-1,0,True,False),([0,1,2,2,4],[0]*5,0,0,False,True),
        ([0,1,0,3,4],[0]*5,5,0,False,True),([0,0.0005,2,3,4],[0]*5,3,0,False,True)]:
    Trace('LP-014','Calibration knot or unused interval validation').step(dict(InputValue=v,**arr('X',x),**arr('Y',y)),dict(Value=w,Clamped=clamp,Error=error))
for packed in [0xa000,0x0b00,0x00c0,0x000f,0x9000,0x0001,0x9090]:
    digits=[(packed>>(4*i))&15 for i in range(4)]
    error=any(v>9 for v in digits)
    Trace('LP-015','Every decimal digit position is significant').step(dict(Packed=packed),dict(Error=error,
        BatchNumber=0 if error else sum(v*10**i for i,v in enumerate(digits)))).step(dict(Packed=0),dict(Error=False,BatchNumber=0))

# Process coordination: competing events and state-dependent commands.
for mask in range(7):
    contacts=[bool(mask&(1<<i)) for i in range(3)]
    Trace('PC-001','Contact polarity and deterministic first-open display').step(dict(Request=True,**arr('ContactOK',contacts,1)),
        dict(Permit=False,RunCommand=False,FirstOpen=contacts.index(False)+1,**arr('ActiveStop',[not v for v in contacts],1))).step(
        dict(Request=False,**arr('ContactOK',[True]*3,1)),dict(Permit=True,RunCommand=False,FirstOpen=0))
for mode in range(7):
    t=Trace('PC-002','Reset, lost availability and consumed button presses')
    if mode<4:
        t.step(dict(Button=True,Available=mode%2==0,Reset=mode<2),dict(Requested=False if mode!=2 else True))
        t.step(dict(Reset=True,Available=False),dict(Requested=False)).step(dict(Reset=False,Available=True),dict(Requested=False))
    else:
        t.step(dict(Button=True,Available=True),dict(Requested=True)).step(dict(Button=False),dict(Requested=True))
        if mode==4:
            t.step(dict(Available=False),dict(Requested=False)).step(dict(Button=True),dict(Requested=False))
            t.step(dict(Available=True),dict(Requested=False)).edge('Button',expected=dict(Requested=True))
        elif mode==5:
            t.step(dict(Reset=True,Button=True),dict(Requested=False)).step(dict(Reset=False),dict(Requested=False))
            t.edge('Button',expected=dict(Requested=True))
        else:
            t.step(dict(Available=False,Button=True),dict(Requested=False)).step(dict(Available=True,Button=False),dict(Requested=False))
            t.step(dict(Button=True),dict(Requested=True)).edge('Button',expected=dict(Requested=False))
for advances in [0,1,2,3,4,5,11]:
    t=Trace('PC-003','Pattern wrap and reset-edge consumption')
    for i in range(advances): t.edge('Advance',expected=dict(Pattern=(i+1)%5))
    t.step(dict(Advance=False)).step(dict(Reset=True,Advance=True),dict(Pattern=0,Green=False,Red=False,Yellow=False))
    t.step(dict(Reset=False),dict(Pattern=0)).edge('Advance',expected=dict(Pattern=1,Green=True,Red=False,Yellow=False))
for latency,ok in [(0,True),(-1,True),(60001,True),(2147483647,True),(-2147483648,True),(1,False),(60000,False)]:
    t=Trace('PC-004','Invalid observations must not seed latency statistics')
    t.step(dict(Sample=True,NodeOK=ok,LatencyMs=latency),dict(ErrorCount=1,HaveValid=False,MinLatencyMs=0,MaxLatencyMs=0))
    t.step(dict(NodeOK=True,LatencyMs=7),dict(ErrorCount=1,HaveValid=False),repeat=4).edge('Sample',expected=dict(ErrorCount=1,HaveValid=True,MinLatencyMs=7,MaxLatencyMs=7))
for n in range(7):
    t=Trace('PC-005','Complete frames, held ticks and post-completion immutability')
    frames=[[bool((n+j)>>(i%3)&1) for i in range(5)] for j in range(4)]
    for j,frame in enumerate(frames):
        t.edge('Tick',arr('Signals',frame,1),dict(Frames=j+1,Finished=j==3))
        t.step(arr('Signals',[not v for v in frame],1),dict(Frames=j+1),repeat=2)
    t.edge('Tick',arr('Signals',[False]*5,1),dict(Frames=4,Finished=True,**arr('Data',sum(frames,[]),1)))
    t.step(dict(Reset=True),dict(Frames=0,Finished=False,**arr('Data',[False]*20,1)))
for mode in range(7):
    t=Trace('PC-006','Reversal dead time and withdrawn jog requests')
    t.step(dict(Permit=True,Right=True),dict(RunRight=True,RunLeft=False))
    t.step(dict(Right=False,Left=True,Permit=mode!=0),dict(RunRight=False,RunLeft=False))
    if mode in (0,1,2):
        t.step(dict(Permit=False),dict(RunRight=False,RunLeft=False),repeat=9)
        t.step(dict(Permit=True,Left=mode!=2),dict(RunLeft=mode!=2,RunRight=False))
    elif mode in (3,4):
        t.step(dict(Left=False),dict(RunLeft=False,RunRight=False),repeat=10)
        t.step(dict(Left=mode==3,Right=mode==4),dict(RunLeft=mode==3,RunRight=mode==4))
    else:
        t.step(dict(Left=True,Right=True),dict(Conflict=True,RunLeft=False,RunRight=False),repeat=10)
        t.step(dict(Left=mode==5,Right=mode==6),dict(Conflict=False,RunLeft=mode==5,RunRight=mode==6))
for n in range(7):
    t=Trace('PC-007','Transaction conflicts, holes and reset cancellation')
    for j in range(n): t.edge('Store',expected=dict(Count=j+1,SelectedSlot=9-j))
    t.step(dict(Store=False,Retrieve=False)).step(dict(Store=True,Retrieve=True),dict(Count=n,SelectedSlot=0,Status='16#8003'))
    t.step(dict(Store=False,Retrieve=False),dict(Count=n,Status=0))
    if n: t.edge('Retrieve',expected=dict(SelectedSlot=10-n,Count=n-1,Status=0))
    else: t.edge('Retrieve',expected=dict(Count=0,Status='16#8002'))
    t.step(dict(Reset=True,Store=True),dict(Count=0,Free=9,Status=0)).step(dict(Reset=False,Retrieve=False),dict(Count=0))
for mode in range(7):
    t=Trace('PC-008','Job rejection, permission priority and deadline feedback')
    base=dict(Permit=True,PartPresent=True,Destination=3,Start=True)
    if mode<3:
        base.update([dict(Destination=0),dict(Destination=4),dict(PartPresent=False)][mode])
        t.step(base,dict(State=3,Fault=True,Conveyor=False)).step(dict(Destination=1,PartPresent=True),dict(State=3))
    else:
        t.step(base,dict(State=1,Fault=False,Conveyor=True))
        if mode==3:
            t.step(dict(Permit=False,**{'AtStation[3]':True}),dict(State=3,Fault=True,Conveyor=False,**arr('Unload',[False]*3,1)))
        elif mode==4:
            t.step(dict(Reset=True,Permit=False),dict(State=0,Fault=False,**arr('Delivered',[0]*3,1)))
            t.step(dict(Reset=False,Permit=True),dict(State=0,Conveyor=False))
        elif mode==5:
            t.step(dict(Start=False,**{'AtStation[3]':True,'Unloaded[3]':True}),dict(State=2,**{'Delivered[3]':0}))
            t.step(expected=dict(State=0,**{'Delivered[3]':1})).step(expected=dict(State=0,**{'Delivered[3]':1}))
        else:
            t.step(dict(Start=False),dict(State=1),repeat=499).step({'AtStation[3]':True},dict(State=2,Fault=False))
            t.step(expected=dict(State=2),repeat=199).step({'Unloaded[3]':True},dict(State=0,Fault=False,**{'Delivered[3]':1}))
for mode in range(7):
    t=Trace('PC-009','Refill deadline, leak precedence and acknowledgment history')
    t.step(dict(LowLevel=True),dict(Valve=True,Alarm=False),repeat=20)
    if mode<3:
        t.step(expected=dict(Valve=True),repeat=2999)
        t.step([dict(LowLevel=False),dict(Leak=True,LowLevel=False,Acknowledge=True),dict(Acknowledge=True)][mode],
               dict(Valve=False,Alarm=mode!=0,Cause=[0,1,2][mode]))
    elif mode==6:
        t.step(expected=dict(Valve=False,Alarm=True,Cause=2),repeat=3000)
        t.step(dict(Leak=True,LowLevel=False,Acknowledge=True),dict(Valve=False,Alarm=True,Cause=1))
        t.step(dict(Leak=False),dict(Alarm=True,Cause=1)).edge('Acknowledge',expected=dict(Alarm=False,Valve=False,Cause=0))
    else:
        t.step(dict(Leak=True,Acknowledge=True),dict(Valve=False,Alarm=True,Cause=1))
        if mode==4:
            t.step(dict(LowLevel=False)).edge('Acknowledge',expected=dict(Alarm=True,Valve=False,Cause=1))
            t.step(dict(Leak=False),dict(Alarm=True,Valve=False))
        elif mode==5:
            t.step(dict(Leak=False)).edge('Acknowledge',expected=dict(Alarm=True,Valve=False,Cause=1))
            t.step(dict(LowLevel=False),dict(Alarm=True,Valve=False))
        else:
            t.step(dict(Leak=False,LowLevel=False),dict(Alarm=True,Valve=False))
        t.edge('Acknowledge',expected=dict(Alarm=False,Valve=False,Cause=0))
        t.step(dict(LowLevel=True),dict(Valve=False),repeat=19).step(expected=dict(Valve=True))
for mode in range(7):
    t=Trace('PC-010','Manual demand, dwell boundaries and lost permission')
    t.step(dict(Manual=True,Permit=True),dict(Pump=True,Starts=1))
    if mode<3:
        t.step(dict(Manual=False),dict(Pump=True),repeat=199)
        t.step(dict(Demand=mode==1,Permit=mode!=2),dict(Pump=mode==1,Starts=1))
    else:
        t.step(dict(Permit=False,Manual=False),dict(Pump=False,Starts=1))
        t.step(dict(Manual=True),dict(Pump=False),repeat=99)
        t.step(dict(Permit=mode!=3),dict(Pump=mode!=3,Starts=1 if mode==3 else 2))
        if mode>4: t.step(dict(Manual=False,Demand=True),dict(Pump=True,Starts=2),repeat=mode)
for n in range(7):
    t=Trace('PC-011','ID validation before capacity and atomic inventory changes')
    for j in range(n): t.edge('Put',dict(PalletId=j+1),dict(Count=j+1))
    t.step(dict(Put=False,Take=False)).step(dict(Put=True,Take=True,PalletId=0),dict(Count=n,Status='16#8003',TakenId=0))
    t.step(dict(Put=False,Take=False)).edge('Put',dict(PalletId=0),dict(Count=n,Status='16#8004'))
    if n: t.edge('Put',dict(PalletId=1),dict(Count=n,Status='16#8005'))
    t.step(dict(Put=False)).edge('Take',dict(PalletId=65535),dict(Count=max(0,n-1),TakenId=n,Status=0 if n else '16#8002'))
for mode in range(7):
    t=Trace('PC-012','Stable ties, captured priority and rejected transactions')
    for ident,priority in [(1,255),(2,0),(3,0),(4,255)]: t.edge('Enqueue',dict(JobId=ident,Priority=priority))
    t.step(dict(Enqueue=False))
    if mode<3:
        ident=[0,2,5][mode]
        t.edge('Enqueue',dict(JobId=ident,Priority=0),dict(Count=4,Status='16#8004' if mode<2 else '16#8001'))
        t.step(dict(Enqueue=False))
    elif mode==3:
        t.step(dict(Enqueue=True,Dispatch=True,JobId=5),dict(Count=4,Status='16#8003')).step(dict(Enqueue=False,Dispatch=False))
    elif mode==4:
        t.step(dict(JobId=2,Priority=255),dict(Count=4,Status=0))
    elif mode==5:
        t.step(dict(Reset=True,Dispatch=True),dict(Count=0,DispatchedId=0,Status=0)).step(dict(Reset=False),dict(Count=0,Status=0))
        t.edge('Dispatch',expected=dict(Count=0,Status='16#8002'))
        continue
    for j,ident in enumerate([2,3,1,4]): t.edge('Dispatch',expected=dict(DispatchedId=ident,Count=3-j,Status=0))
    if mode==6: t.edge('Dispatch',expected=dict(DispatchedId=0,Count=0,Status='16#8002'))
for mask in [0,2,4,8,10,12,15]:
    requests=[bool(mask&(1<<i)) for i in range(4)]
    owner=next((i+1 for i,x in enumerate(requests) if x),0)
    t=Trace('PC-013','Sparse rotation and all-off transfer interval')
    t.step(dict(Enable=True,**arr('Request',requests,1)),dict(Owner=owner,**arr('Grant',[i+1==owner for i in range(4)],1)))
    t.step(dict(Release=True),dict(Owner=0))
    next_owner=next((i for i in list(range(owner+1,5))+list(range(1,owner+1)) if requests[i-1]),0)
    t.step(dict(Release=False),dict(Owner=next_owner)).step(dict(Reset=True),dict(Owner=0,**arr('Grant',[False]*4,1)))
for mode in range(7):
    t=Trace('PC-014','Phase wrap, invalid code and effective mode changes')
    if mode<3:
        code=mode+1; half=100 if code==1 else 50
        steady,blink=[('Green','Red'),('Red','Yellow'),('Yellow','Green')][mode]
        t.step(dict(ModeCode=code),{steady:True,blink:False,'Error':False}).step(expected={blink:False},repeat=half-1)
        t.step(expected={blink:True}).step(expected={blink:True},repeat=half-1).step(expected={blink:False})
    elif mode==3:
        t.step(dict(Automatic=True,ModeCode=255),dict(Green=True,Error=False)).step(dict(ModeCode=1),dict(Green=True),repeat=99).step(dict(ModeCode=2),dict(Green=False,Red=True))
    elif mode==4:
        t.step(dict(ModeCode=255),dict(Error=True,Green=False,Red=False,Yellow=False)).step(dict(ModeCode=3),dict(Error=False,Yellow=True,Green=False))
    elif mode==5:
        t.step(dict(Automatic=True),dict(Green=True)).step(expected=dict(Yellow=True,Red=False,Green=False),repeat=299).step(expected=dict(Green=True,Yellow=False))
    else:
        t.step(dict(ModeCode=1),dict(Green=True)).step(expected=dict(Red=True),repeat=100).step(dict(Reset=True),dict(Green=False,Red=False,Yellow=False,Error=False)).step(dict(Reset=False),dict(Green=True,Red=False))
for mode in range(7):
    t=Trace('PC-015','Shutdown precedence, timeout and fault latch')
    if mode<2:
        t.step(dict(Activate=True,Healthy=mode!=0,ActiveFeedback=mode==1),dict(State=4,Fault=True,Command=False)).step(dict(Healthy=True,ActiveFeedback=False),dict(State=4))
    elif mode==2:
        t.step(dict(Activate=True,Deactivate=True,Healthy=True),dict(State=3,Command=False)).step(expected=dict(State=0,Fault=False,Command=False))
    else:
        t.step(dict(Activate=True,Healthy=True),dict(State=1,Command=True)).step(dict(Activate=False,ActiveFeedback=True),dict(State=2))
        if mode==3: t.step(dict(ActiveFeedback=False),dict(State=4,Fault=True,Command=False))
        elif mode==4: t.step(dict(Reset=True,Deactivate=True),dict(State=0,Fault=False,Command=False)).step(dict(Reset=False),dict(State=0))
        else:
            t.step(dict(Deactivate=True,Healthy=False),dict(State=3,Command=False)).step(dict(Deactivate=False),dict(State=3),repeat=98)
            t.step(dict(Deactivate=True),dict(State=3))
            t.step(dict(ActiveFeedback=mode==6),dict(State=4 if mode==6 else 0,Fault=mode==6,Command=False))

# Supplied questions: source-specific interfaces and preferred interpretations.
filling=['Pump_Motor','Filling_Valve','Capping_Machine','Packing_Machine','Completion_Light']
confirm=['cleaningConfirmButton','fillingConfirmButton','cappingConfirmButton','packingConfirmButton','finishedButton']
for stage in range(7):
    t=Trace('CP-001','Wrong-stage acknowledgment and held-button rejection')
    t.step(dict(bottleSensor=True),{n:i==0 for i,n in enumerate(filling)})
    for j in range(min(stage,4)):
        t.edge(confirm[j],expected={n:i==j+1 for i,n in enumerate(filling)})
    q=min(stage,4)
    if stage<4:
        wrong=confirm[(q+1)%5]
        t.edge(wrong,expected={n:i==q for i,n in enumerate(filling)})
        t.edge(confirm[q],expected={n:i==q+1 for i,n in enumerate(filling)})
        t.step(expected={n:i==q+1 for i,n in enumerate(filling)},repeat=3)
    else:
        t.edge('finishedButton',dict(bottleSensor=stage==5),{n:False for n in filling})
        t.step(expected={n:i==0 and stage==5 for i,n in enumerate(filling)},repeat=stage-3)
        if stage==6: t.step(dict(bottleSensor=True),{n:i==0 for i,n in enumerate(filling)})
for words in [[0,0xffffffff,0xffffffff,0],[0x80000000,0,1],[0xaaaaaaaa,0x55555555,0],
        [1,3,7,15],[15,7,3,1],[0xffffffff,0x7fffffff,0x80000000],[0,0,0,1]]:
    t=Trace('CP-002','Directional masks and high-bit counts'); prev=0
    for word in words:
        r=word&(~prev&0xffffffff); f=prev&(~word&0xffffffff)
        t.step(dict(value=word),dict(risingBits=r,fallingBits=f,noOfRisingBits=r.bit_count(),noOfFallingBits=f.bit_count(),hasChanged=word!=prev,hasRisingEdges=bool(r),hasFallingEdges=bool(f))); prev=word
for mode in range(7):
    t=Trace('CP-003','Strict hysteresis boundaries and validation priority')
    t.step(dict(Value=21,loLevel=10,hiLevel=20,hystWindow=2),dict(hiAlarm=True,loAlarm=False,status=0,error=False))
    if mode<4:
        v=[20,18,17,9][mode]
        t.step(dict(Value=v),dict(hiAlarm=mode<2,loAlarm=mode==3,status=0,error=False))
    else:
        change=[dict(loLevel=20,hystWindow=100),dict(hystWindow=10),dict(hiLevel=5)][mode-4]
        t.step(change,dict(hiAlarm=True,loAlarm=False,error=True,status='16#8002' if mode==5 else '16#8001'))
        t.step(dict(Value=15,loLevel=10,hiLevel=20,hystWindow=2),dict(hiAlarm=False,loAlarm=False,error=False,status=0))
for interval in [1,7,10,15,29,30,31]:
    t=Trace('CP-004','Nondivisible debounce intervals and emergency requalification')
    n=(30+interval-1)//interval
    base=dict(CycleTime=f'T#{interval}ms',DebounceTime='T#30ms',VISCOSITY_OK=True,PASTE_E_STOP_NC=True)
    if n>1: t.step(base,dict(VFD_RUN=False,PUMP_RUNTIME_ACC='LTIME#0ms'),repeat=n-1)
    t.step(base,dict(VFD_RUN=True,PUMP_RUNTIME_ACC=f'LTIME#{interval}ms',PUMP_MAINT_DUE=False))
    t.step(dict(PASTE_E_STOP_NC=False),dict(VFD_RUN=False,PUMP_RUNTIME_ACC=f'LTIME#{interval}ms'))
    if n>1: t.step(dict(PASTE_E_STOP_NC=True),dict(VFD_RUN=False),repeat=n-1)
    t.step(dict(PASTE_E_STOP_NC=True),dict(VFD_RUN=True,PUMP_RUNTIME_ACC=f'LTIME#{2*interval}ms'))
for debounce in [1,10,11,20,25,50,100]:
    t=Trace('CP-005','Power-up boundary, debounce rounding and immediate alarm removal')
    t.step(dict(Gap_Exceeded=True,Weld_E_Stop_NC=True,DebounceTime=f'T#{debounce}ms'),dict(Weld_Soft_Start_Active=True,Operator_Alert=False),repeat=500)
    n=(debounce+9)//10
    if n>1: t.step(expected=dict(Weld_Soft_Start_Active=False,Operator_Alert=False),repeat=n-1)
    t.step(expected=dict(Weld_Soft_Start_Active=False,Operator_Alert=True))
    t.step(dict(Weld_E_Stop_NC=False),dict(Operator_Alert=False,Weld_Soft_Start_Active=False))
    t.step(dict(Weld_E_Stop_NC=True,Gap_Exceeded=False),dict(Operator_Alert=False))
for cut in [1,2,250,498,499,500,501]:
    t=Trace('CP-006','Interrupted continuous demand and actual-start counting')
    count=int(cut>=500)
    t.step(dict(DO_LOW=True,AERATION_E_STOP_NC=True),dict(BLOWER_RUN=bool(count),AERATION_BLOWER_CYCLE_COUNT=count),repeat=cut)
    t.step(dict(DO_LOW=False),dict(BLOWER_RUN=False,AERATION_BLOWER_CYCLE_COUNT=count))
    t.step(dict(DO_LOW=True),dict(BLOWER_RUN=False),repeat=499).step(expected=dict(BLOWER_RUN=True,AERATION_BLOWER_CYCLE_COUNT=count+1))
for priorities in [[-32768]*5,[32767,-32768,0,1,-1],[1,2,3,4,5],[5,4,3,2,1],[0,1,1,1,1],[-1,0,-1,0,-1],[7,7,6,8,8]]:
    selected=set(sorted(range(1,6),key=lambda i:(-priorities[i-1],i))[:3])
    checks=[(f'@pumps[{i}].RunComd','TRUE' if i in selected else 'FALSE') for i in range(1,6)]
    t=Trace('CP-007','Priority extremes, stable ties and dominant stop','@pumps : ARRAY[1..5] OF ST_Pump;','pumpGroup := @pumps')
    t.step(dict(mode=True,start=True),before=' '.join(f'@pumps[{i}].priority := {v};' for i,v in enumerate(priorities,1)),checks=checks)
    off=[(f'@pumps[{i}].RunComd','FALSE') for i in range(1,6)]
    t.step(dict(stop=True),checks=off).step(dict(stop=False),checks=off).step(dict(start=False)).step(dict(start=True),checks=checks)
for mode,raw,bipolar,enabled,hi,status,out in [(0,-27648,True,True,20,0,10),(0,0,True,True,20,0,15),
        (0,32767,False,True,20,0,None),(1,-1234,False,True,20,0,-123.4),
        (2,1234,False,True,10,0x8002,7),(3,0,False,True,10,0x8001,7),(0,27648,False,False,20,77,7)]:
    if out is None: out=10+raw*10/27648
    t=Trace('CP-008','Ordinal storage ownership, signed scaling and skipped results',
        '@raw : ARRAY[5..6] OF INT; @channels : ARRAY[-2..-1] OF ST_AnalogChannel;','analogValues := @raw, channels := @channels')
    setup=f'@raw[5] := {raw}; @channels[-2].enable := {str(enabled).upper()}; @channels[-2].measuringMode := {mode}; @channels[-2].bipolar := {str(bipolar).upper()}; @channels[-2].loLIM := 10; @channels[-2].hiLIM := {hi}; @channels[-2].outputValue := 7; @channels[-2].retVal := 77; @channels[-1].outputValue := 99;'
    t.step(dict(count=1),before=setup,checks=[('@channels[-2].retVal',str(status)),
        ('ABS(@channels[-2].outputValue - ('+str(out)+')) < 0.0001','TRUE'),('@channels[-1].outputValue','99'),('@raw[5]',str(raw))])
for mode in range(7):
    t=Trace('CP-009','Warm-up, resizing and consumed trigger history')
    t.step(dict(windowSize=3,cyclicExecution=True,value=3),dict(average=3,windowSizeReached=False)).step(dict(value=9),dict(average=6))
    if mode<3:
        size=[0,101,-1][mode]
        t.step(dict(windowSize=size),dict(error=True,status='16#8200',average=0,windowSizeReached=False))
        t.step(dict(windowSize=1,value=-5),dict(error=False,status=0,average=-5,windowSizeReached=True))
    elif mode==3: t.step(dict(windowSize=2,value=10),dict(average=10,windowSizeReached=False)).step(dict(value=20),dict(average=15,windowSizeReached=True))
    elif mode==4: t.step(dict(reset=True,trigger=True),dict(average=0,error=False)).step(dict(reset=False,cyclicExecution=False),dict(average=0))
    elif mode==5: t.step(dict(trigger=True,value=0),dict(average=4,windowSizeReached=True)).step(dict(cyclicExecution=False,value=100),dict(average=4))
    else: t.step(dict(reset=True,windowSize=0),dict(error=False,status=0,average=0)).step(dict(reset=False),dict(error=True,status='16#8200'))
for mode in range(7):
    t=Trace('CP-010','Thermostat equality, sensor bounds and protection precedence')
    if mode<4:
        sensor=[0,100,-0.01,100.01][mode]
        t.step(dict(TemperatureSensorInput=sensor,SetTemperature=101),dict(HeaterOutput=mode<2,HeaterStatus=mode<2,CurrentTemperature=sensor,SetTempDisplay=101,OverheatProtection=False))
    else:
        t.step(dict(TemperatureSensorInput=20,SetTemperature=30),dict(HeaterOutput=True),repeat=500)
        t.step(dict(TemperatureSensorInput=[20,101,30][mode-4]),dict(HeaterOutput=False,OverheatProtection=True))
        t.step(dict(TemperatureSensorInput=20),dict(HeaterOutput=False,OverheatProtection=True),repeat=299)
        t.step(expected=dict(HeaterOutput=True,OverheatProtection=False))
for mode in range(7):
    t=Trace('CP-011','Station acknowledgments and mode-transfer interlocks')
    if mode<3:
        f,r=[(True,True),(True,False),(False,True)][mode]
        t.step(dict(Mode=False,ForwardButton=f,ReverseButton=r),dict(MotorForward=f and not r,MotorReverse=r and not f,CompletionLight=False))
        t.step(dict(Mode=True),dict(MotorForward=False,MotorReverse=False,CompletionLight=False))
    else:
        t.step(dict(Mode=True,SensorA=True,ButtonA=True),dict(MotorForward=True)).step(dict(SensorA=False,ButtonA=False,SensorB=True,ButtonB=True),dict(MotorForward=False))
        t.step(expected=dict(MotorForward=False),repeat=3)
        t.edge('ButtonB',expected=dict(MotorForward=True)).step(dict(SensorB=False,SensorC=True,ButtonC=True),dict(MotorForward=False,CompletionLight=False))
        t.step(expected=dict(CompletionLight=False)).edge('ButtonC',expected=dict(CompletionLight=True))
        if mode==3:
            t.step(expected=dict(CompletionLight=True),repeat=3).step(dict(SensorC=False),dict(CompletionLight=False,MotorForward=False))
        elif mode==4:
            t.step(dict(Mode=False,ReverseButton=True),dict(CompletionLight=False,MotorForward=False,MotorReverse=False))
            t.step(expected=dict(MotorForward=False,MotorReverse=True))
        elif mode==5:
            t.step(dict(SensorC=False,SensorA=True,ButtonA=True),dict(CompletionLight=False,MotorForward=False))
            t.step(expected=dict(MotorForward=False)).edge('ButtonA',expected=dict(MotorForward=True))
        else:
            t.step(dict(Mode=False,SensorA=True,ButtonA=False),dict(CompletionLight=False,MotorForward=False,MotorReverse=False))
            t.step(dict(Mode=True,ButtonA=True),dict(MotorForward=False)).step(expected=dict(MotorForward=False))
            t.edge('ButtonA',expected=dict(MotorForward=True))
for interval in [1,10,70,100,250,500,600]:
    t=Trace('CP-012','Minimum hold with nondivisible interval and invalidity override')
    t.step(dict(CycleTime=f'T#{interval}ms',THICKNESS_SIGNAL_VALID=True,THICKNESS_FAULT=True,FaultTimestamp=-1),dict(THICKNESS_ALARM=True,Slab_Fault_Counter=1,**{'Slab_Fault_History[0]':-1}))
    n=(500+interval-1)//interval
    if n>1:t.step(dict(THICKNESS_FAULT=False),dict(THICKNESS_ALARM=True),repeat=n-1)
    t.step(dict(THICKNESS_FAULT=False),dict(THICKNESS_ALARM=False,Slab_Fault_Counter=1))
    t.step(dict(THICKNESS_FAULT=True,FaultTimestamp=2),dict(THICKNESS_ALARM=True,Slab_Fault_Counter=2))
    t.step(dict(THICKNESS_SIGNAL_VALID=False,CUTTING_RUN=True),dict(THICKNESS_ALARM=False,Slab_Runtime_Accumulator='LTIME#0ms',Slab_Fault_Counter=2))
for mode in range(7):
    t=Trace('CP-013','Occupancy delay continuity and mode-specific offsets')
    t.step(dict(OCCUPANCY_DETECTED=True,HVAC_MODE_SELECTOR=0),dict(SUPPLY_FAN_RUN=False,TEMP_SETPOINT_ADJUST=0),repeat=2999)
    selector=mode%4
    t.step(dict(HVAC_MODE_SELECTOR=selector,ENERGY_SAVING_MODE=True),dict(SUPPLY_FAN_RUN=selector!=3,TEMP_SETPOINT_ADJUST=4 if selector==3 else 0))
    t.step(dict(OCCUPANCY_DETECTED=False),dict(SUPPLY_FAN_RUN=False,TEMP_SETPOINT_ADJUST=[3,1,4,4][selector]))
    if mode>=4: t.step(dict(ENERGY_SAVING_MODE=False),dict(TEMP_SETPOINT_ADJUST=[2,1,4,4][selector]))
for raw,value in [('',0),('1.2.3',0),('1.2.3.4.5',0),('+1.2.3.4',0),('1.2.3.0000256',0),
                  ('000.000.001.002',258),('0'*247+'1.0.0.1',0)]:
    Trace('CP-014','Complete decimal grammar and bounded padding').step(dict(ipText=repr(raw)),dict(ipValue=value)).step(dict(ipText="'1.0.0.0'"),dict(ipValue=0x01000000))
valves=['valveARun','valveBRun','valveCRun','valveDRun','mixMotorRun']
def valve_output(active): return {v:v==active for v in valves}
for mode in range(7):
    t=Trace('CP-015','Recipe capture, threshold overshoot and abort priority')
    if mode<3:
        t.step(dict(estop=True,opeMode=True,autoStart=True,processMode=mode==2),valve_output('valveARun'))
        t.step(dict(autoStart=False,levelSensor=51),valve_output('valveBRun')).step(dict(levelSensor=101),valve_output('valveCRun' if mode==2 else 'mixMotorRun'))
        if mode==2: t.step(expected=valve_output('mixMotorRun'))
        t.step(dict(mixMotorComplete=True),valve_output('valveDRun')).step(dict(levelSensor=0),valve_output('valveDRun'))
        if mode==1: t.step(dict(estop=False),valve_output(None))
    else:
        button,output=[('valveAStart','valveARun'),('valveDStart','valveDRun'),('mixMotorStart','mixMotorRun'),('valveCStart','valveCRun')][mode-3]
        t.step(dict(estop=True,**{button:True}),valve_output(output)).step(expected=valve_output(output),repeat=3)
        t.step(dict(estop=False),valve_output(None)).step(dict(estop=True),valve_output(None))
        t.edge(button,expected=valve_output(output))
for route in [[5],[2,5],[4,2,5],[2,2,5],[4,3,2,4,5],[2,3,2,3,2,3,2,5],[4,4,4,5]]:
    t=Trace('CP-016','Route length, reversals and repeated processing stations')
    def motion(direction):return dict(conveyorLeft=direction<0,conveyorRight=direction>0)
    t.step(dict(sensor1=True,station1Start=True,processLength=len(route),**arr('processSequence',route,1)),motion(1))
    pos=1
    for j,target in enumerate(route):
        inputs={f'sensor{i}':i==target for i in range(1,6)}
        inputs.update(station1Start=False,station2Complete=False,station3Complete=False,station4Complete=False)
        t.step(inputs,motion(0));pos=target
        if target!=5:
            following=route[j+1]
            t.edge(f'station{target}Complete',expected=motion((following>pos)-(following<pos)))
    t.step(expected=motion(0),repeat=3)
for mode in range(7):
    t=Trace('CP-017','Atomic recipe operations, zero ID and held request behavior',
            '@recipes : ARRAY[1..10] OF ST_Recipe;','recipe := @recipes')
    if mode<4:
        op,status=[('queryRecipe',0x8001),('addRecipe',0x8002),('deleteRecipe',0x8004),('modifyRecipe',0x8005)][mode]
        t.step({op:True,'recipeIn.recipeID':0},dict(error=True,status=status,recipeAdded=False,recipeDeleted=False,recipeModified=False),checks=[('@recipes[1].recipeID','0')])
        t.step(expected=dict(error=False,status=0))
    else:
        t.step({'addRecipe':True,'recipeIn.recipeID':-7,'recipeIn.ingredientType':2},dict(recipeAdded=True,status=0))
        t.step({'addRecipe':False})
        if mode==4:
            t.step({'deleteRecipe':True,'modifyRecipe':True,'recipeIn.ingredientType':9},dict(recipeDeleted=True,recipeModified=False,status=0),checks=[('@recipes[1].recipeID','0'),('@recipes[1].ingredientType','2')])
        elif mode==5:
            t.step({'modifyRecipe':True,'recipeIn.ingredientType':9},dict(recipeModified=True,status=0),checks=[('@recipes[1].ingredientType','9')]).step({'modifyRecipe':False,'queryRecipe':True}, {'recipeQueryResult.recipeID':-7,'recipeQueryResult.ingredientType':9})
        else:
            t.step({'queryRecipe':True,'deleteRecipe':True},dict(recipeDeleted=False,status=0,**{'recipeQueryResult.recipeID':-7}),checks=[('@recipes[1].recipeID','-7')])
for scalar,low,n in [('INT',-2,1),('INT',5,2),('DINT',0,3),('WORD',10,4),('BOOL',1,2),('INT',0,7),('DINT',-5,5)]:
    t=Trace('CP-018','Actual capacity, nonzero bounds, circular wrap and reset consumption',
        f'@value : {scalar}; @storage : ARRAY[{low}..{low+n-1}] OF {scalar}; @item : VARIANT; @buffer : VARIANT;',
        'item := @item, buffer := @buffer')
    t.step(before='@item.pValue := ADR(@value); @item.diSize := SIZEOF(@value); @buffer.pValue := ADR(@storage); @buffer.diSize := SIZEOF(@storage);')
    values=[('TRUE' if i%2 else 'FALSE') if scalar=='BOOL' else str(i+1) for i in range(n)]
    for i,v in enumerate(values):t.edge('enqueue',expected=dict(elementCount=i+1,status=0),before=f'@value := {v};')
    t.edge('enqueue',expected=dict(elementCount=n,status='16#8002'))
    t.step(dict(enqueue=False))
    t.edge('dequeue',expected=dict(elementCount=n-1,status=0),checks=[('@value',values[0])])
    t.step(dict(dequeue=False)).edge('enqueue',expected=dict(elementCount=n,status=0),before=f'@value := {values[0]};').step(dict(enqueue=False))
    for i,v in enumerate(values[1:]+values[:1]):t.edge('dequeue',expected=dict(elementCount=n-i-1,status=0),checks=[('@value',v)])
    t.step(dict(reset=True,enqueue=True,dequeue=False),dict(elementCount=0,status=0)).step(dict(reset=False),dict(elementCount=0,status=0))
for mode in range(7):
    t=Trace('CP-019','Opposing commands, limits and consumed automatic start')
    if mode<3:
        b1,b2,c1,c2,limit=[('DownButton','UpButton','MoveDown','MoveUp','DownLimitSwitch'),('LeftButton','RightButton','MoveLeft','MoveRight','LeftLimitSwitch'),('GripButton','ReleaseButton','ActivateGrip','ActivateRelease','GripLimitSwitch')][mode]
        t.step(dict(ManualMode=True,EmergencyStop=True,**{b1:True,b2:True}),{c1:False,c2:False})
        t.step({b2:False,limit:True},{c1:False,c2:False}).step({limit:False},{c1:True,c2:False})
    else:
        t.step(dict(SingleCycleMode=True,EmergencyStop=True,Start=True,UpLimitSwitch=mode!=3,LeftLimitSwitch=True),dict(MoveDown=mode!=3))
        if mode==3: t.step(dict(UpLimitSwitch=True),dict(MoveDown=False)).edge('Start',expected=dict(MoveDown=True))
        elif mode==4: t.step(dict(EmergencyStop=False),dict(MoveDown=False)).step(dict(EmergencyStop=True),dict(MoveDown=False))
        elif mode==5: t.step(dict(SingleCycleMode=False,ContinuousMode=True),dict(MoveDown=False)).step(expected=dict(MoveDown=False)).edge('Start',expected=dict(MoveDown=True))
        else: t.step(dict(DownLimitSwitch=True,UpLimitSwitch=False),dict(MoveDown=False,ActivateGrip=True)).step(dict(EmergencyStop=False),dict(ActivateGrip=False,MoveUp=False))
for weight in [99,100,101,150,199,200,201]:
    t=Trace('CP-020','Weight endpoints, captured temperature and product removal')
    t.step(dict(Mode=True,SensorFeed=True),dict(MotorForward=True))
    t.step(dict(SensorFeed=False,SensorWash=True),dict(MotorForward=False)).step(dict(washComplete=True),dict(MotorForward=True))
    t.step(dict(SensorWash=False,SensorWeight=True),dict(MotorForward=False)).step(dict(weightComplete=True,weight=weight),dict(kick=weight not in range(100,201),MotorForward=weight in range(100,201),firingTemp=500+0.5*(weight-100) if weight in range(100,201) else 0))
    if weight in range(100,201):
        temp=500+0.5*(weight-100)
        t.step(dict(weight=0,SensorWeight=False,SensorFiring=True),dict(MotorForward=False,firingTemp=temp,kick=False)).step(dict(firingComplete=True),dict(MotorForward=True,firingTemp=temp))
        t.step(dict(SensorOutput=True),dict(MotorForward=False,CompletionLight=True)).step(dict(SensorOutput=False),dict(CompletionLight=False))
    else:
        t.step(dict(weight=150),dict(kick=True,MotorForward=False)).step(dict(SensorWeight=False),dict(kick=False,MotorForward=False))

assert len(CASES)==50
assert all(len(rows)==7 for rows in CASES.values())


def with_numeric_errata(cases):
    """Append E001/E002 checkpoints without changing the frozen 2.0 traces."""
    import copy
    import struct
    from fractions import Fraction

    updated = dict(cases)
    for key in ('CP-008', 'CP-009'):
        updated[key] = copy.deepcopy(cases[key])

    def add(row, inputs=None, expected=None, before='', checks=()):
        row['steps'].append(dict(inputs=inputs or {}, expected=expected or {},
                                 repeat=1, before=before, checks=list(checks)))

    def real(word):
        return struct.unpack('>f', struct.pack('>I', word))[0]

    def affine_expectation(lo, hi, raw):
        exact = Fraction(lo) + raw * (Fraction(hi) - Fraction(lo)) / 27648
        overflow_cut = Fraction(2**128 - 2**103)
        infinity = 0x7f800000 if exact >= overflow_cut else 0xff800000 if exact <= -overflow_cut else None
        return dict(erratum='E001', kind='REAL', value=format(float(exact), '.17g'),
                    infinity_bits=infinity)

    # Retain T06's original extrapolation and ownership checks, then exercise
    # both overflow signs and the region where finite REAL_MAX still passes
    # the old finite tolerance even though correct signed infinity is allowed.
    row = updated['CP-008'][2]
    assert row['id'] == 'T06'
    row['purpose'] += '; E001 finite tolerance and signed overflow'
    maximum = real(0x7f7fffff)
    def real_literal(value):
        text = format(value, '.17g')
        return 'REAL#' + (text + '.0' if '.' not in text and 'e' not in text.lower() else text)

    for lo, hi, raw in [(0.0, maximum, 32767),
                        (real(0x7f7ffff9), maximum, 32767),
                        (-maximum, 0.0, -32768)]:
        before = (f'@raw[5] := {raw}; @channels[-2].enable := TRUE; '
                  '@channels[-2].measuringMode := 0; @channels[-2].bipolar := FALSE; '
                  f'@channels[-2].loLIM := {real_literal(lo)}; '
                  f'@channels[-2].hiLIM := {real_literal(hi)};')
        add(row, dict(count=1), before=before,
            checks=[('@channels[-2].retVal', '0'),
                    ('@channels[-2].outputValue', affine_expectation(lo, hi, raw)),
                    ('@channels[-1].outputValue', '99'), ('@raw[5]', str(raw))])

    def mean_expectation(values):
        exact = sum((Fraction(v) for v in values), Fraction()) / len(values)
        return dict(erratum='E002', kind='LREAL', value=format(float(exact), '.17g'))

    row = updated['CP-009'][3]
    assert row['id'] == 'T07'
    row['purpose'] += '; E002 rounded mathematical mean and cancellation'
    add(row, dict(reset=True), dict(average=0, error=False, status=0, windowSizeReached=False))
    history = []
    for value in [2**54, 1, -(2**54)]:
        history.append(value)
        add(row, dict(reset=False, cyclicExecution=True, windowSize=3,
                      value=f'LREAL#{value}.0'),
            dict(average=mean_expectation(history), error=False, status=0,
                 windowSizeReached=len(history) == 3))
    add(row, dict(reset=True), dict(average=0, error=False, status=0, windowSizeReached=False))
    maximum64 = float.fromhex('0x1.fffffffffffffp+1023')
    for count in (1, 2):
        add(row, dict(reset=False, cyclicExecution=True, windowSize=2,
                      value='LREAL#1.7976931348623157E308'),
            dict(average=mean_expectation([maximum64] * count), error=False, status=0,
                 windowSizeReached=count == 2))
    return updated
