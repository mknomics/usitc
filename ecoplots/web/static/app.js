// EcoPlots page: collect the form, start a run, poll it, show the charts.
// No alert()/confirm(): they block the desktop window used in the packaged app.
(() => {
  const $ = (id) => document.getElementById(id);
  const form = $("run-form");
  const runBtn = $("run-btn");
  const formError = $("form-error");
  const status = $("status");
  const statusText = $("status-text");
  const spinner = $("spinner");
  const log = $("log");
  const dataBtn = $("data-btn");
  const gallery = $("gallery");
  const empty = $("empty");
  const POLL_MS = 800;

  async function api(path, body) {
    const opts = body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    };
    const r = await fetch(path, opts);
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || `Request failed (${r.status})`);
    return data;
  }

  function formData() {
    const fd = new FormData(form);
    return {
      hts: fd.getAll("hts"),
      hts_extra: fd.get("hts_extra"),
      start: fd.get("start"),
      end: fd.get("end"),
      measure: fd.get("measure"),
      years: fd.get("years"),
      top_n: fd.get("top_n"),
      min_tons: fd.get("min_tons"),
      ma_months: fd.get("ma_months"),
      show_ma: fd.get("show_ma") === "on",
      fresh: fd.get("fresh") === "on",
    };
  }

  const TOKEN_TROUBLE = /token|503/i;

  function setStatus(text, state) {
    status.hidden = false;
    status.classList.toggle("error", state === "error");
    statusText.textContent = text;
    spinner.hidden = state !== "running";
    if (state === "error" && TOKEN_TROUBLE.test(text)) statusText.append(" ", helpButton());
  }

  function helpButton() {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "linkish";
    b.dataset.openHelp = "";
    b.textContent = "How to get a token";
    return b;
  }

  function chartCard(c, jobId) {
    const card = document.createElement("article");
    card.className = "card";
    const img = document.createElement("img");
    img.src = c.url;
    img.alt = c.title;
    img.loading = "lazy";
    img.addEventListener("click", () => openViewer(c));
    const foot = document.createElement("div");
    foot.className = "card-foot";
    const title = document.createElement("span");
    title.textContent = c.title;
    title.title = c.title;
    const dl = document.createElement("a");
    dl.href = `/charts/${encodeURIComponent(c.file)}?download=1&v=${jobId}`;
    dl.textContent = "Download";
    dl.setAttribute("download", c.file);
    foot.append(title, dl);
    card.append(img, foot);
    return card;
  }

  // Charts arrive already in category order; start a new section whenever the category changes.
  function showCharts(result, jobId) {
    gallery.replaceChildren();
    let grid = null, current = null, count = 0, countEl = null;
    for (const c of result.charts) {
      if (c.category !== current) {
        current = c.category;
        const section = document.createElement("section");
        section.className = "gallery-section";
        const h = document.createElement("h2");
        h.textContent = current;
        countEl = document.createElement("small");
        h.append(" ", countEl);
        grid = document.createElement("div");
        grid.className = "gallery-grid";
        section.append(h, grid);
        gallery.append(section);
        count = 0;
      }
      grid.append(chartCard(c, jobId));
      countEl.textContent = `${++count} product${count === 1 ? "" : "s"}`;
    }
    empty.hidden = result.charts.length > 0;
  }

  async function poll(jobId) {
    try {
      const job = await api(`/api/jobs/${jobId}`);
      log.textContent = job.messages.join("\n");
      log.scrollTop = log.scrollHeight;
      if (job.status === "done") {
        const r = job.result;
        setStatus(`${r.charts.length} chart${r.charts.length === 1 ? "" : "s"} · ${r.start} – ${r.end}`, "done");
        showCharts(r, jobId);
        dataBtn.href = r.data_url;
        dataBtn.hidden = false;
        runBtn.disabled = false;
      } else if (job.status === "error") {
        setStatus(job.error, "error");
        runBtn.disabled = false;
      } else {
        setStatus(job.status === "queued" ? "Waiting…" : "Getting data from DataWeb…", "running");
        setTimeout(() => poll(jobId), POLL_MS);
      }
    } catch (e) {
      setStatus(e.message, "error");
      runBtn.disabled = false;
    }
  }

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    formError.textContent = "";
    runBtn.disabled = true;
    log.textContent = "";
    dataBtn.hidden = true;  // the previous run's data no longer matches the form
    try {
      const { job_id } = await api("/api/run", formData());
      setStatus("Starting…", "running");
      poll(job_id);
    } catch (e) {
      formError.textContent = e.message;
      if (TOKEN_TROUBLE.test(e.message)) formError.append(" ", helpButton());
      runBtn.disabled = false;
    }
  });

  // ---- product groups: "all" checkbox per category (checked / partly / none) and fold
  for (const g of document.querySelectorAll(".group")) {
    const all = g.querySelector(".group-all");
    const items = [...g.querySelectorAll('input[name="hts"]')];
    const count = g.querySelector(".group-count");
    const fold = g.querySelector(".group-fold");
    const list = g.querySelector(".group-items");
    const sync = () => {
      const n = items.filter((i) => i.checked).length;
      all.checked = n === items.length;
      all.indeterminate = n > 0 && n < items.length;
      count.textContent = `${n}/${items.length}`;
    };
    all.addEventListener("change", () => { items.forEach((i) => { i.checked = all.checked; }); sync(); });
    items.forEach((i) => i.addEventListener("change", sync));
    fold.addEventListener("click", () => {
      list.hidden = !list.hidden;
      fold.setAttribute("aria-expanded", String(!list.hidden));
    });
    sync();
  }

  // ---- chart viewer
  const viewer = $("viewer");
  function openViewer(c) {
    $("viewer-img").src = c.url;
    $("viewer-img").alt = c.title;
    $("viewer-title").textContent = c.title;
    $("viewer-dl").href = c.url.replace("?", "?download=1&");
    $("viewer-dl").setAttribute("download", c.file);
    viewer.showModal();
  }
  $("viewer-close").addEventListener("click", () => viewer.close());
  viewer.addEventListener("click", (e) => { if (e.target === viewer) viewer.close(); });

  // ---- token: status button, panel, instructions
  const pill = $("token-pill");
  const tokenPanel = $("token-panel");
  const tokenHelp = $("token-help");
  const tokenState = $("token-state");
  const PILL = {
    missing:  ["warn", "API token needed"],
    expiring: ["warn", "API token expires soon"],
    expired:  ["warn", "API token may have expired"],
    unknown:  ["ok",   "API token set"],
    ok:       ["ok",   "API token set"],
  };
  function showTokenStatus(st) {
    const [cls, text] = PILL[st.state] || PILL.unknown;
    pill.className = `pill ${cls}`;
    pill.textContent = text;
    pill.setAttribute("aria-expanded", String(!tokenPanel.hidden));
    tokenState.textContent =
      st.state === "missing" ? "No token yet. DataWeb accounts and tokens are free; see the steps below." :
      st.state === "expired" ? `Saved ${st.saved}. Tokens last 6 months, so this one has probably expired (${st.expires}). Get a new one below.` :
      st.state === "expiring" ? `Saved ${st.saved}. It expires around ${st.expires}: get a new one soon (steps 2–4 below).` :
      st.state === "ok" ? `Saved ${st.saved}. Good until about ${st.expires}.` :
      "A token is set. DataWeb tokens last 6 months; if charts fail with a 503 error, get a new one.";
  }
  function openTokenHelp() {
    tokenPanel.hidden = false;
    tokenHelp.open = true;
    pill.setAttribute("aria-expanded", "true");
    tokenPanel.scrollIntoView({ block: "start", behavior: "smooth" });
    $("token").focus({ preventScroll: true });
  }
  showTokenStatus(JSON.parse(pill.dataset.status));
  pill.addEventListener("click", () => {
    tokenPanel.hidden = !tokenPanel.hidden;
    pill.setAttribute("aria-expanded", String(!tokenPanel.hidden));
  });
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-open-help]")) openTokenHelp();
  });
  $("token-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const msg = $("token-msg");
    msg.className = "msg";
    try {
      const st = await api("/api/token", { token: $("token").value });
      $("token").value = "";
      showTokenStatus(st);
      msg.className = "msg ok";
      msg.textContent = "Saved.";
      const first = $("first-step");
      if (first) first.remove();
      setTimeout(() => {
        tokenPanel.hidden = true;
        tokenHelp.open = false;
        msg.textContent = "";
        pill.setAttribute("aria-expanded", "false");
      }, 1500);
    } catch (e) {
      msg.className = "msg error";
      msg.textContent = e.message;
    }
  });

  // ---- open folder (Windows only; button exists only there)
  const openBtn = $("open-folder");
  if (openBtn) {
    openBtn.addEventListener("click", () => api("/api/open-folder", {}).catch((e) => {
      formError.textContent = e.message;
    }));
  }
})();
