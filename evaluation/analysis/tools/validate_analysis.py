"""Cross-check reported statistics against independent library calculations."""
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint
from statsmodels.stats.contingency_tables import mcnemar
from statsmodels.stats.multitest import multipletests

HERE=Path(__file__).resolve().parents[1]
D=HERE/'data'


def main():
    metrics=pd.read_csv(D/'metric_statistics.csv')
    binary=metrics[metrics.metric!='case_fraction']
    expected=np.array([proportion_confint(int(r.successes),int(r.n),alpha=.05,method='wilson') for r in binary.itertuples()])*100
    error=np.max(np.abs(expected-binary[['ci_low','ci_high']].to_numpy()))
    assert error<1e-10
    expected_sd=100*np.sqrt(binary.n*(binary['mean']/100)*(1-binary['mean']/100)/(binary.n-1))
    assert np.allclose(expected_sd,binary.sd,atol=1e-8)
    pairs=pd.read_csv(D/'paired_statistics.csv')
    tested=pairs[(pairs.subset=='all')&(pairs.metric!='case_fraction')]
    for row in tested.itertuples():
        reference=mcnemar([[0,int(row.loss)],[int(row.gain),0]],exact=True).pvalue
        assert abs(reference-row.p_raw)<1e-10
    for _,g in tested.groupby(['contrast','metric']):
        assert np.allclose(multipletests(g.p_raw,method='holm')[1],g.p_holm)
    for row in pairs.itertuples():
        ids=[] if pd.isna(row.common_assessed_task_ids) else row.common_assessed_task_ids.split(';')
        assert len(ids)==row.common_assessed_n
        assert row.ci_low<=row.delta+1e-10 and row.ci_high>=row.delta-1e-10
    resources=pd.read_csv(D/'resource_invocations.csv')
    have=resources[resources.usage_available]
    assert (have.cached_input_tokens<=have.input_tokens).all()
    gpt=have[have.condition_id.str.contains('gpt-6.1-sol')]
    assert gpt.input_tokens.max()<=272000
    assert len(resources)==2623 and len(have)==2622
    record=dict(wilson_rows=len(binary),maximum_wilson_error_pp=float(error),
                sd_formula_crosscheck=True,mcnemar_exact_rows=len(tested),holm_families=len(tested.groupby(['contrast','metric'])),
                common_assessed_membership_rows=len(pairs),resource_calls=len(resources),usage_coverage=len(have),
                gpt_largest_input=int(gpt.input_tokens.max()),cached_input_contained=True,
                sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [D/'metric_statistics.csv',D/'paired_statistics.csv',D/'resource_invocations.csv']})
    (HERE/'qa/analysis-validation.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({k:v for k,v in record.items() if k!='sources'},indent=2))


if __name__=='__main__':main()
