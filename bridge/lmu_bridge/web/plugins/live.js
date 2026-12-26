/* Live tab: current frame as a live pit-wall dashboard. */
(() => {
  "use strict";
  const D = window.Dashboard;
  const WHEEL_NAMES = ["VL", "VR", "HL", "HR"];

  window.Dashboard.register({
    id: "live",
    async mount(el, ctx) {
      el.innerHTML = `
        <div class="live-grid">
          <div class="card live-hero">
            <div class="hero-row">
              <div class="speed-block">
                <div>
                  <div class="label" style="font-size:10.5px;letter-spacing:.8px;text-transform:uppercase;color:var(--muted)">Speed</div>
                  <div class="speed-value"><span id="l-speed">–</span><small>km/h</small></div>
                </div>
                <div class="gear-pill">G<strong id="l-gear">–</strong></div>
              </div>
              <div class="rpm-wrap">
                <div class="rpm-bar"><div class="rpm-fill" id="l-rpm-fill"></div></div>
                <div class="rpm-label"><span id="l-rpm">– RPM</span><span id="l-source"></span></div>
              </div>
              <div class="delta-block">
                <div class="label" style="font-size:10.5px;letter-spacing:.8px;text-transform:uppercase;color:var(--muted)">Delta zur Bestzeit</div>
                <div class="delta-value" id="l-delta">–</div>
                <div class="note" id="l-sector">Sektor –</div>
              </div>
            </div>
            <div class="pedals-row">
              <div class="pedal">
                <div class="pedal-head"><span>Gas</span><strong id="l-gas-val">0 %</strong></div>
                <div class="pedal-track"><div class="pedal-fill gas" id="l-gas"></div></div>
              </div>
              <div class="pedal">
                <div class="pedal-head"><span>Bremse</span><strong id="l-brake-val">0 %</strong></div>
                <div class="pedal-track"><div class="pedal-fill brake" id="l-brake"></div></div>
              </div>
              <div class="pedal">
                <div class="pedal-head"><span>Lenkung</span><strong id="l-steer-val">0 %</strong></div>
                <div class="pedal-track"><div class="steer-center"></div><div class="pedal-fill steer" id="l-steer"></div></div>
              </div>
            </div>
          </div>

          <div class="card live-times">
            <h3>Runde & Zeiten <span class="badge" id="l-status">–</span></h3>
            <div class="live-stat">
              <div class="label">Streckenfortschritt</div>
              <div class="progress"><div class="progress-fill" id="l-progress"></div></div>
              <div class="progress-labels"><span id="l-dist">–</span><span id="l-len">–</span></div>
            </div>
            <div class="live-times-grid" style="margin-top:12px">
              <div class="live-stat"><div class="label">Letzte Runde</div><div class="val big" id="l-last">–</div></div>
              <div class="live-stat"><div class="label">Beste Runde</div><div class="val big" id="l-best">–</div></div>
              <div class="live-stat"><div class="label">Sektor 1</div><div class="val" id="l-s1">–</div></div>
              <div class="live-stat"><div class="label">Sektor 2</div><div class="val" id="l-s2">–</div></div>
              <div class="live-stat"><div class="label">Position</div><div class="val big" id="l-pos">–</div></div>
              <div class="live-stat"><div class="label">Runde</div><div class="val big" id="l-lap">–</div></div>
            </div>
          </div>

          <div class="card live-fuel">
            <h3>Kraftstoff & Energie</h3>
            <div class="meter-row">
              <div class="meter-head"><span>Kraftstoff</span><strong id="l-fuel-text">–</strong></div>
              <div class="meter"><div class="meter-fill" id="l-fuel-bar"></div></div>
            </div>
            <div class="meter-row">
              <div class="meter-head"><span>Virtuelle Energie</span><strong id="l-ve-text">–</strong></div>
              <div class="meter"><div class="meter-fill amber" id="l-ve-bar"></div></div>
            </div>
            <div class="live-stat"><div class="label">System</div><div class="val" id="l-system">–</div></div>
            <div class="live-stat" style="margin-top:8px"><div class="label">Reifenmischung</div><div class="val" id="l-compound">–</div></div>
          </div>

          <div class="card live-conditions">
            <h3>Wetter & Elektronik</h3>
            <div class="live-times-grid">
              <div class="live-stat"><div class="label">Luft</div><div class="val" id="l-air">–</div></div>
              <div class="live-stat"><div class="label">Strecke</div><div class="val" id="l-tracktemp">–</div></div>
              <div class="live-stat"><div class="label">Regen</div><div class="val" id="l-rain">–</div></div>
              <div class="live-stat"><div class="label">Nässe</div><div class="val" id="l-wet">–</div></div>
              <div class="live-stat"><div class="label">TC</div><div class="val" id="l-tc">–</div></div>
              <div class="live-stat"><div class="label">ABS</div><div class="val" id="l-abs">–</div></div>
              <div class="live-stat"><div class="label">Bremsbalance</div><div class="val" id="l-bb">–</div></div>
              <div class="live-stat"><div class="label">Grip</div><div class="val" id="l-grip">–</div></div>
            </div>
            <div class="flag-row" id="l-flags"></div>
          </div>

          <div class="card live-tyres span-3">
            <h3>Reifen <span class="note">Durchschnittstemperatur · Farbe: blau = kalt, grün = optimal, rot = heiß</span></h3>
            <div class="tyre-grid" id="l-tyres"></div>
          </div>

          <div class="card live-tower span-3">
            <h3>Timing-Turm</h3>
            <div class="table-wrap"><table>
              <thead><tr>
                <th>Pos</th><th>Fahrer</th><th>Klasse</th><th>Runden</th><th>Letzte</th><th>Beste</th><th>Abstand</th><th>Box</th>
              </tr></thead>
              <tbody id="l-tower"><tr><td colspan="8" class="muted">Warte auf Daten…</td></tr></tbody>
            </table></div>
          </div>
        </div>`;

      const $ = (id) => el.querySelector(`#${id}`);
      const setText = (id, value) => { const node = $(id); if (node) node.textContent = value; };

      // Tyre cards are built once and then only updated.
      $("l-tyres").innerHTML = WHEEL_NAMES.map((name, index) => `
        <div class="tyre-card" data-wheel="${index}">
          <div class="tyre-title"><span style="font-family:inherit;color:var(--text);font-size:13px;letter-spacing:0;text-transform:none">${name}</span><span class="t-compound">–</span></div>
          <div class="tyre-avg" data-role="avg">
            <div class="zone">Ø Temperatur</div>
            <div class="num"><span class="t-avg">–</span><small>°C</small></div>
          </div>
          <div class="tyre-big">
            <div class="tyre-stat">
              <div class="zone">Bremsen</div>
              <div class="val"><strong class="t-brake">–</strong><small>°C</small></div>
            </div>
            <div class="tyre-stat">
              <div class="zone">Verschleiß</div>
              <div class="val"><strong class="t-wear">–</strong><small>%</small></div>
            </div>
          </div>
          <div class="tyre-meta"><span>Druck <strong class="t-pressure">–</strong></span><span class="t-compound-text muted"></span></div>
        </div>`).join("");

      function paint(data) {
        const connected = Boolean(data.connected);
        const status = $("l-status");
        if (status) {
          status.textContent = connected ? (data.source === "demo" ? "Demo live" : "Live") : "Nicht verbunden";
          status.className = "badge " + (connected ? "ok" : "bad");
        }
        if (!connected) {
          setText("l-source", data.error ? `Fehler: ${data.error}` : "");
          setText("l-tower", "");
          $("l-tower").innerHTML = `<tr><td colspan="8" class="muted">Keine Verbindung zu LMU. ${ctx.escapeHtml(data.error || "")}</td></tr>`;
          return;
        }
        setText("l-source", `${data.source === "demo" ? "Demo-Fahrt" : "LMU Shared Memory"} · ${Math.round(data.frames_received)} Frames`);
        setText("l-speed", Math.round(data.speed_kmh));
        setText("l-gear", data.gear);
        setText("l-rpm", `${Math.round(data.rpm)} RPM`);
        $("l-rpm-fill").style.width = `${Math.max(0, Math.min(100, (data.rpm / 9000) * 100))}%`;

        const deltaNode = $("l-delta");
        deltaNode.textContent = `${ctx.fmtDelta(data.delta_best)} s`;
        deltaNode.className = "delta-value " + ctx.deltaClass(data.delta_best);
        setText("l-sector", `Sektor ${data.sector} · ${data.in_pits ? "Boxengasse" : "auf der Strecke"}`);

        const gas = Math.max(0, Math.min(1, data.throttle));
        const brake = Math.max(0, Math.min(1, data.brake));
        const steer = Math.max(-1, Math.min(1, data.steer));
        $("l-gas").style.width = `${gas * 100}%`;
        $("l-brake").style.width = `${brake * 100}%`;
        setText("l-gas-val", `${Math.round(gas * 100)} %`);
        setText("l-brake-val", `${Math.round(brake * 100)} %`);
        setText("l-steer-val", `${steer > 0 ? "+" : ""}${Math.round(steer * 100)} %`);
        const steerWidth = Math.abs(steer) * 50;
        const steerEl = $("l-steer");
        steerEl.style.width = `${steerWidth}%`;
        steerEl.style.left = steer >= 0 ? "50%" : `${50 - steerWidth}%`;

        const trackLength = data.track_length_m || 0;
        const fraction = trackLength > 0 ? Math.max(0, Math.min(1, data.lap_dist / trackLength)) : 0;
        $("l-progress").style.width = `${fraction * 100}%`;
        setText("l-dist", ctx.formatDistance(data.lap_dist));
        setText("l-len", trackLength ? ctx.formatDistance(trackLength) : "–");

        setText("l-last", ctx.fmtTime(data.last_lap_ms));
        setText("l-best", ctx.fmtTime(data.best_lap_ms));
        setText("l-s1", data.sector1_ms ? ctx.fmtSeconds(data.sector1_ms / 1000) : "–");
        const s2 = data.sector2_ms != null && data.sector1_ms != null
          ? Math.max(data.sector2_ms - data.sector1_ms, 0)
          : data.sector2_ms;
        setText("l-s2", s2 != null ? ctx.fmtSeconds(s2 / 1000) : "–");
        setText("l-pos", data.num_vehicles > 1 ? `P${data.position} / ${data.num_vehicles}` : "–");
        setText("l-lap", data.lap_number);

        const cap = data.fuel_capacity_l || 0;
        const fuelPct = cap > 0 ? Math.max(0, Math.min(1, data.fuel_l / cap)) : 0;
        $("l-fuel-bar").style.width = `${fuelPct * 100}%`;
        $("l-fuel-bar").className = "meter-fill" + (fuelPct < 0.15 ? " red" : fuelPct < 0.3 ? " amber" : "");
        setText("l-fuel-text", `${data.fuel_l.toFixed(1)} / ${cap.toFixed(0)} l`);
        const vePct = Math.max(0, Math.min(1, data.virtual_energy));
        $("l-ve-bar").style.width = `${vePct * 100}%`;
        $("l-ve-bar").className = "meter-fill amber";
        if (vePct < 0.15) $("l-ve-bar").className = "meter-fill red";
        setText("l-ve-text", `${(vePct * 100).toFixed(1)} %`);
        setText("l-system", `${ctx.sessionTypeLabel(data.session_type)} · ${data.car || "?"}${data.car_class ? ` · ${data.car_class}` : ""}`);

        const tyres = data.tyres || [];
        setText("l-compound", tyres.length && tyres[0].compound ? tyres[0].compound : "–");

        setText("l-air", `${data.air_temp_c.toFixed(1)} °C`);
        setText("l-tracktemp", `${data.track_temp_c.toFixed(1)} °C`);
        setText("l-rain", `${Math.round(data.rain * 100)} %`);
        setText("l-wet", `${Math.round(data.wetness * 100)} %`);
        setText("l-tc", data.tc);
        setText("l-abs", data.abs);
        setText("l-bb", `${data.brake_bias.toFixed(1)} %`);
        setText("l-grip", data.grip != null ? data.grip : "–");

        const flags = [];
        if (data.in_pits) flags.push(`<span class="badge info">Boxengasse</span>`);
        if (data.invalid) flags.push(`<span class="badge bad">Runde ungültig</span>`);
        if (data.under_yellow) flags.push(`<span class="badge warn">Gelbe Flagge</span>`);
        if (data.blue_flag) flags.push(`<span class="badge info">Blaue Flagge</span>`);
        $("l-flags").innerHTML = flags.join("");

        const cards = $("l-tyres").querySelectorAll(".tyre-card");
        tyres.slice(0, 4).forEach((tyre, index) => {
          const card = cards[index];
          if (!card) return;
          const temps = [tyre.temp_left_c, tyre.temp_center_c, tyre.temp_right_c].filter((value) => value != null);
          const avgTemp = temps.length ? temps.reduce((sum, value) => sum + value, 0) / temps.length : null;
          const avgChip = card.querySelector(".tyre-avg");
          avgChip.className = "tyre-avg " + ctx.tyreClass(avgTemp);
          card.querySelector(".t-avg").textContent = avgTemp != null ? Math.round(avgTemp) : "–";
          card.querySelector(".t-pressure").textContent = `${tyre.pressure_kpa.toFixed(1)} kPa`;
          card.querySelector(".t-brake").textContent = `${Math.round(tyre.brake_temp_c)}`;
          const wearRemaining = Math.max(0, Math.min(100, (1 - tyre.wear_raw) * 100));
          const wearNode = card.querySelector(".t-wear");
          wearNode.textContent = wearRemaining.toFixed(1);
          wearNode.className = "t-wear " + (wearRemaining < 30 ? "neg" : wearRemaining < 60 ? "warn" : "pos");
          card.querySelector(".t-compound").textContent = tyre.compound || "–";
        });

        const timing = data.timing || [];
        if (!timing.length) {
          $("l-tower").innerHTML = `<tr><td colspan="8" class="muted">Keine Gegnerdaten in dieser Session.</td></tr>`;
        } else {
          $("l-tower").innerHTML = timing.map((entry) =>
            `<tr class="${entry.is_player ? "best" : ""}">
              <td>P${entry.position}</td>
              <td>${ctx.escapeHtml(entry.name || "–")}${entry.is_player ? ` <span class="badge ok">Du</span>` : ""}</td>
              <td>${ctx.escapeHtml(entry.car_class || "–")}</td>
              <td>${entry.laps}</td>
              <td>${entry.last_lap_s ? entry.last_lap_s.toFixed(3) : "–"}</td>
              <td>${entry.best_lap_s ? entry.best_lap_s.toFixed(3) : "–"}</td>
              <td>${entry.position === 1 ? "Leader" : `+${entry.gap_s.toFixed(3)}`}</td>
              <td>${entry.in_pits ? `<span class="badge info">Box</span>` : ""}</td>
            </tr>`).join("");
        }
      }

      let timer = null;
      let busy = false;
      const tick = async () => {
        if (ctx.stale()) {
          clearInterval(timer);
          return;
        }
        if (busy) return;
        busy = true;
        try {
          const data = await ctx.api("/api/live");
          if (ctx.stale()) {
            clearInterval(timer);
            return;
          }
          paint(data);
        } catch (error) {
          if (ctx.stale()) { clearInterval(timer); return; }
          $("l-status").textContent = "Fehler";
          $("l-status").className = "badge bad";
        } finally {
          busy = false;
        }
      };
      await tick();
      timer = setInterval(tick, 450);
    },
  });
})();
