"""Checks that guard test coverage and prevent vacuous functional passes."""

import unittest
import json
import hashlib
import math
from fractions import Fraction

from functional import Case, build_program, numeric_assertion
from functional_cases import cases_for, ADDITIONAL, _additional
from run import ROOT, read_json


class FunctionalTests(unittest.TestCase):
    def test_frozen_20_programs_and_checkpoints_match_original(self):
        # Generated from all 50 hosts at immutable upstream 3556d67f.
        tasks = sorted([t for c in ('course_public', 'library_primitives', 'process_control')
                        for t in read_json(ROOT/'datasets'/c/'tasks.json')], key=lambda t:t['id'])
        rows = [(t['id'], build_program('FB_Probe', cases_for(t['id'], include_errata=False))) for t in tasks]
        digest = hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        self.assertEqual(digest, '56dfc715cb0873598c8269591fb20f04837d152858d2cabf588138b8a93c25e8')

    def test_numeric_errata_copy_only_two_cases_and_preserve_original_steps(self):
        original = _additional['CASES']
        before = json.dumps(original, sort_keys=True)
        updated = _additional['with_numeric_errata'](original)
        self.assertEqual(json.dumps(original, sort_keys=True), before)
        self.assertEqual({key for key in original if updated[key] != original[key]}, {'CP-008', 'CP-009'})
        for key, changed in [('CP-008', 'T06'), ('CP-009', 'T07')]:
            self.assertEqual(len(updated[key]), 7)
            for old, new in zip(original[key], updated[key]):
                if old['id'] == changed:
                    self.assertEqual(new['steps'][:len(old['steps'])], old['steps'])
                else:
                    self.assertEqual(new, old)

    def test_overflow_erratum_keeps_the_finite_tolerance_alternative(self):
        row = next(c for c in cases_for('CP-008') if c.id == 'T06')
        policies = [value for step in row.steps for _, value in step['checks'] if isinstance(value, dict)]
        self.assertEqual([p['infinity_bits'] for p in policies], [0x7f800000, 0x7f800000, 0xff800000])
        maximum = Fraction(2**128 - 2**104)
        tolerance = lambda p: Fraction('0.0001') + Fraction('0.000001') * abs(Fraction(p['value']))
        self.assertGreater(abs(maximum-Fraction(policies[0]['value'])), tolerance(policies[0]))
        self.assertLess(abs(maximum-Fraction(policies[1]['value'])), tolerance(policies[1]))
        self.assertGreater(abs(-maximum-Fraction(policies[2]['value'])), tolerance(policies[2]))
        for index, policy in enumerate(policies, 1):
            rendered = numeric_assertion('candidate', policy, index)
            code = '\n'.join(rendered['statements'])
            finite_branch, nonfinite_branch = code.split('\nELSE\n')
            self.assertIn('7F800000', finite_branch)
            self.assertIn('REAL_TO_LREAL', finite_branch)
            self.assertIn('LREAL#1.0E-4 + LREAL#1.0E-6', finite_branch)
            self.assertNotIn('ABS(', nonfinite_branch)
            self.assertIn(f"= DWORD#16#{policy['infinity_bits']:08X}", nonfinite_branch)
            self.assertNotIn('INF', code)

    def test_mean_checkpoints_use_rounded_exact_sums(self):
        row = next(c for c in cases_for('CP-009') if c.id == 'T07')
        policies = [s['expected']['average'] for s in row.steps
                    if isinstance(s['expected'].get('average'), dict)]
        expected = [float(2**54), float(Fraction(2**54+1, 2)), float(Fraction(1,3)),
                    float.fromhex('0x1.fffffffffffffp+1023'), float.fromhex('0x1.fffffffffffffp+1023')]
        self.assertEqual([float(p['value']) for p in policies], expected)
        self.assertEqual(expected[1], float(2**53))
        for index, policy in enumerate(policies, 1):
            self.assertTrue(math.isfinite(float(policy['value'])))
            rendered = numeric_assertion('candidate', policy, index)
            code = '\n'.join(rendered['statements'])
            self.assertIn('LWORD#16#7FF0000000000000', code)
            self.assertIn('THEN\n        testPassed', code)  # Opposite-sign overflow guard.
            self.assertTrue(code.endswith(f'ELSE\n    testPassed[{index}] := FALSE;\nEND_IF;'))
            self.assertNotIn('INF', code)

    def test_dataset_coverage(self):
        total = 0
        for collection in ["course_public", "library_primitives", "process_control"]:
            for task in read_json(ROOT / "datasets" / collection / "tasks.json"):
                cases = cases_for(task["id"])
                self.assertEqual(
                    [c.id for c in cases],
                    [t["id"] for t in task["formal_specification"]["test_cases"]],
                )
                program = build_program("FB_Probe", cases)
                for case in cases:
                    self.assertTrue(
                        any(c["case_id"] == case.id for c in program["checks"]), task["id"]
                    )
                self.assertNotIn("$", program["implementation"])
                self.assertNotIn("@", program["declaration"])
                total += len(cases)
        self.assertEqual(total, 500)

    def test_additional_cases_are_distinct_and_have_observations(self):
        for task_id, rows in ADDITIONAL.items():
            self.assertEqual([r['id'] for r in rows], [f'T{i:02}' for i in range(4,11)])
            traces = [json.dumps(r['steps'], sort_keys=True) for r in rows]
            self.assertEqual(len(set(traces)), 7, task_id)
            for row in rows:
                self.assertTrue(any(s['expected'] or s['checks'] for s in row['steps']), (task_id,row['id']))
                self.assertTrue(all(s['repeat']>0 for s in row['steps']))

    def test_fifo_additional_cases_obey_request_exclusion(self):
        for row in ADDITIONAL['CP-018']:
            inputs = dict(enqueue=False, dequeue=False)
            for step in row['steps']:
                inputs.update(step['inputs'])
                self.assertFalse(inputs['enqueue'] and inputs['dequeue'], row['id'])

    def test_trace_expectations_against_contract_recurrences(self):
        """Check authored checkpoints using integer-time predicate recurrences.

        These are offline oracle checks, not native controller executions.
        """
        for key in ('PC-002','PC-006','PC-009','PC-010','PC-015','CP-006','CP-010','CP-011'):
            for case in cases_for(key):
                inputs, state = {}, {}
                for step in case.steps:
                    inputs.update(step['inputs'])
                    for _ in range(step['repeat']):
                        actual = trace_contract(key, inputs, state)
                    for name, expected in step['expected'].items():
                        self.assertEqual(actual[name], expected, (key,case.id,name,inputs,state))

    def test_distinct_state_and_scan_intervals(self):
        cases = [
            Case("T01").step({"Input": True}, {"Output": True}, repeat=3),
            Case("T02").step({"Input": False}, {"Output": False}),
        ]
        program = build_program("FB_Probe", cases)
        self.assertIn("subject1 : FB_Probe;", program["declaration"])
        self.assertIn("subject2 : FB_Probe;", program["declaration"])
        self.assertEqual(program["max_tick"], 3)
        self.assertEqual([c["tick"] for c in program["checks"]], [3, 1])
        self.assertIn("testExecuted[1] := TRUE;", program["implementation"])
        self.assertIn("testExecuted[2] := TRUE;", program["implementation"])

    def test_empty_assertions_rejected(self):
        with self.assertRaises(ValueError):
            build_program("FB_Probe", [Case("T01").step({"Input": True})])

    def test_numeric_tolerance(self):
        program = build_program("FB_Probe", [Case("T01").step(expected={"Value": 0.03})])
        self.assertEqual(program["checks"][0]["tolerance"], 1e-6)
        self.assertIn("<= 1.0E-6", program["implementation"])


def trace_contract(key, inputs, state):
    """Independent arithmetic for timing and acknowledgment histories."""
    x = lambda name: inputs.get(name, 0)
    old = dict(state)
    p = lambda name, default=0: old.get(name, default)
    if key == 'PC-002':
        requested=bool(not x('Reset') and x('Available') and
                       (bool(p('Requested')) != bool(x('Button') and not p('Button'))))
        state.update(Requested=requested,Button=x('Button'))
    elif key == 'CP-011':
        mode_changed='Mode' in old and x('Mode')!=p('Mode')
        q=p('q')
        if mode_changed or not x('Mode'): q=0
        elif q==0 and x('SensorA') and x('ButtonA') and not p('ButtonA'):q=1
        elif q==1 and x('SensorB'):q=2
        elif q==2 and x('ButtonB') and not p('ButtonB'):q=3
        elif q==3 and x('SensorC'):q=4
        elif q==4 and x('ButtonC') and not p('ButtonC'):q=5
        elif q==5 and not x('SensorC'):q=0
        forward=not mode_changed and (q in (1,3) if x('Mode') else x('ForwardButton') and not x('ReverseButton'))
        reverse=not mode_changed and not x('Mode') and x('ReverseButton') and not x('ForwardButton')
        state.update(q=q,Mode=x('Mode'),ButtonA=x('ButtonA'),ButtonB=x('ButtonB'),ButtonC=x('ButtonC'),
                     MotorForward=bool(forward),MotorReverse=bool(reverse),CompletionLight=q==5)
    elif key == 'PC-006':
        left_age = 0 if p('RunLeft') else min(10,p('left_age',10)+1)
        right_age = 0 if p('RunRight') else min(10,p('right_age',10)+1)
        state.update(left_age=left_age,right_age=right_age,Conflict=bool(x('Left') and x('Right')),
                     RunLeft=bool(x('Permit') and x('Left') and not x('Right') and right_age>=10),
                     RunRight=bool(x('Permit') and x('Right') and not x('Left') and left_age>=10))
    elif key == 'PC-009':
        acknowledge=x('Acknowledge') and not p('Acknowledge')
        if x('Leak'): state.update(Valve=False,Alarm=True,Cause=1,b=0,t=0)
        elif p('Alarm'):
            clear=acknowledge and not x('LowLevel')
            state.update(Valve=False,Alarm=not clear,Cause=0 if clear else p('Cause'),b=0,t=0)
        elif not x('LowLevel'): state.update(Valve=False,Alarm=False,Cause=0,b=0,t=0)
        elif not p('Valve'):
            b=min(20,p('b')+1)
            state.update(b=b,t=0,Valve=b==20,Alarm=False,Cause=0)
        else:
            t=p('t')+1
            state.update(t=t,Valve=t<3000,Alarm=t>=3000,Cause=2 if t>=3000 else 0)
        state['Acknowledge']=x('Acknowledge')
    elif key == 'PC-010':
        elapsed=min(200 if p('Pump') else 100,p('elapsed',100)+1)
        request=x('Demand') or x('Manual')
        pump=bool(x('Permit') and ((request or elapsed<200) if p('Pump') else (request and elapsed>=100)))
        state.update(Pump=pump,Starts=min(65535,p('Starts')+int(pump and not p('Pump'))),
                     elapsed=0 if pump!=bool(p('Pump')) else elapsed)
    elif key == 'PC-015':
        a=x('Activate') and not p('Activate'); d=x('Deactivate') and not p('Deactivate')
        q=p('State'); t=p('t')
        if x('Reset'): q,t=0,0
        elif q in (0,1,2) and d:q,t=3,0
        elif q==0 and a:q,t=(1 if x('Healthy') and not x('ActiveFeedback') else 4),0
        elif q==1:
            if not x('Healthy'):q=4
            elif x('ActiveFeedback'):q=2
            else:t+=1;q=4 if t>=100 else 1
        elif q==2:q=2 if x('Healthy') and x('ActiveFeedback') else 4
        elif q==3:
            if not x('ActiveFeedback'):q=0
            else:t+=1;q=4 if t>=100 else 3
        state.update(State=q,t=t,Command=q in (1,2),Fault=q==4,Activate=x('Activate'),Deactivate=x('Deactivate'))
    elif key == 'CP-006':
        b=min(500,p('b')+1) if x('DO_LOW') and x('AERATION_E_STOP_NC') else 0
        state.update(b=b,BLOWER_RUN=b==500,AERATION_BLOWER_CYCLE_COUNT=min(65535,
                     p('AERATION_BLOWER_CYCLE_COUNT')+int(b==500 and not p('BLOWER_RUN'))))
    else:
        trip=not p('OverheatProtection') and p('HeaterOutput') and p('r')>=500
        protect=bool(trip or (p('OverheatProtection') and p('c')<300))
        c=p('c')+1 if p('OverheatProtection') and p('c')<300 else 1 if trip else 0
        sensor=x('TemperatureSensorInput'); target=x('SetTemperature')
        heater=False if protect or not 0<=sensor<=100 else True if sensor<target else False if sensor>target else bool(p('HeaterOutput'))
        r=p('r')+1 if heater and p('HeaterOutput') else 1 if heater else 0
        state.update(HeaterOutput=heater,HeaterStatus=heater,OverheatProtection=protect,r=r,c=c,
                     CurrentTemperature=sensor,SetTempDisplay=target)
    return state


if __name__ == "__main__":
    unittest.main()
