# Study 1 · Data and reproduction

The study runs from 23 June 2023 at 00:00 through 14 December 2026 at 23:00 UTC. The warm-up begins on 12 May 2023. All 30,504 portfolio hours count, including hours with missing observations. See the [coverage record](inputs/checks/capture.json) and [data appendix](results/DATA_APPENDIX.md).

## What can I check?

| Task | Files needed | Available here |
| --- | --- | --- |
| Verify file integrity and published arithmetic | [Checksums](SHA256SUMS), derived portfolio values, path and stress tables | Yes. Run [the offline check](verification/README.md) |
| Compare the two submitted revisions against the archived reviewer hashes | [Review manifests](audit/README.md) | Yes. Run `python3 -I -B audit/checks/compare.py` |
| Regenerate the figures and exercise the available software tests | [Original code and version pins](SOURCE.md), two distributed equity arrays | Yes, with the documented dependencies. Five historical tests require missing inputs |
| Recompute historical positions from the original observations | Complete control archive, recorded source replies and the sealed set of inputs | Partial access. Some source series are public. The complete frozen archive is withheld |
| Repeat the original review checks on unmodified private evidence | Original review records and work directories | No. This publication supplies labeled copies and hash comparisons |

## Trace the observations

The [source register](inputs/registry/sources.json) describes each series. The [request table](data/REQUESTS.csv) gives the original request group and row number, method, endpoint, available parameters, timestamp, status, byte count and response hash. Look up a downloaded file by its original path in [the sealed inventory](inputs/inputs.json). Paths in historical records refer to the original working tree. See [the publication record](data/RECORD.csv) for availability and changed paths.

| Series | Source and timing | Qualification |
| --- | --- | --- |
| D1 | Hyperliquid hourly funding and premium. Floor each payment timestamp to the settlement hour | Three missing hours for each asset. The model retains the gaps under its fixed rules |
| D2 | Coinbase Exchange ETH-USD and BTC-USD hourly candles. Use the prior candle close | Reference prices only. No execution on Coinbase is assumed |
| D3 | Hyperliquid hourly candles for validation | Compare overlapping hours only. See [mark diagnostics](results/DATA_APPENDIX.md) |
| D4, D5 | Hyperliquid daily depth and USD open interest, available from the next UTC day | Both stop on 3 April 2026. Carried observations constrain modeled slippage and size throughout the added period |
| D6 | DefiLlama Aave v3 Arbitrum USDC.e and native USDC, strictly prior yield | The baseline compounds the generic APY field. Study 0 used the base rate as simple APR |
| D7, D9 | DefiLlama stETH, sUSDe and sDAI, strictly prior observation | Proxy yields. Comparisons use their actual common histories |
| D8 | FRED DTB3 with a publication lag | A modeled 91-day Treasury bill proxy. Missing observations do not create a new rate |
| D10 | Historical USDC transfer evidence and added Arbitrum and Hyperliquid observations | [Timing summaries](results/validation/timing_seconds.json) are available. Individual credit records and transaction parameters are withheld |
| D11 | Venue metadata, rules, fees, margin and liquidation documents | Capture-date evidence cannot establish earlier execution terms |

The four main request logs contain 496 responses and three Treasury timeouts. A separate request recovered an additional incident record. The combined table therefore has 500 rows, including three unsuccessful attempts. The [additional acquisition checks](inputs/checks/support_replay.json) and [incident decisions](inputs/registry/census.json) give context. An earlier set of 12 failed requests is accounted for separately in the private source checks. It supplied no observations.

### Checking a capture

1. Read the recorded request and the relevant [collection code](inputs/tools/). Use the endpoint, method, original time boundaries and available body, including the prior observation needed by the policy. The public request table omits headers and withholds individual D10 request bodies. Time is the recorded UTC retrieval or request time where available.
2. Save any new response in a separate location. Compare its byte count and SHA-256 with the original request row before converting or parsing it. Raw replies can extend beyond the cutoff. The [data checks](code/checks/sources.py) explain how the windows are enforced.
3. A mismatch establishes that the bytes differ. Review source revisions, retention and formatting before drawing conclusions. A later retrieval cannot replace an original pin for an exact replay.
4. The original builder requires the complete input index and archival review evidence. Consult [the full list of requirements](SOURCE.md#what-the-complete-historical-build-requires) before attempting a reconstruction. The public package provides an alternate way to check the published arithmetic without any new downloads.

### Inspecting reserves and risk

The [request flags](verification/reserve-requests.csv) retain the hour, prior snapshot time, requested amount and original comparison flag for the $2 million portfolio during the added period. Two of 222 requests exceeded the prior pool snapshot. The underlying pool history is withheld. The flags let readers count exceedances but do not establish withdrawal capacity.

The [recorded outcomes](results/tables/stress_battery.csv) cover 672 conditional scenarios. The [1,000 paired paths](results/tables/bootstrap_paths.csv) are a separate exercise. Neither provides a real-world event probability. For the assumptions and sources of uncertainty, read the [full report](results/REPORT.md).
