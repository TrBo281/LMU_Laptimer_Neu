/* Dashboard core: API helpers, session selection, plugin tabs and charts. */
(() => {
  "use strict";

  const token = new URLSearchParams(location.search).get("token") || "";
  const ASSET_VERSION = "18";
  const state = {
    version: "",
    connected: false,
    sessions: [],
    sessionId: null,
    refLapId: null,
    lapId: null,
    zoom: null,
  };
  const plugins = [];
  const features = new Map();
  let activeId = null;
  let renderSeq = 0;
  let sessionsSignature = "";
  let resizeHandler = null;

  const PALETTE = {
    lime: "#27e88d",
    red: "#ff5a72",
    amber: "#ffc46b",
    blue: "#6cb8ff",
    violet: "#b99bff",
    muted: "#8b94a3",
    grid: "rgba(255,255,255,0.06)",
  };
  const CHART_FONT = "11px 'Satoshi', 'Segoe UI Variable Text', 'Segoe UI', system-ui, sans-serif";

  const ICONS = {
    live: '<path d="M3 12h4l2.5-7 4 14 2.5-7h5"/>',
    laps: '<circle cx="12" cy="13" r="7.5"/><path d="M12 9v4l2.5 2M9.5 2.5h5"/>',
    telemetry: '<path d="M3 20V4M3 20h18"/><path d="M6 15l3.5-4 3 2.5L17 7l3 3"/>',
    debrief: '<rect x="5" y="4" width="14" height="17" rx="2.2"/><path d="M9 4.5h6v2.5H9zM8.5 11h7M8.5 15h4.5"/>',
    career: '<path d="M8 4h8v5a4 4 0 01-8 0V4z"/><path d="M8 6H5v1a3 3 0 003 3M16 6h3v1a3 3 0 01-3 3M12 13v4M8 20h8"/>',
    strategy: '<path d="M12 3c3.5 0 6 2.6 6 6 0 4.2-3.6 7.6-6 12-2.4-4.4-6-7.8-6-12 0-3.4 2.5-6 6-6z"/><circle cx="12" cy="9.2" r="2.1"/>',
    export: '<path d="M12 3v11m0 0l-4-4m4 4l4-4"/><path d="M4 17v2a2 2 0 002 2h12a2 2 0 002-2v-2"/>',
  };

  const SESSION_TYPE_LABELS = {
    practice: "Training",
    qualifying: "Qualifying",
    race: "Rennen",
    warmup: "Warmup",
    testday: "Testtag",
  };

  const REASON_LABELS = {
    out_lap: "Outlap",
    in_lap: "Inlap",
    invalidated: "Ungültig",
    pit_lane: "Boxengasse",
    yellow: "Gelb",
    teleport: "Teleport",
    incomplete: "Unvollständig",
    short: "Zu kurz",
    slow: "Langsam",
  };

  // -- helpers ------------------------------------------------------------
  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  async function api(path, options = {}) {
    const headers = { ...(token ? { "X-Bridge-Token": token } : {}), ...(options.headers || {}) };
    const response = await fetch(path, { ...options, headers });
    if (!response.ok) {
      let detail = response.statusText;
      try {
        const body = await response.json();
        if (body && body.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      } catch (_) { /* not JSON */ }
      throw new Error(`${response.status} – ${detail}`);
    }
    return response.json();
  }

  function downloadUrl(path) {
    if (!token) return path;
    return path + (path.includes("?") ? "&" : "?") + "token=" + encodeURIComponent(token);
  }

  function fmtTime(ms) {
    if (ms == null || ms <= 0) return "–";
    const total = Math.round(Number(ms));
    const minutes = Math.floor(total / 60000);
    const seconds = Math.floor((total % 60000) / 1000);
    const millis = total % 1000;
    return `${minutes}:${String(seconds).padStart(2, "0")}.${String(millis).padStart(3, "0")}`;
  }

  function fmtSeconds(seconds, digits = 3) {
    if (seconds == null || Number.isNaN(Number(seconds))) return "–";
    return Number(seconds).toFixed(digits);
  }

  function fmtDelta(seconds, digits = 3) {
    if (seconds == null || Number.isNaN(Number(seconds))) return "–";
    const value = Number(seconds);
    const sign = value > 0 ? "+" : value < 0 ? "−" : "±";
    return `${sign}${Math.abs(value).toFixed(digits)}`;
  }

  function fmtDeltaMs(ms) {
    if (ms == null) return "–";
    return fmtDelta(Number(ms) / 1000);
  }

  function deltaClass(seconds) {
    if (seconds == null) return "muted";
    if (seconds > 0.0005) return "neg";
    if (seconds < -0.0005) return "pos";
    return "muted";
  }

  function deltaMsClass(ms) {
    if (ms == null) return "muted";
    return deltaClass(Number(ms) / 1000);
  }

  function sessionTypeLabel(value) {
    return SESSION_TYPE_LABELS[value] || value || "–";
  }

  function reasonLabels(reasons) {
    return (reasons || []).map((reason) => REASON_LABELS[reason] || reason).join(", ");
  }

  function dateLabel(iso) {
    if (!iso) return "–";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return iso;
    return date.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function lapLabel(lap) {
    const time = fmtTime(lap.lap_time_ms);
    const flags = lap.valid ? "" : " · ungültig";
    return `Runde ${lap.lap_number} · ${time}${flags}`;
  }

  function tyreClass(tempC) {
    if (tempC == null) return "";
    if (tempC < 75) return "cold";
    if (tempC > 105) return "hot";
    return "ok";
  }

  // -- charts -------------------------------------------------------------
  const PAD = { left: 52, right: 14, top: 12, bottom: 24 };

  function drawChart(canvas, opts) {
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    const width = Math.max(240, Math.round(rect.width));
    const height = Math.max(100, Math.round(rect.height));
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }
    const g = canvas.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, width, height);

    const plot = { x: PAD.left, y: PAD.top, w: width - PAD.left - PAD.right, h: height - PAD.top - PAD.bottom };
    canvas._plot = plot;
    if (plot.w <= 10 || plot.h <= 10) return;

    const xMin = opts.xMin;
    const xMax = opts.xMax;
    const yMin = opts.yMin;
    const yMax = opts.yMax;
    if (!(xMax > xMin) || !(yMax > yMin)) return;

    const sx = (x) => plot.x + ((x - xMin) / (xMax - xMin)) * plot.w;
    const sy = (y) => plot.y + (1 - (y - yMin) / (yMax - yMin)) * plot.h;

    // grid + y labels
    g.font = CHART_FONT;
    g.textBaseline = "middle";
    g.textAlign = "right";
    const yTicks = opts.yTicks || niceTicks(yMin, yMax, 4);
    for (const tick of yTicks) {
      if (tick < yMin - 1e-9 || tick > yMax + 1e-9) continue;
      const y = Math.round(sy(tick)) + 0.5;
      g.strokeStyle = PALETTE.grid;
      g.lineWidth = 1;
      g.beginPath();
      g.moveTo(plot.x, y);
      g.lineTo(plot.x + plot.w, y);
      g.stroke();
      g.fillStyle = "#8b94a3";
      g.fillText(opts.formatY ? opts.formatY(tick) : String(tick), plot.x - 8, y);
    }

    // x labels
    g.textAlign = "center";
    g.textBaseline = "top";
    const formatX = opts.formatX || formatDistance;
    const xValues = opts.xTicks || Array.from({ length: 6 }, (_, i) => xMin + ((xMax - xMin) * i) / 5);
    for (const value of xValues) {
      if (value < xMin - 1e-9 || value > xMax + 1e-9) continue;
      const x = sx(value);
      g.fillStyle = "rgba(255,255,255,0.4)";
      g.fillText(formatX(value), Math.min(Math.max(x, plot.x + 14), plot.x + plot.w - 14), plot.y + plot.h + 6);
    }

    g.save();
    g.beginPath();
    g.rect(plot.x, plot.y, plot.w, plot.h);
    g.clip();

    for (const band of opts.bands || []) {
      const x0 = Math.max(xMin, band.from);
      const x1 = Math.min(xMax, band.to);
      if (x1 <= x0) continue;
      g.fillStyle = band.color || "rgba(39,232,141,0.08)";
      g.fillRect(sx(x0), plot.y, sx(x1) - sx(x0), plot.h);
    }

    for (const line of opts.refLines || []) {
      const y = sy(line.y);
      g.strokeStyle = line.color || "rgba(255,255,255,0.22)";
      g.lineWidth = 1;
      g.setLineDash(line.dash || []);
      g.beginPath();
      g.moveTo(plot.x, y);
      g.lineTo(plot.x + plot.w, y);
      g.stroke();
      g.setLineDash([]);
    }

    for (const series of opts.series || []) {
      const xs = series.xs || [];
      const ys = series.ys || [];
      if (!xs.length) continue;
      g.beginPath();
      let started = false;
      for (let i = 0; i < xs.length; i++) {
        const value = ys[i];
        if (value == null) { started = false; continue; }
        const px = sx(xs[i]);
        const py = sy(value);
        if (!started) { g.moveTo(px, py); started = true; }
        else g.lineTo(px, py);
      }
      if (series.fill) {
        const base = sy(Math.max(yMin, Math.min(yMax, series.fillBase ?? yMin)));
        g.save();
        g.lineTo(sx(xs[xs.length - 1]), base);
        g.lineTo(sx(xs[0]), base);
        g.closePath();
        g.fillStyle = series.fill;
        g.fill();
        g.restore();
        g.beginPath();
        started = false;
        for (let i = 0; i < xs.length; i++) {
          const value = ys[i];
          if (value == null) { started = false; continue; }
          const px = sx(xs[i]);
          const py = sy(value);
          if (!started) { g.moveTo(px, py); started = true; }
          else g.lineTo(px, py);
        }
      }
      g.strokeStyle = series.color;
      g.lineWidth = series.width || 1.6;
      g.setLineDash(series.dash || []);
      g.lineJoin = "round";
      g.stroke();
      g.setLineDash([]);
      if (series.marker) {
        g.fillStyle = series.color;
        for (let i = 0; i < xs.length; i++) {
          if (ys[i] == null) continue;
          g.beginPath();
          g.arc(sx(xs[i]), sy(ys[i]), 2.6, 0, Math.PI * 2);
          g.fill();
        }
      }
    }

    if (opts.crosshair != null && opts.crosshair >= xMin && opts.crosshair <= xMax) {
      const x = Math.round(sx(opts.crosshair)) + 0.5;
      g.strokeStyle = "rgba(255,255,255,0.45)";
      g.lineWidth = 1;
      g.beginPath();
      g.moveTo(x, plot.y);
      g.lineTo(x, plot.y + plot.h);
      g.stroke();
    }
    g.restore();

    g.strokeStyle = "rgba(255,255,255,0.07)";
    g.lineWidth = 1;
    g.strokeRect(plot.x + 0.5, plot.y + 0.5, plot.w - 1, plot.h - 1);
  }

  function niceTicks(min, max, count) {
    if (!(max > min)) return [min];
    const raw = (max - min) / count;
    const magnitude = Math.pow(10, Math.floor(Math.log10(raw)));
    const steps = [1, 2, 2.5, 5, 10];
    let step = magnitude;
    for (const s of steps) {
      if (s * magnitude >= raw) { step = s * magnitude; break; }
    }
    const start = Math.ceil(min / step) * step;
    const ticks = [];
    for (let value = start; value <= max + step * 1e-6; value += step) {
      ticks.push(Math.round(value * 1000) / 1000);
    }
    return ticks.length ? ticks : [min, max];
  }

  function formatDistance(meters) {
    if (meters >= 1000) return `${(meters / 1000).toFixed(2)} km`;
    return `${Math.round(meters)} m`;
  }

  function chartFraction(canvas, clientX) {
    const rect = canvas.getBoundingClientRect();
    const plot = canvas._plot;
    if (!plot) return null;
    const px = clientX - rect.left;
    const fraction = (px - plot.x) / plot.w;
    return Math.max(0, Math.min(1, fraction));
  }

  // -- dashboard core -----------------------------------------------------
  const Dashboard = {
    state,
    api,
    downloadUrl,
    escapeHtml,
    fmtTime,
    fmtSeconds,
    fmtDelta,
    fmtDeltaMs,
    deltaClass,
    deltaMsClass,
    sessionTypeLabel,
    reasonLabels,
    dateLabel,
    lapLabel,
    formatDistance,
    tyreClass,
    drawChart,
    niceTicks,
    chartFraction,
    palette: PALETTE,

    register(feature) {
      features.set(feature.id, feature);
    },

    openTelemetry(lapId) {
      state.lapId = lapId;
      state.zoom = null;
      activate("telemetry");
    },

    openTab(id) {
      activate(id);
    },

    openSession(sessionId, tabId) {
      if (!sessionId) return;
      state.sessionId = sessionId;
      state.refLapId = null;
      state.lapId = null;
      state.zoom = null;
      const select = document.getElementById("session-select");
      if (select && [...select.options].some((option) => option.value === sessionId)) select.value = sessionId;
      activate(tabId || activeId || "laps");
    },

    onResize(handler) {
      resizeHandler = handler;
    },

    stale(seq) {
      return seq !== renderSeq;
    },

    rerender() {
      render();
    },
  };
  window.Dashboard = Dashboard;

  // -- rendering ----------------------------------------------------------
  function buildTabs() {
    const nav = document.getElementById("tabs");
    nav.innerHTML = "";
    let lastGroup = null;
    for (const meta of plugins) {
      if (!features.has(meta.id)) continue;
      const group = meta.group || meta.id;
      if (lastGroup !== null && group !== lastGroup) {
        const separator = document.createElement("span");
        separator.className = "tab-sep";
        separator.setAttribute("aria-hidden", "true");
        nav.appendChild(separator);
      }
      lastGroup = group;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "tab";
      button.dataset.id = meta.id;
      button.title = meta.description || "";
      const icon = ICONS[meta.id] || ICONS.laps;
      button.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${icon}</svg><span class="label">${escapeHtml(meta.title)}</span>`;
      button.addEventListener("click", () => activate(meta.id));
      nav.appendChild(button);
    }
  }

  function activate(id) {
    if (!features.has(id)) return;
    activeId = id;
    state.zoom = null;
    for (const button of document.querySelectorAll(".tab")) {
      button.classList.toggle("active", button.dataset.id === id);
    }
    const meta = plugins.find((item) => item.id === id);
    const title = document.getElementById("page-title");
    if (title && meta) title.textContent = meta.title;
    render();
  }

  function makeContext(seq) {
    return {
      ...Dashboard,
      stale: () => seq !== renderSeq,
      rerender: () => render(),
    };
  }

  async function render() {
    const view = document.getElementById("view");
    const feature = features.get(activeId);
    if (!feature) return;
    const seq = ++renderSeq;
    resizeHandler = null;
    hideTip();
    if (!state.sessionId) {
      view.innerHTML = `<div class="empty"><strong>Noch keine Session aufgezeichnet</strong>
        Starte LMU und fahre ein paar Runden. Zum Ausprobieren: <code>python run.py --demo</code></div>`;
      return;
    }
    view.innerHTML = `<div class="loading">Lade…</div>`;
    try {
      const container = document.createElement("div");
      container.className = "feature";
      container.style.display = "contents";
      const ctx = makeContext(seq);
      view.innerHTML = "";
      view.appendChild(container);
      await feature.mount(container, ctx);
    } catch (error) {
      if (seq !== renderSeq) return;
      view.innerHTML = `<div class="empty"><strong>Fehler beim Laden</strong>${escapeHtml(error.message)}</div>`;
    }
  }

  function sessionOptionLabel(summary) {
    const best = summary.best_lap_ms ? ` · Best ${fmtTime(summary.best_lap_ms)}` : "";
    return `${summary.track || "Unbekannte Strecke"} · ${summary.car || "?"} · ${dateLabel(summary.started_at)} · ${summary.lap_count} Runden${best}`;
  }

  function syncSessionSelect() {
    const select = document.getElementById("session-select");
    select.innerHTML = "";
    for (const summary of state.sessions) {
      const option = document.createElement("option");
      option.value = summary.id;
      option.textContent = sessionOptionLabel(summary);
      select.appendChild(option);
    }
    if (state.sessionId) select.value = state.sessionId;
  }

  async function loadSessions({ forceRender = false } = {}) {
    let list;
    try {
      list = await api("/api/sessions");
    } catch (error) {
      return false;
    }
    const signature = list.map((item) => `${item.id}:${item.lap_count}:${item.best_lap_ms ?? ""}`).join("|");
    if (signature === sessionsSignature && !forceRender) return false;
    sessionsSignature = signature;
    state.sessions = list;
    let changed = false;
    if (!state.sessionId || !list.some((item) => item.id === state.sessionId)) {
      const nextId = list.length ? list[0].id : null;
      if (nextId !== state.sessionId) {
        state.sessionId = nextId;
        state.refLapId = null;
        state.lapId = null;
        state.zoom = null;
        changed = true;
      }
    }
    syncSessionSelect();
    return changed || forceRender;
  }

  async function poll(options = {}) {
    try {
      const health = await api("/health");
      state.version = health.version;
      state.connected = Boolean(health.connected);
      const dot = document.getElementById("conn-dot");
      dot.classList.toggle("on", state.connected);
      document.getElementById("version").textContent = health.version || "–";
      const foot = document.getElementById("conn-text");
      const top = document.getElementById("conn-text-top");
      const detail = document.getElementById("conn-detail");
      if (state.connected) {
        const mode = health.source === "demo" ? "Demo" : "LMU";
        foot.textContent = `${mode} verbunden`;
        top.textContent = `${health.track || "?"} · ${health.car || "?"} · Runde ${health.lap_number + 1}`;
        detail.textContent = health.source === "demo" ? "Demo-Fahrt (keine echten LMU-Daten)" : "Shared Memory lesen aktiv";
      } else {
        foot.textContent = "Nicht verbunden";
        top.textContent = health.error ? `Nicht verbunden · ${health.error}` : "Nicht verbunden";
        detail.textContent = "Warte auf LMU_Data";
      }
    } catch (_) {
      document.getElementById("conn-dot").classList.remove("on");
      document.getElementById("conn-text").textContent = "Bridge nicht erreichbar";
    }
    const changed = await loadSessions();
    if (changed && options.render !== false && activeId) render();
  }

  function hideTip() {
    const tip = document.getElementById("chart-tip");
    if (tip) tip.classList.add("hidden");
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = `/static/${src}?v=${ASSET_VERSION}`;
      script.onload = () => resolve();
      script.onerror = () => reject(new Error(`Skript nicht geladen: ${src}`));
      document.head.appendChild(script);
    });
  }

  async function init() {
    document.getElementById("session-select").addEventListener("change", (event) => {
      state.sessionId = event.target.value || null;
      state.refLapId = null;
      state.lapId = null;
      state.zoom = null;
      render();
    });
    document.getElementById("refresh-btn").addEventListener("click", async () => {
      sessionsSignature = "";
      await poll({ render: false });
      render();
    });
    window.addEventListener("resize", () => {
      if (resizeHandler) resizeHandler();
    });

    try {
      plugins.push(...(await api("/api/plugins")));
      for (const meta of plugins) {
        await loadScript(meta.script);
      }
    } catch (error) {
      document.getElementById("view").innerHTML =
        `<div class="empty"><strong>Dashboard konnte nicht geladen werden</strong>${escapeHtml(error.message)}</div>`;
      return;
    }
    buildTabs();
    activeId = plugins.length ? plugins[0].id : null;
    if (activeId) {
      for (const button of document.querySelectorAll(".tab")) {
        button.classList.toggle("active", button.dataset.id === activeId);
      }
      const meta = plugins.find((item) => item.id === activeId);
      const title = document.getElementById("page-title");
      if (title && meta) title.textContent = meta.title;
    }
    await poll({ render: false });
    render();
    setInterval(poll, 3500);
  }

  window.addEventListener("DOMContentLoaded", init);
})();
