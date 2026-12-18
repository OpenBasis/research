# How the Study 1 calculations work

Start in the directory containing this file. The [reader check](verify.py) tests the published numbers using distributed data. The checks below exercise the original software and redraw both figures. Recalculating the historical strategy from its source observations requires additional files listed at the end.

## Follow a dollar through the model

| Step | Source | What to inspect |
| --- | --- | --- |
| Choose the observation available at each hour | [Source register](inputs/registry/sources.json), [refreshed registry](inputs/registry/registry.yaml), [event decisions](inputs/registry/census.json), [loaders](inputs/control/study/engine/data_io.py), [panel](inputs/control/study/engine/panel.py) | Funding and spot timestamps, absence of observations, lagged inputs, reserve rates, daily capacity estimates and their age |
| Set exposure and account for cash | [Rules](inputs/control/frozen_rules/rules.json), [parameter mapping](inputs/control/study/engine/rules.py), [runner](inputs/control/study/engine/runner.py), [hourly engine](inputs/control/study/engine/core.py) | How the portfolio changes its spot holdings, shorts, margin, transfers and reserve in each hour |
| Check the resulting equity | [Balance revaluation](inputs/control/study/engine/accounting.py), [comparison and ledger](code/diagnostics.py), [return metrics](inputs/control/study/engine/metrics.py) | Agreement between balances and cash flows. The reserve comparator compounds its hourly rate from the same initial capital |
| Examine the extra period | [Exposure check](code/checks/exposure.py), [source check](code/checks/sources.py), [additional checks](code/checks/supplementary.py) | Staking units without a matching short, repeated trades, notice timing, reserve liquidity and transfers |
| Test alternative paths | [Scenario definitions](inputs/control/study/engine/scenarios.py), [resampling](inputs/control/study/engine/bootstrap.py), [historical driver](inputs/control/study/scripts/run_all.py) | Stress scenarios, matched histories, reserve comparisons and halts |
| Read the outputs | [Build sequence](code/build.py), [chart code](code/figures.py), [public report](results/REPORT.md) | The build creates separate control and updated work trees. It adjusts descriptive text for the refreshed transfer sample in a copy of the historical driver. The same engine and rules process both windows |

The control is the earlier V1 study. Its configuration, source comments, test names, review references and [original report generator](inputs/control/study/scripts/make_report.py) describe that historical work. Study 1 uses the [sealed design](DESIGN.md). The [Study 1 renderer](code/render.py) retains the historical draft captions and internal paths so its calculations can be inspected exactly as run. Some referenced files are withheld. Use the public report for the released text.

## Run the available software tests

The recorded environment used CPython 3.13.15 on macOS arm64. [Twenty versions](inputs/control/requirements.lock) are pinned. Other platforms can differ in package availability, floating-point results and font rendering. Use a shell with a fresh temporary directory outside the checkout. Set up the environment once. Installing the packages requires a package source.

```sh
work="$(mktemp -d)"
python3.13 -m venv "$work/venv"
py="$work/venv/bin/python"
"$py" -m pip install -r inputs/control/requirements.lock
export TZ=UTC PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
export STUDY_NO_NUMBA=0 NUMBA_CACHE_DIR="$work/numba"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1
export MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 NUMEXPR_NUM_THREADS=1
```

These commands run offline. The collector tests simulate requests and may print a capture message from a fixture.

```sh
"$py" -m unittest discover -s inputs/tools -q
"$py" -m pytest -p no:cacheprovider -q -rs inputs/control/study/tests
```

In a source-only copy, 23 collector tests and 33 engine tests passed. Five engine tests skipped because the archived raw series and processed panel were absent. Those are three checks of how truncating later observations affects earlier results, one historical balance bound and one registry test. The synthetic cases cover trading behavior, units, reconciliation, deterministic execution and several risk controls. They do not establish the accuracy of the archived observations.

## Regenerate both figures

Continue in the same shell. Copy only the two distributed equity series to the temporary folder. The plotting script writes there, leaving the published images untouched.

```sh
export MPLCONFIGDIR="$work/mpl" MPLBACKEND=Agg SOURCE_DATE_EPOCH=0
mkdir -p "$work/plot/results/tables"
cp results/tables/nav_series_2m.npy results/tables/floor_nav_series_2m.npy "$work/plot/results/tables/"
"$py" -B code/figures.py "$work/plot"
cmp results/figures/one-dollar.png "$work/plot/results/figures/one-dollar.png"
cmp results/figures/extension.png "$work/plot/results/figures/extension.png"
```

Each `cmp` returns zero for identical bytes. Both files matched in the recorded environment. The first chart divides both series by $2 million. The second measures each series from its own value at the 28,383rd observation, 17 September 2026 at 14:00 UTC.

## What the complete historical build requires

The original computational files in `code/`, the included V1 engine, tests, scripts, registries, dependency files and collector scripts here retain their recorded bytes. The distribution omits inputs and private review materials. [Publication notes](PUBLICATION-NOTES.md) describe these differences. The [input index](inputs/inputs.json) names all 659 original input files by path relative to `inputs/` and records their SHA-256 values. Reading an index does not supply those bytes.

1. **Core.** The [builder](code/build.py) requires the sealed design, the original index and the exact files in it. These include V1 raw, processed and reference files, the refreshed responses and normalization records, the October transfer links, checks and internal procedural records. It verifies the hashes and exact file set before running either calculation. Only the matching archive can satisfy that test. The [collection scripts](inputs/tools/) show requests and normalization. Fresh responses may differ or omit historical records. They cannot recreate study-specific decisions or private records.
2. **Completion.** The [revision check](code/checks/revision.py) additionally reads the original Round 1 receipt, submitted hashes, source clock and verdict under `audit/round-1/`, plus every `audit-evidence/` file named in that receipt. A redacted verdict will fail this comparison.
3. **Comparison.** The original `--compare` option requires the matching historical `result_hashes.json` and its complete `results/` tree, including draft text. Publication checksums describe a different file set.

For reference, the original command was `python -B code/build.py NEW_DIRECTORY --compare`, with a new destination outside the original research tree. It cannot complete in this distribution. The published arithmetic checks, offline fixtures and figure comparisons each establish a narrower result.
