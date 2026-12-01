"""USITC DataWeb API loader for imports.py.

load_api(...) returns (df, descs):
  df    - one row per Country / Year / Month / HTS Number with "tons", "value" and "date"
  descs - HTS Number -> product description

Token: api_key in the .env file next to this script.
API guide: https://www.usitc.gov/applications/dataweb/api/dataweb_query_api.html
Requires: pandas, requests, python-dotenv
"""
import copy
import json
import os
from datetime import date
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
KEYS = ["Country", "Year", "Month", "HTS Number"]

BASE_URL = "https://datawebws.usitc.gov/dataweb"
RUN_REPORT = BASE_URL + "/api/v2/report2/runReport"
MAX_RECORDS = 20000  # DataWeb row cap per report

# DataWeb measure codes for the value side of price per ton
VALUE_CODES = {"cif": "CONS_COST_INS_FREIGHT", "gcv": "CONS_CUSTOMS_VALUE"}
QTY_CODE = "CONS_FIR_UNIT_QUANT"

# Default products: the chain link fencing tube codes
DEFAULT_HTS = [7306301090, 7306305031, 7306305032, 7306305033, 7306305056, 7306305057]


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

def _token():
    load_dotenv(HERE / ".env")
    for name in ("api_key", "API_KEY", "DATAWEB_TOKEN"):
        if os.getenv(name):
            return os.getenv(name).strip().strip('"').strip("'")
    raise SystemExit(f"No DataWeb token found. Put api_key=<token> in {HERE / '.env'} "
                     "(tokens come from the API tab in DataWeb and expire after 6 months).")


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
    com["commoditiesExpanded"] = [c for c in com["commoditiesExpanded"] if c["value"] in codes] \
        or [{"name": c, "value": c} for c in codes]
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
        print(f"Warning: table {i} hit DataWeb's {MAX_RECORDS:,}-row cap; data may be cut off. "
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
        raise SystemExit("DataWeb returned no imports at all for this query.")
    print(f"Latest month with data: {latest:%b %Y}")
    keep = lambda d: d[pd.to_datetime(dict(year=pd.to_numeric(d.Year), month=d.Month, day=1)) <= latest]
    return keep(qty), keep(val)


def load_api(hts=None, measure="gcv", start="01/1989", end=None, timeout=300, debug_dir=HERE):
    """Fetch monthly quantity and value by country from the DataWeb API."""
    body = build_query(hts or DEFAULT_HTS, measure, start, end)
    headers = {"Content-Type": "application/json; charset=utf-8",
               "Authorization": "Bearer " + _token()}
    print(f"Requesting DataWeb {body['searchOptions']['componentSettings']['startDate']}"
          f"–{body['searchOptions']['componentSettings']['endDate']} "
          f"for {len(body['searchOptions']['commodities']['commodities'])} HTS codes...")
    r = requests.post(RUN_REPORT, headers=headers, json=body, timeout=timeout)
    if r.status_code == 503:
        raise SystemExit("DataWeb returned 503: the token in .env is missing, expired or wrong.")
    if r.status_code == 404:
        raise SystemExit("DataWeb returned 404: the request body doesn't match the API schema.")
    r.raise_for_status()
    resp = r.json()
    try:
        qty, val = _table(resp, 0), _table(resp, 1)
        qty, val = _trim_unpublished(qty, val)
    except (KeyError, IndexError, TypeError, ValueError) as e:
        dump = Path(debug_dir) / "dataweb_response.json"
        dump.write_text(json.dumps(resp, indent=2))
        raise SystemExit(f"Couldn't parse the DataWeb response ({e}). Raw response saved to {dump}")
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
            "commoditiesExpanded": [
                {"name": "OTHER TUBES, PIPES AND HOLLOW PROFILES, NESOI, OF CIRCULAR CROSS SECTION, WELDED,OF IRON OR NONALLOY STEEL WITH WALL THICKNESS LESS THAN 1.65 MM,NESOI",
                 "value": "7306301090"},
                {"name": "OTHER TUBES, PIPES ETC NESOI, WELDED, CIRC CRS SEC, IRON OR NONALLOY STEEL, GALVANIZED, OUTSIDE DIAMETER NOT EXCEEDING 50.8MM, W/O COUPLING OR LINING",
                 "value": "7306305031"},
                {"name": "OTHER TUBES, PIPES ETC NESOI, WELDED, CIRC CRS SEC, IRON OR NONALLOY STEEL, GALVANIZED, OUTSIDE DIAMETER NOV 114.3MM, WITHOUT COUPLING OR LINING",
                 "value": "7306305032"},
                {"name": "OTHR TUBES/PIPES/ETC NESOI, WELDED, CIRC CRS SEC, IRON/NA STEEL, GLVNIZD, W OUTSIDE DIAMETER EXCEEDING 50.8MM NOT EX 114.3MM,W/OUT COUPLING OR LINING",
                 "value": "7306305033"},
                {"name": "OTHER TUBES, PIPES ETC, WELDED, CIRC CS, IRON OR NONALY STEEL, NT GALVANZD, OUTSD DIAM NOT OVER 50.8MM, NESOI",
                 "value": "7306305056"},
                {"name": "OTHER TUBES, PIPES ETC, WELDED, CIRC CS, IRON OR NONALY STEEL, NT GALVANZD, OUTSD DIAM OVER 50.8MM NOT OVER 114.3MM",
                 "value": "7306305057"}
            ],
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
