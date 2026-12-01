"""PyInstaller entry point for EcoPlots.exe (a plain script, so the package imports normally)."""
import sys

from ecoplots.desktop import main

sys.exit(main())
