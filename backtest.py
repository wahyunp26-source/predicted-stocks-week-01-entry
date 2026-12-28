"""Replay the strategy on real daily closes (Yahoo Finance chart API).

Signal from closes up to the prior session, return earned on the next
session's close-to-close move, 2bp charged per unit of turnover.
Prints MPPM(gamma=10) for the shipped configuration and neighbours.
"""
import datetime
import json
import math
import statistics
import sys
import urllib.request

sys.path.insert(0, ".")
import strategy
from strategy import SYMBOLS, mppm_gamma10, target_weights

FEE_BP = 2.0


def load(sym):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s"
           "?range=2y&interval=1d" % sym)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        chart = json.load(r)["chart"]["result"][0]
    out = {}
    for t, c in zip(chart["timestamp"],
                    chart["indicators"]["quote"][0]["close"]):
        if c:
            day = datetime.datetime.fromtimestamp(
                t, datetime.timezone.utc).date()
            out[day] = c
    return out


def replay(data, dates, days):
    rs, prev = [], {}
    for i in range(len(dates) - days, len(dates)):
        closes = {s: [data[s][dates[j]] for j in range(i - 61, i)]
                  for s in SYMBOLS}
        w = target_weights(closes)
        turn = sum(abs(w.get(s, 0) - prev.get(s, 0)) for s in SYMBOLS)
        r = sum(w.get(s, 0) * (data[s][dates[i]] / data[s][dates[i - 1]] - 1)
                for s in SYMBOLS) - turn * FEE_BP / 10000
        rs.append(r)
        prev = w
    return rs


def report(name, rs):
    print("%-28s n=%3d mean=%+.3f%% vol=%.3f%% MPPM10=%+.3f cum=%+.2f%% "
          "worst=%+.2f%%" % (
              name, len(rs), statistics.mean(rs) * 100,
              statistics.pstdev(rs) * 100, mppm_gamma10(rs),
              (math.prod(1 + r for r in rs) - 1) * 100, min(rs) * 100))


def main():
    data = {s: load(s) for s in SYMBOLS + ["SPY"]}
    dates = sorted(set.intersection(*[set(v) for v in data.values()]))
    print("sessions", dates[0], "..", dates[-1], len(dates))
    for days in (60, 120, 250):
        print("--- last", days, "sessions")
        report("shipped g70 net+25", replay(data, dates, days))
        spy = [data["SPY"][dates[i]] / data["SPY"][dates[i - 1]] - 1
               for i in range(len(dates) - days, len(dates))]
        report("SPY long 100%", spy)
        report("SPY long 50%", [0.5 * r for r in spy])
    closes = {s: [data[s][d] for d in dates] for s in SYMBOLS}
    w = target_weights(closes)
    print("--- target weights on last close", dates[-1])
    for s in sorted(w, key=lambda s: -w[s]):
        print("%-6s %+6.2f%%  px %.2f" % (s, w[s] * 100, data[s][dates[-1]]))
    print("gross %.3f net %+.3f" % (
        sum(abs(v) for v in w.values()), sum(w.values())))


if __name__ == "__main__":
    main()
