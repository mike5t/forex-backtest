# Liquidity Sweep MSS FVG: can the inputs be tuned into an edge?

The fixed-input study in [`LIQUIDITY-SWEEP.md`](LIQUIDITY-SWEEP.md) ran the Pine script at the values it was written with and found no edge: **the optimiser was pinned, so nothing was fitted.** This study asks the next question - is there a combination of the script's own four inputs that does have an edge - and answers it out of sample, one calendar year at a time, newest first.

**Status:** complete: 2026, 2025, 2024, 2023, 2022, 2021, 2020, 2019, 2018, 2017, 2016, 2015 (newest first). Rebuilt 2026-12-06 17:25 UTC.

## Headline, newest year first

Out-of-sample only: parameters are chosen on the 28-day training block and then traded untouched on the following unseen week. Each year starts again at the configured 1,000,000 of quote currency, so years are independent measurements. "Fixed" is the Pine-default run on the identical windows.

| year | pair | timeframe | fixed OOS | tuned OOS | delta | tuned PF | tuned win | tuned trades | tuned max DD | beats fixed? |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 2026 | GBPUSD | M15 | +0.36% | **-0.64%** | -1.00 pp | 0.74 | 26.8% | 168 | -0.98% | no |
| 2026 | GBPUSD | H1 | +0.08% | **-0.39%** | -0.47 pp | 0.74 | 28.6% | 56 | -0.67% | no |
| 2026 | USDJPY | M15 | -0.37% | **-29.93%** | -29.57 pp | 0.89 | 36.2% | 163 | -56.29% | no |
| 2026 | USDJPY | H1 | -52.81% | **-50.91%** | +1.90 pp | 0.35 | 38.1% | 21 | -52.74% | yes |
| 2025 | GBPUSD | M15 | +0.18% | **-0.05%** | -0.23 pp | 0.98 | 31.7% | 218 | -0.68% | no |
| 2025 | GBPUSD | H1 | +0.10% | **-0.11%** | -0.20 pp | 0.92 | 37.5% | 48 | -0.38% | no |
| 2025 | USDJPY | M15 | -56.87% | **+89.00%** | +145.87 pp | 1.25 | 41.6% | 190 | -41.36% | yes |
| 2025 | USDJPY | H1 | -58.57% | **-58.57%** | +0.00 pp | 0.30 | 28.6% | 14 | -59.69% | yes |
| 2024 | GBPUSD | M15 | -0.63% | **-0.60%** | +0.02 pp | 0.76 | 33.3% | 177 | -0.92% | yes |
| 2024 | GBPUSD | H1 | -0.36% | **-0.30%** | +0.07 pp | 0.72 | 38.0% | 50 | -0.66% | yes |
| 2024 | USDJPY | M15 | -56.30% | **-53.51%** | +2.79 pp | 0.14 | 7.1% | 14 | -55.89% | yes |
| 2024 | USDJPY | H1 | -55.29% | **-51.68%** | +3.62 pp | 0.68 | 43.2% | 37 | -62.31% | yes |
| 2023 | GBPUSD | M15 | +0.04% | **-0.47%** | -0.51 pp | 0.86 | 30.7% | 199 | -0.98% | no |
| 2023 | GBPUSD | H1 | +0.88% | **+1.21%** | +0.33 pp | 2.04 | 51.9% | 54 | -0.22% | yes |
| 2023 | USDJPY | M15 | -52.97% | **-53.10%** | -0.13 pp | 0.83 | 36.7% | 139 | -66.13% | no |
| 2023 | USDJPY | H1 | +13.21% | **+9.79%** | -3.42 pp | 1.05 | 37.0% | 54 | -44.52% | no |
| 2022 | GBPUSD | M15 | -0.40% | **-0.38%** | +0.02 pp | 0.91 | 33.7% | 190 | -1.04% | yes |
| 2022 | GBPUSD | H1 | +0.46% | **+0.58%** | +0.13 pp | 1.36 | 40.4% | 52 | -0.52% | yes |
| 2022 | USDJPY | M15 | -61.19% | **-58.49%** | +2.70 pp | 0.76 | 33.8% | 133 | -61.43% | yes |
| 2022 | USDJPY | H1 | +70.78% | **+87.04%** | +16.26 pp | 1.75 | 48.9% | 45 | -18.84% | yes |
| 2021 | GBPUSD | M15 | -0.63% | **-0.76%** | -0.13 pp | 0.78 | 28.0% | 214 | -0.92% | no |
| 2021 | GBPUSD | H1 | +0.34% | **-0.11%** | -0.45 pp | 0.93 | 39.0% | 59 | -0.50% | no |
| 2021 | USDJPY | M15 | -0.51% | **-26.64%** | -26.13 pp | 0.86 | 37.3% | 204 | -44.00% | no |
| 2021 | USDJPY | H1 | -23.56% | **-42.90%** | -19.34 pp | 0.60 | 35.5% | 62 | -50.55% | no |
| 2020 | GBPUSD | M15 | -0.49% | **-0.64%** | -0.15 pp | 0.85 | 33.2% | 202 | -1.13% | no |
| 2020 | GBPUSD | H1 | -0.24% | **-0.57%** | -0.33 pp | 0.70 | 37.2% | 43 | -1.04% | no |
| 2020 | USDJPY | M15 | -0.78% | **+9.81%** | +10.59 pp | 1.05 | 38.5% | 174 | -30.58% | yes |
| 2020 | USDJPY | H1 | +30.04% | **+5.88%** | -24.16 pp | 1.06 | 43.5% | 46 | -28.58% | no |
| 2019 | GBPUSD | M15 | -0.37% | **-0.66%** | -0.30 pp | 0.77 | 34.4% | 183 | -0.81% | no |
| 2019 | GBPUSD | H1 | +0.01% | **+0.99%** | +0.98 pp | 1.79 | 53.7% | 54 | -0.42% | yes |
| 2019 | USDJPY | M15 | -7.07% | **+5.93%** | +12.99 pp | 1.04 | 38.3% | 175 | -26.83% | yes |
| 2019 | USDJPY | H1 | +6.63% | **-8.33%** | -14.96 pp | 0.86 | 34.0% | 53 | -22.62% | no |
| 2018 | GBPUSD | M15 | +0.28% | **-0.69%** | -0.96 pp | 0.77 | 31.1% | 167 | -1.13% | no |
| 2018 | GBPUSD | H1 | -0.31% | **+0.19%** | +0.50 pp | 1.12 | 41.8% | 55 | -0.58% | yes |
| 2018 | USDJPY | M15 | -14.06% | **-65.56%** | -51.50 pp | 0.61 | 34.3% | 105 | -70.24% | no |
| 2018 | USDJPY | H1 | +16.43% | **-12.37%** | -28.80 pp | 0.87 | 42.2% | 45 | -47.66% | no |
| 2017 | GBPUSD | M15 | -0.96% | **+0.42%** | +1.38 pp | 1.15 | 38.6% | 197 | -0.64% | yes |
| 2017 | GBPUSD | H1 | -0.60% | **-0.15%** | +0.45 pp | 0.87 | 38.3% | 47 | -0.36% | yes |
| 2017 | USDJPY | M15 | -40.00% | **-65.61%** | -25.61 pp | 0.71 | 30.2% | 126 | -72.59% | no |
| 2017 | USDJPY | H1 | -31.32% | **-30.21%** | +1.10 pp | 0.78 | 40.4% | 57 | -48.83% | yes |
| 2016 | GBPUSD | M15 | -0.16% | **+0.21%** | +0.37 pp | 1.05 | 40.2% | 189 | -0.55% | yes |
| 2016 | GBPUSD | H1 | -0.35% | **+0.12%** | +0.47 pp | 1.06 | 38.2% | 55 | -0.68% | yes |
| 2016 | USDJPY | M15 | -42.60% | **-67.41%** | -24.81 pp | 0.57 | 34.7% | 75 | -70.27% | no |
| 2016 | USDJPY | H1 | +14.30% | **-70.23%** | -84.53 pp | 0.44 | 23.1% | 26 | -70.81% | no |
| 2015 | GBPUSD | M15 | -0.76% | **-0.48%** | +0.28 pp | 0.85 | 37.4% | 171 | -0.81% | yes |
| 2015 | GBPUSD | H1 | +0.63% | **-0.13%** | -0.76 pp | 0.92 | 39.0% | 41 | -0.78% | no |
| 2015 | USDJPY | M15 | -20.09% | **+14.81%** | +34.90 pp | 1.07 | 36.6% | 164 | -34.25% | yes |
| 2015 | USDJPY | H1 | +2.48% | **-60.52%** | -63.00 pp | 0.29 | 26.7% | 30 | -64.17% | no |

### Parameter churn by year

Churn is the share of consecutive windows in which the optimiser changed that input. A strategy whose optimal settings churn every week is noise; the column after churn is the number of distinct combinations chosen out of the 108, its most frequent combination's share, and the share of consecutive windows where the whole combination changed.

| year | pair | timeframe | pivot | structure | timeout | reward:risk | distinct combos | top combo | any field changed |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2026 | GBPUSD | M15 | 48% | 37% | 50% | 57% | 30/108 | 8.5% | 83% |
| 2026 | GBPUSD | H1 | 50% | 37% | 50% | 50% | 34/108 | 8.5% | 85% |
| 2026 | USDJPY | M15 | 50% | 48% | 48% | 33% | 32/108 | 8.5% | 83% |
| 2026 | USDJPY | H1 | 43% | 30% | 35% | 41% | 26/108 | 14.9% | 72% |
| 2025 | GBPUSD | M15 | 41% | 43% | 47% | 37% | 34/108 | 7.7% | 78% |
| 2025 | GBPUSD | H1 | 53% | 43% | 25% | 49% | 34/108 | 9.6% | 76% |
| 2025 | USDJPY | M15 | 49% | 37% | 20% | 31% | 31/108 | 7.7% | 69% |
| 2025 | USDJPY | H1 | 37% | 39% | 39% | 39% | 27/108 | 7.7% | 76% |
| 2024 | GBPUSD | M15 | 31% | 37% | 39% | 33% | 28/108 | 7.7% | 69% |
| 2024 | GBPUSD | H1 | 39% | 41% | 25% | 37% | 31/108 | 11.5% | 69% |
| 2024 | USDJPY | M15 | 55% | 33% | 57% | 45% | 35/108 | 9.6% | 86% |
| 2024 | USDJPY | H1 | 43% | 33% | 27% | 37% | 32/108 | 7.7% | 75% |
| 2023 | GBPUSD | M15 | 53% | 41% | 43% | 39% | 35/108 | 7.7% | 78% |
| 2023 | GBPUSD | H1 | 35% | 35% | 24% | 35% | 26/108 | 9.6% | 73% |
| 2023 | USDJPY | M15 | 33% | 49% | 33% | 45% | 31/108 | 9.6% | 80% |
| 2023 | USDJPY | H1 | 43% | 27% | 25% | 45% | 30/108 | 7.7% | 71% |
| 2022 | GBPUSD | M15 | 39% | 45% | 43% | 33% | 34/108 | 7.7% | 76% |
| 2022 | GBPUSD | H1 | 43% | 41% | 41% | 45% | 32/108 | 13.5% | 76% |
| 2022 | USDJPY | M15 | 39% | 33% | 35% | 37% | 27/108 | 15.4% | 71% |
| 2022 | USDJPY | H1 | 43% | 55% | 31% | 45% | 28/108 | 11.5% | 82% |
| 2021 | GBPUSD | M15 | 29% | 33% | 29% | 42% | 33/108 | 9.4% | 67% |
| 2021 | GBPUSD | H1 | 37% | 35% | 37% | 38% | 33/108 | 5.7% | 69% |
| 2021 | USDJPY | M15 | 54% | 50% | 44% | 48% | 36/108 | 9.4% | 79% |
| 2021 | USDJPY | H1 | 48% | 37% | 37% | 42% | 34/108 | 5.7% | 87% |
| 2020 | GBPUSD | M15 | 39% | 47% | 53% | 49% | 35/108 | 5.8% | 86% |
| 2020 | GBPUSD | H1 | 37% | 45% | 33% | 43% | 33/108 | 5.8% | 78% |
| 2020 | USDJPY | M15 | 39% | 55% | 41% | 37% | 34/108 | 11.5% | 80% |
| 2020 | USDJPY | H1 | 49% | 45% | 27% | 31% | 31/108 | 7.7% | 73% |
| 2019 | GBPUSD | M15 | 47% | 29% | 41% | 41% | 31/108 | 7.7% | 71% |
| 2019 | GBPUSD | H1 | 24% | 49% | 31% | 49% | 33/108 | 7.7% | 73% |
| 2019 | USDJPY | M15 | 45% | 29% | 33% | 53% | 30/108 | 7.7% | 84% |
| 2019 | USDJPY | H1 | 41% | 37% | 39% | 41% | 27/108 | 17.3% | 71% |
| 2018 | GBPUSD | M15 | 43% | 41% | 41% | 39% | 36/108 | 5.8% | 88% |
| 2018 | GBPUSD | H1 | 33% | 25% | 24% | 29% | 24/108 | 17.3% | 69% |
| 2018 | USDJPY | M15 | 49% | 45% | 20% | 39% | 32/108 | 7.7% | 78% |
| 2018 | USDJPY | H1 | 53% | 45% | 18% | 41% | 30/108 | 7.7% | 71% |
| 2017 | GBPUSD | M15 | 43% | 41% | 35% | 27% | 33/108 | 7.7% | 78% |
| 2017 | GBPUSD | H1 | 31% | 29% | 37% | 29% | 29/108 | 9.6% | 67% |
| 2017 | USDJPY | M15 | 57% | 37% | 29% | 27% | 28/108 | 9.6% | 78% |
| 2017 | USDJPY | H1 | 55% | 47% | 39% | 39% | 31/108 | 11.5% | 80% |
| 2016 | GBPUSD | M15 | 44% | 44% | 48% | 33% | 33/108 | 7.5% | 83% |
| 2016 | GBPUSD | H1 | 29% | 37% | 17% | 38% | 23/108 | 13.2% | 60% |
| 2016 | USDJPY | M15 | 38% | 48% | 35% | 40% | 34/108 | 7.5% | 77% |
| 2016 | USDJPY | H1 | 58% | 37% | 35% | 42% | 34/108 | 7.5% | 77% |
| 2015 | GBPUSD | M15 | 53% | 43% | 34% | 34% | 32/108 | 8.3% | 79% |
| 2015 | GBPUSD | H1 | 38% | 36% | 34% | 36% | 28/108 | 8.3% | 77% |
| 2015 | USDJPY | M15 | 45% | 45% | 51% | 38% | 35/108 | 8.3% | 81% |
| 2015 | USDJPY | H1 | 32% | 49% | 47% | 34% | 24/108 | 14.6% | 77% |

## Method

* **Grid** (unchanged from the brief, no extra inputs): `pivot_length` 2/3/4/5, `structure_length` 3/5/8, `max_wait_bars` 20/30/50, `reward_risk` 1.5/2.0/3.0 = 108 combinations per window, fitted inside every training block. The full grid was affordable: a 28-day M15 training block is about 1,900 trading bars, so all 108 combinations fit on it. Measured cost of the search: H1 0.9 s per window (worst 1.1 s); M15 1.7 s per window (worst 2.2 s).
* **Protocol**: the harness defaults from the fixed study - 28-day training block, 7-day validation block, 7-day step, 3 days of warmup, ruin stop at 10% of starting cash, out-of-sample equity stitched per slice. Optimised on the strategy's own metric (`Sharpe Ratio`) inside each training block.
* **Comparison**: the identical windows re-run at the Pine defaults (`pivot_length=3`, `structure_length=5`, `max_wait_bars=30`, `reward_risk=2.0`) through the same code path, so the tuned-vs-fixed delta is paired by window.
* **Costs**: realistic retail only - spread 0.6 pips GBPUSD / 0.7 USDJPY, 0.2 pips slippage per fill, 7 USD per lot round turn, 30:1 leverage, fixed 1 lot on 1,000,000 initial capital, entries at the signal bar's close. No M5 (cost and noise dominated it) and no Pine cost model (its 0.01% commission is more expensive than a real retail account, so it is not the optimistic case it sounds like).
* **Data**: IC Markets M1 exports resampled segment-aware to M15 and H1, as in the fixed study.
* **R** is a trade's P&L divided by the money at risk at entry, which is independent of account size and account currency. `R gross` adds the round-trip cost back, i.e. the edge before costs.

## 2026

validation windows from 2026-01-02 to 2026-11-24, 47 windows (partial year: the data ends mid-year).

Across the 4 slices, tuning produced a positive year in 0 of 4 - every slice still lost money after costs. It beat the fixed inputs on 1 of 4 slices, by a mean of -7.28 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 57%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | +0.36% | -0.49% | 1.16 | 37.0% | 184 | -0.037 | -0.4 | +0.070 | 32.1% | 59.8% |
| GBPUSD | M15 | tuned | -0.64% | -0.98% | 0.74 | 26.8% | 168 | -0.278 | -2.9 | -0.173 | 22.0% | 67.3% |
| GBPUSD | H1 | fixed | +0.08% | -0.47% | 1.06 | 37.5% | 56 | -0.024 | -0.1 | +0.023 | 23.2% | 57.1% |
| GBPUSD | H1 | tuned | -0.39% | -0.67% | 0.74 | 28.6% | 56 | -0.273 | -1.7 | -0.227 | 17.9% | 60.7% |
| USDJPY | M15 | fixed | -0.37% | -35.79% | 1.00 | 40.8% | 169 | -0.009 | -0.1 | +0.079 | 32.0% | 54.4% |
| USDJPY | M15 | tuned | -29.93% | -56.29% | 0.89 | 36.2% | 163 | -0.102 | -1.0 | -0.009 | 31.3% | 56.4% |
| USDJPY | H1 | fixed | -52.81% | -54.57% | 0.43 | 34.5% | 29 | -0.244 | -1.3 | -0.206 | 13.8% | 51.7% |
| USDJPY | H1 | tuned | -50.91% | -52.74% | 0.35 | 38.1% | 21 | -0.330 | -1.5 | -0.290 | 9.5% | 52.4% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | -1.00 pp | 20/47 (43%) | -0.021 pp | -2.4 |
| GBPUSD | H1 | -0.47 pp | 12/47 (26%) | -0.010 pp | -1.8 |
| USDJPY | M15 | -29.57 pp | 22/47 (47%) | -0.712 pp | -0.6 |
| USDJPY | H1 | +1.90 pp | 8/47 (17%) | +0.052 pp | +0.1 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (21.3%), 3 (40.4%), 4 (17%), 5 (21.3%) | 3 (34%), 5 (29.8%), 8 (36.2%) | 20 (36.2%), 30 (23.4%), 50 (40.4%) | 1.5 (27.7%), 2.0 (27.7%), 3.0 (44.7%) | pivot length=2, structure length=3, timeout (bars)=50, reward:risk=1.5 (8.5%) |
| GBPUSD | H1 | 2 (27.7%), 3 (29.8%), 4 (23.4%), 5 (19.1%) | 3 (31.9%), 5 (31.9%), 8 (36.2%) | 20 (53.2%), 30 (19.1%), 50 (27.7%) | 1.5 (36.2%), 2.0 (29.8%), 3.0 (34%) | pivot length=3, structure length=3, timeout (bars)=20, reward:risk=1.5 (8.5%) |
| USDJPY | M15 | 2 (19.1%), 3 (17%), 4 (25.5%), 5 (38.3%) | 3 (27.7%), 5 (42.6%), 8 (29.8%) | 20 (34%), 30 (34%), 50 (31.9%) | 1.5 (63.8%), 2.0 (17%), 3.0 (19.1%) | pivot length=5, structure length=5, timeout (bars)=30, reward:risk=1.5 (8.5%) |
| USDJPY | H1 | 2 (31.9%), 3 (25.5%), 4 (10.6%), 5 (31.9%) | 3 (61.7%), 5 (19.1%), 8 (19.1%) | 20 (72.3%), 30 (17%), 50 (10.6%) | 1.5 (61.7%), 2.0 (14.9%), 3.0 (23.4%) | pivot length=2, structure length=3, timeout (bars)=20, reward:risk=1.5 (14.9%) |

## 2025

validation windows from 2025-01-03 to 2026-01-02, 52 windows.

Across the 4 slices, tuning produced a positive year in 1 of 4 (best: USDJPY M15 +89.00%). It beat the fixed inputs on 2 of 4 slices, by a mean of +36.36 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 53%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | +0.18% | -0.38% | 1.06 | 33.5% | 209 | -0.088 | -1.0 | -0.001 | 29.2% | 60.3% |
| GBPUSD | M15 | tuned | -0.05% | -0.68% | 0.98 | 31.7% | 218 | -0.142 | -1.6 | -0.052 | 26.1% | 62.4% |
| GBPUSD | H1 | fixed | +0.10% | -0.30% | 1.08 | 42.6% | 54 | +0.010 | +0.1 | +0.052 | 22.2% | 53.7% |
| GBPUSD | H1 | tuned | -0.11% | -0.38% | 0.92 | 37.5% | 48 | -0.092 | -0.5 | -0.050 | 18.8% | 58.3% |
| USDJPY | M15 | fixed | -56.87% | -59.68% | 0.46 | 28.6% | 35 | -0.252 | -1.2 | -0.194 | 22.9% | 65.7% |
| USDJPY | M15 | tuned | +89.00% | -41.36% | 1.25 | 41.6% | 190 | +0.066 | +0.7 | +0.137 | 34.7% | 52.1% |
| USDJPY | H1 | fixed | -58.57% | -59.66% | 0.33 | 25.0% | 16 | -0.477 | -1.8 | -0.448 | 12.5% | 75.0% |
| USDJPY | H1 | tuned | -58.57% | -59.69% | 0.30 | 28.6% | 14 | -0.414 | -1.5 | -0.385 | 21.4% | 71.4% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | -0.23 pp | 21/52 (40%) | -0.004 pp | -0.4 |
| GBPUSD | H1 | -0.20 pp | 23/52 (44%) | -0.004 pp | -0.6 |
| USDJPY | M15 | +145.87 pp | 34/52 (65%) | +2.928 pp | +2.8 |
| USDJPY | H1 | +0.00 pp | 7/52 (13%) | +0.036 pp | +0.0 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (25%), 3 (15.4%), 4 (26.9%), 5 (32.7%) | 3 (42.3%), 5 (28.8%), 8 (28.8%) | 20 (38.5%), 30 (30.8%), 50 (30.8%) | 1.5 (26.9%), 2.0 (26.9%), 3.0 (46.2%) | pivot length=4, structure length=3, timeout (bars)=50, reward:risk=3.0 (7.7%) |
| GBPUSD | H1 | 2 (25%), 3 (28.8%), 4 (23.1%), 5 (23.1%) | 3 (55.8%), 5 (17.3%), 8 (26.9%) | 20 (55.8%), 30 (28.8%), 50 (15.4%) | 1.5 (23.1%), 2.0 (46.2%), 3.0 (30.8%) | pivot length=3, structure length=3, timeout (bars)=30, reward:risk=2.0 (9.6%) |
| USDJPY | M15 | 2 (13.5%), 3 (23.1%), 4 (17.3%), 5 (46.2%) | 3 (26.9%), 5 (23.1%), 8 (50%) | 20 (53.8%), 30 (21.2%), 50 (25%) | 1.5 (61.5%), 2.0 (21.2%), 3.0 (17.3%) | pivot length=5, structure length=8, timeout (bars)=30, reward:risk=1.5 (7.7%) |
| USDJPY | H1 | 2 (11.5%), 3 (19.2%), 4 (32.7%), 5 (36.5%) | 3 (53.8%), 5 (13.5%), 8 (32.7%) | 20 (55.8%), 30 (19.2%), 50 (25%) | 1.5 (65.4%), 2.0 (21.2%), 3.0 (13.5%) | pivot length=5, structure length=3, timeout (bars)=20, reward:risk=1.5 (7.7%) |

## 2024

validation windows from 2024-01-05 to 2025-01-03, 52 windows.

Across the 4 slices, tuning produced a positive year in 0 of 4 - every slice still lost money after costs. It beat the fixed inputs on 4 of 4 slices, by a mean of +1.62 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 57%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | -0.63% | -0.81% | 0.75 | 34.4% | 192 | -0.141 | -1.6 | -0.029 | 27.1% | 61.5% |
| GBPUSD | M15 | tuned | -0.60% | -0.92% | 0.76 | 33.3% | 177 | -0.126 | -1.3 | -0.018 | 27.7% | 63.3% |
| GBPUSD | H1 | fixed | -0.36% | -0.57% | 0.75 | 33.9% | 56 | -0.114 | -0.7 | -0.070 | 19.6% | 50.0% |
| GBPUSD | H1 | tuned | -0.30% | -0.66% | 0.72 | 38.0% | 50 | -0.126 | -0.8 | -0.076 | 16.0% | 48.0% |
| USDJPY | M15 | fixed | -56.30% | -56.30% | 0.23 | 21.7% | 23 | -0.420 | -1.7 | -0.338 | 21.7% | 73.9% |
| USDJPY | M15 | tuned | -53.51% | -55.89% | 0.14 | 7.1% | 14 | -0.891 | -7.3 | -0.829 | 0.0% | 85.7% |
| USDJPY | H1 | fixed | -55.29% | -63.57% | 0.74 | 42.2% | 45 | +0.127 | +0.6 | +0.167 | 33.3% | 48.9% |
| USDJPY | H1 | tuned | -51.68% | -62.31% | 0.68 | 43.2% | 37 | +0.058 | +0.3 | +0.101 | 35.1% | 48.6% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | +0.02 pp | 26/52 (50%) | +0.000 pp | +0.1 |
| GBPUSD | H1 | +0.07 pp | 29/52 (56%) | +0.001 pp | +0.2 |
| USDJPY | M15 | +2.79 pp | 2/52 (4%) | -0.008 pp | -0.0 |
| USDJPY | H1 | +3.62 pp | 15/52 (29%) | -0.037 pp | -0.0 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (32.7%), 3 (21.2%), 4 (25%), 5 (21.2%) | 3 (25%), 5 (25%), 8 (50%) | 20 (44.2%), 30 (19.2%), 50 (36.5%) | 1.5 (26.9%), 2.0 (34.6%), 3.0 (38.5%) | pivot length=5, structure length=8, timeout (bars)=50, reward:risk=1.5 (7.7%) |
| GBPUSD | H1 | 2 (50%), 3 (11.5%), 4 (28.8%), 5 (9.6%) | 3 (40.4%), 5 (25%), 8 (34.6%) | 20 (63.5%), 30 (30.8%), 50 (5.8%) | 1.5 (44.2%), 2.0 (28.8%), 3.0 (26.9%) | pivot length=2, structure length=3, timeout (bars)=20, reward:risk=1.5 (11.5%) |
| USDJPY | M15 | 2 (23.1%), 3 (13.5%), 4 (28.8%), 5 (34.6%) | 3 (25%), 5 (38.5%), 8 (36.5%) | 20 (50%), 30 (26.9%), 50 (23.1%) | 1.5 (48.1%), 2.0 (28.8%), 3.0 (23.1%) | pivot length=4, structure length=3, timeout (bars)=20, reward:risk=1.5 (9.6%) |
| USDJPY | H1 | 2 (23.1%), 3 (28.8%), 4 (13.5%), 5 (34.6%) | 3 (38.5%), 5 (34.6%), 8 (26.9%) | 20 (71.2%), 30 (19.2%), 50 (9.6%) | 1.5 (55.8%), 2.0 (30.8%), 3.0 (13.5%) | pivot length=5, structure length=8, timeout (bars)=20, reward:risk=1.5 (7.7%) |

## 2023

validation windows from 2023-01-06 to 2024-01-05, 52 windows.

Across the 4 slices, tuning produced a positive year in 2 of 4 (best: USDJPY H1 +9.79%). It beat the fixed inputs on 1 of 4 slices, by a mean of -0.93 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 53%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | +0.04% | -0.67% | 1.01 | 37.5% | 208 | -0.063 | -0.7 | +0.027 | 29.8% | 60.6% |
| GBPUSD | M15 | tuned | -0.47% | -0.98% | 0.86 | 30.7% | 199 | -0.231 | -2.6 | -0.141 | 23.1% | 66.8% |
| GBPUSD | H1 | fixed | +0.88% | -0.26% | 1.68 | 49.1% | 57 | +0.241 | +1.4 | +0.278 | 29.8% | 45.6% |
| GBPUSD | H1 | tuned | +1.21% | -0.22% | 2.04 | 51.9% | 54 | +0.390 | +2.0 | +0.429 | 29.6% | 44.4% |
| USDJPY | M15 | fixed | -52.97% | -69.33% | 0.85 | 33.1% | 172 | -0.135 | -1.4 | -0.054 | 27.9% | 62.2% |
| USDJPY | M15 | tuned | -53.10% | -66.13% | 0.83 | 36.7% | 139 | -0.121 | -1.2 | -0.047 | 32.4% | 59.0% |
| USDJPY | H1 | fixed | +13.21% | -50.22% | 1.06 | 33.9% | 59 | -0.122 | -0.8 | -0.087 | 20.3% | 54.2% |
| USDJPY | H1 | tuned | +9.79% | -44.52% | 1.05 | 37.0% | 54 | -0.026 | -0.1 | +0.008 | 24.1% | 51.9% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | -0.51 pp | 19/52 (37%) | -0.010 pp | -1.2 |
| GBPUSD | H1 | +0.33 pp | 27/52 (52%) | +0.006 pp | +0.9 |
| USDJPY | M15 | -0.13 pp | 25/52 (48%) | -0.044 pp | -0.0 |
| USDJPY | H1 | -3.42 pp | 22/52 (42%) | +0.024 pp | +0.0 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (28.8%), 3 (21.2%), 4 (23.1%), 5 (26.9%) | 3 (40.4%), 5 (46.2%), 8 (13.5%) | 20 (25%), 30 (32.7%), 50 (42.3%) | 1.5 (19.2%), 2.0 (30.8%), 3.0 (50%) | pivot length=2, structure length=5, timeout (bars)=20, reward:risk=3.0 (7.7%) |
| GBPUSD | H1 | 2 (40.4%), 3 (38.5%), 4 (7.7%), 5 (13.5%) | 3 (55.8%), 5 (40.4%), 8 (3.8%) | 20 (53.8%), 30 (26.9%), 50 (19.2%) | 1.5 (26.9%), 2.0 (44.2%), 3.0 (28.8%) | pivot length=3, structure length=3, timeout (bars)=20, reward:risk=1.5 (9.6%) |
| USDJPY | M15 | 2 (13.5%), 3 (9.6%), 4 (9.6%), 5 (67.3%) | 3 (34.6%), 5 (42.3%), 8 (23.1%) | 20 (55.8%), 30 (25%), 50 (19.2%) | 1.5 (53.8%), 2.0 (23.1%), 3.0 (23.1%) | pivot length=5, structure length=5, timeout (bars)=20, reward:risk=1.5 (9.6%) |
| USDJPY | H1 | 2 (23.1%), 3 (17.3%), 4 (40.4%), 5 (19.2%) | 3 (38.5%), 5 (26.9%), 8 (34.6%) | 20 (75%), 30 (19.2%), 50 (5.8%) | 1.5 (61.5%), 2.0 (15.4%), 3.0 (23.1%) | pivot length=4, structure length=3, timeout (bars)=20, reward:risk=1.5 (7.7%) |

## 2022

validation windows from 2022-01-07 to 2023-01-06, 52 windows.

Across the 4 slices, tuning produced a positive year in 2 of 4 (best: USDJPY H1 +87.04%). It beat the fixed inputs on 4 of 4 slices, by a mean of +4.77 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 55%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | -0.40% | -1.15% | 0.91 | 32.5% | 206 | -0.108 | -1.2 | -0.041 | 27.2% | 60.2% |
| GBPUSD | M15 | tuned | -0.38% | -1.04% | 0.91 | 33.7% | 190 | -0.089 | -0.9 | -0.022 | 27.9% | 61.6% |
| GBPUSD | H1 | fixed | +0.46% | -0.61% | 1.22 | 42.4% | 59 | +0.024 | +0.1 | +0.053 | 23.7% | 47.5% |
| GBPUSD | H1 | tuned | +0.58% | -0.52% | 1.36 | 40.4% | 52 | +0.101 | +0.5 | +0.135 | 25.0% | 50.0% |
| USDJPY | M15 | fixed | -61.19% | -62.56% | 0.38 | 20.8% | 53 | -0.529 | -3.7 | -0.412 | 15.1% | 77.4% |
| USDJPY | M15 | tuned | -58.49% | -61.43% | 0.76 | 33.8% | 133 | -0.180 | -1.7 | -0.084 | 30.1% | 61.7% |
| USDJPY | H1 | fixed | +70.78% | -45.39% | 1.41 | 44.2% | 52 | +0.081 | +0.5 | +0.115 | 26.9% | 48.1% |
| USDJPY | H1 | tuned | +87.04% | -18.84% | 1.75 | 48.9% | 45 | +0.252 | +1.3 | +0.292 | 28.9% | 42.2% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | +0.02 pp | 25/52 (48%) | +0.000 pp | +0.0 |
| GBPUSD | H1 | +0.13 pp | 24/52 (46%) | +0.002 pp | +0.2 |
| USDJPY | M15 | +2.70 pp | 22/52 (42%) | +0.307 pp | +0.3 |
| USDJPY | H1 | +16.26 pp | 22/52 (42%) | -0.031 pp | -0.0 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (30.8%), 3 (23.1%), 4 (28.8%), 5 (17.3%) | 3 (23.1%), 5 (32.7%), 8 (44.2%) | 20 (32.7%), 30 (28.8%), 50 (38.5%) | 1.5 (30.8%), 2.0 (23.1%), 3.0 (46.2%) | pivot length=3, structure length=8, timeout (bars)=20, reward:risk=3.0 (7.7%) |
| GBPUSD | H1 | 2 (26.9%), 3 (44.2%), 4 (7.7%), 5 (21.2%) | 3 (26.9%), 5 (48.1%), 8 (25%) | 20 (59.6%), 30 (26.9%), 50 (13.5%) | 1.5 (17.3%), 2.0 (38.5%), 3.0 (44.2%) | pivot length=3, structure length=5, timeout (bars)=20, reward:risk=3.0 (13.5%) |
| USDJPY | M15 | 2 (17.3%), 3 (21.2%), 4 (7.7%), 5 (53.8%) | 3 (40.4%), 5 (15.4%), 8 (44.2%) | 20 (71.2%), 30 (17.3%), 50 (11.5%) | 1.5 (50%), 2.0 (26.9%), 3.0 (23.1%) | pivot length=5, structure length=8, timeout (bars)=20, reward:risk=1.5 (15.4%) |
| USDJPY | H1 | 2 (36.5%), 3 (7.7%), 4 (34.6%), 5 (21.2%) | 3 (44.2%), 5 (17.3%), 8 (38.5%) | 20 (69.2%), 30 (13.5%), 50 (17.3%) | 1.5 (44.2%), 2.0 (25%), 3.0 (30.8%) | pivot length=2, structure length=3, timeout (bars)=20, reward:risk=3.0 (11.5%) |

## 2021

validation windows from 2021-01-01 to 2022-01-07, 53 windows.

Across the 4 slices, tuning produced a positive year in 0 of 4 - every slice still lost money after costs. It beat the fixed inputs on 0 of 4 slices, by a mean of -11.51 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 54%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | -0.63% | -0.86% | 0.82 | 30.0% | 230 | -0.164 | -2.0 | -0.068 | 28.3% | 63.9% |
| GBPUSD | M15 | tuned | -0.76% | -0.92% | 0.78 | 28.0% | 214 | -0.185 | -2.0 | -0.095 | 22.0% | 65.9% |
| GBPUSD | H1 | fixed | +0.34% | -0.40% | 1.24 | 44.3% | 61 | +0.098 | +0.6 | +0.139 | 26.2% | 42.6% |
| GBPUSD | H1 | tuned | -0.11% | -0.50% | 0.93 | 39.0% | 59 | -0.105 | -0.7 | -0.068 | 15.3% | 49.2% |
| USDJPY | M15 | fixed | -0.51% | -24.30% | 1.00 | 40.7% | 209 | -0.030 | -0.3 | +0.121 | 33.5% | 56.5% |
| USDJPY | M15 | tuned | -26.64% | -44.00% | 0.86 | 37.3% | 204 | -0.142 | -1.7 | +0.009 | 31.4% | 59.3% |
| USDJPY | H1 | fixed | -23.56% | -37.04% | 0.77 | 34.9% | 63 | -0.151 | -1.1 | -0.075 | 20.6% | 52.4% |
| USDJPY | H1 | tuned | -42.90% | -50.55% | 0.60 | 35.5% | 62 | -0.167 | -1.2 | -0.095 | 24.2% | 53.2% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | -0.13 pp | 26/53 (49%) | -0.002 pp | -0.3 |
| GBPUSD | H1 | -0.45 pp | 14/53 (26%) | -0.008 pp | -1.3 |
| USDJPY | M15 | -26.13 pp | 24/53 (45%) | -0.554 pp | -0.9 |
| USDJPY | H1 | -19.34 pp | 18/53 (34%) | -0.529 pp | -0.9 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (28.3%), 3 (32.1%), 4 (3.8%), 5 (35.8%) | 3 (37.7%), 5 (17%), 8 (45.3%) | 20 (35.8%), 30 (34%), 50 (30.2%) | 1.5 (20.8%), 2.0 (24.5%), 3.0 (54.7%) | pivot length=5, structure length=8, timeout (bars)=50, reward:risk=3.0 (9.4%) |
| GBPUSD | H1 | 2 (35.8%), 3 (24.5%), 4 (24.5%), 5 (15.1%) | 3 (47.2%), 5 (9.4%), 8 (43.4%) | 20 (52.8%), 30 (7.5%), 50 (39.6%) | 1.5 (37.7%), 2.0 (26.4%), 3.0 (35.8%) | pivot length=2, structure length=3, timeout (bars)=50, reward:risk=1.5 (5.7%) |
| USDJPY | M15 | 2 (15.1%), 3 (28.3%), 4 (39.6%), 5 (17%) | 3 (18.9%), 5 (35.8%), 8 (45.3%) | 20 (30.2%), 30 (32.1%), 50 (37.7%) | 1.5 (47.2%), 2.0 (26.4%), 3.0 (26.4%) | pivot length=3, structure length=8, timeout (bars)=50, reward:risk=1.5 (9.4%) |
| USDJPY | H1 | 2 (39.6%), 3 (28.3%), 4 (7.5%), 5 (24.5%) | 3 (43.4%), 5 (30.2%), 8 (26.4%) | 20 (52.8%), 30 (18.9%), 50 (28.3%) | 1.5 (39.6%), 2.0 (22.6%), 3.0 (37.7%) | pivot length=5, structure length=8, timeout (bars)=50, reward:risk=1.5 (5.7%) |

## 2020

validation windows from 2020-01-03 to 2021-01-01, 52 windows.

Across the 4 slices, tuning produced a positive year in 2 of 4 (best: USDJPY M15 +9.81%). It beat the fixed inputs on 1 of 4 slices, by a mean of -3.51 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 55%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | -0.49% | -0.86% | 0.89 | 34.2% | 222 | -0.039 | -0.4 | +0.032 | 29.3% | 58.6% |
| GBPUSD | M15 | tuned | -0.64% | -1.13% | 0.85 | 33.2% | 202 | -0.104 | -1.1 | -0.032 | 27.2% | 60.4% |
| GBPUSD | H1 | fixed | -0.24% | -1.12% | 0.89 | 38.9% | 54 | -0.031 | -0.2 | -0.002 | 20.4% | 50.0% |
| GBPUSD | H1 | tuned | -0.57% | -1.04% | 0.70 | 37.2% | 43 | -0.107 | -0.6 | -0.078 | 11.6% | 53.5% |
| USDJPY | M15 | fixed | -0.78% | -38.44% | 1.00 | 37.4% | 187 | -0.086 | -0.9 | +0.053 | 30.5% | 59.9% |
| USDJPY | M15 | tuned | +9.81% | -30.58% | 1.05 | 38.5% | 174 | -0.036 | -0.4 | +0.104 | 33.3% | 58.0% |
| USDJPY | H1 | fixed | +30.04% | -20.73% | 1.36 | 43.8% | 48 | +0.043 | +0.3 | +0.118 | 22.9% | 47.9% |
| USDJPY | H1 | tuned | +5.88% | -28.58% | 1.06 | 43.5% | 46 | +0.047 | +0.3 | +0.120 | 26.1% | 47.8% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | -0.15 pp | 19/52 (37%) | -0.003 pp | -0.2 |
| GBPUSD | H1 | -0.33 pp | 21/52 (40%) | -0.006 pp | -0.6 |
| USDJPY | M15 | +10.59 pp | 32/52 (62%) | +0.278 pp | +0.5 |
| USDJPY | H1 | -24.16 pp | 17/52 (33%) | -0.440 pp | -0.7 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (53.8%), 3 (17.3%), 4 (19.2%), 5 (9.6%) | 3 (17.3%), 5 (42.3%), 8 (40.4%) | 20 (28.8%), 30 (30.8%), 50 (40.4%) | 1.5 (36.5%), 2.0 (26.9%), 3.0 (36.5%) | pivot length=2, structure length=8, timeout (bars)=50, reward:risk=1.5 (5.8%) |
| GBPUSD | H1 | 2 (42.3%), 3 (15.4%), 4 (13.5%), 5 (28.8%) | 3 (50%), 5 (23.1%), 8 (26.9%) | 20 (57.7%), 30 (32.7%), 50 (9.6%) | 1.5 (26.9%), 2.0 (34.6%), 3.0 (38.5%) | pivot length=2, structure length=3, timeout (bars)=30, reward:risk=3.0 (5.8%) |
| USDJPY | M15 | 2 (28.8%), 3 (30.8%), 4 (19.2%), 5 (21.2%) | 3 (40.4%), 5 (15.4%), 8 (44.2%) | 20 (46.2%), 30 (21.2%), 50 (32.7%) | 1.5 (38.5%), 2.0 (38.5%), 3.0 (23.1%) | pivot length=2, structure length=8, timeout (bars)=20, reward:risk=1.5 (11.5%) |
| USDJPY | H1 | 2 (32.7%), 3 (19.2%), 4 (25%), 5 (23.1%) | 3 (50%), 5 (23.1%), 8 (26.9%) | 20 (61.5%), 30 (23.1%), 50 (15.4%) | 1.5 (71.2%), 2.0 (11.5%), 3.0 (17.3%) | pivot length=2, structure length=8, timeout (bars)=20, reward:risk=1.5 (7.7%) |

## 2019

validation windows from 2019-01-04 to 2020-01-03, 52 windows.

Across the 4 slices, tuning produced a positive year in 2 of 4 (best: USDJPY M15 +5.93%). It beat the fixed inputs on 2 of 4 slices, by a mean of -0.32 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 53%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | -0.37% | -0.74% | 0.87 | 35.4% | 189 | -0.093 | -1.0 | +0.004 | 29.6% | 59.8% |
| GBPUSD | M15 | tuned | -0.66% | -0.81% | 0.77 | 34.4% | 183 | -0.117 | -1.2 | -0.019 | 27.3% | 62.8% |
| GBPUSD | H1 | fixed | +0.01% | -0.58% | 1.01 | 45.8% | 59 | -0.000 | -0.0 | +0.040 | 25.4% | 50.8% |
| GBPUSD | H1 | tuned | +0.99% | -0.42% | 1.79 | 53.7% | 54 | +0.344 | +1.8 | +0.380 | 31.5% | 40.7% |
| USDJPY | M15 | fixed | -7.07% | -51.92% | 0.96 | 35.9% | 198 | -0.099 | -1.1 | +0.051 | 30.3% | 59.1% |
| USDJPY | M15 | tuned | +5.93% | -26.83% | 1.04 | 38.3% | 175 | -0.030 | -0.3 | +0.124 | 32.0% | 56.6% |
| USDJPY | H1 | fixed | +6.63% | -16.68% | 1.11 | 42.0% | 50 | +0.058 | +0.3 | +0.145 | 24.0% | 44.0% |
| USDJPY | H1 | tuned | -8.33% | -22.62% | 0.86 | 34.0% | 53 | -0.122 | -0.9 | -0.033 | 22.6% | 45.3% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | -0.30 pp | 26/52 (50%) | -0.006 pp | -0.6 |
| GBPUSD | H1 | +0.98 pp | 25/52 (48%) | +0.019 pp | +1.7 |
| USDJPY | M15 | +12.99 pp | 31/52 (60%) | +0.182 pp | +0.2 |
| USDJPY | H1 | -14.96 pp | 15/52 (29%) | -0.309 pp | -0.9 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (21.2%), 3 (17.3%), 4 (40.4%), 5 (21.2%) | 3 (23.1%), 5 (32.7%), 8 (44.2%) | 20 (38.5%), 30 (38.5%), 50 (23.1%) | 1.5 (26.9%), 2.0 (34.6%), 3.0 (38.5%) | pivot length=5, structure length=5, timeout (bars)=30, reward:risk=2.0 (7.7%) |
| GBPUSD | H1 | 2 (40.4%), 3 (28.8%), 4 (9.6%), 5 (21.2%) | 3 (34.6%), 5 (40.4%), 8 (25%) | 20 (42.3%), 30 (40.4%), 50 (17.3%) | 1.5 (38.5%), 2.0 (23.1%), 3.0 (38.5%) | pivot length=2, structure length=5, timeout (bars)=20, reward:risk=3.0 (7.7%) |
| USDJPY | M15 | 2 (42.3%), 3 (5.8%), 4 (19.2%), 5 (32.7%) | 3 (51.9%), 5 (7.7%), 8 (40.4%) | 20 (40.4%), 30 (40.4%), 50 (19.2%) | 1.5 (34.6%), 2.0 (30.8%), 3.0 (34.6%) | pivot length=2, structure length=8, timeout (bars)=30, reward:risk=3.0 (7.7%) |
| USDJPY | H1 | 2 (65.4%), 3 (21.2%), 4 (5.8%), 5 (7.7%) | 3 (46.2%), 5 (30.8%), 8 (23.1%) | 20 (51.9%), 30 (23.1%), 50 (25%) | 1.5 (67.3%), 2.0 (15.4%), 3.0 (17.3%) | pivot length=2, structure length=3, timeout (bars)=20, reward:risk=1.5 (17.3%) |

## 2018

validation windows from 2018-01-05 to 2019-01-04, 52 windows.

Across the 4 slices, tuning produced a positive year in 1 of 4 (best: GBPUSD H1 +0.19%). It beat the fixed inputs on 1 of 4 slices, by a mean of -20.19 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 53%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | +0.28% | -0.78% | 1.10 | 37.0% | 189 | -0.013 | -0.1 | +0.073 | 32.3% | 59.3% |
| GBPUSD | M15 | tuned | -0.69% | -1.13% | 0.77 | 31.1% | 167 | -0.160 | -1.6 | -0.077 | 25.1% | 64.1% |
| GBPUSD | H1 | fixed | -0.31% | -0.74% | 0.84 | 36.7% | 60 | -0.085 | -0.5 | -0.049 | 16.7% | 55.0% |
| GBPUSD | H1 | tuned | +0.19% | -0.58% | 1.12 | 41.8% | 55 | +0.042 | +0.2 | +0.081 | 23.6% | 50.9% |
| USDJPY | M15 | fixed | -14.06% | -48.94% | 0.94 | 35.2% | 179 | -0.084 | -0.9 | +0.031 | 30.2% | 60.9% |
| USDJPY | M15 | tuned | -65.56% | -70.24% | 0.61 | 34.3% | 105 | -0.207 | -1.8 | -0.099 | 26.7% | 62.9% |
| USDJPY | H1 | fixed | +16.43% | -37.73% | 1.15 | 42.6% | 54 | +0.175 | +1.0 | +0.231 | 31.5% | 42.6% |
| USDJPY | H1 | tuned | -12.37% | -47.66% | 0.87 | 42.2% | 45 | +0.060 | +0.3 | +0.115 | 26.7% | 44.4% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | -0.96 pp | 20/52 (38%) | -0.019 pp | -2.6 |
| GBPUSD | H1 | +0.50 pp | 27/52 (52%) | +0.010 pp | +1.0 |
| USDJPY | M15 | -51.50 pp | 20/52 (38%) | -1.729 pp | -2.2 |
| USDJPY | H1 | -28.80 pp | 18/52 (35%) | -0.540 pp | -0.8 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (19.2%), 3 (30.8%), 4 (28.8%), 5 (21.2%) | 3 (25%), 5 (30.8%), 8 (44.2%) | 20 (40.4%), 30 (32.7%), 50 (26.9%) | 1.5 (19.2%), 2.0 (48.1%), 3.0 (32.7%) | pivot length=4, structure length=8, timeout (bars)=20, reward:risk=2.0 (5.8%) |
| GBPUSD | H1 | 2 (50%), 3 (30.8%), 4 (9.6%), 5 (9.6%) | 3 (78.8%), 5 (11.5%), 8 (9.6%) | 20 (50%), 30 (48.1%), 50 (1.9%) | 1.5 (42.3%), 2.0 (11.5%), 3.0 (46.2%) | pivot length=2, structure length=3, timeout (bars)=20, reward:risk=3.0 (17.3%) |
| USDJPY | M15 | 2 (32.7%), 3 (25%), 4 (11.5%), 5 (30.8%) | 3 (32.7%), 5 (40.4%), 8 (26.9%) | 20 (44.2%), 30 (17.3%), 50 (38.5%) | 1.5 (51.9%), 2.0 (13.5%), 3.0 (34.6%) | pivot length=5, structure length=5, timeout (bars)=20, reward:risk=1.5 (7.7%) |
| USDJPY | H1 | 2 (23.1%), 3 (26.9%), 4 (30.8%), 5 (19.2%) | 3 (44.2%), 5 (15.4%), 8 (40.4%) | 20 (82.7%), 30 (7.7%), 50 (9.6%) | 1.5 (51.9%), 2.0 (21.2%), 3.0 (26.9%) | pivot length=3, structure length=3, timeout (bars)=20, reward:risk=1.5 (7.7%) |

## 2017

validation windows from 2017-01-06 to 2018-01-05, 52 windows.

Across the 4 slices, tuning produced a positive year in 1 of 4 (best: GBPUSD M15 +0.42%). It beat the fixed inputs on 3 of 4 slices, by a mean of -5.67 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 57%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | -0.96% | -1.32% | 0.74 | 33.0% | 209 | -0.130 | -1.5 | -0.043 | 28.7% | 62.2% |
| GBPUSD | M15 | tuned | +0.42% | -0.64% | 1.15 | 38.6% | 197 | +0.006 | +0.1 | +0.097 | 32.0% | 56.9% |
| GBPUSD | H1 | fixed | -0.60% | -0.70% | 0.64 | 31.4% | 51 | -0.231 | -1.6 | -0.197 | 11.8% | 52.9% |
| GBPUSD | H1 | tuned | -0.15% | -0.36% | 0.87 | 38.3% | 47 | -0.139 | -1.0 | -0.100 | 17.0% | 44.7% |
| USDJPY | M15 | fixed | -40.00% | -61.93% | 0.87 | 33.5% | 191 | -0.108 | -1.2 | -0.015 | 28.3% | 59.2% |
| USDJPY | M15 | tuned | -65.61% | -72.59% | 0.71 | 30.2% | 126 | -0.168 | -1.4 | -0.077 | 26.2% | 61.1% |
| USDJPY | H1 | fixed | -31.32% | -47.31% | 0.77 | 41.1% | 56 | -0.093 | -0.6 | -0.044 | 17.9% | 50.0% |
| USDJPY | H1 | tuned | -30.21% | -48.83% | 0.78 | 40.4% | 57 | -0.077 | -0.5 | -0.021 | 21.1% | 54.4% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | +1.38 pp | 33/52 (63%) | +0.027 pp | +2.6 |
| GBPUSD | H1 | +0.45 pp | 23/52 (44%) | +0.009 pp | +1.2 |
| USDJPY | M15 | -25.61 pp | 24/52 (46%) | -1.119 pp | -1.0 |
| USDJPY | H1 | +1.10 pp | 22/52 (42%) | +0.025 pp | +0.0 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (34.6%), 3 (19.2%), 4 (30.8%), 5 (15.4%) | 3 (50%), 5 (15.4%), 8 (34.6%) | 20 (34.6%), 30 (34.6%), 50 (30.8%) | 1.5 (32.7%), 2.0 (28.8%), 3.0 (38.5%) | pivot length=2, structure length=8, timeout (bars)=20, reward:risk=1.5 (7.7%) |
| GBPUSD | H1 | 2 (50%), 3 (9.6%), 4 (13.5%), 5 (26.9%) | 3 (67.3%), 5 (17.3%), 8 (15.4%) | 20 (53.8%), 30 (25%), 50 (21.2%) | 1.5 (51.9%), 2.0 (26.9%), 3.0 (21.2%) | pivot length=5, structure length=3, timeout (bars)=20, reward:risk=1.5 (9.6%) |
| USDJPY | M15 | 2 (19.2%), 3 (23.1%), 4 (28.8%), 5 (28.8%) | 3 (25%), 5 (26.9%), 8 (48.1%) | 20 (75%), 30 (13.5%), 50 (11.5%) | 1.5 (34.6%), 2.0 (28.8%), 3.0 (36.5%) | pivot length=4, structure length=8, timeout (bars)=20, reward:risk=1.5 (9.6%) |
| USDJPY | H1 | 2 (26.9%), 3 (26.9%), 4 (17.3%), 5 (28.8%) | 3 (53.8%), 5 (32.7%), 8 (13.5%) | 20 (59.6%), 30 (23.1%), 50 (17.3%) | 1.5 (53.8%), 2.0 (23.1%), 3.0 (23.1%) | pivot length=5, structure length=3, timeout (bars)=20, reward:risk=1.5 (11.5%) |

## 2016

validation windows from 2016-01-01 to 2017-01-06, 53 windows.

Across the 4 slices, tuning produced a positive year in 2 of 4 (best: GBPUSD M15 +0.21%). It beat the fixed inputs on 2 of 4 slices, by a mean of -27.12 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 58%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | -0.16% | -1.37% | 0.96 | 37.2% | 196 | -0.030 | -0.3 | +0.035 | 30.1% | 57.1% |
| GBPUSD | M15 | tuned | +0.21% | -0.55% | 1.05 | 40.2% | 189 | +0.053 | +0.5 | +0.114 | 34.9% | 52.9% |
| GBPUSD | H1 | fixed | -0.35% | -0.78% | 0.83 | 35.2% | 54 | -0.059 | -0.4 | -0.031 | 20.4% | 48.1% |
| GBPUSD | H1 | tuned | +0.12% | -0.68% | 1.06 | 38.2% | 55 | +0.065 | +0.4 | +0.095 | 21.8% | 47.3% |
| USDJPY | M15 | fixed | -42.60% | -56.79% | 0.89 | 39.1% | 192 | +0.027 | +0.3 | +0.106 | 31.2% | 54.2% |
| USDJPY | M15 | tuned | -67.41% | -70.27% | 0.57 | 34.7% | 75 | -0.199 | -1.5 | -0.125 | 26.7% | 58.7% |
| USDJPY | H1 | fixed | +14.30% | -49.20% | 1.09 | 45.5% | 44 | +0.195 | +1.0 | +0.230 | 29.5% | 34.1% |
| USDJPY | H1 | tuned | -70.23% | -70.81% | 0.44 | 23.1% | 26 | -0.279 | -1.3 | -0.244 | 15.4% | 57.7% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | +0.37 pp | 27/53 (51%) | +0.007 pp | +0.5 |
| GBPUSD | H1 | +0.47 pp | 24/53 (45%) | +0.009 pp | +0.8 |
| USDJPY | M15 | -24.81 pp | 24/53 (45%) | -1.665 pp | -1.1 |
| USDJPY | H1 | -84.53 pp | 14/53 (26%) | -2.533 pp | -1.7 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (28.3%), 3 (28.3%), 4 (28.3%), 5 (15.1%) | 3 (17%), 5 (37.7%), 8 (45.3%) | 20 (32.1%), 30 (34%), 50 (34%) | 1.5 (54.7%), 2.0 (13.2%), 3.0 (32.1%) | pivot length=2, structure length=3, timeout (bars)=20, reward:risk=1.5 (7.5%) |
| GBPUSD | H1 | 2 (50.9%), 3 (26.4%), 4 (15.1%), 5 (7.5%) | 3 (47.2%), 5 (13.2%), 8 (39.6%) | 20 (79.2%), 30 (3.8%), 50 (17%) | 1.5 (18.9%), 2.0 (37.7%), 3.0 (43.4%) | pivot length=2, structure length=3, timeout (bars)=20, reward:risk=2.0 (13.2%) |
| USDJPY | M15 | 2 (20.8%), 3 (20.8%), 4 (22.6%), 5 (35.8%) | 3 (37.7%), 5 (17%), 8 (45.3%) | 20 (49.1%), 30 (24.5%), 50 (26.4%) | 1.5 (50.9%), 2.0 (28.3%), 3.0 (20.8%) | pivot length=2, structure length=3, timeout (bars)=30, reward:risk=1.5 (7.5%) |
| USDJPY | H1 | 2 (28.3%), 3 (28.3%), 4 (13.2%), 5 (30.2%) | 3 (47.2%), 5 (18.9%), 8 (34%) | 20 (75.5%), 30 (9.4%), 50 (15.1%) | 1.5 (30.2%), 2.0 (32.1%), 3.0 (37.7%) | pivot length=5, structure length=5, timeout (bars)=20, reward:risk=3.0 (7.5%) |

## 2015

validation windows from 2015-01-30 to 2016-01-01, 48 windows.

Across the 4 slices, tuning produced a positive year in 1 of 4 (best: USDJPY M15 +14.81%). It beat the fixed inputs on 2 of 4 slices, by a mean of -7.15 pp in out-of-sample return. Parameter stability: the largest consecutive-window change rate for any input was 53%; churn is high - at least one input changed in more than half of the consecutive windows, so the optimiser was fitting noise.

| pair | timeframe | variant | OOS return | max DD | PF | win rate | trades | mean R | t | R gross | at target | at stop |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | M15 | fixed | -0.76% | -1.11% | 0.81 | 33.5% | 209 | -0.143 | -1.6 | -0.067 | 26.8% | 62.7% |
| GBPUSD | M15 | tuned | -0.48% | -0.81% | 0.85 | 37.4% | 171 | -0.122 | -1.3 | -0.051 | 26.9% | 59.6% |
| GBPUSD | H1 | fixed | +0.63% | -0.61% | 1.35 | 50.9% | 53 | +0.266 | +1.5 | +0.297 | 32.1% | 45.3% |
| GBPUSD | H1 | tuned | -0.13% | -0.78% | 0.92 | 39.0% | 41 | -0.021 | -0.1 | +0.010 | 19.5% | 53.7% |
| USDJPY | M15 | fixed | -20.09% | -34.95% | 0.92 | 30.5% | 177 | -0.181 | -1.7 | -0.070 | 24.9% | 63.8% |
| USDJPY | M15 | tuned | +14.81% | -34.25% | 1.07 | 36.6% | 164 | -0.064 | -0.6 | +0.043 | 31.1% | 57.9% |
| USDJPY | H1 | fixed | +2.48% | -30.87% | 1.01 | 44.2% | 52 | -0.029 | -0.2 | +0.019 | 17.3% | 40.4% |
| USDJPY | H1 | tuned | -60.52% | -64.17% | 0.29 | 26.7% | 30 | -0.390 | -2.8 | -0.343 | 10.0% | 46.7% |

**Tuned vs fixed, paired by window**

| pair | timeframe | return delta | windows tuned better | mean window delta | t |
|---|---|---:|---:|---:|---:|
| GBPUSD | M15 | +0.28 pp | 22/48 (46%) | +0.006 pp | +0.6 |
| GBPUSD | H1 | -0.76 pp | 14/48 (29%) | -0.016 pp | -1.4 |
| USDJPY | M15 | +34.90 pp | 31/48 (65%) | +0.872 pp | +0.9 |
| USDJPY | H1 | -63.00 pp | 14/48 (29%) | -1.971 pp | -2.4 |

**Chosen values across the year**

| pair | timeframe | pivot length | structure length | timeout (bars) | reward:risk | most frequent combination |
|---|---|---|---|---|---|---|
| GBPUSD | M15 | 2 (22.9%), 3 (20.8%), 4 (12.5%), 5 (43.8%) | 3 (22.9%), 5 (29.2%), 8 (47.9%) | 20 (52.1%), 30 (25%), 50 (22.9%) | 1.5 (41.7%), 2.0 (18.8%), 3.0 (39.6%) | pivot length=5, structure length=5, timeout (bars)=20, reward:risk=1.5 (8.3%) |
| GBPUSD | H1 | 2 (33.3%), 3 (35.4%), 4 (12.5%), 5 (18.8%) | 3 (33.3%), 5 (31.2%), 8 (35.4%) | 20 (35.4%), 30 (52.1%), 50 (12.5%) | 1.5 (25%), 2.0 (37.5%), 3.0 (37.5%) | pivot length=3, structure length=8, timeout (bars)=30, reward:risk=3.0 (8.3%) |
| USDJPY | M15 | 2 (29.2%), 3 (20.8%), 4 (12.5%), 5 (37.5%) | 3 (39.6%), 5 (18.8%), 8 (41.7%) | 20 (41.7%), 30 (22.9%), 50 (35.4%) | 1.5 (62.5%), 2.0 (14.6%), 3.0 (22.9%) | pivot length=5, structure length=8, timeout (bars)=20, reward:risk=1.5 (8.3%) |
| USDJPY | H1 | 2 (70.8%), 3 (10.4%), 4 (10.4%), 5 (8.3%) | 3 (56.2%), 5 (16.7%), 8 (27.1%) | 20 (56.2%), 30 (22.9%), 50 (20.8%) | 1.5 (56.2%), 2.0 (10.4%), 3.0 (33.3%) | pivot length=2, structure length=3, timeout (bars)=20, reward:risk=3.0 (14.6%) |

## Does tuning turn a losing strategy into a winner?

All 12 calendar years (2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026), 48 slice-years. **The tuned version was profitable in 14 of 48 slice-years and beat the fixed inputs in 23 of 48.** Chaining each slice's years together gives:

| pair | timeframe | fixed chained | tuned chained | profitable years | tuned beats fixed | ruined years | mean R tuned | mean R fixed |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| GBPUSD | H1 | +0.61% | +1.33% | 5/12 | 7/12 | 0 | +0.007 | +0.008 |
| GBPUSD | M15 | -3.48% | -4.63% | 2/12 | 5/12 | 0 | -0.125 | -0.087 |
| USDJPY | H1 | -83.22% | -99.20% | 3/12 | 5/12 | 0 | -0.116 | -0.036 |
| USDJPY | M15 | -99.26% | -99.55% | 4/12 | 6/12 | 0 | -0.173 | -0.159 |

Compounding the four slice series together: the tuned account was wiped out (worse than -99.9%), the fixed version -99.88%. Mean R per trade across every slice-year: tuned -0.102 against fixed -0.069. Mean consecutive-window churn across every input and slice: 40% (worst 58%).

Read the percentages with the sizing in mind: USDJPY is quoted in yen, so the script's fixed 1 lot is a far larger position on a 1,000,000 JPY account than on the GBPUSD one. USDJPY percentage returns therefore move in tens while GBPUSD moves in tenths, one large USDJPY year can dominate a compounded figure, and mean R - P&L over the money at risk at entry - is the scale-free read of whether there is an edge.

1 of 48 slice-years reaches a mean R more than two standard errors above zero (best t +2.0); 12 of 48 have a positive mean R at all. With 48 independent slice-years tested, roughly 2 results at that threshold are expected from chance alone, so a lone nominally significant year (2023 GBPUSD H1) is not evidence of an edge unless it repeats in adjacent years.

**Bottom line: no, not in aggregate, and on average tuning made it worse.** Tuning was profitable in 14 of 48 slice-years and beat the fixed inputs in 23 of 48, which is a coin flip rather than a preference. Compounding those years: the tuned account was wiped out (worse than -99.9%), the fixed version -99.88%; the mean R per trade is -0.102 tuned against -0.069 fixed: the optimiser's selections were worse than leaving the script at its own inputs in 26 of 48 slice-years. The profitable years are selection noise inside that aggregate, not an edge: a setup that was genuinely tunable would beat the untuned version in most slices and earn a higher mean R, and this does neither.

Two details matter for reading the tables honestly. First, the optimiser sees four weeks and is then judged on one; with 108 combinations it will always find a training-window winner, so a positive in-sample number is guaranteed and only the out-of-sample column is evidence. Second, the fixed-input rows are re-measured here on the identical windows rather than copied from the fixed study, because that study compounded one account across eleven years while these slices restart each year.


## Reproducing

```bash
# one year at a time, newest first, writing the report after each year
python scripts/run_liquidity_sweep_optimise.py --out /path/to/results

# one slice
python scripts/run_liquidity_sweep_optimise.py --years 2026 --pairs GBPUSD --timeframes M15 --out /tmp/tune
```

Per-run artefacts (`summary.md`, `summary.json`, `windows.csv`, `trades.csv`, `equity_curve.png`) for every pair, timeframe, year and variant are written next to the study output, outside the repository.

Data is read from `$FBT_DATA_DIR`, then `data/raw/`, then the committed synthetic sample; `--data-dir` overrides all three. The broker's bars are not redistributed with the repository, and `scripts/make_sample_data.py` generates a deterministic synthetic sample for running the pipeline end to end without them. Nothing is committed unless `--commit` is passed.

