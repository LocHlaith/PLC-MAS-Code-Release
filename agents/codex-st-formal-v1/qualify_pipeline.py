"""Exercise native export, execution, review gating and collection with a fixed fixture."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
from unittest.mock import patch

import runner
import worker
from verification import read,write,prepare,engine


def qualify(source,output,resume_check=False):
    output.mkdir(parents=True,exist_ok=False)
    compiled=read(source/'codesys/result.json')
    job=prepare(engine.tasks()['PC-001'],source/'solution.json',output/'formal','codesys',compiled['solution_sha256'])
    solution=read(source/'solution.json')['pous'][0]
    body=solution['implementation']
    for name in ('ContactOK','Request','ActiveStop','Permit','RunCommand','FirstOpen'):
        body=re.sub(r'\b'+name+r'\b','#'+name,body)
    bound=solution['declaration']+'\nBEGIN\n'+body+'\nEND_FUNCTION_BLOCK\n'
    harness='''FUNCTION_BLOCK FV_Contract
VAR_INPUT contacts : ARRAY[1..3] OF BOOL; request : BOOL; END_VAR
VAR_OUTPUT fv_ok : BOOL := TRUE; END_VAR
VAR uut : FB_PC_001; END_VAR
BEGIN
#uut(ContactOK := #contacts, Request := #request);
#fv_ok := (#uut.ActiveStop[1] = NOT #contacts[1])
 AND (#uut.ActiveStop[2] = NOT #contacts[2])
 AND (#uut.ActiveStop[3] = NOT #contacts[3])
 AND (#uut.Permit = (#contacts[1] AND #contacts[2] AND #contacts[3]))
 AND (#uut.RunCommand = (#request AND #contacts[1] AND #contacts[2] AND #contacts[3]))
 AND ((#uut.FirstOpen = 0) = (#contacts[1] AND #contacts[2] AND #contacts[3]))
 AND ((#uut.FirstOpen = 1) = NOT #contacts[1])
 AND ((#uut.FirstOpen = 2) = (#contacts[1] AND NOT #contacts[2]))
 AND ((#uut.FirstOpen = 3) = (#contacts[1] AND #contacts[2] AND NOT #contacts[3]));
END_FUNCTION_BLOCK
'''
    argument=('The binding inserts BEGIN and prefixes local variable references with #; types, array bounds, '
        'assignments and the four-way conditional are unchanged. There is no private state; every output is '
        'overwritten before observation on every invocation, discharging P00. The three direct inversions '
        'implement P01. The conjunction and request assignment implement P02. The mutually exclusive '
        'FirstOpen branches implement exactly the minimum unhealthy index in P03. The independent '
        'monitor uses four Boolean equivalences for that index instead of the source branch sequence. '
        'Every input Boolean tuple is permitted. Initialization of fv_ok is true; P00 requires no '
        'persistent history rather than a pre-call contact indication. Each invocation terminates '
        'without loops. Values 0 through 3 are exactly represented in USINT. This fixture tests the '
        'integration and deliberately leaves the independent review pending.\n')
    proposal=dict(candidate_scl=bound,binding=argument,proof=argument,harness_scl=harness,limitation='',lemmas=[],
        plan_json=json.dumps(dict(kind='whole-program-invariant',covered_properties=['P00','P01','P02','P03'],
            native_semantics_complete=True,termination_argument='Finite straight-line code and four conditional branches.')))
    calls=dict(proposal=0,review=0)
    def model(folder,workspace,config,key,runtime,prompt,timeout,schema):
        role='review' if folder.name=='review' else 'proposal'
        calls[role]+=1
        if resume_check and role=='review' and calls[role]==1:
            raise worker.TransportPending('Synthetic checkpoint boundary')
        folder.mkdir(parents=True,exist_ok=True)
        if folder.name=='review':
            response=dict(complete=False,candidate_sha256='',native_result_sha256='',
                          review='Synthetic review deliberately withheld to test UNKNOWN gating.')
        else:
            response=proposal
        write(folder/'response.json',response)
        write(folder/'invocation.json',dict(status='completed',turn_completed=True,synthetic=True,model_invoked=False))
        (folder/'events.jsonl').write_text('{"type":"turn.completed","synthetic":true}\n',encoding='utf-8')
        return dict(status='completed')
    config=read(Path(__file__).parent/'configs/hidden-answered-gpt-6.1-sol.json')
    runtime=Path(os.environ['LOCALAPPDATA'])/'PLC-MAS/runtime'
    with patch.object(worker,'call_model',side_effect=model):
        if resume_check:
            try:
                worker.verify_candidate(job,config,None,runtime)
            except worker.TransportPending:
                pass
            else:
                raise AssertionError('Synthetic checkpoint boundary was not reached')
            with patch.object(worker.baseline,'execute',side_effect=AssertionError('Completed native commands must not rerun')):
                result=worker.verify_candidate(job,config,None,runtime)
            if calls!=dict(proposal=1,review=2):
                raise AssertionError('Completed proof proposal was regenerated')
        else:
            result=worker.verify_candidate(job,config,None,runtime)
    passed=(result['local'].get('verdict')=='PROVED' and result['local']['status']=='UNKNOWN'
            and result['web']['status']=='BLOCKED' and not result['original_program_proved'])
    record=dict(status='pass' if passed else 'fail',synthetic_model_proposal=True,native_execution=True,result=result,
                resume_check=resume_check,synthetic_calls=calls)
    write(output/'qualification.json',record)
    print(json.dumps(record,indent=2))
    return passed


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--resume-check',action='store_true')
    args=parser.parse_args()
    raise SystemExit(0 if qualify(args.source.resolve(),args.output.resolve(),args.resume_check) else 1)
