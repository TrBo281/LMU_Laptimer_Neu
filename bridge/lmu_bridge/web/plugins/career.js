/* Karriere tab: driver profile with personal bests, form curve, usage and session history. */
(() => {
  "use strict";

  function hoursText(ms) {
    if (!ms || ms <= 0) return "–";
    const totalMinutes = Math.floor(ms / 60000);
    const hours = Math.floor(totalMinutes / 60);
    const minutes = totalMinutes % 60;
    return `${hours}:${String(minutes).padStart(2, "0")}`;
  }

  function shortDate(iso) {
    if (!iso) return "–";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return iso;
    return date.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" });
  }

  function usageHtml(items, ctx) {
    if (!items.length) return `<div class="muted">Noch keine Daten.</div>`;
    const top = items.slice(0, 6);
    const maxLaps = Math.max(1, ...top.map((item) => item.laps));
    const rows = top.map((item) =>
      `<div class="usage-row">
        <span class="name">${ctx.escapeHtml(item.name)}</span>
        <span class="val">${item.laps} Runden · ${item.sessions} ${item.sessions === 1 ? "Session" : "Sessions"}</span>
        <span class="usage-bar"><span style="width:${Math.max(4, Math.round((item.laps / maxLaps) * 100))}%"></span></span>
      </div>`).join("");
    const more = items.length > top.length ? `<div class="note" style="margin-top:8px">+ ${items.length - top.length} weitere</div>` : "";
    return `<div class="usage-list">${rows}</div>${more}`;
  }

  window.Dashboard.register({
    id: "career",
    group: "analysis",
    async mount(el, ctx) {
      const data = await ctx.api("/api/career");
      if (ctx.stale()) return;
      const totals = data.totals || {};
      const pbs = Array.isArray(data.personal_bests) ? data.personal_bests : [];
      const recent = Array.isArray(data.recent) ? data.recent : [];
      const fastest = totals.fastest_lap;

      if (!totals.sessions) {
        el.innerHTML = `<div class="empty"><strong>Noch keine Sessions aufgezeichnet</strong>
          Sobald du fährst, zeigt die Karriere Bestzeiten, Formkurve und deinen Session-Verlauf.</div>`;
        return;
      }

      // -- personal bests table -------------------------------------------
      const pbRows = pbs.map((pb) => {
        const potential = pb.potential_ms != null ? `${ctx.fmtDeltaMs(pb.potential_ms)} s` : "–";
        const open = pb.best_session_id
          ? `<button class="btn ghost small" type="button" data-session="${ctx.escapeHtml(pb.best_session_id)}" data-tab="debrief">Debrief</button>`
          : "";
        return `<tr>
          <td>${ctx.escapeHtml(pb.track || "–")}</td>
          <td>${ctx.escapeHtml(pb.car || "–")}${pb.car_class ? ` <span class="badge">${ctx.escapeHtml(pb.car_class)}</span>` : ""}</td>
          <td class="pos" style="font-weight:600">${ctx.fmtTime(pb.best_lap_ms)}</td>
          <td class="muted" title="Abstand zur theoretischen Bestzeit aus den besten Sektoren">${potential}</td>
          <td>${pb.valid_count} / ${pb.lap_count}</td>
          <td>${ctx.escapeHtml(ctx.dateLabel(pb.best_date))}</td>
          <td>${open}</td>
        </tr>`;
      }).join("") || `<tr><td colspan="7" class="muted">Noch keine gültige Runde.</td></tr>`;

      // -- form curve -----------------------------------------------------
      const formGroups = pbs.filter((pb) => Array.isArray(pb.form) && pb.form.length);
      const currentSummary = (ctx.state.sessions || []).find((item) => item.id === ctx.state.sessionId);
      const norm = (value) => String(value || "").trim().toLowerCase();
      let selectedGroup = formGroups.find((pb) =>
        currentSummary && norm(pb.track) === norm(currentSummary.track) && norm(pb.car) === norm(currentSummary.car)
      ) || formGroups[0] || null;
      const groupOptions = formGroups.map((pb, index) =>
        `<option value="${index}"${pb === selectedGroup ? " selected" : ""}>${ctx.escapeHtml(pb.track || "–")} · ${ctx.escapeHtml(pb.car || "–")} · PB ${ctx.fmtTime(pb.best_lap_ms)}</option>`
      ).join("");
      const formNote = !selectedGroup
        ? "Noch keine Session mit gültigen Runden."
        : selectedGroup.form.length === 1
          ? `Erst eine Session mit gültigen Runden (${ctx.fmtTime(selectedGroup.best_lap_ms)}) – weitere Sessions zeigen die Formkurve.`
          : (() => {
              const gain = selectedGroup.form[0].best_lap_ms - selectedGroup.best_lap_ms;
              return `${selectedGroup.form.length} Sessions · PB ${ctx.fmtTime(selectedGroup.best_lap_ms)}` +
                (gain > 0 ? ` · seit der ersten Session ${ctx.fmtDeltaMs(gain)} s schneller` : " · Bestzeit aus der ersten Session") + ".";
            })();

      // -- session history -------------------------------------------------
      const recentRows = recent.map((item) => {
        const delta = item.delta_to_pb_ms;
        const deltaHtml = item.best_lap_ms == null
          ? `<span class="muted">–</span>`
          : delta === 0
            ? `<span class="badge ok">PB</span>`
            : `<span class="muted">${ctx.fmtDeltaMs(delta)} s</span>`;
        // The spread of one or two laps says nothing about consistency.
        const spread = item.stddev_ms != null && item.valid_count >= 3
          ? `${ctx.fmtSeconds(item.stddev_ms / 1000, 2)} s`
          : "–";
        return `<tr class="clickable" data-session-id="${ctx.escapeHtml(item.id)}" title="Session im Debrief öffnen">
          <td>${ctx.escapeHtml(ctx.dateLabel(item.started_at))}</td>
          <td>${ctx.escapeHtml(item.track || "–")}</td>
          <td>${ctx.escapeHtml(item.car || "–")}${item.car_class ? ` <span class="badge">${ctx.escapeHtml(item.car_class)}</span>` : ""}</td>
          <td>${ctx.escapeHtml(ctx.sessionTypeLabel(item.session_type))}</td>
          <td>${item.valid_count} / ${item.lap_count}</td>
          <td>${ctx.fmtTime(item.best_lap_ms)}</td>
          <td>${deltaHtml}</td>
          <td>${spread}</td>
        </tr>`;
      }).join("") || `<tr><td colspan="8" class="muted">Keine Sessions.</td></tr>`;

      el.innerHTML = `
        <div class="kpis">
          <div class="kpi accent"><div class="label">Schnellste Runde</div>
            <div class="value">${fastest ? ctx.fmtTime(fastest.lap_time_ms) : "–"}</div>
            <div class="sub">${fastest ? `${ctx.escapeHtml(fastest.track || "–")} · ${ctx.escapeHtml(fastest.car || "–")}` : "noch keine gültige Runde"}</div></div>
          <div class="kpi"><div class="label">Sessions</div><div class="value">${totals.sessions}</div>
            <div class="sub">${totals.tracks} Strecken · ${totals.cars} Autos</div></div>
          <div class="kpi"><div class="label">Runden</div><div class="value">${totals.laps}</div>
            <div class="sub">${totals.valid_laps} gültig</div></div>
          <div class="kpi"><div class="label">Fahrzeit</div>
            <div class="value">${hoursText(totals.driving_time_ms)} <small style="font-size:13px;color:var(--muted)">h</small></div>
            <div class="sub">reine Fahrzeit</div></div>
          <div class="kpi"><div class="label">Distanz</div>
            <div class="value">${Number(totals.distance_km || 0).toFixed(1)} <small style="font-size:13px;color:var(--muted)">km</small></div>
            <div class="sub">zurückgelegt</div></div>
          <div class="kpi"><div class="label">Bestzeiten</div><div class="value">${totals.personal_bests}</div>
            <div class="sub">Strecke + Auto</div></div>
        </div>

        <div class="card">
          <h3>Bestzeiten <span class="note">Persönliche Bestzeit je Strecke und Auto · Potenzial = Abstand zur theoretischen Bestzeit</span></h3>
          <div class="table-wrap"><table>
            <thead><tr><th>Strecke</th><th>Auto</th><th>Bestzeit</th><th>Potenzial</th><th>Runden</th><th>Datum</th><th></th></tr></thead>
            <tbody>${pbRows}</tbody>
          </table></div>
        </div>

        <div class="career-grid">
          <div class="card chart-card">
            <h3>Formkurve
              <span class="legend">
                <span><span class="sw" style="background:${ctx.palette.lime}"></span>Bestzeit je Session</span>
                <span><span class="sw" style="background:${ctx.palette.amber}"></span>Bestzeit (PB)</span>
              </span>
            </h3>
            ${groupOptions ? `<div class="field" style="margin-bottom:12px"><label for="k-group">Strecke & Auto</label>
              <select id="k-group">${groupOptions}</select></div>` : ""}
            <canvas id="k-form" class="chart" style="height:210px"></canvas>
            <div class="note" id="k-form-note" style="margin-top:8px">${ctx.escapeHtml(formNote)}</div>
          </div>
          <div class="card">
            <h3>Meistgenutzt</h3>
            <div class="usage-title">Autos</div>
            ${usageHtml(data.cars || [], ctx)}
            <div class="usage-title" style="margin-top:16px">Strecken</div>
            ${usageHtml(data.tracks || [], ctx)}
          </div>
        </div>

        <div class="card">
          <h3>Session-Verlauf <span class="note">Zeile anklicken öffnet die Session im Debrief · Abstand zur persönlichen Bestzeit</span></h3>
          <div class="table-wrap"><table>
            <thead><tr><th>Datum</th><th>Strecke</th><th>Auto</th><th>Typ</th><th>Runden</th><th>Bestzeit</th><th>Zur PB</th><th>Konstanz</th></tr></thead>
            <tbody>${recentRows}</tbody>
          </table></div>
        </div>`;

      // -- form chart -----------------------------------------------------
      const formCanvas = el.querySelector("#k-form");
      const formSelect = el.querySelector("#k-group");
      const formNoteNode = el.querySelector("#k-form-note");
      function drawForm() {
        if (!formCanvas || !formCanvas.isConnected || !selectedGroup) return;
        const form = selectedGroup.form;
        const xs = form.map((_, index) => index);
        const ys = form.map((item) => item.best_lap_ms / 1000);
        const pbS = selectedGroup.best_lap_ms / 1000;
        const min = Math.min(...ys, pbS);
        const max = Math.max(...ys, pbS);
        const pad = Math.max((max - min) * 0.25, 0.3);
        const tickStep = Math.max(1, Math.ceil(xs.length / 10));
        const xTicks = xs.filter((index) => index % tickStep === 0 || index === xs.length - 1);
        const xTicksSafe = selectedGroup.form.length === 1 ? xs : xTicks;
        const nearestTick = (value) => Math.min(Math.max(Math.round(value), 0), form.length - 1);
        ctx.drawChart(formCanvas, {
          xMin: Math.min(...xs) - 0.4,
          xMax: Math.max(...xs) + 0.4,
          xTicks: xTicksSafe,
          formatX: (value) => shortDate(form[nearestTick(value)].started_at),
          yMin: min - pad,
          yMax: max + pad,
          formatY: (value) => value.toFixed(1),
          refLines: [{ y: pbS, color: "rgba(255,196,107,0.55)", dash: [5, 4] }],
          series: [{
            xs,
            ys,
            color: ctx.palette.lime,
            width: 2,
            marker: true,
            fill: "rgba(39,232,141,0.10)",
            fillBase: min - pad,
          }],
        });
      }
      if (formSelect) {
        formSelect.addEventListener("change", () => {
          selectedGroup = formGroups[Number(formSelect.value)] || null;
          if (!selectedGroup) return;
          const form = selectedGroup.form;
          let note = "";
          if (form.length === 1) {
            note = `Erst eine Session mit gültigen Runden (${ctx.fmtTime(selectedGroup.best_lap_ms)}) – weitere Sessions zeigen die Formkurve.`;
          } else {
            const gain = form[0].best_lap_ms - selectedGroup.best_lap_ms;
            note = `${form.length} Sessions · PB ${ctx.fmtTime(selectedGroup.best_lap_ms)}` +
              (gain > 0 ? ` · seit der ersten Session ${ctx.fmtDeltaMs(gain)} s schneller` : " · Bestzeit aus der ersten Session") + ".";
          }
          if (formNoteNode) formNoteNode.textContent = note;
          drawForm();
        });
      }

      // -- open sessions --------------------------------------------------
      for (const button of el.querySelectorAll("button[data-session]")) {
        button.addEventListener("click", () => ctx.openSession(button.dataset.session, button.dataset.tab || "debrief"));
      }
      for (const row of el.querySelectorAll("tr[data-session-id]")) {
        row.addEventListener("click", () => ctx.openSession(row.dataset.sessionId, "debrief"));
      }

      ctx.onResize(drawForm);
      requestAnimationFrame(drawForm);
    },
  });
})();
