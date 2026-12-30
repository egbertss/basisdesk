"""Made-up returns with answers worked out by hand. They are not market data."""
import pytest

from basisdesk import calc, risk
from basisdesk.__main__ import main

HOUR, DAY = calc.DAY_MS // 24, calc.DAY_MS
RETURNS = [0.01, -0.02, 0.03, -0.04, 0.00, 0.02, -0.01, 0.01, 0.02, -0.03, 0.01]


def test_var_and_shortfall_by_hand():
    # Eleven returns, so the 10% point is exactly the second lowest: -3%.
    assert risk.value_at_risk(RETURNS, 0.90) == pytest.approx(0.03)
    assert risk.expected_shortfall(RETURNS, 0.90) == pytest.approx(0.035)  # average of 4% and 3%
    # The 5% point lies halfway between the two lowest, so only one day is beyond it.
    assert risk.value_at_risk(RETURNS, 0.95) == pytest.approx(0.035)
    assert risk.expected_shortfall(RETURNS, 0.95) == pytest.approx(0.04)


def test_drawdown_depends_on_the_order():
    # 100, 110, 88, 96.8: the fall from 110 to 88 is 20%.
    assert risk.max_drawdown([0.10, -0.20, 0.10]) == pytest.approx(0.20)
    assert risk.max_drawdown([0.10, 0.10, -0.20]) == pytest.approx(0.20)
    assert risk.max_drawdown([-0.10, -0.10]) == pytest.approx(0.19)  # from the starting value
    assert risk.max_drawdown([0.01, 0.02]) == 0


def test_summary():
    result = risk.summary([0.01, -0.01, 0.03])
    assert result["volatility"] == pytest.approx(0.02)  # divides by n - 1
    assert result["worst"] == pytest.approx(0.01)
    with pytest.raises(ValueError):
        risk.summary([0.01])


def market(hours, premium, price):
    """Hourly funding, index and perpetual. premium and price are functions of the hour."""
    stamps = range(0, hours + 1)
    return ([(k * HOUR, 0.00001) for k in stamps], [(k * HOUR, price(k)) for k in stamps],
            {k * HOUR: price(k) * (1 + premium(k)) for k in stamps})


def test_bitcoin_price_does_not_move_the_hedged_trade():
    days, skipped = calc.daily_returns(*market(48, lambda k: 0.001, lambda k: 100.0 + k))
    assert skipped == 0 and len(days) == 2
    assert days[0]["bitcoin"] == pytest.approx(0.24)
    assert days[0]["hedged"] == pytest.approx(0.00024)  # the funding of 24 hours


def test_a_wider_premium_is_a_loss():
    days, _ = calc.daily_returns(*market(24, lambda k: 0.01 if k == 24 else 0.0, lambda k: 100.0))
    assert days[0]["hedged"] == pytest.approx(1 / 1.01 - 1 + 0.00024)


def test_hedged_return_matches_the_two_legs():
    # Hold 1 BTC, sell 101 dollars of the perpetual at 101. Bitcoin goes 100 to 80, the perpetual to 80.4.
    coin_and_gain = (1 + 101.0 * (1 / 80.4 - 1 / 101.0)) * 80.0
    funding, index, perpetual = market(24, lambda k: 0.01 if k < 24 else 0.005,
                                       lambda k: 100.0 if k < 24 else 80.0)
    days, _ = calc.daily_returns(funding, index, perpetual)
    assert days[0]["hedged"] - 0.00024 == pytest.approx(coin_and_gain / 100.0 - 1)


def test_a_day_with_a_gap_is_left_out():
    funding, index, perpetual = market(72, lambda k: 0.0, lambda k: 100.0)
    del funding[30]
    days, skipped = calc.daily_returns(funding, index, perpetual)
    assert len(days) == 2 and skipped == 1


def test_part_days_at_the_ends_are_not_gaps():
    funding, index, perpetual = market(60, lambda k: 0.0, lambda k: 100.0)
    days, skipped = calc.daily_returns(funding[5:], index[5:], perpetual)
    assert len(days) == 1 and skipped == 0


def test_demo_needs_no_internet(tmp_path, capsys):
    assert main(["--demo", "--position", "10000", "--out", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert "Invented prices" in printed and "On $10,000:" in printed and "WARNING" not in printed
