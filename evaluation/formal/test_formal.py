"""Regression checks for candidate replacement and incomplete native evidence."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.formal.__main__ import CASES, HISTORY, artifact_bytes, digest, pack, prepare, read, report, run, tasks, validate_work, write
from evaluation.formal.native import audit_execution, execute


class CandidateInterfaceTests(unittest.TestCase):
    def test_replacement_preserves_bytes_and_question(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            candidate = base/'new.scl'
            raw = (CASES/'PC-002/reference.scl').read_bytes().replace(b'prevButton', b'rememberedButton')
            candidate.write_bytes(raw)
            work = prepare('PC-002', candidate, base/'work')
            self.assertEqual((work/'candidate.scl').read_bytes(), raw)
            self.assertNotEqual(read(work/'plan.json')['reviewed_source_sha256'], digest(candidate))
            self.assertEqual(read(work/'task.json')['id'], 'PC-002')
            self.assertEqual(read(work/'task.json')['formal_specification']['version'], '2.0')

    def test_changed_prepared_input_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = prepare('PC-002', None, Path(tmp)/'work')
            (work/'candidate.scl').write_text('changed', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Prepared input changed'):
                validate_work(work)

    def test_fifo_type_binding_changes_only_payload_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = prepare('CP-018', None, Path(tmp)/'work', element_type='DINT')
            text = (work/'candidate.scl').read_text(encoding='utf-8')
            self.assertIn('item : DINT;', text)
            self.assertIn('buffer : ARRAY[*] OF DINT;', text)
            self.assertIn('enqueue : BOOL;', text)
            self.assertEqual(read(work/'task.json')['formal_specification']['version'], '2.0')

    def test_contract_versions_do_not_silently_upgrade_the_baseline(self):
        baseline, current = tasks('2.0'), tasks()
        self.assertTrue(all(task['formal_specification']['version'] == '2.0' for task in baseline.values()))
        self.assertEqual({key for key in current if current[key] != baseline[key]}, {'CP-008', 'CP-009'})
        self.assertEqual(current['CP-009']['formal_specification']['version'], '2.0.1')
        self.assertIn('average=RN64(', next(p['definition'] for p in current['CP-009']['formal_specification']['properties'] if p['id'] == 'P04'))

    def test_historical_reference_uses_its_original_source_and_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = prepare('CP-009', None, Path(tmp)/'work', contract_version='2.1')
            self.assertEqual((work/'candidate.scl').read_bytes(), artifact_bytes(HISTORY/'CP-009/candidate.scl'))
            self.assertEqual(read(work/'plan.json'), read(HISTORY/'CP-009/plan.json'))
            self.assertEqual(read(work/'task.json')['formal_specification']['version'], '2.1')
            self.assertEqual(read(work/'manifest.json')['contract_set'], '2.1')
            validate_work(work)

    def test_other_version_proof_cannot_authorize_a_current_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = prepare('CP-008', None, Path(tmp)/'work', proof_package=HISTORY/'CP-008')
            config = Path(tmp)/'tools.json'
            write(config, {})
            with patch('evaluation.formal.decomposed.native_execute') as checker:
                result = run(work, config)
            self.assertEqual(result['verdict'], 'UNKNOWN')
            self.assertIn('Contract', result['reason'])
            checker.assert_not_called()

    def test_missing_proof_package_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)/'empty-package'
            package.mkdir()
            work = prepare('CP-003', None, Path(tmp)/'work', proof_package=package)
            result = run(work, Path(tmp)/'unused-tools.json')
            self.assertEqual(result['verdict'], 'UNKNOWN')
            self.assertIsNone(result['native_result'])

    def test_packing_preserves_candidate_contract_and_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)/'empty-package'
            package.mkdir()
            work = prepare('CP-003', None, Path(tmp)/'work', proof_package=package)
            original = (work/'candidate.scl').read_bytes()
            run(work, Path(tmp)/'unused-tools.json')
            before = report(work)
            pack(work)
            self.assertFalse((work/'candidate.scl').exists())
            self.assertEqual(artifact_bytes(work/'candidate.scl'), original)
            validate_work(work)
            self.assertEqual(report(work), before)


class NativeEvidenceTests(unittest.TestCase):
    def test_rewritten_child_model_and_receipt_breaks_parent_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = prepare('CP-018', None, Path(tmp)/'work')
            child = work/'native/lemma'
            child.mkdir(parents=True)
            model = child/'model.smv'
            model.write_text('original', encoding='utf-8')
            receipt = dict(inputs={}, artifacts={'model.smv': digest(model)})
            write(child/'execution.json', receipt)
            write(child/'result.json', dict(execution_sha256=digest(child/'execution.json')))
            manifest = read(work/'manifest.json')
            write(work/'result.json', dict(task_id='CP-018', verdict='PROVED',
                  candidate_sha256=manifest['candidate_sha256'], task_sha256=digest(work/'task.json'),
                  plan_sha256=digest(work/'plan.json'), lemmas=[dict(name='lemma', result_sha256=digest(child/'result.json'))]))
            self.assertEqual(report(work)['outcomes'], {'PROVED': 1})
            model.write_text('rewritten', encoding='utf-8')
            receipt['artifacts']['model.smv'] = digest(model)
            write(child/'execution.json', receipt)
            result = report(work)
            self.assertEqual(result['outcomes'], {'ERROR': 1})
            self.assertIn('Lemma execution receipt changed', result['results'][0]['reason'])

    def test_empty_decomposition_cannot_prove_a_case(self):
        from evaluation.formal.decomposed import execute as decompose
        with tempfile.TemporaryDirectory() as tmp:
            work = prepare('CP-018', None, Path(tmp)/'work')
            plan = dict(read(work/'plan.json'), lemmas=[])
            result = decompose(work, {}, read(work/'manifest.json'), plan)
            self.assertEqual(result['verdict'], 'UNKNOWN')
            self.assertIn('Nonempty native obligations', result['reason'])

    def test_sat_bound_without_inductive_conclusion_is_unknown(self):
        self._check_sat_output('-- no proof or counterexample found with bound 100\n', 'Unknown')

    def test_sat_explicit_unbounded_conclusion_is_accepted(self):
        self._check_sat_output('-- invariant (EoC -> instance_fv_ok) is true\n', 'Satisfied')

    def _check_sat_output(self, stdout, expected):
        from evaluation.formal.sat_induction import check
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work/'output').mkdir()
            (work/'output/model.smv').write_text('INVARSPEC valid;\n', encoding='utf-8')
            executable = work/'checker.exe'
            executable.write_bytes(b'fixture')

            def complete(*args, **kwargs):
                kwargs['stdout'].write(stdout.encode('utf-8'))
                class Completed:
                    returncode = 0
                return Completed()

            with patch('evaluation.formal.sat_induction.subprocess.run', side_effect=complete):
                result = check(work, executable, bound=100)
            self.assertEqual(result['result'], expected)

    def test_missing_sealed_model_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            model = folder/'model.gz'
            model.write_bytes(b'archive')
            write(folder/'execution.json', dict(inputs={}, artifacts={'model.gz': digest(model)}))
            model.unlink()
            with self.assertRaises(FileNotFoundError):
                audit_execution(folder)

    def test_native_true_without_required_models_is_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            installation = base/'install'
            (installation/'configuration/org.eclipse.equinox.simpleconfigurator').mkdir(parents=True)
            for name in ['config.ini', 'org.eclipse.equinox.simpleconfigurator/bundles.info']:
                (installation/'configuration'/name).write_text('', encoding='utf-8')
            (installation/'plugins').mkdir()
            import zipfile
            with zipfile.ZipFile(installation/'plugins/cern.plcverif.plc.step7_fixture.jar', 'w') as archive:
                archive.writestr('cern/plcverif/plc/step7/lib/builtin.scl', '')
            for name in ['plcverif-clic.exe', 'java.exe', 'NuSMV.exe']:
                (installation/name).write_bytes(b'fixture')
            work = prepare('PC-002', None, base/'work')
            tools = dict(plcverif=str(installation), java=str(installation/'java.exe'), nusmv=str(installation/'NuSMV.exe'))

            def incomplete_output(*args, **kwargs):
                output = work/'output'
                output.mkdir()
                (output/'PC002.summary.csv').write_text('Result\nSatisfied\n', encoding='utf-8')
                class Completed:
                    returncode = 0
                return Completed()

            with patch('evaluation.formal.native.subprocess.run', side_effect=incomplete_output):
                result = execute(work, tools, read(work/'manifest.json'), read(work/'plan.json'))
            self.assertEqual(result['native_result'], 'Satisfied')
            self.assertEqual(result['verdict'], 'ERROR')
            self.assertIn('typed source model', result['reason'])


if __name__ == '__main__':
    unittest.main()
