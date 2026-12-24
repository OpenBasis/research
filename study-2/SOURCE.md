# Source code and scope of reproduction

Use the [offline check](verification/README.md) to verify the reported arithmetic. This directory also preserves the exact study-specific implementation so readers can inspect how OpenBasis changed the baseline, how the model handled constraints and how the tables were calculated.

## Source identity

The private submission used revision `21e72e5d4a42d9ffbc4671cdab278ca076bded1d`. The [design](DESIGN.md) and [seal record](SEAL.md) are unchanged. The [source inventory](data/source.csv) lists all 32 tracked files with their original sizes, SHA-256 digests, release locations and treatment. The published tree places the 17 submitted Python modules in [code](code/) and the input and environment records in [code/reference](code/reference/). Internal working documents remain under separate custody. Read the [publication notes](PUBLICATION-NOTES.md) for the scope of the export.

The [8,769-product inventory](data/products.json) has SHA-256 `2a688d5966368daed999528a206a0def811a765754751744106ee73aa4257664`. It binds the reviewed reporting version, including corrections to the halt and transfer summaries before submission. The [review account](audit/README.md) explains the findings and their treatment. The public verifier and readable CSV extracts were prepared after review.

## Follow a trade through the code

| Step | Where to look |
| --- | --- |
| Verify the control | [build.py](code/build.py) checks the inherited register, runtime and design. [experiment.py](code/experiment.py) compares arm A with the registered trajectories before running variants. [A.json](verification/A.json) summarizes the comparison. |
| Construct the hourly loop | [compose.py](code/compose.py) reads the pinned Study 1 engine and inserts the new logic. See the [resulting loop](code/generated/operated.py) and [line-by-line changes](code/generated/operated.diff) from line 77 of the original core. |
| Decide whether to trade | [policy.py](code/policy.py) tracks reward units, unresolved orders, backing, price impact, margin and the eligible daily attempt. [fixtures.py](code/fixtures.py) defines synthetic boundary checks. [fixtures.json](verification/fixtures.json) lists 82 checks. |
| Reconcile the holdings | [ledger.py](code/ledger.py) reconstructs postings from recorded positions, marks, transfers and executions. [capture.py](code/capture.py) saves case records and [crosscheck.py](code/crosscheck.py) checks execution rules against them. |
| Set up the comparisons | [cases.py](code/cases.py) specifies historical, stress and resampled cases. [historical.py](code/historical.py) aligns the historical rates, comparator windows and calendar periods. |
| Form the decision | [measure.py](code/measure.py) reads recorded cases. [delay.py](code/delay.py) pairs transfer exercises. [summarize.py](code/summarize.py) forms the distributions and contrasts. [criteria.py](code/criteria.py) applies the tests. |
| Inspect edge cases | [backing.py](code/backing.py) examines cases flagged at the close. It does not cover every possible transient crossing. [reporting_tests.py](code/reporting_tests.py) checks the reporting logic on synthetic examples. |

## Running the source

The offline verifier requires only Python 3.10 or newer. An optional, separate check of the reporting logic uses NumPy. With NumPy 2.2.6 available, run this command from the study directory.

```sh
python3 -I -B code/reporting_tests.py
```

The test exercises first-hour outages, re-armed halts, drawdown windows and transfer pairing using invented examples. It runs without the market panel.

A full replay uses [rebuild.py](code/rebuild.py). Its original working layout had DESIGN.md beside the Python files and the reference directory. The simulation uses CPython 3.13.15 on macOS arm64 with [20 locked dependencies](code/reference/requirements.lock), including NumPy 2.2.6 and Numba 0.61.2. The [environment record](code/reference/environment.json) gives the precise interpreter digest. The build checks these identities before using the inherited engine.

The missing prerequisite is the verified Stage A directory. That directory contained the 829-file Study 1 reference export, its inventory and the isolated replay including 88 refreshed files and 76 registered results. The [reference register](code/reference/original-register.csv) and [input hashes](code/reference/inputs.json) identify the original bytes. The records include paths within those historical archives. A fresh data pull cannot substitute for them. The [public Study 1 code](https://github.com/OpenBasis/research/tree/1df23527c27a63e89cb7514137a9ece0d5743034/study-1/code) supplies context for the inherited engine. The published studies alone cannot recreate that private directory.

## Rights

OpenBasis Research code is available under the [Apache License 2.0](LICENSE). The [notice](NOTICE) identifies the copyright holder and terms. The generated hourly loop incorporates the Study 1 core with the Study 2 changes shown in the accompanying difference file. Source providers retain their respective rights.
