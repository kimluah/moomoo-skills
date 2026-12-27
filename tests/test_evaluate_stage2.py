#!/usr/bin/env python3
"""Unit tests for evaluate_stage2.py using synthetic Stage 1-4 price series.

Run: python3 -m unittest discover -s tests -v
"""

import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "skills", "strategy-skills", "moomoo-stage2-screener", "scripts", "evaluate_stage2.py")
sys.path.insert(0, os.path.dirname(SCRIPT))

import evaluate_stage2 as ev  # noqa: E402


def make_bars(closes, volumes=None, key_style="history", start_day=0):
    bars = []
    for i, c in enumerate(closes):
        prev = closes[i - 1] if i else c
        o = prev
        h = max(o, c) * 1.01
        lo = min(o, c) * 0.99
        v = volumes[i] if volumes else 1_000_000
        day = start_day + i
        t = f"2025-{1 + day // 28:02d}-{1 + day % 28:02d}" if day < 336 else f"2026-{1 + (day - 336) // 28:02d}-{1 + (day - 336) % 28:02d}"
        if key_style == "history":
            bars.append({"time_key": t, "open": o, "high": h, "low": lo, "close": c, "volume": v})
        elif key_style == "cur":
            bars.append({"time": t, "open_price": o, "high_price": h, "low_price": lo, "close_price": c, "volume": v})
        else:
            raise ValueError(key_style)
    return bars


def stage2_series(n=320):
    # Long base, then a steady advance that keeps price near its highs.
    closes = []
    for i in range(n):
        if i < 120:
            closes.append(50 + 2.0 * math.sin(i / 6.0))
        else:
            closes.append(50 + (i - 120) * 0.35 + 1.0 * math.sin(i / 5.0))
    return closes


def stage4_series(n=320):
    closes = []
    for i in range(n):
        if i < 100:
            closes.append(100 + 1.5 * math.sin(i / 6.0))
        else:
            closes.append(100 - (i - 100) * 0.25 + 1.0 * math.sin(i / 5.0))
    return closes


def stage1_series(n=320):
    # Decline, then a long flat base.
    closes = []
    for i in range(n):
        if i < 100:
            closes.append(100 - i * 0.4)
        else:
            closes.append(60 + 2.5 * math.sin(i / 7.0))
    return closes


def stage3_series(n=320):
    # Advance, then a topping rollover that stays near the highs but loses the 50-bar SMA.
    closes = []
    top_start = n - 45
    for i in range(n):
        if i < 120:
            closes.append(50 + 1.5 * math.sin(i / 6.0))
        elif i < top_start:
            closes.append(50 + (i - 120) * 0.35)
        else:
            peak = 50 + (top_start - 120) * 0.35
            closes.append(peak - (i - top_start) * 0.45 + 2.0 * math.sin(i / 3.0))
    return closes


def early_breakout_series(n=320, rally=8, slope=0.3):
    closes = []
    for i in range(n):
        if i < n - rally:
            closes.append(60 + 3 * math.sin(i / 7.0) - (0.02 * (n - rally - i) if i < 100 else 0))
        else:
            closes.append(62 + (i - (n - rally)) * slope)
    return closes


def run(bars_or_text, *args, stdin=False):
    with tempfile.TemporaryDirectory() as d:
        cmd = [sys.executable, SCRIPT, *args]
        if stdin:
            text = bars_or_text if isinstance(bars_or_text, str) else json.dumps(bars_or_text)
            proc = subprocess.run(cmd, input=text, capture_output=True, text=True)
        else:
            path = os.path.join(d, "k.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(bars_or_text if isinstance(bars_or_text, str) else json.dumps(bars_or_text))
            proc = subprocess.run(cmd + [path], capture_output=True, text=True)
    return proc


def evaluate_closes(closes, **kw):
    bars = ev.normalise_bars(make_bars(closes))
    return ev.evaluate(bars, **kw)


class IndicatorMathTests(unittest.TestCase):
    def test_sma_known_values(self):
        vals = [1, 2, 3, 4, 5, 6]
        self.assertEqual(ev.sma(vals, 3), 5.0)
        self.assertEqual(ev.sma(vals, 3, 2), 2.0)
        self.assertIsNone(ev.sma(vals, 7))
        self.assertIsNone(ev.sma(vals, 3, 1))

    def test_metrics_match_manual_calculation(self):
        closes = stage2_series()
        bars = ev.normalise_bars(make_bars(closes))
        m = ev.compute_metrics(bars)
        self.assertAlmostEqual(m["sma50"], sum(closes[-50:]) / 50)
        self.assertAlmostEqual(m["sma150"], sum(closes[-150:]) / 150)
        self.assertAlmostEqual(m["sma200"], sum(closes[-200:]) / 200)
        prev200 = sum(closes[-220:-20]) / 200
        self.assertAlmostEqual(m["sma200_prev"], prev200)
        self.assertAlmostEqual(m["sma200_slope_pct"], (m["sma200"] / prev200 - 1) * 100)
        highs = [b["high"] for b in bars[-252:]]
        lows = [b["low"] for b in bars[-252:]]
        self.assertAlmostEqual(m["high_52w"], max(highs))
        self.assertAlmostEqual(m["low_52w"], min(lows))
        self.assertAlmostEqual(m["pct_above_52w_low"], (closes[-1] / min(lows) - 1) * 100)
        self.assertAlmostEqual(m["pct_below_52w_high"], (1 - closes[-1] / max(highs)) * 100)

    def test_volume_average_excludes_latest_bar(self):
        closes = stage2_series()
        vols = [1_000_000] * len(closes)
        vols[-1] = 2_000_000
        bars = ev.normalise_bars(make_bars(closes, vols))
        m = ev.compute_metrics(bars)
        self.assertAlmostEqual(m["avg_volume_50"], 1_000_000)
        self.assertAlmostEqual(m["volume_ratio"], 2.0)


class StageClassificationTests(unittest.TestCase):
    def test_stage2_confirmed(self):
        r = evaluate_closes(stage2_series(), symbol="US.TEST")
        self.assertEqual(r["classification"], ev.TIER_CONFIRMED, r["reasons"])
        for c in r["criteria"]:
            if c["id"] != "TT8":
                self.assertTrue(c["pass"], c)
        self.assertIsNone(next(c for c in r["criteria"] if c["id"] == "TT8")["pass"])
        self.assertEqual(r["criteria_evaluated"], 7)

    def test_early_stage2_breakout(self):
        closes = early_breakout_series()
        vols = [1_000_000] * len(closes)
        vols[-1] = 1_800_000
        bars = ev.normalise_bars(make_bars(closes, vols))
        r = ev.evaluate(bars)
        self.assertEqual(r["classification"], ev.TIER_EARLY, r["reasons"])
        self.assertTrue(r["volume_expansion"])

    def test_stage4_avoid(self):
        r = evaluate_closes(stage4_series())
        self.assertEqual(r["classification"], ev.TIER_AVOID, r["reasons"])
        self.assertEqual(r["weinstein_stage"], "Stage 4")

    def test_stage1_basing(self):
        r = evaluate_closes(stage1_series())
        self.assertEqual(r["classification"], ev.TIER_BASING, r["reasons"])

    def test_stage3_topping_avoid(self):
        r = evaluate_closes(stage3_series())
        self.assertEqual(r["classification"], ev.TIER_AVOID, (r["reasons"], r["weinstein_stage"]))
        self.assertEqual(r["weinstein_stage"], "Stage 3")

    def test_insufficient_data(self):
        r = evaluate_closes(stage2_series()[-150:])
        self.assertEqual(r["classification"], ev.TIER_INSUFFICIENT)
        self.assertTrue(r["warnings"])

    def test_relative_strength_against_benchmark(self):
        stock = ev.normalise_bars(make_bars(stage2_series()))
        strong_bench = ev.normalise_bars(make_bars([50 + i * 0.6 for i in range(320)]))
        weak_bench = ev.normalise_bars(make_bars([100.0] * 320))
        weaker = ev.evaluate(stock, benchmark_bars=strong_bench)
        stronger = ev.evaluate(stock, benchmark_bars=weak_bench)
        rs_w = next(c for c in weaker["criteria"] if c["id"] == "TT8")
        rs_s = next(c for c in stronger["criteria"] if c["id"] == "TT8")
        self.assertTrue(rs_s["pass"])
        self.assertEqual(stronger["classification"], ev.TIER_CONFIRMED)
        self.assertEqual(stronger["criteria_evaluated"], 8)
        if rs_w["pass"] is False:
            self.assertNotEqual(weaker["classification"], ev.TIER_CONFIRMED)


class ParsingTests(unittest.TestCase):
    def setUp(self):
        self.bars = make_bars(stage2_series())

    def test_envelope_shapes(self):
        shapes = [
            self.bars,
            {"data": self.bars},
            {"data": {"kline_list": self.bars}},
            {"ret_code": 0, "data": {"kline_list": self.bars}, "next_time": 0},
            {"data": {"kl_list": self.bars}},
            [ {"data": {"kline_list": self.bars[:160]}}, {"data": {"kline_list": self.bars[160:]}} ],
        ]
        for shape in shapes:
            bars = ev.bars_from_documents([shape])
            self.assertEqual(len(bars), len(self.bars), shape if len(bars) < 3 else "shape")

    def test_cur_kline_key_style(self):
        bars = ev.bars_from_documents([{"data": {"kline_list": make_bars(stage2_series(), key_style="cur")}}])
        self.assertEqual(len(bars), 320)
        self.assertEqual(ev.evaluate(bars)["classification"], ev.TIER_CONFIRMED)

    def test_descending_and_duplicate_pages(self):
        desc = list(reversed(self.bars))
        merged = ev.bars_from_documents([{"data": {"kline_list": desc}}, {"data": {"kline_list": self.bars[-50:]}}])
        self.assertEqual(len(merged), len(self.bars))
        self.assertEqual(merged[-1]["close"], self.bars[-1]["close"])

    def test_string_numbers(self):
        bars = [dict(b, close=str(b["close"]), volume=str(b["volume"])) for b in self.bars]
        self.assertEqual(len(ev.bars_from_documents([bars])), len(self.bars))


class CliTests(unittest.TestCase):
    def test_file_json_output(self):
        proc = run({"data": {"kline_list": make_bars(stage2_series())}}, "--symbol", "US.TEST")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["symbol"], "US.TEST")
        self.assertEqual(out["classification"], ev.TIER_CONFIRMED)

    def test_stdin_markdown_output(self):
        proc = run({"data": {"kline_list": make_bars(stage4_series())}}, "--symbol", "HK.00000",
                   "--format", "markdown", "--header", stdin=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn("HK.00000", lines[2])
        self.assertIn(ev.TIER_AVOID, lines[2])

    def test_weekly_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            daily = os.path.join(d, "d.json")
            weekly = os.path.join(d, "w.json")
            with open(daily, "w") as fh:
                json.dump({"data": {"kline_list": make_bars(stage2_series())}}, fh)
            wk = [50 + i * 0.8 for i in range(80)]
            with open(weekly, "w") as fh:
                json.dump({"data": {"kline_list": make_bars(wk)}}, fh)
            proc = subprocess.run([sys.executable, SCRIPT, daily, "--weekly", weekly], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertTrue(out["weekly"]["close_above_sma30w"])
        self.assertTrue(out["weekly"]["sma30w_rising"])

    def test_bad_input_exits_nonzero(self):
        proc = run("not json")
        self.assertEqual(proc.returncode, 2)
        proc = run({"data": {"kline_list": []}})
        self.assertEqual(proc.returncode, 2)
        proc = run("/nonexistent/path.json")
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
