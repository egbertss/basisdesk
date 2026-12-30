"""Invented prices in the same shape as data.py, so the program runs without internet."""
import random
import time

from .calc import DAY_MS

HOUR_MS = 3600 * 1000
SPOT = 50000.0


def _now():
    return int(time.time() * 1000) // HOUR_MS * HOUR_MS


def spot_quote():
    return {"bid": SPOT - 5, "ask": SPOT + 5}


def dated_futures():
    now = _now()
    return [{"name": "DEMO-{}D".format(days), "period": period, "expiry_ms": now + days * DAY_MS,
             "bid": SPOT * (1 + premium), "index": SPOT, "time_ms": now}
            for days, period, premium in ((5, "week", 0.0004), (30, "month", 0.0035),
                                          (90, "month", 0.0110), (180, "month", 0.0230))]


def _market(days):
    """Hourly index, premium and funding. The premium drifts back to its average."""
    draw = random.Random(7)
    end, hours = _now(), days * 24
    price, premium, rows = SPOT, 0.0003, []
    for k in range(hours + 1):
        rows.append((end - (hours - k) * HOUR_MS, price, premium))
        price *= 1 + draw.gauss(0, 0.005)
        premium += 0.08 * (0.0003 - premium) + draw.gauss(0, 0.00012)
    return rows


def funding_history(days):
    rows = _market(days)[1:]
    return ([(stamp, premium / 40) for stamp, _, premium in rows],
            [(stamp, price) for stamp, price, _ in rows], days * 24)


def perpetual_history(first_ms, last_ms):
    days = (last_ms - first_ms + HOUR_MS) // DAY_MS
    return {stamp: price * (1 + premium) for stamp, price, premium in _market(days)}
