"""Protect the SCL artifact boundary and common-runner platform dispatch."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tia.adapter import render_solution, screen_interface
from run import compile_solution
import tia.report as tia_report


class TiaArtifactTests(unittest.TestCase):
    def setUp(self):
        self.solution = {'entry_point': 'FB_Probe', 'duts': [], 'notes': '', 'pous': [
            {'name': 'FB_Probe', 'kind': 'function_block',
             'declaration': 'FUNCTION_BLOCK "FB_Probe"\nVAR_INPUT\nValue : ARRAY[1..3] OF LREAL;\nEND_VAR',
             'implementation': '// retained body\n#Value[1] := 0.0;'}]}

    def test_preserves_types_and_body_without_rewriting(self):
        before = copy.deepcopy(self.solution)
        rendered = render_solution(self.solution)
        self.assertIn('Value : ARRAY[1..3] OF LREAL;', rendered)
        self.assertIn('BEGIN\n// retained body\n#Value[1] := 0.0;\nEND_FUNCTION_BLOCK', rendered)
        self.assertEqual(self.solution, before)

    def test_header_cannot_misidentify_compiled_object(self):
        self.solution['pous'][0]['declaration'] = 'FUNCTION_BLOCK "DifferentName"'
        with self.assertRaisesRegex(ValueError, 'header'):
            render_solution(self.solution)

    def test_function_return_type_and_dut_survive_serialization(self):
        self.solution['duts'] = [{'name': 'T', 'declaration': 'TYPE "T"\nSTRUCT\nX : Int;\nEND_STRUCT;\nEND_TYPE'}]
        self.solution['pous'][0].update(kind='function', declaration='FUNCTION "FB_Probe" : LREAL')
        rendered = render_solution(self.solution)
        self.assertLess(rendered.index('TYPE'), rendered.index('FUNCTION'))
        self.assertIn('FUNCTION "FB_Probe" : LREAL', rendered)
        self.assertTrue(rendered.endswith('END_FUNCTION\n'))

    def test_shared_runner_dispatches_tia_without_codesys_settings(self):
        with patch('tia.adapter.compile_solution', return_value={'status': 'compile_error'}) as backend:
            result = compile_solution(Path('candidate.json'), Path('out'), {'platform': 'tia'})
        self.assertEqual(result['status'], 'compile_error')
        backend.assert_called_once()

    def test_interface_narrowing_is_reported_separately(self):
        task = {'entry_point': 'FB_Probe', 'interface': [
            {'name': 'Value', 'direction': 'input', 'type': 'ARRAY[1..3] OF LREAL'}]}
        self.assertEqual(screen_interface(task, self.solution)['status'], 'pass')
        self.solution['pous'][0]['declaration'] = self.solution['pous'][0]['declaration'].replace('LREAL', 'BYTE')
        self.assertEqual(screen_interface(task, self.solution)['status'], 'violation')

    def test_missing_course_interface_is_unassessed(self):
        self.assertEqual(screen_interface({'interface': None}, self.solution)['status'], 'not_assessed')

    def test_report_reviews_explicit_string_length_syntax_without_changing_artifact(self):
        task = {'entry_point': 'FB_Probe', 'interface': [
            {'name': 'Text', 'direction': 'input', 'type': 'STRING(16)'}]}
        self.solution['pous'][0]['declaration'] = 'FUNCTION_BLOCK "FB_Probe"\nVAR_INPUT\nText : String[16];\nEND_VAR'
        before = copy.deepcopy(self.solution)
        self.assertEqual(screen_interface(task, self.solution)['status'], 'violation')
        review = tia_report.review_interface(task, self.solution)
        self.assertEqual(review['status'], 'pass')
        self.assertTrue(review['syntax_equivalent'])
        self.assertEqual(self.solution, before)

    def test_report_does_not_hide_changed_string_capacity(self):
        task = {'entry_point': 'FB_Probe', 'interface': [
            {'name': 'Text', 'direction': 'input', 'type': 'STRING(16)'}]}
        self.solution['pous'][0]['declaration'] = 'FUNCTION_BLOCK "FB_Probe"\nVAR_INPUT\nText : String[8];\nEND_VAR'
        self.assertEqual(tia_report.review_interface(task, self.solution)['status'], 'violation')

    def test_context_audit_ignores_shell_path_but_flags_host_runtime(self):
        shell = r'"C:\Users\zmy\.cache\codex-runtimes\powershell\pwsh.exe" -Command '
        self.assertFalse(tia_report.host_path_command(shell + 'Get-Content -Raw task.md'))
        self.assertTrue(tia_report.host_path_command(shell + r'rg -n VARIANT C:\Users\zmy\AppData\Local\PLC-MAS'))
        self.assertTrue(tia_report.host_path_command(shell + r'Get-ChildItem "C:\Program Files\Siemens"'))

    def test_partial_run_report_omits_unselected_collections(self):
        # Exercise the public reporter with an interrupted one-task run, not a
        # second implementation of the metric formula.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def save(relative, data):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data), encoding='utf-8')
            save('datasets/A/tasks.json', [{'id': 'A-1', 'collection': 'A', 'difficulty': 'easy'}])
            save('datasets/B/tasks.json', [{'id': 'B-1', 'collection': 'B', 'difficulty': 'hard'}])
            folder = root / 'evaluation/results/tia-portal/agent-partial'
            save('evaluation/results/tia-portal/agent-partial/manifest.json', {'status': 'failed', 'task_ids': ['A-1'],
                 'codex_version': 'codex-cli 0.166.0',
                 'config': {'collections': ['A', 'B'], 'max_repairs': 2,
                            'model': 'deepseek-v4-pro', 'reasoning_effort': 'high'}})
            with patch.object(tia_report, 'ROOT', root):
                summary, _, _, _ = tia_report.audit(folder)
            self.assertEqual(list(summary['by_collection']), ['A'])
            self.assertEqual(summary['pending_tasks'], 1)
            self.assertIsNone(summary['final_compile_rate_all_tasks'])
            self.assertEqual(list(summary['by_difficulty']), ['easy'])
            self.assertEqual(summary['by_difficulty']['easy']['planned_tasks'], 1)
            self.assertEqual(summary['by_difficulty']['easy']['pending_tasks'], 1)
            self.assertIsNone(summary['by_difficulty']['easy']['final_compile_rate_all_tasks'])
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            with patch.object(tia_report, 'ROOT', root), patch.object(tia_report, 'write_json', side_effect=AssertionError('Audit attempted a write')):
                tia_report.audit(folder)
            self.assertEqual(before, {p.name: p.read_bytes() for p in folder.iterdir()})



if __name__ == '__main__':
    unittest.main()
