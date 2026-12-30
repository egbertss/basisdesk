"""Tests use made-up prices with answers worked out by hand. They are not market data."""
import csv

import pytest

from basisdesk import calc, data, risk
from basisdesk.__main__ import main

HOUR, DAY = data.HOUR_MS, calc.DAY_MS
FREE = {"spot": 0.0, "future": 0.0}


def test_carry_without_fees():
    result = calc.carry(100.0, 102.0, 73, FREE, 0.0)
    assert result["gross"] == pytest.approx(0.02)
    assert result["net"] == pytest.approx(0.02)
    assert result["net_annual"] == pytest.approx(0.10)  # 73 days is a fifth of a year


def test_carry_with_fees():
    # Pay 101. Receive 105 less 1% + 1% + 1% = 101.85.
    result = calc.carry(100.0, 105.0, 30, {"spot": 100.0, "future": 100.0}, 100.0)
    assert result["net"] == pytest.approx(101.85 / 101 - 1)


@pytest.mark.parametrize("key", ["small", "large"])
def test_breakeven_price_gives_zero_profit(key):
    fees = calc.ACCOUNTS[key]
    price = calc.carry(100.0, 100.0, 30, fees, 2.5)["breakeven_future"]
    assert calc.carry(100.0, price, 30, fees, 2.5)["net"] == pytest.approx(0, abs=1e-12)


@pytest.mark.parametrize("end_price", [50.0, 100.0, 200.0])
def test_hedge_locks_the_same_dollars_at_any_final_price(end_price):
    # Hold 1 BTC, sell 102 dollars of an inverse future at 102. Its gain is paid in BTC.
    future_gain_btc = 102.0 * (1 / end_price - 1 / 102.0)
    assert (1 + future_gain_btc) * end_price == pytest.approx(102.0)


def test_missing_bid_and_expired_contract():
    contracts = [
        {"name": "GONE", "period": "week", "expiry_ms": -1, "bid": 100.0},
        {"name": "EMPTY", "period": "month", "expiry_ms": 30 * DAY, "bid": None},
    ]
    rows = calc.basis_table(100.0, contracts, 0)
    assert [row["name"] for row in rows] == ["EMPTY"]
    assert "small" not in rows[0]


def test_funding_summary():
    rows = [(hour * HOUR, 0.0001 if hour <= 24 else -0.00005) for hour in range(1, 49)]
    result = calc.funding_summary(rows, 48)
    assert result["total"] == pytest.approx(0.0012)
    assert result["annual"] == pytest.approx(0.0012 / 2 * 365)
    assert result["negative_hours"] == 0.5
    assert len(result["daily"]) == 2
    assert result["worst_day"][1] == pytest.approx(-0.0012)
    assert result["accounts"]["large"]["cost"] == pytest.approx(0.0027)


def test_worst_day_ignores_part_days():
    # Two bad hours at the end of day one, then a full, better day two.
    rows = [(23 * HOUR, -0.01), (24 * HOUR, -0.01)]
    rows += [(hour * HOUR, 0.00001) for hour in range(25, 49)]
    assert calc.funding_summary(rows, 26)["worst_day"][1] == pytest.approx(0.00024)


def test_negative_funding_never_covers_fees():
    result = calc.funding_summary([(HOUR, -0.0001)], 2)
    assert result["accounts"]["small"]["days_to_cover"] is None
    assert result["coverage"] == 0.5


def fake_get(url, params):
    """Answers in the shape shown in the Kraken and Deribit documentation."""
    if "kraken" in url:
        return {"error": [], "result": {"XXBTZUSD": {
            "a": ["100.0", "1", "1.000"], "b": ["99.9", "1", "1.000"]}}}
    now = data.time.time() * 1000
    if url.endswith("get_instruments"):
        def item(name, period, days, kind="reversed"):
            return {"instrument_name": name, "settlement_period": period, "is_active": True,
                    "instrument_type": kind, "expiration_timestamp": int(now + days * DAY)}
        return {"result": [item("BTC-PERPETUAL", "perpetual", 9999), item("BTC-B", "month", 180),
                           item("BTC-A", "week", 5), item("BTC-C", "month", 90),
                           item("BTC_USDC-X", "month", 90, "linear")]}
    if url.endswith("ticker"):
        bid = {"BTC-A": 100.1, "BTC-B": 103.0, "BTC-C": 0}[params["instrument_name"]]
        return {"result": {"best_bid_price": bid, "index_price": 100.0, "timestamp": int(now)}}
    if url.endswith("get_tradingview_chart_data"):
        ticks = list(range(params["start_timestamp"], params["end_timestamp"] + 1, HOUR))
        return {"result": {"status": "ok", "ticks": ticks, "close": [100.5] * len(ticks)}}
    # Both ends included, so pieces overlap by one hour, which must not count twice.
    return {"result": [{"timestamp": stamp, "interest_1h": 0.00001, "index_price": 100.0} for stamp in
                       range(params["start_timestamp"], params["end_timestamp"] + 1, HOUR)]}


def test_too_many_requests_waits_and_tries_again(monkeypatch):
    calls, waited = [], []

    def get(url, params, timeout):
        calls.append(url)
        response = data.requests.Response()
        response.status_code = 429 if len(calls) < 3 else 200
        response._content = b'{"ok": 1}'
        return response

    monkeypatch.setattr(data.requests, "get", get)
    monkeypatch.setattr(data.time, "sleep", waited.append)
    assert data._get("https://example.com", {}) == {"ok": 1}
    assert len(calls) == 3 and 2 in waited and 5 in waited


def test_funding_pieces_do_not_overlap(monkeypatch):
    monkeypatch.setattr(data, "_get", fake_get)
    rows, index, expected = data.funding_history(60)
    assert len(rows) == len(index) == expected == 60 * 24


def test_candle_close_belongs_to_the_next_hour(monkeypatch):
    # The candle that opens at 01:00 closes at 02:00.
    body = {"ticks": [0, HOUR, 2 * HOUR], "close": [10.0, 11.0, 12.0]}
    monkeypatch.setattr(data, "_get", lambda url, params: {"result": body})
    assert data.perpetual_history(HOUR, 2 * HOUR) == {HOUR: 10.0, 2 * HOUR: 11.0}


def test_full_run(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(data, "_get", fake_get)
    assert main(["--days", "60", "--cash-rate", "3", "--out", str(tmp_path)]) == 0
    printed = capsys.readouterr().out
    assert "no bid, left out" in printed
    assert "PERPETUAL " not in printed and "USDC" not in printed
    assert "WARNING" not in printed
    assert "Hedged trade" in printed
    for name in ("basis.png", "funding.png", "basis.csv", "funding_daily.csv", "risk_daily.csv"):
        assert (tmp_path / name).stat().st_size > 0
    with open(str(tmp_path / "basis.csv")) as handle:
        assert [row["future"] for row in csv.DictReader(handle)] == ["BTC-A", "BTC-C", "BTC-B"]


def test_source_failure_stops_without_numbers(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(data, "_get", lambda url, params: {"error": ["EService:Unavailable"]})
    assert main(["--out", str(tmp_path / "x")]) == 1
    assert "No numbers were made up" in capsys.readouterr().err
    assert not (tmp_path / "x").exists()
