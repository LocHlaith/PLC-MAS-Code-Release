"""Check answer exclusion and proof-package interoperability in exported kits."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluation.formal.__main__ import CASES, ROOT, digest, prepare, read, tasks, write
from evaluation.formal.blind import audit, export, pin


class BlindHandoffTests(unittest.TestCase):
    def test_all_tasks_export_fixed_rules_without_private_answers(self):
        original = tasks()
        supplied = deepcopy(original)
        secret = 'PRIVATE-ANSWER-SENTINEL-8bb8b761'
        for task in supplied.values():
            task['evaluation_prompt'] = secret
            task['formal_specification']['test_cases'] = [dict(expected=secret)]
            task['formal_specification']['interpretation'] = secret
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            candidate = folder/'submitted.scl'
            raw = b'\xef\xbb\xbf// Independent candidate\r\n'
            candidate.write_bytes(raw)
            with patch('evaluation.formal.blind.tasks', return_value=supplied):
                for key, task in original.items():
                    kit = export(key, candidate, folder/key)
                    handoff = audit(kit)
                    exported = read(kit/handoff['task_file'])[0]
                    self.assertEqual(exported['prompt'], task['prompt'])
                    self.assertEqual(exported['formal_specification']['properties'], task['formal_specification']['properties'])
                    self.assertEqual(exported['evaluation_prompt_sha256'], task['evaluation_prompt_sha256'])
                    self.assertEqual((kit/'candidate.scl').read_bytes(), raw)
                    for path in kit.rglob('*'):
                        if path.is_file():
                            self.assertNotIn(secret.encode(), path.read_bytes(), str(path))
                            self.assertNotIn(path.name, ('reference.scl', 'harness.scl', 'proof.md', 'evidence.zip'))
                    self.assertFalse((kit/'.git').exists())
                    self.assertEqual(read(kit/'evaluation/formal/cases'/key/'plan.json')['kind'], 'unimplemented')

    def test_frozen_export_does_not_use_the_corrected_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            candidate = folder/'submitted.scl'; candidate.write_text('// independent source\n')
            kit = export('CP-009', candidate, folder/'kit', contract_version='2.0')
            handoff = audit(kit)
            self.assertEqual(handoff['specification_version'], '2.0')
            self.assertEqual(read(kit/handoff['task_file'])[0]['formal_specification'],
                             {k:v for k,v in tasks('2.0')['CP-009']['formal_specification'].items()
                              if k not in ('test_cases', 'interpretation')})

    def test_external_kit_prepares_and_returns_a_package_to_the_original_runner(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            candidate = folder/'submitted.scl'; candidate.write_bytes(b'// independent source\r\n')
            kit = export('PC-002', candidate, folder/'kit', entry_point='SubmittedBlock')
            package = kit/'proof'; package.mkdir()
            (package/'proof.md').write_text('Control/source proof is pending.\n')
            (package/'harness.scl').write_text('// Monitor is pending.\n')
            write(package/'plan.json', dict(kind='whole-program-invariant', covered_properties=[],
                                            native_semantics_complete=False, termination_argument='Pending'))
            pin(kit, package)
            plan = read(package/'plan.json')
            self.assertFalse(plan['native_semantics_complete'])
            self.assertEqual(plan['covered_properties'], [])
            process = subprocess.run([sys.executable, '-B', '-m', 'evaluation.formal', 'prepare',
                '--task', 'PC-002', '--candidate', 'candidate.scl', '--proof-package', 'proof',
                '--output', 'runs/attempt-01'], cwd=kit, capture_output=True, text=True)
            self.assertEqual(process.returncode, 0, process.stderr)
            work = prepare('PC-002', candidate, folder/'full-repository-run', proof_package=package)
            self.assertEqual(read(work/'manifest.json')['evaluation_prompt_sha256'], plan['evaluation_prompt_sha256'])
            self.assertEqual(digest(work/'candidate.scl'), plan['reviewed_source_sha256'])
            self.assertEqual(read(kit/'runs/attempt-01/manifest.json')['entry_point'], 'SubmittedBlock')
            audit(kit)  # Additional proof/run outputs do not alter exported inputs.
            (kit/'candidate.scl').write_text('// changed candidate\n')
            with self.assertRaisesRegex(ValueError, 'Exported input changed'):
                audit(kit)

    def test_exports_cannot_include_references_or_live_inside_the_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            candidate = Path(temp)/'submitted.scl'; candidate.write_text('// independent source\n')
            with self.assertRaisesRegex(ValueError, 'outside this repository'):
                export('PC-002', candidate, ROOT/'.git/blind-export-must-not-exist')
            with self.assertRaisesRegex(ValueError, 'not a reference artifact'):
                export('PC-002', CASES/'PC-002/reference.scl', Path(temp)/'kit')
            self.assertFalse((ROOT/'.git/blind-export-must-not-exist').exists())


if __name__ == '__main__':
    unittest.main()
