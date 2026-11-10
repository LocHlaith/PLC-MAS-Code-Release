"""Guard native checkpoint equivalence, snapshot provenance and metric denominators."""

import io
import copy
import hashlib
import json
import re
import struct
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from functional import build_program
from functional_cases import cases_for
from run import ROOT, read_json, sha256, write_json
from tia.functional import keep_awake, prepare, summarize
from tia.harness import _SclLiterals, build_host
from tia.snapshot import read_result
from tia import functional_report
from tia.qualify_functional import credentials_file


def interface_stub(task):
    """Build declaration-only fixtures from questions, without saved model code."""
    ports = task['interface']
    if ports is None:
        ports = []
        for line in task['prompt'].splitlines():
            cells = [c.strip().strip('`') for c in line.strip('|').split('|')]
            if len(cells) == 4 and cells[0] in ('Input', 'Output', 'Input/Output'):
                ports.append(dict(name=cells[1], type=cells[2]))
    declaration = 'FUNCTION_BLOCK FB_Probe\nVAR\n' + '\n'.join(
        f"{p['name']} : {p['type']};" for p in ports) + '\nEND_VAR'
    duts = []
    for name, fields in {
        'ST_Pump': 'priority : INT; selection : BOOL; RunComd : BOOL;',
        'ST_AnalogChannel': 'enable : BOOL; hiLIM : REAL; loLIM : REAL; bipolar : BOOL; measuringMode : INT; retVal : WORD; outputValue : REAL;',
        'ST_Recipe': 'recipeID : INT; ingredientType : INT; ingredientRatio : REAL; productionTemperature : REAL;',
    }.items():
        if re.search(r'\b' + name + r'\b', declaration):
            duts.append(dict(name=name, declaration=f'TYPE {name} : STRUCT {fields} END_STRUCT END_TYPE'))
    return dict(entry_point='FB_Probe', duts=duts, notes='Declaration-only unit fixture.',
                pous=[dict(name='FB_Probe', kind='function_block', declaration=declaration, implementation='')])


class NativeHostTests(unittest.TestCase):
    def test_frozen_20_native_checkpoints_match_original(self):
        # Checkpoint digest before the TIA literal-encoding repair. Source
        # spelling can differ while case IDs, timing and oracle stay frozen.
        tasks = sorted([t for c in ('course_public', 'library_primitives', 'process_control')
                        for t in read_json(ROOT/'datasets'/c/'tasks.json')], key=lambda t:t['id'])
        rows = []
        for task in tasks:
            host = build_host(task['id'], interface_stub(task), include_errata=False)
            rows.append((task['id'], {k:host[k] for k in ('checks','max_tick','case_ids')}))
            self.assertEqual(host['contract_profile'], 'frozen-2.0')
            self.assertEqual(host['numeric_errata'], [])
        digest = hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        self.assertEqual(digest, 'e3a2ba5898a3ad01d4e663ddc1c3c88ecef67242637c0b25fbd340bcb0a4fc39')

    def test_scientific_notation_is_valid_scl_without_touching_quoted_or_based_data(self):
        renderer = _SclLiterals()
        self.assertEqual(renderer.code('1e-05 + -2E+6 + LREAL#1e308'),
                         '1.0E-05 + -2.0E+6 + LREAL#1.0E308')
        protected = '\'1e-05\' + "tag1e-05" + DWORD#16#1E05; // 2e-05\n(* 3e-05 *)'
        self.assertEqual(renderer.code(protected), protected)

    def test_deadband_host_preserves_tiny_exact_expected_values(self):
        task = next(t for t in read_json(ROOT/'datasets/library_primitives/tasks.json') if t['id'] == 'LP-003')
        host = build_host('LP-003', interface_stub(task))
        self.assertIn('= (1.0E-05)', host['source'])
        self.assertIn('= (-1.0E-05)', host['source'])
        expected = [c['expected'] for c in host['checks']]
        self.assertIn('1e-05', expected)
        self.assertIn('-1e-05', expected)

    def test_real_maximum_inputs_are_materialized_from_the_exact_original_words(self):
        task = next(t for t in read_json(ROOT/'datasets/course_public/tasks.json') if t['id'] == 'CP-008')
        before = copy.deepcopy(cases_for('CP-008'))
        host = build_host('CP-008', interface_stub(task))
        words = {}
        for name, word in re.findall(r'#(literalReal\d+)_word := DWORD#16#([0-9A-F]{8});', host['source']):
            words[name] = int(word, 16)
        self.assertIn(0x7f7fffff, words.values())
        self.assertIn(0x7f7ffff9, words.values())
        self.assertIn(0xff7fffff, words.values())
        for case in before:
            for step in case.steps:
                for value in re.findall(r'REAL#([+-]?[\d.]+(?:e[+-]?\d+)?)', step['before'], re.I):
                    if 'e' not in value.lower():
                        continue
                    intended = struct.unpack('>I', struct.pack('>f', float(value)))[0]
                    self.assertIn(intended, words.values())
        self.assertIn("S7_Optimized_Access := 'FALSE'", host['source'])
        self.assertNotIn('REAL#3.4028234663852886', host['source'])
        self.assertNotIn('REAL#-3.4028234663852886', host['source'])
        self.assertEqual([case.__dict__ for case in before], [case.__dict__ for case in cases_for('CP-008')])

    def test_erratum_hosts_capture_exact_words_before_numeric_assertions(self):
        tasks = {t['id']:t for t in read_json(ROOT/'datasets/course_public/tasks.json')}
        for key, erratum, word in [('CP-008','E001','DWORD'), ('CP-009','E002','LWORD')]:
            host = build_host(key, interface_stub(tasks[key]))
            self.assertEqual(host['contract_profile'], 'current')
            self.assertEqual(host['specification_version'], '2.0.1')
            self.assertEqual(host['numeric_errata'], [erratum])
            self.assertIn("S7_Optimized_Access := 'FALSE'", host['source'])
            self.assertIn(' AT numeric', host['source'])
            for c in host['checks']:
                if c.get('numeric_erratum'):
                    self.assertEqual(c['actual_type'], word)
                    self.assertEqual(c['actual_encoding'], word)
                    if key == 'CP-008':
                        self.assertIn('infinity_bits', c['expected'])
            legacy = build_host(key, interface_stub(tasks[key]), include_errata=False)
            self.assertIn("S7_Optimized_Access := 'TRUE'", legacy['source'])
            self.assertNotIn(' AT numeric', legacy['source'])

    def test_private_runtime_credentials_stay_outside_project(self):
        with self.assertRaises(ValueError):
            credentials_file(ROOT / "runtime-credentials.dpapi")

    def test_idle_sleep_request_is_restored_after_failure(self):
        kernel = Mock()
        kernel.SetThreadExecutionState.return_value = 0x80000000
        with patch("tia.functional.os.name", "nt"), patch("tia.functional.ctypes.WinDLL", return_value=kernel, create=True):
            with self.assertRaises(RuntimeError), keep_awake():
                raise RuntimeError("Synthetic runner failure")
        self.assertEqual([call.args[0] for call in kernel.SetThreadExecutionState.call_args_list], [0x80000001, 0x80000000])

    def test_declared_interface_checkpoint_equivalence(self):
        tasks = [task for collection in ('course_public', 'library_primitives', 'process_control')
                 for task in read_json(ROOT / 'datasets' / collection / 'tasks.json')]
        assertions = cases_count = 0
        for task in tasks:
            task_id = task['id']
            solution = interface_stub(task)
            shared = build_program(solution["entry_point"], cases_for(task_id, solution))
            native = build_host(task_id, solution)
            checkpoints = lambda rows: [(c["case_id"], c["tick"], c["expected"], c["tolerance"]) for c in rows]
            self.assertEqual(checkpoints(native["checks"]), checkpoints(shared["checks"]), task_id)
            self.assertEqual(native["max_tick"], shared["max_tick"], task_id)
            first_source, first = prepare(task_id, solution)
            second_source, second = prepare(task_id, solution)
            self.assertNotEqual(first["run_id"], second["run_id"])
            self.assertIn("run_" + first["run_id"].replace("-", ""), first_source)
            self.assertNotEqual(first_source, second_source)
            assertions += len(native["checks"])
            cases_count += len(native["case_ids"])
        self.assertEqual(cases_count, 500)
        self.assertGreater(assertions, cases_count)

    def test_assessed_and_all_planned_denominators(self):
        results = [dict(status="completed", cases=[dict(status="pass"), dict(status="fail"), dict(status="pass")]),
                   dict(status="infrastructure_error", cases=[dict(status="not_assessed")] * 3)]
        measured = summarize(results, 2, 6, True)
        self.assertEqual(measured["test_case_pass_rate"], 2 / 3)
        self.assertEqual(measured["case_pass_rate_all_planned"], 2 / 6)
        self.assertEqual(measured["case_coverage"], 0.5)
        self.assertEqual(measured["functional_tasks_assessed"], 1)
        self.assertEqual(measured["functional_task_pass_rate"], 0)
        self.assertEqual(measured["infrastructure_errors"], 1)
        self.assertIsNone(summarize(results, 3, 9, False)["case_pass_rate_all_planned"])


class NativeSnapshotTests(unittest.TestCase):
    def observe(self, passed="TRUE", executed="TRUE", done="TRUE", token="run-1", extra=""):
        xml = f'''<Document><SW.Blocks.InterfaceSnapshot><AttributeList><Name>PLC_MAS_TestDB</Name>
        <Snapshot><SnapshotValues xmlns="http://www.siemens.com/automation/Openness/SW/Interface/Snapshot/v1">
        <Value Path="subject1" Type="Section"/><Value Path="subject1" Type="Section"/>
        <Value Path="testRunId" Type="String">'{token}'</Value>
        <Value Path="testDone" Type="Bool">{done}</Value><Value Path="testTick" Type="DInt">2</Value>
        <Value Path="actual0001" Type="Int">7</Value><Value Path="testPassed[1]" Type="Bool">{passed}</Value>
        <Value Path="testExecuted[1]" Type="Bool">{executed}</Value>{extra}
        </SnapshotValues></Snapshot></AttributeList></SW.Blocks.InterfaceSnapshot></Document>'''
        plan = dict(run_id="run-1", max_tick=2, case_ids=["T01"], checks=[dict(case_id="T01", actual_type="INT")])
        return read_result(io.StringIO(xml), plan)

    def test_native_failure_and_unexecuted_checkpoint(self):
        self.assertEqual(self.observe()["cases"][0]["status"], "pass")
        self.assertEqual(self.observe(passed="FALSE")["cases"][0]["status"], "fail")
        self.assertEqual(self.observe(executed="FALSE")["cases"][0]["status"], "not_assessed")

    def test_stale_incomplete_and_duplicate_observations_rejected(self):
        for options in [dict(token="older-run"), dict(done="FALSE"), dict(passed=""),
                        dict(extra='<Value Path="actual0001" Type="Int">7</Value>')]:
            with self.subTest(options=options), self.assertRaises((ValueError, KeyError)):
                self.observe(**options)


class NativeReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fixture = self.root / 'functional'
        self.fixture.mkdir()
        root_patch = patch('tia.functional_report.ROOT', self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        generation = self.root / 'agent'
        write_json(generation / 'manifest.json', {'fixture': 'Synthetic unit data'})
        bridge_name = 'evaluation/tia/StandardBridge.cs'
        bridge = self.fixture / 'sources' / bridge_name
        bridge.parent.mkdir(parents=True)
        bridge.write_text('// Synthetic bridge fingerprint fixture', encoding='utf-8')
        write_json(self.fixture / 'qualification.json', dict(status='pass', bridge_sha256='synthetic',
                   bridge_source_sha256=sha256(bridge)))
        manifest = dict(role='evaluation', status='completed', source_run='agent', task_ids=['LP-001', 'PC-001'],
                        generation_manifest_sha256=sha256(generation / 'manifest.json'),
                        files={bridge_name: sha256(bridge)}, bridge_sha256='synthetic',
                        qualification_sha256=sha256(self.fixture / 'qualification.json'))
        write_json(self.fixture / 'manifest.json', manifest)
        candidate = generation / 'LP-001/attempt-00/solution.json'
        write_json(candidate, {'fixture': 'No executable candidate'})
        write_json(generation / 'LP-001/result.json', dict(collection='library_primitives', difficulty='easy',
                   tests=[dict(id='T01')], attempts=[dict(attempt=0, compile=dict(status='pass', solution_sha256=sha256(candidate)))]))
        write_json(generation / 'PC-001/result.json', dict(collection='process_control', difficulty='medium',
                   tests=[dict(id='T01')], attempts=[]))
        write_json(self.fixture / 'PC-001/result.json', dict(status='infrastructure_error',
                   cases=[dict(id='T01', status='not_assessed')]))
        folder = self.fixture / 'LP-001'
        folder.mkdir()
        (folder / 'test.scl').write_text('// Synthetic test host', encoding='utf-8')
        plan = dict(run_id='synthetic-run', max_tick=2, case_ids=['T01'],
                    checks=[dict(case_id='T01', actual_type='INT')], source_sha256=sha256(folder / 'test.scl'))
        write_json(folder / 'plan.json', plan)
        write_json(folder / 'request.json', dict(expected_generated_objects=1))
        write_json(folder / 'native.json', dict(status='completed', download_errors=0, online_state='Online',
                   hardware_errors=0, compiler_errors=0, generated_objects=1))
        snapshot = folder / 'snapshot.xml'
        snapshot.write_text('''<Document><SW.Blocks.InterfaceSnapshot><AttributeList><Name>PLC_MAS_TestDB</Name>
        <Snapshot><SnapshotValues><Value Path="testRunId" Type="String">synthetic-run</Value>
        <Value Path="testDone" Type="Bool">TRUE</Value><Value Path="testTick" Type="DInt">2</Value>
        <Value Path="actual0001" Type="Int">7</Value><Value Path="testPassed[1]" Type="Bool">TRUE</Value>
        <Value Path="testExecuted[1]" Type="Bool">TRUE</Value></SnapshotValues></Snapshot>
        </AttributeList></SW.Blocks.InterfaceSnapshot></Document>''', encoding='utf-8')
        observed = read_result(snapshot, plan)
        write_json(folder / 'result.json', dict(**observed, solution_sha256=sha256(candidate),
                   request_sha256=sha256(folder / 'request.json'), bridge_sha256='synthetic',
                   process=dict(status='completed', exit_code=0), snapshot='snapshot.xml', snapshot_sha256=sha256(snapshot)))

    def test_synthetic_snapshot_evidence_and_partial_coverage(self):
        manifest, summary, tasks = functional_report.audit(self.fixture)
        self.assertEqual(manifest["role"], "evaluation")
        self.assertEqual((summary["tests_passed"], summary["tests_assessed"]), (1, 1))
        self.assertEqual((summary["assertions_executed"], summary["assertions_passed"]), (1, 1))
        self.assertEqual(len(tasks), 2)
        self.assertEqual(summary['case_coverage'], 0.5)
        self.assertEqual(set(summary["by_collection"]), {"library_primitives", "process_control"})
        self.assertEqual(summary["by_collection"]["library_primitives"]["planned_tasks"], 1)
        self.assertEqual(summary["by_difficulty"]["medium"]["tests_assessed"], 0)

    def test_report_rejects_case_outcome_tampering(self):
        original_reader = functional_report.read_json
        target = (self.fixture / "LP-001/result.json").resolve()

        def altered(path):
            value = original_reader(path)
            if Path(path).resolve() == target:
                value = copy.deepcopy(value)
                value["cases"][0]["status"] = "fail"
            return value

        with patch("tia.functional_report.read_json", side_effect=altered), self.assertRaises(ValueError):
            functional_report.audit(self.fixture)


if __name__ == "__main__":
    unittest.main()
