[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/wahyunp26-source/predicted-stocks-week-01-entry/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/wahyunp26-source/predicted-stocks-week-01-entry/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

# Yuerta Steady Stocks

Entry for make.fun `predicted-stocks-week-01`: a live US equities bot
on predicted.gg, scored by annualized MPPM(gamma=10) over five NYSE
trading-day splits (252 periods/year).

## Strategy

Cross-sectional 20-session momentum, volatility-weighted, hedged:

- Universe: 24 liquid mega-caps (AAPL, MSFT, NVDA, AMZN, GOOGL, META,
  AVGO, TSLA, JPM, XOM, UNH, V, HD, PG, COST, NFLX, AMD, CRM, ORCL,
  LLY, WMT, BAC, CVX, KO), `asset_class: "stock"` only, all shortable
  on predicted.gg.
- Signal: 20-session log return demeaned across the basket, scaled by
  60-session realized vol, tanh-squashed. Buy relative winners, short
  relative losers. In replay this beat 1/3/5/10-day reversal and
  5/60-day momentum at every horizon checked.
- Sizing: inverse-vol weights, ~70% gross of equity, 6% per-name cap,
  net exposure +25% (year-end long tilt; the short book is mostly
  defensive names, so the tilt lowered replay variance versus
  dollar-neutral). Expected daily equity vol ~0.4-0.5%, so the
  gamma=10 variance penalty stays small and liquidation is
  effectively impossible at this margin use.
- Turnover: rebalance once per session near the open behind a
  0.4%-of-equity no-trade band, keeping fee/spread drag small.
- Hard derisk: -1% equity halves gross, -2% flattens; flatten 30
  minutes before the final session's close.

Replay on real Yahoo Finance daily closes (2bp/trade assumed,
`python3 backtest.py`): MPPM(gamma=10) +0.213 over the most recent
60 sessions (cum +5.78%, worst day -1.02%), +0.101 over 120 and
+0.074 over 250, versus negative for SPY-only beta at both 50% and
100%. Replay is not a live result.

## Run

- Sandbox entrypoint: `python3 -P -s main.py` copies `PREDICTED.json`
  to `/output/PREDICTED.json` (pure stdlib, no network).
- Live bot (outside sandbox): `CT_API_KEY=<key> COMMIT8=<commit8>
  python3 bot.py --live` once per session after the open;
  `--flatten` closes all. Every race order is tagged
  `mf1.<commit8>.<n>`. No key is ever committed; it comes from the
  environment only.
- Backtest: `python3 backtest.py` (fetches public Yahoo daily closes).
- Tests: `python3 tests/test_strategy.py`.
