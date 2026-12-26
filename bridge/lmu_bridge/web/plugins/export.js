/* Session & Excel tab: session overview and automatic track Excel files. */
(() => {
  "use strict";
  const D = window.Dashboard;

  function trackFileName(track) {
    const safe = String(track || "").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "Strecke";
    return `LMU_${safe}.xlsx`;
  }

  window.Dashboard.register({
    id: "export",
    async mount(el, ctx) {
      const sessionId = ctx.state.sessionId;
      const [detail, evaluation, settings] = await Promise.all([
        ctx.api(`/api/sessions/${encodeURIComponent(sessionId)}`),
        ctx.api(`/api/laps/evaluation?session=${encodeURIComponent(sessionId)}`),
        ctx.api(`/api/excel/settings`),
      ]);
      if (ctx.stale()) return;
      const conditions = detail.conditions || {};
      const fileName = trackFileName(detail.track);
      const hasLaps = (detail.laps || []).length > 0;

      el.innerHTML = `
        <div class="card">
          <h3>Session</h3>
          <div class="info-grid">
            <div class="info-item"><div class="label">Strecke</div><div class="val">${ctx.escapeHtml(detail.track || "–")}</div></div>
            <div class="info-item"><div class="label">Auto</div><div class="val">${ctx.escapeHtml(detail.car || "–")}${detail.car_class ? ` · ${ctx.escapeHtml(detail.car_class)}` : ""}</div></div>
            <div class="info-item"><div class="label">Session-Typ</div><div class="val">${ctx.escapeHtml(ctx.sessionTypeLabel(detail.session_type))}</div></div>
            <div class="info-item"><div class="label">Datum</div><div class="val">${ctx.escapeHtml(ctx.dateLabel(detail.started_at))}</div></div>
            <div class="info-item"><div class="label">Runden</div><div class="val">${evaluation.lap_count} · ${evaluation.valid_count} gültig</div></div>
            <div class="info-item"><div class="label">Bestzeit</div><div class="val" style="color:${ctx.palette.lime}">${ctx.fmtTime(evaluation.best_lap_ms)}</div></div>
            <div class="info-item"><div class="label">Theoretische Bestzeit</div><div class="val">${ctx.fmtTime(evaluation.theoretical_best_ms)}</div></div>
            <div class="info-item"><div class="label">Bedingungen</div><div class="val">${conditions.air_temp_c != null ? `${Number(conditions.air_temp_c).toFixed(0)} °C Luft · ${Number(conditions.track_temp_c || 0).toFixed(0)} °C Strecke` : "–"}</div></div>
          </div>
        </div>

        <div class="card">
          <h3>Excel automatisch speichern</h3>
          <div class="export-box">
            <div class="field">
              <label>Ordner</label>
              <div class="val folder-path" id="x-folder"></div>
            </div>
            <button id="choose-folder" class="btn primary" type="button">📁 Ordner wählen</button>
          </div>
          <p class="note" id="x-status" style="margin-top:12px"></p>
          <div id="x-last" style="margin-top:14px"></div>
          <p class="note" style="margin-top:14px">
            Die Bridge schreibt jede Runde automatisch in <strong>${ctx.escapeHtml(fileName)}</strong>.
            Alle Sessions auf dieser Strecke landen in derselben Datei.
          </p>
          <ul class="sheet-list">
            <li><strong>Ein Tabellenblatt pro Auto</strong> – alle Runden aller Sessions auf dieser Strecke</li>
            <li><strong>Spalten</strong> – Runde, Datum, Session-Typ, Zeit, Abstand, Sektoren, Gültig, Hinweis, Top-Speed, Ø-Speed, Kraftstoff, Position</li>
            <li><strong>Streckenbedingungen</strong> – Grip, Nässe, Regen, Luft- und Streckentemperatur pro Runde</li>
          </ul>
          <p class="note">Die Tabelle hat eine Filterzeile. Damit sortierst du nach Datum, Grip oder Nässe.</p>
          ${hasLaps ? "" : `<div class="notice" style="margin-top:14px"><div><strong>Diese Session hat noch keine Runden.</strong> Das Excel erhält keine Zeilen aus dieser Session.</div></div>`}
        </div>`;

      const folderEl = el.querySelector("#x-folder");
      const statusEl = el.querySelector("#x-status");
      const lastEl = el.querySelector("#x-last");
      const button = el.querySelector("#choose-folder");

      function showFolder(folder) {
        folderEl.textContent = folder || "–";
      }
      function showStatus(text, error) {
        statusEl.textContent = text || "";
        statusEl.style.color = error ? ctx.palette.red || "#ff5a72" : "";
      }
      function renderLast(last) {
        if (!last || last.ok == null) {
          lastEl.innerHTML = `<p class="note">Noch kein automatischer Schreibvorgang.</p>`;
          return;
        }
        const when = ctx.escapeHtml(ctx.dateLabel(last.time));
        const path = ctx.escapeHtml(last.path || "");
        if (last.ok) {
          lastEl.innerHTML = `<div class="notice ok"><div>
            <strong>Letzter Schreibvorgang: erfolgreich</strong> · ${when}<br>
            <span class="note">${path}</span></div></div>`;
        } else {
          lastEl.innerHTML = `<div class="notice"><div>
            <strong>Warnung: Letzter Schreibvorgang fehlgeschlagen</strong> · ${when}<br>
            ${ctx.escapeHtml(last.error || "Unbekannter Fehler")}<br>
            <span class="note">${path}</span><br>
            <span class="note">Die Bridge versucht es bei der nächsten Runde erneut.</span></div></div>`;
        }
      }
      async function refreshLast() {
        try {
          const fresh = await ctx.api("/api/excel/settings");
          if (!ctx.stale()) renderLast(fresh.last_write);
        } catch (_) {
          // Keep the shown status when the bridge is busy.
        }
      }

      showFolder(settings.folder);
      renderLast(settings.last_write);
      if (settings.is_default) {
        showStatus("Standardordner. Du kannst einen anderen Ordner wählen.");
      }
      const timer = setInterval(() => {
        if (ctx.stale()) { clearInterval(timer); return; }
        refreshLast();
      }, 4000);

      button.addEventListener("click", async () => {
        button.disabled = true;
        showStatus("Ordner-Dialog ist am PC geöffnet …");
        try {
          const result = await ctx.api(`/api/excel/folder/choose?session=${encodeURIComponent(sessionId)}`, {
            method: "POST",
          });
          if (ctx.stale()) return;
          if (result.cancelled) {
            showStatus("Kein Ordner gewählt. Der Ordner bleibt unverändert.");
          } else {
            showFolder(result.folder);
            if (result.error) {
              showStatus(`Ordner gespeichert, aber das Schreiben ist fehlgeschlagen: ${result.error}`, true);
            } else {
              showStatus("Ordner gespeichert. Neue Runden schreibt die Bridge automatisch dorthin.");
            }
            refreshLast();
          }
        } catch (err) {
          showStatus(`Ordner-Dialog konnte nicht geöffnet werden: ${err.message || err}`, true);
        } finally {
          button.disabled = false;
        }
      });
    },
  });
})();
