"""Flask app. create_app() is the one way to build it: the dev server, and later the desktop
window, both call it, so templates, static files and output folders come from config.py
whether running from source or from the packaged exe.
"""
import logging

from flask import Flask

from .. import __version__, config
from .jobs import JobRunner


def create_app():
    config.ensure_dirs()
    logging.getLogger("ecoplots").setLevel(logging.INFO)

    app = Flask(__name__,
                template_folder=str(config.TEMPLATE_DIR),
                static_folder=str(config.STATIC_DIR))
    app.config.update(JSON_SORT_KEYS=False, SEND_FILE_MAX_AGE_DEFAULT=0)
    app.extensions["jobs"] = JobRunner()

    @app.context_processor
    def globals_for_templates():
        return {"version": __version__}

    from .routes import bp
    app.register_blueprint(bp)
    return app
