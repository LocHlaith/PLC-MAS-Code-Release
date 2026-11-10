# Statistical reconstruction

The scripts recompute the article's statistics from retained task records. `data/results.json` contains condition, task, clarification and formal records. Its generation locators refer to compact receipts in `evaluation/evidence/tasks/`. Candidate bytes and functional summaries are indexed separately in `evaluation/evidence/index.json`. Original source hashes remain available for provenance.

```powershell
py -3 -B evaluation/analysis/tools/analyze_results.py
py -3 -B evaluation/analysis/tools/supplement_analysis.py
py -3 -B evaluation/analysis/tools/validate_analysis.py
```

Use Python 3.10 or later with NumPy, pandas, SciPy and statsmodels. The first command computes task-level dispersion, paired effects, denominator sensitivities and retained resource accounting. The second adds paired resource ratios, permutation tests and a task-clustered binomial GEE. The third cross-checks Wilson intervals, binary SD, McNemar calculations, multiplicity correction and receipt accounting against independent library calculations.

The task is the resampling unit. All cases remain within their task, and paired observations retain their task identity. Bootstrap draws are stratified by collection with the 20:15:15 mixture preserved, using 10,000 samples and the stored seeds. Wilson intervals describe binary means under the stated working model. Sample SD describes observed across-task heterogeneity; it is not uncertainty across fresh model generations.

McNemar tests use gain/loss discordances. Holm correction is applied within the declared contrast and endpoint family. Resource tests use paired log ratios; plotted resource estimates are median ratios. GEE associations use task clusters and robust covariance. These exploratory analyses use a convenience task collection with related sources and one retained generation per condition.

Input tokens already include cached input. Allocated Intent usage includes the reused planner in each condition; executed pair accounting counts it once. Allocated time adds the reused planner's duration to retained answered-condition time and is an accounting estimate. `pricing.json` describes the dated tariff scenarios; token/time measurements and monetary conversion are distinct.

`metric_statistics.csv`, `paired_statistics.csv`, `resource_statistics.csv`, `resource_value_pairs.csv` and `adjusted_outcomes.csv` contain the main numerical outputs. The remaining figure-input JSON files preserve plotted data and display metadata. No provider, compiler, simulator or verifier is invoked by these scripts.
