"""Check public-only Siemens context selection and CODESYS separation."""
import importlib.util
from pathlib import Path
import unittest


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
context = load(HERE / 'context.py', '_compile_v1_tia_context_tests')
codesys = load(HERE.parent / 'context.py', '_compile_v1_codesys_context_tests')


class TiaContextTests(unittest.TestCase):
    def test_selection_is_deterministic_and_uses_the_public_string(self):
        question = 'Process an ARRAY[*] OF LREAL and a STRING(40).'
        first = context.select_context(question)
        self.assertEqual(first, context.select_context(question))
        self.assertEqual([card['id'] for card in first[1]['cards']], ['strings', 'arrays', 'numeric_types'])
        self.assertEqual(first[1]['question_sha256'], context.digest(question))
        self.assertEqual(first[1]['platform'], 'tia')
        with self.assertRaises(TypeError):
            context.select_context(dict(prompt=question, formal_specification='PRIVATE'))

    def test_task_identifiers_do_not_select_knowledge(self):
        text, record = context.select_context('CP-018 PC-007 LP-012')
        self.assertEqual(record['cards'], [])
        for task_id in ('CP-018', 'PC-007', 'LP-012'):
            self.assertNotIn(task_id, text)

    def test_siemens_rules_are_separate_from_codesys_rules(self):
        question = 'Read a STRING(40) and a generic VARIANT.'
        tia_text, tia_record = context.select_context(question)
        legacy_text, legacy_record = codesys.select_context(question)
        self.assertIn('indexing also starts at 1', tia_text)
        self.assertIn('S7-1500 provides native VARIANT interfaces', tia_text)
        self.assertIn('byte indexing starts at zero', legacy_text)
        self.assertIn('no Siemens VARIANT type', legacy_text)
        self.assertNotIn('platform', legacy_record)
        self.assertNotEqual(tia_record['context_sha256'], legacy_record['context_sha256'])
        self.assertTrue(all('/tia/' in name for name in tia_record['files']))

    def test_all_questions_fit_budget_and_records_hash_exact_context(self):
        import json
        for collection in ('course_public', 'library_primitives', 'process_control'):
            path = context.ROOT / 'datasets' / collection / 'tasks.json'
            for task in json.loads(path.read_text(encoding='utf-8-sig')):
                text, record = context.select_context(task['prompt'])
                self.assertLessEqual(len(text), 14000)
                self.assertEqual(record['context_characters'], len(text))
                self.assertEqual(record['context_sha256'], context.digest(text))
                self.assertEqual(record['question_sha256'], task['prompt_sha256'])
                self.assertNotIn(task['id'], text)


if __name__ == '__main__':
    unittest.main()
