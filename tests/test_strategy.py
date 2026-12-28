"""Unit tests for strategy.py (pure stdlib, no network)."""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from strategy import (GROSS, NAME_CAP, NET, SYMBOLS, derisk_factor,
                      mppm_gamma10, orders_needed, target_weights)


def fake_closes(trend):
    """Deterministic closes: symbol i drifts by trend[i] per day."""
    closes = {}
    for i, sym in enumerate(SYMBOLS):
        price, series = 100.0 + i, []
        for d in range(90):
            price *= 1.0 + trend[i] + 0.004 * math.sin(d * (i + 1))
            series.append(price)
        closes[sym] = series
    return closes


def test_weights_shape():
    trend = [0.004 - 0.0004 * i for i in range(len(SYMBOLS))]
    w = target_weights(fake_closes(trend))
    assert len(w) == len(SYMBOLS)
    assert abs(sum(w.values()) - NET) < 1e-9, sum(w.values())
    assert sum(abs(v) for v in w.values()) <= GROSS + len(w) * abs(NET) / len(w) + 0.05
    assert all(abs(v) <= NAME_CAP + abs(NET) / len(w) + 1e-9 for v in w.values())
    # Strongest uptrend name outweighs the strongest downtrend name.
    assert w[SYMBOLS[0]] > w[SYMBOLS[-1]]


def test_insufficient_data():
    assert target_weights({s: [100.0] * 10 for s in SYMBOLS}) == {}
    assert target_weights({}) == {}


def test_derisk():
    assert derisk_factor(100000, 100000) == 1.0
    assert derisk_factor(98900, 100000) == 0.5
    assert derisk_factor(97900, 100000) == 0.0
    assert derisk_factor(100000, 0) == 0.0


def test_orders_band():
    weights = {SYMBOLS[0]: 0.05, SYMBOLS[1]: 0.001}
    prices = {s: 100.0 for s in SYMBOLS}
    out = dict(orders_needed(weights, {}, 100000, prices))
    assert SYMBOLS[0] in out and abs(out[SYMBOLS[0]] - 5000) < 1e-6
    assert SYMBOLS[1] not in out  # inside the 0.4% no-trade band


def test_mppm():
    assert mppm_gamma10([]) == 0.0
    assert mppm_gamma10([0.0] * 5) == 0.0
    assert mppm_gamma10([0.001] * 5) > 0
    assert mppm_gamma10([-0.001] * 5) < 0
    # Same mean, more variance scores lower at gamma=10.
    steady = mppm_gamma10([0.001, 0.001, 0.001])
    swingy = mppm_gamma10([0.011, -0.009, 0.001])
    assert steady > swingy


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
    print("all tests passed")
