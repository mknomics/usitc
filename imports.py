"""US chain link fencing imports: top trading partners per HTS product.

Makes one PNG per HTS product, each with two panels sharing the date axis:
  1. Weight (metric tons per month)
  2. Price per ton (customs value / metric tons, log scale)

Partners are the top N by weight in the latest month of data for each product.
Data comes from the USITC DataWeb API (token: api_key in .env). PNGs go next to this script.

Usage:
    python imports.py                        # API, full history, default products
    python imports.py --years 10             # last 10 years only
    python imports.py -y 5 -hts 7306305031 --show-moving-average
    python imports.py -measure cif --end 06/2026   # CIF value, stop at June 2026
    python imports.py --help

Requires: pandas, matplotlib, requests, python-dotenv
"""
import argparse
import textwrap
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

from load import load_api

HERE = Path(__file__).resolve().parent
TOP_N = 5

PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100",
           "#e87ba4", "#008300", "#6250d6", "#e34948",
           "#8c564b", "#17becf", "#7f7f7f", "#bcbd22"]


def parse_args():
    ap = argparse.ArgumentParser(
        description="Plot weight and price per ton for the top US import partners, one chart per HTS product.")
    ap.add_argument("-y", "--years", type=float, default=None,
                    help="plot the last N years of history (default: all available data)")
    ap.add_argument("--start", default="01/1989",
                    help="first month to request, MM/YYYY (default: 01/1989)")
    ap.add_argument("--end", default=None,
                    help="last month to request, MM/YYYY (default: latest published month)")
    ap.add_argument("--outdir", type=Path, default=HERE,
                    help="folder for the PNGs (default: this script's folder)")
    ap.add_argument("--min-tons", type=float, default=1.0,
                    help="months under this many metric tons are left out of price per ton (default: 1)")
    ap.add_argument("-ma", "--moving-average", type=int, default=12,
                    help="months for moving average (default: 12)")
    ap.add_argument("-show_ma", "--show-moving-average", action="store_true",
                    help="show moving average on the chart (default: False)")
    ap.add_argument("-hts", "--hts", type=int, nargs="+", default=None,
                    help="only these HTS-10 codes (default: the chain link fencing codes in load.py)")
    ap.add_argument("-measure", "--measure", choices=["cif", "gcv"], default="gcv",
                    help="which value measure to use (default: gcv)")
    args = ap.parse_args()
    if args.years is not None and args.years <= 0:
        ap.error("--years must be greater than 0")
    return args


def build_products(df, descs, min_tons, ma_arg):
    """Per product: top-N partners and their weight / price series (full history)."""
    full_idx = pd.date_range(df.date.min(), df.date.max(), freq="MS")
    products = {}
    for hts, g in df.groupby("HTS Number"):
        # country x month matrices; missing months = no recorded imports
        tons, value = (g.pivot_table(index="date", columns="Country", values=col, aggfunc="sum")
                        .reindex(full_idx).fillna(0) for col in ("tons", "value"))
        top = tons.loc[tons.index.max()].sort_values(ascending=False).head(TOP_N).index
        tons, value = tons[top], value[top]
        # Price: skip tiny shipments - a few kg at a high value make $100k+/ton spikes
        big = tons >= min_tons
        t_ok, v_ok = tons.where(big, 0), value.where(big, 0)
        products[hts] = dict(
            desc=descs[hts],
            tons=tons,
            tons_ma=tons.rolling(ma_arg, min_periods=ma_arg).mean(),
            price=v_ok / t_ok.where(big),
            # weighted moving-average price: rolling value / rolling tons
            price_ma=(v_ok.rolling(ma_arg, min_periods=ma_arg).sum()
                      / t_ok.rolling(ma_arg, min_periods=ma_arg).sum().where(lambda s: s > 0)),
        )
    return products, full_idx


def assign_colors(products):
    """One color per country across every chart, so a country looks the same in each file.

    If there are more countries than colors, the palette repeats; any clash inside a single
    chart is resolved in colors_for().
    """
    countries = list(dict.fromkeys(c for p in products.values() for c in p["tons"].columns))
    return {c: PALETTE[i % len(PALETTE)] for i, c in enumerate(countries)}


def colors_for(countries, color):
    """Colors for one chart: the shared ones, unless two partners would share a color."""
    picked = [color[c] for c in countries]
    if len(set(picked)) == len(picked):
        return dict(zip(countries, picked))
    return dict(zip(countries, PALETTE))


def hts_code(hts):
    return f"{hts // 10**6}.{hts // 10**4 % 100:02d}.{hts % 10**4:04d}"


def hts_title(hts, desc):
    return f"HTS {hts_code(hts)}: " + textwrap.shorten(desc.capitalize(), 90)


def set_date_axis(ax, start, end):
    span_years = (end - start).days / 365.25
    if span_years > 12:
        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    elif span_years > 3:
        ax.xaxis.set_major_locator(mdates.YearLocator(1))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    else:
        loc = mdates.AutoDateLocator()
        ax.xaxis.set_major_locator(loc)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(loc))
    ax.set_xlim(start, end + pd.DateOffset(months=1 if span_years <= 3 else 3))


def draw_panel(ax, p, series, ma, cols, start, end, show_ma, ylabel, log=False, yfmt="{:,.0f}"):
    # moving averages were computed on full history, so they're valid from the first plotted month
    s = p[series].loc[start:end]
    s_ma = p[ma].loc[start:end]
    for c, col in cols.items():
        # light moving average behind, dark raw monthly series on top
        if show_ma:
            ax.plot(s_ma.index, s_ma[c], color=col, lw=3, alpha=0.3, zorder=2)
        ax.plot(s.index, s[c], color=col, lw=1.1, zorder=3, label=c)
    ax.set_ylabel(ylabel)
    if log:
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5)))
        ax.yaxis.set_minor_formatter(NullFormatter())
    else:
        ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: yfmt.format(v)))
    ax.grid(axis="y", color="#e5e5e5", lw=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def make_product_chart(hts, p, color, start, end, args, out):
    """One figure per HTS product: tons on top, price per ton below, shared date axis."""
    cols = colors_for(list(p["tons"].columns), color)
    fig, (ax_t, ax_p) = plt.subplots(2, 1, figsize=(13, 9), dpi=150, sharex=True)

    draw_panel(ax_t, p, "tons", "tons_ma", cols, start, end, args.show_moving_average,
               "Metric tons per month")
    ax_t.set_title("Weight", loc="left", fontsize=11)

    draw_panel(ax_p, p, "price", "price_ma", cols, start, end, args.show_moving_average,
               "USD per metric ton (log scale)", log=True, yfmt="${:,.0f}")
    ax_p.set_title("Customs value per metric ton", loc="left", fontsize=11)
    set_date_axis(ax_p, start, end)  # shared, so this sets both panels

    legend_title = "Dark: monthly"
    if args.show_moving_average:
        legend_title += f"\nLight: {args.moving_average}-mo avg"
    ax_t.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=9,
                title=legend_title, alignment="left", title_fontsize=8.5)

    fig.suptitle(f"US imports, top {len(cols)} trading partners by weight\n{hts_title(hts, p['desc'])}",
                 x=0.01, ha="left", fontsize=13)
    measure = "CIF import value" if args.measure == "cif" else "general customs value"
    fig.text(0.01, 0.005,
             f"Source: USITC DataWeb, general imports, {start:%b %Y}–{end:%b %Y}. "
             f"1 metric ton = 1,000 kg. Price uses {measure}; months under {args.min_tons:g} t "
             "are excluded. Moving-average price is weighted by tons.",
             fontsize=8, color="#666")
    fig.tight_layout(rect=(0, 0.015, 1, 1))
    fig.savefig(out)
    plt.close(fig)
    print(f"Saved {out}")


def main():
    args = parse_args()
    df, descs = load_api(hts=args.hts, measure=args.measure, start=args.start, end=args.end)
    if df.empty:
        raise SystemExit("No rows left to plot. Check --hts against the codes in the data.")
    products, full_idx = build_products(df, descs, args.min_tons, args.moving_average)

    end = full_idx.max()
    start = full_idx.min()
    if args.years is not None:
        # e.g. 10 years ending Aug 2026 -> Sep 2016 through Aug 2026
        start = max(start, end - pd.DateOffset(months=round(args.years * 12) - 1))
    print(f"Plotting {start:%b %Y} to {end:%b %Y}")

    color = assign_colors(products)
    args.outdir.mkdir(parents=True, exist_ok=True)
    for hts, p in products.items():
        out = args.outdir / f"hts_{hts_code(hts)}.png"
        make_product_chart(hts, p, color, start, end, args, out)


if __name__ == "__main__":
    main()
