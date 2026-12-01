# PyInstaller build for the EcoPlots desktop app. Run packaging\build.bat (or:
#   python -m PyInstaller --noconfirm --clean packaging\EcoPlots.spec   from the project folder)
#
# Output: dist\EcoPlots\EcoPlots.exe plus an _internal folder. Ship or zip the whole
# dist\EcoPlots folder. (A one-folder build starts in a second or two; a single-file exe
# would have to unpack pandas and matplotlib on every launch.)
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent  # the project folder (this file lives in packaging/)
WEB = ROOT / "ecoplots" / "web"

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT)],
    # Flask templates and static files: config.RESOURCE_DIR looks for them under ecoplots/
    datas=[
        (str(WEB / "templates"), "ecoplots/web/templates"),
        (str(WEB / "static"), "ecoplots/web/static"),
    ],
    hiddenimports=collect_submodules("ecoplots"),
    # Not used by the app; leaving them out keeps the build smaller
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6", "IPython", "jupyter",
              "notebook", "pytest", "scipy"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="EcoPlots",
    icon=str(ROOT / "packaging" / "ecoplots.ico"),
    console=False,  # windowed app: no black console window
    upx=False,      # UPX-packed exes are a common antivirus false positive
)

coll = COLLECT(exe, a.binaries, a.datas, name="EcoPlots", upx=False)
