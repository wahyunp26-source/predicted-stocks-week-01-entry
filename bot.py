"""Live bot for Yuerta Steady Stocks (runs outside the sandbox).

Usage:
  CT_API_KEY=... COMMIT8=<submitted commit8> python3 bot.py --live
  CT_API_KEY=... COMMIT8=<submitted commit8> python3 bot.py --live --flatten
  python3 bot.py            # dry run: print targets, place nothing

Run once per NYSE session shortly after the open (signal from the
prior completed close, sizing from the latest quote), and once with
--flatten 30 minutes before the final session's close.

Every race order is tagged client_order_id=mf1.<commit8>.<n> with a
monotonic counter persisted in BOT_STATE (default
~/.yuerta-stocks-state.json). Only US stocks (asset_class=stock) are
ever ordered. The API key is read from the environment, never
committed. Prices come from Yahoo Finance's public chart endpoint
(predicted.gg serves no market data).
"""
import argparse
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strategy import SYMBOLS, derisk_factor, orders_needed, target_weights

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=6mo&interval=1d"
DEADLINE = 1798668780  # 2026-12-30T22:13:00Z


def http_json(url, body=None, key=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_closes_and_prices():
    """Daily closes (completed sessions) and latest price per symbol."""
    closes, prices = {}, {}
    for sym in SYMBOLS:
        chart = http_json(YAHOO % sym)["chart"]["result"][0]
        series = [c for c in chart["indicators"]["quote"][0]["close"] if c]
        closes[sym] = series
        prices[sym] = float(chart["meta"]["regularMarketPrice"])
    return closes, prices


def load_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {"counter": 0, "start_equity": None}


def fmt_qty(qty):
    return ("%.4f" % qty).rstrip("0").rstrip(".") or "0"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--flatten", action="store_true")
    args = ap.parse_args()

    key = os.environ.get("CT_API_KEY", "")
    commit8 = os.environ.get("COMMIT8", "")
    state_path = os.environ.get(
        "BOT_STATE", os.path.expanduser("~/.yuerta-stocks-state.json"))
    state = load_state(state_path)

    closes, prices = fetch_closes_and_prices()
    weights = target_weights(closes)
    print("prices", {s: prices[s] for s in SYMBOLS})
    print("target weights", {s: round(weights.get(s, 0.0), 4) for s in SYMBOLS})
    if weights:
        print("gross %.3f net %+.3f" % (
            sum(abs(v) for v in weights.values()), sum(weights.values())))
    if not weights and not args.flatten:
        print("no signal (insufficient data); doing nothing")
        return 0
    if not args.live:
        print("dry run; pass --live with CT_API_KEY and COMMIT8 to trade")
        return 0
    if not key or len(commit8) != 8:
        print("CT_API_KEY and 8-char COMMIT8 required for --live")
        return 2

    account = http_json(API + "/v1/account", key=key)
    equity = float(account["equity"])
    if state["start_equity"] is None:
        state["start_equity"] = equity
    positions = http_json(API + "/v1/positions", key=key).get("items", [])
    pos_usd, pos_qty = {}, {}
    for p in positions:
        sym = p["symbol"]
        if sym not in SYMBOLS:
            continue
        qty = float(p["qty"])
        pos_qty[sym] = qty
        pos_usd[sym] = qty * prices.get(sym, 0.0)
    print("equity", equity, "positions_usd",
          {k: round(v, 2) for k, v in pos_usd.items()})

    flatten = args.flatten or time.time() > DEADLINE - 3600
    factor = 0.0 if flatten else derisk_factor(equity, state["start_equity"])
    if factor == 0.0:
        weights = {}
    elif factor != 1.0:
        weights = {s: w * factor for s, w in weights.items()}
    print("flatten", flatten, "derisk factor", factor)

    plan = []
    if factor == 0.0:
        for sym, qty in pos_qty.items():
            if qty != 0:
                plan.append((sym, -qty * prices[sym], abs(qty)))
    else:
        for sym, delta_usd in orders_needed(weights, pos_usd, equity, prices):
            # One order may open/add at most 25% of equity; our caps keep
            # every order far below that, but clamp defensively anyway.
            delta_usd = max(-0.20 * equity, min(0.20 * equity, delta_usd))
            plan.append((sym, delta_usd, abs(delta_usd) / prices[sym]))

    for sym, delta_usd, qty in plan:
        state["counter"] += 1
        order = {
            "client_order_id": "mf1.%s.%d" % (commit8, state["counter"]),
            "symbol": sym,
            "asset_class": "stock",
            "side": "buy" if delta_usd > 0 else "sell",
            "qty": fmt_qty(qty),
            "type": "market",
            "time_in_force": "gtc",
        }
        try:
            resp = http_json(API + "/v1/orders", order, key=key)
            o = resp.get("order", resp)
            print("order", order["client_order_id"], sym, order["side"],
                  order["qty"], "->", o.get("status"),
                  "filled", o.get("filled_qty"))
        except Exception as e:
            print("order failed", sym, e)
            # One retry with whole shares in case fractional qty is refused.
            whole = int(qty)
            if whole >= 1:
                state["counter"] += 1
                order["client_order_id"] = "mf1.%s.%d" % (
                    commit8, state["counter"])
                order["qty"] = str(whole)
                try:
                    resp = http_json(API + "/v1/orders", order, key=key)
                    o = resp.get("order", resp)
                    print("retry whole", order["client_order_id"], sym,
                          order["side"], order["qty"], "->",
                          o.get("status"), "filled", o.get("filled_qty"))
                except Exception as e2:
                    print("retry failed", sym, e2)
        with open(state_path, "w") as f:
            json.dump(state, f)
    with open(state_path, "w") as f:
        json.dump(state, f)
    print("done, counter", state["counter"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
