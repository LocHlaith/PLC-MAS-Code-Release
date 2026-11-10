"""Regression checks for specification delivery; independent arithmetic checks.

These do not execute ST or prove the interpreted predicate dictionaries.
"""
import binascii
import copy
import ipaddress
import json
import runpy
import statistics
import unittest
from fractions import Fraction
import hashlib
import math

if __package__:
    from . import dataset
    from .specifications import parse_ltl, validate_spec
else:
    import dataset
    from specifications import parse_ltl, validate_spec


class SpecificationDeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = dataset.expected_records()

    def test_all_tasks_have_specs_and_tests(self):
        self.assertEqual(len(self.records), 50)
        self.assertEqual(sum(len(r['formal_specification']['test_cases']) for r in self.records), 500)
        custom = runpy.run_path(str(dataset.ROOT / 'curation/custom_tasks.py'))['TASKS']
        counts = {t['id']:len(t['requirements']) for t in custom}
        for row in self.records:
            self.assertEqual(validate_spec(row, counts.get(row['id'])), [], row['id'])

    def test_malformed_ltl_rejected(self):
        for formula in ['G(p01', 'G(unknown)', 'G(p01) garbage', 'G()', 'p01 ->', 'G(p01) & & p01', 'p01 @ p01']:
            with self.subTest(formula=formula), self.assertRaises(ValueError):
                parse_ltl(formula, {'p01'})

    def test_temporal_syntax(self):
        for formula in ['G(a -> X(b))', 'F(a) & (a U b)', '!(a <-> b)', 'initial & G(a)']:
            parse_ltl(formula, {'a','b','initial'})

    def test_missing_spec_rejected(self):
        row = copy.deepcopy(self.records[0])
        del row['formal_specification']
        self.assertTrue(validate_spec(row))

    def test_missing_mapping_rejected(self):
        row = copy.deepcopy(next(r for r in self.records if r['id']=='LP-001'))
        for p in row['formal_specification']['properties']:
            p['covers']='R1'
        self.assertTrue(any('unmapped' in e for e in validate_spec(row, 3)))

    def test_missing_expected_rejected(self):
        row = copy.deepcopy(self.records[0])
        row['formal_specification']['test_cases'][0]['expected']=''
        self.assertTrue(any('expectation' in e for e in validate_spec(row)))

    def test_missing_interpretation_rejected(self):
        row = copy.deepcopy(self.records[0])
        del row['formal_specification']['interpretation']['basis']
        self.assertTrue(any('rationale' in e for e in validate_spec(row)))

    def test_public_exports_exclude_evaluator_material(self):
        views = dataset.generated_views(self.records)
        for collection in dataset.COLLECTIONS:
            public = [json.loads(line) for line in views[collection+'/agent.jsonl'].splitlines()]
            for row in public:
                self.assertEqual(set(row), {'id', 'prompt', 'prompt_sha256'})
                full = next(item for item in self.records if item['id'] == row['id'])
                self.assertEqual(row['prompt'], full['prompt'])
                for marker in ('## Formal specification', '## Manual test cases',
                               '## Illustrative acceptance cases', '## Interpretation'):
                    self.assertNotIn(marker, row['prompt'])
                self.assertNotIn(full['formal_specification']['interpretation']['basis'], row['prompt'])

    def test_private_material_in_public_prompt_is_rejected(self):
        row = copy.deepcopy(self.records[0])
        row['prompt'] += '\n## Manual test cases\nHidden expected output'
        self.assertTrue(any('private material' in e for e in validate_spec(row)))

    def test_hash_and_contract_tampering_rejected(self):
        row = copy.deepcopy(self.records[0])
        row['evaluation_prompt']+=' changed'
        row['formal_specification']['contract']='initial'
        errors=validate_spec(row)
        self.assertTrue(any('hash mismatch' in e for e in errors))
        self.assertTrue(any('omits' in e for e in errors))

    def test_deterministic_views_and_preserved_prompts(self):
        self.assertEqual(dataset.generated_views(self.records), dataset.generated_views(dataset.expected_records()))
        for row in self.records:
            path=dataset.ROOT / row['collection'] / 'tasks' / (row['id']+'.md')
            self.assertEqual(path.read_bytes(), row['prompt'].encode())
        for path, expected in dataset.generated_views(self.records).items():
            self.assertEqual((dataset.ROOT/path).read_bytes(), expected.encode(), path)

    def test_independent_numeric_expectations(self):
        self.assertEqual(binascii.crc_hqx(b'123456789',0xffff),0x29b1)
        self.assertEqual(binascii.crc_hqx(b'\x00',0xffff),0xe1f0)
        self.assertEqual(int(ipaddress.IPv4Address('192.168.1.2')),0xc0a80102)
        self.assertEqual(statistics.median([9,2,3,100,4]),4)
        self.assertEqual(int.from_bytes(bytes([128,0,0,1]),'little'),0x01000080)
        self.assertEqual((0xa5 ^ 0xa0).bit_count(),2)
        self.assertAlmostEqual(0.5*(2+4)*0.01,0.03)
        self.assertEqual([500+0.5*(w-100) for w in [100,150,200]],[500,525,550])


class NumericalErrataTests(unittest.TestCase):
    # Canonical records captured from frozen commit
    # 3556d67fb1d0aa17208653c4357a97481b283ffc, before applying either erratum.
    FROZEN_ALL = 'fb31367eb83354ecd511ec2f0c915e1da696f3cab857e2bd039ab5be849c11a3'
    FROZEN_48 = 'faea776aa04a57f1d39473f80f52dafa03ff46548138d20067ddd441532c0f12'
    FROZEN_48_EVALUATIONS = '2dfcc6933513dc02439c8591303d891b9c2c7da4d1030ff98e830e2c292ff8c3'
    FROZEN_QUESTIONS = '3eef773b06899e4d5d096b96479852474d0aa1979e33388fee98c5f8e7f79c0d'

    @staticmethod
    def fingerprint(value):
        raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()

    @classmethod
    def setUpClass(cls):
        cls.original = dataset.expected_records(include_errata=False)
        cls.corrected = dataset.expected_records()

    def test_frozen_profile_reconstructs_all_original_records(self):
        self.assertEqual(self.fingerprint(self.original), self.FROZEN_ALL)

    def test_errata_transform_does_not_mutate_original_specs(self):
        specs = runpy.run_path(str(dataset.ROOT / 'curation/formal_specs.py'))['SPECS']
        original = copy.deepcopy(specs)
        apply = runpy.run_path(str(dataset.ROOT / 'curation/formal_errata.py'))['apply_errata']
        corrected = apply(specs)
        self.assertEqual(specs, original)
        self.assertEqual([key for key in specs if specs[key] != corrected[key]],
                         ['CP-008', 'CP-009'])

    def test_only_two_records_change_and_all_questions_are_preserved(self):
        untouched = [r for r in self.corrected if r['id'] not in {'CP-008', 'CP-009'}]
        self.assertEqual(self.fingerprint(untouched), self.FROZEN_48)
        self.assertEqual(self.fingerprint([(r['id'], r['evaluation_prompt_sha256'])
                                          for r in untouched]), self.FROZEN_48_EVALUATIONS)
        self.assertEqual(self.fingerprint([(r['id'], r['prompt'], r['prompt_sha256'])
                                          for r in self.corrected]), self.FROZEN_QUESTIONS)
        self.assertEqual([r['id'] for r in self.corrected
                          if r['formal_specification']['version'] == '2.0.1'],
                         ['CP-008', 'CP-009'])
        old = {r['id']: r for r in self.original}
        for row in self.corrected:
            original = old[row['id']]
            self.assertEqual(row['schema_version'], '2.0')
            self.assertEqual([p['id'] for p in row['formal_specification']['properties']],
                             [p['id'] for p in original['formal_specification']['properties']])
            self.assertEqual([t['id'] for t in row['formal_specification']['test_cases']],
                             [t['id'] for t in original['formal_specification']['test_cases']])

    def test_mean_witness_needs_rounding_not_scale_error(self):
        # A legal two-scan cyclic window [2^54, 1] has this exact rational mean.
        exact = Fraction(2**54 + 1, 2)
        below = Fraction(2**53)
        above = Fraction.from_float(math.nextafter(float(below), math.inf))
        self.assertLess(below, exact)
        self.assertLess(exact, above)
        self.assertEqual(min(exact-below, above-exact), Fraction(1, 2))
        self.assertGreater(Fraction(1, 2), Fraction(1, 10**6))
        self.assertEqual(Fraction.from_float(float(exact)), below)
        mean = next(r for r in self.corrected if r['id'] == 'CP-009')['formal_specification']
        self.assertIn('average=RN64(sum(H)/len(H))', mean['properties'][4]['definition'])
        self.assertIn('absolute LREAL tolerance 1e-6', mean['conventions'])
        self.assertIn('No input-scale or relative error allowance', mean['conventions'])

    def test_overflow_witness_and_previously_valid_finite_result(self):
        unit = 2**104
        maximum = (2**24-1)*unit
        impossible = Fraction(maximum*32767, 27648)
        tolerance = Fraction(1, 10000) + impossible/10**6
        self.assertGreater(impossible-maximum, tolerance)
        overflow_cut = maximum + 2**103
        self.assertGreater(impossible, overflow_cut)
        # This second legal result overflows RN32, yet REAL_MAX already met
        # 2.0's tolerance. E001 permits both; it must never force infinity.
        near = Fraction(16776609*unit*27649, 27648)
        self.assertGreater(near, overflow_cut)
        self.assertLess(near-maximum, Fraction(1, 10000) + near/10**6)
        analog = next(r for r in self.corrected if r['id'] == 'CP-008')['formal_specification']
        self.assertIn('a finite output satisfying the original tolerance remains valid',
                      analog['conventions'])
        self.assertIn('same signed infinity as RN32(r) when RN32(r) is infinite',
                      analog['conventions'])
        original = next(r for r in self.original if r['id'] == 'CP-008')['formal_specification']
        self.assertEqual(analog['properties'], original['properties'])


if __name__=='__main__':
    unittest.main(verbosity=2)
