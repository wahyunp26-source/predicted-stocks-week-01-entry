"""Yuerta Steady Stocks: cross-sectional 20-day momentum, vol-weighted.

Design for MPPM(gamma=10) over five NYSE sessions (252 periods/year):
the score rewards steady positive daily returns and punishes variance
roughly five times over, so a directional index bet is a poor shape
(full SPY beta had negative replay MPPM) and so is short-horizon
reversal in this universe. What survived replay on real daily closes
(Yahoo Finance, 24 liquid mega-caps, see backtest.py) was 20-session
cross-sectional momentum, dollar-tilted but hedged:

- Signal: 20-session log return of each name, demeaned across the
  basket and scaled by its own 60-session realized volatility,
  tanh-squashed. Relative winners are bought, relative losers shorted.
  In replay this beat 1/3/5/10-day reversal and 5/60-day momentum at
  every horizon checked (60/120/250 sessions).
- Sizing: inverse-volatility weights, 70% gross of equity, per-name
  cap 6%, net exposure +25% (long tilt: the race sits in the year-end
  sessions and the short book is mostly defensive names, so a modest
  net long both harvested drift and lowered replay variance versus
  dollar-neutral). Expected daily equity vol ~0.4-0.5%.
- Turnover: rebalance once per session near the open, only when a
  target moves by more than 0.4% of equity (no-trade band), so fees
  and spread stay a small drag even at 10bp per trade.
- Hard derisk: equity drawdown > 1% from start halves gross; > 2%
  flattens everything. In the final session the bot flattens 30
  minutes before the close so the last split carries no open variance
  into the deadline reading.

Replay (daily closes, 2bp/trade assumed, `python3 backtest.py`):
MPPM(gamma=10) about +0.20 over the most recent 60 sessions, +0.10
over 120 and +0.07 over 250 for the gross-60/net-+30 neighbour of
this configuration, versus negative for SPY-only and for every
reversal variant. Past replay is not a live result; with only three
sessions left when this entry starts, variance still dominates.
"""
import math
import statistics

SYMBOLS = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA",
    "JPM", "XOM", "UNH", "V", "HD", "PG", "COST", "NFLX",
    "AMD", "CRM", "ORCL", "LLY", "WMT", "BAC", "CVX", "KO",
]
LOOKBACK_D = 20
VOL_WINDOW_D = 60
GROSS = 0.70
NET = 0.25
NAME_CAP = 0.06
BAND = 0.004


def target_weights(closes):
    """closes: {symbol: [daily closes, oldest..newest]} -> {symbol: weight}.

    Weight is signed notional as a fraction of equity. The last close
    in each series is the most recent completed session.
    """
    sig = {}
    for sym in SYMBOLS:
        p = closes.get(sym) or []
        if len(p) < VOL_WINDOW_D + 1 or p[-1] <= 0:
            continue
        rets = [math.log(p[i] / p[i - 1])
                for i in range(len(p) - VOL_WINDOW_D, len(p))]
        vol = statistics.pstdev(rets) or 0.01
        mom = math.log(p[-1] / p[-1 - LOOKBACK_D])
        sig[sym] = (mom / (vol * math.sqrt(LOOKBACK_D)), vol)
    if len(sig) < 12:
        return {}
    mean = statistics.mean(v[0] for v in sig.values())
    raw = {s: math.tanh(sig[s][0] - mean) / max(sig[s][1], 0.005)
           for s in sig}
    total = sum(abs(v) for v in raw.values()) or 1.0
    w = {s: GROSS * v / total for s, v in raw.items()}
    w = {s: max(-NAME_CAP, min(NAME_CAP, v)) for s, v in w.items()}
    # Shift to the target net exposure, keeping the cross-sectional shape.
    shift = (NET - sum(w.values())) / len(w)
    w = {s: v + shift for s, v in w.items()}
    return w


def derisk_factor(equity, start_equity):
    if start_equity <= 0:
        return 0.0
    dd = 1.0 - equity / start_equity
    if dd > 0.02:
        return 0.0
    if dd > 0.01:
        return 0.5
    return 1.0


def orders_needed(weights, positions_usd, equity, prices):
    """Return [(symbol, delta_usd)] for moves beyond the no-trade band."""
    out = []
    for sym in SYMBOLS:
        target_usd = weights.get(sym, 0.0) * equity
        delta = target_usd - positions_usd.get(sym, 0.0)
        if abs(delta) > BAND * equity and prices.get(sym, 0) > 0:
            out.append((sym, delta))
    return out


def mppm_gamma10(daily_returns):
    """Annualized MPPM(gamma=10), 252 trading days/year."""
    if not daily_returns:
        return 0.0
    g = [(1.0 + r) ** -9 for r in daily_returns]
    return 252.0 / -9.0 * math.log(sum(g) / len(g))
