"""Check mixed evaluator provenance without executing models or PLC software."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from run import read_json, sha256, write_json
from tia import functional_report
from tia.snapshot import read_result


class TaskSourceProvenanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / 'results/functional'
        self.folder.mkdir(parents=True)
        root_patch = patch.object(functional_report, 'ROOT', self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.bridge_name = 'evaluation/tia/StandardBridge.cs'
        self.harness_name = 'evaluation/tia/harness.py'
        self.bridge_hash = 'synthetic-executable-hash'
        files = {}
        for name, text in [(self.bridge_name, '// Synthetic bridge'),
                           (self.harness_name, '# Current synthetic evaluator')]:
            target = self.folder / 'sources' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding='utf-8')
            files[name] = sha256(target)
        self.qualification = dict(status='pass', bridge_sha256=self.bridge_hash,
                                  bridge_source_sha256=files[self.bridge_name])
        write_json(self.folder / 'qualification.json', self.qualification)
        generation = self.root / 'generation'
        write_json(generation / 'manifest.json', dict(fixture='No executable model candidates'))
        self.manifest = dict(status='completed', source_run='generation',
                             task_ids=['OLD', 'NEW', 'NO-CANDIDATE'],
                             generation_manifest_sha256=sha256(generation / 'manifest.json'),
                             files=files, bridge_sha256=self.bridge_hash,
                             qualification_sha256=sha256(self.folder / 'qualification.json'),
                             task_sources={}, task_qualifications={})
        for task_id, version in [('OLD', 'original'), ('NEW', 'current'), ('NO-CANDIDATE', 'original')]:
            source_map = {}
            for name in files:
                content = (self.folder / 'sources' / name).read_text(encoding='utf-8')
                if name == self.harness_name and version == 'original':
                    content = '# Original synthetic evaluator'
                target = self.folder / 'sources/versions' / version / Path(name).name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding='utf-8')
                source_map[name] = self.entry(target)
            self.manifest['task_sources'][task_id] = source_map
            qualification = dict(self.qualification, fixture_version=version)
            target = self.folder / 'qualifications' / (version + '.json')
            write_json(target, qualification)
            self.manifest['task_qualifications'][task_id] = self.entry(target)
            self.make_task(task_id, compiled=task_id != 'NO-CANDIDATE')
        self.save()

    def entry(self, path):
        return dict(snapshot=path.relative_to(self.root).as_posix(), sha256=sha256(path))

    def save(self):
        write_json(self.folder / 'manifest.json', self.manifest)

    def make_task(self, task_id, compiled):
        generation = self.root / 'generation' / task_id
        candidate = generation / 'attempt-00/solution.json'
        attempts = []
        if compiled:
            write_json(candidate, dict(fixture=task_id))
            attempts = [dict(attempt=0, compile=dict(status='pass', solution_sha256=sha256(candidate)))]
        write_json(generation / 'result.json', dict(collection='synthetic', difficulty='easy',
                   tests=[dict(id='T01')], attempts=attempts))
        folder = self.folder / task_id
        if not compiled:
            write_json(folder / 'result.json', dict(status='no_compiled_candidate',
                       cases=[dict(id='T01', status='not_assessed')]))
            return
        folder.mkdir()
        (folder / 'test.scl').write_text('// Synthetic native host fixture', encoding='utf-8')
        plan = dict(run_id=task_id, max_tick=1, case_ids=['T01'],
                    source_sha256=sha256(folder / 'test.scl'),
                    checks=[dict(case_id='T01', actual_type='INT')])
        write_json(folder / 'plan.json', plan)
        write_json(folder / 'request.json', dict(expected_generated_objects=1))
        write_json(folder / 'native.json', dict(status='completed', download_errors=0, online_state='Online',
                   hardware_errors=0, compiler_errors=0, generated_objects=1))
        snapshot = folder / 'snapshot.xml'
        snapshot.write_text('''<Document><SW.Blocks.InterfaceSnapshot><AttributeList><Name>PLC_MAS_TestDB</Name>
<SnapshotValues><Value Path="testRunId" Type="String">''' + task_id + '''</Value>
<Value Path="testDone" Type="Bool">TRUE</Value><Value Path="testTick" Type="DInt">1</Value>
<Value Path="actual0001" Type="Int">7</Value><Value Path="testPassed[1]" Type="Bool">TRUE</Value>
<Value Path="testExecuted[1]" Type="Bool">TRUE</Value></SnapshotValues>
</AttributeList></SW.Blocks.InterfaceSnapshot></Document>''', encoding='utf-8')
        observed = read_result(snapshot, plan)
        write_json(folder / 'result.json', dict(**observed, solution_sha256=sha256(candidate),
                   request_sha256=sha256(folder / 'request.json'), bridge_sha256=self.bridge_hash,
                   process=dict(status='completed', exit_code=0), snapshot=snapshot.name,
                   snapshot_sha256=sha256(snapshot)))

    def test_mixed_original_and_current_sources_and_qualification_are_auditable(self):
        original = self.manifest['task_sources']['OLD'][self.harness_name]
        current = self.manifest['task_sources']['NEW'][self.harness_name]
        self.assertNotEqual(original['sha256'], current['sha256'])
        _, summary, rows = functional_report.audit(self.folder)
        self.assertEqual((summary['tests_assessed'], summary['tests_passed']), (2, 2))
        self.assertEqual(summary['tests_planned'], 3)
        self.assertEqual(len(rows), 3)

    def test_legacy_manifest_without_task_maps_remains_supported(self):
        del self.manifest['task_sources']
        del self.manifest['task_qualifications']
        self.save()
        self.assertEqual(functional_report.audit(self.folder)[1]['tests_assessed'], 2)

    def test_task_source_and_qualification_hash_tampering_is_rejected(self):
        for key in ('source', 'qualification'):
            with self.subTest(key=key):
                entry = (self.manifest['task_sources']['OLD'][self.harness_name] if key == 'source'
                         else self.manifest['task_qualifications']['OLD'])
                path = self.root / entry['snapshot']
                original = path.read_bytes()
                path.write_bytes(original + b'\nchanged')
                try:
                    with self.assertRaisesRegex(ValueError, 'snapshot changed'):
                        functional_report.audit(self.folder)
                finally:
                    path.write_bytes(original)

    def test_source_and_qualification_must_stay_inside_this_functional_directory(self):
        original = deepcopy(self.manifest)
        for key in ('source', 'qualification'):
            with self.subTest(key=key):
                self.manifest = deepcopy(original)
                entry = (self.manifest['task_sources']['OLD'][self.harness_name] if key == 'source'
                         else self.manifest['task_qualifications']['OLD'])
                outside = self.root / 'other-results' / Path(entry['snapshot']).name
                outside.parent.mkdir(exist_ok=True)
                outside.write_bytes((self.root / entry['snapshot']).read_bytes())
                entry.update(self.entry(outside))
                self.save()
                with self.assertRaisesRegex(ValueError, 'outside the functional directory'):
                    functional_report.audit(self.folder)

    def test_task_qualification_must_match_source_and_executable_and_pass(self):
        entry = self.manifest['task_qualifications']['OLD']
        path = self.root / entry['snapshot']
        original = read_json(path)
        for field, value in [('bridge_source_sha256', 'wrong-source'),
                             ('bridge_sha256', 'wrong-executable'), ('status', 'fail')]:
            with self.subTest(field=field):
                write_json(path, dict(original, **{field: value}))
                entry['sha256'] = sha256(path)
                self.save()
                with self.assertRaises(ValueError):
                    functional_report.audit(self.folder)

    def test_both_task_maps_must_cover_all_planned_tasks(self):
        original = deepcopy(self.manifest)
        for key in ('task_sources', 'task_qualifications'):
            for remove_whole_map in (False, True):
                with self.subTest(key=key, remove_whole_map=remove_whole_map):
                    self.manifest = deepcopy(original)
                    if remove_whole_map:
                        del self.manifest[key]
                    else:
                        del self.manifest[key]['NO-CANDIDATE']
                    self.save()
                    with self.assertRaisesRegex(ValueError, 'every planned task'):
                        functional_report.audit(self.folder)

    def test_absolute_provenance_path_is_rejected_even_when_inside_results(self):
        entry = self.manifest['task_sources']['OLD'][self.harness_name]
        entry['snapshot'] = str(self.root / entry['snapshot'])
        self.save()
        with self.assertRaisesRegex(ValueError, 'repository-relative'):
            functional_report.audit(self.folder)

    def test_saved_result_still_must_match_the_qualified_executable(self):
        path = self.folder / 'OLD/result.json'
        result = read_json(path)
        result['bridge_sha256'] = 'different-executable'
        write_json(path, result)
        with self.assertRaisesRegex(ValueError, 'Native bridge changed'):
            functional_report.audit(self.folder)

    def host_failure(self):
        folder = self.folder / 'OLD'
        previous = read_json(folder / 'result.json')
        for name in ('plan.json', 'request.json', 'native.json', 'snapshot.xml', 'test.scl'):
            (folder / name).unlink()
        result = dict(status='infrastructure_error', phase='host_generation',
                      error='Synthetic host construction error', error_type='ValueError',
                      solution_sha256=previous['solution_sha256'], checks=[],
                      cases=[dict(id='T01', status='not_assessed')])
        write_json(folder / 'result.json', result)
        return result

    def test_structured_host_failure_keeps_candidate_provenance_without_native_files(self):
        self.host_failure()
        _, summary, rows = functional_report.audit(self.folder)
        old = next(row for row in rows if row['task_id'] == 'OLD')
        self.assertEqual(old['status'], 'infrastructure_error')
        self.assertEqual(old['assertions_executed'], 0)
        self.assertEqual(summary['infrastructure_errors'], 1)
        self.assertEqual(summary['tests_assessed'], 1)

    def test_host_failure_cannot_claim_a_pass_or_change_case_ids_or_candidate(self):
        original = self.host_failure()
        variants = [dict(original, status='completed'), dict(original, error=''),
                    dict(original, cases=[dict(id='T01', status='pass')]),
                    dict(original, cases=[dict(id='OTHER', status='not_assessed')]),
                    dict(original, solution_sha256='different-candidate'),
                    dict(original, bridge_sha256='different-executable'),
                    dict(original, checks=[dict(executed=True, passed=True)])]
        for result in variants:
            with self.subTest(result=result):
                write_json(self.folder / 'OLD/result.json', result)
                with self.assertRaises(ValueError):
                    functional_report.audit(self.folder)


if __name__ == '__main__':
    unittest.main()
