# Examples

Three end-to-end runs. Commands the agent executes end with `--source skill`; the examples below show the user-facing form without it. Output tables are illustrative: the numbers come from synthetic series run through `scripts/evaluate_stage2.py`, not from live market data.

## 1. US tech Stage 2 scan

**User:** Find Stage 2 stocks among large US tech names.

**Steps**

```bash
moomoo auth status --format json
moomoo plate --view list --market US --plate-class INDUSTRY --format json
# pick the technology plate code from the list, then:
moomoo plate <US_TECH_PLATE_CODE> --view stocks --sort-field MARKET_VAL --limit 50 --format json
mkdir -p /tmp/stage2
moomoo history-kline US.SPY --ktype 2 --num 370 --format json > /tmp/stage2/US.SPY.daily.json
moomoo history-kline US.NVDA --ktype 2 --num 370 --format json > /tmp/stage2/US.NVDA.daily.json
moomoo history-kline US.NVDA --ktype 3 --num 80 --format json > /tmp/stage2/US.NVDA.weekly.json
# repeat the two history-kline calls for each constituent, up to the universe cap
python3 scripts/evaluate_stage2.py /tmp/stage2/US.NVDA.daily.json --weekly /tmp/stage2/US.NVDA.weekly.json --benchmark /tmp/stage2/US.SPY.daily.json --symbol US.NVDA --format markdown --header
moomoo unusual capital-flows US.NVDA --time-range 14 --analysis-dimensions funds_flow --format json
moomoo unusual technical-signals US.NVDA --time-range 14 --indicator-filters MA --format json
```

**Expected output**

Scanned 50 US technology constituents from the plate list; last daily bar 2026-12-24.

| Symbol | Classification | Close | SMA50 | SMA150 | SMA200 | 200-SMA 1M chg | Above 52w low | Below 52w high | Vol ratio | TT pass | RS |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| US.NVDA | Confirmed Stage 2 | 120.47 | 110.94 | 93.53 | 84.82 | 8.53% | 153.5% | 1.0% | 1.00 | 8/8 | pass |
| US.XXXX | Early Stage 2 Breakout | 64.10 | 60.42 | 60.13 | 60.01 | 0.09% | 23.8% | 1.0% | 1.80 | 7/8 | pass |
| US.YYYY | Stage 1 Basing / Watchlist | 62.50 | 60.28 | 60.08 | 59.99 | 0.05% | 9.8% | 15.5% | 1.00 | 6/8 | fail |
| US.ZZZZ | Stage 3/4 — Avoid | 46.07 | 51.24 | 63.83 | 70.12 | -6.71% | 1.0% | 55.1% | 1.00 | 0/8 | fail |

- US.NVDA: 1.0% below its 52-week high; the 50-day SMA (110.94) is the nearest reference support. Weekly close is above a rising 30-week SMA. Capital-flow check: no anomaly.
- US.XXXX: broke out of a flat base on 1.8× average volume, but is only 23.8% above its 52-week low, so TT6 has not passed yet.

Informational only; not investment advice.

## 2. Hong Kong blue-chip Stage 2 scan

**User:** 帮我找港股蓝筹里处于第二阶段的股票

**Steps**

```bash
moomoo auth status --format json
moomoo stock-screen --screen-queries '[{"simple_field_query":{"simple_field":1,"screen_value_list":[1]}}]' --limit 50 --format json
moomoo history-kline HK.02800 --ktype 2 --num 370 --format json > /tmp/stage2/HK.02800.daily.json
moomoo history-kline HK.00700 --ktype 2 --num 370 --format json > /tmp/stage2/HK.00700.daily.json
moomoo history-kline HK.00700 --ktype 3 --num 80 --format json > /tmp/stage2/HK.00700.weekly.json
python3 scripts/evaluate_stage2.py /tmp/stage2/HK.00700.daily.json --weekly /tmp/stage2/HK.00700.weekly.json --benchmark /tmp/stage2/HK.02800.daily.json --symbol HK.00700 --format markdown --header
```

The screen is sorted by market cap by default, so the first page is the largest HK listings. Follow `pagination.next_key` only if the user wants a larger universe, and keep the cap.

**Expected output**

扫描了港股市值最大的 50 只股票；最后一根日 K 线日期为 2026-12-24。

| Symbol | Classification | Close | SMA50 | SMA150 | SMA200 | 200-SMA 1M chg | Above 52w low | Below 52w high | Vol ratio | TT pass | RS |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| HK.00700 | Confirmed Stage 2 | 120.47 | 110.94 | 93.53 | 84.82 | 8.53% | 153.5% | 1.0% | 1.00 | 8/8 | pass |
| HK.09988 | Stage 3/4 — Avoid | 83.53 | 95.01 | 88.22 | 80.81 | 5.09% | 73.9% | 20.4% | 1.00 | 6/8 | pass |

- HK.09988：前期上涨后见顶回落，股价跌破 50 日和 150 日均线，50 日均线向下，属于第三阶段特征，列入回避。

仅供参考，不构成投资建议。

## 3. Watchlist Stage 2 health check

**User:** Check which stocks on my watchlist are still in Stage 2.

**Steps**

```bash
moomoo auth status --format json
moomoo watchlist --action list --format json
moomoo snapshot US.NVDA HK.00700 SG.D05 --format json
moomoo history-kline SG.D05 --ktype 2 --num 370 --format json > /tmp/stage2/SG.D05.daily.json
moomoo history-kline SG.D05 --ktype 3 --num 80 --format json > /tmp/stage2/SG.D05.weekly.json
python3 scripts/evaluate_stage2.py /tmp/stage2/SG.D05.daily.json --weekly /tmp/stage2/SG.D05.weekly.json --symbol SG.D05 --format json
```

Use the symbols returned by the watchlist. Compare each symbol with a benchmark from its own market; if a market has no benchmark in the run, TT8 is reported as `n/a`. Do not add or remove watchlist symbols.

**Expected output**

Checked 3 watchlist symbols; last daily bar 2026-12-24.

| Symbol | Classification | Close | SMA50 | SMA150 | SMA200 | 200-SMA 1M chg | Above 52w low | Below 52w high | Vol ratio | TT pass | RS |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| US.NVDA | Confirmed Stage 2 | 120.47 | 110.94 | 93.53 | 84.82 | 8.53% | 153.5% | 1.0% | 1.00 | 7/7 | n/a |
| HK.00700 | Stage 1 Basing / Watchlist | 62.50 | 60.28 | 60.08 | 59.99 | 0.05% | 9.8% | 15.5% | 1.00 | 6/7 | n/a |
| SG.D05 | Stage 3/4 — Avoid | 46.07 | 51.24 | 63.83 | 70.12 | -6.71% | 1.0% | 55.1% | 1.00 | 0/7 | n/a |

- HK.00700 is basing around a flat 200-day SMA and is only 9.8% above its 52-week low, so it is not in Stage 2.
- SG.D05 is below a falling 200-day SMA: Stage 4.

Informational only; not investment advice.
