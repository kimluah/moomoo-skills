# moomoo CLI Workflow for Stage 2 Screening

Commands and flags below were checked against `MoomooOpen/moomoo-agent-hub` (`skills/quote-trade-skills/moomoo-quote/references/cli-parameters.md`, `dictionaries.md`, `pagination.md`, and the unusual-skills `SKILL.md` files) and against `moomoo <command> --help` from moomoo CLI v0.10.0. If a flag is rejected, run `moomoo <command> --help` and follow the installed CLI.

Commands run by the agent end with the internal marker `--source skill`. Leave it out of commands shown to the user.

## Symbols

`MARKET.CODE`: `US.NVDA`, `US.AAPL`, `HK.00700`, `SH.600519`, `SZ.000001`, `JP.7203`. `SG` is a documented market prefix (for example `SG.D05`). Hong Kong numeric codes are padded to five digits.

## Auth and connectivity

```bash
moomoo auth status --format json
moomoo check --format json
moomoo version
```

## Universe

### Watchlist (read only)

```bash
moomoo watchlist --action groups --format json
moomoo watchlist --action list --format json
moomoo watchlist --action list --group-name "Tech" --format json
```

`--action` values: `groups/list/add/delete/move-out` (default `list`). `--group-name` defaults to `All`. `--group-type` values: `ALL/CUSTOM/SYSTEM` (default `ALL`). Never use `add`, `delete` or `move-out` in this skill.

### Sector / plate

```bash
moomoo plate --view list --market US --plate-class INDUSTRY --format json
moomoo plate US.LIST<code> --view stocks --format json
moomoo plate HK.00700 --view owner --format json
```

- `--view`: `list/stocks/owner` (default `list`).
- `--market`: `HK/US/SH/SZ/SG/JP/AU/CA/MY/KR` (default `HK`).
- `--plate-class`: `ALL/INDUSTRY/REGION/CONCEPT/OTHER` (default `ALL`); `REGION` is SH/SZ only.
- `--view stocks` takes the plate code as the positional symbol, for example `moomoo plate HK.LIST1045 --view stocks`. Use a code returned by `--view list`.
- Optional: `--sort-field` (for example `MARKET_VAL`, `CHANGE_RATIO_250_DAYS`), `--ascend`, `--limit` (default 200), `--next-key`.

### Broad market screen

```bash
moomoo stock-screen --screen-queries '[{"simple_field_query":{"simple_field":1,"screen_value_list":[2]}}]' --limit 50 --format json
```

Flags: `--screen-queries`, `--retrieve-queries`, `--sort`, `--sorts` (JSON strings), `--limit` (default 20), `--next-key`, plus optional `--user-stock-list-mode` (0/1/2), `--watchlist-stock-ids`, `--holding-stock-ids`.

Defaults printed by `moomoo stock-screen --help`:

- `--screen-queries`: `[{"simple_field_query":{"simple_field":1,"screen_value_list":[1]}}]`
- `--retrieve-queries`: `[{"simple_property":{"name":2201}},{"simple_property":{"name":2301}}]`
- `--sort`: `{"direction":2,"simple_property":{"name":2301}}`

Field meanings, from moomoo's screening reference:

- `simple_field` 1 is Market; `screen_value_list`: 1=HK, 2=US, 3=CN, 4=SG, 5=CA, 6=AU, 7=JA, 8=MY.
- `simple_property` 2201 is last price (×1e3) and 2301 is total market cap (×1e3).
- `sort.direction`: 1 ascending, 2 descending.
- `indicator_pattern_query` with `"name": 1` is MA bullish alignment, and `"period_type": 11` is daily. It can narrow a large universe, but it does not replace the K-line evaluation.

Optional pre-filter for daily MA bullish alignment in US stocks:

```bash
moomoo stock-screen --screen-queries '[{"simple_field_query":{"simple_field":1,"screen_value_list":[2]}},{"indicator_pattern_query":{"name":1,"period_type":11}}]' --limit 50 --format json
```

Results are in `data.items[]` with `code` and `name`. Continue with `--next-key '<pagination.next_key>'` while `pagination.has_more` is true. `stock-screen` supports HK/US/CN/SG/CA/AU/JA/MY.

`moomoo rank turnover --market US --count 50 --format json` is a fallback universe of liquid names. `rank` types: `volume/turnover/gainers/losers/amplitude`; `--market` `HK/US/CN`.

## K-line history

`history-kline` is a top-level command:

```bash
moomoo history-kline US.NVDA --ktype 2 --num 370 --format json
moomoo history-kline US.NVDA --ktype 3 --num 80 --format json
moomoo history-kline HK.00700 --ktype 2 --start 2025-06-01 --end 2026-12-27 --num 370 --format json
moomoo history-kline US.NVDA --ktype 2 --num 370 --next-time <next_time> --format json
```

| Flag | Meaning |
|---|---|
| `--start`, `--end` | `yyyy-MM-dd`, inclusive. `--end` defaults to today; `--start` defaults to a date inferred backward from the end by `--num` |
| `--num` | Bars to return, default 100, max 370 |
| `--ktype` | Default 2 (daily). 2=day, 3=week, 4=month |
| `--autype` | Default 1 (forward adjusted). 0=none, 1=forward, 2=backward. `history-kline` accepts 0–2 |
| `--next-time` | Backward pagination cursor in milliseconds from the previous response. Takes precedence over `--end` |

Read the cursor from `data.next_time`, then `pagination.next_time` or top-level `next_time`. Stop when it is missing or zero.

JSON bars are under `data.kline_list`. `history-kline` bars use `open`, `high`, `low`, `close`, `volume` and a time field (`time_key` or `time`). The latest-bars command `moomoo kline` uses `open_price`, `high_price`, `low_price`, `close_price`; the evaluator accepts both, but `kline --num` is also capped (range 1–370), so prefer `history-kline`.

## Snapshot

```bash
moomoo snapshot US.NVDA HK.00700 --format json
```

Batch snapshots, up to 400 symbols per request. No other flags.

## Unusual activity confirmation

```bash
moomoo unusual capital-flows US.NVDA --time-range 14 --format json
moomoo unusual capital-flows HK.00700 --time-range 7 --analysis-dimensions funds_distribution funds_broker --format json
moomoo unusual technical-signals US.NVDA --time-range 14 --format json
moomoo unusual technical-signals HK.00700 --time-range 7 --indicator-filters MA MACD --format json
```

- Both take exactly one symbol.
- `--time-range`: natural-day lookback, default 7.
- `--language-id`: 0 zh-CN, 1 zh-TW, 2 en, 4 th, 5 ja.
- `capital-flows --analysis-dimensions`: `funds_distribution`, `funds_broker`, `funds_flow`, `short_sell_number`, `short_sell_ratio`, `short_sell_number_and_ratio`. Omit for the full scan.
- `technical-signals --indicator-filters`: `CCI`, `KDJ`, `BIAS`, `AR`, `BR`, `VR`, `PSY`, `OSC`, `WMSR`, `MACD`, `BOLL`, `MA`, `RSI6`, `RSI12`, `RSI24`. Omit for the full scan.
- Both flags accept repeated values or a comma-separated list.

## Evaluator

```bash
python3 scripts/evaluate_stage2.py daily.json [more_pages.json ...] --weekly weekly.json --benchmark benchmark_daily.json --symbol US.NVDA --format json
python3 scripts/evaluate_stage2.py - --symbol HK.00700 --format markdown --header < daily.json
```

Several daily page files are merged and de-duplicated by time. Exit code 2 means the input could not be read or contained no bars.
