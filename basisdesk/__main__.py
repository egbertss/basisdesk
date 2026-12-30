"""Run with: python3 -m basisdesk"""
import argparse
import csv
import os
import sys
import time
from datetime import datetime, timezone

from . import calc, charts, data, demo, risk


def pct(value):
    return "{:.2f}%".format(value * 100)


def small_pct(value):
    return "{:.3f}%".format(value * 100)


def dollars(value):
    return "{}${:,.0f}".format("-" if value <= -0.5 else "", abs(value))


def positive_int(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def positive_amount(text):
    value = float(text)
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError("must be above 0")
    return value


def read_arguments(argv):
    parser = argparse.ArgumentParser(prog="basisdesk", description=__doc__)
    parser.add_argument("--days", type=positive_int, default=90, help="days of funding history (default 90)")
    parser.add_argument("--cash-rate", type=float, metavar="PERCENT",
                        help="a yearly cash rate you looked up, to compare against, for example 3.5")
    parser.add_argument("--position", type=positive_amount, metavar="USD",
                        help="size of the trade in dollars, to show the risk in money")
    parser.add_argument("--demo", action="store_true", help="invented prices, no internet needed")
    parser.add_argument("--out", default="output", help="folder for the results")
    return parser.parse_args(argv)


def print_basis(rows, spot, cash_rate):
    print("\nPART 1. BUY BITCOIN, SELL THE FUTURE")
    print("Kraken spot: bid {:,.1f}, ask {:,.1f}\n".format(spot["bid"], spot["ask"]))
    print("{:<15}{:>6}{:>12}{:>10}{:>12}{:>14}{:>14}".format(
        "Future", "Days", "Bid", "Premium", "Per year", "Net, small", "Net, large"))
    for row in rows:
        if row["bid"] is None:
            print("{:<15}{:>6.1f}   no bid, left out".format(row["name"], row["days"]))
            continue
        print("{:<15}{:>6.1f}{:>12,.1f}{:>10}{:>12}{:>14}{:>14}".format(
            row["name"], row["days"], row["bid"], pct(row["small"]["gross"]),
            pct(row["small"]["gross_annual"]), pct(row["small"]["net"]), pct(row["large"]["net"])))
    print("\nPremium and Net are totals until expiry. Net is after all fees.")
    if any(row["days"] < 7 for row in rows):
        print("Ignore 'Per year' for futures under a week from expiry. It exaggerates tiny gaps.")
    priced = [row for row in rows if row["bid"] is not None]
    for key, fees in calc.ACCOUNTS.items():
        winners = [row["name"] for row in priced if row[key]["net"] > 0]
        print("{}: {}".format(fees["label"], "profitable after fees on " + ", ".join(winners)
                              if winners else "no future covers the fees"))
    if cash_rate is not None:
        beating = [row["name"] for row in priced if row["large"]["net_annual"] * 100 > cash_rate]
        print("Beats {:.2f}% cash for a large account: {}".format(
            cash_rate, ", ".join(beating) if beating else "none"))


def print_funding(summary, days):
    print("\nPART 2. BUY BITCOIN, SELL THE PERPETUAL, LAST {} DAYS".format(days))
    print("Funding earned before fees: {} ({} a year at that pace)".format(
        pct(summary["total"]), pct(summary["annual"])))
    print("Hours when the seller paid instead: {}".format(pct(summary["negative_hours"])))
    print("Worst day for funding: {} ({})".format(summary["worst_day"][0], pct(summary["worst_day"][1])))
    for key, fees in calc.ACCOUNTS.items():
        result = summary["accounts"][key]
        wait = result["days_to_cover"]
        print("{}: {} after {} of fees. {}".format(
            fees["label"], pct(result["net"]), pct(result["cost"]),
            "Average funding never covers them." if wait is None
            else "Fees take about {:.0f} days to earn back.".format(wait)))
    if summary["coverage"] < 0.99:
        print("WARNING: only {} of the hours were returned. Missing hours are left out, "
              "not filled in.".format(pct(summary["coverage"])))


def print_risk(days, skipped, position):
    print("\nPART 3. HOW MUCH THAT TRADE CAN LOSE IN A DAY")
    if len(days) < 20:
        print("Only {} full days of data, which is too few. Use --days 90 or more.".format(len(days)))
        return
    hedged = risk.summary([row["hedged"] for row in days])
    bitcoin = risk.summary([row["bitcoin"] for row in days])
    print("{} full days, funding and price gap together, before fees.\n".format(hedged["days"]))
    print("{:<38}{:>14}{:>16}".format("", "Hedged trade", "Bitcoin alone"))
    lines = [("Daily volatility", "volatility"), ("95% value at risk, one day", "var"),
             ("95% expected shortfall, one day", "es"), ("Worst day", "worst"),
             ("Maximum drawdown", "drawdown")]
    for label, key in lines:
        print("{:<38}{:>14}{:>16}".format(label, small_pct(hedged[key]), small_pct(bitcoin[key])))
    if position is not None:
        print("\nOn ${:,.0f}:".format(position))
        for label, key in lines[1:]:
            print("{:<38}{:>14}{:>16}".format(
                label, dollars(hedged[key] * position), dollars(bitcoin[key] * position)))
    print("\nThese are losses, so a minus sign is a gain. The value at risk is a threshold that "
          "was passed\non {} of these days. It is not the most you can lose.".format(
              hedged["tail_days"]))
    if len(days) < 100:
        print("That is a small sample. Try --days 365.")
    if skipped:
        print("WARNING: days left out because an hour or a price was missing: {}.".format(skipped))


def save_tables(folder, rows, summary, days):
    with open(os.path.join(folder, "basis.csv"), "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["future", "days", "bid_usd", "premium", "premium_annual", "net_small",
                         "net_large", "net_annual_large", "breakeven_price_large"])
        for row in rows:
            line = [row["name"], round(row["days"], 3), row["bid"]]
            if row["bid"] is not None:
                small, large = row["small"], row["large"]
                line += [round(small["gross"], 6), round(small["gross_annual"], 6),
                         round(small["net"], 6), round(large["net"], 6),
                         round(large["net_annual"], 6), round(large["breakeven_future"], 2)]
            writer.writerow(line)
    with open(os.path.join(folder, "funding_daily.csv"), "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date_utc", "funding"])
        writer.writerows((day, "{:.8f}".format(value)) for day, value in summary["daily"].items())
    with open(os.path.join(folder, "risk_daily.csv"), "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date_utc", "funding", "premium_at_close", "hedged_return", "bitcoin_return"])
        for row in days:
            writer.writerow([row["day"]] + ["{:.8f}".format(row[key]) for key in
                                            ("funding", "premium", "hedged", "bitcoin")])


def main(argv=None):
    options = read_arguments(argv)
    source = demo if options.demo else data
    print("Invented prices, not market data." if options.demo
          else "Reading prices from Kraken and Deribit...")
    try:
        spot = source.spot_quote()
        contracts = source.dated_futures()
        history, prices, expected = source.funding_history(options.days)
        perpetual = source.perpetual_history(history[0][0], history[-1][0])
    except data.DataError as err:
        print("\nStopped, because a price source failed. No numbers were made up.\n{}".format(err),
              file=sys.stderr)
        return 1
    now_ms = int(time.time() * 1000)
    rows = calc.basis_table(spot["ask"], contracts, now_ms)
    summary = calc.funding_summary(history, expected)
    days, skipped = calc.daily_returns(history, prices, perpetual)
    index = next((c["index"] for c in contracts if c["index"]), None)
    if index and abs(spot["ask"] / index - 1) > 0.005:
        print("WARNING: Kraken and Deribit's Bitcoin prices differ by more than 0.5%. Run it again.")

    print_basis(rows, spot, options.cash_rate)
    print_funding(summary, options.days)
    print_risk(days, skipped, options.position)
    os.makedirs(options.out, exist_ok=True)
    save_tables(options.out, rows, summary, days)
    stamp = ("Invented prices from the demo." if options.demo else "Sources: Deribit, Kraken. "
             + datetime.now(timezone.utc).strftime("Read %d %B %Y, %H:%M UTC."))
    charts.basis_chart(rows, os.path.join(options.out, "basis.png"), stamp)
    charts.funding_chart(summary, os.path.join(options.out, "funding.png"), stamp)
    print("\nTables and charts saved in the '{}' folder.".format(options.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
