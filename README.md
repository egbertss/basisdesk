# Basisdesk

[![tests](https://github.com/egbertss/basisdesk/actions/workflows/tests.yml/badge.svg)](https://github.com/egbertss/basisdesk/actions/workflows/tests.yml)

Basisdesk checks whether the Bitcoin cash-and-carry trade makes money after fees. It reads live
public prices and gives an answer for a small account and a large one. It also shows how much the
trade can lose in a day, next to holding Bitcoin alone.

![Premium of each future against the fees](docs/basis.png)

*Invented prices, from `python3 -m basisdesk --demo`.*

## What I found

I ran it on 30 December 2026, with 365 days of funding history.

- The trade made money but paid less than a US Treasury bill. The future expiring in December 2027
  earned a large account 3.95% after fees. One-year Treasuries yielded
  [4.77%](https://www.federalreserve.gov/releases/h15/) on 24 December.
- Fees decide who can do it. A small account needs a premium of about 1.67% to break even, so only
  the three longest futures paid. A large account made money on six of the twelve.
- Selling the perpetual earned 1.52% in funding over the year. After fees that left 1.25% for a
  large account and a loss of 0.15% for a small one.
- The hedge took out nearly all of Bitcoin's price risk. These are losses, before fees:

| | Hedged trade | Bitcoin alone |
| --- | --- | --- |
| Value at risk, 95%, one day | 0.04% | 3.89% |
| Expected shortfall, 95%, one day | 0.07% | 6.27% |
| Worst day | 0.32% | 13.99% |
| Maximum drawdown | 0.73% | 55.62% |

These figures do not include the risk that an exchange fails.

## The trade

Bitcoin futures often trade above the spot price. You can buy Bitcoin today, sell the future at
the higher price and wait. At expiry the two prices meet, and you keep the gap whichever way
Bitcoin moved. The gap is called the basis.

A perpetual is a future with no expiry date. When it trades above spot, buyers pay sellers a
small amount called funding. If you hold Bitcoin and sell the perpetual, you collect it. When
the perpetual trades below spot, you pay instead.

## What it shows

1. The premium of every dated Bitcoin future on Deribit over spot on Kraken, before and after fees.
2. What selling the perpetual would have earned over the last 90 days, how often funding turned
   negative, and how long the fees take to earn back.

3. The risk of the perpetual trade: daily volatility, value at risk, expected shortfall, the worst
   day and the maximum drawdown, with Bitcoin alone in the next column.

It saves two charts and three CSV files in an `output` folder.

## Run it

You need Python 3.9 or newer. The demo works without internet.

```
git clone https://github.com/egbertss/basisdesk.git
cd basisdesk
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 -m basisdesk --demo
```

For live prices:

```
python3 -m basisdesk
python3 -m basisdesk --days 365 --cash-rate 3.5 --position 10000
```

`--cash-rate` compares the trade with a yearly cash rate that you look up yourself. `--position`
shows the risk in dollars.
Run the tests with `python3 -m pytest`.

## How it works

It buys spot at the ask and sells the future at the bid, because those are the prices you could
trade at. Mid prices would make the trade look better than it is.

| Fee | Small account | Large account |
| --- | --- | --- |
| Kraken spot, taker | 0.80% | 0.10% |
| Deribit futures, taker | 0.035% | 0.035% |
| Deribit delivery, monthly and quarterly | 0.025% | 0.025% |

These are published rates checked on 29 December 2026. The large account is Kraken's $10m+ a month
tier. You can change them at the top of `basisdesk/calc.py`.

### The risk figures

You hold one Bitcoin and sell its dollar value in the perpetual, which pays in Bitcoin. Bitcoin's
own price drops out, so the pair gains or loses on two things: the funding, and changes in the gap
between the perpetual and spot. If the gap widens, the trade shows a loss until it narrows again.

| Measure | How it is worked out |
| --- | --- |
| Value at risk, 95% | The daily loss that was passed on about 5% of days. The same rule as `PERCENTILE.INC` in Excel |
| Expected shortfall, 95% | The average loss on those days |
| Maximum drawdown | The largest fall from an earlier peak, at daily closes |

`risk_daily.csv` holds the daily returns, so every figure can be checked in Excel. Volatility is
shown per day. Scaling it to a year with a square root assumes that one day says nothing about the
next, and a price gap that keeps closing breaks that.

Missing prices are left out and reported. Nothing is estimated or filled in.

## What it leaves out

- Order size. It uses the best price only, so a large order would get a worse one.
- Exchange failure. Your Bitcoin sits on an exchange while the trade is open.
- Transfer costs between Kraken and Deribit, and tax.
- Losses within a day. The risk figures compare midnight with midnight, UTC.
- Anything that did not happen in the days you load. A calm period makes the value at risk look small.
- Margin. It assumes the Bitcoin you bought is posted as collateral, with no borrowing.

This is a learning project and not investment advice.
