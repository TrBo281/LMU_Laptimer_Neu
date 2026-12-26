/* Telemetrie tab: compare two laps, track map, brake/throttle graphs, segments, braking zones. */
(() => {
  "use strict";
  const D = window.Dashboard;

  window.Dashboard.register({
    id: "telemetry",
    async mount(el, ctx) {
      const sessionId = ctx.state.sessionId;
      const [detail, bests] = await Promise.all([
        ctx.api(`/api/sessions/${encodeURIComponent(sessionId)}`),
        ctx.api(`/api/telemetry/bests?session=${encodeURIComponent(sessionId)}`).catch(() => null),
      ]);
      if (ctx.stale()) return;
      const laps = (detail.laps || []).filter((lap) => lap.sample_count > 0);

      if (laps.length < 1) {
        el.innerHTML = `<div class="empty"><strong>Noch keine Telemetrie vorhanden</strong>
          Fahre eine Runde, um Gas-, Brems- und Speed-Graphen zu sehen.</div>`;
        return;
      }

      const usable = laps.filter((lap) => lap.valid && !lap.out_lap && lap.lap_time_ms > 0);
      const ordered = [...(usable.length ? usable : laps)].sort((a, b) => (a.lap_time_ms || 0) - (b.lap_time_ms || 0));
      const byId = new Map(laps.map((lap) => [lap.id, lap]));
      const options = [...ordered, ...laps.filter((lap) => !ordered.includes(lap))];
      const records = [];
      if (bests) {
        for (const entry of [bests.class_best, bests.car_best]) {
          if (entry && entry.value) records.push(entry);
        }
      }
      const recordLabel = (entry) => {
        const time = ctx.fmtTime(entry.lap_time_ms);
        const where = entry.session_id === sessionId ? "diese Session" : ctx.dateLabel(entry.started_at);
        if (entry.kind === "class") {
          return `Klasse ${entry.car_class || "–"} · ${time} · ${entry.car || "?"} · ${where}`;
        }
        return `Eigenes Auto ${entry.car || "–"} · ${time} · ${where}`;
      };
      const optionHtml = (selected) => {
        const groups = [];
        if (records.length) {
          groups.push(`<optgroup label="Schnellste Runden · alle Sessions">${records.map((entry) =>
            `<option value="${ctx.escapeHtml(entry.value)}" data-session="${ctx.escapeHtml(entry.session_id)}" data-lap="${ctx.escapeHtml(entry.lap_id)}" ${entry.value === selected ? "selected" : ""}>${ctx.escapeHtml(recordLabel(entry))}</option>`
          ).join("")}</optgroup>`);
        }
        groups.push(`<optgroup label="Diese Session">${options.map((lap) =>
          `<option value="${ctx.escapeHtml(lap.id)}" data-session="${ctx.escapeHtml(sessionId)}" data-lap="${ctx.escapeHtml(lap.id)}" ${lap.id === selected ? "selected" : ""}>${ctx.escapeHtml(ctx.lapLabel(lap))}</option>`
        ).join("")}</optgroup>`);
        return groups.join("");
      };

      const validKeys = new Set([...options.map((lap) => lap.id), ...records.map((entry) => entry.value)]);
      let refId = ctx.state.refLapId && validKeys.has(ctx.state.refLapId) ? ctx.state.refLapId : ordered[0].id;
      let targetId = ctx.state.lapId && validKeys.has(ctx.state.lapId) ? ctx.state.lapId : (ordered[1] || ordered[0]).id;
      ctx.state.refLapId = refId;
      ctx.state.lapId = targetId;

      el.innerHTML = `
        <div class="card toolbar">
          <div class="field"><label for="ref-select">Referenzrunde</label>
            <select id="ref-select">${optionHtml(refId)}</select></div>
          <div class="field"><label for="target-select">Vergleichsrunde</label>
            <select id="target-select">${optionHtml(targetId)}</select></div>
          <button id="zoom-reset" class="btn ghost hidden" type="button">Zoom zurücksetzen</button>
          <span class="note" id="one-lap-hint"></span>
        </div>

        <div class="kpis" id="t-kpis"></div>

        <div class="chart-grid">
          <div class="card chart-card map-card span-2">
            <h3>Streckenkarte
              <span class="legend">
                <span><span class="sw" style="background:${ctx.palette.muted}"></span>Referenz</span>
                <span><span class="sw" style="background:linear-gradient(90deg, rgba(39,232,141,0.25), ${ctx.palette.lime})"></span>Gas</span>
                <span><span class="sw" style="background:linear-gradient(90deg, rgba(255,90,114,0.25), ${ctx.palette.red})"></span>Bremse</span>
                <span>Vergleichsrunde · Helligkeit = Stärke · Schilder 300 / 200 / 100 m vor der Bremszone</span>
              </span>
            </h3>
            <canvas id="c-map" class="chart"></canvas>
            <div class="notice hidden" id="map-empty">
              <div><strong>Keine Streckenkarte für diese Session.</strong>
                Diese Session stammt aus einer älteren Version der Bridge und enthält keine Positionsdaten der Runde.
                Neue Aufzeichnungen speichern die Position automatisch, dann erscheint hier die Karte.</div>
            </div>
          </div>
          <div class="card chart-card">
            <h3>Geschwindigkeit (km/h)
              <span class="legend">
                <span><span class="sw" style="background:${ctx.palette.muted}"></span>Referenz</span>
                <span><span class="sw" style="background:${ctx.palette.lime}"></span>Vergleich</span>
              </span>
            </h3>
            <canvas id="c-speed" class="chart"></canvas>
          </div>
          <div class="card chart-card">
            <h3>Delta (s) · Vergleich − Referenz
              <span class="legend">
                <span><span class="sw" style="background:${ctx.palette.amber}"></span>Zeitdifferenz</span>
                <span>oben = langsamer</span>
              </span>
            </h3>
            <canvas id="c-delta" class="chart"></canvas>
          </div>
          <div class="card chart-card span-2">
            <h3>Gas & Bremse (%)
              <span class="legend">
                <span><span class="sw" style="background:${ctx.palette.lime}"></span>Gas Vergleich</span>
                <span><span class="sw" style="background:${ctx.palette.red}"></span>Bremse Vergleich</span>
                <span><span class="sw" style="background:rgba(39,232,141,0.45)"></span>Gas Referenz</span>
                <span><span class="sw" style="background:rgba(255,90,114,0.45)"></span>Bremse Referenz</span>
              </span>
            </h3>
            <canvas id="c-pedals" class="chart tall"></canvas>
          </div>
          <div class="card chart-card span-2">
            <h3>Lenkung (%)
              <span class="legend">
                <span><span class="sw" style="background:${ctx.palette.muted}"></span>Referenz</span>
                <span><span class="sw" style="background:${ctx.palette.violet}"></span>Vergleich</span>
              </span>
            </h3>
            <canvas id="c-steer" class="chart" style="height:150px"></canvas>
          </div>
        </div>

        <div class="chart-grid">
          <div class="card">
            <h3>Segmente <span class="note">Segment anklicken für Zoom</span></h3>
            <div class="table-wrap"><table>
              <thead><tr><th>#</th><th>Von (m)</th><th>Bis (m)</th><th>Referenz (s)</th><th>Vergleich (s)</th><th>Delta (s)</th></tr></thead>
              <tbody id="seg-body"></tbody>
            </table></div>
          </div>
          <div class="card">
            <h3>Bremszonen <span class="note">Zone anklicken für Zoom</span></h3>
            <div class="table-wrap"><table>
              <thead><tr><th>Von–Bis (m)</th><th>Bremsen Ref. (m)</th><th>Bremsen Vergl. (m)</th><th>Δ (m)</th><th>Min-Speed R/V</th><th>Delta (s)</th></tr></thead>
              <tbody id="zone-body"></tbody>
            </table></div>
          </div>
        </div>`;

      const refSelect = el.querySelector("#ref-select");
      const targetSelect = el.querySelector("#target-select");
      const zoomReset = el.querySelector("#zoom-reset");
      const hint = el.querySelector("#one-lap-hint");
      const speedCanvas = el.querySelector("#c-speed");
      const deltaCanvas = el.querySelector("#c-delta");
      const pedalCanvas = el.querySelector("#c-pedals");
      const steerCanvas = el.querySelector("#c-steer");
      const mapCanvas = el.querySelector("#c-map");
      const mapEmpty = el.querySelector("#map-empty");
      const segBody = el.querySelector("#seg-body");
      const zoneBody = el.querySelector("#zone-body");
      const kpis = el.querySelector("#t-kpis");

      let data = null;
      let hoverDistance = null;
      const tooltip = document.getElementById("chart-tip");

      function hideTip() {
        if (tooltip) tooltip.classList.add("hidden");
      }
      function showTip(html, clientX, clientY) {
        if (!tooltip) return;
        tooltip.innerHTML = html;
        tooltip.classList.remove("hidden");
        const rect = tooltip.getBoundingClientRect();
        let left = clientX + 16;
        let top = clientY + 14;
        if (left + rect.width > window.innerWidth - 8) left = clientX - rect.width - 16;
        if (top + rect.height > window.innerHeight - 8) top = clientY - rect.height - 14;
        tooltip.style.left = `${Math.max(8, left)}px`;
        tooltip.style.top = `${Math.max(8, top)}px`;
      }

      const onSelectChange = async () => {
        refId = refSelect.value;
        targetId = targetSelect.value;
        ctx.state.refLapId = refId;
        ctx.state.lapId = targetId;
        ctx.state.zoom = null;
        await load();
      };
      refSelect.addEventListener("change", onSelectChange);
      targetSelect.addEventListener("change", onSelectChange);
      zoomReset.addEventListener("click", () => {
        ctx.state.zoom = null;
        drawAll();
      });

      function range() {
        const xs = data.distance_m;
        const zoom = ctx.state.zoom;
        if (zoom) {
          return { xMin: Math.max(xs[0], zoom.from), xMax: Math.min(xs[xs.length - 1], zoom.to), zoomed: true };
        }
        return { xMin: xs[0], xMax: xs[xs.length - 1], zoomed: false };
      }

      function updateZoomButton() {
        zoomReset.classList.toggle("hidden", !ctx.state.zoom);
      }

      // -- track map --------------------------------------------------------
      function mapPoints(channels) {
        const xs = channels.pos_x || [];
        const zs = channels.pos_z || [];
        const points = [];
        for (let i = 0; i < Math.min(xs.length, zs.length); i++) {
          if (xs[i] != null && zs[i] != null) points.push([xs[i], zs[i], i]);
        }
        return points;
      }

      function nearestIndex(xs, value) {
        let lo = 0;
        let hi = xs.length - 1;
        while (hi - lo > 1) {
          const mid = (lo + hi) >> 1;
          if (xs[mid] <= value) lo = mid;
          else hi = mid;
        }
        return Math.abs(xs[lo] - value) <= Math.abs(xs[hi] - value) ? lo : hi;
      }

      function drawMap() {
        if (!data || !mapCanvas) return;
        const refPts = mapPoints(data.ref_channels);
        const targetPts = mapPoints(data.target_channels);
        const all = [...refPts, ...targetPts];
        if (all.length < 10) {
          mapCanvas.classList.add("hidden");
          mapEmpty.classList.remove("hidden");
          return;
        }
        const minXall = Math.min(...all.map((p) => p[0]));
        const maxXall = Math.max(...all.map((p) => p[0]));
        const minZall = Math.min(...all.map((p) => p[1]));
        const maxZall = Math.max(...all.map((p) => p[1]));
        if (maxXall - minXall < 5 || maxZall - minZall < 5) {
          mapCanvas.classList.add("hidden");
          mapEmpty.classList.remove("hidden");
          return;
        }
        mapCanvas.classList.remove("hidden");
        mapEmpty.classList.add("hidden");

        const dpr = window.devicePixelRatio || 1;
        const rect = mapCanvas.getBoundingClientRect();
        const width = Math.max(260, Math.round(rect.width));
        const height = Math.max(160, Math.round(rect.height));
        if (mapCanvas.width !== Math.round(width * dpr) || mapCanvas.height !== Math.round(height * dpr)) {
          mapCanvas.width = Math.round(width * dpr);
          mapCanvas.height = Math.round(height * dpr);
        }
        const g = mapCanvas.getContext("2d");
        g.setTransform(dpr, 0, 0, dpr, 0, 0);
        g.clearRect(0, 0, width, height);

        const pad = 22;
        const spanX = Math.max(maxXall - minXall, 1);
        const spanZ = Math.max(maxZall - minZall, 1);
        const scale = Math.min((width - 2 * pad) / spanX, (height - 2 * pad) / spanZ);
        const offX = (width - spanX * scale) / 2;
        const offY = (height - spanZ * scale) / 2;
        const project = (x, z) => [
          offX + (x - minXall) * scale,
          height - offY - (z - minZall) * scale,
        ];
        mapCanvas._map = { points: targetPts.length > 10 ? targetPts : refPts, project };

        function strokeLine(points, color, lineWidth, dash) {
          if (!points.length) return;
          g.beginPath();
          let started = false;
          for (const [x, z] of points) {
            const [px, py] = project(x, z);
            if (!started) { g.moveTo(px, py); started = true; }
            else g.lineTo(px, py);
          }
          g.strokeStyle = color;
          g.lineWidth = lineWidth;
          g.setLineDash(dash || []);
          g.lineJoin = "round";
          g.lineCap = "round";
          g.stroke();
          g.setLineDash([]);
        }

        // subtle grid background
        g.strokeStyle = "rgba(255,255,255,0.04)";
        g.lineWidth = 1;
        for (let x = 40; x < width; x += 60) {
          g.beginPath(); g.moveTo(x, 10); g.lineTo(x, height - 10); g.stroke();
        }
        for (let y = 40; y < height; y += 60) {
          g.beginPath(); g.moveTo(10, y); g.lineTo(width - 10, y); g.stroke();
        }

        // reference lap as neutral dashed outline
        strokeLine(refPts, "rgba(160,170,185,0.55)", 2.0, [6, 5]);

        // heatmap of the comparison lap: green = throttle, red = brake, alpha by pedal amount
        const heatPts = targetPts.length > 10 ? targetPts : refPts;
        const heatChannels = targetPts.length > 10 ? data.target_channels : data.ref_channels;
        const heatThrottle = heatChannels.throttle || [];
        const heatBrake = heatChannels.brake || [];
        const heatColor = (throttle, brake) => {
          const thr = throttle == null ? 0 : Math.max(0, Math.min(1, throttle));
          const brk = brake == null ? 0 : Math.max(0, Math.min(1, brake));
          if (brk < 0.06 && thr < 0.06) return "rgba(160,170,185,0.4)";
          if (brk >= thr) return `rgba(255,92,116,${(0.28 + 0.72 * brk).toFixed(3)})`;
          return `rgba(39,232,141,${(0.24 + 0.76 * thr).toFixed(3)})`;
        };
        if (heatPts.length > 1) {
          g.lineCap = "round";
          for (let i = 0; i < heatPts.length - 1; i++) {
            const [ax, az, ai] = heatPts[i];
            const [bx, bz, bi] = heatPts[i + 1];
            const [x0, y0] = project(ax, az);
            const [x1, y1] = project(bx, bz);
            const thr = ((heatThrottle[ai] ?? 0) + (heatThrottle[bi] ?? 0)) / 2;
            const brk = ((heatBrake[ai] ?? 0) + (heatBrake[bi] ?? 0)) / 2;
            // dark underlay keeps the line readable on the black background
            g.strokeStyle = "rgba(0,0,0,0.55)";
            g.lineWidth = 5.2;
            g.beginPath();
            g.moveTo(x0, y0);
            g.lineTo(x1, y1);
            g.stroke();
            g.strokeStyle = heatColor(thr, brk);
            g.lineWidth = 3.2;
            g.beginPath();
            g.moveTo(x0, y0);
            g.lineTo(x1, y1);
            g.stroke();
          }
          g.lineCap = "butt";
        }

        const xs = data.distance_m;
        const trackLength = data.length_m || xs[xs.length - 1] || 0;

        // brake distance boards (300 / 200 / 100 m) ahead of every braking zone
        const signs = [];
        const seen = [];
        const boardPositions = [];
        for (const zone of data.braking_zones || []) {
          const brakeAt = zone.target_brake_point_m ?? zone.ref_brake_point_m;
          if (brakeAt == null) continue;
          for (const offset of [300, 200, 100]) {
            let dist = brakeAt - offset;
            if (trackLength > 0) dist = ((dist % trackLength) + trackLength) % trackLength;
            else if (dist < 0) continue;
            if (seen.some((other) => Math.abs(other - dist) < 20)) continue;
            seen.push(dist);
            signs.push({ dist, offset });
          }
        }
        g.font = '700 9px "Satoshi", "Segoe UI", sans-serif';
        g.textAlign = "center";
        g.textBaseline = "middle";
        for (const sign of signs) {
          const index = nearestIndex(xs, sign.dist);
          const posX = heatChannels.pos_x || [];
          const posZ = heatChannels.pos_z || [];
          const px = posX[index];
          const pz = posZ[index];
          if (px == null || pz == null) continue;
          const [mx, my] = project(px, pz);
          const prevIndex = Math.max(0, index - 1);
          const nextIndex = Math.min(xs.length - 1, index + 1);
          let [tx, ty] = [0, 0];
          if (posX[prevIndex] != null && posZ[prevIndex] != null && posX[nextIndex] != null && posZ[nextIndex] != null) {
            const [ax, ay] = project(posX[prevIndex], posZ[prevIndex]);
            const [bx, by] = project(posX[nextIndex], posZ[nextIndex]);
            tx = bx - ax;
            ty = by - ay;
          }
          const len = Math.hypot(tx, ty) || 1;
          let nx = -ty / len;
          let ny = tx / len;
          if ((mx - width / 2) * nx + (my - height / 2) * ny < 0) { nx = -nx; ny = -ny; }
          const bw = 32;
          const bh = 15;
          const rawX = mx + nx * 19;
          const rawY = my + ny * 19;
          const cx = Math.min(Math.max(rawX, bw / 2 + 3), width - bw / 2 - 3);
          const cy = Math.min(Math.max(rawY, bh / 2 + 3), height - bh / 2 - 3);
          if (boardPositions.some(([bx, by]) => Math.hypot(bx - cx, by - cy) < 22)) continue;
          boardPositions.push([cx, cy]);
          // stem from track to board
          g.strokeStyle = "rgba(255,255,255,0.55)";
          g.lineWidth = 1;
          g.beginPath();
          g.moveTo(mx, my);
          g.lineTo(cx, cy);
          g.stroke();
          g.fillStyle = "rgba(255,255,255,0.95)";
          g.strokeStyle = "rgba(0,0,0,0.9)";
          g.lineWidth = 1.2;
          g.beginPath();
          g.rect(cx - bw / 2, cy - bh / 2, bw, bh);
          g.fill();
          g.stroke();
          g.fillStyle = "#000000";
          g.fillText(`${sign.offset} m`, cx, cy + 0.5);
        }

        // start / finish marker (first valid point)
        const startPoint = heatPts[0];
        if (startPoint) {
          const [sx0, sy0] = project(startPoint[0], startPoint[1]);
          g.fillStyle = "#ffffff";
          g.strokeStyle = "#000000";
          g.lineWidth = 2;
          g.beginPath();
          g.rect(sx0 - 4, sy0 - 4, 8, 8);
          g.fill();
          g.stroke();
        }

        // cursor linked to the charts
        if (hoverDistance != null) {
          const index = nearestIndex(xs, hoverDistance);
          const targetPoint = data.target_channels.pos_x ? [data.target_channels.pos_x[index], data.target_channels.pos_z[index]] : [null, null];
          const refPoint = data.ref_channels.pos_x ? [data.ref_channels.pos_x[index], data.ref_channels.pos_z[index]] : [null, null];
          for (const [point, color] of [[refPoint, ctx.palette.muted], [targetPoint, ctx.palette.lime]]) {
            if (point[0] == null || point[1] == null) continue;
            const [cx, cy] = project(point[0], point[1]);
            g.beginPath();
            g.arc(cx, cy, 5.5, 0, Math.PI * 2);
            g.fillStyle = "rgba(0,0,0,0.85)";
            g.fill();
            g.strokeStyle = color;
            g.lineWidth = 2.4;
            g.stroke();
          }
        }
      }

      function drawAll() {
        if (!data) return;
        const xs = data.distance_m;
        const { xMin, xMax } = range();
        updateZoomButton();
        const ref = data.ref_channels;
        const target = data.target_channels;
        const cross = hoverDistance;

        drawMap();

        const speeds = [...ref.speed_kmh, ...target.speed_kmh].filter((v) => v != null);
        const steerValues = [...ref.steer, ...target.steer].filter((v) => v != null).map((v) => v * 100);
        const steerAbs = Math.max(10, ...steerValues.map((v) => Math.abs(v)));
        const deltaValues = data.delta_s;
        const maxDelta = Math.max(0.1, ...deltaValues.map((v) => Math.abs(v))) * 1.15;

        ctx.drawChart(speedCanvas, {
          xMin, xMax,
          yMin: Math.max(0, Math.floor(Math.min(...speeds) / 20) * 20 - 10),
          yMax: Math.ceil(Math.max(...speeds) / 20) * 20 + 10,
          formatY: (v) => String(Math.round(v)),
          series: [
            { xs, ys: ref.speed_kmh, color: ctx.palette.muted, width: 1.4, dash: [5, 4] },
            { xs, ys: target.speed_kmh, color: ctx.palette.lime, width: 2 },
          ],
          crosshair: cross,
        });

        ctx.drawChart(deltaCanvas, {
          xMin, xMax,
          yMin: -maxDelta,
          yMax: maxDelta,
          formatY: (v) => (v > 0 ? "+" : "") + v.toFixed(2),
          refLines: [{ y: 0, color: "rgba(255,255,255,0.35)" }],
          series: [{
            xs,
            ys: deltaValues,
            color: ctx.palette.amber,
            width: 2,
            fill: "rgba(255,196,107,0.12)",
            fillBase: 0,
          }],
          crosshair: cross,
        });

        ctx.drawChart(pedalCanvas, {
          xMin, xMax,
          yMin: 0,
          yMax: 100,
          yTicks: [0, 25, 50, 75, 100],
          formatY: (v) => String(v),
          series: [
            { xs, ys: ref.throttle.map((v) => (v == null ? null : v * 100)), color: "rgba(39,232,141,0.45)", width: 1.1 },
            { xs, ys: ref.brake.map((v) => (v == null ? null : v * 100)), color: "rgba(255,90,114,0.45)", width: 1.1 },
            { xs, ys: target.throttle.map((v) => (v == null ? null : v * 100)), color: ctx.palette.lime, width: 1.8, fill: "rgba(39,232,141,0.22)", fillBase: 0 },
            { xs, ys: target.brake.map((v) => (v == null ? null : v * 100)), color: ctx.palette.red, width: 1.8, fill: "rgba(255,90,114,0.28)", fillBase: 0 },
          ],
          crosshair: cross,
        });

        ctx.drawChart(steerCanvas, {
          xMin, xMax,
          yMin: -steerAbs,
          yMax: steerAbs,
          formatY: (v) => (v > 0 ? "+" : "") + v.toFixed(0),
          refLines: [{ y: 0, color: "rgba(255,255,255,0.25)" }],
          series: [
            { xs, ys: ref.steer.map((v) => (v == null ? null : v * 100)), color: ctx.palette.muted, width: 1.3, dash: [5, 4] },
            { xs, ys: target.steer.map((v) => (v == null ? null : v * 100)), color: ctx.palette.violet, width: 1.8 },
          ],
          crosshair: cross,
        });
      }

      function valueAt(arr, distance) {
        const xs = data.distance_m;
        if (!xs.length || !arr.length) return null;
        return arr[nearestIndex(xs, distance)];
      }

      function updateTooltip(clientX, clientY) {
        if (hoverDistance == null) { hideTip(); return; }
        const d = hoverDistance;
        const ref = data.ref_channels;
        const target = data.target_channels;
        const speedRef = valueAt(ref.speed_kmh, d);
        const speedTarget = valueAt(target.speed_kmh, d);
        const delta = valueAt(data.delta_s, d);
        const thrRef = valueAt(ref.throttle, d);
        const thrTarget = valueAt(target.throttle, d);
        const brkRef = valueAt(ref.brake, d);
        const brkTarget = valueAt(target.brake, d);
        const gear = valueAt(target.gear, d);
        const row = (label, value, color) =>
          `<div class="row"><span>${color ? `<span class="sw" style="background:${color}"></span>` : ""}${label}</span><strong>${value}</strong></div>`;
        const html = `
          <div class="head">${ctx.formatDistance(d)} · Gang ${gear != null ? Math.round(gear) : "–"}</div>
          ${row("Speed Referenz", speedRef != null ? `${speedRef.toFixed(1)} km/h` : "–", ctx.palette.muted)}
          ${row("Speed Vergleich", speedTarget != null ? `${speedTarget.toFixed(1)} km/h` : "–", ctx.palette.lime)}
          ${row("Delta", delta != null ? `${ctx.fmtDelta(delta)} s` : "–", ctx.palette.amber)}
          ${row("Gas Ref / Vergl.", `${thrRef != null ? Math.round(thrRef * 100) : "–"} / ${thrTarget != null ? Math.round(thrTarget * 100) : "–"} %`, ctx.palette.lime)}
          ${row("Bremse Ref / Vergl.", `${brkRef != null ? Math.round(brkRef * 100) : "–"} / ${brkTarget != null ? Math.round(brkTarget * 100) : "–"} %`, ctx.palette.red)}`;
        showTip(html, clientX, clientY);
      }

      for (const canvas of [speedCanvas, deltaCanvas, pedalCanvas, steerCanvas]) {
        canvas.addEventListener("mousemove", (event) => {
          if (!data) return;
          const fraction = ctx.chartFraction(canvas, event.clientX);
          if (fraction == null) return;
          const { xMin, xMax } = range();
          hoverDistance = xMin + fraction * (xMax - xMin);
          drawAll();
          updateTooltip(event.clientX, event.clientY);
        });
        canvas.addEventListener("mouseleave", () => {
          hoverDistance = null;
          hideTip();
          drawAll();
        });
      }

      if (mapCanvas) {
        mapCanvas.addEventListener("mousemove", (event) => {
          if (!data || !mapCanvas._map) return;
          const rect = mapCanvas.getBoundingClientRect();
          const mx = event.clientX - rect.left;
          const my = event.clientY - rect.top;
          let best = null;
          let bestDist = 40 * 40;
          for (const [x, z, index] of mapCanvas._map.points) {
            const [px, py] = mapCanvas._map.project(x, z);
            const dist = (px - mx) * (px - mx) + (py - my) * (py - my);
            if (dist < bestDist) { bestDist = dist; best = index; }
          }
          if (best != null) {
            hoverDistance = data.distance_m[best];
            drawAll();
            updateTooltip(event.clientX, event.clientY);
          } else {
            hoverDistance = null;
            hideTip();
            drawAll();
          }
        });
        mapCanvas.addEventListener("mouseleave", () => {
          hoverDistance = null;
          hideTip();
          drawAll();
        });
      }

      function renderKpis() {
        const segs = data.segments;
        const worst = segs.reduce((a, b) => (b.delta_s > a.delta_s ? b : a), segs[0] || { delta_s: 0, index: 0, start_m: 0, end_m: 0 });
        const best = segs.reduce((a, b) => (b.delta_s < a.delta_s ? b : a), segs[0] || { delta_s: 0, index: 0, start_m: 0, end_m: 0 });
        const total = data.total_delta_s;
        const totalClass = ctx.deltaClass(total);
        const hasLoss = worst && worst.delta_s > 0.0005;
        const hasGain = best && best.delta_s < -0.0005;
        kpis.innerHTML = `
          <div class="kpi ${total < 0 ? "positive" : total > 0 ? "negative" : ""}">
            <div class="label">Delta gesamt</div>
            <div class="value ${totalClass}">${ctx.fmtDelta(total)} s</div>
            <div class="sub">Vergleich zu Referenz</div>
          </div>
          <div class="kpi ${hasLoss ? "negative" : ""}">
            <div class="label">Größter Verlust</div>
            <div class="value ${hasLoss ? "neg" : "muted"}">${hasLoss ? ctx.fmtDelta(worst.delta_s) + " s" : "–"}</div>
            <div class="sub">${hasLoss ? `Segment ${worst.index} · ${Math.round(worst.start_m)}–${Math.round(worst.end_m)} m` : "kein Verlust"}</div>
          </div>
          <div class="kpi ${hasGain ? "positive" : ""}">
            <div class="label">Größter Gewinn</div>
            <div class="value ${hasGain ? "pos" : "muted"}">${hasGain ? ctx.fmtDelta(best.delta_s) + " s" : "–"}</div>
            <div class="sub">${hasGain ? `Segment ${best.index} · ${Math.round(best.start_m)}–${Math.round(best.end_m)} m` : "kein Gewinn"}</div>
          </div>
          <div class="kpi">
            <div class="label">Bremszonen</div>
            <div class="value">${data.braking_zones.length}</div>
            <div class="sub">${data.length_m ? ctx.formatDistance(data.length_m) + " Strecke" : ""}</div>
          </div>`;
      }

      function renderTables() {
        const zoom = ctx.state.zoom;
        segBody.innerHTML = data.segments.map((segment) => {
          const selected = zoom && Math.abs(zoom.from - segment.start_m) < 0.5 && Math.abs(zoom.to - segment.end_m) < 0.5;
          return `<tr class="clickable ${selected ? "selected" : ""}" data-from="${segment.start_m}" data-to="${segment.end_m}">
            <td>${segment.index}</td>
            <td>${Math.round(segment.start_m)}</td>
            <td>${Math.round(segment.end_m)}</td>
            <td>${ctx.fmtSeconds(segment.ref_time_s)}</td>
            <td>${ctx.fmtSeconds(segment.target_time_s)}</td>
            <td class="${ctx.deltaClass(segment.delta_s)}">${ctx.fmtDelta(segment.delta_s)}</td>
          </tr>`;
        }).join("") || `<tr><td colspan="6" class="muted">Keine Segmente</td></tr>`;

        zoneBody.innerHTML = data.braking_zones.map((zone) => {
          const selected = zoom && Math.abs(zoom.from - Math.max(0, zone.start_m - 60)) < 1 && Math.abs(zoom.to - (zone.end_m + 100)) < 1;
          const diff = zone.brake_point_diff_m;
          const diffText = diff == null ? "–" : `${diff > 0 ? "+" : diff < 0 ? "−" : "±"}${Math.abs(diff).toFixed(0)} m`;
          const diffClass = diff == null ? "muted" : diff > 5 ? "neg" : diff < -5 ? "pos" : "muted";
          const minRef = zone.ref_min_speed_kmh != null ? zone.ref_min_speed_kmh.toFixed(0) : "–";
          const minTarget = zone.target_min_speed_kmh != null ? zone.target_min_speed_kmh.toFixed(0) : "–";
          return `<tr class="clickable ${selected ? "selected" : ""}" data-zone-from="${Math.max(0, zone.start_m - 60)}" data-zone-to="${zone.end_m + 100}">
            <td>${Math.round(zone.start_m)}–${Math.round(zone.end_m)}</td>
            <td>${zone.ref_brake_point_m != null ? zone.ref_brake_point_m.toFixed(0) : "–"}</td>
            <td>${zone.target_brake_point_m != null ? zone.target_brake_point_m.toFixed(0) : "–"}</td>
            <td class="${diffClass}">${diffText}</td>
            <td>${minRef} / ${minTarget}</td>
            <td class="${ctx.deltaClass(zone.delta_s)}">${ctx.fmtDelta(zone.delta_s)}</td>
          </tr>`;
        }).join("") || `<tr><td colspan="6" class="muted">Keine Bremszonen erkannt</td></tr>`;

        for (const row of segBody.querySelectorAll("tr[data-from]")) {
          row.addEventListener("click", () => {
            const from = Number(row.dataset.from);
            const to = Number(row.dataset.to);
            const current = ctx.state.zoom;
            ctx.state.zoom = current && current.from === from && current.to === to ? null : { from, to };
            renderTables();
            drawAll();
          });
        }
        for (const row of zoneBody.querySelectorAll("tr[data-zone-from]")) {
          row.addEventListener("click", () => {
            const from = Number(row.dataset.zoneFrom);
            const to = Number(row.dataset.zoneTo);
            const current = ctx.state.zoom;
            ctx.state.zoom = current && current.from === from && current.to === to ? null : { from, to };
            renderTables();
            drawAll();
          });
        }
      }

      async function load() {
        const params = new URLSearchParams({ session: sessionId, ref: refId, lap: targetId });
        data = await ctx.api(`/api/telemetry/compare?${params.toString()}`);
        if (ctx.stale()) return;
        const syncValue = (select, current, meta) => {
          const lapSession = meta.session_id || sessionId;
          const sameLap = (option) => option.dataset.lap === meta.id && option.dataset.session === lapSession;
          const currentOption = [...select.options].find((option) => option.value === current);
          if (currentOption && sameLap(currentOption)) return current;
          const match = [...select.options].find(sameLap);
          return match ? match.value : meta.id;
        };
        refId = syncValue(refSelect, refId, data.ref);
        targetId = syncValue(targetSelect, targetId, data.target);
        ctx.state.refLapId = refId;
        ctx.state.lapId = targetId;
        refSelect.value = refId;
        targetSelect.value = targetId;
        const sameLapSelected = data.ref.id === data.target.id && (data.ref.session_id || sessionId) === (data.target.session_id || sessionId);
        hint.textContent = sameLapSelected ? "Nur eine Runde vorhanden – wähle eine zweite Runde für den Vergleich." : "";
        hoverDistance = null;
        renderKpis();
        renderTables();
        ctx.onResize(drawAll);
        requestAnimationFrame(drawAll);
      }

      await load();
    },
  });
})();
