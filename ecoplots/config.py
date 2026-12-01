"""Where things live, in development and in the packaged Windows app.

Two kinds of paths:
  RESOURCE_DIR  read-only files shipped with the app (Flask templates and static files).
                In a PyInstaller build these are unpacked to sys._MEIPASS.
  DATA_DIR      files the user owns and the app writes (.env with the API token, charts, logs).
                In development: the project folder. Packaged: %LOCALAPPDATA%\\EcoPlots,
                because Program Files is read-only and the exe folder may be too.

Every other module gets its paths from here, so nothing depends on the current directory.
"""
import os
import sys
from pathlib import Path

APP_NAME = "EcoPlots"
FROZEN = getattr(sys, "frozen", False)  # True inside a PyInstaller exe

PACKAGE_DIR = Path(__file__).resolve().parent          # .../ecoplots
PROJECT_DIR = PACKAGE_DIR.parent                       # project root (development only)

if FROZEN:
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "ecoplots"
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
else:
    RESOURCE_DIR = PACKAGE_DIR
    DATA_DIR = PROJECT_DIR

ENV_FILE = DATA_DIR / ".env"
OUTPUT_DIR = DATA_DIR / "output"
LOG_DIR = DATA_DIR / "logs"

# Flask (step 2)
TEMPLATE_DIR = RESOURCE_DIR / "web" / "templates"
STATIC_DIR = RESOURCE_DIR / "web" / "static"


def ensure_dirs():
    """Create the writable folders. Safe to call more than once."""
    for d in (DATA_DIR, OUTPUT_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)
