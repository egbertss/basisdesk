"""Two charts, saved as PNG files."""
import matplotlib
import matplotlib.dates
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .calc import ACCOUNTS, DELIVERY_BPS, breakeven_basis  # noqa: E402

BLUE, INK, MUTED, GRID, PAPER = "#257de0", "#191919", "#666666", "#e7e7e7", "#ffffff"


def _figure(title, subtitle):
    fig, ax = plt.subplots(figsize=(9, 5), facecolor=PAPER)
    ax.set_facecolor(PAPER)
    fig.subplots_adjust(top=0.82, bottom=0.16, left=0.09, right=0.8)
    fig.text(0.09, 0.93, title, fontsize=14, fontweight="bold", color=INK)
    fig.text(0.09, 0.875, subtitle, fontsize=10, color=MUTED)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda value, _: "{:.2f}%".format(value)))
    return fig, ax


def basis_chart(rows, path, stamp):
    rows = [row for row in rows if row["bid"] is not None]
    if not rows:
        return False
    fig, ax = _figure("Does the futures premium cover the fees?",
                      "Premium of each future over spot. A bar must pass a line to make money "
                      "at that fee level.")
    values = [row["small"]["gross"] * 100 for row in rows]
    ax.bar(range(len(rows)), values, width=0.5, color=BLUE)
    for x, value in enumerate(values):
        ax.annotate("{:.2f}%".format(value), (x, value), ha="center", fontsize=9, color=INK,
                    va="bottom" if value >= 0 else "top",
                    xytext=(0, 3 if value >= 0 else -3), textcoords="offset points",
                    zorder=5, bbox={"facecolor": PAPER, "edgecolor": "none", "pad": 1})
    for fees, style, name in ((ACCOUNTS["small"], "-", "Small account"),
                              (ACCOUNTS["large"], "--", "Large account")):
        level = breakeven_basis(fees, DELIVERY_BPS) * 100
        ax.axhline(level, color=INK, linewidth=1.3, linestyle=style)
        ax.annotate("{}\nneeds {:.2f}%".format(name, level), (1.01, level),
                    xycoords=("axes fraction", "data"), va="center", fontsize=9, color=INK)
    ax.axhline(0, color=MUTED, linewidth=0.8)
    ax.margins(y=0.12)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels(["{}\n{:.0f} days".format(row["name"].replace("BTC-", ""), row["days"])
                        for row in rows], fontsize=9)
    fig.text(0.09, 0.03, stamp, fontsize=8, color=MUTED)
    fig.savefig(path, dpi=160, facecolor=PAPER)
    plt.close(fig)
    return True


def funding_chart(summary, path, stamp):
    fig, ax = _figure("What selling the perpetual would have earned",
                      "Funding added up day by day, before fees, as a share of the position.")
    running, total = [], 0.0
    for value in summary["daily"].values():
        total += value * 100
        running.append(total)
    days = list(summary["daily"])
    ax.plot(days, running, color=BLUE, linewidth=2)
    ax.plot(days[-1:], running[-1:], "o", color=BLUE, markersize=8)
    ax.annotate("{:.2f}%".format(running[-1]), (days[-1], running[-1]), xytext=(10, 0),
                textcoords="offset points", va="center", fontsize=10, color=INK)
    ax.axhline(0, color=MUTED, linewidth=0.8)
    locator = matplotlib.dates.AutoDateLocator(maxticks=7)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(matplotlib.dates.ConciseDateFormatter(locator))
    fig.text(0.09, 0.03, stamp, fontsize=8, color=MUTED)
    fig.savefig(path, dpi=160, facecolor=PAPER)
    plt.close(fig)
