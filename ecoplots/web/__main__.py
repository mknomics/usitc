"""Development server: `python -m ecoplots.web` (opens your browser).

Step 4 replaces this with a desktop window that hosts the same create_app().
"""
import argparse
import logging
import threading
import webbrowser

from . import create_app


def main():
    ap = argparse.ArgumentParser(prog="python -m ecoplots.web", description="Run the EcoPlots web app.")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    ap.add_argument("--debug", action="store_true", help="auto-reload on code changes")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    url = f"http://127.0.0.1:{args.port}/"
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    print(f"EcoPlots running at {url}  (Ctrl+C to stop)")
    # 127.0.0.1 only: the app is for this computer, not the network
    create_app().run(host="127.0.0.1", port=args.port, debug=args.debug, use_reloader=args.debug)


if __name__ == "__main__":
    main()
