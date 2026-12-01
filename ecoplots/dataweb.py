"""USITC DataWeb API loader.

load_api(...) returns (df, descs):
  df    - one row per Country / Year / Month / HTS Number with "tons", "value" and "date"
  descs - HTS Number -> product description

Token: api_key in config.ENV_FILE (the project's .env in development).
Problems raise DataWebError rather than exiting, so the CLI and the Flask app can each
report them their own way.
API guide: https://www.usitc.gov/applications/dataweb/api/dataweb_query_api.html
Requires: pandas, requests, python-dotenv
"""
import copy
import json
import logging
import os
from datetime import date

import pandas as pd
import requests
from dotenv import dotenv_values, set_key

from . import config, products

log = logging.getLogger(__name__)
KEYS = ["Country", "Year", "Month", "HTS Number"]

# ECOPLOTS_DATAWEB_URL points the app at a test server instead of the real API
BASE_URL = os.environ.get("ECOPLOTS_DATAWEB_URL", "https://datawebws.usitc.gov/dataweb").rstrip("/")
RUN_REPORT = BASE_URL + "/api/v2/report2/runReport"
MAX_RECORDS = 20000  # DataWeb row cap per report

# DataWeb measure codes for the value side of price per ton
VALUE_CODES = {"cif": "CONS_COST_INS_FREIGHT", "gcv": "CONS_CUSTOMS_VALUE"}
QTY_CODE = "CONS_FIR_UNIT_QUANT"



class DataWebError(RuntimeError):
    """Anything that stops us getting usable data from DataWeb; the message is user-facing."""


# ---------------------------------------------------------------- shared

def _tidy(qty, val, hts=None):
    """qty / val: long DataWeb rows from _table() -> (df, descs), summed across rate-provision codes."""
    qty, val = qty.dropna(subset=["Country"]).copy(), val.dropna(subset=["Country"]).copy()
    for d in (qty, val):
        # the API sends these as strings, with thousands separators on the amounts
        for k in ("Year", "Month", "HTS Number"):
            d[k] = pd.to_numeric(d[k]).astype("int64")
        d["amount"] = pd.to_numeric(d["amount"].astype(str).str.replace(",", ""), errors="coerce")

    units = qty["Quantity Description"].str.strip().str.lower().unique()
    assert set(units) <= {"kilograms"}, f"non-kg units present: {units}"
    qty["tons"] = qty["amount"] / 1000  # kg -> metric tons
    val["value"] = val["amount"]        # US dollars

    df = pd.concat([qty.groupby(KEYS)["tons"].sum(), val.groupby(KEYS)["value"].sum()],
                   axis=1).fillna(0).reset_index()
    if hts:
        df = df[df["HTS Number"].isin(hts)]
    df["date"] = pd.to_datetime(dict(year=df.Year, month=df.Month, day=1))
    descs = qty.groupby("HTS Number")["Description"].first()
    return df, descs


# ---------------------------------------------------------------- API

TOKEN_NAMES = ("api_key", "API_KEY", "DATAWEB_TOKEN")
TOKEN_SAVED_KEY = "api_key_saved"   # date the app saved the token, for expiry reminders
TOKEN_MONTHS = 6                    # DataWeb tokens last 6 months and don't renew
TOKEN_WARN_DAYS = 21                # say "expires soon" this long before
SIGN_UP_URL = "https://dataweb.usitc.gov/sign-in"
LOGIN_HELP_URL = "https://www.usitc.gov/dataweb_login_process"


def _find_token():
    """Token from config.ENV_FILE, else from an environment variable; None if neither.

    Read the file directly on every call (not load_dotenv) so a token saved from the app
    takes effect straight away.
    """
    vals = dotenv_values(config.ENV_FILE) if config.ENV_FILE.exists() else {}
    for name in TOKEN_NAMES:
        v = vals.get(name) or os.getenv(name)
        if v and v.strip():
            return v.strip().strip('"').strip("'")
    return None


def has_token():
    return _find_token() is not None


def save_token(token):
    """Write api_key=<token> (and today's date) to config.ENV_FILE, keeping other lines."""
    token = (token or "").strip().strip('"').strip("'")
    if not token:
        raise ValueError("The token is empty.")
    if any(c.isspace() for c in token):
        raise ValueError("That doesn't look like a token (it contains spaces). "
                         "Use DataWeb's Copy Token button and paste again.")
    config.ensure_dirs()
    config.ENV_FILE.touch(exist_ok=True)
    set_key(str(config.ENV_FILE), "api_key", token)
    set_key(str(config.ENV_FILE), TOKEN_SAVED_KEY, date.today().isoformat())


def token_status():
    """For the app's token button: state is missing | ok | expiring | expired | unknown.

    "unknown" means a token is set but the app didn't save it (e.g. typed into .env by
    hand), so its age isn't known.
    """
    if not has_token():
        return {"state": "missing", "saved": None, "expires": None}
    vals = dotenv_values(config.ENV_FILE) if config.ENV_FILE.exists() else {}
    try:
        saved = date.fromisoformat((vals.get(TOKEN_SAVED_KEY) or "").strip())
    except ValueError:
        return {"state": "unknown", "saved": None, "expires": None}
    expires = (pd.Timestamp(saved) + pd.DateOffset(months=TOKEN_MONTHS)).date()
    days_left = (expires - date.today()).days
    state = "expired" if days_left < 0 else "expiring" if days_left <= TOKEN_WARN_DAYS else "ok"
    fmt = lambda d: f"{d:%b} {d.day}, {d.year}"  # "Dec 1, 2026" (%-d isn't available on Windows)
    return {"state": state, "saved": fmt(saved), "expires": fmt(expires)}


def _token():
    t = _find_token()
    if t is None:
        raise DataWebError(f"No DataWeb token found. Add it in the app, or put api_key=<token> in "
                           f"{config.ENV_FILE} (tokens come from the API tab in DataWeb and "
                           "expire after 6 months).")
    return t


def _this_month():
    return f"{date.today():%m/%Y}"


def build_query(hts, measure="gcv", start="01/1989", end=None):
    """Request body for runReport: monthly, broken out by country and HTS-10 code.

    end defaults to the current month. DataWeb accepts months it hasn't published yet and
    returns zeros for them; load_api() trims those off.
    """
    q = copy.deepcopy(QUERY)
    codes = [str(h) for h in hts]
    com = q["searchOptions"]["commodities"]
    com["commodities"] = codes
    com["commoditiesManual"] = ",".join(codes)
    com["commoditiesExpanded"] = [{"name": (products.description(c) or c).upper(), "value": c}
                                  for c in codes]
    cs = q["searchOptions"]["componentSettings"]
    cs["dataToReport"] = [QTY_CODE, VALUE_CODES[measure]]  # table order follows this list
    cs["startDate"] = start
    cs["endDate"] = end or _this_month()
    return q


def _labels(groups, acc=None):
    """Column headers from DataWeb's nested column_groups."""
    acc = [] if acc is None else acc
    for g in groups:
        if isinstance(g, list):
            _labels(g, acc)
        elif isinstance(g, dict) and "columns" in g:
            _labels(g["columns"], acc)
        elif isinstance(g, dict) and "label" in g:
            acc.append(g["label"])
    return acc


MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def _table(resp, i):
    """dto.tables[i] -> long DataFrame (one row per country/year/month/HTS) with an "amount" column.

    DataWeb's monthly report is wide: one row per country/year/HTS and a column per month.
    Blank cells are months outside the requested range and are dropped.
    """
    t = resp["dto"]["tables"][i]
    cols = [str(c).strip() for c in _labels(t["column_groups"])]
    rows = [[e.get("value") for e in r["rowEntries"]]
            for g in t["row_groups"] for r in g.get("rowsNew", [])]
    wide = pd.DataFrame(rows, columns=cols)
    ids = ["Country", "Year", "HTS Number", "Description", "Quantity Description"]
    months = [m for m in MONTHS if m in wide.columns]
    missing = [k for k in ids if k not in wide.columns]
    if missing or not months:
        raise ValueError(f"Unexpected DataWeb columns {cols}; missing {missing or 'month columns'}")
    if len(wide) >= MAX_RECORDS:
        log.warning(f"Table {i} hit DataWeb's {MAX_RECORDS:,}-row cap; data may be cut off. "
              "Query fewer HTS codes or a shorter date range.")
    df = wide.melt(id_vars=ids, value_vars=months, var_name="Month", value_name="amount")
    df = df[df["amount"].notna() & (df["amount"].astype(str).str.strip() != "")]
    df["Month"] = df["Month"].map({m: n for n, m in enumerate(MONTHS, 1)})
    return df


def _trim_unpublished(qty, val):
    """Drop trailing months that are zero for every country and product (not released yet)."""
    q = qty.assign(amount=pd.to_numeric(qty["amount"].astype(str).str.replace(",", ""), errors="coerce"))
    when = pd.to_datetime(dict(year=pd.to_numeric(q.Year), month=q.Month, day=1))
    totals = q.groupby(when)["amount"].sum()
    latest = totals[totals > 0].index.max()
    if pd.isna(latest):
        raise DataWebError("DataWeb returned no imports at all for this query.")
    log.info("Latest month with data: %s", f"{latest:%b %Y}")
    keep = lambda d: d[pd.to_datetime(dict(year=pd.to_numeric(d.Year), month=d.Month, day=1)) <= latest]
    return keep(qty), keep(val)


def load_api(hts=None, measure="gcv", start="01/1989", end=None, timeout=300):
    """Fetch monthly quantity and value by country from the DataWeb API."""
    body = build_query(hts or products.DEFAULT_HTS, measure, start, end)
    headers = {"Content-Type": "application/json; charset=utf-8",
               "Authorization": "Bearer " + _token()}
    cs = body["searchOptions"]["componentSettings"]
    log.info("Requesting DataWeb %s–%s for %d HTS codes...", cs["startDate"], cs["endDate"],
             len(body["searchOptions"]["commodities"]["commodities"]))
    try:
        r = requests.post(RUN_REPORT, headers=headers, json=body, timeout=timeout)
    except requests.RequestException as e:
        raise DataWebError(f"Couldn't reach DataWeb: {e}") from e
    if r.status_code == 503:
        raise DataWebError("DataWeb returned 503: the API token is missing, expired or wrong. "
                           "Get a new one from DataWeb's API tab (tokens last 6 months).")
    if r.status_code == 404:
        raise DataWebError("DataWeb returned 404: the request body doesn't match the API schema.")
    if not r.ok:
        raise DataWebError(f"DataWeb returned HTTP {r.status_code}: {r.text[:300]}")
    resp = r.json()
    try:
        qty, val = _table(resp, 0), _table(resp, 1)
        qty, val = _trim_unpublished(qty, val)
    except (KeyError, IndexError, TypeError, ValueError) as e:
        config.ensure_dirs()
        dump = config.LOG_DIR / "dataweb_response.json"
        dump.write_text(json.dumps(resp, indent=2))
        raise DataWebError(f"Couldn't parse the DataWeb response ({e}). Raw response saved to {dump}")
    return _tidy(qty, val, hts)


# ---------------------------------------------------------------- request template
# Copied from DataWeb (DevTools). build_query() fills in codes, measures and dates.
QUERY = {
    "savedQueryType": "",
    "isOwner": True,
    "unitConversion": "0",
    "manualConversions": [],
    "reportOptions": {
        "tradeType": "Import",
        "classificationSystem": "HTS"
    },
    "searchOptions": {
        "MiscGroup": {
            "districts": {
                "aggregation": "Aggregate District",
                "districtGroups": {},
                "districts": [],
                "districtsExpanded": [{"name": "All Districts", "value": "all"}],
                "districtsSelectType": "all"
            },
            "importPrograms": {
                "aggregation": None,
                "importPrograms": [],
                "programsSelectType": "all"
            },
            "extImportPrograms": {
                "aggregation": "Aggregate CSC",
                "extImportPrograms": [],
                "extImportProgramsExpanded": [],
                "programsSelectType": "all"
            },
            "provisionCodes": {
                "aggregation": "Aggregate RPCODE",
                "provisionCodesSelectType": "all",
                "rateProvisionCodes": [],
                "rateProvisionCodesExpanded": [],
                "rateProvisionGroups": {"systemGroups": []}
            }
        },
        "commodities": {
            "aggregation": "Break Out Commodities",
            "codeDisplayFormat": "YES",
            "commodities": [],
            "commoditiesExpanded": [],  # filled by build_query() from products.py
            "commoditiesManual": "",
            "commodityGroups": {"systemGroups": [], "userGroups": []},
            "commoditySelectType": "list",
            "granularity": "10",
            "groupGranularity": None,
            "searchGranularity": None,
            "showHTSValidDetails": ""
        },
        "componentSettings": {
            "dataToReport": [QTY_CODE, VALUE_CODES["cif"]],
            "scale": "1",
            "timeframeSelectType": "specificDateRange",
            "years": [],
            "startDate": "01/1989",
            "endDate": "09/2026",
            "startMonth": None,
            "endMonth": None,
            "yearsTimeline": "Monthly"
        },
        "countries": {
            "aggregation": "Break Out Countries",
            "countries": [],
            "countriesExpanded": [{"name": "All Countries", "value": "all"}],
            "countriesSelectType": "all",
            "countryGroups": {"systemGroups": [], "userGroups": []}
        }
    },
    "sortingAndDataFormat": {
        "DataSort": {
            "columnOrder": ["COUNTRY", "HTS10 & DESCRIPTION"],
            "fullColumnOrder": [
                {"checked": False, "disabled": False, "hasChildren": False,
                 "name": "Countries", "value": "COUNTRY", "classificationSystem": "",
                 "groupUUID": "", "items": [], "tradeType": ""},
                {"checked": False, "disabled": False, "hasChildren": False,
                 "name": "HTS10 & DESCRIPTION", "value": "HTS10 & DESCRIPTION",
                 "classificationSystem": "", "groupUUID": "", "items": [], "tradeType": ""}
            ],
            "sortOrder": [
                {"sortData": "Countries", "orderBy": "asc", "year": ""},
                {"sortData": "HTS10 & DESCRIPTION", "orderBy": "asc", "year": ""}
            ]
        },
        "reportCustomizations": {
            "exportCombineTables": False,
            "totalRecords": str(MAX_RECORDS),
            "exportRawData": True
        }
    },
    "deletedCountryUserGroups": [],
    "deletedCommodityUserGroups": [],
    "deletedDistrictUserGroups": []
}
