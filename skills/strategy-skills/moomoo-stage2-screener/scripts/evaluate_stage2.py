#!/usr/bin/env python3
"""Evaluate Stan Weinstein stages and Mark Minervini's Trend Template from moomoo K-line JSON.

Reads the JSON printed by `moomoo quote history-kline <symbol> --format json`
(or `moomoo history-kline ...`) from a file, several page files, or stdin, and
prints a structured JSON result or a Markdown table row.

Standard library only (Python 3.8+). Informational only; not investment advice.
"""

import argparse
import datetime as _dt
import json
import math
import sys

VERSION = "0.1.0"

# Windows (trading days for daily bars, weeks for weekly bars)
SMA_SHORT = 50
SMA_MID = 150
SMA_LONG = 200
SLOPE_LOOKBACK = 20          # ~1 month of daily bars, per Minervini ("at least 1 month")
WEEKLY_SLOPE_LOOKBACK = 4    # ~1 month of weekly bars
YEAR_BARS_DAILY = 252
YEAR_BARS_WEEKLY = 52
VOL_WINDOW = 50
VOL_RECENT = 10
RS_LOOKBACK_DAILY = 250
RS_LOOKBACK_WEEKLY = 52

# Thresholds
ABOVE_LOW_MIN_PCT = 30.0      # TT6: >= 30% above 52-week low
BELOW_HIGH_MAX_PCT = 25.0    # TT7: within 25% of 52-week high
FLAT_SLOPE_PCT = 1.0         # |200-bar SMA change over lookback| <= 1% counts as flat
VOL_EXPANSION_RATIO = 1.4    # latest volume >= 1.4x the prior 50-bar average
EARLY_BREAKOUT_HIGH_PCT = 15.0
EARLY_BREAKOUT_LOOKBACK = 10

TIER_CONFIRMED = "Confirmed Stage 2"
TIER_EARLY = "Early Stage 2 Breakout"
TIER_BASING = "Stage 1 Basing / Watchlist"
TIER_AVOID = "Stage 3/4 \u2014 Avoid"
TIER_INSUFFICIENT = "Insufficient Data"


class KlineError(ValueError):
    pass


# --------------------------------------------------------------------------- parsing

_LIST_KEYS = ("kline_list", "kl_list", "kline", "klines", "list", "items", "records", "bars", "data", "result")
_CLOSE_KEYS = ("close", "close_price", "closePrice", "last_close")
_OPEN_KEYS = ("open", "open_price", "openPrice")
_HIGH_KEYS = ("high", "high_price", "highPrice")
_LOW_KEYS = ("low", "low_price", "lowPrice")
_VOL_KEYS = ("volume", "vol", "turnover_volume")
_TIME_KEYS = ("time_key", "time", "timestamp", "date", "datetime", "time_stamp")


def _first(d, keys):
    for k in keys:
        if k in d and d[k] is not None and d[k] != "":
            return d[k]
    return None


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return f


def _looks_like_bar(d):
    return isinstance(d, dict) and _first(d, _CLOSE_KEYS) is not None


def find_bars(obj, _depth=0):
    """Locate the list of K-line bars inside common moomoo JSON envelopes."""
    if _depth > 8 or obj is None:
        return None
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj) and any(_looks_like_bar(x) for x in obj):
            return obj
        # A list of pages/envelopes: merge them.
        merged = []
        for x in obj:
            found = find_bars(x, _depth + 1)
            if found:
                merged.extend(found)
        return merged or None
    if isinstance(obj, dict):
        if _looks_like_bar(obj):
            return [obj]
        for key in _LIST_KEYS:
            if key in obj:
                found = find_bars(obj[key], _depth + 1)
                if found:
                    return found
        for key, val in obj.items():
            if key in _LIST_KEYS or not isinstance(val, (dict, list)):
                continue
            found = find_bars(val, _depth + 1)
            if found:
                return found
    return None


def _parse_time(v):
    """Return a sortable key (epoch seconds) or None."""
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        t = float(v)
        return t / 1000.0 if t > 1e11 else t
    s = str(v).strip()
    if not s:
        return None
    if s.replace(".", "", 1).isdigit():
        t = float(s)
        return t / 1000.0 if t > 1e11 else t
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            return _dt.datetime.strptime(s[:19] if "T" in s else s, fmt).replace(tzinfo=_dt.timezone.utc).timestamp()
        except ValueError:
            continue
    return None


def normalise_bars(raw_bars):
    """Convert raw bar dicts to sorted, de-duplicated bars with numeric fields."""
    bars = []
    for i, b in enumerate(raw_bars or []):
        if not isinstance(b, dict):
            continue
        close = _num(_first(b, _CLOSE_KEYS))
        if close is None or close <= 0:
            continue
        high = _num(_first(b, _HIGH_KEYS))
        low = _num(_first(b, _LOW_KEYS))
        vol = _num(_first(b, _VOL_KEYS))
        t_raw = _first(b, _TIME_KEYS)
        bars.append({
            "t": _parse_time(t_raw),
            "label": None if t_raw is None else str(t_raw),
            "order": i,
            "open": _num(_first(b, _OPEN_KEYS)),
            "high": high if high is not None and high > 0 else close,
            "low": low if low is not None and low > 0 else close,
            "close": close,
            "volume": vol,
        })
    if bars and all(b["t"] is not None for b in bars):
        bars.sort(key=lambda b: b["t"])
        dedup = {}
        for b in bars:
            dedup[b["t"]] = b  # later pages overwrite duplicates
        bars = [dedup[k] for k in sorted(dedup)]
    return bars


def load_json_documents(paths):
    """Read one or more JSON documents. '-' or no path reads stdin. Also accepts concatenated JSON."""
    docs = []
    if not paths or paths == ["-"]:
        text = sys.stdin.read()
        docs.extend(_decode_many(text, "<stdin>"))
        return docs
    for p in paths:
        if p == "-":
            text = sys.stdin.read()
        else:
            with open(p, "r", encoding="utf-8") as fh:
                text = fh.read()
        docs.extend(_decode_many(text, p))
    return docs


def _decode_many(text, name):
    text = text.strip()
    if not text:
        raise KlineError(f"{name}: empty input")
    dec = json.JSONDecoder()
    out = []
    idx = 0
    while idx < len(text):
        try:
            obj, end = dec.raw_decode(text, idx)
        except json.JSONDecodeError as exc:
            raise KlineError(f"{name}: invalid JSON ({exc})")
        out.append(obj)
        idx = end
        while idx < len(text) and text[idx].isspace():
            idx += 1
    return out


def bars_from_documents(docs):
    raw = []
    for d in docs:
        found = find_bars(d)
        if found:
            raw.extend(found)
    return normalise_bars(raw)


# --------------------------------------------------------------------------- indicators

def sma(values, window, end=None):
    """Simple moving average of the `window` values ending at index `end` (inclusive)."""
    if end is None:
        end = len(values) - 1
    start = end - window + 1
    if window <= 0 or start < 0 or end >= len(values):
        return None
    return sum(values[start:end + 1]) / window


def pct_change(new, old):
    if new is None or old is None or old == 0:
        return None
    return (new / old - 1.0) * 100.0


def _round(v, nd=4):
    return None if v is None else round(v, nd)


def compute_metrics(bars, timeframe="daily", benchmark_bars=None):
    closes = [b["close"] for b in bars]
    n = len(bars)
    weekly = timeframe == "weekly"
    year_bars = YEAR_BARS_WEEKLY if weekly else YEAR_BARS_DAILY
    slope_lb = WEEKLY_SLOPE_LOOKBACK if weekly else SLOPE_LOOKBACK
    rs_lb = RS_LOOKBACK_WEEKLY if weekly else RS_LOOKBACK_DAILY

    last = bars[-1] if bars else None
    m = {
        "bars": n,
        "timeframe": timeframe,
        "last_time": last["label"] if last else None,
        "close": last["close"] if last else None,
    }
    m["sma50"] = sma(closes, SMA_SHORT)
    m["sma150"] = sma(closes, SMA_MID)
    m["sma200"] = sma(closes, SMA_LONG)
    m["sma200_prev"] = sma(closes, SMA_LONG, n - 1 - slope_lb) if n else None
    m["sma200_slope_pct"] = pct_change(m["sma200"], m["sma200_prev"])
    m["sma150_prev"] = sma(closes, SMA_MID, n - 1 - slope_lb) if n else None
    m["sma150_slope_pct"] = pct_change(m["sma150"], m["sma150_prev"])
    m["sma50_prev"] = sma(closes, SMA_SHORT, n - 1 - slope_lb) if n else None
    m["sma50_slope_pct"] = pct_change(m["sma50"], m["sma50_prev"])

    window = bars[-year_bars:] if bars else []
    m["range_bars"] = len(window)
    m["high_52w"] = max(b["high"] for b in window) if window else None
    m["low_52w"] = min(b["low"] for b in window) if window else None
    c = m["close"]
    m["pct_above_52w_low"] = pct_change(c, m["low_52w"])
    m["pct_below_52w_high"] = (1.0 - c / m["high_52w"]) * 100.0 if c and m["high_52w"] else None

    vols = [b["volume"] for b in bars]
    m["latest_volume"] = vols[-1] if vols else None
    prior = [v for v in vols[-1 - VOL_WINDOW:-1] if v is not None] if n > 1 else []
    m["avg_volume_50"] = sum(prior) / len(prior) if len(prior) >= VOL_WINDOW // 2 else None
    m["volume_ratio"] = (m["latest_volume"] / m["avg_volume_50"]
                         if m["latest_volume"] is not None and m["avg_volume_50"] else None)
    recent = [v for v in vols[-VOL_RECENT:] if v is not None]
    m["avg_volume_10"] = sum(recent) / len(recent) if len(recent) == VOL_RECENT else None
    m["volume_trend_ratio"] = (m["avg_volume_10"] / m["avg_volume_50"]
                               if m["avg_volume_10"] is not None and m["avg_volume_50"] else None)
    m["up_day"] = (closes[-1] > closes[-2]) if n >= 2 else None

    prior_high_window = bars[-1 - EARLY_BREAKOUT_LOOKBACK:-1] if n > 1 else []
    m["prior_10_high"] = max(b["high"] for b in prior_high_window) if prior_high_window else None
    m["low_20"] = min(b["low"] for b in bars[-20:]) if bars else None

    # Relative strength
    m["return_pct"] = pct_change(closes[-1], closes[-1 - rs_lb]) if n > rs_lb else None
    m["benchmark_return_pct"] = None
    m["rs_spread_pct"] = None
    if benchmark_bars:
        bc = [b["close"] for b in benchmark_bars]
        if len(bc) > rs_lb:
            m["benchmark_return_pct"] = pct_change(bc[-1], bc[-1 - rs_lb])
        if m["return_pct"] is not None and m["benchmark_return_pct"] is not None:
            m["rs_spread_pct"] = m["return_pct"] - m["benchmark_return_pct"]
    return m


def evaluate_criteria(m, benchmark_supplied):
    c = m["close"]
    s50, s150, s200 = m["sma50"], m["sma150"], m["sma200"]

    def crit(cid, name, ok, detail):
        return {"id": cid, "name": name, "pass": None if ok is None else bool(ok), "detail": detail}

    def have(*vals):
        return all(v is not None for v in vals)

    out = []
    out.append(crit("TT1", "Close above the 150-bar and 200-bar SMA",
                    (c > s150 and c > s200) if have(c, s150, s200) else None,
                    f"close={_round(c)} sma150={_round(s150)} sma200={_round(s200)}"))
    out.append(crit("TT2", "150-bar SMA above the 200-bar SMA",
                    (s150 > s200) if have(s150, s200) else None,
                    f"sma150={_round(s150)} sma200={_round(s200)}"))
    out.append(crit("TT3", "200-bar SMA trending up for at least 1 month",
                    (m["sma200"] > m["sma200_prev"]) if have(m["sma200"], m["sma200_prev"]) else None,
                    f"change={_round(m['sma200_slope_pct'], 2)}%"))
    out.append(crit("TT4", "50-bar SMA above the 150-bar and 200-bar SMA",
                    (s50 > s150 and s50 > s200) if have(s50, s150, s200) else None,
                    f"sma50={_round(s50)} sma150={_round(s150)} sma200={_round(s200)}"))
    out.append(crit("TT5", "Close above the 50-bar SMA",
                    (c > s50) if have(c, s50) else None,
                    f"close={_round(c)} sma50={_round(s50)}"))
    out.append(crit("TT6", "Close at least 30% above the 52-week low",
                    (m["pct_above_52w_low"] >= ABOVE_LOW_MIN_PCT) if m["pct_above_52w_low"] is not None else None,
                    f"{_round(m['pct_above_52w_low'], 2)}% above low {_round(m['low_52w'])}"))
    out.append(crit("TT7", "Close within 25% of the 52-week high",
                    (m["pct_below_52w_high"] <= BELOW_HIGH_MAX_PCT) if m["pct_below_52w_high"] is not None else None,
                    f"{_round(m['pct_below_52w_high'], 2)}% below high {_round(m['high_52w'])}"))
    if benchmark_supplied:
        rs_ok = (m["rs_spread_pct"] > 0) if m["rs_spread_pct"] is not None else None
        detail = (f"stock={_round(m['return_pct'], 2)}% benchmark={_round(m['benchmark_return_pct'], 2)}% "
                  f"spread={_round(m['rs_spread_pct'], 2)} pts")
    else:
        rs_ok = None
        detail = "no benchmark supplied; compare candidates by 12-month return instead"
    out.append(crit("TT8", "Relative strength: 12-month return beats the benchmark", rs_ok, detail))
    return out


def classify(m, criteria):
    passed = {x["id"]: x["pass"] for x in criteria}
    core = [passed[k] for k in ("TT1", "TT2", "TT3", "TT4", "TT5", "TT6", "TT7")]
    if m["bars"] < SMA_LONG + SLOPE_LOOKBACK or any(v is None for v in core):
        return TIER_INSUFFICIENT, "Unknown", [
            f"needs at least {SMA_LONG + SLOPE_LOOKBACK} bars for the 200-bar SMA and its 1-month slope; got {m['bars']}"]

    c, s50, s150, s200 = m["close"], m["sma50"], m["sma150"], m["sma200"]
    slope = m["sma200_slope_pct"]
    reasons = []
    core_pass = all(core)
    rs = passed["TT8"]

    if core_pass and rs is not False:
        reasons.append("all price Trend Template criteria pass" + (
            "; relative strength beats the benchmark" if rs else "; relative strength not checked"))
        return TIER_CONFIRMED, "Stage 2", reasons

    if core_pass and rs is False:
        reasons.append("price Trend Template passes but 12-month return lags the benchmark")
        return TIER_EARLY, "Stage 2", reasons

    rising = slope > FLAT_SLOPE_PCT
    falling = slope < -FLAT_SLOPE_PCT
    flat = not rising and not falling

    # Stage 4: decline. Price under a falling long average, or long averages stacked bearishly with price under them.
    if (c < s200 and (falling or s50 < s200)) or (c < s150 and s150 < s200 and s50 < s150):
        reasons.append("close below the 200-bar SMA with a weak or falling long-term trend")
        return TIER_AVOID, "Stage 4", reasons

    # Stage 3: topping. After an advance (150-bar SMA still above the 200-bar SMA, price well off the lows),
    # the 50-bar SMA rolls over and price loses both the 50-bar and the 150-bar SMA while holding near the 200-bar SMA.
    if (s150 > s200 and m["pct_above_52w_low"] is not None and m["pct_above_52w_low"] >= ABOVE_LOW_MIN_PCT
            and c < s50 and c < s150 and (m["sma50_slope_pct"] or 0.0) < 0 and c >= s200 * 0.95
            and m["pct_below_52w_high"] is not None and m["pct_below_52w_high"] <= 35.0):
        reasons.append("advance is topping: the 50-bar SMA is rolling over and price has slipped below the 50-bar and 150-bar SMAs")
        return TIER_AVOID, "Stage 3", reasons

    # Early Stage 2: price reclaimed the long averages, long average flat-to-rising, near highs, with demand.
    near_high = m["pct_below_52w_high"] is not None and m["pct_below_52w_high"] <= EARLY_BREAKOUT_HIGH_PCT
    breakout = m["prior_10_high"] is not None and c > m["prior_10_high"]
    demand = ((m["volume_ratio"] or 0) >= VOL_EXPANSION_RATIO and bool(m["up_day"])) or (m["volume_trend_ratio"] or 0) >= 1.1
    if c > s150 and c > s200 and slope >= -FLAT_SLOPE_PCT and c > s50 and (near_high or breakout):
        reasons.append("price above the 150/200-bar SMAs with the 200-bar SMA flat to rising and price near its highs")
        if breakout:
            reasons.append("close above the prior 10-bar high")
        if demand:
            reasons.append("volume expanding")
        failed = [x["id"] for x in criteria[:7] if x["pass"] is False]
        if failed:
            reasons.append("Trend Template not yet complete: " + ", ".join(failed))
        return TIER_EARLY, "Stage 2 (early)", reasons

    # Stage 1: basing around a flat long average.
    if flat or (c >= s200 * 0.9 and c <= s200 * 1.1 and not falling):
        reasons.append("price basing around a flat long-term SMA")
        return TIER_BASING, "Stage 1", reasons

    if c < s200:
        reasons.append("close below the 200-bar SMA")
        return TIER_AVOID, "Stage 4" if falling else "Stage 3", reasons

    reasons.append("above the long-term SMA but Trend Template incomplete")
    failed = [x["id"] for x in criteria[:7] if x["pass"] is False]
    if failed:
        reasons.append("failed: " + ", ".join(failed))
    return TIER_BASING, "Stage 1/2 transition", reasons


def evaluate(bars, symbol=None, timeframe="daily", benchmark_bars=None, weekly_bars=None):
    benchmark_supplied = bool(benchmark_bars)
    m = compute_metrics(bars, timeframe, benchmark_bars)
    criteria = evaluate_criteria(m, benchmark_supplied)
    tier, stage, reasons = classify(m, criteria)
    warnings = []
    year_bars = YEAR_BARS_WEEKLY if timeframe == "weekly" else YEAR_BARS_DAILY
    if 0 < m["range_bars"] < year_bars:
        warnings.append(f"52-week range uses {m['range_bars']} bars (< {year_bars}); treat TT6/TT7 with caution")
    if m["avg_volume_50"] is None:
        warnings.append("not enough volume history for a 50-bar average")

    weekly = None
    if weekly_bars:
        wm = compute_metrics(weekly_bars, "weekly")
        weekly = {
            "bars": wm["bars"],
            "close": _round(wm["close"]),
            "sma30w": _round(sma([b["close"] for b in weekly_bars], 30)),
            "sma10w": _round(sma([b["close"] for b in weekly_bars], 10)),
        }
        wc = [b["close"] for b in weekly_bars]
        s30 = sma(wc, 30)
        s30_prev = sma(wc, 30, len(wc) - 1 - WEEKLY_SLOPE_LOOKBACK)
        weekly["sma30w_slope_pct"] = _round(pct_change(s30, s30_prev), 2)
        weekly["close_above_sma30w"] = (wc[-1] > s30) if (wc and s30 is not None) else None
        weekly["sma30w_rising"] = (s30 > s30_prev) if (s30 is not None and s30_prev is not None) else None
        if tier == TIER_CONFIRMED and weekly["close_above_sma30w"] is False:
            warnings.append("daily template passes but weekly close is below the 30-week SMA")

    vol_expansion = None
    if m["volume_ratio"] is not None:
        vol_expansion = bool(m["volume_ratio"] >= VOL_EXPANSION_RATIO and m["up_day"])

    risk_ref = None
    if m["sma50"] is not None and m["close"] is not None:
        candidates = [v for v in (m["sma50"], m["low_20"]) if v is not None and v < m["close"]]
        risk_ref = max(candidates) if candidates else None

    result = {
        "symbol": symbol,
        "classification": tier,
        "weinstein_stage": stage,
        "criteria_passed": sum(1 for x in criteria if x["pass"] is True),
        "criteria_evaluated": sum(1 for x in criteria if x["pass"] is not None),
        "criteria": criteria,
        "reasons": reasons,
        "volume_expansion": vol_expansion,
        "metrics": {k: (_round(v, 4) if isinstance(v, float) else v) for k, v in m.items()},
        "weekly": weekly,
        "risk_context": {
            "close": _round(m["close"]),
            "sma50": _round(m["sma50"]),
            "low_20": _round(m["low_20"]),
            "reference_support": _round(risk_ref),
            "pct_below_52w_high": _round(m["pct_below_52w_high"], 2),
            "note": "Descriptive levels only, not a trade instruction.",
        },
        "warnings": warnings,
        "evaluator_version": VERSION,
    }
    return result


# --------------------------------------------------------------------------- output

def _fmt(v, nd=2):
    if v is None:
        return "n/a"
    if isinstance(v, bool):
        return "yes" if v else "no"
    return f"{v:.{nd}f}"


MD_HEADER = ("| Symbol | Classification | Close | SMA50 | SMA150 | SMA200 | 200-SMA 1M chg | Above 52w low | Below 52w high | Vol ratio | TT pass | RS |\n"
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")


def markdown_row(result):
    m = result["metrics"]
    rs = next((x for x in result["criteria"] if x["id"] == "TT8"), None)
    rs_txt = "n/a" if rs is None or rs["pass"] is None else ("pass" if rs["pass"] else "fail")
    sym = result["symbol"] or "-"
    return (f"| {sym} | {result['classification']} | {_fmt(m['close'])} | {_fmt(m['sma50'])} | {_fmt(m['sma150'])} | "
            f"{_fmt(m['sma200'])} | {_fmt(m['sma200_slope_pct'])}% | {_fmt(m['pct_above_52w_low'], 1)}% | "
            f"{_fmt(m['pct_below_52w_high'], 1)}% | {_fmt(m['volume_ratio'])} | "
            f"{result['criteria_passed']}/{result['criteria_evaluated']} | {rs_txt} |")


def build_parser():
    p = argparse.ArgumentParser(
        description="Evaluate Weinstein stage / Minervini Trend Template from moomoo history-kline JSON.")
    p.add_argument("files", nargs="*", help="JSON file(s) of daily K-lines; omit or '-' for stdin. Several pages are merged.")
    p.add_argument("--weekly", nargs="+", metavar="FILE", help="Weekly K-line JSON file(s) for 30-week SMA confirmation")
    p.add_argument("--benchmark", nargs="+", metavar="FILE", help="Benchmark daily K-line JSON file(s) for relative strength (TT8)")
    p.add_argument("--symbol", help="Symbol label, e.g. US.NVDA")
    p.add_argument("--timeframe", choices=("daily", "weekly"), default="daily",
                   help="Timeframe of the main input (default daily)")
    p.add_argument("--format", choices=("json", "markdown"), default="json", help="Output format (default json)")
    p.add_argument("--header", action="store_true", help="With --format markdown, also print the table header")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        bars = bars_from_documents(load_json_documents(args.files))
        if not bars:
            raise KlineError("no K-line bars found in input")
        weekly = bars_from_documents(load_json_documents(args.weekly)) if args.weekly else None
        bench = bars_from_documents(load_json_documents(args.benchmark)) if args.benchmark else None
        if args.weekly and not weekly:
            raise KlineError("no K-line bars found in --weekly input")
        if args.benchmark and not bench:
            raise KlineError("no K-line bars found in --benchmark input")
    except (KlineError, OSError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    result = evaluate(bars, symbol=args.symbol, timeframe=args.timeframe, benchmark_bars=bench, weekly_bars=weekly)
    if args.format == "markdown":
        if args.header:
            print(MD_HEADER)
        print(markdown_row(result))
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
