"""Check every authored expectation and detect a moved timer boundary."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import case_oracles


class CaseOracleTests(unittest.TestCase):
    def test_all_fifty_task_traces(self):
        result=case_oracles.validate_all()
        self.assertEqual(result['errors'],[])
        self.assertEqual((result['tasks'],result['cases'],result['assertions']),(50,500,5425))

    def test_one_scan_early_fan_expectation_is_rejected(self):
        original=case_oracles.cases_for
        def changed(task_id):
            cases=deepcopy(original(task_id))
            if task_id=='CP-013':
                cases[0].steps[0]['expected']['SUPPLY_FAN_RUN']=True
            return cases
        with patch('case_oracles.cases_for',changed):
            errors=case_oracles.validate_all()['errors']
        self.assertEqual(len(errors),1)
        self.assertEqual((errors[0]['task_id'],errors[0]['case_id'],errors[0]['tick']),('CP-013','T01',2999))


if __name__=='__main__':unittest.main()
