"""Independent scan recurrences for checking the 500 authored test traces.

These evaluators read no generated PLC candidate or reference implementation.
They implement the task predicates using Python arithmetic and explicit state.
They validate test expectations, not the behavior of a native PLC runtime.
"""
from collections import defaultdict
from fractions import Fraction
import binascii
import json
import math
import re
import statistics
import struct

from functional_cases import cases_for
from run import ROOT, read_json, sha256, write_json
from test_functional import trace_contract


def value(raw):
    if not isinstance(raw, str):
        return raw
    raw = raw.strip()
    if raw.upper() in ('TRUE', 'FALSE'):
        return raw.upper() == 'TRUE'
    if raw.startswith("'"):
        return raw[1:-1]
    if re.fullmatch(r'16#[0-9a-f]+', raw, re.I):
        return int(raw[3:], 16)
    timer = re.fullmatch(r'(?:L?TIME|T)#(\d+)(ms|h)', raw, re.I)
    if timer:
        return int(timer[1]) * (3600000000000 if timer[2].lower() == 'h' else 1000000)
    if raw.startswith('REAL#'):
        return struct.unpack('f', struct.pack('f', float(raw[5:])))[0]
    if raw.startswith('LREAL#'):
        return float(raw[6:])
    return float(raw) if any(c in raw.lower() for c in '.e') else int(raw)


class Oracle:
    def __init__(self, key, case):
        self.key = key
        self.inputs = defaultdict(int)
        self.outputs = defaultdict(int)
        self.storage = defaultdict(int)
        self.state = defaultdict(int)
        self.previous = {}
        self.case = case

    def scan(self, step):
        x, o, a, s = self.inputs, self.outputs, self.storage, self.state
        x.update({k: value(v) for k, v in step['inputs'].items()})
        for statement in step['before'].split(';'):
            if not statement.strip():
                continue
            name, raw = statement.strip().split(' := ', 1)
            if raw.startswith(('ADR(', 'SIZEOF(')):
                continue  # The FIFO evaluator uses the declared scalar and capacity.
            a[name] = value(raw)
        rise = lambda name: bool(x[name] and not self.previous.get(name, 0))
        changed = lambda name: name in self.previous and x[name] != self.previous[name]
        arr = lambda name, n, start=0: [x[f'{name}[{i}]'] for i in range(start, start+n)]
        emit = lambda name, values, start=0: o.update({f'{name}[{i}]': v for i,v in enumerate(values,start)})
        key = self.key
        if key in ('PC-002','PC-006','PC-009','PC-010','PC-015','CP-006','CP-010','CP-011'):
            o.update(trace_contract(key, x, s))
        elif key == 'LP-001':
            n = ((x['Actual'] ^ x['Expected']) & x['Mask']).bit_count()
            o.update(MismatchCount=n, Match=n == 0)
        elif key == 'LP-002':
            valid = 1 <= x['Width'] <= 16 and x['Gray'] < 2**x['Width']
            n, gray = 0, x['Gray']
            while gray and valid:
                n ^= gray
                gray >>= 1
            o.update(Position=n, Error=not valid)
        elif key == 'LP-003':
            c,b = x['Command'], x['Band']
            o.update(Error=b<0, Correction=0 if b<0 else max(c-b,0) if c>=0 else min(c+b,0))
        elif key == 'LP-004':
            error = x['OnLimit'] <= x['OffLimit']
            demand = False if x['Reset'] or error else True if x['Temperature']>x['OnLimit'] else False if x['Temperature']<x['OffLimit'] else o['Demand']
            o.update(Error=error, Demand=demand)
        elif key == 'LP-005':
            if x['Reset']:
                o.update(Minimum=0, Maximum=0, Valid=False)
            elif rise('Sample'):
                o.update(Minimum=min(o['Minimum'],x['Value']) if o['Valid'] else x['Value'],
                         Maximum=max(o['Maximum'],x['Value']) if o['Valid'] else x['Value'],Valid=True)
        elif key == 'LP-006':
            h = [] if x['Reset'] else (s.get('h',[])+[x['Value']])[-5:] if rise('Sample') else s.get('h',[])
            s['h']=h
            o.update(Count=len(h), Median=statistics.median(h) if h else 0)
        elif key == 'LP-007':
            error = not (0<x['UpPerSecond']<=10000 and 0<x['DownPerSecond']<=10000)
            v=o['OutputValue']; target=min(100,max(0,x['Target']))
            if x['Reset']: v=0
            elif not error and x['Enable']:
                v=min(target,v+0.01*x['UpPerSecond']) if target>=v else max(target,v-0.01*x['DownPerSecond'])
            o.update(OutputValue=v,Error=error)
        elif key == 'LP-008':
            n=x['Length']; error=n>32
            o.update(Checksum=0 if error else binascii.crc_hqx(bytes(arr('Data',n)),65535),Error=error)
        elif key == 'LP-009':
            error=False
            if x['Reset']: o['Volume']=0; s['valid']=False
            elif not x['Enable']: s['valid']=False
            elif not 0<=x['Flow']<=1000: error=True; s['valid']=False
            else:
                increment=0.005*(s['flow']+x['Flow']) if s['valid'] else 0
                if o['Volume']+increment>1e9: error=True; s['valid']=False
                else: o['Volume']+=increment; s.update(valid=True,flow=x['Flow'])
            o['Error']=error
        elif key == 'LP-010':
            if x['Reset']:
                o.update(Value=0,Busy=False,Done=False,Error=False); s.clear()
            elif o['Busy']:
                if not x['Pause']:
                    j=s['j']; t=s['t']+1; d=s['durations'][j]
                    o.update(Value=s['points'][j]+(s['points'][j+1]-s['points'][j])*t/d,Error=False)
                    if t==d:
                        if j==2: o.update(Busy=False,Done=True)
                        else: j+=1; t=0
                    s.update(j=j,t=t)
            elif rise('Start'):
                points,durations=arr('Points',4),arr('DurationTicks',3,1)
                valid=all(-1000<=v<=1000 for v in points) and all(1<=v<=60000 for v in durations)
                o.update(Busy=valid,Done=False,Error=not valid)
                if valid: s.update(points=points,durations=durations,j=0,t=0); o['Value']=points[0]
        elif key == 'LP-011':
            o['Value']=int.from_bytes(bytes(arr('Bytes',4)),'little' if x['LittleEndian'] else 'big')
        elif key == 'LP-012':
            raw=x['Text']; valid=bool(re.fullmatch(r'[+-]?[0-9]+',raw))
            n=int(raw) if valid else 0; valid=valid and -32768<=n<=32767
            o.update(Value=n if valid else 0,Error=not valid)
        elif key == 'LP-013':
            error=x['Count']>16; values=[] if error else arr('Values',x['Count'])
            emit('Bins',[sum(10*i<=v<(10*i+10) or i==3 and v==40 for v in values) for i in range(4)])
            o.update(Outside=sum(v<0 or v>40 for v in values),Error=error)
        elif key == 'LP-014':
            xx,yy=arr('X',5),arr('Y',5); v=x['InputValue']
            error=any(xx[i+1]-xx[i]<0.001 for i in range(4))
            clamp=not error and (v<xx[0] or v>xx[-1])
            result=0
            if not error:
                if v<=xx[0]:result=yy[0]
                elif v>=xx[-1]:result=yy[-1]
                else:
                    i=next(i for i in range(4) if xx[i]<=v<=xx[i+1])
                    result=yy[i]+(yy[i+1]-yy[i])*(v-xx[i])/(xx[i+1]-xx[i])
            o.update(Value=result,Clamped=clamp,Error=error)
        elif key == 'LP-015':
            digits=[(x['Packed']>>(4*i))&15 for i in range(4)]; error=any(v>9 for v in digits)
            o.update(Error=error,BatchNumber=0 if error else sum(v*10**i for i,v in enumerate(digits)))
        elif key == 'PC-001':
            contacts=arr('ContactOK',3,1); permit=all(contacts)
            emit('ActiveStop',[not v for v in contacts],1)
            o.update(Permit=permit,RunCommand=bool(permit and x['Request']),FirstOpen=0 if permit else contacts.index(False)+1)
        elif key == 'PC-003':
            n=0 if x['Reset'] else (o['Pattern']+1)%5 if rise('Advance') else o['Pattern']
            o.update(Pattern=n,Green=n in (1,4),Red=n in (2,4),Yellow=n in (3,4))
        elif key == 'PC-004':
            if x['Reset']:o.clear()
            elif rise('Sample'):
                if x['NodeOK'] and 1<=x['LatencyMs']<=60000:
                    o.update(MinLatencyMs=min(o['MinLatencyMs'],x['LatencyMs']) if o['HaveValid'] else x['LatencyMs'],
                             MaxLatencyMs=max(o['MaxLatencyMs'],x['LatencyMs']) if o['HaveValid'] else x['LatencyMs'],HaveValid=True)
                else:o['ErrorCount']=min(65535,o['ErrorCount']+1)
        elif key == 'PC-005':
            if x['Reset']:o.clear()
            elif rise('Tick') and o['Frames']<4:
                emit('Data',arr('Signals',5,1),o['Frames']*5+1);o['Frames']+=1
            o['Finished']=o['Frames']==4
        elif key == 'PC-007':
            occupied=s.setdefault('occupied',set()); store,retrieve=rise('Store'),rise('Retrieve')
            status,slot=0,0
            if x['Reset']:occupied.clear()
            elif store and retrieve:status=0x8003
            elif store:
                if len(occupied)==9:status=0x8001
                else:slot=max(set(range(1,10))-occupied);occupied.add(slot)
            elif retrieve:
                if not occupied:status=0x8002
                else:slot=min(occupied);occupied.remove(slot)
            emit('Occupied',[i in occupied for i in range(1,10)],1)
            o.update(Status=status,SelectedSlot=slot,Count=len(occupied),Free=9-len(occupied))
        elif key == 'PC-008':
            q=o['State'];d=s['d']
            if x['Reset']:q=0;s.clear();emit('Delivered',[0]*3,1)
            elif not x['Permit']:q=3
            elif q==0 and rise('Start'):
                q=1 if x['PartPresent'] and 1<=x['Destination']<=3 else 3
                if q==1:s.update(d=x['Destination'],t=0,u=0);d=s['d']
            elif q==1:
                if x[f'AtStation[{d}]']:q=2;s['u']=0
                else:s['t']+=1;q=3 if s['t']>=500 else 1
            elif q==2:
                if x[f'Unloaded[{d}]']:q=0;o[f'Delivered[{d}]']=min(65535,o[f'Delivered[{d}]']+1)
                else:s['u']+=1;q=3 if s['u']>=200 else 2
            emit('Unload',[q==2 and i==d for i in range(1,4)],1)
            o.update(State=q,Fault=q==3,Conveyor=q==1)
        elif key == 'PC-011':
            slots=s.setdefault('slots',dict.fromkeys([(r,c) for r in (1,2) for c in (1,2,3)],0))
            put,take=rise('Put'),rise('Take');status,taken=0,0
            if x['Reset']:slots.update(dict.fromkeys(slots,0))
            elif put and take:status=0x8003
            elif put:
                if not x['PalletId']:status=0x8004
                elif x['PalletId'] in slots.values():status=0x8005
                elif all(slots.values()):status=0x8001
                else:slots[max(k for k,v in slots.items() if not v)]=x['PalletId']
            elif take:
                if not any(slots.values()):status=0x8002
                else:i=min(k for k,v in slots.items() if v);taken=slots[i];slots[i]=0
            o.update({f'Slots[{r},{c}]':v for (r,c),v in slots.items()})
            o.update(Status=status,TakenId=taken,Count=sum(bool(v) for v in slots.values()))
        elif key == 'PC-012':
            queue=s.setdefault('queue',[]);enq,deq=rise('Enqueue'),rise('Dispatch');status,ident=0,0
            if x['Reset']:queue.clear()
            elif enq and deq:status=0x8003
            elif enq:
                if not x['JobId'] or any(v[0]==x['JobId'] for v in queue):status=0x8004
                elif len(queue)==4:status=0x8001
                else:queue.append((x['JobId'],x['Priority']))
            elif deq:
                if not queue:status=0x8002
                else:ident=queue.pop(min(range(len(queue)),key=lambda i:queue[i][1]))[0]
            o.update(Status=status,DispatchedId=ident,Count=len(queue))
        elif key == 'PC-013':
            owner=o['Owner'];last=s.get('last',4)
            if x['Reset']:owner=0;last=4
            elif not x['Enable']:last=owner or last;owner=0
            elif owner:last=owner;owner=owner if x[f'Request[{owner}]'] and not rise('Release') else 0
            else:
                order=[(last+i-1)%4+1 for i in range(1,5)]
                owner=next((i for i in order if x[f'Request[{i}]']),0);last=owner or last
            s['last']=last;o['Owner']=owner;emit('Grant',[i==owner for i in range(1,5)],1)
        elif key == 'PC-014':
            mode=x['ModeCode'];error=not x['Automatic'] and mode>3
            if x['Reset'] or error:s.update(valid=False,phase=0);o.update(Green=False,Red=False,Yellow=False,Error=bool(error and not x['Reset']))
            else:
                period=300 if x['Automatic'] else {0:1,1:200,2:100,3:100}[mode]
                p=0 if not s['valid'] or changed('Automatic') or not x['Automatic'] and changed('ModeCode') else (s['phase']+1)%period
                s.update(valid=True,phase=p)
                if x['Automatic']:o.update(Green=p<100,Red=100<=p<200,Yellow=p>=200)
                else:o.update(Green=mode==1 or mode==3 and p>=50,Red=mode==2 or mode==1 and p>=100,Yellow=mode==3 or mode==2 and p>=50)
                o['Error']=False
        else:
            self.course(rise,changed,arr,emit)
        self.previous=dict(x)
        return dict(x)|dict(o)|dict(a)

    def course(self,rise,changed,arr,emit):
        x,o,a,s=self.inputs,self.outputs,self.storage,self.state
        key=self.key
        if key=='CP-001':
            q=s['q'];buttons=['cleaningConfirmButton','fillingConfirmButton','cappingConfirmButton','packingConfirmButton','finishedButton']
            if q==0 and x['bottleSensor']:q=1
            elif q and rise(buttons[q-1]):q=(q+1)%6
            s['q']=q
            o.update({name:q==i for i,name in enumerate(['Pump_Motor','Filling_Valve','Capping_Machine','Packing_Machine','Completion_Light'],1)})
        elif key=='CP-002':
            current=x['value'];old=self.previous.get('value',0);r=current&(~old&0xffffffff);f=old&(~current&0xffffffff)
            o.update(risingBits=r,fallingBits=f,noOfRisingBits=r.bit_count(),noOfFallingBits=f.bit_count(),hasChanged=bool(r|f),hasRisingEdges=bool(r),hasFallingEdges=bool(f))
        elif key=='CP-003':
            status=0x8001 if x['loLevel']>=x['hiLevel'] else 0x8002 if x['hystWindow']>=x['hiLevel']-x['loLevel'] else 0
            o.update(status=status,error=bool(status))
            if not status:
                v=x['Value'];o['hiAlarm']=True if v>x['hiLevel'] else False if v<x['hiLevel']-x['hystWindow'] else o['hiAlarm']
                o['loAlarm']=True if v<x['loLevel'] else False if v>x['loLevel']+x['hystWindow'] else o['loAlarm']
        elif key=='CP-004':
            assert x['CycleTime']>0 and x['DebounceTime']>0
            s['b']=min(x['DebounceTime'],s['b']+x['CycleTime']) if x['VISCOSITY_OK'] and x['PASTE_E_STOP_NC'] else 0
            run=bool(x['VISCOSITY_OK'] and x['PASTE_E_STOP_NC'] and s['b']>=x['DebounceTime'])
            o['PUMP_RUNTIME_ACC']=min(2**63-1,o['PUMP_RUNTIME_ACC']+(x['CycleTime'] if run else 0))
            o.update(VFD_RUN=run,PUMP_MAINT_DUE=o['PUMP_RUNTIME_ACC']>=500*3600000000000)
        elif key=='CP-005':
            inhibited=s['age']<500;s['age']=min(500,s['age']+1)
            s['b']=0 if inhibited or not x['Weld_E_Stop_NC'] or not x['Gap_Exceeded'] else min(x['DebounceTime'],s['b']+10000000)
            o.update(Weld_Soft_Start_Active=inhibited,Operator_Alert=bool(not inhibited and x['Weld_E_Stop_NC'] and x['Gap_Exceeded'] and s['b']>=x['DebounceTime']))
        elif key=='CP-007':
            s['enabled']=False if x['stop'] else True if rise('start') else s['enabled']
            chosen=sorted(range(1,6),key=lambda i:(-a[f'@pumps[{i}].priority'],i))[:3]
            for i in range(1,6):a[f'@pumps[{i}].RunComd']=bool(s['enabled'] and (i in chosen if x['mode'] else a[f'@pumps[{i}].selection']))
        elif key=='CP-008':
            assert 0<=x['count']<=2
            for i in range(x['count']):
                prefix=f'@channels[{i-2}].';field=lambda name:a[prefix+name]
                if not field('enable'):continue
                mode=field('measuringMode');lo,hi=Fraction(field('loLIM')),Fraction(field('hiLIM'));raw=a[f'@raw[{i+5}]']
                status=0x8001 if mode not in (0,1,2) else 0x8002 if hi<=lo else 0
                a[prefix+'retVal']=status
                if not status:
                    result=(lo+Fraction(raw+27648,55296)*(hi-lo) if field('bipolar') else lo+Fraction(raw,27648)*(hi-lo)) if mode==0 else Fraction(raw,10 if mode==1 else 100)
                    a[prefix+'outputValue']=result
        elif key=='CP-009':
            n=x['windowSize'];h=s.get('h',[])
            if x['reset'] or not 1<=n<=100:
                s.update(h=[],n=0);o.update(average=0,windowSizeReached=False,error=bool(not x['reset']),status=0 if x['reset'] else 0x8200)
            else:
                if s['n']!=n:h=[]
                if x['cyclicExecution'] or rise('trigger'):h=(h+[Fraction(x['value'])])[-n:]
                s.update(h=h,n=n);o.update(average=float(sum(h,Fraction())/len(h)) if h else 0,windowSizeReached=len(h)==n,error=False,status=0)
        elif key=='CP-012':
            valid=x['THICKNESS_SIGNAL_VALID'];fault=bool(valid and x['THICKNESS_FAULT']);edge=fault and not s['fault']
            if edge:
                s['remaining']=500000000;o['Slab_Fault_Counter']=min(65535,o['Slab_Fault_Counter']+1)
                emit('Slab_Fault_History',[x['FaultTimestamp']]+[o[f'Slab_Fault_History[{i}]'] for i in range(4)])
            else:s['remaining']=max(0,s['remaining']-x['CycleTime'])
            if not valid:s['remaining']=0
            o['THICKNESS_ALARM']=bool(valid and (fault or s['remaining']>0))
            if valid and not x['THICKNESS_FAULT'] and x['CUTTING_RUN']:o['Slab_Runtime_Accumulator']=min(2**63-1,o['Slab_Runtime_Accumulator']+x['CycleTime'])
            s['fault']=fault
        elif key=='CP-013':
            mode=x['HVAC_MODE_SELECTOR'];assert mode in (0,1,2,3)
            s['b']=min(3000,s['b']+1) if x['OCCUPANCY_DETECTED'] and mode!=3 else 0
            o.update(SUPPLY_FAN_RUN=s['b']==3000,TEMP_SETPOINT_ADJUST=4 if mode==3 else 0 if x['OCCUPANCY_DETECTED'] else (3 if x['ENERGY_SAVING_MODE'] else 2) if mode==0 else 1 if mode==1 else 4)
        elif key=='CP-014':
            parts=x['ipText'].split('.');valid=len(parts)==4 and all(re.fullmatch('[0-9]{1,3}',p) and int(p)<=255 for p in parts)
            o['ipValue']=sum(int(p)*256**(3-i) for i,p in enumerate(parts)) if valid else 0
        elif key=='CP-015':
            names=['valveARun','valveBRun','valveCRun','mixMotorRun','valveDRun'];q=s['q']
            if not x['estop'] or changed('opeMode'):q=0;s['latched']=False;o.update(dict.fromkeys(names,False))
            elif not x['opeMode']:
                q=0
                for name,button in zip(names,['valveAStart','valveBStart','valveCStart','mixMotorStart','valveDStart']):o[name]=bool(o[name])!=rise(button)
            else:
                if q in (0,5) and rise('autoStart'):q=1;s['latched']=x['processMode']
                elif q==1 and x['levelSensor']>=50:q=2
                elif q==2 and x['levelSensor']>=80:q=3 if s['latched'] else 4
                elif q==3 and x['levelSensor']>=100:q=4
                elif q==4 and x['mixMotorComplete']:q=5
                o.update({name:q==i for i,name in enumerate(names,1)})
            s['q']=q
        elif key=='CP-016':
            q=s['q'];pos=s.get('pos',1);j=s['j'];route=s.get('route',[])
            if q==0 and x['sensor1'] and rise('station1Start'):
                route=arr('processSequence',x['processLength'],1);assert route and route[-1]==5 and all(v in (2,3,4) for v in route[:-1]);q=1;j=0;pos=1
            elif q==1 and (x[f'sensor{route[j]}'] or pos==route[j]):pos=route[j];q=0 if pos==5 else 2
            elif q==2 and rise(f'station{pos}Complete'):j+=1;q=2 if route[j]==pos else 1
            s.update(q=q,pos=pos,j=j,route=route)
            o.update(conveyorLeft=q==1 and route[j]<pos,conveyorRight=q==1 and route[j]>pos)
        elif key=='CP-017':
            fields=['recipeID','ingredientType','ingredientRatio','productionTemperature'];ident=x['recipeIn.recipeID']
            match=next((i for i in range(1,11) if ident and a[f'@recipes[{i}].recipeID']==ident),None)
            empty=next((i for i in range(1,11) if not a[f'@recipes[{i}].recipeID']),None)
            op=next((v for v in ['query','add','delete','modify'] if rise(v+'Recipe')),None);status=0
            if op=='query':
                if match is None:status=0x8001
                else:o.update({f'recipeQueryResult.{f}':a[f'@recipes[{match}].{f}'] for f in fields})
            elif op=='add':
                if not ident or match is not None:status=0x8002
                elif empty is None:status=0x8003
                else:a.update({f'@recipes[{empty}].{f}':x['recipeIn.'+f] for f in fields})
            elif op in ('delete','modify'):
                if match is None:status=0x8004 if op=='delete' else 0x8005
                elif op=='delete':a[f'@recipes[{match}].recipeID']=0
                else:a.update({f'@recipes[{match}].{f}':x['recipeIn.'+f] for f in fields})
            o.update(status=status,error=bool(status),recipeAdded=op=='add' and not status,recipeDeleted=op=='delete' and not status,recipeModified=op=='modify' and not status)
        elif key=='CP-018':
            low,high=map(int,re.search(r'@storage : ARRAY\[(-?\d+)\.\.(-?\d+)\]',self.case.declarations).groups());capacity=high-low+1
            assert not (x['enqueue'] and x['dequeue'])
            queue=s.setdefault('queue',[]);status=0
            if x['reset']:queue.clear();s['tail']=0
            elif rise('enqueue'):
                if len(queue)==capacity:status=0x8002
                else:queue.append(a['@value']);a[f'@storage[{low+s["tail"]}]']=a['@value'];s['tail']=(s['tail']+1)%capacity
            elif rise('dequeue'):
                if not queue:status=0x8001
                else:a['@value']=queue.pop(0)
            o.update(elementCount=len(queue),status=status)
        elif key=='CP-019':
            modes=['ManualMode','SingleStepMode','SingleCycleMode','ContinuousMode'];assert sum(bool(x[m]) for m in modes)<=1
            commands=['MoveDown','ActivateGrip','MoveUp','MoveRight','ActivateRelease','MoveLeft']
            limits=['DownLimitSwitch','GripLimitSwitch','UpLimitSwitch','RightLimitSwitch','ReleaseLimitSwitch','LeftLimitSwitch']
            o.update(dict.fromkeys(commands,False));q=s['q'];j=s['j']
            if not x['EmergencyStop'] or any(changed(m) for m in modes) or not any(x[m] for m in modes):q=j=0
            elif x['ManualMode']:
                q=j=0
                for command,limit,button,opposite in zip(commands,limits,['DownButton','GripButton','UpButton','RightButton','ReleaseButton','LeftButton'],['UpButton','ReleaseButton','DownButton','LeftButton','GripButton','RightButton']):o[command]=bool(x[button] and not x[opposite] and not x[limit])
            else:
                actions=[0,1,2,3,0,4,2,5]
                if q==0:
                    if rise('Start') and (j or x['UpLimitSwitch'] and x['LeftLimitSwitch']):q=1
                elif x[limits[actions[j]]]:
                    q=0 if x['SingleStepMode'] or j==7 and x['SingleCycleMode'] else 1;j=(j+1)%8
                if q:o[commands[actions[j]]]=not x[limits[actions[j]]]
            s.update(q=q,j=j)
        elif key=='CP-020':
            q=s['q']
            if changed('Mode') or not x['Mode']:
                q=0;o.update(firingTemp=0,kick=False,CompletionLight=False,MotorForward=bool(not changed('Mode') and x['ForwardButton'] and not x['ReverseButton']),MotorReverse=bool(not changed('Mode') and x['ReverseButton'] and not x['ForwardButton']))
            else:
                if q==0 and x['SensorFeed']:q=1;o['firingTemp']=0
                elif q==1 and x['SensorWash']:q=2
                elif q==2 and x['washComplete']:q=3
                elif q==3 and x['SensorWeight']:q=4
                elif q==4 and x['weightComplete']:
                    q=5 if 100<=x['weight']<=200 else 9
                    if q==5:o['firingTemp']=500+0.5*(x['weight']-100)
                elif q==5 and x['SensorFiring']:q=6
                elif q==6 and x['firingComplete']:q=7
                elif q==7 and x['SensorOutput']:q=8
                elif q==8 and not x['SensorOutput'] or q==9 and not x['SensorWeight']:q=0
                o.update(MotorForward=q in (1,3,5,7),MotorReverse=False,kick=q==9,CompletionLight=q==8)
            s['q']=q
        else:raise KeyError(key)


def observe(expression,observed):
    expression=expression.removeprefix('$.')
    if expression.startswith('ABS('):
        match=re.fullmatch(r'ABS\((@[\w.\[\]-]+) - (.+)\) < (.+)',expression)
        if not match:raise ValueError(expression)
        raw=match[2].strip('()')
        return abs(float(observed[match[1]])-value(raw))<value(match[3])
    return observed.get(expression,0)


def validate_all():
    tasks=[t for collection in ('course_public','library_primitives','process_control')
           for t in read_json(ROOT/'datasets'/collection/'tasks.json')]
    rows=[];errors=[]
    for task in tasks:
        cases=cases_for(task['id']);assert [c.id for c in cases]==[t['id'] for t in task['formal_specification']['test_cases']]
        count=scans=0
        for case in cases:
            oracle=Oracle(task['id'],case);tick=0
            for step in case.steps:
                for _ in range(step['repeat']):
                    observed=oracle.scan(step);tick+=1;scans+=1
                for expression,expected in list(step['expected'].items())+step['checks']:
                    actual=observe(expression,observed);count+=1
                    if isinstance(expected,dict):
                        target=float(expected['value'])
                        if expected['kind']=='REAL':
                            cut=Fraction(2**128-2**103)
                            bits=0x7f800000 if actual>=cut else 0xff800000 if actual<=-cut else None
                            valid=bits==expected.get('infinity_bits') and abs(float(actual)-target)<=1e-4+1e-6*abs(target)
                        else:valid=actual==target
                    else:
                        target=value(expected)
                        valid=actual==target if isinstance(target,(bool,str)) else abs(float(actual)-target)<=1e-6
                    if not valid:errors.append(dict(task_id=task['id'],case_id=case.id,tick=tick,expression=expression,expected=expected,oracle=str(actual)))
        rows.append(dict(task_id=task['id'],cases=len(cases),scans=scans,assertions=count))
    assert len(rows)==50 and sum(r['cases'] for r in rows)==500
    return dict(status='pass' if not errors else 'fail',tasks=50,cases=500,
                assertions=sum(r['assertions'] for r in rows),errors=errors,coverage=rows,
                method='Replay every authored checkpoint against independent task-predicate recurrences; exact rational arithmetic for CP-008 and CP-009.',
                scope='Offline expectation consistency. Native compilation, generic VARIANT binding and exhaustive input coverage are separate checks.',
                files={p:sha256(ROOT/p) for p in ('evaluation/case_oracles.py','evaluation/test_functional.py','evaluation/functional_cases.py','datasets/curation/additional_cases.py','datasets/curation/formal_specs.py','datasets/curation/formal_errata.py')})


if __name__=='__main__':
    result=validate_all()
    write_json(ROOT/'datasets/reports/test_case_validation.json',result)
    print(json.dumps({k:result[k] for k in ('status','tasks','cases','assertions','errors')},indent=2))
    raise SystemExit(0 if result['status']=='pass' else 1)
