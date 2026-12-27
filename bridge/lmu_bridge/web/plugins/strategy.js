/* Strategie tab: fuel, virtual energy, stint planner and tyre analysis. */
(() => {
  "use strict";
  const D = window.Dashboard;
  const WHEEL_NAMES = ["VL", "VR", "HL", "HR"];

  window.Dashboard.register({
    id: "strategy",
    async mount(el, ctx) {
      const sessionId = ctx.state.sessionId;
      const data = await ctx.api(`/api/strategy/session/${encodeURIComponent(sessionId)}`);
      if (ctx.stale()) return;
      const fuel = data.fuel;
      const tyres = data.tyres || [];
      const forecast = data.tyre_forecast || { has_data: false };

      if (fuel.avg_l == null) {
        el.innerHTML = `<div class="empty"><strong>Noch keine Runde für die Strategie</strong>
          Fahre eine gültige Runde, dann berechnet die Bridge Kraftstoff, Energie und Reifen.</div>`;
        return;
      }

      const defaultTarget = fuel.laps_left != null ? Math.max(1, Math.ceil(fuel.laps_left)) : 10;

      el.innerHTML = `
        <div class="kpis">
          <div class="kpi accent"><div class="label">Verbrauch Ø</div>
            <div class="value">${fuel.avg_l.toFixed(2)} <small style="font-size:13px;color:var(--muted)">l/Runde</small></div>
            <div class="sub">Median ${fuel.median_l != null ? fuel.median_l.toFixed(2) : "–"} l · Letzte ${fuel.last_l != null ? fuel.last_l.toFixed(2) : "–"} l</div></div>
          <div class="kpi"><div class="label">Im Tank</div>
            <div class="value">${fuel.remaining_l != null ? fuel.remaining_l.toFixed(1) : "–"} <small style="font-size:13px;color:var(--muted)">l</small></div>
            <div class="sub">${fuel.remaining_known ? `Tankgröße ${fuel.capacity_l.toFixed(0)} l` : `Stand nicht gespeichert · Tank ${fuel.capacity_l.toFixed(0)} l`}</div></div>
          <div class="kpi"><div class="label">Reichweite</div>
            <div class="value">${fuel.laps_left != null ? fuel.laps_left.toFixed(1) : "–"} <small style="font-size:13px;color:var(--muted)">Runden</small></div>
            <div class="sub">${fuel.laps_left != null ? "mit dem aktuellen Tank" : "Kraftstoffstand fehlt"}</div></div>
          <div class="kpi"><div class="label">Energie je Runde</div>
            <div class="value">${fuel.ve_avg != null ? (fuel.ve_avg * 100).toFixed(2) : "–"} <small style="font-size:13px;color:var(--muted)">%</small></div>
            <div class="sub">Virtuelle Energie (VE)</div></div>
          <div class="kpi"><div class="label">VE übrig</div>
            <div class="value">${fuel.ve_remaining != null ? (fuel.ve_remaining * 100).toFixed(1) : "–"} <small style="font-size:13px;color:var(--muted)">%</small></div>
            <div class="sub">${fuel.ve_laps_left != null ? `reicht für ${fuel.ve_laps_left.toFixed(1)} Runden` : "keine VE-Daten"}</div></div>
        </div>

        <div class="card">
          <h3>Reifenprognose <span class="note">Hochrechnung aus dem bisherigen Verschleiß · Ziel max. ${Number(forecast.limit_pct || 80).toFixed(0)} %</span></h3>
          ${forecast.has_data ? `
          <div class="planner-result">
            <div class="plan-stat"><div class="label">Verschleiß aktuell</div>
              <div class="val">${Number(forecast.wear_now_pct).toFixed(1)} <small style="font-size:12px;color:var(--muted)">%</small></div></div>
            <div class="plan-stat"><div class="label">Verschleiß je Runde</div>
              <div class="val">${forecast.wear_per_lap_pct != null ? Number(forecast.wear_per_lap_pct).toFixed(2) : "–"} <small style="font-size:12px;color:var(--muted)">%</small></div></div>
            <div class="plan-stat"><div class="label">Reicht noch für</div>
              <div class="val">${forecast.laps_left != null ? `~${Math.round(forecast.laps_left)} <small style="font-size:12px;color:var(--muted)">Runden</small>` : "–"}</div></div>
            <div class="plan-stat"><div class="label">Mischung</div>
              <div class="val">${ctx.escapeHtml(forecast.compound || "–")}</div></div>
          </div>
          <div class="note" style="margin-top:10px">Schätzung: gleichmäßiger Verschleiß über die Runden vorausgesetzt. Die echten Reifendaten stehen im Reiter Live.</div>
          ` : `<div class="notice info"><div><strong>Keine Reifendaten für die Prognose.</strong>
            Diese Session enthält keine Reifenwerte. Neue Aufzeichnungen speichern sie automatisch.</div></div>`}
        </div>

        <div class="card">
          <h3>Stint-Planer</h3>
          ${!fuel.remaining_known || !fuel.capacity_known ? `<div class="notice" style="margin-bottom:14px">
            <div><strong>Angaben aus älterer Session fehlen teilweise.</strong>
            ${!fuel.remaining_known ? "Der Kraftstoffstand am Rundenende wurde damals nicht gespeichert. " : ""}
            ${!fuel.capacity_known ? `Die Tankgröße wurde damals nicht gespeichert; der Planer rechnet mit ${fuel.capacity_l.toFixed(0)} l als Annahme. ` : ""}
            Die Prognose nutzt deshalb einen vollen Tank.</div>
          </div>` : ""}
          <div class="planner">
            <div class="planner-input">
              <div class="field">
                <label for="plan-laps">Ziel-Runden</label>
                <input id="plan-laps" type="number" min="1" max="500" step="1" value="${defaultTarget}">
              </div>
              <div class="stepper">
                <button class="btn ghost small" type="button" data-delta="-5">−5</button>
                <button class="btn ghost small" type="button" data-delta="-1">−1</button>
                <button class="btn ghost small" type="button" data-delta="1">+1</button>
                <button class="btn ghost small" type="button" data-delta="5">+5</button>
              </div>
              <div class="note">Berechnet mit dem Durchschnittsverbrauch.</div>
            </div>
            <div class="planner-result" id="plan-result"></div>
          </div>
          <div class="table-wrap" style="margin-top:16px">
            <table>
              <thead><tr><th>Stint</th><th>Runden</th><th>Kraftstoff (l)</th><th>Nachtanken (l)</th><th>VE Verbrauch (%)</th></tr></thead>
              <tbody id="plan-stints"></tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="section-head">
            <h3>Reifen <span class="note">Durchschnittstemperatur · Farbe: blau = kalt, grün = optimal, rot = heiß</span></h3>
            ${tyres.length ? `<div class="field"><label for="tyre-lap">Runde</label>
              <select id="tyre-lap">${tyres.map((lap) =>
                `<option value="${ctx.escapeHtml(lap.lap_id)}">Runde ${lap.lap_number}${lap.valid ? "" : " · ungültig"} · ${ctx.escapeHtml(lap.compound || "–")}</option>`
              ).join("")}</select></div>` : ""}
          </div>
          <div id="tyre-detail"></div>
          ${tyres.length ? `
          <div class="table-wrap" style="margin-top:16px">
            <table>
              <thead><tr>
                <th>Runde</th><th>Mischung</th><th>Temp vorn Ø (°C)</th><th>Temp hinten Ø (°C)</th>
                <th>Druck Ø (kPa)</th><th>Verschleiß Ende (%)</th><th>Verschleiß/Runde (%)</th><th>Bremse Max (°C)</th>
              </tr></thead>
              <tbody>${tyres.map((lap) => {
                const front = [lap.wheels[0], lap.wheels[1]].filter(Boolean);
                const rear = [lap.wheels[2], lap.wheels[3]].filter(Boolean);
                const avg = (list, key) => list.length ? list.reduce((sum, item) => sum + item[key], 0) / list.length : null;
                const centerAvg = (list) => {
                  const values = list.map((w) => (w.temp_left_c + w.temp_center_c + w.temp_right_c) / 3);
                  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
                };
                const wearEnd = avg(lap.wheels, "wear_end");
                const wearDelta = avg(lap.wheels, "wear_delta_pct");
                const brakeMax = Math.max(...lap.wheels.map((w) => w.brake_temp_max_c));
                const frontTemp = centerAvg(front);
                const rearTemp = centerAvg(rear);
                return `<tr>
                  <td>${lap.lap_number} ${lap.valid ? "" : `<span class="badge bad">ungültig</span>`}</td>
                  <td>${ctx.escapeHtml(lap.compound || "–")}</td>
                  <td>${frontTemp != null ? frontTemp.toFixed(1) : "–"}</td>
                  <td>${rearTemp != null ? rearTemp.toFixed(1) : "–"}</td>
                  <td>${avg(lap.wheels, "pressure_kpa")?.toFixed(0) ?? "–"}</td>
                  <td>${wearEnd != null ? (wearEnd * 100).toFixed(2) : "–"}</td>
                  <td>${wearDelta != null ? wearDelta.toFixed(2) : "–"}</td>
                  <td>${Number.isFinite(brakeMax) ? brakeMax.toFixed(0) : "–"}</td>
                </tr>`;
              }).join("")}</tbody>
            </table>
          </div>` : ""}
        </div>`;

      // -- stint planner ---------------------------------------------------
      const lapsInput = el.querySelector("#plan-laps");
      const resultNode = el.querySelector("#plan-result");
      const stintsNode = el.querySelector("#plan-stints");

      function plan(target) {
        const avg = fuel.avg_l;
        const capacity = fuel.capacity_l;
        const remaining = fuel.remaining_l != null ? fuel.remaining_l : capacity;
        const needed = avg * target;
        const toAdd = Math.max(0, needed - remaining);
        const stints = Math.max(1, Math.ceil(needed / capacity));

        const rows = [];
        let left = target;
        let tank = remaining;
        let stintNumber = 1;
        while (left > 0 && stintNumber <= 60) {
          const maxLaps = Math.floor((tank + 1e-6) / avg);
          const lapCount = Math.min(left, Math.max(0, maxLaps));
          if (lapCount > 0) {
            rows.push({
              stint: stintNumber,
              laps: lapCount,
              fuel: lapCount * avg,
              add: stintNumber === 1 ? 0 : lapCount * avg,
            });
            left -= lapCount;
            tank = 0;
          } else {
            tank = capacity;
          }
          stintNumber += 1;
        }

        let verdict = null;
        if (fuel.ve_avg && fuel.ve_remaining != null && target > 0) {
          const neededVe = fuel.ve_avg * target;
          const pct = (fuel.ve_remaining / neededVe - 1) * 100;
          if (pct > 1.5) verdict = { cls: "push", label: `PUSH +${pct.toFixed(0)} %` };
          else if (pct < -1.5) verdict = { cls: "lift", label: `LIFT ${pct.toFixed(0)} %` };
          else verdict = { cls: "ok", label: "ON TARGET" };
        }

        return { target, needed, toAdd, stints, rows, verdict };
      }

      function renderPlan() {
        const target = Math.max(1, Math.min(500, Math.round(Number(lapsInput.value) || 1)));
        const result = plan(target);
        resultNode.innerHTML = `
          <div class="plan-stat"><div class="label">Benötigt</div><div class="val">${result.needed.toFixed(1)} l</div></div>
          <div class="plan-stat"><div class="label">Nachtanken</div><div class="val" style="color:${result.toAdd > 0.05 ? "var(--amber)" : "var(--lime)"}">${result.toAdd.toFixed(1)} l</div></div>
          <div class="plan-stat"><div class="label">Stints</div><div class="val">${result.stints} <small style="font-size:12px;color:var(--muted)">${result.stints > 1 ? `${result.stints - 1} Stopp(s)` : "ohne Stopp"}</small></div></div>
          <div class="plan-stat"><div class="label">VE-Check</div>
            <div style="margin-top:4px">${result.verdict ? `<span class="verdict ${result.verdict.cls}">${result.verdict.label}</span>` : `<span class="muted">keine VE-Daten</span>`}</div></div>`;
        stintsNode.innerHTML = result.rows.map((row) => `
          <tr>
            <td>${row.stint}</td>
            <td>${row.laps}</td>
            <td>${row.fuel.toFixed(1)}</td>
            <td>${row.add > 0 ? row.add.toFixed(1) : "–"}</td>
            <td>${fuel.ve_avg ? (row.laps * fuel.ve_avg * 100).toFixed(1) : "–"}</td>
          </tr>`).join("") || `<tr><td colspan="5" class="muted">Kein Plan</td></tr>`;
      }

      lapsInput.addEventListener("change", renderPlan);
      lapsInput.addEventListener("input", renderPlan);
      for (const button of el.querySelectorAll("[data-delta]")) {
        button.addEventListener("click", () => {
          const next = Math.max(1, Math.min(500, Math.round(Number(lapsInput.value) || 1) + Number(button.dataset.delta)));
          lapsInput.value = next;
          renderPlan();
        });
      }
      renderPlan();

      // -- tyres -----------------------------------------------------------
      const detail = el.querySelector("#tyre-detail");
      const lapSelect = el.querySelector("#tyre-lap");

      function renderTyres() {
        if (!tyres.length) {
          detail.innerHTML = `<div class="notice">
            <div><strong>Keine Reifendaten für diese Session.</strong>
              Diese Session stammt aus einer älteren Version der Bridge und wurde ohne Reifenwerte gespeichert.
              Deshalb fehlen Reifentemperaturen, Druck, Verschleiß und Bremsentemperaturen.
              Neue Aufzeichnungen speichern diese Werte automatisch.</div>
          </div>`;
          return;
        }
        const lap = tyres.find((item) => item.lap_id === (lapSelect ? lapSelect.value : "")) || tyres[tyres.length - 1];
        detail.innerHTML = `<div class="tyre-grid">${lap.wheels.map((wheel, index) => {
          const temps = [wheel.temp_left_c, wheel.temp_center_c, wheel.temp_right_c].filter((value) => value != null);
          const avgTemp = temps.length ? temps.reduce((sum, value) => sum + value, 0) / temps.length : null;
          const wearRemaining = Math.max(0, Math.min(100, (1 - (wheel.wear_end ?? 0)) * 100));
          const wearClass = wearRemaining < 30 ? "neg" : wearRemaining < 60 ? "warn" : "pos";
          return `<div class="tyre-card">
            <div class="tyre-title"><span style="font-family:inherit;color:var(--text);font-size:13px;letter-spacing:0;text-transform:none">${WHEEL_NAMES[index] || wheel.name}</span><span>${ctx.escapeHtml(wheel.compound || "–")}</span></div>
            <div class="tyre-avg ${ctx.tyreClass(avgTemp)}">
              <div class="zone">Ø Temperatur</div>
              <div class="num"><span>${avgTemp != null ? Math.round(avgTemp) : "–"}</span><small>°C</small></div>
            </div>
            <div class="tyre-big">
              <div class="tyre-stat">
                <div class="zone">Bremsen</div>
                <div class="val"><strong>${Math.round(wheel.brake_temp_avg_c ?? 0)}</strong><small>°C</small></div>
              </div>
              <div class="tyre-stat">
                <div class="zone">Verschleiß</div>
                <div class="val"><strong class="t-wear ${wearClass}">${wearRemaining.toFixed(1)}</strong><small>%</small></div>
              </div>
            </div>
            <div class="tyre-meta"><span>Druck <strong>${wheel.pressure_kpa.toFixed(1)} kPa</strong></span><span class="muted"></span></div>
          </div>`;
        }).join("")}</div>`;
      }

      if (lapSelect) {
        lapSelect.value = tyres[tyres.length - 1].lap_id;
        lapSelect.addEventListener("change", renderTyres);
      }
      renderTyres();
    },
  });
})();
