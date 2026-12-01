"""One entry point for a chart run, shared by the CLI and (next step) the Flask app.

    params = RunParams(years=5, show_ma=True)
    result = run(params)
    for chart in result.charts:
        print(chart.path)

RunParams mirrors the CLI options one-to-one, so the web form can map onto it field by field.
"""
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import charts, config, products
from .dataweb import DataWebError, load_api

log = logging.getLogger(__name__)

# DataWeb pulls take a while, so keep recent ones in memory: changing only plot settings
# (years, top N, moving average...) redraws without asking DataWeb again.
CACHE_SECONDS = 60 * 60
_cache = {}  # (hts, measure, start, end) -> (fetched_at, df, descs)
_cache_lock = threading.Lock()


@dataclass
class RunParams:
    hts: list[int] = field(default_factory=lambda: list(products.DEFAULT_HTS))  # HTS-10 codes
    measure: str = "gcv"            # "gcv" customs value or "cif"
    start: str = "01/1989"          # first month requested from DataWeb, MM/YYYY
    end: str | None = None          # last month requested; None = latest published
    years: float | None = None      # plot only the last N years; None = everything
    top_n: int = 5                  # partners per product, ranked by weight in the latest month
    min_tons: float = 1.0           # months under this are left out of price per ton
    ma_months: int = 12             # moving-average window
    show_ma: bool = False           # draw the moving average
    outdir: Path = field(default_factory=lambda: config.OUTPUT_DIR)

    def validate(self):
        """Raise ValueError with a user-facing message if anything is out of range."""
        if not self.hts:
            raise ValueError("Pick at least one HTS code.")
        if any(len(str(h)) != 10 for h in self.hts):
            raise ValueError("HTS codes must be 10 digits, e.g. 7306305031.")
        if self.measure not in ("gcv", "cif"):
            raise ValueError("Measure must be 'gcv' or 'cif'.")
        if self.years is not None and self.years <= 0:
            raise ValueError("Years must be greater than 0.")
        if self.top_n < 1:
            raise ValueError("Top N must be at least 1.")
        if self.ma_months < 1:
            raise ValueError("Moving average must be at least 1 month.")
        for name in ("start", "end"):
            v = getattr(self, name)
            if v is not None:
                try:
                    pd.to_datetime(v, format="%m/%Y")
                except ValueError:
                    raise ValueError(f"{name.capitalize()} must look like MM/YYYY, e.g. 01/2015.") from None


@dataclass
class Chart:
    hts: int
    code: str       # 7306.30.5031
    category: str   # from products.py, or "Other"
    title: str
    path: Path


@dataclass
class RunResult:
    start: pd.Timestamp     # first plotted month
    end: pd.Timestamp       # latest month with data
    charts: list[Chart]
    data_path: Path         # CSV of the DataWeb data behind the charts (all months fetched)
    data_start: pd.Timestamp  # first month in that CSV


DATA_FILE = "ecoplots_data.csv"


def data_table(df, descs, measure) -> pd.DataFrame:
    """The DataWeb data as a readable table: every country and month with any imports,
    for the products in the run (not just the top partners shown in the charts)."""
    value_col = "CIF value (USD)" if measure == "cif" else "Customs value (USD)"
    t = df[(df["tons"] > 0) | (df["value"] > 0)].copy()
    t["price"] = (t["value"] / t["tons"]).where(t["tons"] > 0).round(2)
    t = t.assign(
        Category=t["HTS Number"].map(products.category_of),
        **{"HTS code": t["HTS Number"].map(products.hts_code),
           "Product": t["HTS Number"].map(lambda h: products.label(h) or descs.get(h, "")),
           "Description": t["HTS Number"].map(lambda h: descs.get(h, ""))},
    )
    t["_order"] = t["HTS Number"].map(products.sort_key)
    t = t.sort_values(["_order", "Year", "Month", "tons"], ascending=[True, True, True, False])
    return pd.DataFrame({
        "Category": t["Category"],
        "HTS code": t["HTS code"],
        "Product": t["Product"],
        "Description": t["Description"],
        "Country": t["Country"],
        "Year": t["Year"],
        "Month": t["Month"],
        "Metric tons": t["tons"].round(3),
        value_col: t["value"].round(0).astype("int64"),
        "Price per ton (USD)": t["price"],
    })


def fetch(params: RunParams, fresh=False):
    """DataWeb data for these params, from the in-memory cache when it's recent enough."""
    key = (tuple(sorted(params.hts)), params.measure, params.start, params.end)
    with _cache_lock:
        hit = _cache.get(key)
    if hit and not fresh and time.time() - hit[0] < CACHE_SECONDS:
        log.info("Using DataWeb data fetched %d min ago", (time.time() - hit[0]) // 60)
        return hit[1], hit[2]
    df, descs = load_api(hts=params.hts, measure=params.measure, start=params.start, end=params.end)
    with _cache_lock:
        _cache[key] = (time.time(), df, descs)
    return df, descs


def run(params: RunParams, fresh=False) -> RunResult:
    """Fetch from DataWeb, build every product's chart and save the PNGs to params.outdir.

    fresh=True skips the in-memory cache. Raises ValueError for bad parameters and
    DataWebError for API problems.
    """
    params.validate()
    df, descs = fetch(params, fresh)
    if df.empty:
        raise DataWebError("No rows to plot. Check the HTS codes and date range.")
    by_hts, full_idx = charts.build_products(df, descs, params.min_tons, params.ma_months,
                                               params.top_n)

    end = full_idx.max()
    start = full_idx.min()
    if params.years is not None:
        # e.g. 10 years ending Aug 2026 -> Sep 2016 through Aug 2026
        start = max(start, end - pd.DateOffset(months=round(params.years * 12) - 1))
    log.info("Plotting %s to %s", f"{start:%b %Y}", f"{end:%b %Y}")

    color = charts.assign_colors(by_hts)
    outdir = Path(params.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    data_path = outdir / DATA_FILE
    # utf-8-sig so Excel opens it with the right encoding when double-clicked
    data_table(df, descs, params.measure).to_csv(data_path, index=False, encoding="utf-8-sig")
    log.info("Saved %s", data_path)
    made = []
    for hts in sorted(by_hts, key=products.sort_key):
        p = by_hts[hts]
        code = products.hts_code(hts)
        category = products.category_of(hts)
        out = outdir / f"hts_{code}.png"
        charts.make_product_chart(hts, p, color, start, end, out, measure=params.measure,
                                  min_tons=params.min_tons, ma_months=params.ma_months,
                                  show_ma=params.show_ma, category=category)
        log.info("Saved %s", out)
        made.append(Chart(hts, code, category, charts.hts_title(hts, p["desc"]), out))
    return RunResult(start, end, made, data_path, full_idx.min())
