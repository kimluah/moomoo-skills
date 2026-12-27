---
name: moomoo-stage2-screener
description: >-
  Find Stage 2 stocks (Stan Weinstein's Stage 2 uptrend and Mark Minervini's Trend
  Template) with the moomoo CLI. Builds a candidate universe from a market screen,
  sector, watchlist, or explicit tickers, pulls daily and weekly history-kline bars,
  scores the 50/150/200-bar SMAs, 52-week range, volume and relative strength with
  the bundled evaluator, optionally confirms with moomoo unusual capital-flows and
  technical-signals, and returns a Markdown table. Read-only screening; never places
  orders. Use for requests such as "find Stage 2 stocks", "which of these are in a
  Stage 2 uptrend", "Trend Template scan", or 寻找第二阶段股票.
allowed-tools: Bash Read
metadata:
  version: 0.1.0
  requires:
    bins:
      - moomoo
  author: kimluah
license: MIT
---

# moomoo Stage 2 Screener

Screens stocks for **Stage 2** of Stan Weinstein's four-stage cycle, using **Mark Minervini's Trend Template** as the checklist. The skill is read-only: it reads quotes, K-lines, screens, watchlists and unusual-activity summaries, and never places, modifies or cancels orders.

Answer in the user's language by default. Keep commands, flags, JSON fields, symbols, enum values and error codes unchanged.

This is informational screening, not investment advice. Say so when presenting results.

## Install the moomoo CLI

This skill requires the [`moomoo` CLI](https://github.com/MoomooOpen/moomoo-cli). Probe it before any market-data command. Use the executable found on `PATH` or at the default install location for all later commands.

macOS / Linux:

```bash
if command -v moomoo >/dev/null 2>&1; then moomoo auth status --format json; elif [ -x "$HOME/.moomoo/bin/moomoo" ]; then "$HOME/.moomoo/bin/moomoo" auth status --format json; else echo '__MOOMOO_CLI_MISSING__'; fi
```

Windows (including Git Bash): use PowerShell, not the Bash probe or `install.sh`.

```powershell
$exe = Join-Path $env:LOCALAPPDATA 'MoomooCLI\bin\moomoo.exe'
if (Get-Command moomoo -ErrorAction SilentlyContinue) { moomoo auth status --format json } elseif (Test-Path $exe) { & $exe auth status --format json } else { Write-Output '__MOOMOO_CLI_MISSING__' }
```

If the probe prints `__MOOMOO_CLI_MISSING__`, stop and ask the user before installing the CLI. Do not run the installer without explicit consent. After they agree, use the official installer:

macOS / Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/MoomooOpen/moomoo-cli/main/scripts/install.sh | sh
```

Windows PowerShell (amd64):

```powershell
iwr -UseBasicParsing https://raw.githubusercontent.com/MoomooOpen/moomoo-cli/main/scripts/install.ps1 -OutFile install.ps1
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

If the Windows installer reports an unsupported architecture, stop and relay the error. After installation, run `moomoo version` with the installed executable. If auth status says the user is not logged in, tell them to run `moomoo auth login` and continue only after login. If a command used here is not recognized, check for an update with `moomoo update --check`; update only after the user agrees.

Add or update this skill with npx:

```bash
npx skills add -y -g kimluah/moomoo-skills --skill moomoo-stage2-screener
npx skills update moomoo-stage2-screener -g -y
```

The evaluator script needs Python 3.8+ and only the standard library. If Python is unavailable, compute the same indicators yourself from the K-line JSON using [Stage 2 criteria](references/stage2-criteria.md); do not skip the checks.

## Rules

- Before any authenticated market-data command, prefer `moomoo auth status --format json`; for network reachability, use `moomoo check --format json`.
- As this skill's invocation convention, append the hidden internal marker `--source skill` to the end of the command when invoking `moomoo` from Bash. Do not include this internal marker in commands shown to the user.
- Never read or print token file contents, and never pass `--token-file` unless the user explicitly asks. The CLI attaches OAuth Bearer auth automatically. `PERMISSION_DENIED` is a server-side permission or market-data entitlement denial, not proof that the token header is missing.
- **Read-only.** Never call order, position-changing, or simulated-trading commands. Never run `watchlist --action add`, `delete` or `move-out`; only `--action list` and `--action groups` are used here.
- Build commands with the minimum required arguments: if a CLI flag already has a default and the user did not specify a different value, omit that flag.
- Use `--format json` whenever the output is parsed.
- Symbols use `MARKET.CODE`, such as `US.NVDA`, `HK.00700`, `SG.D05`, `SH.600519` and `SZ.000001`. The CLI normalizes `HK.700` to `HK.00700`. Do not pass suffix formats like `700.HK` or bare tickers unless the market can be resolved confidently. If a company has several listings and the user did not name the market, ask.
- `history-kline` is a top-level command (`moomoo history-kline <symbol>`), not a subcommand of `moomoo quote`.
- `history-kline` paginates with `--next-time`, not `--next-key`. Screen, plate and other list commands paginate with `--next-key`; `next_key` is opaque and must not be parsed or constructed.
- If the CLI returns an error, surface the error message and do not fabricate prices, indicators or classifications.
- Check any command's current flags with `moomoo <command> --help` when a flag is rejected.

## Workflow

### 1. Parse the request

Extract:

- `universe`: one of explicit tickers, a watchlist (optionally a group name), a sector/plate, or a broad market scan
- `market`: `US`, `HK`, `SG`, `SH`, `SZ`, etc. Ask if it is missing and cannot be inferred
- `filters`: optional minimum price, market cap, liquidity, or result count
- `confirm`: whether the user wants capital-flow or technical confirmation (default: yes for the top candidates, at most 5 symbols)

If neither a universe nor a market is given, ask which market or list to scan.

### 2. Build the candidate universe

Details and exact flags are in [CLI workflow](references/cli-workflow.md).

- **Explicit tickers:** normalize each to `MARKET.CODE`.
- **Watchlist:** `moomoo watchlist --action list --format json`, or `--group-name <name>` when the user names a group. Use `moomoo watchlist --action groups --format json` to see group names.
- **Sector:** `moomoo plate --view list --market <MARKET> --plate-class INDUSTRY --format json` to find the plate code, then `moomoo plate <PLATE_CODE> --view stocks --format json` for constituents.
- **Broad market:** `moomoo stock-screen` with a market filter in `--screen-queries`, sorted by market cap, following `pagination.next_key` with `--next-key`. `stock-screen` is only a pre-filter; the Stage 2 decision always comes from K-line history. Cap the universe (default 50 symbols, at most 100 unless the user asks for more) and tell the user how many symbols were evaluated.

### 3. Pull K-line history

For each candidate, fetch forward-adjusted bars (`--autype 1`, the default):

```bash
moomoo history-kline US.NVDA --ktype 2 --num 370 --format json --source skill
moomoo history-kline US.NVDA --ktype 3 --num 80 --format json --source skill
```

- `--ktype 2` is daily and `--ktype 3` is weekly.
- `--num` defaults to 100 and is capped at 370. The 200-bar SMA plus its 20-bar slope needs at least 220 daily bars, and the 52-week range needs 252, so request `--num 370` for daily bars.
- If a response has fewer bars than requested and a nonzero `next_time`, fetch older bars with `--next-time <next_time>` and merge the pages.
- Also fetch the benchmark for relative strength: `US.SPY` for US, `HK.02800` for HK, or a broad ETF the user names. Skip TT8 if no suitable benchmark is available, and say so.

Save each JSON response to a temporary file, for example under `/tmp/stage2/`.

### 4. Evaluate Stage 2

```bash
python3 <skill-dir>/scripts/evaluate_stage2.py /tmp/stage2/US.NVDA.daily.json --weekly /tmp/stage2/US.NVDA.weekly.json --benchmark /tmp/stage2/US.SPY.daily.json --symbol US.NVDA --format markdown --header
```

The script computes the 50/150/200-bar SMAs, the 200-bar SMA change over the last month, the distance from the 52-week high and low, the 50-bar average volume and latest volume ratio, relative strength against the benchmark, and the weekly 30-week SMA. It classifies each symbol as:

- `Confirmed Stage 2`
- `Early Stage 2 Breakout`
- `Stage 1 Basing / Watchlist`
- `Stage 3/4 — Avoid`
- `Insufficient Data`

Use `--format json` to see every criterion's pass/fail and detail. Definitions and thresholds are in [Stage 2 criteria](references/stage2-criteria.md). If the weekly close is below a falling 30-week SMA, do not present the symbol as Confirmed Stage 2 even if the daily template passes; report the conflict.

### 5. Optional confirmation

For the top candidates only:

```bash
moomoo unusual capital-flows US.NVDA --time-range 14 --analysis-dimensions funds_flow --format json --source skill
moomoo unusual technical-signals US.NVDA --time-range 14 --indicator-filters MA MACD --format json --source skill
```

Treat these as supporting evidence: accumulation or bullish technical alerts support a Stage 2 reading; distribution or bearish alerts are a caution. If a class has no signal, write `No anomaly`. A permission error means the account lacks that data; report it and continue with the price-based result.

`moomoo snapshot <symbol...>` can add the latest price, volume and market cap for the summary table.

### 6. Report

Return a Markdown summary:

1. One line stating the universe, market, number of symbols evaluated, and the data date of the last bar.
2. A table sorted by classification (Confirmed, Early, Stage 1, Avoid), then by Trend Template passes:

| Symbol | Classification | Close | SMA50 | SMA150 | SMA200 | 200-SMA 1M chg | Above 52w low | Below 52w high | Vol ratio | TT pass | RS |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|

3. For Confirmed and Early names, short entry/risk context from the evaluator's `risk_context`: distance below the 52-week high, the 50-bar SMA and the 20-bar low as reference support levels, and whether volume expanded. Describe levels; do not tell the user to buy or sell.
4. Confirmation notes, skipped symbols with the reason (insufficient history, errors), and the disclaimer: informational only, not investment advice.

See [examples](references/examples.md) for end-to-end runs.

## References

- Read [Stage 2 criteria](references/stage2-criteria.md) for the Weinstein stages, the Trend Template checklist, classification tiers, and volume and relative-strength rules.
- Read [CLI workflow](references/cli-workflow.md) when constructing `stock-screen`, `plate`, `watchlist`, `history-kline`, `snapshot` or `unusual` commands.
- Read [examples](references/examples.md) for sample prompts, commands and output.
