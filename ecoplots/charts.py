"""Charts: per-product series and the two-panel PNG (tons on top, price per ton below)."""
import textwrap

import matplotlib

matplotlib.use("Agg")  # no GUI backend: charts are rendered to files for the CLI, Flask and the exe

import matplotlib.dates as mdates  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter  # noqa: E402

from .products import hts_code  # noqa: E402

PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100",
           "#e87ba4", "#008300", "#6250d6", "#e34948",
           "#8c564b", "#17becf", "#7f7f7f", "#bcbd22"]


def build_products(df, descs, min_tons=1.0, ma_months=12, top_n=5):
    """Per product: top-N partners and their weight / price series (full history)."""
    full_idx = pd.date_range(df.date.min(), df.date.max(), freq="MS")
    products = {}
    for hts, g in df.groupby("HTS Number"):
        # country x month matrices; missing months = no recorded imports
        tons, value = (g.pivot_table(index="date", columns="Country", values=col, aggfunc="sum")
                        .reindex(full_idx).fillna(0) for col in ("tons", "value"))
        top = tons.loc[tons.index.max()].sort_values(ascending=False).head(top_n).index
        tons, value = tons[top], value[top]
        # Price: skip tiny shipments - a few kg at a high value make $100k+/ton spikes
        big = tons >= min_tons
        t_ok, v_ok = tons.where(big, 0), value.where(big, 0)
        products[hts] = dict(
            desc=descs[hts],
            tons=tons,
            tons_ma=tons.rolling(ma_months, min_periods=ma_months).mean(),
            price=v_ok / t_ok.where(big),
            # weighted moving-average price: rolling value / rolling tons
            price_ma=(v_ok.rolling(ma_months, min_periods=ma_months).sum()
                      / t_ok.rolling(ma_months, min_periods=ma_months).sum().where(lambda s: s > 0)),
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


def make_product_chart(hts, p, color, start, end, out, *, measure="gcv", min_tons=1.0,
                       ma_months=12, show_ma=False, category=None):
    """One figure per HTS product: tons on top, price per ton below, shared date axis."""
    cols = colors_for(list(p["tons"].columns), color)
    # Figure() rather than pyplot: no global state, so it's safe inside Flask's worker threads
    fig = Figure(figsize=(13, 9), dpi=150)
    ax_t, ax_p = fig.subplots(2, 1, sharex=True)

    draw_panel(ax_t, p, "tons", "tons_ma", cols, start, end, show_ma,
               "Metric tons per month")
    ax_t.set_title("Weight", loc="left", fontsize=11)

    draw_panel(ax_p, p, "price", "price_ma", cols, start, end, show_ma,
               "USD per metric ton (log scale)", log=True, yfmt="${:,.0f}")
    ax_p.set_title("Customs value per metric ton", loc="left", fontsize=11)
    set_date_axis(ax_p, start, end)  # shared, so this sets both panels

    legend_title = "Dark: monthly"
    if show_ma:
        legend_title += f"\nLight: {ma_months}-mo avg"
    ax_t.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=9,
                title=legend_title, alignment="left", title_fontsize=8.5)

    lead = f"{category}: " if category else ""
    fig.suptitle(f"{lead}US imports, top {len(cols)} trading partners by weight\n{hts_title(hts, p['desc'])}",
                 x=0.01, ha="left", fontsize=13)
    value_name = "CIF import value" if measure == "cif" else "general customs value"
    fig.text(0.01, 0.005,
             f"Source: USITC DataWeb, general imports, {start:%b %Y}–{end:%b %Y}. "
             f"1 metric ton = 1,000 kg. Price uses {value_name}; months under {min_tons:g} t "
             "are excluded. Moving-average price is weighted by tons.",
             fontsize=8, color="#666")
    fig.tight_layout(rect=(0, 0.015, 1, 1))
    fig.savefig(out)
    return out
