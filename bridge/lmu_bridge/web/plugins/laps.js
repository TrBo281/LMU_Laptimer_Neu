/* Rundenzeit tab: lap times, deltas, sectors, theoretical best, consistency. */
(() => {
  "use strict";
  const D = window.Dashboard;

  window.Dashboard.register({
    id: "laps",
    async mount(el, ctx) {
      const sessionId = ctx.state.sessionId;
      const data = await ctx.api(`/api/laps/evaluation?session=${encodeURIComponent(sessionId)}`);
      if (ctx.stale()) return;
      const { laps } = data;

      if (!laps.length) {
        el.innerHTML = `<div class="empty"><strong>Noch keine Runde in dieser Session</strong>
          Die erste Runde erscheint, sobald du die Ziellinie überfährst.</div>`;
        return;
      }

      const bestMs = data.best_lap_ms;
      const rows = laps.map((lap) => {
        const deltaMs = lap.delta_to_best_ms;
        const barWidth = bestMs && deltaMs != null ? Math.min(90, Math.max(0, (deltaMs / 1000) * 40)) : 0;
        const classes = [lap.is_best ? "best" : "", lap.valid ? "" : "invalid", "clickable"].filter(Boolean).join(" ");
        const status = lap.valid
          ? `<span class="badge ok">Gültig</span>`
          : `<span class="badge bad">${ctx.escapeHtml(ctx.reasonLabels(lap.invalid_reasons) || "Ungültig")}</span>`;
        return `<tr class="${classes}" data-lap-id="${ctx.escapeHtml(lap.id)}" title="Für Telemetrie-Vergleich wählen">
          <td>${lap.lap_number}</td>
          <td>${ctx.fmtTime(lap.lap_time_ms)}</td>
          <td class="${ctx.deltaMsClass(deltaMs)}">${lap.is_best ? "Bestzeit" : ctx.fmtDeltaMs(deltaMs)}
            ${barWidth > 1 ? `<span class="bar" style="width:${barWidth}px"></span>` : ""}</td>
          <td>${lap.sector1_ms ? ctx.fmtSeconds(lap.sector1_ms / 1000) : "–"}</td>
          <td>${lap.sector2_ms ? ctx.fmtSeconds(lap.sector2_ms / 1000) : "–"}</td>
          <td>${lap.sector3_ms ? ctx.fmtSeconds(lap.sector3_ms / 1000) : "–"}</td>
          <td>${status}</td>
          <td>${lap.top_speed_kmh != null ? lap.top_speed_kmh.toFixed(1) : "–"}</td>
          <td>${lap.fuel_used_l != null ? lap.fuel_used_l.toFixed(2) : "–"}</td>
        </tr>`;
      }).join("");

      const bestText = data.best_lap_ms ? ctx.fmtTime(data.best_lap_ms) : "–";
      const theoretical = data.theoretical_best_ms;
      const theoreticalSub = theoretical && bestMs ? `Potenzial ${ctx.fmtDeltaMs(theoretical - bestMs)} s` : "Besten Sektoren";
      const avg = data.average_ms ? ctx.fmtTime(data.average_ms) : "–";
      const stddev = data.stddev_ms != null ? `${ctx.fmtSeconds(data.stddev_ms / 1000)} s` : "–";

      el.innerHTML = `
        <div class="kpis">
          <div class="kpi accent"><div class="label">Bestzeit</div><div class="value">${bestText}</div>
            <div class="sub">${data.valid_count} gültige von ${data.lap_count} Runden</div></div>
          <div class="kpi"><div class="label">Theoretische Bestzeit</div>
            <div class="value">${theoretical ? ctx.fmtTime(theoretical) : "–"}</div>
            <div class="sub">${theoreticalSub}</div></div>
          <div class="kpi"><div class="label">Durchschnitt</div><div class="value">${avg}</div>
            <div class="sub">gültige Runden</div></div>
          <div class="kpi"><div class="label">Konstanz</div><div class="value">${stddev}</div>
            <div class="sub">Standardabweichung</div></div>
        </div>

        <div class="card chart-card">
          <h3>Rundenzeiten-Verlauf <span class="legend"><span><span class="sw" style="background:${ctx.palette.lime}"></span>Rundenzeit (s)</span></span></h3>
          <canvas id="lap-chart" class="chart" style="height:200px"></canvas>
        </div>

        <div class="card">
          <h3>Alle Runden <span class="note">Zeile anklicken, um sie in der Telemetrie zu vergleichen</span></h3>
          <div class="table-wrap"><table>
            <thead><tr>
              <th>Runde</th><th>Zeit</th><th>Abstand</th><th>S1 (s)</th><th>S2 (s)</th><th>S3 (s)</th>
              <th>Status</th><th>Top-Speed (km/h)</th><th>Kraftstoff (l)</th>
            </tr></thead>
            <tbody>${rows}</tbody>
          </table></div>
        </div>`;

      const lapRows = el.querySelectorAll("tbody tr[data-lap-id]");
      for (const row of lapRows) {
        row.addEventListener("click", () => {
          ctx.state.refLapId = null;
          ctx.openTelemetry(row.dataset.lapId);
        });
      }

      const canvas = el.querySelector("#lap-chart");
      const timed = laps.filter((lap) => lap.lap_time_ms > 0);
      const xs = timed.map((lap) => lap.lap_number);
      const ys = timed.map((lap) => lap.lap_time_ms / 1000);
      const min = Math.min(...ys);
      const max = Math.max(...ys);
      const pad = Math.max((max - min) * 0.25, 0.4);
      const tickStep = Math.max(1, Math.ceil(xs.length / 10));
      const xTicks = xs.filter((_, index) => index % tickStep === 0);

      const draw = () => {
        if (!canvas.isConnected) return;
        ctx.drawChart(canvas, {
          xMin: Math.min(...xs) - 0.5,
          xMax: Math.max(...xs) + 0.5,
          xTicks,
          formatX: (value) => `Runde ${Math.round(value)}`,
          yMin: min - pad,
          yMax: max + pad,
          formatY: (value) => value.toFixed(1),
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
      };
      ctx.onResize(draw);
      requestAnimationFrame(draw);
    },
  });
})();
