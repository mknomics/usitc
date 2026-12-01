"""Pages and the small JSON API the page uses.

    GET  /                      the form
    POST /api/run               start a chart run          -> {job_id}
    GET  /api/jobs/<id>         progress / result
    GET  /charts/<file>         a chart PNG from config.OUTPUT_DIR
    GET  /api/jobs/<id>/data    the run's DataWeb data as CSV (download)
    GET  /api/token             token status: {state, saved, expires}
    POST /api/token             save the DataWeb token to config.ENV_FILE
    POST /api/open-folder       open the charts folder in Explorer (Windows)
"""
import os
import re
import sys

from flask import (Blueprint, abort, current_app, jsonify, render_template, request, send_file,
                   send_from_directory)

from .. import config, dataweb, products
from ..pipeline import RunParams

bp = Blueprint("main", __name__)


def _jobs():
    return current_app.extensions["jobs"]


# ---------------------------------------------------------------- form <-> RunParams

def _month_in(v):
    """<input type=month> sends 2015-01; DataWeb wants 01/2015. Blank -> None."""
    v = (v or "").strip()
    if not v:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{2})", v)
    if not m:
        raise ValueError(f"Month must look like 2015-01, got {v!r}.")
    return f"{m[2]}/{m[1]}"


def _month_out(v):
    """01/2015 -> 2015-01 for the form."""
    return f"{v[3:]}-{v[:2]}" if v else ""


def _num(data, key, cast, default=None):
    v = data.get(key)
    if v is None or str(v).strip() == "":
        return default
    try:
        return cast(v)
    except (TypeError, ValueError):
        raise ValueError(f"{key.replace('_', ' ').capitalize()} must be a number.") from None


def params_from_form(data) -> RunParams:
    codes = list(data.get("hts") or [])
    codes += re.split(r"[\s,;]+", data.get("hts_extra") or "")
    hts = []
    for c in codes:
        c = str(c).replace(".", "").strip()
        if not c:
            continue
        if not c.isdigit():
            raise ValueError(f"{c!r} isn't an HTS code; use 10 digits like 7306305031.")
        if int(c) not in hts:
            hts.append(int(c))
    d = RunParams()
    start = _month_in(data.get("start"))
    return RunParams(
        hts=hts,
        measure=data.get("measure") or d.measure,
        start=start or d.start,
        end=_month_in(data.get("end")),
        years=_num(data, "years", float),
        top_n=_num(data, "top_n", int, d.top_n),
        min_tons=_num(data, "min_tons", float, d.min_tons),
        ma_months=_num(data, "ma_months", int, d.ma_months),
        show_ma=bool(data.get("show_ma")),
        outdir=config.OUTPUT_DIR,
    )


def _result_json(job):
    out = {"id": job.id, "status": job.status, "messages": job.messages, "error": job.error}
    if job.result:
        r = job.result
        out["result"] = {
            "start": f"{r.start:%b %Y}",
            "end": f"{r.end:%b %Y}",
            "data_url": f"/api/jobs/{job.id}/data",
            "charts": [{"code": c.code, "category": c.category, "title": c.title,
                        "file": c.path.name,
                        # job id busts the browser cache: file names repeat between runs
                        "url": f"/charts/{c.path.name}?v={job.id}"} for c in r.charts],
        }
    return out


# ---------------------------------------------------------------- routes

@bp.get("/")
def index():
    d = RunParams()
    groups = [{"slug": c.slug, "name": c.name,
               "products": [{"code": h, "label": products.hts_code(h),
                             "short": c.labels.get(h) or desc.capitalize(),
                             "has_label": h in c.labels,
                             "desc": desc.capitalize(), "checked": h in d.hts}
                            for h, desc in c.products.items()]}
              for c in products.CATEGORIES]
    return render_template(
        "index.html",
        defaults=d,
        default_start=_month_out(d.start),
        groups=groups,
        token=dataweb.token_status(),
        sign_up_url=dataweb.SIGN_UP_URL,
        login_help_url=dataweb.LOGIN_HELP_URL,
        can_open_folder=sys.platform == "win32",
        output_dir=config.OUTPUT_DIR,
    )


@bp.post("/api/run")
def start_run():
    data = request.get_json(silent=True) or {}
    try:
        params = params_from_form(data)
        params.validate()
    except ValueError as e:
        return jsonify(error=str(e)), 400
    if not dataweb.has_token():
        return jsonify(error="Add your DataWeb API token first."), 400
    job = _jobs().submit(params, fresh=bool(data.get("fresh")))
    return jsonify(job_id=job.id), 202


@bp.get("/api/jobs/<job_id>")
def job_status(job_id):
    job = _jobs().get(job_id)
    if job is None:
        abort(404)
    return jsonify(_result_json(job))


@bp.get("/api/jobs/<job_id>/data")
def job_data(job_id):
    job = _jobs().get(job_id)
    if job is None or job.result is None or not job.result.data_path.exists():
        abort(404)
    r = job.result
    return send_file(r.data_path, mimetype="text/csv", as_attachment=True,
                     download_name=f"EcoPlots data {r.data_start:%Y-%m} to {r.end:%Y-%m}.csv")


@bp.get("/charts/<path:filename>")
def chart(filename):
    as_download = request.args.get("download") == "1"
    return send_from_directory(config.OUTPUT_DIR, filename, as_attachment=as_download)


@bp.get("/api/token")
def token_status():
    return jsonify(dataweb.token_status())


@bp.post("/api/token")
def token_save():
    token = (request.get_json(silent=True) or {}).get("token", "")
    try:
        dataweb.save_token(token)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(dataweb.token_status())


@bp.post("/api/open-folder")
def open_folder():
    if sys.platform != "win32":
        return jsonify(error="Only available on Windows."), 400
    config.ensure_dirs()
    os.startfile(config.OUTPUT_DIR)  # noqa: S606  (Windows-only, fixed path)
    return jsonify(ok=True)
