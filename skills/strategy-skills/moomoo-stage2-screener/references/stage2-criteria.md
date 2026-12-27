# Stage 2 Criteria

Definitions used by `moomoo-stage2-screener` and `scripts/evaluate_stage2.py`. Informational only; not investment advice.

## Stan Weinstein's four-stage cycle

Weinstein reads the **30-week moving average** (about 150 trading days) on weekly charts.

| Stage | Name | Price vs 30-week MA | 30-week MA slope | Volume | What it means |
|---|---|---|---|---|---|
| 1 | Basing | Oscillates around the MA after a decline | Flattens after falling | Dries up, occasional accumulation spikes | Sellers are exhausted; watch for a breakout |
| 2 | Advancing | Above the MA, higher highs and higher lows | Turns up and rises | Expands on advances, contracts on pullbacks | The uptrend. This is the stage the screener looks for |
| 3 | Topping | Churns around a flattening MA after the advance | Flattens after rising | Heavy volume without progress | Distribution; avoid new longs |
| 4 | Declining | Below the MA, lower highs and lower lows | Turns down and falls | Expands on declines | Downtrend; avoid |

The evaluator uses daily bars for the checklist (the 150-bar SMA is the daily proxy for the 30-week MA) and, when weekly bars are supplied, checks the weekly close against the 30-week SMA and whether that SMA is rising over the last 4 weeks.

## Mark Minervini's Trend Template

A stock is in a confirmed Stage 2 uptrend when all eight are true:

| ID | Criterion | Evaluator rule |
|---|---|---|
| TT1 | Price is above the 150-day and 200-day moving averages | `close > SMA150` and `close > SMA200` |
| TT2 | The 150-day MA is above the 200-day MA | `SMA150 > SMA200` |
| TT3 | The 200-day MA is trending up for at least 1 month | `SMA200` today `>` `SMA200` 20 trading days ago (4 weeks on weekly bars) |
| TT4 | The 50-day MA is above the 150-day and 200-day MAs | `SMA50 > SMA150` and `SMA50 > SMA200` |
| TT5 | Price is above the 50-day MA | `close > SMA50` |
| TT6 | Price is at least 30% above its 52-week low | `close >= 1.30 * low_52w` |
| TT7 | Price is within 25% of its 52-week high | `close >= 0.75 * high_52w` |
| TT8 | Relative strength rating is strong (Minervini prefers 70+, ideally 80–90) | Proxy: the stock's ~12-month return (250 daily bars or 52 weekly bars) is greater than the benchmark's over the same span. Without a benchmark, TT8 is `null` (not evaluated) |

All moving averages are simple moving averages (SMA) of closing prices. The 52-week high uses bar highs and the 52-week low uses bar lows over the last 252 daily bars (52 weekly bars), or over all available bars if fewer, with a warning.

## Classification tiers

| Tier | Rule |
|---|---|
| `Confirmed Stage 2` | TT1–TT7 all pass, and TT8 passes or was not evaluated |
| `Early Stage 2 Breakout` | TT1–TT7 pass but TT8 fails (price trend qualifies, relative strength lags); **or** close is above SMA50, SMA150 and SMA200, the 200-bar SMA is flat to rising (1-month change >= −1%), and price is within 15% of its 52-week high or closed above the prior 10-bar high, while the full template is not yet complete |
| `Stage 1 Basing / Watchlist` | Not Stage 2, 3 or 4: price basing around a flat 200-bar SMA (1-month change within ±1%), or above the long SMA with an incomplete template |
| `Stage 3/4 — Avoid` | **Stage 3:** SMA150 > SMA200, price at least 30% above the 52-week low, close below SMA50 and SMA150, SMA50 falling, close still within 5% of SMA200 and within 35% of the 52-week high. **Stage 4:** close below SMA200 while SMA200 is falling or SMA50 is below SMA200; or close below SMA150 with SMA50 < SMA150 < SMA200 |
| `Insufficient Data` | Fewer than 220 daily bars (200 for SMA200 plus 20 for its slope) |

Weekly conflict: if the daily result is `Confirmed Stage 2` but the weekly close is below the 30-week SMA, the evaluator adds a warning. Report the symbol as not confirmed until the weekly chart agrees.

## Volume rules

- `avg_volume_50`: mean volume of the 50 bars **before** the latest bar, so a spike does not dilute its own baseline.
- `volume_ratio`: latest volume / `avg_volume_50`.
- `volume_expansion`: true when `volume_ratio >= 1.4` and the latest bar closed higher than the previous bar. Breakouts from a Stage 1 base on expanding volume are stronger Stage 2 evidence.
- `volume_trend_ratio`: 10-bar average volume / `avg_volume_50`. Above 1.1 suggests rising participation.
- Pullbacks on lighter volume than advances are healthy in Stage 2. This is judged visually or from the bar series; the evaluator does not score it.
- Volume confirms; it is not one of the eight Trend Template criteria.

## Relative strength rules

- TT8 uses a benchmark from the same market, for example `US.SPY` for US stocks or `HK.02800` for Hong Kong stocks.
- `rs_spread_pct` = stock 12-month return − benchmark 12-month return, in percentage points. Positive means the stock outperformed.
- A true IBD-style RS rating is a percentile rank across the whole market. When scanning many symbols, rank candidates by their 12-month return and treat the top of the list as the strongest; mention that this is a ranking within the scanned universe, not a market-wide RS rating.
- Leaders usually show relative strength before or as they break out. A Stage 2 price template with lagging RS is reported as `Early Stage 2 Breakout`.

## Entry and risk context

The evaluator reports descriptive levels only:

- `pct_below_52w_high`: how extended or close to the high the stock is. Minervini prefers buying near a pivot, not far above it.
- `sma50` and `low_20` (lowest low of the last 20 bars): nearby reference support.
- `reference_support`: the higher of those two levels that is still below the close.

Never present these as instructions to buy or sell.
