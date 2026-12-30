"""Risk measures for a list of daily returns. Pure Python, so each one can be checked by hand.

Returns are decimals (0.01 = 1%). Losses are reported as positive numbers.
VaR uses the same rule as PERCENTILE.INC in Excel.
"""
from math import floor
from statistics import stdev


def quantile(values, share):
    """The value with `share` of the data below it, interpolated between neighbours."""
    if not values or not 0 <= share <= 1:
        raise ValueError("Needs data and a share between 0 and 1")
    ordered = sorted(values)
    place = share * (len(ordered) - 1)
    low = int(floor(place))
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (place - low) * (ordered[high] - ordered[low])


def value_at_risk(returns, level=0.95):
    """The loss passed on about 1 - level of the days. Not the largest possible loss."""
    return -quantile(returns, round(1 - level, 10))


def tail(returns, level=0.95):
    """The days at or beyond the VaR."""
    limit = -value_at_risk(returns, level)
    return [value for value in returns if value <= limit + 1e-12]  # keeps a day exactly on it


def expected_shortfall(returns, level=0.95):
    """The average loss on the days at or beyond the VaR."""
    worst = tail(returns, level)
    return -sum(worst) / len(worst)


def max_drawdown(returns):
    """The largest fall from an earlier peak, with the starting value counted as a peak."""
    value = peak = 1.0
    largest = 0.0
    for change in returns:
        value *= 1 + change
        peak = max(peak, value)
        largest = max(largest, 1 - value / peak)
    return largest


def summary(returns, level=0.95):
    if len(returns) < 2:
        raise ValueError("Needs at least two days")
    return {
        "days": len(returns),
        "volatility": stdev(returns),
        "var": value_at_risk(returns, level),
        "es": expected_shortfall(returns, level),
        "tail_days": len(tail(returns, level)),
        "worst": -min(returns),
        "drawdown": max_drawdown(returns),
    }
