"""Fetch live prices from free public sources. No account or API key needed.

Nothing is filled in or estimated here. If a price is missing, it stays missing.
"""
import time

import requests

DERIBIT = "https://www.deribit.com/api/v2/public/"
KRAKEN = "https://api.kraken.com/0/public/Ticker"
HOUR_MS = 3600 * 1000
CHUNK_HOURS = 24 * 25  # funding history is requested in 25-day pieces
PAUSE = 0.25  # seconds before each request
WAITS = (2, 5, 10, 20, 30)  # seconds to wait after a 'too many requests' answer


class DataError(Exception):
    """A source did not return usable data."""


def _get(url, params):
    try:
        for wait in WAITS + (None,):
            time.sleep(PAUSE)
            response = requests.get(url, params=params, timeout=20)
            if response.status_code != 429 or wait is None:
                break
            print("The exchange asked for a pause. Trying again in {} seconds.".format(wait))
            time.sleep(wait)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as err:
        raise DataError("Could not read {}: {}".format(url, err))


def _deribit(method, **params):
    body = _get(DERIBIT + method, params)
    if "result" not in body:
        raise DataError("Deribit {} returned an error: {}".format(method, body.get("error")))
    return body["result"]


def spot_quote():
    """Best BTC/USD bid and ask on Kraken."""
    body = _get(KRAKEN, {"pair": "XBTUSD"})
    if body.get("error"):
        raise DataError("Kraken returned an error: {}".format(body["error"]))
    quotes = list((body.get("result") or {}).values())
    if len(quotes) != 1:
        raise DataError("Kraken did not return one BTC/USD quote")
    bid, ask = float(quotes[0]["b"][0]), float(quotes[0]["a"][0])
    if not 0 < bid <= ask:
        raise DataError("Kraken returned an unusable quote: {} / {}".format(bid, ask))
    return {"bid": bid, "ask": ask}


def dated_futures():
    """Every open BTC future with an expiry date, with its best bid."""
    contracts = []
    for item in _deribit("get_instruments", currency="BTC", kind="future", expired="false"):
        if item.get("settlement_period") == "perpetual":
            continue
        if item.get("instrument_type") != "reversed" or not item.get("is_active"):
            continue
        quote = _deribit("ticker", instrument_name=item["instrument_name"])
        contracts.append({
            "name": item["instrument_name"],
            "period": item["settlement_period"],
            "expiry_ms": item["expiration_timestamp"],
            "bid": quote.get("best_bid_price") or None,  # Deribit sends 0 for an empty book
            "index": quote.get("index_price"),
            "time_ms": quote["timestamp"],
        })
    if not contracts:
        raise DataError("Deribit returned no dated BTC futures")
    return sorted(contracts, key=lambda c: c["expiry_ms"])


def funding_history(days, end_ms=None):
    """Hourly funding rates of the BTC perpetual, with Deribit's Bitcoin index at the same hour.

    Returns (funding rows, index rows, hours_expected).
    """
    end = (end_ms or int(time.time() * 1000)) // HOUR_MS * HOUR_MS
    first = end - days * 24 * HOUR_MS
    rows, index = {}, {}
    start = first
    while start < end:
        stop = min(start + CHUNK_HOURS * HOUR_MS, end)
        for row in _deribit("get_funding_rate_history", instrument_name="BTC-PERPETUAL",
                            start_timestamp=start, end_timestamp=stop):
            if first < row["timestamp"] <= end:
                rows[row["timestamp"]] = row["interest_1h"]
                if row.get("index_price"):
                    index[row["timestamp"]] = row["index_price"]
        start = stop
    if not rows:
        raise DataError("Deribit returned no funding history")
    return sorted(rows.items()), sorted(index.items()), days * 24


def perpetual_history(first_ms, last_ms):
    """Hourly prices of the BTC perpetual, as {time: price}.

    Deribit stamps a candle with the hour it opens. Its close is the price an hour later, so
    the stamp is moved forward to line up with the index.
    """
    prices = {}
    start = first_ms - HOUR_MS
    while start < last_ms:
        stop = min(start + CHUNK_HOURS * HOUR_MS, last_ms)
        body = _deribit("get_tradingview_chart_data", instrument_name="BTC-PERPETUAL",
                        start_timestamp=start, end_timestamp=stop, resolution="60")
        for stamp, close in zip(body.get("ticks") or [], body.get("close") or []):
            if first_ms <= stamp + HOUR_MS <= last_ms and close:
                prices[stamp + HOUR_MS] = close
        start = stop
    if not prices:
        raise DataError("Deribit returned no price history for the perpetual")
    return prices
