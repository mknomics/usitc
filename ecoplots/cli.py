"""Command line: same options as before, now a thin layer over pipeline.run().

    python -m ecoplots                          # full history, default products
    python -m ecoplots --years 10               # last 10 years only
    python -m ecoplots -y 5 -hts 7306305031 --show-moving-average
    python -m ecoplots -measure cif --end 06/2026
    python -m ecoplots --category chainlink wire  # only these categories
    python -m ecoplots --help
"""
import argparse
import logging
import sys
from pathlib import Path

from . import config, products
from .dataweb import DataWebError
from .pipeline import RunParams, run


def parse_args(argv=None):
    d = RunParams()
    ap = argparse.ArgumentParser(
        prog="ecoplots",
        description="Plot weight and price per ton for the top US import partners, "
                    "one chart per HTS product, from the USITC DataWeb API.")
    ap.add_argument("-y", "--years", type=float, default=d.years,
                    help="plot the last N years of history (default: all available data)")
    ap.add_argument("--start", default=d.start,
                    help=f"first month to request, MM/YYYY (default: {d.start})")
    ap.add_argument("--end", default=d.end,
                    help="last month to request, MM/YYYY (default: latest published month)")
    ap.add_argument("--outdir", type=Path, default=d.outdir,
                    help=f"folder for the PNGs (default: {d.outdir})")
    ap.add_argument("-n", "--top-n", type=int, default=d.top_n,
                    help=f"trading partners per product (default: {d.top_n})")
    ap.add_argument("--min-tons", type=float, default=d.min_tons,
                    help="months under this many metric tons are left out of price per ton (default: 1)")
    ap.add_argument("-ma", "--moving-average", type=int, default=d.ma_months,
                    help=f"months for moving average (default: {d.ma_months})")
    ap.add_argument("-show_ma", "--show-moving-average", action="store_true",
                    help="show moving average on the chart")
    cats = ", ".join(f"{c.slug} ({c.name})" for c in products.CATEGORIES)
    ap.add_argument("-c", "--category", nargs="+", choices=[c.slug for c in products.CATEGORIES],
                    help=f"only these product categories: {cats} (default: all)")
    ap.add_argument("-hts", "--hts", type=int, nargs="+", default=None,
                    help="HTS-10 codes to plot; combined with --category if both are given "
                         "(default: every product in products.py)")
    ap.add_argument("-measure", "--measure", choices=["cif", "gcv"], default=d.measure,
                    help=f"which value measure to use (default: {d.measure})")
    a = ap.parse_args(argv)
    hts = products.codes_for(a.category or []) + [h for h in (a.hts or []) if h not in
                                                  products.codes_for(a.category or [])]
    return RunParams(hts=hts or d.hts, measure=a.measure, start=a.start, end=a.end, years=a.years,
                     top_n=a.top_n, min_tons=a.min_tons, ma_months=a.moving_average,
                     show_ma=a.show_moving_average, outdir=a.outdir)


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config.ensure_dirs()
    try:
        run(parse_args(argv))
    except (ValueError, DataWebError) as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main()
