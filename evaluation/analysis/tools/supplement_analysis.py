"""Paired resource ratios and task-clustered outcome associations."""
import json
import hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.multitest import multipletests
from analyze_results import M, SEED, RESAMPLES, bootstrap_delta

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'evaluation/analysis/data'


def sign_permutation(d,seed):
    """Two-sided within-task label swap; exact for <=16 nonzero pairs."""
    d=np.round(np.asarray(d,float),12)
    d=d[d!=0]
    if not len(d):return 1.,'exact',1
    observed=abs(d.sum())
    if len(d)<=16:
        signs=2*((np.arange(2**len(d))[:,None]>>np.arange(len(d)))&1)-1
        perm=signs@d
        return float(np.mean(abs(perm)>=observed-1e-10)),'exact',len(perm)
    rng=np.random.default_rng(seed)
    signs=rng.choice([-1,1],(19999,len(d)))
    perm=signs@d
    return float((1+(abs(perm)>=observed-1e-10).sum())/20000),'Monte Carlo',19999


def main():
    data=json.loads((OUT/'results.json').read_text())
    t=pd.DataFrame(data['tasks']);r=pd.read_csv(OUT/'resource_tasks.csv')
    rows=[];seed=SEED+10000
    for platform in ['codesys','tia-portal']:
        for model in ['gpt-6.1-sol','deepseek-v4-pro','kimi-k3.1-pro']:
            a=r[(r.harness==M[1])&(r.information=='hidden')&(r.platform==platform)&(r.model==model)].set_index('task_id').sort_index()
            b=r[(r.harness==M[2])&(r.information=='answered')&(r.platform==platform)&(r.model==model)].set_index('task_id').loc[a.index]
            for metric in ['allocated_seconds','tokens']:
                seed+=1;rng=np.random.default_rng(seed)
                keep=(a.calls>0)&(b.calls>0)
                if metric=='tokens':
                    keep &= a.usage_complete&b.usage_complete
                    av=a.input_tokens+a.output_tokens;bv=b.input_tokens+b.output_tokens
                else:av=a[metric];bv=b[metric]
                keep &= av.notna()&bv.notna()&(av>0)&(bv>0)
                d=np.log(bv[keep].to_numpy()/av[keep].to_numpy())
                groups=a.loc[keep,'collection'].to_numpy()
                draws=np.concatenate([rng.choice(d[groups==c],(RESAMPLES,int((groups==c).sum())),replace=True)
                                      for c in sorted(set(groups))],axis=1)
                low,high=np.exp(np.quantile(np.median(draws,axis=1),[.025,.975]))
                p,method,perms=sign_permutation(d,seed)
                rows.append(dict(platform=platform,model=model,metric=metric,n=len(d),
                                 estimate=float(np.exp(np.median(d))),ci_low=low,ci_high=high,
                                 p_raw=p,test=method,permutations=perms,seed=seed,
                                 task_ids=';'.join(a.index[keep]),
                                 unit='median paired Intent-answered / Compiler-hidden ratio; interval bootstraps tasks',
                                 test_endpoint='mean log ratio under within-task exchangeability'))
            aa=t[(t.harness==M[1])&(t.information=='hidden')&(t.platform==platform)&(t.model==model)].set_index('task_id').sort_index()
            bb=t[(t.harness==M[2])&(t.information=='answered')&(t.platform==platform)&(t.model==model)].set_index('task_id').loc[aa.index]
            seed+=1
            x,y=aa.passed_cases.to_numpy()/10,bb.passed_cases.to_numpy()/10
            low,high=bootstrap_delta(x,y,aa.collection.to_numpy(),seed)
            p,method,perms=sign_permutation(y-x,seed)
            rows.append(dict(platform=platform,model=model,metric='case_fraction',n=len(x),estimate=100*np.mean(y-x),
                             ci_low=low,ci_high=high,p_raw=p,test=method,permutations=perms,seed=seed,
                             task_ids=';'.join(aa.index),unit='paired case-score difference in percentage points',
                             test_endpoint='mean paired case-score difference under within-task exchangeability'))
    pairs=pd.DataFrame(rows)
    for metric,idx in pairs.groupby('metric').groups.items():
        pairs.loc[idx,'p_holm']=multipletests(pairs.loc[idx,'p_raw'],method='holm')[1]
    pairs.to_csv(OUT/'resource_value_pairs.csv',index=False)

    full=t[t.harness!=M[3]].copy()
    settings=[(M[0],'hidden'),(M[0],'visible'),(M[1],'hidden'),(M[1],'visible'),(M[2],'no_answer'),(M[2],'answered')]
    full['setting']=[f'S{settings.index((h,i))}' for h,i in zip(full.harness,full.information)]
    formula='task_pass ~ C(setting) + C(model) + C(platform) + C(collection) + C(difficulty)'
    model=smf.gee(formula,'task_id',full,family=sm.families.Binomial(),cov_struct=sm.cov_struct.Independence())
    fit=model.fit(maxiter=200)
    assert fit.converged
    assert np.linalg.matrix_rank(model.exog)==model.exog.shape[1]
    output=[]
    intervals=fit.conf_int()
    for name,value in fit.params.items():
        output.append(dict(term=name,coefficient=value,robust_se=fit.bse[name],odds_ratio=np.exp(value),
                           ci_low=np.exp(intervals.loc[name,0]),ci_high=np.exp(intervals.loc[name,1]),p_raw=fit.pvalues[name]))
    pd.DataFrame(output).to_csv(OUT/'adjusted_outcomes.csv',index=False)
    manifest=dict(formula=formula,n=len(full),clusters=full.task_id.nunique(),converged=bool(fit.converged),
                  design_rank=int(np.linalg.matrix_rank(model.exog)),working_correlation='independence',
                  covariance='task-clustered robust sandwich; independence working correlation does not assert independent task records',
                  interpretation='exploratory adjusted association; not causal; source families can remain dependent',
                  interval='95% asymptotic robust Wald; five setting coefficients are descriptive simultaneous-model outputs',
                  setting_map={f'S{i}':{'harness':h,'information':info} for i,(h,info) in enumerate(settings)},
                  resource_ratio='collection-stratified paired bootstrap of median log ratio, exponentiated; 10,000 replicates',
                  tests='two-sided paired label-swap; exact <=16 nonzero pairs, otherwise 19,999 draws with plus-one correction; Holm over six contrasts within endpoint',
                  seed=SEED+10000,python_statsmodels=sm.__version__,
                  sources={name:hashlib.sha256((OUT/name).read_bytes()).hexdigest() for name in ['results.json','resource_tasks.csv']})
    (OUT/'adjusted_analysis_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(pairs[['platform','model','metric','n','estimate','ci_low','ci_high','p_holm']].to_string(index=False))
    print('GEE',manifest['n'],manifest['clusters'],manifest['converged'],manifest['working_correlation'])
    print(pd.DataFrame(output).head(6).to_string(index=False))


if __name__=='__main__':main()
