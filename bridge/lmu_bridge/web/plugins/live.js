/* Live tab: current frame as a live pit-wall dashboard, plus the engineer
   controls (Renningenieur / Coach) with spoken calls only. */
(() => {
  "use strict";
  const D = window.Dashboard;
  const WHEEL_NAMES = ["VL", "VR", "HL", "HR"];
  const VOICE_KEY = "lmu_coach_voice";

  function formatClock(totalSeconds) {
    const total = Math.max(0, Math.round(Number(totalSeconds) || 0));
    if (total <= 0) return "–";
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const seconds = total % 60;
    if (hours > 0) return `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
    return `${minutes}:${String(seconds).padStart(2, "0")}`;
  }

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

          <div class="card live-engineer span-3">
            <div class="engineer-head">
              <div>
                <h3>Ingenieur <span class="badge" id="e-badge">–</span></h3>
                <div class="note" id="e-status">Nur Sprachausgabe – keine Textmeldungen.</div>
              </div>
              <div class="engineer-actions">
                <button class="btn small" type="button" id="e-voice">Stimme: –</button>
                <button class="btn small ghost" type="button" id="e-pc">PC-Stimme</button>
                <button class="btn small ghost" type="button" id="e-test">Funkcheck</button>
              </div>
            </div>
            <div class="engineer-row">
              <span class="label">Modus</span>
              <div class="engineer-pills" id="e-modes"></div>
            </div>
            <div class="engineer-row">
              <span class="label">Ansage</span>
              <div class="engineer-pills" id="e-levels"></div>
            </div>
            <div class="note" id="e-pc-note"></div>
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
              <div class="live-stat"><div class="label">Restzeit</div><div class="val" id="l-remaining">–</div></div>
              <div class="live-stat"><div class="label">Abstand</div><div class="val" id="l-gap" style="font-size:14px;line-height:1.5">–</div></div>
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

      // -- engineer: controls and spoken calls (no text output) --------------
      const synth = "speechSynthesis" in window ? window.speechSynthesis : null;
      let germanVoice = null;
      const pickVoice = () => {
        if (!synth) return null;
        const voices = typeof synth.getVoices === "function" ? synth.getVoices() : [];
        germanVoice = voices.find((voice) => /^de([-_]|$)/i.test(voice.lang || "")) || null;
        return germanVoice;
      };
      if (synth) {
        pickVoice();
        if (typeof synth.addEventListener === "function") synth.addEventListener("voiceschanged", pickVoice);
      }
      let voiceOn = true;
      try {
        if (localStorage.getItem(VOICE_KEY) === "0") voiceOn = false;
      } catch (_) { /* storage blocked */ }

      const speak = (event) => {
        if (!voiceOn || !synth || !event) return;
        if (event.spoken_pc) return;
        if (typeof event.age_s === "number" && event.age_s > 10) return;
        const speech = String(event.speech || "").trim();
        if (!speech) return;
        const utterance = new SpeechSynthesisUtterance(speech);
        utterance.lang = "de-DE";
        const voice = germanVoice || pickVoice();
        if (voice) utterance.voice = voice;
        utterance.rate = 1.05;
        synth.speak(utterance);
      };

      const voiceButton = $("e-voice");
      const paintVoiceButton = () => {
        if (!voiceButton) return;
        voiceButton.textContent = !synth ? "Stimme: nicht verfügbar" : voiceOn ? "Stimme: AN" : "Stimme: AUS";
        voiceButton.classList.toggle("primary", Boolean(synth) && voiceOn);
        voiceButton.classList.toggle("ghost", !synth || !voiceOn);
        voiceButton.disabled = !synth;
      };
      paintVoiceButton();
      if (voiceButton) {
        voiceButton.addEventListener("click", () => {
          if (!synth) return;
          voiceOn = !voiceOn;
          try { localStorage.setItem(VOICE_KEY, voiceOn ? "1" : "0"); } catch (_) { /* storage blocked */ }
          if (!voiceOn) synth.cancel();
          paintVoiceButton();
        });
      }

      const paintPc = (pc) => {
        const button = $("e-pc");
        const note = $("e-pc-note");
        if (!button || !note) return;
        if (!pc) {
          button.disabled = true;
          button.textContent = "PC-Stimme";
          note.textContent = "";
          return;
        }
        button.disabled = !pc.available;
        if (!pc.available) {
          button.textContent = "PC-Stimme: nicht verfügbar";
          note.textContent = pc.detail || "Die PC-Stimme ist auf diesem System nicht verfügbar.";
        } else if (pc.enabled) {
          if (pc.active) {
            button.textContent = `PC-Stimme: AN${pc.voice ? ` (${pc.voice})` : ""}`;
            note.textContent = pc.note || "Die Ansagen laufen über den PC-Lautsprecher.";
          } else if (pc.detail) {
            button.textContent = "PC-Stimme: Fehler";
            note.textContent = pc.detail;
          } else {
            button.textContent = "PC-Stimme startet…";
            note.textContent = "";
          }
        } else {
          button.textContent = "PC-Stimme: AUS";
          note.textContent = pc.detail || "Die Ansagen laufen über die Browser-Stimme.";
        }
        button.classList.toggle("primary", Boolean(pc.enabled && pc.active));
        button.classList.toggle("ghost", !(pc.enabled && pc.active));
      };

      let modeKey = "";
      let levelKey = "";
      const paintPills = (container, items, activeId, onPick) => {
        if (!container) return;
        container.innerHTML = "";
        for (const item of items) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "btn small " + (item.id === activeId ? "primary" : "ghost");
          button.textContent = item.label;
          button.addEventListener("click", () => onPick(item.id));
          container.appendChild(button);
        }
      };

      let coach = null;
      let after = -1;
      let coachBusy = false;
      let coachTimer = null;
      let engineerError = "";
      let engineerErrorUntil = 0;

      const setEngineerError = (message) => {
        engineerError = message;
        engineerErrorUntil = Date.now() + 5000;
        const status = $("e-status");
        if (status) status.textContent = message;
      };

      const postCoach = async (path) => {
        try {
          await ctx.api(path, { method: "POST" });
          engineerErrorUntil = 0;
        } catch (error) {
          setEngineerError(`Aktion fehlgeschlagen: ${error.message}`);
        }
        await tickCoach();
      };

      $("e-pc").addEventListener("click", () => {
        if (!coach || !coach.pc_voice || !coach.pc_voice.available) return;
        postCoach(`/api/coach/voice?enabled=${coach.pc_voice.enabled ? "false" : "true"}`);
      });
      $("e-test").addEventListener("click", () => postCoach("/api/coach/test"));

      const paintEngineer = (data) => {
        const badge = $("e-badge");
        if (badge) {
          badge.textContent = data.mode_label || "–";
          badge.className = "badge ok";
        }
        const status = $("e-status");
        if (status) {
          if (engineerError && Date.now() < engineerErrorUntil) {
            status.textContent = engineerError;
          } else {
            status.textContent = data.connected
              ? `Nur Sprachausgabe · ${data.mode_label} · Ansage ${data.level_label}`
              : "Warte auf LMU – die Steuerung ist bereit.";
          }
        }
        const modes = Array.isArray(data.modes) ? data.modes : [];
        const levels = Array.isArray(data.levels) ? data.levels : [];
        const nextModeKey = `${data.mode}|${modes.map((item) => `${item.id}:${item.label}`).join(",")}`;
        if (nextModeKey !== modeKey) {
          modeKey = nextModeKey;
          paintPills($("e-modes"), modes, data.mode, (id) => postCoach(`/api/coach/mode?mode=${encodeURIComponent(id)}`));
        }
        const nextLevelKey = `${data.level}|${levels.map((item) => `${item.id}:${item.label}`).join(",")}`;
        if (nextLevelKey !== levelKey) {
          levelKey = nextLevelKey;
          paintPills($("e-levels"), levels, data.level, (id) => postCoach(`/api/coach/settings?level=${encodeURIComponent(id)}`));
        }
        paintPc(data.pc_voice);
      };

      const tickCoach = async () => {
        if (ctx.stale()) {
          clearInterval(coachTimer);
          return;
        }
        if (coachBusy) return;
        coachBusy = true;
        try {
          const data = await ctx.api(`/api/coach?after=${after}`);
          if (ctx.stale()) {
            clearInterval(coachTimer);
            return;
          }
          coach = data;
          paintEngineer(data);
          const events = Array.isArray(data.events) ? data.events : [];
          if (events.length) {
            const fresh = events.filter((event) =>
              !event.spoken_pc && !(typeof event.age_s === "number" && event.age_s > 10)).slice(-8);
            // One interrupt per poll: a high-priority call flushes older speech
            // once, then every call of this batch is spoken in order.
            if (fresh.some((event) => event.priority === "high")) synth?.cancel();
            fresh.forEach(speak);
          }
          after = Number(data.seq) || 0;
        } catch (error) {
          if (ctx.stale()) { clearInterval(coachTimer); return; }
          setEngineerError(`Ingenieur nicht erreichbar: ${error.message}`);
        } finally {
          coachBusy = false;
        }
      };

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
        setText("l-remaining", formatClock(data.session_time_remaining_s));
        const gapParts = [];
        if (data.gap_ahead_s > 0) gapParts.push(`vorn ${Number(data.gap_ahead_s).toFixed(1)} s`);
        if (data.gap_behind_s > 0) gapParts.push(`hinten ${Number(data.gap_behind_s).toFixed(1)} s`);
        setText("l-gap", gapParts.length ? gapParts.join(" · ") : "–");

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
      await tickCoach();
      coachTimer = setInterval(tickCoach, 500);
    },
  });
})();
