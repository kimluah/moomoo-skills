# Moomoo Skills

Custom skills for the [`moomoo` CLI](https://github.com/MoomooOpen/moomoo-cli), laid out like [MoomooOpen/moomoo-agent-hub](https://github.com/MoomooOpen/moomoo-agent-hub) so they install with `npx skills`.

The first skill, **moomoo-stage2-screener**, finds stocks in **Stage 2** of Stan Weinstein's stage analysis using **Mark Minervini's Trend Template**.

## Quick Start

Node.js 18+ is required for `npx`.

```bash
npx skills add -y -g kimluah/moomoo-skills --skill moomoo-stage2-screener
npx skills update moomoo-stage2-screener -g -y
```

`-y` skips prompts and `-g` installs globally. Then ask your assistant, for example:

```
> Find Stage 2 stocks in US tech
> 帮我找港股蓝筹里处于第二阶段的股票
> Which stocks on my watchlist are still in Stage 2?
```

## Skills

| Category | Skill | Description | Requires |
|----------|-------|-------------|----------|
| **Quantitative strategy** | [`moomoo-stage2-screener`](skills/strategy-skills/moomoo-stage2-screener/SKILL.md) | Stage 2 / Trend Template screening from daily and weekly K-lines, with optional capital-flow and technical-signal confirmation. Read-only | `moomoo` CLI, Python 3 (optional) |

## Prerequisites

| Dependency | Purpose | Check |
|------------|---------|-------|
| Node.js 18+ | `npx skills add` | `node -v` |
| `moomoo` CLI | Market data, screening, watchlists, unusual activity | `moomoo version` |
| moomoo login with quote permission | Authenticated market data | `moomoo auth status --format json` |
| Python 3.8+ (optional) | Runs `scripts/evaluate_stage2.py`; standard library only | `python3 --version` |

If the `moomoo` CLI is missing, the skill asks before installing it with the official installer. Log in with `moomoo auth login`. Installing a skill does not grant market-data permission.

## How the screener works

1. Builds a universe from explicit tickers, a watchlist, a sector (`moomoo plate`), or a market screen (`moomoo stock-screen`).
2. Downloads daily (`--ktype 2`) and weekly (`--ktype 3`) bars with `moomoo history-kline`.
3. Scores the 50/150/200-day SMAs, the 200-day SMA trend, the 52-week high/low, volume and relative strength.
4. Classifies each stock as Confirmed Stage 2, Early Stage 2 Breakout, Stage 1 Basing / Watchlist, or Stage 3/4 — Avoid.
5. Optionally confirms leaders with `moomoo unusual capital-flows` and `moomoo unusual technical-signals`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Disclaimer

This project is for informational and educational purposes only. It does not constitute investment advice. Screening results are based on historical prices and can be wrong. Trading is at your own risk.

This is an independent project and is not affiliated with or endorsed by moomoo. Moomoo Agent Hub is a separate project by moomoo.

## License

[MIT](LICENSE) © 2026 kimluah
