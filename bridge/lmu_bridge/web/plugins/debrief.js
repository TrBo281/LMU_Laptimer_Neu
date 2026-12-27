/* Debrief tab: biggest time losses with tips, track map, sector matrix, pace and report. */
(() => {
  "use strict";

  window.Dashboard.register({
    id: "debrief",
    group: "analysis",
    async mount(el, ctx) {
      const sessionId = ctx.state.sessionId;
      const data = await ctx.api(`/api/debrief/session/${encodeURIComponent(sessionId)}`);
      if (ctx.stale()) return;
      if (!data || !data.available) {
        el.innerHTML = `<div class="empty"><strong>Noch keine Runden für den Debrief</strong>
          Fahre eine Runde, dann analysiert die Bridge Zeitverluste, Sektoren, Reifen und Rhythmus.</div>`;
        return;
      }

      const s = data.summary || {};
      const best = data.best || {};
      const tyre = s.tyre || { has_data: false };
      const segments = Array.isArray(data.segments) ? data.segments : [];
      const lossIndexes = Array.isArray(data.top_losses) ? data.top_losses : [];
      const byIndex = new Map(segments.map((segment) => [segment.index, segment]));
      const lossSegments = lossIndexes.map((index) => byIndex.get(index)).filter(Boolean);
      const strength = data.strength != null ? byIndex.get(data.strength) : null;
      const matrix = data.sector_matrix || { sectors: [], laps: [] };
      const comparedLaps = Number(s.compared_laps) || 0;

      // -- KPI row --------------------------------------------------------
      const potentialText = s.potential_ms != null ? `${ctx.fmtDelta(s.potential_ms / 1000, 3)} s` : "–";
      const consistencyText = s.consistency && s.stddev_ms != null ? `${ctx.fmtSeconds(s.stddev_ms / 1000, 2)} s` : "–";
      const consistencySub = s.consistency ? s.consistency.label : "mindestens 3 gültige Runden";
      const rhythmText = s.best_3lap_avg_ms ? ctx.fmtTime(s.best_3lap_avg_ms) : "–";
      const tyreSub = tyre.has_data
        ? `aktuell ${Number(tyre.wear_now_pct).toFixed(0)} %` +
          (tyre.wear_per_lap_pct != null ? ` · ${Number(tyre.wear_per_lap_pct).toFixed(2)} % je Runde` : "")
        : "keine Reifendaten";
      const tyreValue = tyre.has_data && tyre.laps_left != null ? `~${Math.round(tyre.laps_left)}` : "–";
      const fuelValue = s.fuel_avg_l != null ? `${Number(s.fuel_avg_l).toFixed(2)}` : "–";

      // -- insights (losses and strength) ---------------------------------
      const lossHtml = lossSegments.length
        ? lossSegments.map((segment, position) => `
            <button type="button" class="insight" data-seg="${segment.index}" title="Abschnitt auf der Karte markieren">
              <span class="rank">${position + 1}</span>
              <span class="insight-body">
                <span class="head">
                  <span class="title">Abschnitt ${segment.index} · ${Math.round(segment.start_m)}–${Math.round(segment.end_m)} m</span>
                  <span class="badge bad">Ø ${ctx.fmtDelta(segment.avg_loss_s)} s</span>
                </span>
                <span class="tip">${ctx.escapeHtml(segment.tip)}</span>
                <span class="note">${segment.losses} von ${segment.lap_count} Vergleichsrunden verlieren hier${segment.max_loss_s > 0 ? ` · bis ${ctx.fmtDelta(segment.max_loss_s)} s` : ""}</span>
              </span>
            </button>`).join("")
        : `<div class="notice ${comparedLaps ? "ok" : "info"}"><div>
            <strong>${comparedLaps ? "Keine größeren Zeitverluste." : "Nur eine Runde mit Telemetrie."}</strong>
            ${comparedLaps
              ? " Alle Abschnitte liegen im Schnitt dicht an der Bestrunde."
              : " Fahre mehr Runden, um Abschnitte und Kurven zu vergleichen."}</div></div>`;

      let strengthHtml = "";
      if (strength) {
        strengthHtml = `<div class="insight strength">
          <span class="rank">★</span>
          <span class="insight-body">
            <span class="head">
              <span class="title">Stärke · Abschnitt ${strength.index} · ${Math.round(strength.start_m)}–${Math.round(strength.end_m)} m</span>
              <span class="badge ok">Ø ${ctx.fmtDelta(strength.avg_loss_s)} s</span>
            </span>
            <span class="tip">Im Schnitt ${ctx.fmtSeconds(Math.abs(strength.avg_loss_s))} s schneller als die Bestrunde.</span>
          </span>
        </div>`;
      }

      // -- sector matrix --------------------------------------------------
      const sectorHeads = (matrix.sectors || []).map((sector) =>
        `<th>S${sector.index}${sector.best_ms ? `<span class="th-sub">Best ${ctx.fmtSeconds(sector.best_ms / 1000)}${sector.best_lap ? ` · R ${sector.best_lap}` : ""}</span>` : ""}</th>`
      ).join("");
      const matrixRows = (matrix.laps || []).map((lap) => {
        const cells = (lap.sectors || []).map((cell) => {
          if (cell.ms == null) {
            return `<td><span class="sec-cell none"><span class="ms">–</span><span class="d">–</span></span></td>`;
          }
          const delta = cell.delta_ms;
          const deltaText = delta == null ? "–" : delta <= 0 ? "Bestwert" : `+${ctx.fmtSeconds(delta / 1000)}`;
          return `<td><span class="sec-cell ${cell.state}"><span class="ms">${ctx.fmtSeconds(cell.ms / 1000)}</span><span class="d">${deltaText}</span></span></td>`;
        }).join("");
        const classes = [lap.is_best ? "best" : "", lap.valid ? "" : "invalid", lap.lap_id ? "clickable" : ""].filter(Boolean).join(" ");
        const gapText = lap.delta_to_best_ms == null || lap.delta_to_best_ms === 0 ? "–" : ctx.fmtDeltaMs(lap.delta_to_best_ms);
        return `<tr class="${classes}"${lap.lap_id ? ` data-lap-id="${ctx.escapeHtml(lap.lap_id)}" title="Für Telemetrie öffnen"` : ""}>
          <td>${lap.lap_number}${lap.is_best ? ` <span class="badge ok">Bestzeit</span>` : ""}</td>
          <td>${ctx.fmtTime(lap.lap_time_ms)}</td>
          <td class="${ctx.deltaMsClass(lap.delta_to_best_ms)}">${gapText}</td>
          ${cells}
          <td>${lap.valid ? `<span class="badge ok">Gültig</span>` : `<span class="badge bad">Ungültig</span>`}</td>
        </tr>`;
      }).join("") || `<tr><td colspan="8" class="muted">Keine Runden</td></tr>`;

      el.innerHTML = `
        <div class="kpis">
          <div class="kpi accent"><div class="label">Bestzeit</div><div class="value">${ctx.fmtTime(s.best_lap_ms)}</div>
            <div class="sub">Runde ${best.lap_number ?? "–"} · ${s.valid_count ?? 0} gültige von ${s.lap_count ?? 0} Runden</div></div>
          <div class="kpi"><div class="label">Potenzial</div><div class="value">${potentialText}</div>
            <div class="sub">Theoretische Bestzeit ${ctx.fmtTime(s.theoretical_best_ms)}</div></div>
          <div class="kpi"><div class="label">Rennrhythmus</div><div class="value">${rhythmText}</div>
            <div class="sub">bester 3-Runden-Schnitt</div></div>
          <div class="kpi"><div class="label">Konstanz</div><div class="value">${consistencyText}</div>
            <div class="sub">${ctx.escapeHtml(consistencySub)}</div></div>
          <div class="kpi"><div class="label">Reifenprognose</div>
            <div class="value">${tyreValue}${tyre.has_data && tyre.laps_left != null ? ` <small style="font-size:13px;color:var(--muted)">Runden</small>` : ""}</div>
            <div class="sub">${ctx.escapeHtml(tyreSub)}</div></div>
          <div class="kpi"><div class="label">Verbrauch Ø</div>
            <div class="value">${fuelValue}${s.fuel_avg_l != null ? ` <small style="font-size:13px;color:var(--muted)">l/Runde</small>` : ""}</div>
            <div class="sub">${Number(s.distance_km || 0).toFixed(1)} km gefahren</div></div>
        </div>

        <div class="debrief-grid">
          <div class="card">
            <h3>Baustellen <span class="note">Klick markiert den Abschnitt auf der Karte</span></h3>
            <div class="insight-list" id="d-losses">${lossHtml}</div>
            ${strengthHtml ? `<div class="insight-list" style="margin-top:12px">${strengthHtml}</div>` : ""}
          </div>
          <div class="card map-card">
            <h3>Streckenkarte
              <span class="legend">
                <span><span class="sw" style="background:${ctx.palette.red}"></span>Zeitverlust</span>
                <span><span class="sw" style="background:${ctx.palette.lime}"></span>Gewinn</span>
                <span><span class="sw" style="background:${ctx.palette.muted}"></span>neutral</span>
              </span>
            </h3>
            <canvas id="d-map" class="chart debrief-map"></canvas>
            <div class="notice hidden" id="d-map-empty">
              <div><strong>Keine Streckenkarte für diese Session.</strong>
                Diese Session enthält keine Positionsdaten. Neue Aufzeichnungen speichern die Position automatisch.</div>
            </div>
            <div class="note" style="margin-top:10px">Farbe = durchschnittlicher Zeitverlust pro Abschnitt gegenüber der Bestrunde.</div>
          </div>
        </div>

        <div class="card">
          <h3>Sektor-Matrix <span class="note">Zeile anklicken öffnet die Runde in der Telemetrie · Grün = Sektor-Bestwert</span></h3>
          <div class="table-wrap"><table class="sector-matrix">
            <thead><tr><th>Runde</th><th>Zeit</th><th>Abstand</th>${sectorHeads}<th>Status</th></tr></thead>
            <tbody id="d-matrix">${matrixRows}</tbody>
          </table></div>
        </div>

        <div class="chart-grid">
          <div class="card chart-card">
            <h3>Rundenzeiten & Rhythmus
              <span class="legend">
                <span><span class="sw" style="background:${ctx.palette.lime}"></span>Runde gültig</span>
                <span><span class="sw" style="background:${ctx.palette.red}"></span>Runde ungültig</span>
                <span><span class="sw" style="background:${ctx.palette.amber}"></span>3-Runden-Schnitt</span>
              </span>
            </h3>
            <canvas id="d-pace" class="chart" style="height:210px"></canvas>
          </div>
          <div class="card">
            <h3>Rennbericht <span class="note">automatisch aus den Runden erzeugt</span></h3>
            <ul class="report-list">${(data.report || []).map((line) => `<li>${ctx.escapeHtml(line)}</li>`).join("")}</ul>
          </div>
        </div>`;

      // -- map ------------------------------------------------------------
      const mapCanvas = el.querySelector("#d-map");
      const mapEmpty = el.querySelector("#d-map-empty");
      let selectedSegment = null;

      function drawMap() {
        if (!mapCanvas) return;
        const map = data.map;
        if (!map || !Array.isArray(map.x) || map.x.length < 10) {
          mapCanvas.classList.add("hidden");
          mapEmpty.classList.remove("hidden");
          return;
        }
        mapCanvas.classList.remove("hidden");
        mapEmpty.classList.add("hidden");

        const dpr = window.devicePixelRatio || 1;
        const rect = mapCanvas.getBoundingClientRect();
        const width = Math.max(260, Math.round(rect.width));
        const height = Math.max(180, Math.round(rect.height));
        if (mapCanvas.width !== Math.round(width * dpr) || mapCanvas.height !== Math.round(height * dpr)) {
          mapCanvas.width = Math.round(width * dpr);
          mapCanvas.height = Math.round(height * dpr);
        }
        const g = mapCanvas.getContext("2d");
        g.setTransform(dpr, 0, 0, dpr, 0, 0);
        g.clearRect(0, 0, width, height);

        const n = Math.min(map.x.length, map.z.length, map.distance_m.length);
        if (n < 10) return;
        const xs = map.x.slice(0, n);
        const zs = map.z.slice(0, n);
        const ds = map.distance_m.slice(0, n);
        const minX = Math.min(...xs);
        const maxX = Math.max(...xs);
        const minZ = Math.min(...zs);
        const maxZ = Math.max(...zs);
        const pad = 28;
        const spanX = Math.max(maxX - minX, 1);
        const spanZ = Math.max(maxZ - minZ, 1);
        const scale = Math.min((width - 2 * pad) / spanX, (height - 2 * pad) / spanZ);
        const offX = (width - spanX * scale) / 2;
        const offY = (height - spanZ * scale) / 2;
        const project = (x, z) => [offX + (x - minX) * scale, height - offY - (z - minZ) * scale];

        g.strokeStyle = "rgba(255,255,255,0.04)";
        g.lineWidth = 1;
        for (let x = 40; x < width; x += 60) { g.beginPath(); g.moveTo(x, 10); g.lineTo(x, height - 10); g.stroke(); }
        for (let y = 40; y < height; y += 60) { g.beginPath(); g.moveTo(10, y); g.lineTo(width - 10, y); g.stroke(); }

        const firstSeg = segments.length ? segments[0] : null;
        const lastSeg = segments.length ? segments[segments.length - 1] : null;
        const trackSpan = firstSeg && lastSeg ? Math.max(lastSeg.end_m - firstSeg.start_m, 1) : 1;
        const segLength = segments.length ? trackSpan / segments.length : 0;
        function segmentAt(distance) {
          if (!segments.length || !firstSeg) return null;
          const index = Math.floor((distance - firstSeg.start_m) / segLength);
          return segments[Math.max(0, Math.min(segments.length - 1, index))];
        }
        function styleFor(segment) {
          if (!segment) return { stroke: "rgba(160,170,185,0.65)", width: 2.4 };
          const loss = segment.avg_loss_s;
          if (loss >= 0.02) {
            const amount = Math.min(1, loss / 0.35);
            return { stroke: `rgba(255,90,114,${(0.45 + 0.5 * amount).toFixed(3)})`, width: 3.2 + amount };
          }
          if (loss <= -0.02) {
            const amount = Math.min(1, Math.abs(loss) / 0.2);
            return { stroke: `rgba(39,232,141,${(0.5 + 0.45 * amount).toFixed(3)})`, width: 3.2 };
          }
          return { stroke: "rgba(160,170,185,0.6)", width: 2.2 };
        }

        g.lineCap = "round";
        g.lineJoin = "round";
        // dark underlay keeps the colored line readable
        g.strokeStyle = "rgba(0,0,0,0.6)";
        g.lineWidth = 7;
        g.beginPath();
        for (let i = 0; i < n; i++) {
          const [px, py] = project(xs[i], zs[i]);
          if (i === 0) g.moveTo(px, py); else g.lineTo(px, py);
        }
        g.stroke();

        for (let i = 0; i < n - 1; i++) {
          const mid = (ds[i] + ds[i + 1]) / 2;
          const segment = segmentAt(mid);
          const style = styleFor(segment);
          const isSelected = selectedSegment != null && segment && segment.index === selectedSegment;
          const [x0, y0] = project(xs[i], zs[i]);
          const [x1, y1] = project(xs[i + 1], zs[i + 1]);
          g.strokeStyle = isSelected ? "#ffffff" : style.stroke;
          g.lineWidth = isSelected ? style.width + 2.6 : style.width;
          g.beginPath();
          g.moveTo(x0, y0);
          g.lineTo(x1, y1);
          g.stroke();
        }

        // start / finish marker
        const [sx, sy] = project(xs[0], zs[0]);
        g.fillStyle = "#ffffff";
        g.strokeStyle = "#000000";
        g.lineWidth = 2;
        g.beginPath();
        g.rect(sx - 4, sy - 4, 8, 8);
        g.fill();
        g.stroke();

        // label for the marked section
        if (selectedSegment != null) {
          const segment = byIndex.get(selectedSegment);
          if (segment) {
            const midDist = Math.min(lastSeg.end_m - 0.01, (segment.start_m + segment.end_m) / 2);
            let nearest = 0;
            let nearestDiff = Infinity;
            for (let i = 0; i < n; i++) {
              const diff = Math.abs(ds[i] - midDist);
              if (diff < nearestDiff) { nearestDiff = diff; nearest = i; }
            }
            const [lx, ly] = project(xs[nearest], zs[nearest]);
            const label = `A${segment.index}`;
            const bw = 34;
            const bh = 20;
            const cx = Math.min(Math.max(lx, bw / 2 + 4), width - bw / 2 - 4);
            const cy = Math.min(Math.max(ly - 20, bh / 2 + 4), height - bh / 2 - 4);
            g.font = '700 11px "Satoshi", "Segoe UI", sans-serif';
            g.textAlign = "center";
            g.textBaseline = "middle";
            g.fillStyle = "rgba(255,255,255,0.95)";
            g.strokeStyle = "rgba(0,0,0,0.9)";
            g.lineWidth = 1.4;
            g.beginPath();
            g.rect(cx - bw / 2, cy - bh / 2, bw, bh);
            g.fill();
            g.stroke();
            g.fillStyle = "#000000";
            g.fillText(label, cx, cy + 0.5);
          }
        }
      }

      for (const button of el.querySelectorAll(".insight[data-seg]")) {
        button.addEventListener("click", () => {
          const index = Number(button.dataset.seg);
          selectedSegment = selectedSegment === index ? null : index;
          for (const other of el.querySelectorAll(".insight[data-seg]")) {
            other.classList.toggle("active", Number(other.dataset.seg) === selectedSegment);
          }
          drawMap();
        });
      }

      // -- pace chart -----------------------------------------------------
      const paceCanvas = el.querySelector("#d-pace");
      const pace = Array.isArray(data.pace) ? data.pace : [];
      const paced = pace.filter((item) => item.lap_time_ms > 0);
      function drawPace() {
        if (!paceCanvas || !paceCanvas.isConnected || !paced.length) return;
        const xs = paced.map((item) => item.lap_number);
        const validYs = paced.map((item) => (item.valid ? item.lap_time_ms / 1000 : null));
        const invalidYs = paced.map((item) => (item.valid ? null : item.lap_time_ms / 1000));
        const rollingYs = paced.map((item) => (item.rolling3_ms ? item.rolling3_ms / 1000 : null));
        const times = paced.map((item) => item.lap_time_ms / 1000).concat(paced.filter((item) => item.rolling3_ms).map((item) => item.rolling3_ms / 1000));
        const min = Math.min(...times);
        const max = Math.max(...times);
        const pad = Math.max((max - min) * 0.25, 0.4);
        const tickStep = Math.max(1, Math.ceil(xs.length / 10));
        const xTicks = xs.filter((_, index) => index % tickStep === 0 || index === xs.length - 1);
        ctx.drawChart(paceCanvas, {
          xMin: Math.min(...xs) - 0.5,
          xMax: Math.max(...xs) + 0.5,
          xTicks,
          formatX: (value) => `R ${Math.round(value)}`,
          yMin: min - pad,
          yMax: max + pad,
          formatY: (value) => value.toFixed(1),
          series: [
            { xs, ys: validYs, color: ctx.palette.lime, width: 2, marker: true, fill: "rgba(39,232,141,0.10)", fillBase: min - pad },
            { xs, ys: invalidYs, color: ctx.palette.red, width: 1.2, marker: true },
            { xs, ys: rollingYs, color: ctx.palette.amber, width: 1.8 },
          ],
        });
      }

      // -- table links ----------------------------------------------------
      for (const row of el.querySelectorAll("#d-matrix tr[data-lap-id]")) {
        row.addEventListener("click", () => ctx.openTelemetry(row.dataset.lapId));
      }

      ctx.onResize(() => { drawMap(); drawPace(); });
      requestAnimationFrame(() => { drawMap(); drawPace(); });
    },
  });
})();
