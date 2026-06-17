/* ============================================================
   ORION HUD controller — consumes /events (SSE) and drives the UI
   ============================================================ */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const SEGMENTS = 20;

  // ---- element refs ----
  const el = {
    clock: $("clock"), model: $("model-name"), onlineDot: $("online-dot"), onlineText: $("online-text"),
    statusChip: $("status-chip"), coreStatus: $("core-status"), reactor: $("reactor"),
    ramBar: $("ram-bar"), ramPct: $("ram-pct"), ramDetail: $("ram-detail"),
    cpuBar: $("cpu-bar"), cpuPct: $("cpu-pct"),
    toolList: $("tool-list"), toolCount: $("tool-count"),
    comms: $("comms"), activity: $("activity"), intel: $("intel"), syslog: $("syslog"),
    cmdInput: $("cmd-input"), sendBtn: $("send-btn"), micBtn: $("mic-btn"), micLabel: $("mic-label"),
    crossV: $("cross-v"), crossH: $("cross-h"), coreStage: $("core-stage"),
    files: $("files"), filesTitle: $("files-title"),
  };

  // ---- segmented bars ----
  function buildSegbar(container) {
    container.innerHTML = "";
    for (let i = 0; i < SEGMENTS; i++) {
      const s = document.createElement("div");
      s.className = "seg";
      container.appendChild(s);
    }
  }
  function setSegbar(container, pct, warnAt = 85) {
    const lit = Math.round((pct / 100) * SEGMENTS);
    [...container.children].forEach((seg, i) => {
      seg.className = "seg";
      if (i < lit) seg.classList.add(pct >= warnAt ? "warn" : "on");
    });
  }
  buildSegbar(el.ramBar);
  buildSegbar(el.cpuBar);

  // ---- clock ----
  function tick() {
    const d = new Date();
    el.clock.textContent = d.toLocaleTimeString("en-GB", { hour12: false });
  }
  setInterval(tick, 1000); tick();

  // ---- status -> reactor visual state ----
  const STATES = ["listening", "thinking", "executing", "speaking"];
  function applyState(state) {
    if (!state) return;
    const s = (state.status || "IDLE").toUpperCase();
    el.statusChip.innerHTML = `${s}<i class="cursor"></i>`;
    el.coreStatus.textContent = s;
    el.reactor.classList.remove(...STATES);
    const map = { LISTENING: "listening", THINKING: "thinking", EXECUTING: "executing", SPEAKING: "speaking" };
    if (map[s]) el.reactor.classList.add(map[s]);
    if (state.model) el.model.textContent = state.model;
    if ("online" in state) {
      el.onlineDot.classList.toggle("on", !!state.online);
      el.onlineText.textContent = state.online ? "ONLINE" : "FALLBACK";
    }
    if ("listening" in state) setMicUI(state.listening);
  }

  // ---- telemetry ----
  function applyTelemetry(t) {
    if (t.ram_percent != null) {
      el.ramPct.textContent = `${Math.round(t.ram_percent)}%`;
      setSegbar(el.ramBar, t.ram_percent);
      if (t.ram_used_gb != null) el.ramDetail.textContent = `${t.ram_used_gb} / ${t.ram_total_gb} GB`;
    }
    if (t.cpu_percent != null) {
      el.cpuPct.textContent = `${Math.round(t.cpu_percent)}%`;
      setSegbar(el.cpuBar, t.cpu_percent);
    }
  }

  // ---- tools registry ----
  function renderTools(tools) {
    el.toolCount.textContent = tools.length;
    el.toolList.innerHTML = "";
    tools.forEach((t) => {
      const params = Object.keys(t.parameters || {});
      const div = document.createElement("div");
      div.className = "tool-item";
      div.innerHTML =
        `<div class="tool-name">${esc(t.name)}</div>` +
        `<div class="tool-desc">${esc(t.description)}</div>` +
        (params.length ? `<div class="tool-params">PARAMS: ${esc(params.join(", "))}</div>` : "");
      el.toolList.appendChild(div);
    });
  }

  // ---- comms log ----
  function addMessage(role, text, source) {
    const isUser = role === "user";
    const div = document.createElement("div");
    div.className = `msg ${isUser ? "user" : "orion"}`;
    const who = isUser ? `OPERATOR${source && source !== "voice" ? " // " + source.toUpperCase() : ""}` : "ORION";
    div.innerHTML = `<span class="who">${esc(who)}</span>${esc(text)}`;
    el.comms.appendChild(div);
    el.comms.scrollTop = el.comms.scrollHeight;
  }

  // ---- activity (tool runs) ----
  function addActivity(d) {
    if (d.status === "start") {
      log(`▶ executing ${d.tool}(${shortArgs(d.args)})`);
      return;
    }
    const div = document.createElement("div");
    div.className = "activity-item" + (d.ok ? "" : " fail");
    div.innerHTML =
      `<div><span class="a-tool">${esc(d.tool)}</span>` +
      `<div class="a-result">${esc(truncate(d.result || "", 80))}</div></div>` +
      `<span class="a-ms">${d.ms}ms ${d.ok ? "OK" : "ERR"}</span>`;
    el.activity.prepend(div);
  }

  // ---- intel feed (news) ----
  function renderIntel(payload) {
    const items = payload.items || [];
    el.intel.innerHTML = "";
    if (!items.length) { el.intel.innerHTML = '<div class="empty">NO INTEL</div>'; return; }
    items.forEach((it) => {
      const div = document.createElement("div");
      div.className = "intel-item";
      div.innerHTML =
        `<a href="${esc(it.link)}" target="_blank" rel="noopener">${esc(it.title)}</a>` +
        (it.source ? `<div class="intel-src">${esc(it.source)}</div>` : "");
      el.intel.appendChild(div);
    });
  }

  // ---- file system panel (read-only) ----
  function renderFiles(d) {
    const items = d.items || [];
    el.filesTitle.textContent = d.mode === "find" ? "FIND" : "LIST";
    el.files.innerHTML = "";
    if (d.mode === "find") {
      const h = document.createElement("div");
      h.className = "files-path";
      h.textContent = `▸ ${d.count} match(es) for "${d.title}"`;
      el.files.appendChild(h);
    } else {
      const h = document.createElement("div");
      h.className = "files-path";
      h.textContent = `▸ ${esc(d.title)} — ${d.count} item(s)`;
      el.files.appendChild(h);
    }
    if (!items.length) { el.files.innerHTML += '<div class="empty">EMPTY</div>'; return; }
    items.forEach((it) => {
      const isDir = it.type === "folder";
      const div = document.createElement("div");
      div.className = "file-item" + (isDir ? " dir" : "");
      const meta = d.mode === "find"
        ? `<span class="f-path">${esc(it.path)}</span>`
        : `<span class="f-size">${esc(it.size || "")}</span>`;
      div.innerHTML =
        `<span class="f-icon">${isDir ? "▣" : "▫"}</span>` +
        `<span class="f-name" title="${esc(it.path)}">${esc(it.name)}</span>` + meta;
      el.files.appendChild(div);
    });
  }

  // ---- system log ----
  function log(message, level = "info") {
    const div = document.createElement("div");
    div.className = `log-line ${level}`;
    const t = new Date().toLocaleTimeString("en-GB", { hour12: false });
    div.innerHTML = `<span class="t">[${t}]</span> ${esc(message)}`;
    el.syslog.appendChild(div);
    el.syslog.scrollTop = el.syslog.scrollHeight;
    while (el.syslog.children.length > 200) el.syslog.removeChild(el.syslog.firstChild);
  }

  // ---- helpers ----
  function esc(s) { const d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function truncate(s, n) { s = String(s); return s.length > n ? s.slice(0, n) + "…" : s; }
  function shortArgs(a) { try { return Object.entries(a || {}).map(([k, v]) => `${k}=${truncate(v, 24)}`).join(", "); } catch { return ""; } }

  // ---- mic toggle ----
  let micOn = false;
  function setMicUI(on) {
    micOn = on;
    el.micBtn.classList.toggle("live", on);
    el.micBtn.classList.toggle("off", !on);
    el.micLabel.textContent = on ? "LISTENING" : "MIC OFF";
  }
  el.micBtn.addEventListener("click", async () => {
    const next = !micOn;
    try {
      const r = await fetch("/api/voice", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: next }),
      });
      const j = await r.json();
      setMicUI(!!j.listening);
    } catch { log("Failed to toggle microphone", "error"); }
  });

  // ---- send command ----
  async function send() {
    const text = el.cmdInput.value.trim();
    if (!text) return;
    el.cmdInput.value = "";
    try {
      await fetch("/api/command", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
    } catch { log("Transmit failed — is the server up?", "error"); }
  }
  el.sendBtn.addEventListener("click", send);
  el.cmdInput.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });

  // ---- crosshair follows cursor over the core ----
  el.coreStage.addEventListener("mousemove", (e) => {
    const r = el.coreStage.getBoundingClientRect();
    el.crossV.style.left = (e.clientX - r.left) + "px";
    el.crossH.style.top = (e.clientY - r.top) + "px";
  });

  // ---- SSE wiring ----
  function handle(msg) {
    const d = msg.data;
    switch (msg.type) {
      case "snapshot":
        applyState(d.state);
        renderTools(d.tools || []);
        (d.messages || []).forEach((m) => addMessage(m.role, m.content, m.source));
        (d.tool_runs || []).forEach((r) => addActivity({ ...r, status: "done", ms: r.duration_ms, ok: !!r.success }));
        break;
      case "state": applyState(d); break;
      case "telemetry": applyTelemetry(d); break;
      case "transcript": addMessage(d.role, d.text, d.source); break;
      case "tool_run": addActivity(d); break;
      case "news": renderIntel(d); break;
      case "files": renderFiles(d); break;
      case "wake": log(`◈ wake detected: "${d.text}"`); break;
      case "log": log(d.message, d.level || "info"); break;
    }
  }

  function connect() {
    const es = new EventSource("/events");
    es.onmessage = (e) => { try { handle(JSON.parse(e.data)); } catch (_) {} };
    es.onopen = () => log("Telemetry link established.");
    es.onerror = () => { log("Telemetry link dropped — reconnecting…", "warn"); es.close(); setTimeout(connect, 2000); };
  }
  connect();
})();
