package com.lmulaptimer.neu.ui.tabs

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lmulaptimer.neu.data.Repo
import com.lmulaptimer.neu.data.arr
import com.lmulaptimer.neu.data.bool
import com.lmulaptimer.neu.data.int
import com.lmulaptimer.neu.data.num
import com.lmulaptimer.neu.data.obj
import com.lmulaptimer.neu.data.str
import com.lmulaptimer.neu.ui.Bad
import com.lmulaptimer.neu.ui.InfoGrid
import com.lmulaptimer.neu.ui.Label
import com.lmulaptimer.neu.ui.Notice
import com.lmulaptimer.neu.ui.NoticeTone
import com.lmulaptimer.neu.ui.Panel
import com.lmulaptimer.neu.ui.PillButton
import com.lmulaptimer.neu.ui.SectionTitle
import com.lmulaptimer.neu.ui.TextDim
import com.lmulaptimer.neu.ui.TextMuted
import com.lmulaptimer.neu.ui.dateLabel
import com.lmulaptimer.neu.ui.fmtTime
import com.lmulaptimer.neu.ui.sessionTypeLabel
import com.lmulaptimer.neu.ui.trackFileName
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.util.Locale

@Composable
fun ExportTab(repo: Repo, sessionId: String) {
    var detail by remember(sessionId) { mutableStateOf<JSONObject?>(null) }
    var evaluation by remember(sessionId) { mutableStateOf<JSONObject?>(null) }
    var settings by remember(sessionId) { mutableStateOf<JSONObject?>(null) }
    var failed by remember(sessionId) { mutableStateOf(false) }
    var working by remember(sessionId) { mutableStateOf(false) }
    var message by remember(sessionId) { mutableStateOf<String?>(null) }
    var messageError by remember(sessionId) { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    LaunchedEffect(sessionId) {
        val loadedDetail = repo.getObject("/api/sessions/$sessionId")
        val loadedEvaluation = repo.getObject("/api/laps/evaluation", mapOf("session" to sessionId))
        val loadedSettings = repo.getObject("/api/excel/settings")
        if (loadedDetail == null || loadedEvaluation == null || loadedSettings == null) {
            failed = true
        } else {
            detail = loadedDetail
            evaluation = loadedEvaluation
            settings = loadedSettings
        }
    }

    LaunchedEffect(sessionId) {
        while (true) {
            delay(4000)
            val fresh = repo.getObject("/api/excel/settings")
            if (fresh != null) settings = fresh
        }
    }

    val session = detail
    val stats = evaluation
    val currentSettings = settings
    if (session == null || stats == null || currentSettings == null) {
        if (failed) {
            Notice(title = "Session konnte nicht geladen werden", body = "Die Bridge antwortet nicht oder die Session fehlt.")
        } else {
            Text("Lade Session…", color = TextDim, fontSize = 13.sp, modifier = Modifier.padding(20.dp))
        }
        return
    }

    val conditions = session.obj("conditions")
    val airTemp = conditions?.num("air_temp_c")
    val trackTemp = conditions?.num("track_temp_c")
    val laps = session.arr("laps")
    val hasLaps = laps != null && laps.length() > 0
    val car = session.str("car").ifBlank { "–" } +
        session.str("car_class").let { if (it.isNotBlank()) " · $it" else "" }

    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Panel {
            SectionTitle("Session")
            InfoGrid(
                items = listOf(
                    "Strecke" to session.str("track").ifBlank { "–" },
                    "Auto" to car,
                    "Session-Typ" to sessionTypeLabel(session.str("session_type")),
                    "Datum" to dateLabel(session.str("started_at")),
                    "Runden" to "${stats.int("lap_count")} · ${stats.int("valid_count")} gültig",
                    "Bestzeit" to fmtTime(stats.num("best_lap_ms")),
                    "Theoretische Bestzeit" to fmtTime(stats.num("theoretical_best_ms")),
                    "Bedingungen" to if (airTemp != null) {
                        "%.0f °C Luft · %.0f °C Strecke".format(Locale.US, airTemp, trackTemp ?: 0.0)
                    } else "–",
                ),
                columns = 2,
            )
        }

        Panel {
            SectionTitle("Excel automatisch speichern")
            Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Label("Ordner")
                val pathShape = RoundedCornerShape(10.dp)
                Text(
                    currentSettings.str("folder").ifBlank { "–" },
                    modifier = Modifier
                        .clip(pathShape)
                        .background(Color(0x0AFFFFFF))
                        .border(1.dp, Color(0x14FFFFFF), pathShape)
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    fontFamily = FontFamily.Monospace,
                    fontSize = 12.sp,
                    color = TextMuted,
                )
            }
            PillButton(
                text = if (working) "Ordner-Dialog läuft…" else "📁 Ordner wählen",
                onClick = {
                    if (working) return@PillButton
                    working = true
                    message = "Ordner-Dialog ist am PC geöffnet …"
                    messageError = false
                    scope.launch {
                        val result = repo.postLongObject(
                            "/api/excel/folder/choose",
                            mapOf("session" to sessionId),
                        )
                        if (result == null) {
                            message = "Ordner-Dialog konnte nicht geöffnet werden: Die Bridge antwortet nicht."
                            messageError = true
                        } else if (result.bool("cancelled")) {
                            message = "Kein Ordner gewählt. Der Ordner bleibt unverändert."
                            messageError = false
                        } else {
                            val fresh = repo.getObject("/api/excel/settings")
                            if (fresh != null) settings = fresh
                            val error = result.str("error")
                            if (error.isNotBlank()) {
                                message = "Ordner gespeichert, aber das Schreiben ist fehlgeschlagen: $error"
                                messageError = true
                            } else {
                                message = "Ordner gespeichert. Neue Runden schreibt die Bridge automatisch dorthin."
                                messageError = false
                            }
                        }
                        working = false
                    }
                },
                primary = true,
                enabled = !working,
            )
            val statusText = message
                ?: if (currentSettings.bool("is_default")) "Standardordner. Du kannst einen anderen Ordner wählen." else null
            if (statusText != null) {
                Text(statusText, fontSize = 11.sp, color = if (messageError) Bad else TextDim)
            }

            val last = currentSettings.obj("last_write")
            when {
                last == null || !last.has("ok") || last.isNull("ok") -> {
                    Text("Noch kein automatischer Schreibvorgang.", fontSize = 11.sp, color = TextDim)
                }
                last.bool("ok") -> {
                    Notice(
                        title = "Letzter Schreibvorgang: erfolgreich · ${dateLabel(last.str("time"))}",
                        body = last.str("path"),
                        tone = NoticeTone.Ok,
                    )
                }
                else -> {
                    Notice(
                        title = "Warnung: Letzter Schreibvorgang fehlgeschlagen · ${dateLabel(last.str("time"))}",
                        body = "${last.str("error").ifBlank { "Unbekannter Fehler" }}\n${last.str("path")}\nDie Bridge versucht es bei der nächsten Runde erneut.",
                        tone = NoticeTone.Warn,
                    )
                }
            }

            Text(
                "Die Bridge schreibt jede Runde automatisch in ${trackFileName(session.str("track"))}. Alle Sessions auf dieser Strecke landen in derselben Datei.",
                fontSize = 11.sp,
                color = TextDim,
                lineHeight = 16.sp,
            )
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Bullet("Ein Tabellenblatt pro Auto – alle Runden aller Sessions auf dieser Strecke")
                Bullet("Spalten – Runde, Datum, Session-Typ, Zeit, Abstand, Sektoren, Gültig, Hinweis, Top-Speed, Ø-Speed, Kraftstoff, Position")
                Bullet("Streckenbedingungen – Grip, Nässe, Regen, Luft- und Streckentemperatur pro Runde")
            }
            Text(
                "Die Tabelle hat eine Filterzeile. Damit sortierst du nach Datum, Grip oder Nässe.",
                fontSize = 11.sp,
                color = TextDim,
            )
            if (!hasLaps) {
                Notice(
                    title = "Diese Session hat noch keine Runden.",
                    body = "Das Excel erhält keine Zeilen aus dieser Session.",
                )
            }
        }
    }
}

@Composable
private fun Bullet(text: String) {
    Text("•  $text", fontSize = 12.sp, color = TextMuted, lineHeight = 17.sp)
}
