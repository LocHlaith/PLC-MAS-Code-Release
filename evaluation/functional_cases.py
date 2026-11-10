"""Executable translations of the dataset's ten acceptance cases per task.

Expected values come from task contracts, not candidate implementations.
Each Case owns a fresh instance; step inputs persist between invocations.
"""

from functional import Case
from pathlib import Path
import runpy

_additional = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                               'datasets/curation/additional_cases.py'))
ADDITIONAL = _additional['with_numeric_errata'](_additional['CASES'])


def array(name, values, start=0):
    return {f"{name}[{i}]": value for i, value in enumerate(values, start)}


def edge(case, name, inputs=None, expected=None, **kwargs):
    case.step({name: False})
    case.step(dict(inputs or {}, **{name: True}), expected, **kwargs)
    return case


def cases_for(task_id, solution=None, *, include_errata=True):
    cases = base_cases(task_id, solution)
    for row in (ADDITIONAL if include_errata else _additional['CASES'])[task_id]:
        case = Case(row['id'], row['declarations'], row['bindings'])
        for step in row['steps']:
            case.step(**step)
        cases.append(case)
    return cases


def base_cases(task_id, solution=None):
    a, b, c = [Case("T%02d" % i) for i in (1, 2, 3)]
    if task_id == "LP-001":
        a.step(
            dict(Actual="16#FFFFFFFF", Expected=0, Mask="16#FFFFFFFF"),
            dict(Match=False, MismatchCount=32),
        ).step(dict(Mask=0), dict(Match=True, MismatchCount=0))
        b.step(
            dict(Actual="16#A5", Expected="16#A0", Mask="16#F0"), dict(Match=True, MismatchCount=0)
        )
        c.step(
            dict(Actual="16#A5", Expected="16#A0", Mask="16#FF"), dict(Match=False, MismatchCount=2)
        )
    elif task_id == "LP-002":
        a.step(dict(Width=1, Gray=1), dict(Position=1, Error=False)).step(
            dict(Width=0), dict(Position=0, Error=True)
        ).step(dict(Width=16, Gray="16#8000"), dict(Position=65535, Error=False))
        b.step(dict(Width=4, Gray=6), dict(Position=4, Error=False))
        c.step(dict(Width=3, Gray=8), dict(Position=0, Error=True))
    elif task_id == "LP-003":
        for value, result in [(-2, 0), (0, 0), (2, 0), (3, 1)]:
            a.step(dict(Band=2, Command=value), dict(Correction=result, Error=False))
        b.step(dict(Band=2, Command=-7), dict(Correction=-5, Error=False))
        c.step(dict(Band=2, Command=2), dict(Correction=0, Error=False)).step(
            dict(Band=-1), dict(Correction=0, Error=True)
        )
    elif task_id == "LP-004":
        a.step(dict(Temperature=31, OnLimit=30, OffLimit=25), dict(Demand=True, Error=False)).step(
            dict(Reset=True), dict(Demand=False)
        ).step(dict(Reset=False), dict(Demand=True))
        for value, result in [(30, False), (31, True), (30, True), (25, True), (24, False)]:
            b.step(
                dict(Temperature=value, OnLimit=30, OffLimit=25), dict(Demand=result, Error=False)
            )
        c.step(dict(Temperature=31, OnLimit=30, OffLimit=25), dict(Demand=True)).step(
            dict(OnLimit=25), dict(Demand=False, Error=True)
        )
    elif task_id == "LP-005":
        a.step(dict(Reset=True, Sample=True), dict(Valid=False, Minimum=0, Maximum=0)).step(
            dict(Reset=False), dict(Valid=False, Minimum=0, Maximum=0)
        )
        edge(a, "Sample", dict(Value=-7), dict(Valid=True, Minimum=-7, Maximum=-7))
        for value, lo, hi in [(-3, -3, -3), (-5, -5, -3), (2, -5, 2)]:
            edge(b, "Sample", dict(Value=value), dict(Minimum=lo, Maximum=hi, Valid=True))
        c.step(dict(Sample=True, Value=4), dict(Valid=True)).step(
            dict(Reset=True), dict(Valid=False, Minimum=0, Maximum=0)
        ).step(dict(Reset=False), dict(Valid=False, Minimum=0, Maximum=0))
    elif task_id == "LP-006":
        for value in [-2, -2, 8]:
            edge(a, "Sample", dict(Value=value))
        a.step(dict(Value=100), dict(Median=-2, Count=3)).step(
            dict(Reset=True), dict(Median=0, Count=0)
        )
        for case in [b, c]:
            for value, median, count in [(1, 1, 1), (9, 5, 2), (2, 2, 3), (3, 2.5, 4), (100, 3, 5)]:
                edge(case, "Sample", dict(Value=value), dict(Median=median, Count=count))
        edge(c, "Sample", dict(Value=4), dict(Median=4, Count=5))
    elif task_id == "LP-007":
        for case in [a, b, c]:
            case.step(
                dict(Target=10, UpPerSecond=100, DownPerSecond=100, Enable=True),
                dict(OutputValue=1, Error=False),
            ).step(expected=dict(OutputValue=10), repeat=9)
        a.step(dict(Enable=False, Target=100), dict(OutputValue=10)).step(
            dict(Enable=True, UpPerSecond=0), dict(OutputValue=10, Error=True)
        ).step(dict(Reset=True), dict(OutputValue=0, Error=True))
        c.step(dict(Target=9.5), dict(OutputValue=9.5))
    elif task_id == "LP-008":
        a.step(dict(Length=1, **array("Data", [0])), dict(Checksum="16#E1F0", Error=False)).step(
            array("Data", [255] * 31, 1), dict(Checksum="16#E1F0", Error=False)
        ).step(dict(Length=0), dict(Checksum="16#FFFF", Error=False))
        b.step(
            dict(Length=9, **array("Data", list(b"123456789"))),
            dict(Checksum="16#29B1", Error=False, **array("Data", list(b"123456789"))),
        )
        c.step(dict(Length=0), dict(Checksum="16#FFFF", Error=False)).step(
            dict(Length=33), dict(Checksum=0, Error=True)
        )
    elif task_id == "LP-009":
        for flow, volume, error in [(2, 0, False), (-1, 0, True), (4, 0, False), (4, 0.04, False)]:
            a.step(dict(Enable=True, Flow=flow), dict(Volume=volume, Error=error))
        b.step(dict(Enable=True, Flow=2), dict(Volume=0)).step(
            dict(Flow=4), dict(Volume=0.03, Error=False)
        )
        c.step(dict(Enable=False)).step(dict(Enable=True, Flow=100), dict(Volume=0)).step(
            expected=dict(Volume=1, Error=False)
        )
    elif task_id == "LP-010":
        a.step(
            dict(
                Start=True,
                Pause=True,
                **array("Points", [1, 2, 3, 4]),
                **array("DurationTicks", [1, 1, 1], 1),
            ),
            dict(Value=1, Busy=True, Done=False, Error=False),
        ).step(expected=dict(Value=1), repeat=2)
        for value in [2, 3, 4]:
            a.step(dict(Pause=False), dict(Value=value, Busy=value != 4, Done=value == 4))
        for case in [b, c]:
            case.step(
                dict(
                    Start=True,
                    **array("Points", [0, 10, 0, 20]),
                    **array("DurationTicks", [2, 1, 2], 1),
                ),
                dict(Value=0, Busy=True),
            )
            case.step(dict(Start=False), dict(Value=5))
        for value in [10, 0, 10, 20]:
            b.step(expected=dict(Value=value, Busy=value != 20, Done=value == 20))
        c.step(dict(Pause=True, **array("Points", [99] * 4)), dict(Value=5)).step(
            dict(Pause=False), dict(Value=10)
        ).step(expected=dict(Value=0)).step(expected=dict(Value=10)).step(
            expected=dict(Value=20, Done=True, Busy=False)
        )
    elif task_id == "LP-011":
        for case, values, first, second in [
            (a, [128, 0, 0, 1], "16#80000001", "16#01000080"),
            (b, [18, 52, 86, 120], "16#12345678", "16#78563412"),
            (c, [255] * 4, "16#FFFFFFFF", "16#FFFFFFFF"),
        ]:
            case.step(
                dict(LittleEndian=False, **array("Bytes", values)),
                dict(Value=first, **array("Bytes", values)),
            ).step(dict(LittleEndian=True), dict(Value=second, **array("Bytes", values)))
    elif task_id == "LP-012":
        for text, error in [
            ("-0", False),
            ("+", True),
            ("9999999999999999", True),
            ("-32769", True),
        ]:
            a.step(dict(Text=repr(text)), dict(Value=0, Error=error))
        b.step(dict(Text="'-32768'"), dict(Value=-32768, Error=False)).step(
            dict(Text="'32768'"), dict(Value=0, Error=True)
        )
        c.step(dict(Text="'+00012'"), dict(Value=12, Error=False)).step(
            dict(Text="'12 '"), dict(Value=0, Error=True)
        )
    elif task_id == "LP-013":
        zero = dict(Outside=0, **array("Bins", [0] * 4))
        a.step(
            dict(Count=1, **array("Values", [40])),
            dict(Error=False, Outside=0, **array("Bins", [0, 0, 0, 1])),
        ).step(dict(Count=0), dict(Error=False, **zero)).step(
            dict(Count=17), dict(Error=True, **zero)
        )
        values = [-1, 0, 9, 10, 20, 30, 40, 41]
        b.step(
            dict(Count=8, **array("Values", values)),
            dict(Outside=2, Error=False, **array("Bins", [2, 1, 1, 2]), **array("Values", values)),
        )
        c.step(dict(Count=17), dict(Error=True, **zero))
    elif task_id == "LP-014":
        a.step(
            dict(InputValue=-1, **array("X", [0, 1, 2, 3, 3]), **array("Y", [0, 1, 2, 3, 4])),
            dict(Value=0, Clamped=False, Error=True),
        ).step({"X[4]": 4, "InputValue": 4}, dict(Value=4, Clamped=False, Error=False))
        b.step(
            dict(
                InputValue=15, **array("X", [0, 10, 20, 30, 40]), **array("Y", [0, 100, 50, 75, 80])
            ),
            dict(Value=75, Error=False, Clamped=False),
        )
        c.step(
            dict(
                InputValue=-1, **array("X", [0, 10, 20, 30, 40]), **array("Y", [0, 100, 50, 75, 80])
            ),
            dict(Value=0, Clamped=True, Error=False),
        ).step({"X[4]": 30}, dict(Value=0, Clamped=False, Error=True))
    elif task_id == "LP-015":
        for packed, value, error in [
            ("16#A000", 0, True),
            ("16#0000", 0, False),
            ("16#0009", 9, False),
        ]:
            a.step(dict(Packed=packed), dict(BatchNumber=value, Error=error))
        b.step(dict(Packed="16#2048"), dict(BatchNumber=2048, Error=False)).step(
            dict(Packed="16#9999"), dict(BatchNumber=9999, Error=False)
        )
        c.step(dict(Packed="16#0A12"), dict(BatchNumber=0, Error=True))
    else:
        return process_cases(task_id, solution)
    return [a, b, c]


def process_cases(task_id, solution):
    a, b, c = [Case("T%02d" % i) for i in (1, 2, 3)]
    if task_id == "PC-001":
        a.step(
            dict(Request=True, **array("ContactOK", [True] * 3, 1)),
            dict(RunCommand=True, FirstOpen=0),
        ).step({"ContactOK[1]": False}, dict(RunCommand=False, FirstOpen=1)).step(
            {"ContactOK[1]": True}, dict(RunCommand=True, FirstOpen=0)
        )
        b.step(
            dict(Request=True, **array("ContactOK", [True, False, False], 1)),
            dict(
                FirstOpen=2,
                Permit=False,
                RunCommand=False,
                **array("ActiveStop", [False, True, True], 1),
            ),
        )
        c.step(
            dict(Request=True, **array("ContactOK", [True] * 3, 1)),
            dict(Permit=True, RunCommand=True, **array("ActiveStop", [False] * 3, 1)),
        )
    elif task_id == "PC-002":
        a.step(dict(Button=True, Available=False), dict(Requested=False)).step(
            dict(Available=True), dict(Requested=False)
        ).step(dict(Button=False), dict(Requested=False)).step(
            dict(Button=True), dict(Requested=True)
        )
        for button, result in [
            (False, False),
            (True, True),
            (True, True),
            (False, True),
            (True, False),
        ]:
            b.step(dict(Button=button, Available=True), dict(Requested=result))
        c.step(dict(Available=True, Button=True), dict(Requested=True)).step(
            dict(Available=False), dict(Requested=False)
        ).step(dict(Available=True), dict(Requested=False))
    elif task_id == "PC-003":

        def pattern(n):
            return dict(Pattern=n, Green=n in (1, 4), Red=n in (2, 4), Yellow=n in (3, 4))

        for n in range(1, 5):
            edge(a, "Advance", expected=pattern(n))
        a.step(dict(Advance=False)).step(dict(Reset=True, Advance=True), pattern(0)).step(
            dict(Reset=False), pattern(0)
        )
        for n in [1, 2, 3, 4, 0]:
            edge(b, "Advance", expected=pattern(n))
        c.step(dict(Advance=True), pattern(1)).step(expected=pattern(1), repeat=3)
    elif task_id == "PC-004":
        for latency in [1, 60000, 60001]:
            edge(a, "Sample", dict(NodeOK=True, LatencyMs=latency))
        a.step(
            dict(Sample=False),
            dict(MinLatencyMs=1, MaxLatencyMs=60000, HaveValid=True, ErrorCount=1),
        ).step(
            dict(Reset=True), dict(MinLatencyMs=0, MaxLatencyMs=0, HaveValid=False, ErrorCount=0)
        )
        for latency in [8, 3, 0]:
            edge(b, "Sample", dict(NodeOK=True, LatencyMs=latency))
        b.step(expected=dict(MinLatencyMs=3, MaxLatencyMs=8, ErrorCount=1, HaveValid=True))
        c.step(dict(Sample=True, NodeOK=False), dict(ErrorCount=1)).step(
            expected=dict(ErrorCount=1, HaveValid=False), repeat=3
        )
    elif task_id == "PC-005":
        edge(a, "Tick", array("Signals", [True] * 5, 1), dict(Frames=1))
        edge(
            a,
            "Tick",
            array("Signals", [False] * 5, 1),
            dict(Frames=2, **array("Data", [True] * 5 + [False] * 15, 1)),
        )
        a.step(
            dict(Reset=True, Tick=True),
            dict(Frames=0, Finished=False, **array("Data", [False] * 20, 1)),
        ).step(dict(Reset=False), dict(Frames=0))
        for n in range(1, 5):
            edge(b, "Tick", array("Signals", [True] * 5, 1), dict(Frames=n, Finished=n == 4))
        edge(
            b,
            "Tick",
            array("Signals", [False] * 5, 1),
            dict(Frames=4, Finished=True, **array("Data", [True] * 20, 1)),
        )
        c.step(
            dict(Tick=True, **array("Signals", [True, False, True, False, True], 1)),
            dict(Frames=1, **array("Data", [True, False, True, False, True] + [False] * 15, 1)),
        )
    elif task_id == "PC-006":
        for case in [a, b]:
            case.step(dict(Permit=True, Left=True), dict(RunLeft=True, RunRight=False))
        a.step(dict(Left=False, Right=True), dict(RunLeft=False, RunRight=False), repeat=5).step(
            dict(Right=False), dict(RunLeft=False, RunRight=False), repeat=10
        )
        b.step(dict(Left=False, Right=True), dict(RunLeft=False, RunRight=False)).step(
            expected=dict(RunLeft=False, RunRight=False), repeat=9
        ).step(expected=dict(RunLeft=False, RunRight=True))
        c.step(
            dict(Permit=True, Left=True, Right=True),
            dict(Conflict=True, RunLeft=False, RunRight=False),
            repeat=4,
        )
    elif task_id == "PC-007":
        for n in range(1, 10):
            edge(a, "Store", expected=dict(Count=n, Free=9 - n, SelectedSlot=10 - n, Status=0))
        edge(a, "Store", expected=dict(Count=9, Status="16#8001"))
        a.step(dict(Store=False, Retrieve=True), dict(SelectedSlot=1, Count=8, Status=0)).step(
            dict(Retrieve=False), dict(SelectedSlot=0, Status=0)
        )
        edge(b, "Store", expected=dict(SelectedSlot=9))
        edge(b, "Store", expected=dict(SelectedSlot=8))
        b.step(dict(Store=False, Retrieve=True), dict(SelectedSlot=8, Count=1))
        c.step(
            dict(Store=True, Retrieve=True),
            dict(Status="16#8003", Count=0, Free=9, **array("Occupied", [False] * 9, 1)),
        )
    elif task_id == "PC-008":
        base = dict(Start=True, Permit=True, PartPresent=True, Destination=1)

        def travel(case, destination=1):
            case.step(dict(base, Destination=destination), dict(State=1, Conveyor=True))

        travel(a)
        a.step(dict(Start=False, **{"AtStation[1]": True}), dict(State=2, Conveyor=False)).step(
            expected=dict(State=2, Fault=False), repeat=199
        ).step(
            {"Unloaded[1]": True},
            dict(State=0, Fault=False, Conveyor=False, **{"Delivered[1]": 1, "Unload[1]": False}),
        )
        a.step(dict(Reset=True)).step(
            dict(Reset=False, **base, **{"AtStation[1]": False, "Unloaded[1]": False})
        ).step(dict(Start=False, **{"AtStation[1]": True})).step(
            expected=dict(State=3, Fault=True, Conveyor=False), repeat=200
        )
        travel(b, 2)
        b.step(
            dict(Destination=1, Start=False, **{"AtStation[1]": True}), dict(State=1, Conveyor=True)
        ).step(
            {"AtStation[2]": True}, dict(State=2, **array("Unload", [False, True, False], 1))
        ).step(
            {"Unloaded[1]": True}, dict(State=2)
        ).step(
            {"Unloaded[2]": True}, dict(State=0, **array("Delivered", [0, 1, 0], 1))
        )
        travel(c)
        c.step(dict(Start=False), dict(State=1, Fault=False), repeat=499).step(
            {"AtStation[1]": True}, dict(State=2, Fault=False)
        ).step(dict(Reset=True)).step(dict(Reset=False, **base, **{"AtStation[1]": False})).step(
            dict(Start=False), dict(State=3, Fault=True), repeat=500
        )
    elif task_id == "PC-009":
        a.step(dict(LowLevel=True), dict(Valve=True, Alarm=False), repeat=20).step(
            expected=dict(Valve=False, Alarm=True, Cause=2), repeat=3000
        ).step(dict(Acknowledge=True), dict(Valve=False, Alarm=True)).step(
            dict(Acknowledge=False, LowLevel=False), dict(Alarm=True)
        ).step(
            dict(Acknowledge=True), dict(Alarm=False, Valve=False, Cause=0)
        )
        b.step(dict(LowLevel=True), dict(Valve=False), repeat=19).step(
            dict(LowLevel=False), dict(Valve=False)
        ).step(dict(LowLevel=True), dict(Valve=False), repeat=19).step(expected=dict(Valve=True))
        c.step(dict(LowLevel=True), dict(Valve=True), repeat=20).step(
            dict(Leak=True), dict(Valve=False, Alarm=True, Cause=1)
        ).step(dict(Leak=False, Acknowledge=True), dict(Valve=False, Alarm=True, Cause=1))
    elif task_id == "PC-010":
        for case in [a, c]:
            case.step(dict(Demand=True, Permit=True), dict(Pump=True, Starts=1)).step(
                dict(Permit=False), dict(Pump=False, Starts=1)
            ).step(dict(Permit=True), dict(Pump=False, Starts=1), repeat=99)
        a.step(expected=dict(Pump=True, Starts=2))
        b.step(dict(Demand=True, Permit=True), dict(Pump=True, Starts=1)).step(
            dict(Demand=False), dict(Pump=True), repeat=199
        ).step(expected=dict(Pump=False, Starts=1))
    elif task_id == "PC-011":
        for case in [a, c]:
            for ident in [7, 8, 9, 10, 11, 12]:
                edge(case, "Put", dict(PalletId=ident))
            edge(case, "Put", dict(PalletId=7), dict(Status="16#8005", Count=6))
        edge(a, "Put", dict(PalletId=0), dict(Status="16#8004", Count=6))
        edge(
            a,
            "Put",
            dict(PalletId=13),
            dict(
                Status="16#8001",
                Count=6,
                **{
                    "Slots[2,3]": 7,
                    "Slots[2,2]": 8,
                    "Slots[2,1]": 9,
                    "Slots[1,3]": 10,
                    "Slots[1,2]": 11,
                    "Slots[1,1]": 12,
                },
            ),
        )
        edge(b, "Put", dict(PalletId=7), {"Slots[2,3]": 7})
        edge(b, "Put", dict(PalletId=8), {"Slots[2,2]": 8})
        b.step(
            dict(Put=False, Take=True),
            dict(TakenId=8, Count=1, **{"Slots[2,2]": 0, "Slots[2,3]": 7}),
        )
    elif task_id == "PC-012":
        a.step(dict(Enqueue=True, JobId=7, Priority=0), dict(Count=1)).step(
            dict(JobId=8, Priority=255), dict(Count=1)
        ).step(dict(Enqueue=False, Dispatch=True), dict(DispatchedId=7, Count=0))
        for ident, priority in [(10, 2), (20, 1), (30, 1)]:
            edge(b, "Enqueue", dict(JobId=ident, Priority=priority))
        b.step(dict(Enqueue=False))
        for count, ident in [(2, 20), (1, 30), (0, 10)]:
            edge(b, "Dispatch", expected=dict(DispatchedId=ident, Count=count, Status=0))
        for ident in [1, 2, 3, 4]:
            edge(c, "Enqueue", dict(JobId=ident, Priority=1))
        c.step(dict(Enqueue=False)).step(
            dict(Enqueue=True, Dispatch=True, JobId=5),
            dict(Count=4, DispatchedId=0, Status="16#8003"),
        )
    elif task_id == "PC-013":
        requests = dict(Enable=True, **array("Request", [True] * 4, 1))

        def owner(n):
            return dict(Owner=n, **array("Grant", [i == n for i in range(1, 5)], 1))

        a.step(requests, owner(1)).step(dict(Enable=False), owner(0)).step(
            dict(Enable=True), owner(2)
        ).step(dict(Release=True), owner(0)).step(dict(Release=False), owner(3))
        b.step(requests, owner(1))
        for n in [2, 3, 4, 1]:
            b.step(dict(Release=True), owner(0)).step(dict(Release=False), owner(n))
        c.step(requests, owner(1)).step({"Request[1]": False}, owner(0)).step(expected=owner(2))
    elif task_id == "PC-014":
        a.step(dict(ModeCode=1), dict(Green=True, Red=False, Yellow=False)).step(
            expected=dict(Red=False), repeat=99
        ).step(expected=dict(Red=True)).step(
            dict(ModeCode=0), dict(Green=False, Red=False, Yellow=False)
        ).step(
            dict(ModeCode=1), dict(Green=True, Red=False, Yellow=False)
        )
        b.step(dict(ModeCode=2), dict(Red=True, Yellow=False, Green=False)).step(
            expected=dict(Yellow=False), repeat=49
        ).step(expected=dict(Yellow=True, Red=True))
        c.step(dict(Automatic=True), dict(Green=True, Red=False, Yellow=False)).step(
            expected=dict(Green=True, Red=False), repeat=99
        ).step(expected=dict(Green=False, Red=True, Yellow=False))
    elif task_id == "PC-015":
        for case in [a, b, c]:
            case.step(dict(Activate=True, Healthy=True), dict(State=1, Command=True, Fault=False))
        a.step(dict(Activate=False), dict(State=1, Fault=False), repeat=99).step(
            dict(ActiveFeedback=True), dict(State=2, Command=True, Fault=False)
        ).step(dict(Healthy=False), dict(State=4, Fault=True, Command=False))
        b.step(dict(Activate=False, ActiveFeedback=True), dict(State=2, Command=True)).step(
            dict(Deactivate=True), dict(State=3, Command=False)
        ).step(dict(Deactivate=False), dict(State=3, Command=False)).step(
            dict(ActiveFeedback=False), dict(State=0, Command=False, Fault=False)
        )
        c.step(dict(Activate=False), dict(State=1, Command=True, Fault=False), repeat=99).step(
            expected=dict(State=4, Command=False, Fault=True)
        )
    else:
        return course_cases(task_id, solution)
    return [a, b, c]


def course_cases(task_id, solution):
    a, b, c = [Case("T%02d" % i) for i in (1, 2, 3)]
    if task_id == "CP-001":
        names = [
            "Pump_Motor",
            "Filling_Valve",
            "Capping_Machine",
            "Packing_Machine",
            "Completion_Light",
        ]

        def outputs(active):
            return {name: name == active for name in names}

        buttons = [
            "bottleSensor",
            "cleaningConfirmButton",
            "fillingConfirmButton",
            "cappingConfirmButton",
            "packingConfirmButton",
            "finishedButton",
        ]
        for i, button in enumerate(buttons):
            a.step({name: name == button for name in buttons}, outputs(names[i] if i < 5 else None))
        b.step(dict(packingConfirmButton=True), outputs(None)).step(
            {name: True for name in buttons}, outputs("Pump_Motor")
        ).step(expected=outputs("Pump_Motor"))
        for i, button in enumerate(buttons[:5]):
            c.step(
                dict({name: name == button for name in buttons}, bottleSensor=True),
                outputs(names[i]),
            )
        c.step(dict(finishedButton=True), outputs(None)).step(
            dict(finishedButton=False), outputs("Pump_Motor")
        )
    elif task_id == "CP-002":

        def outputs(rise, fall):
            return dict(
                risingBits=rise,
                fallingBits=fall,
                noOfRisingBits=rise.bit_count(),
                noOfFallingBits=fall.bit_count(),
                hasChanged=bool(rise or fall),
                hasRisingEdges=bool(rise),
                hasFallingEdges=bool(fall),
            )

        for value, rise, fall in [(5, 5, 0), (5, 0, 0), (2, 2, 5)]:
            a.step(dict(value=value), outputs(rise, fall))
        b.step(dict(value="16#FFFFFFFF"), outputs(4294967295, 0)).step(
            dict(value=0), outputs(0, 4294967295)
        )
        c.step(dict(value=0), outputs(0, 0), repeat=3)
    elif task_id == "CP-003":
        base = dict(loLevel=10, hiLevel=20, hystWindow=2)
        for value, state in [(21, True), (20, True), (18, True), (17, False)]:
            a.step(
                dict(base, Value=value), dict(hiAlarm=state, loAlarm=False, error=False, status=0)
            )
        for value, state in [(9, True), (10, True), (12, True), (13, False)]:
            b.step(
                dict(base, Value=value), dict(loAlarm=state, hiAlarm=False, error=False, status=0)
            )
        c.step(dict(base, Value=21), dict(hiAlarm=True)).step(
            dict(loLevel=20), dict(hiAlarm=True, status="16#8001", error=True)
        ).step(dict(loLevel=10, hystWindow=10), dict(hiAlarm=True, status="16#8002", error=True))
    elif task_id == "CP-004":
        base = dict(
            CycleTime="T#10ms", DebounceTime="T#30ms", VISCOSITY_OK=True, PASTE_E_STOP_NC=True
        )
        a.step(base, dict(VFD_RUN=False, PUMP_RUNTIME_ACC="LTIME#0ms"), repeat=2).step(
            expected=dict(VFD_RUN=True, PUMP_RUNTIME_ACC="LTIME#10ms")
        ).step(dict(VISCOSITY_OK=False), dict(VFD_RUN=False, PUMP_RUNTIME_ACC="LTIME#10ms"))
        b.step(base, dict(VFD_RUN=False), repeat=2).step(
            dict(PASTE_E_STOP_NC=False), dict(VFD_RUN=False)
        ).step(dict(PASTE_E_STOP_NC=True), dict(VFD_RUN=False), repeat=2).step(
            expected=dict(VFD_RUN=True)
        )
        c.step(
            dict(base, CycleTime="T#1h", DebounceTime="T#1ms"),
            dict(VFD_RUN=True, PUMP_MAINT_DUE=False, PUMP_RUNTIME_ACC="LTIME#499h"),
            repeat=499,
        ).step(expected=dict(VFD_RUN=True, PUMP_MAINT_DUE=True, PUMP_RUNTIME_ACC="LTIME#500h"))
    elif task_id == "CP-005":
        base = dict(Gap_Exceeded=True, Weld_E_Stop_NC=True, DebounceTime="T#20ms")
        a.step(base, dict(Weld_Soft_Start_Active=True, Operator_Alert=False), repeat=500).step(
            expected=dict(Weld_Soft_Start_Active=False, Operator_Alert=False)
        ).step(expected=dict(Operator_Alert=True))
        b.step(dict(base, Weld_E_Stop_NC=False), dict(Operator_Alert=False), repeat=500).step(
            dict(Weld_E_Stop_NC=True), dict(Weld_Soft_Start_Active=False, Operator_Alert=False)
        ).step(expected=dict(Operator_Alert=True))
        c.step(base, dict(Operator_Alert=True), repeat=502).step(
            dict(Gap_Exceeded=False), dict(Operator_Alert=False)
        ).step(dict(Gap_Exceeded=True), dict(Operator_Alert=False)).step(
            expected=dict(Operator_Alert=True)
        )
    elif task_id == "CP-006":
        base = dict(DO_LOW=True, AERATION_E_STOP_NC=True)
        a.step(base, dict(BLOWER_RUN=False, AERATION_BLOWER_CYCLE_COUNT=0), repeat=499).step(
            expected=dict(BLOWER_RUN=True, AERATION_BLOWER_CYCLE_COUNT=1)
        ).step(expected=dict(BLOWER_RUN=True, AERATION_BLOWER_CYCLE_COUNT=1))
        b.step(base, dict(BLOWER_RUN=False), repeat=499).step(
            dict(DO_LOW=False), dict(BLOWER_RUN=False)
        ).step(dict(DO_LOW=True), dict(BLOWER_RUN=False), repeat=499).step(
            expected=dict(BLOWER_RUN=True, AERATION_BLOWER_CYCLE_COUNT=1)
        )
        c.step(base, dict(BLOWER_RUN=True, AERATION_BLOWER_CYCLE_COUNT=1), repeat=500).step(
            dict(AERATION_E_STOP_NC=False), dict(BLOWER_RUN=False, AERATION_BLOWER_CYCLE_COUNT=1)
        ).step(
            dict(AERATION_E_STOP_NC=True),
            dict(BLOWER_RUN=False, AERATION_BLOWER_CYCLE_COUNT=1),
            repeat=499,
        ).step(
            expected=dict(BLOWER_RUN=True, AERATION_BLOWER_CYCLE_COUNT=2)
        )
    elif task_id == "CP-007":
        for case in [a, b, c]:
            case.declarations = "@pumps : ARRAY[1..5] OF ST_Pump;"
            case.bindings = "pumpGroup := @pumps"

        def pumps(active):
            return [
                (f"@pumps[{i}].RunComd", "TRUE" if i in active else "FALSE") for i in range(1, 6)
            ]

        a.step(
            dict(mode=False, start=True),
            before="@pumps[2].selection := TRUE; @pumps[4].selection := TRUE;",
            checks=pumps([2, 4]),
        ).step(dict(start=False), checks=pumps([2, 4]))
        b.step(dict(mode=True, start=True), checks=pumps([1, 2, 3]))
        c.step(dict(mode=True, start=True), checks=pumps([1, 2, 3])).step(
            dict(stop=True), checks=pumps([])
        ).step(dict(stop=False), checks=pumps([])).step(dict(start=False), checks=pumps([])).step(
            dict(start=True), checks=pumps([1, 2, 3]))
    elif task_id == "CP-008":
        for case in [a, b, c]:
            case.declarations = (
                "@raw : ARRAY[5..6] OF INT; @channels : ARRAY[-2..-1] OF ST_AnalogChannel;"
            )
            case.bindings = "analogValues := @raw, channels := @channels"
        setup = "@channels[-2].enable := TRUE; @channels[-1].enable := TRUE; @channels[-2].loLIM := 10; @channels[-1].loLIM := 10; @channels[-2].hiLIM := 20; @channels[-1].hiLIM := 20;"
        a.step(
            dict(count=2),
            before=setup + "@raw[5] := 0; @raw[6] := 27648;",
            checks=[
                ("@channels[-2].outputValue", "10"),
                ("@channels[-1].outputValue", "20"),
                ("@channels[-2].retVal", "0"),
                ("@channels[-1].retVal", "0"),
                ("@raw[5]", "0"),
                ("@raw[6]", "27648"),
                ("@channels[-2].loLIM", "10"),
                ("@channels[-1].hiLIM", "20"),
            ],
        )
        b.step(
            dict(count=1),
            before="@channels[-2].enable := TRUE; @channels[-2].measuringMode := 3; @channels[-2].outputValue := 7;",
            checks=[("@channels[-2].retVal", "16#8001"), ("@channels[-2].outputValue", "7")],
        )
        c.step(
            dict(count=0),
            before=setup + "@channels[-2].outputValue := 7; @channels[-1].outputValue := 8;",
            checks=[("@channels[-2].outputValue", "7"), ("@channels[-1].outputValue", "8")],
        ).step(
            dict(count=1),
            before="@raw[5] := 1234; @channels[-2].measuringMode := 1;",
            checks=[
                ("ABS(@channels[-2].outputValue - REAL#123.4) < REAL#0.0001", "TRUE"),
                ("@channels[-2].retVal", "0"),
            ],
        ).step(
            before="@channels[-2].measuringMode := 2;",
            checks=[
                ("ABS(@channels[-2].outputValue - REAL#12.34) < REAL#0.0001", "TRUE"),
                ("@channels[-2].retVal", "0"),
            ],
        )
    elif task_id == "CP-009":
        for value, average, full in [(3, 3, False), (6, 4.5, False), (9, 6, True), (12, 9, True)]:
            a.step(
                dict(cyclicExecution=True, windowSize=3, value=value),
                dict(average=average, windowSizeReached=full, error=False, status=0),
            )
        b.step(
            dict(cyclicExecution=False, windowSize=3, trigger=True, value=5), dict(average=5)
        ).step(dict(value=99), dict(average=5)).step(dict(reset=True), dict(average=0)).step(
            dict(reset=False), dict(average=0)
        )
        c.step(
            dict(cyclicExecution=True, windowSize=101, value=8),
            dict(error=True, status="16#8200", average=0),
        ).step(dict(windowSize=2), dict(error=False, status=0, average=8, windowSizeReached=False))
    elif task_id == "CP-010":
        a.step(
            dict(TemperatureSensorInput=20, SetTemperature=30),
            dict(HeaterStatus=True, HeaterOutput=True, OverheatProtection=False),
            repeat=500,
        ).step(expected=dict(HeaterStatus=False, HeaterOutput=False, OverheatProtection=True)).step(
            expected=dict(HeaterStatus=False, HeaterOutput=False, OverheatProtection=True),
            repeat=299,
        ).step(
            expected=dict(HeaterStatus=True, HeaterOutput=True, OverheatProtection=False)
        )
        for value, on in [(20, True), (30, True), (31, False)]:
            b.step(
                dict(TemperatureSensorInput=value, SetTemperature=30),
                dict(HeaterStatus=on, HeaterOutput=on, CurrentTemperature=value, SetTempDisplay=30),
            )
        for value, on in [(-1, False), (101, False), (20, True)]:
            c.step(
                dict(TemperatureSensorInput=value, SetTemperature=30),
                dict(HeaterStatus=on, HeaterOutput=on),
            )
    elif task_id == "CP-011":
        a.step(
            dict(Mode=True, SensorA=True, ButtonA=True),
            dict(MotorForward=True, MotorReverse=False, CompletionLight=False),
        ).step(
            dict(SensorA=False, ButtonA=False, SensorB=True, ButtonB=True), dict(MotorForward=False)
        ).step(
            expected=dict(MotorForward=False)
        ).step(dict(ButtonB=False), dict(MotorForward=False)).step(
            dict(ButtonB=True), dict(MotorForward=True)
        ).step(
            dict(SensorB=False, ButtonB=False, SensorC=True),
            dict(MotorForward=False, CompletionLight=False),
        ).step(
            dict(ButtonC=True), dict(MotorForward=False, CompletionLight=True)
        ).step(
            dict(SensorC=False), dict(MotorForward=False, CompletionLight=False)
        )
        b.step(
            dict(Mode=False, ForwardButton=True, ReverseButton=True),
            dict(MotorForward=False, MotorReverse=False),
        ).step(dict(ReverseButton=False), dict(MotorForward=True, MotorReverse=False))
        c.step(dict(Mode=True, SensorA=True, ButtonA=True), dict(MotorForward=True)).step(
            dict(Mode=False, ReverseButton=True),
            dict(MotorForward=False, MotorReverse=False, CompletionLight=False),
        ).step(expected=dict(MotorForward=False, MotorReverse=True))
    elif task_id == "CP-012":
        base = dict(CycleTime="T#100ms", THICKNESS_SIGNAL_VALID=True)
        a.step(
            dict(base, THICKNESS_FAULT=True, FaultTimestamp=7),
            dict(
                THICKNESS_ALARM=True,
                Slab_Fault_Counter=1,
                **array("Slab_Fault_History", [7, 0, 0, 0, 0]),
            ),
        ).step(dict(THICKNESS_FAULT=False), dict(THICKNESS_ALARM=True), repeat=4).step(
            expected=dict(THICKNESS_ALARM=False, Slab_Fault_Counter=1)
        )
        b.step(
            dict(base, THICKNESS_FAULT=True, FaultTimestamp=1),
            dict(THICKNESS_ALARM=True, Slab_Fault_Counter=1),
        ).step(dict(THICKNESS_SIGNAL_VALID=False), dict(THICKNESS_ALARM=False)).step(
            dict(THICKNESS_SIGNAL_VALID=True, FaultTimestamp=2),
            dict(THICKNESS_ALARM=True, Slab_Fault_Counter=2),
        )
        for n in range(1, 7):
            edge(c, "THICKNESS_FAULT", dict(base, FaultTimestamp=n))
        c.step(
            dict(THICKNESS_FAULT=False, CUTTING_RUN=True),
            dict(
                Slab_Fault_Counter=6,
                Slab_Runtime_Accumulator="LTIME#200ms",
                **array("Slab_Fault_History", [6, 5, 4, 3, 2]),
            ),
            repeat=2,
        )
    elif task_id == "CP-013":
        base = dict(OCCUPANCY_DETECTED=True, HVAC_MODE_SELECTOR=0)
        a.step(base, dict(SUPPLY_FAN_RUN=False, TEMP_SETPOINT_ADJUST=0), repeat=2999).step(
            expected=dict(SUPPLY_FAN_RUN=True)
        ).step(dict(HVAC_MODE_SELECTOR=3), dict(SUPPLY_FAN_RUN=False, TEMP_SETPOINT_ADJUST=4))
        for mode, saving, adjust in [
            (0, False, 2),
            (0, True, 3),
            (1, False, 1),
            (2, False, 4),
            (3, False, 4),
        ]:
            b.step(
                dict(OCCUPANCY_DETECTED=False, HVAC_MODE_SELECTOR=mode, ENERGY_SAVING_MODE=saving),
                dict(SUPPLY_FAN_RUN=False, TEMP_SETPOINT_ADJUST=adjust),
            )
        c.step(base, dict(SUPPLY_FAN_RUN=False), repeat=2999).step(
            dict(OCCUPANCY_DETECTED=False), dict(SUPPLY_FAN_RUN=False)
        ).step(dict(OCCUPANCY_DETECTED=True), dict(SUPPLY_FAN_RUN=False), repeat=2999).step(
            expected=dict(SUPPLY_FAN_RUN=True)
        )
    elif task_id == "CP-014":
        a.step(dict(ipText="'192.168.1.2'"), dict(ipValue="16#C0A80102")).step(
            dict(ipText="'001.002.003.004'"), dict(ipValue="16#01020304")
        )
        for text in ["256.1.1.1", "1..2.3", "1.2.3.4 "]:
            b.step(dict(ipText=repr(text)), dict(ipValue=0))
        b.step(dict(ipText="'0000.0.0.1'"), dict(ipValue=0))
        b.step(dict(ipText=repr("0" * 247 + "1.0.0.1")), dict(ipValue=0))
        c.step(dict(ipText="'0.0.0.0'"), dict(ipValue=0)).step(
            dict(ipText="'255.255.255.255'"), dict(ipValue="16#FFFFFFFF")
        )
    else:
        return course_advanced(task_id, solution)
    return [a, b, c]


def course_advanced(task_id, solution):
    a, b, c = [Case("T%02d" % i) for i in (1, 2, 3)]
    if task_id == "CP-015":
        names = ["valveARun", "valveBRun", "valveCRun", "valveDRun", "mixMotorRun"]

        def output(active):
            return {name: name == active for name in names}

        a.step(dict(estop=True, opeMode=True, autoStart=True), output("valveARun")).step(
            dict(autoStart=False, levelSensor=50), output("valveBRun")
        ).step(dict(levelSensor=80), output("mixMotorRun")).step(
            dict(mixMotorComplete=True), output("valveDRun")
        ).step(
            dict(levelSensor=0), output("valveDRun")
        ).step(dict(autoStart=True, mixMotorComplete=False), output("valveARun"))
        b.step(
            dict(estop=True, opeMode=True, autoStart=True, processMode=True), output("valveARun")
        ).step(dict(autoStart=False, processMode=False, levelSensor=50), output("valveBRun")).step(
            dict(levelSensor=80), output("valveCRun")
        ).step(
            dict(levelSensor=100), output("mixMotorRun")
        )
        c.step(dict(estop=True, opeMode=True, autoStart=True), output("valveARun")).step(
            dict(estop=False), output(None)
        ).step(dict(estop=True), output(None))
    elif task_id == "CP-016":

        def motion(direction):
            return dict(conveyorLeft=direction == "left", conveyorRight=direction == "right")

        a.step(
            dict(
                processLength=3,
                sensor1=True,
                station1Start=True,
                **array("processSequence", [3, 2, 5], 1),
            ),
            motion("right"),
        ).step(dict(sensor1=False, sensor3=True, station1Start=False), motion(None)).step(
            dict(station3Complete=True), motion("left")
        ).step(
            dict(sensor3=False, station3Complete=False, sensor2=True), motion(None)
        ).step(
            dict(station2Complete=True), motion("right")
        ).step(
            dict(sensor2=False, station2Complete=False, sensor5=True), motion(None)
        )
        b.step(
            dict(
                processLength=3,
                sensor1=True,
                station1Start=True,
                **array("processSequence", [2, 2, 5], 1),
            ),
            motion("right"),
        ).step(dict(sensor1=False, sensor2=True, station1Start=False), motion(None)).step(
            dict(station2Complete=True), motion(None)
        ).step(
            expected=motion(None)
        ).step(
            dict(station2Complete=False), motion(None)
        ).step(
            dict(station2Complete=True), motion("right")
        )
        c.step(
            dict(
                processLength=2,
                sensor1=True,
                station1Start=True,
                **array("processSequence", [4, 5], 1),
            ),
            motion("right"),
        ).step(
            dict(
                sensor1=False,
                station1Start=False,
                sensor2=True,
                **array("processSequence", [2, 5], 1),
            ),
            motion("right"),
        )
    elif task_id == "CP-017":
        for case in [a, b, c]:
            case.declarations = "@recipes : ARRAY[1..10] OF ST_Recipe;"
            case.bindings = "recipe := @recipes"
        fields = ["recipeID", "ingredientType", "ingredientRatio", "productionTemperature"]
        recipe = {f"recipeIn.{name}": value for name, value in zip(fields, [7, 2, 0.25, 500])}
        a.step(
            dict(addRecipe=True, **recipe),
            dict(recipeAdded=True, error=False, status=0),
            checks=[
                (f"@recipes[1].{name}", str(value))
                for name, value in zip(fields, [7, 2, 0.25, 500])
            ],
        ).step(dict(addRecipe=False), dict(recipeAdded=False)).step(
            dict(queryRecipe=True),
            dict(
                error=False,
                status=0,
                **{
                    f"recipeQueryResult.{name}": value
                    for name, value in zip(fields, [7, 2, 0.25, 500])
                },
            ),
        )
        b.step(dict(addRecipe=True, **recipe)).step(dict(addRecipe=False)).step(
            dict(addRecipe=True), dict(error=True, status="16#8002")
        ).step(dict(addRecipe=False))
        for request, status in [
            ("queryRecipe", "16#8001"),
            ("deleteRecipe", "16#8004"),
            ("modifyRecipe", "16#8005"),
        ]:
            b.step(
                dict(addRecipe=False, deleteRecipe=False, modifyRecipe=False, queryRecipe=False)
            ).step(
                {request: True, "recipeIn.recipeID": 8},
                dict(error=True, status=status),
                checks=[("@recipes[1].recipeID", "7"), ("@recipes[2].recipeID", "0")],
            )
        for n in range(1, 11):
            edge(
                c,
                "addRecipe",
                {
                    "recipeIn.recipeID": n,
                    "recipeIn.ingredientType": 2,
                    "recipeIn.ingredientRatio": 0.25,
                    "recipeIn.productionTemperature": 500,
                },
                dict(recipeAdded=True, status=0),
            )
        edge(
            c,
            "addRecipe",
            {"recipeIn.recipeID": 11},
            dict(recipeAdded=False, status="16#8003", error=True),
        )
        c.step(dict(addRecipe=False)).step(
            {"queryRecipe": True, "deleteRecipe": True, "recipeIn.recipeID": 7},
            dict(recipeDeleted=False, error=False, status=0, **{"recipeQueryResult.recipeID": 7}),
            checks=[("@recipes[7].recipeID", "7")],
        )
    elif task_id == "CP-018":
        for case, scalar, bounds in [(a, "INT", "0..1"), (b, "BOOL", "0..0"), (c, "INT", "5..6")]:
            case.declarations = f"@value : {scalar}; @storage : ARRAY[{bounds}] OF {scalar}; @item : VARIANT; @buffer : VARIANT;"
            case.bindings = "item := @item, buffer := @buffer"
            case.step(
                before="@item.pValue := ADR(@value); @item.diSize := SIZEOF(@value); @buffer.pValue := ADR(@storage); @buffer.diSize := SIZEOF(@storage);"
            )
        for value, count, status in [(7, 1, "0"), (9, 2, "0"), (11, 2, "16#8002")]:
            edge(
                a,
                "enqueue",
                expected=dict(elementCount=count, status=status),
                before=f"@value := {value};",
                checks=[("@value", str(value))],
            )
        a.step(dict(enqueue=False))
        for value, count in [(7, 1), (9, 0)]:
            edge(
                a,
                "dequeue",
                expected=dict(elementCount=count, status=0),
                checks=[("@value", str(value))],
            )
        b.step(
            dict(reset=True, enqueue=True),
            before="@value := FALSE; @storage[0] := TRUE;",
            expected=dict(elementCount=0, status=0),
            checks=[("@value", "FALSE")],
        ).step(dict(reset=False), dict(elementCount=0, status=0), checks=[("@value", "FALSE")])
        edge(
            b, "enqueue", expected=dict(elementCount=1, status=0), checks=[("@storage[0]", "FALSE")]
        )
        for value, count in [(1, 1), (2, 2)]:
            edge(c, "enqueue", expected=dict(elementCount=count), before=f"@value := {value};")
        c.step(
            dict(enqueue=False, dequeue=True),
            dict(elementCount=1, status=0),
            checks=[("@value", "1")],
        ).step(
            dict(dequeue=False, enqueue=True), dict(elementCount=2, status=0), before="@value := 3;"
        ).step(
            dict(enqueue=False)
        )
        for value, count in [(2, 1), (3, 0)]:
            edge(
                c,
                "dequeue",
                expected=dict(elementCount=count, status=0),
                checks=[("@value", str(value))],
            )
        edge(
            c,
            "dequeue",
            expected=dict(elementCount=0, status="16#8001"),
            before="@value := 99;",
            checks=[("@value", "99")],
        )
    elif task_id == "CP-019":
        names = ["MoveDown", "ActivateGrip", "MoveUp", "MoveRight", "ActivateRelease", "MoveLeft"]

        def output(active):
            return {name: name == active for name in names}

        a.step(
            dict(
                SingleStepMode=True,
                EmergencyStop=True,
                UpLimitSwitch=True,
                LeftLimitSwitch=True,
                Start=True,
            ),
            output("MoveDown"),
        ).step(dict(DownLimitSwitch=True, UpLimitSwitch=False), output(None)).step(
            expected=output(None)
        ).step(
            dict(Start=False), output(None)
        ).step(
            dict(Start=True), output("ActivateGrip")
        )
        b.step(
            dict(
                SingleCycleMode=True,
                EmergencyStop=True,
                UpLimitSwitch=True,
                LeftLimitSwitch=True,
                Start=True,
            ),
            output("MoveDown"),
        )
        # Completion moves to the next action on the same scan, unless its limit
        # is already active; clear mutually exclusive position feedback.
        b.step(
            dict(Start=False, UpLimitSwitch=False, DownLimitSwitch=True), output("ActivateGrip")
        ).step(dict(GripLimitSwitch=True), output("MoveUp")).step(
            dict(DownLimitSwitch=False, UpLimitSwitch=True), output("MoveRight")
        ).step(
            dict(LeftLimitSwitch=False, RightLimitSwitch=True), output("MoveDown")
        ).step(
            dict(UpLimitSwitch=False, DownLimitSwitch=True), output("ActivateRelease")
        ).step(
            dict(GripLimitSwitch=False, ReleaseLimitSwitch=True), output("MoveUp")
        ).step(
            dict(DownLimitSwitch=False, UpLimitSwitch=True), output("MoveLeft")
        ).step(
            dict(RightLimitSwitch=False, LeftLimitSwitch=True), output(None)
        ).step(
            expected=output(None)
        )
        c.step(
            dict(ManualMode=True, EmergencyStop=True, DownButton=True, UpButton=True), output(None)
        ).step(dict(UpButton=False), output("MoveDown")).step(
            dict(EmergencyStop=False), output(None)
        )
    elif task_id == "CP-020":

        def arrive_weight(case, weight):
            case.step(
                dict(
                    Mode=True,
                    SensorFeed=True,
                    SensorWash=False,
                    SensorWeight=False,
                    SensorFiring=False,
                    SensorOutput=False,
                    washComplete=False,
                    weightComplete=False,
                    firingComplete=False,
                    weight=weight,
                ),
                dict(MotorForward=True, MotorReverse=False),
            )
            case.step(dict(SensorFeed=False, SensorWash=True), dict(MotorForward=False)).step(
                dict(washComplete=True), dict(MotorForward=True)
            ).step(dict(SensorWash=False, SensorWeight=True), dict(MotorForward=False)).step(
                dict(weightComplete=True),
                dict(MotorForward=100 <= weight <= 200, kick=not 100 <= weight <= 200),
            )

        arrive_weight(a, 150)
        a.step(
            dict(SensorWeight=False, SensorFiring=True), dict(MotorForward=False, firingTemp=525)
        ).step(dict(firingComplete=True), dict(MotorForward=True)).step(
            dict(SensorFiring=False, SensorOutput=True),
            dict(MotorForward=False, CompletionLight=True),
        ).step(
            dict(SensorOutput=False), dict(CompletionLight=False)
        )
        for weight in [100, 200, 99, 201]:
            if b.steps:
                b.step(dict(Mode=False, SensorFeed=False), dict(MotorForward=False))
                b.step(dict(Mode=True), dict(MotorForward=False))
            arrive_weight(b, weight)
            b.step(
                expected=(
                    dict(firingTemp=500 + (weight - 100) * 0.5)
                    if 100 <= weight <= 200
                    else dict(kick=True, MotorForward=False)
                )
            )
        arrive_weight(c, 99)
        c.step(expected=dict(kick=True, MotorForward=False)).step(
            dict(SensorWeight=False), dict(kick=False)
        ).step(
            dict(Mode=False, ForwardButton=True, ReverseButton=True),
            dict(MotorForward=False, MotorReverse=False),
        ).step(
            expected=dict(MotorForward=False, MotorReverse=False)
        )
    else:
        raise KeyError(task_id)
    return [a, b, c]
