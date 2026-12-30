"""The finance. Pure functions with no internet access, so they are easy to test.

Rates are decimals (0.01 = 1%). Fees are given in basis points (1 bp = 0.01%).
"""
from collections import OrderedDict
from datetime import datetime, timezone

DAY_MS = 24 * 3600 * 1000
YEAR = 365.0

# Published taker fees, checked 29 December 2026. Fees change, so check them again:
# kraken.com/pro/fees and Deribit's "Fees" help page.
ACCOUNTS = OrderedDict([
    ("small", {"label": "Small account", "spot": 80.0, "future": 3.5}),
    ("large", {"label": "Large account ($10m+ a month)", "spot": 10.0, "future": 3.5}),
])
DELIVERY_BPS = 2.5  # charged at expiry on monthly and quarterly futures
WEEKLY_DELIVERY_BPS = 0.0


def bps(value):
    return value / 10000.0


def delivery_fee(period):
    return WEEKLY_DELIVERY_BPS if period in ("day", "week") else DELIVERY_BPS


def carry(spot_ask, future_bid, days, fees, delivery_bps):
    """Buy 1 BTC, sell the future, hold to expiry, sell the BTC.

    The future's gain or loss offsets the BTC price move, so what comes back is the
    future price agreed today, less fees.
    """
    if spot_ask <= 0 or future_bid <= 0 or days <= 0:
        raise ValueError("Prices and days must be positive")
    spot_fee, future_fee, delivery = bps(fees["spot"]), bps(fees["future"]), bps(delivery_bps)
    paid = spot_ask * (1 + spot_fee)
    received_share = 1 - future_fee - delivery - spot_fee
    gross = future_bid / spot_ask - 1
    net = future_bid * received_share / paid - 1
    return {
        "gross": gross,
        "gross_annual": gross * YEAR / days,
        "net": net,
        "net_annual": net * YEAR / days,
        "breakeven_future": paid / received_share,
    }


def breakeven_basis(fees, delivery_bps):
    """The gap between future and spot needed just to pay the fees."""
    return carry(1.0, 1.0, 1.0, fees, delivery_bps)["breakeven_future"] - 1


def basis_table(spot_ask, contracts, now_ms):
    rows = []
    for contract in contracts:
        days = (contract["expiry_ms"] - now_ms) / DAY_MS
        if days <= 0:
            continue
        row = {"name": contract["name"], "period": contract["period"],
               "days": days, "bid": contract["bid"]}
        if contract["bid"] is not None:
            for key, fees in ACCOUNTS.items():
                row[key] = carry(spot_ask, contract["bid"], days, fees,
                                 delivery_fee(contract["period"]))
        rows.append(row)
    return rows


def daily_returns(funding, index, perpetual):
    """What the hedged perpetual trade gained or lost on each full UTC day, before fees.

    You hold 1 BTC and sell its dollar value in the perpetual. The perpetual pays in BTC, so
    the pair is worth a fixed number of dollars divided by (1 + premium). Bitcoin's own price
    drops out, and what moves the result is the premium and the funding.

    All three inputs are hourly. A day with a missing hour or price is left out, never filled.
    """
    rates, spot = dict(funding), dict(index)
    rows, skipped = [], 0
    hour = DAY_MS // 24
    if not rates:
        return rows, skipped
    first = -(-min(rates) // DAY_MS) * DAY_MS  # the first midnight in the data
    for start in range(first, max(rates) - DAY_MS + 1, DAY_MS):
        end = start + DAY_MS
        hours = [rates.get(start + k * hour) for k in range(1, 25)]
        prices = [spot.get(start), perpetual.get(start), spot.get(end), perpetual.get(end)]
        if None in hours or not all(prices):
            skipped += 1
            continue
        before, after = prices[1] / prices[0] - 1, prices[3] / prices[2] - 1
        rows.append({
            "day": datetime.fromtimestamp(start / 1000.0, tz=timezone.utc).date(),
            "funding": sum(hours),
            "premium": after,
            "hedged": (1 + before) / (1 + after) - 1 + sum(hours),
            "bitcoin": prices[2] / prices[0] - 1,
        })
    return rows, skipped


def funding_summary(rows, hours_expected):
    """Income from selling the perpetual against BTC held, per dollar of position.

    A positive rate means buyers of the perpetual pay sellers, so the seller earns it.
    Rates are added up, not compounded. Missing hours are counted, never filled.
    """
    if not rows:
        raise ValueError("No funding data")
    total = sum(rate for _, rate in rows)
    observed_days = len(rows) / 24.0
    annual = total * YEAR / observed_days
    daily, hours = OrderedDict(), {}
    for stamp, rate in rows:
        # A rate stamped 00:00 covers the hour before it, so it belongs to the day before.
        day = datetime.fromtimestamp((stamp - 1) / 1000.0, tz=timezone.utc).date()
        daily[day] = daily.get(day, 0.0) + rate
        hours[day] = hours.get(day, 0) + 1
    # The first and last days are usually cut short, so they cannot be the worst day.
    whole_days = [item for item in daily.items() if hours[item[0]] == 24] or list(daily.items())
    result = {
        "total": total,
        "annual": annual,
        "daily": daily,
        "negative_hours": sum(1 for _, rate in rows if rate < 0) / float(len(rows)),
        "worst_day": min(whole_days, key=lambda item: item[1]),
        "coverage": len(rows) / float(hours_expected),
        "accounts": OrderedDict(),
    }
    for key, fees in ACCOUNTS.items():
        cost = 2 * bps(fees["spot"]) + 2 * bps(fees["future"])  # in and out of both legs
        result["accounts"][key] = {
            "cost": cost,
            "net": total - cost,
            "days_to_cover": cost / (annual / YEAR) if annual > 0 else None,
        }
    return result
