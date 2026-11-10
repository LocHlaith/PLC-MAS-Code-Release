"""Task-level dispersion, paired sensitivity and retained resource accounting.

This analysis does not execute candidates or model calls. Pairing is by task;
cases and scans are never resampled independently. See the analysis README for assumptions.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'evaluation/analysis/data'
SEED = 20261110
RESAMPLES = 10000
M = ['codex-0.166.0', 'codex-st-compile-v1', 'codex-st-intent-v1', 'codex-st-formal-v1']
COLLECTIONS = ['course_public', 'library_primitives', 'process_control']


def wilson(values):
    n = len(values)
    p = np.mean(values)
    z = 1.959963984540054
    d = 1 + z*z/n
    center = (p + z*z/(2*n))/d
    half = z*np.sqrt(p*(1-p)/n + z*z/(4*n*n))/d
    return center-half, center+half


def bootstrap_delta(a, b, groups, seed):
    rng = np.random.default_rng(seed)
    d = np.asarray(b, float)-np.asarray(a, float)
    distribution = np.zeros(RESAMPLES)
    for group in sorted(set(groups)):
        x = d[np.asarray(groups) == group]
        distribution += rng.choice(x, (RESAMPLES, len(x)), replace=True).sum(axis=1)
    return np.quantile(distribution/len(d), [.025, .975])*100


def main():
    data = json.loads((OUT/'results.json').read_text())
    t = pd.DataFrame(data['tasks'])
    t['case_fraction'] = t.passed_cases/10
    rows = []
    for cid, group in t.groupby('condition_id', sort=True):
        for subset in ['all', *COLLECTIONS, 'easy', 'medium', 'hard']:
            s = group if subset == 'all' else group[(group.collection == subset) | (group.difficulty == subset)]
            if s.empty:
                continue
            for metric in ['initial_pass', 'final_pass', 'task_pass', 'case_fraction']:
                x = s[metric].to_numpy(float)
                lo, hi = wilson(x) if metric != 'case_fraction' else (np.nan, np.nan)
                rows.append(dict(condition_id=cid, harness=s.iloc[0].harness, platform=s.iloc[0].platform,
                                 model=s.iloc[0].model, information=s.iloc[0].information,
                                 subset=subset, metric=metric, n=len(s), mean=100*x.mean(),
                                 sd=100*x.std(ddof=1), ci_low=100*lo, ci_high=100*hi,
                                 successes=int(s.passed_cases.sum() if metric=='case_fraction' else x.sum()),
                                 planned_cases=10*len(s), assessed_cases=int((10-s.unassessed_cases).sum()),
                                 conditional_case_rate=100*s.passed_cases.sum()/(10*len(s)-s.unassessed_cases.sum())
                                 if (10*len(s)-s.unassessed_cases.sum()) else np.nan))
    metrics = pd.DataFrame(rows)
    metrics.to_csv(OUT/'metric_statistics.csv', index=False)
    weighting=[]
    for cid,g in t.groupby('condition_id',sort=True):
        for metric in ['initial_pass','final_pass','task_pass','case_fraction']:
            by_collection=g.groupby('collection')[metric].mean()
            weighting.append(dict(condition_id=cid,metric=metric,n=len(g),
                                  collections=';'.join(by_collection.index),
                                  collection_count=len(by_collection),
                                  pooled_mean=100*g[metric].mean(),
                                  collection_macro_mean=100*by_collection.mean()))
    pd.DataFrame(weighting).to_csv(OUT/'collection_weighting.csv',index=False)

    paired = []
    seed = SEED
    for p in data['paired']:
        ma, ia = p['reference'].split('/')
        mb, ib = p['comparison'].split('/')
        base = t[(t.platform==p['platform']) & (t.model==p['model']) & ~t.task_id.isin(p['excluded'])]
        a = base[(base.harness==ma)&(base.information==ia)].set_index('task_id').sort_index()
        b = base[(base.harness==mb)&(base.information==ib)].set_index('task_id').loc[a.index]
        for subset in ['all', *COLLECTIONS]:
            keep = np.ones(len(a), bool) if subset=='all' else a.collection.to_numpy()==subset
            aa, bb = a[keep], b[keep]
            if aa.empty:
                continue
            for metric in ['initial_pass', 'task_pass', 'case_fraction']:
                x,y=aa[metric].to_numpy(float),bb[metric].to_numpy(float)
                seed += 1
                lo, hi = bootstrap_delta(x, y, aa.collection.to_numpy(), seed)
                gain, loss = int(((x==0)&(y==1)).sum()), int(((x==1)&(y==0)).sum())
                raw_p = binomtest(gain, gain+loss, .5).pvalue if gain+loss and metric!='case_fraction' else (1.0 if metric!='case_fraction' else np.nan)
                # Leave one primary behavior family out; descriptive, not a CI.
                group_effects = [100*np.mean((y-x)[aa.family.to_numpy()!=g]) for g in aa.family.unique()
                                 if np.any(aa.family.to_numpy()!=g)]
                common = (aa.unassessed_cases.to_numpy()==0)&(bb.unassessed_cases.to_numpy()==0)
                paired.append(dict(contrast=p['contrast'], platform=p['platform'], model=p['model'],
                                   reference=p['reference'], comparison=p['comparison'], subset=subset,
                                   metric=metric, n=len(aa), delta=100*np.mean(y-x), ci_low=lo, ci_high=hi,
                                   sd_difference=100*np.std(y-x,ddof=1), gain=gain, loss=loss, p_raw=raw_p,
                                   n_families=aa.family.nunique(), family_leave_one_min=min(group_effects,default=np.nan),
                                   family_leave_one_max=max(group_effects,default=np.nan),
                                   common_assessed_n=int(common.sum()),
                                   common_assessed_task_ids=';'.join(aa.index[common]),
                                   common_assessed_delta=100*np.mean((y-x)[common]) if common.any() else np.nan,
                                   excluded=';'.join(p['excluded']), seed=seed, resamples=RESAMPLES))
    pairs = pd.DataFrame(paired)
    pairs['p_holm'] = np.nan
    # Exploratory primary binary comparisons only: each contrast/endpoint is one family.
    for _, idx in pairs[(pairs.subset=='all') & (pairs.metric!='case_fraction')].groupby(['contrast','metric']).groups.items():
        order = pairs.loc[idx].sort_values('p_raw').index
        adjusted = np.maximum.accumulate(pairs.loc[order,'p_raw'].to_numpy() * np.arange(len(order),0,-1))
        pairs.loc[order,'p_holm'] = np.minimum(1,adjusted)
    pairs.to_csv(OUT/'paired_statistics.csv',index=False)

    resources=[]; invocations=[]; sources={}
    for row in t.to_dict('records'):
        path=ROOT/row['generation_source']
        sources[row['generation_source']]=hashlib.sha256(path.read_bytes()).hexdigest()
        g=json.loads(path.read_text(encoding='utf8'))
        calls=[]
        if g.get('planning'):
            calls.append(('planner',g['planning'],bool(g['planning'].get('reused_from'))))
        calls.extend(('coder', a.get('generation',{}),False) for a in g['attempts'])
        total={'input_tokens':0,'cached_input_tokens':0,'output_tokens':0}
        complete=True
        for k,(role,call,reused) in enumerate(calls):
            usage=call.get('usage')
            complete &= usage is not None
            for field in total:
                total[field] += (usage or {}).get(field,0)
            invocations.append(dict(condition_id=row['condition_id'],task_id=row['task_id'],role=role,
                                    index=k,reused=reused,usage_available=usage is not None,
                                    elapsed_seconds=call.get('process',{}).get('elapsed_seconds'),
                                    **{field:(usage or {}).get(field) for field in total}))
        planner=g.get('planning',{}).get('process',{}).get('elapsed_seconds',0) or 0
        reused=bool(g.get('planning',{}).get('reused_from'))
        elapsed=g.get('elapsed_seconds')
        resources.append(dict(condition_id=row['condition_id'],task_id=row['task_id'],harness=row['harness'],
                              platform=row['platform'],model=row['model'],information=row['information'],
                              collection=row['collection'],task_pass=row['task_pass'],status=g['status'],
                              calls=len(calls),measured_calls=sum(c.get('usage') is not None for _,c,_ in calls),
                              usage_complete=complete and bool(calls),**total,
                              retained_seconds=elapsed,
                              allocated_seconds=elapsed+planner if reused and elapsed is not None else elapsed,
                              reused_planner_seconds=planner if reused else 0,
                              timing_definition='retained generation/compile elapsed plus reused planning process when allocated',
                              scope='generation including planning and coding; excludes private tests and formal work'))
    resources=pd.DataFrame(resources)
    resources.to_csv(OUT/'resource_tasks.csv',index=False)
    pd.DataFrame(invocations).to_csv(OUT/'resource_invocations.csv',index=False)
    summary=[]
    for cid,g in resources.groupby('condition_id'):
        c=next(c for c in data['conditions'] if c['condition_id']==cid)
        totals=g[['input_tokens','cached_input_tokens','output_tokens']].sum().astype(int).to_dict()
        assert totals == {k:c['token_usage'][k] for k in totals}, (cid,totals,c['token_usage'])
        item=dict(condition_id=cid,harness=c['harness'],model=c['model'],platform=c['platform'],information=c['information'],
                  n=len(g),task_successes=c['task_pass'],calls=int(g.calls.sum()),measured_calls=int(g.measured_calls.sum()),**totals)
        for col in ['allocated_seconds','retained_seconds','input_tokens','output_tokens']:
            vals=g.loc[g.calls>0,col].dropna()
            item.update({col+'_'+name:float(value) for name,value in zip(['q25','median','q75'],np.quantile(vals,[.25,.5,.75]))})
        summary.append(item)
    pd.DataFrame(summary).to_csv(OUT/'resource_statistics.csv',index=False)
    # Export exact task-level means and dispersion for the article's supplement.
    for platform in ['codesys','tia-portal']:
        lines=[]
        for c in [x for x in data['conditions'] if x['platform']==platform and x['harness']!=M[3]]:
            q=metrics[(metrics.condition_id==c['condition_id'])&(metrics.subset=='all')].set_index('metric')
            short=['Baseline','Compiler','Intent'][M.index(c['harness'])]
            model={'gpt-6.1-sol':'GPT','deepseek-v4-pro':'DeepSeek','kimi-k3.1-pro':'Kimi'}[c['model']]
            info={'hidden':'Hidden','visible':'Visible','no_answer':'Unanswered','answered':'Answered'}[c['information']]
            fields=[f"${q.loc[m,'mean']:.1f} \\pm {q.loc[m,'sd']:.1f}$" for m in ['initial_pass','task_pass','case_fraction']]
            lines.append(' & '.join([short,info,model,*fields])+r' \\')
        (ROOT/f'evaluation/analysis/generated/dispersion-{platform}.tex').write_text('\n'.join(lines)+'\n',encoding='utf8')
    manifest=dict(seed=SEED,resamples=RESAMPLES,unit='task',stratification='collection; fixed 20:15:15 composition',
                  intervals='Wilson working-binomial intervals for binary proportions; percentile paired task bootstrap for differences',
                  dispersion='sample SD across tasks (ddof=1); not standard error or repeat-generation SD',
                  inference='exploratory convenience-task analysis; exchangeability within collection is a working assumption',
                  dependence='all cases stay within tasks; source-family leave-one-out range is descriptive sensitivity',
                  multiplicity='Holm within contrast x endpoint, full-population binary contrasts only; no subgroup testing',
                  accounting='allocated planner counted in each condition; executed pair excludes reused planner',
                  collection_weighting='pooled task mean and equal-collection macro mean exported separately',
                  known_limits='one retained generation per condition; family labels do not capture all source dependence',
                  sources=sources,metrics=len(metrics),paired_rows=len(pairs),resource_tasks=len(resources),
                  resource_calls=len(invocations),resource_calls_with_usage=sum(x['usage_available'] for x in invocations))
    (OUT/'analysis_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8')
    print({k:v for k,v in manifest.items() if k!='sources'})


if __name__=='__main__':
    main()
