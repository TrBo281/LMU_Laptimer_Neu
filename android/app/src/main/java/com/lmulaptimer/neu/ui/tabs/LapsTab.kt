package com.lmulaptimer.neu.ui.tabs

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lmulaptimer.neu.data.Repo
import com.lmulaptimer.neu.data.arr
import com.lmulaptimer.neu.data.bool
import com.lmulaptimer.neu.data.int
import com.lmulaptimer.neu.data.num
import com.lmulaptimer.neu.data.objects
import com.lmulaptimer.neu.data.str
import com.lmulaptimer.neu.ui.Badge
import com.lmulaptimer.neu.ui.BadgeTone
import com.lmulaptimer.neu.ui.ChartSeries
import com.lmulaptimer.neu.ui.EmptyState
import com.lmulaptimer.neu.ui.KpiGrid
import com.lmulaptimer.neu.ui.KpiItem
import com.lmulaptimer.neu.ui.KpiTone
import com.lmulaptimer.neu.ui.Label
import com.lmulaptimer.neu.ui.Lime
import com.lmulaptimer.neu.ui.LineChart
import com.lmulaptimer.neu.ui.Notice
import com.lmulaptimer.neu.ui.Panel
import com.lmulaptimer.neu.ui.SectionTitle
import com.lmulaptimer.neu.ui.TextDim
import com.lmulaptimer.neu.ui.TextMain
import com.lmulaptimer.neu.ui.deltaMsColor
import com.lmulaptimer.neu.ui.fmtDeltaMs
import com.lmulaptimer.neu.ui.fmtSeconds
import com.lmulaptimer.neu.ui.fmtTime
import com.lmulaptimer.neu.ui.reasonLabels
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.util.Locale
import kotlin.math.max

@Composable
fun LapsTab(repo: Repo, sessionId: String, onOpenLap: (String) -> Unit) {
    var data by remember(sessionId) { mutableStateOf<JSONObject?>(null) }
    var failed by remember(sessionId) { mutableStateOf(false) }

    LaunchedEffect(sessionId) {
        data = null
        failed = false
        val result = repo.getObject(
            "/api/laps/evaluation",
            mapOf("session" to sessionId),
        )
        if (result == null) failed = true else data = result
    }

    val evaluation = data
    if (evaluation == null) {
        if (failed) {
            Notice(title = "Runden konnten nicht geladen werden", body = "Die Bridge antwortet nicht oder die Session fehlt.")
        } else {
            Text("Lade Runden…", color = TextDim, fontSize = 13.sp, modifier = Modifier.padding(20.dp))
        }
        return
    }

    val laps = evaluation.arr("laps")?.objects().orEmpty()
    if (laps.isEmpty()) {
        EmptyState(
            title = "Noch keine Runde in dieser Session",
            body = "Die erste Runde erscheint, sobald du die Ziellinie überfährst.",
        )
        return
    }

    val bestMs = evaluation.num("best_lap_ms")
    val theoretical = evaluation.num("theoretical_best_ms")
    val average = evaluation.num("average_ms")
    val stddev = evaluation.num("stddev_ms")

    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        KpiGrid(
            listOf(
                KpiItem(
                    label = "Bestzeit",
                    value = fmtTime(bestMs),
                    sub = "${evaluation.int("valid_count")} gültige von ${evaluation.int("lap_count")} Runden",
                    tone = KpiTone.Accent,
                ),
                KpiItem(
                    label = "Theoretische Bestzeit",
                    value = fmtTime(theoretical),
                    sub = if (theoretical != null && bestMs != null) "Potenzial ${fmtDeltaMs(theoretical - bestMs)} s" else "Besten Sektoren",
                ),
                KpiItem(label = "Durchschnitt", value = fmtTime(average), sub = "gültige Runden"),
                KpiItem(label = "Konstanz", value = if (stddev != null) "${fmtSeconds(stddev / 1000.0)} s" else "–", sub = "Standardabweichung"),
            )
        )

        LapChart(laps)

        Panel {
            SectionTitle("Alle Runden", "Zeile antippen für Telemetrie")
            LapTable(laps, onOpenLap)
        }
    }
}

@Composable
private fun LapChart(laps: List<JSONObject>) {
    val timed = laps.filter { (it.num("lap_time_ms") ?: 0.0) > 0 }
    val xs = timed.map { it.int("lap_number").toFloat() }
    val ys = timed.map { ((it.num("lap_time_ms") ?: 0.0) / 1000.0).toFloat() }
    if (xs.isEmpty()) return
    val min = ys.min()
    val max = ys.max()
    val pad = max((max - min) * 0.25f, 0.4f)

    Panel {
        SectionTitle("Rundenzeiten-Verlauf", "Rundenzeit (s)")
        LineChart(
            series = listOf(
                ChartSeries(
                    xs = xs,
                    ys = ys,
                    color = Lime,
                    width = 2f,
                    markers = true,
                    fill = Color(0x1A27E88D),
                    fillBase = min - pad,
                )
            ),
            xMin = xs.min() - 0.5f,
            xMax = xs.max() + 0.5f,
            yMin = min - pad,
            yMax = max + pad,
            formatY = { "%.1f".format(Locale.US, it) },
            formatX = { "R${Math.round(it)}" },
            modifier = Modifier.fillMaxWidth().height(200.dp),
        )
    }
}

@Composable
private fun LapTable(laps: List<JSONObject>, onOpenLap: (String) -> Unit) {
    val scroll = rememberScrollState()
    Column(Modifier.fillMaxWidth().horizontalScroll(scroll)) {
        Row(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
            HeaderCell("Runde", 52.dp, false)
            HeaderCell("Zeit", 88.dp)
            HeaderCell("Abstand", 88.dp)
            HeaderCell("S1 (s)", 62.dp)
            HeaderCell("S2 (s)", 62.dp)
            HeaderCell("S3 (s)", 62.dp)
            HeaderCell("Status", 110.dp)
            HeaderCell("Top-Speed", 88.dp)
            HeaderCell("Kraftstoff", 86.dp)
        }
        laps.forEach { lap ->
            val isBest = lap.bool("is_best")
            val valid = lap.bool("valid")
            val delta = lap.num("delta_to_best_ms")
            val reasons = lap.arr("invalid_reasons")?.let { array ->
                (0 until array.length()).mapNotNull { array.optString(it).takeIf { s -> s.isNotBlank() } }
            }.orEmpty()
            val rowShape = RoundedCornerShape(10.dp)
            Row(
                Modifier
                    .fillMaxWidth()
                    .clip(rowShape)
                    .background(if (isBest) Color(0x1427E88D) else Color.Transparent)
                    .clickable { onOpenLap(lap.str("id")) }
                    .padding(vertical = 9.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Cell("${lap.int("lap_number")}", 52.dp, false)
                Cell(fmtTime(lap.num("lap_time_ms")), 88.dp, color = if (isBest) Lime else TextMain, bold = isBest)
                if (isBest) {
                    Cell("Bestzeit", 88.dp, color = Lime, bold = true)
                } else {
                    Cell(fmtDeltaMs(delta), 88.dp, color = deltaMsColor(delta))
                }
                Cell(if ((lap.num("sector1_ms") ?: 0.0) > 0) fmtSeconds((lap.num("sector1_ms") ?: 0.0) / 1000.0) else "–", 62.dp)
                Cell(if ((lap.num("sector2_ms") ?: 0.0) > 0) fmtSeconds((lap.num("sector2_ms") ?: 0.0) / 1000.0) else "–", 62.dp)
                Cell(if ((lap.num("sector3_ms") ?: 0.0) > 0) fmtSeconds((lap.num("sector3_ms") ?: 0.0) / 1000.0) else "–", 62.dp)
                Box(Modifier.width(110.dp), contentAlignment = Alignment.CenterStart) {
                    if (valid) {
                        Badge("Gültig", BadgeTone.Ok)
                    } else {
                        Badge(reasonLabels(reasons).ifBlank { "Ungültig" }, BadgeTone.Bad)
                    }
                }
                Cell(lap.num("top_speed_kmh")?.let { "%.1f".format(Locale.US, it) } ?: "–", 88.dp)
                Cell(lap.num("fuel_used_l")?.let { "%.2f".format(Locale.US, it) } ?: "–", 86.dp)
            }
        }
    }
}

@Composable
private fun HeaderCell(text: String, width: Dp, end: Boolean = true) {
    Box(Modifier.width(width).padding(horizontal = 4.dp), contentAlignment = if (end) Alignment.CenterEnd else Alignment.CenterStart) {
        Label(text, modifier = Modifier)
    }
}

@Composable
private fun Cell(
    text: String,
    width: Dp,
    end: Boolean = true,
    color: Color = TextMain,
    bold: Boolean = false,
) {
    Text(
        text,
        modifier = Modifier.width(width).padding(horizontal = 4.dp),
        fontSize = 12.sp,
        color = color,
        fontWeight = if (bold) FontWeight.SemiBold else FontWeight.Normal,
        textAlign = if (end) TextAlign.End else TextAlign.Start,
        maxLines = 1,
    )
}
