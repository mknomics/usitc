# EcoPlots

Charts of US imports by HTS product from the USITC DataWeb API. For each product, one chart
with two panels: **weight** (metric tons per month) and **price per ton** (customs value ÷ tons),
for the top trading partners by weight.

Three ways to use it, all running the same code:

| | Command | For |
|---|---|---|
| Desktop app | `EcoPlots.exe` (installed) or `python -m ecoplots.desktop` | everyday use, sharing with others |
| Web app | `python -m ecoplots.web` | development, opens in your browser |
| Command line | `python -m ecoplots` | quick runs and scripting |

Contents: [Setup](#setup) · [Running](#running) · [Changing the app](#changing-the-app) ·
[Adding products](#adding-products) · [Building](#building-the-windows-app) ·
[Releasing an update](#releasing-an-update) · [For users](#for-users-installing-and-updating) ·
[Where files live](#where-files-live) · [Troubleshooting](#troubleshooting) · [Layout](#project-layout)

---

## Setup

One time, on a development machine (Windows, Python 3.10+). Run from the `tube` folder.

```
..\venv\Scripts\activate                     # the project venv (EcoPlots\venv)
pip install -r requirements.txt              # app: pandas, matplotlib, requests, python-dotenv, flask
pip install -r packaging\requirements-build.txt   # desktop window + builds: pywebview, pyinstaller
```

For building the installer, also install [Inno Setup](https://jrsoftware.org/isdl.php)
(version 6 or 7). You only need it installed; you never have to open it.

### DataWeb API token

The app needs a free DataWeb API token. The app explains this itself: with no token, it opens
the token panel with a sign-up link and step-by-step instructions (**How do I get a DataWeb
API token?**). In short:

1. Create a free account at [dataweb.usitc.gov](https://dataweb.usitc.gov/sign-in) (sign-in
   uses Login.gov with two-step verification;
   [help](https://www.usitc.gov/dataweb_login_process)).
2. Sign in, click the **API** tab (top right, next to Sign Out).
3. **Generate Token**, then **Copy Token**.
4. Paste it into EcoPlots (top-right button) and **Save**. Or by hand: `api_key=<token>` in `.env`.

Tokens **expire after 6 months** and don't renew. When saved from the app, the save date is
stored too (`api_key_saved` in `.env`), and the top-right button turns to **API token expires
soon** 3 weeks before, then **API token may have expired**. A token typed into `.env` by hand
works but gets no reminder. A 503 error from DataWeb also offers the instructions.

The installed app keeps its own `.env` (see [Where files live](#where-files-live)), so it
asks once on each computer.

---

## Running

All commands are run from the `tube` folder with the venv active.

### Web app (development)

```
python -m ecoplots.web                    # opens http://127.0.0.1:5000
python -m ecoplots.web --debug            # restarts itself when you save a .py file
python -m ecoplots.web --port 5050 --no-browser
```

### Desktop window from source

```
python -m ecoplots.desktop                # the same window the .exe shows
python -m ecoplots.desktop --debug        # also opens the developer tools
python -m ecoplots.desktop --browser      # use your web browser instead of a window
```

### Command line

```
python -m ecoplots --help
python -m ecoplots                                   # every product, full history
python -m ecoplots -y 5 --show-moving-average        # last 5 years, with moving averages
python -m ecoplots --category chainlink wire         # categories: tube, chainlink, wire
python -m ecoplots -hts 7306305031 7314410030        # specific HTS-10 codes
python -m ecoplots -measure cif --end 06/2026 -n 3   # CIF value, stop at Jun 2026, top 3
```

| Option | Meaning | Default |
|---|---|---|
| `-y, --years N` | plot only the last N years | all data |
| `--start / --end MM/YYYY` | months requested from DataWeb | 01/1989 / latest published |
| `-c, --category` | `tube`, `chainlink`, `wire` (one or more) | all |
| `-hts CODE …` | HTS-10 codes (added to `--category` if both given) | all products |
| `-n, --top-n N` | trading partners per chart | 5 |
| `-measure gcv\|cif` | customs value or CIF value for price | gcv |
| `--min-tons T` | months under T tons are left out of price per ton | 1 |
| `-ma N` / `-show_ma` | moving-average window / draw it | 12 / off |
| `--outdir PATH` | where PNGs go | `output\` |

The web form has the same settings. Charts are saved to `output\` either way, along with
`ecoplots_data.csv`: the DataWeb data behind them (every country and month for the selected
products, full history, with tons, value and price per ton). In the app, **Download data (CSV)**
appears after each run; the file opens directly in Excel.

**How data is fetched:** the app asks DataWeb for everything through the current month and drops
trailing months that aren't published yet, so the newest month is picked up automatically.
DataWeb pulls are kept in memory for 1 hour: changing only chart settings (years, top N, moving
average…) redraws instantly. Tick **Fetch fresh data** to skip that.

---

## Changing the app

There are three copies of the app, and each picks up changes differently:

| What you run | Runs | To see your changes |
|---|---|---|
| `python -m ecoplots.web` / `.desktop` | the source in `ecoplots\` | restart it (or `--debug`) |
| `dist\EcoPlots\EcoPlots.exe` | a snapshot from the last build | run `packaging\build.bat` |
| Installed EcoPlots (Start menu) | a copy in `%LOCALAPPDATA%\Programs\EcoPlots` | build, then run the new setup file |

**Day-to-day loop:** edit → test with `python -m ecoplots.web --debug` (or `ecoplots.desktop`)
→ repeat. No building needed. HTML/CSS/JS changes show on page refresh; Python changes need a
restart (automatic with `--debug`). Build only when releasing.

Where to change what:

| To change | Edit |
|---|---|
| Products, categories, plain-English names | `ecoplots/products.py` |
| The form, layout, wording | `ecoplots/web/templates/index.html`, `static/app.css`, `static/app.js` |
| What the page sends / receives | `ecoplots/web/routes.py` |
| Chart look (titles, colors, axes) | `ecoplots/charts.py` |
| Settings and their defaults | `RunParams` in `ecoplots/pipeline.py` (CLI flags in `cli.py`) |
| The DataWeb request | `QUERY` / `build_query()` in `ecoplots/dataweb.py` |
| File locations | `ecoplots/config.py` only: nothing else should build paths |

---

## Adding products

Everything (web form, CLI `--category`, chart titles, chart order) comes from `CATEGORIES` in
`ecoplots/products.py`.

**Add a product to a category:** add the code and its full DataWeb description to `products`,
and optionally a plain-English name to `labels`:

```python
Category("chainlink", "Chain link", {
    7314410030: "Chain link fencing, woven, of iron or steel wire, plated or coated with zinc",
    7314420030: "Chain link fencing, woven, of iron or steel wire, coated with plastics",
    7314490000: "...full description...",               # new
}, labels={
    7314410030: "Galvanized",
    7314420030: "Plastic coated",
    7314490000: "Other",                                # new (optional)
}),
```

The plain-English name is what the product list shows; hovering shows the full description.
Without one, the full description is shown (cut to one line).

**Add a category:** add another `Category("slug", "Display name", {...}, labels={...})` to the
list. The slug is what you type after `--category`.

Rules:
- Codes are **HTS-10** numbers (no dots).
- The product must be reported in **kilograms** in DataWeb (the tons and price math assume it;
  the app stops with "non-kg units present" otherwise). Check the "Unit of Quantity" in the HTS.

Codes typed into **Other HTS-10 codes** in the app work without editing anything; they appear
under an "Other" heading.

---

## Building the Windows app

Double-click **`packaging\build.bat`** (or run it from a terminal). Don't build from the Inno
Setup program: the script passes it the version number.

```
packaging\build.bat              # exe + installer (a couple of minutes)
packaging\build.bat installer    # installer only, from the existing exe (seconds)
```

It uses `..\venv` automatically, installs requirements, then makes:

1. `dist\EcoPlots\EcoPlots.exe` (PyInstaller, from `packaging\EcoPlots.spec`)
2. `dist\installer\EcoPlots-Setup-<version>.exe` (Inno Setup, from `packaging\EcoPlots.iss`), if
   Inno Setup is installed; otherwise it says so and stops after step 1.

The version comes from `__version__` in `ecoplots/__init__.py`.

---

## Releasing an update

1. **Bump the version** in `ecoplots/__init__.py`, e.g. `0.2.1` → `0.2.2`. Use numbers only
   (`major.minor.patch`). It names the setup file and shows in the app footer and in
   Add/Remove Programs.
2. **Test from source:** `python -m ecoplots.desktop`, make a few charts.
3. **Build:** `packaging\build.bat`.
4. **Test the upgrade on your machine:** open your installed EcoPlots, then run the new
   `dist\installer\EcoPlots-Setup-<version>.exe`. It should ask you to close EcoPlots, install,
   and offer to launch the new version. Check the footer shows the new version and your token and charts are
   still there.
5. **Share** the setup file (shared drive, OneDrive, Teams, email). Users just run it.

Never change `AppId` in `packaging/EcoPlots.iss`: that's how Windows knows a new setup is an
upgrade of the same program and not a second copy.

---

## For users: installing and updating

- **Install:** run `EcoPlots-Setup-<version>.exe`. No admin rights needed. It adds EcoPlots to
  the Start menu (and the desktop, if ticked).
- **First run:** EcoPlots shows how to get a free DataWeb API token (sign-up link and steps).
  Paste it in and click **Save**. Every 6 months it reminds you to get a new one.
- **Update:** run the newer setup file. It replaces the old version in place (if EcoPlots is
  open, it asks you to close it first). Your token and charts are kept.
- **Uninstall:** Windows Settings → Apps → EcoPlots. Your token and charts in
  `%LOCALAPPDATA%\EcoPlots` are left in place; delete that folder to remove them too.
- **"Windows protected your PC":** the app isn't code-signed, so SmartScreen may warn on a new
  version. Click **More info → Run anyway**.

---

## Where files live

| | From source (development) | Installed app |
|---|---|---|
| Program | this folder | `%LOCALAPPDATA%\Programs\EcoPlots` |
| API token (`.env`) | `.env` here | `%LOCALAPPDATA%\EcoPlots\.env` |
| Charts | `output\` | `%LOCALAPPDATA%\EcoPlots\output` |
| Logs | `logs\` | `%LOCALAPPDATA%\EcoPlots\logs` |

`ecoplots/config.py` decides this. The **Open charts folder** button opens the right one.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| "DataWeb returned 503" | Token missing, wrong or expired (6 months). Click **How to get a token** in the error and paste a new one. |
| "Couldn't parse the DataWeb response" | DataWeb changed its format. The raw reply is saved to `logs\dataweb_response.json`: look at it, adjust `_table()` in `dataweb.py`. |
| "non-kg units present" | A product isn't reported in kilograms; remove it from `products.py`. |
| Chart lists partners with nothing plotted | Fewer partners shipped that product in the latest month than "Top partners"; ranking uses the latest month only. |
| Installed app won't start | Read `%LOCALAPPDATA%\EcoPlots\logs\ecoplots.log` (and `console.log`). |
| App opens in the browser instead of a window | Microsoft Edge WebView2 is missing or broken; install the WebView2 Runtime from Microsoft. `--browser` forces this mode. |
| `build.bat` makes the exe but no installer | Inno Setup isn't installed (or not in a standard folder). Install it, then `packaging\build.bat installer`. |
| Edits don't show in the running app | Restart it, or use `--debug`. The installed app only changes when you install a new build. |

For testing without DataWeb, `ECOPLOTS_DATAWEB_URL` points the app at another server
(e.g. a local stub that returns a saved `dataweb_response.json`).

---

## Project layout

```
tube/
├── ecoplots/               the Python package
│   ├── __init__.py         __version__ (bump for each release)
│   ├── products.py         categories, HTS codes, plain-English names
│   ├── config.py           every path, for development and the installed app
│   ├── dataweb.py          DataWeb API request, parsing, token storage
│   ├── pipeline.py         RunParams -> run() -> charts (shared by CLI and web)
│   ├── charts.py           the two-panel chart
│   ├── cli.py              command line (python -m ecoplots)
│   ├── desktop.py          desktop window around the web app (python -m ecoplots.desktop)
│   └── web/                Flask app (python -m ecoplots.web)
│       ├── __init__.py     create_app()
│       ├── routes.py       page + JSON API
│       ├── jobs.py         runs charts in the background so the page stays responsive
│       ├── templates/      index.html
│       └── static/         app.css, app.js
├── packaging/
│   ├── build.bat           builds the exe and installer
│   ├── EcoPlots.spec       PyInstaller recipe (exe)
│   ├── EcoPlots.iss        Inno Setup script (installer); holds the AppId
│   ├── entry.py            exe entry point
│   ├── ecoplots.ico        app icon
│   └── requirements-build.txt
├── output/                 charts (development)          ┐
├── logs/                   logs, DataWeb debug dumps     │ not committed
├── build/, dist/           build output                  │ (.gitignore)
├── .env                    api_key=<token>               │
├── archive/                old scripts, Excel export     ┘
└── requirements.txt
```
