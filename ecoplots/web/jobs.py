"""Run charts in a background thread so the page (and later the desktop window) stays responsive.

The browser starts a job, then polls its status. Runs happen one at a time; progress messages
are the same log lines the CLI prints.
"""
import logging
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field

from ..dataweb import DataWebError
from ..pipeline import RunParams, RunResult, run

log = logging.getLogger(__name__)
KEEP_JOBS = 20


@dataclass
class Job:
    id: str
    status: str = "queued"          # queued -> running -> done | error
    messages: list = field(default_factory=list)
    result: RunResult | None = None
    error: str | None = None
    started: float = field(default_factory=time.time)


class _JobLog(logging.Handler):
    """Copies log lines from the ecoplots package into the running job."""

    def __init__(self, job):
        super().__init__(logging.INFO)
        self.job = job
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record):
        self.job.messages.append(self.format(record))


class JobRunner:
    def __init__(self):
        self._jobs = {}
        self._lock = threading.Lock()       # guards _jobs
        self._run_lock = threading.Lock()   # one chart run at a time

    def submit(self, params: RunParams, fresh=False) -> Job:
        job = Job(uuid.uuid4().hex[:12])
        with self._lock:
            self._jobs[job.id] = job
            for old in list(self._jobs)[:-KEEP_JOBS]:
                del self._jobs[old]
        threading.Thread(target=self._work, args=(job, params, fresh), daemon=True).start()
        return job

    def get(self, job_id) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _work(self, job, params, fresh):
        with self._run_lock:
            job.status = "running"
            pkg_log = logging.getLogger("ecoplots")
            handler = _JobLog(job)
            pkg_log.addHandler(handler)
            try:
                job.result = run(params, fresh=fresh)
                job.status = "done"
            except (ValueError, DataWebError) as e:
                job.error, job.status = str(e), "error"
            except Exception as e:  # keep the app alive; full detail goes to the console
                log.error("Chart run failed:\n%s", traceback.format_exc())
                job.error, job.status = f"Unexpected error: {e}", "error"
            finally:
                pkg_log.removeHandler(handler)
