"""Desktop app: the Flask app in a background thread, shown in a native window.

    python -m ecoplots.desktop            # try the window from source
    python -m ecoplots.desktop --debug    # with the browser dev tools
    EcoPlots.exe                          # the packaged app runs this same main()
    EcoPlots.exe --browser                # use the default web browser instead of a window

The window is pywebview, which uses Microsoft Edge WebView2 on Windows (built into Windows 10
and 11). If the window can't open, the app falls back to the default browser.

The packaged exe has no console, so everything is logged to config.LOG_DIR/ecoplots.log.
"""
import argparse
import logging
import sys
import threading
import webbrowser
from logging.handlers import RotatingFileHandler

from werkzeug.serving import make_server

from . import __version__, config
from .web import create_app

TITLE = "EcoPlots"
MUTEX_NAME = "EcoPlotsAppMutex"  # must match AppMutex in packaging/EcoPlots.iss
log = logging.getLogger("ecoplots.desktop")
_mutex = None  # kept for the life of the process


# ---------------------------------------------------------------- logging

def _setup_logging():
    config.ensure_dirs()
    # A windowed exe has no console: sys.stdout / sys.stderr are None, and anything that
    # writes to them (warnings, Flask, tracebacks) would fail. Send them to a file instead.
    if sys.stdout is None or sys.stderr is None:
        console = open(config.LOG_DIR / "console.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or console
        sys.stderr = sys.stderr or console
    handler = RotatingFileHandler(config.LOG_DIR / "ecoplots.log", maxBytes=1_000_000,
                                  backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if not config.FROZEN:  # also show messages in the terminal when run from source
        root.addHandler(logging.StreamHandler())
    logging.getLogger("werkzeug").setLevel(logging.WARNING)  # skip one line per request


def _claim_mutex():
    """Named mutex the installer checks, so it can ask to close EcoPlots before upgrading."""
    global _mutex
    if sys.platform == "win32" and _mutex is None:
        import ctypes
        _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)


def _message(text, error=False):
    """A plain Windows message box (blocks until closed); a print elsewhere."""
    if sys.platform == "win32":
        import ctypes
        icon = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, icon)
    else:
        print(text)


# ---------------------------------------------------------------- server

class LocalServer:
    """Flask on 127.0.0.1 at a free port picked by Windows, in a daemon thread."""

    def __init__(self, app):
        self._srv = make_server("127.0.0.1", 0, app, threaded=True)
        self.url = f"http://127.0.0.1:{self._srv.server_port}/"
        self._thread = threading.Thread(target=self._srv.serve_forever, name="flask", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._srv.shutdown()


# ---------------------------------------------------------------- modes

def _run_window(server, debug=False):
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True  # chart "Download" links save to Downloads
    webview.create_window(TITLE, server.url, width=1440, height=920, min_size=(900, 600))
    webview.start(debug=debug)  # blocks until the window is closed


def _run_browser(server, reason=None):
    webbrowser.open(server.url)
    note = f"{reason}\n\n" if reason else ""
    if sys.platform == "win32":
        _message(f"{note}EcoPlots is open in your web browser at\n{server.url}\n\n"
                 "Keep this message open while you use it. Click OK to quit EcoPlots.")
    else:
        print(f"{note}EcoPlots is running at {server.url}  (Ctrl+C to quit)")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


def main(argv=None):
    ap = argparse.ArgumentParser(prog="EcoPlots", description="EcoPlots desktop app.")
    ap.add_argument("--browser", action="store_true", help="open in the default browser, not a window")
    ap.add_argument("--debug", action="store_true", help="enable the window's developer tools")
    args, _ = ap.parse_known_args(argv)  # ignore anything Windows adds

    _setup_logging()
    _claim_mutex()
    log.info("EcoPlots %s starting (frozen=%s, data=%s)", __version__, config.FROZEN, config.DATA_DIR)
    server = None
    try:
        server = LocalServer(create_app())
        server.start()
        log.info("Serving at %s", server.url)
        if args.browser:
            _run_browser(server)
        else:
            try:
                _run_window(server, debug=args.debug)
            except Exception as e:  # e.g. WebView2 missing: still usable in a browser
                log.exception("Window failed to open")
                _run_browser(server, reason=f"The EcoPlots window couldn't open ({e}).")
        return 0
    except Exception as e:
        log.exception("EcoPlots failed to start")
        _message(f"EcoPlots couldn't start:\n{e}\n\nDetails are in\n{config.LOG_DIR / 'ecoplots.log'}",
                 error=True)
        return 1
    finally:
        if server:
            server.stop()
        log.info("EcoPlots closed")


if __name__ == "__main__":
    sys.exit(main())
