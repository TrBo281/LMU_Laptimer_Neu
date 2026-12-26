package com.lmulaptimer.neu.ui.tabs

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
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
import com.lmulaptimer.neu.data.doubleOrNull
import com.lmulaptimer.neu.data.doubles
import com.lmulaptimer.neu.data.int
import com.lmulaptimer.neu.data.num
import com.lmulaptimer.neu.data.objects
import com.lmulaptimer.neu.data.obj
import com.lmulaptimer.neu.data.str
import com.lmulaptimer.neu.ui.Bad
import com.lmulaptimer.neu.ui.ChartSeries
import com.lmulaptimer.neu.ui.EmptyState
import com.lmulaptimer.neu.ui.KpiGrid
import com.lmulaptimer.neu.ui.KpiItem
import com.lmulaptimer.neu.ui.KpiTone
import com.lmulaptimer.neu.ui.Lime
import com.lmulaptimer.neu.ui.LineChart
import com.lmulaptimer.neu.ui.MapTrace
import com.lmulaptimer.neu.ui.Notice
import com.lmulaptimer.neu.ui.Panel
import com.lmulaptimer.neu.ui.Picker
import com.lmulaptimer.neu.ui.PickerOption
import com.lmulaptimer.neu.ui.PillButton
import com.lmulaptimer.neu.ui.SectionTitle
import com.lmulaptimer.neu.ui.TextDim
import com.lmulaptimer.neu.ui.TextMain
import com.lmulaptimer.neu.ui.TextMuted
import com.lmulaptimer.neu.ui.TrackMap
import com.lmulaptimer.neu.ui.Violet
import com.lmulaptimer.neu.ui.Warn
import com.lmulaptimer.neu.ui.dateLabel
import com.lmulaptimer.neu.ui.deltaColor
import com.lmulaptimer.neu.ui.fmtDelta
import com.lmulaptimer.neu.ui.fmtSeconds
import com.lmulaptimer.neu.ui.fmtTime
import com.lmulaptimer.neu.ui.mapUsable
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

private fun JSONArray?.toNullableDoubles(): List<Double?> =
    if (this == null) emptyList() else (0 until length()).map { doubleOrNull(it) }

private fun channel(source: JSONObject?, key: String): List<Float?> =
    source?.arr(key)?.toNullableDoubles()?.map { it?.toFloat() } ?: emptyList()

@Composable
fun TelemetryTab(repo: Repo, sessionId: String, initialLapId: String?) {
    var detail by remember(sessionId) { mutableStateOf<JSONObject?>(null) }
    var bests by remember(sessionId) { mutableStateOf<JSONObject?>(null) }
    var loaded by remember(sessionId) { mutableStateOf(false) }
    var refId by remember(sessionId) { mutableStateOf<String?>(null) }
    var targetId by remember(sessionId) { mutableStateOf<String?>(initialLapId) }
    var compare by remember(sessionId) { mutableStateOf<JSONObject?>(null) }
    var compareError by remember(sessionId) { mutableStateOf(false) }
    var zoom by remember(sessionId) { mutableStateOf<Pair<Float, Float>?>(null) }

    LaunchedEffect(sessionId) {
        detail = repo.getObject("/api/sessions/$sessionId")
        bests = repo.getObject("/api/telemetry/bests", mapOf("session" to sessionId))
        loaded = true
    }

    val detailData = detail
    if (!loaded || detailData == null) {
        if (loaded) {
            Notice(title = "Session konnte nicht geladen werden", body = "Die Bridge antwortet nicht oder die Session fehlt.")
        } else {
            Text("Lade Telemetrie…", color = TextDim, fontSize = 13.sp, modifier = Modifier.padding(20.dp))
        }
        return
    }

    val laps = detailData.arr("laps")?.objects().orEmpty().filter { (it.int("sample_count") ?: 0) > 0 }
    if (laps.isEmpty()) {
        EmptyState(
            title = "Noch keine Telemetrie vorhanden",
            body = "Fahre eine Runde, um Gas-, Brems- und Speed-Graphen zu sehen.",
        )
        return
    }

    val usable = laps.filter { it.bool("valid") && !it.bool("out_lap") && (it.num("lap_time_ms") ?: 0.0) > 0.0 }
    val ordered = (if (usable.isNotEmpty()) usable else laps).sortedBy { it.num("lap_time_ms") ?: 0.0 }
    val rest = laps.filter { lap -> ordered.none { it.str("id") == lap.str("id") } }
    val options = ordered + rest

    val records = buildList {
        val classBest = bests?.obj("class_best")
        val carBest = bests?.obj("car_best")
        if (classBest != null && classBest.str("value").isNotBlank()) add(classBest)
        if (carBest != null && carBest.str("value").isNotBlank()) add(carBest)
    }
    fun recordLabel(entry: JSONObject): String {
        val time = fmtTime(entry.num("lap_time_ms"))
        val where = if (entry.str("session_id") == sessionId) "diese Session" else dateLabel(entry.str("started_at"))
        return if (entry.str("kind") == "class") {
            "Klasse ${entry.str("car_class").ifBlank { "–" }} · $time · ${entry.str("car").ifBlank { "?" }} · $where"
        } else {
            "Eigenes Auto ${entry.str("car").ifBlank { "–" }} · $time · $where"
        }
    }
    fun lapLabel(lap: JSONObject): String =
        "Runde ${lap.int("lap_number")} · ${fmtTime(lap.num("lap_time_ms"))}${if (lap.bool("valid")) "" else " · ungültig"}"

    val pickerOptions = buildList {
        records.forEach { add(PickerOption(it.str("value"), recordLabel(it))) }
        options.forEach { add(PickerOption(it.str("id"), lapLabel(it))) }
    }
    val validKeys = pickerOptions.map { it.value }.toSet()

    val effectiveRef = refId?.takeIf { it in validKeys } ?: ordered.first().str("id")
    val effectiveTarget = targetId?.takeIf { it in validKeys }
        ?: (ordered.getOrNull(1) ?: ordered.first()).str("id")

    LaunchedEffect(sessionId, effectiveRef, effectiveTarget) {
        val result = repo.getObject(
            "/api/telemetry/compare",
            mapOf("session" to sessionId, "ref" to effectiveRef, "lap" to effectiveTarget),
        )
        if (result == null) {
            compare = null
            compareError = true
        } else {
            compare = result
            compareError = false
        }
    }

    val data = compare
    if (data == null) {
        if (compareError) {
            Notice(title = "Vergleich konnte nicht geladen werden", body = "Die Bridge antwortet nicht oder die Runden fehlen.")
        } else {
            Text("Lade Vergleich…", color = TextDim, fontSize = 13.sp, modifier = Modifier.padding(20.dp))
        }
        return
    }

    val ref = data.obj("ref_channels")
    val target = data.obj("target_channels")
    val xs = data.arr("distance_m")?.doubles().orEmpty().map { it.toFloat() }
    if (xs.isEmpty()) {
        Notice(title = "Keine Telemetriedaten", body = "Für diese Runden sind keine Messpunkte gespeichert.")
        return
    }

    val sameLapSelected = data.obj("ref")?.str("id") == data.obj("target")?.str("id") &&
        data.obj("ref")?.str("session_id") == data.obj("target")?.str("session_id")
    val segments = data.arr("segments")?.objects().orEmpty()
    val zones = data.arr("braking_zones")?.objects().orEmpty()

    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Panel {
            if (sameLapSelected) {
                Text("Nur eine Runde vorhanden – wähle eine zweite Runde für den Vergleich.", fontSize = 11.sp, color = TextDim)
            }
            Picker(
                label = "Referenzrunde",
                options = pickerOptions,
                selectedValue = effectiveRef,
                onSelect = { refId = it; zoom = null },
                modifier = Modifier.fillMaxWidth(),
            )
            Picker(
                label = "Vergleichsrunde",
                options = pickerOptions,
                selectedValue = effectiveTarget,
                onSelect = { targetId = it; zoom = null },
                modifier = Modifier.fillMaxWidth(),
            )
            if (zoom != null) {
                PillButton("Zoom zurücksetzen", onClick = { zoom = null })
            }
        }

        KpiGrid(
            listOf(
                KpiItem(
                    label = "Delta gesamt",
                    value = "${fmtDelta(data.num("total_delta_s"))} s",
                    sub = "Vergleich zu Referenz",
                    tone = when {
                        (data.num("total_delta_s") ?: 0.0) < 0 -> KpiTone.Positive
                        (data.num("total_delta_s") ?: 0.0) > 0 -> KpiTone.Negative
                        else -> KpiTone.Normal
                    },
                    valueColor = deltaColor(data.num("total_delta_s")),
                ),
                deltaKpi("Größter Verlust", segments.maxByOrNull { it.num("delta_s") ?: 0.0 }, worst = true),
                deltaKpi("Größter Gewinn", segments.minByOrNull { it.num("delta_s") ?: 0.0 }, worst = false),
                KpiItem(
                    label = "Bremszonen",
                    value = "${zones.size}",
                    sub = if ((data.num("length_m") ?: 0.0) > 0) {
                        "%.2f km Strecke".format(Locale.US, (data.num("length_m") ?: 0.0) / 1000.0)
                    } else "",
                ),
            )
        )

        // -- track map --------------------------------------------------------
        Panel {
            SectionTitle("Streckenkarte", "Grau Referenz · Grün Gas · Rot Bremse")
            val refTrace = MapTrace(
                ref?.arr("pos_x").toNullableDoubles(),
                ref?.arr("pos_z").toNullableDoubles(),
                ref?.arr("throttle").toNullableDoubles(),
                ref?.arr("brake").toNullableDoubles(),
            )
            val targetTrace = MapTrace(
                target?.arr("pos_x").toNullableDoubles(),
                target?.arr("pos_z").toNullableDoubles(),
                target?.arr("throttle").toNullableDoubles(),
                target?.arr("brake").toNullableDoubles(),
            )
            if (mapUsable(refTrace, targetTrace)) {
                TrackMap(refTrace, targetTrace, Modifier.fillMaxWidth().height(260.dp))
            } else {
                Notice(
                    title = "Keine Streckenkarte für diese Session.",
                    body = "Diese Session stammt aus einer älteren Version der Bridge und enthält keine Positionsdaten der Runde. Neue Aufzeichnungen speichern die Position automatisch, dann erscheint hier die Karte.",
                )
            }
        }

        val xMin = zoom?.first ?: xs.first()
        val xMax = zoom?.second ?: xs.last()
        val refSpeed = channel(ref, "speed_kmh")
        val targetSpeed = channel(target, "speed_kmh")
        val speedValues = (refSpeed + targetSpeed).filterNotNull()
        val speedsMin = if (speedValues.isNotEmpty()) {
            max(0f, floor(speedValues.min() / 20f) * 20f - 10f)
        } else 0f
        val speedsMax = if (speedValues.isNotEmpty()) ceil(speedValues.max() / 20f) * 20f + 10f else 300f

        Panel {
            SectionTitle("Geschwindigkeit (km/h)", "Grau Referenz · Grün Vergleich")
            LineChart(
                series = listOf(
                    ChartSeries(xs, refSpeed, TextDim, width = 1.3f, dashed = true),
                    ChartSeries(xs, targetSpeed, Lime, width = 1.8f),
                ),
                xMin = xMin,
                xMax = xMax,
                yMin = speedsMin,
                yMax = speedsMax,
                formatY = { "${it.roundToInt()}" },
                modifier = Modifier.fillMaxWidth().height(190.dp),
            )
        }

        val deltaValues = data.arr("delta_s")?.doubles().orEmpty().map { it.toFloat() }
        val maxDelta = max(0.1f, (deltaValues.maxOfOrNull { abs(it) } ?: 0.1f) * 1.15f)
        Panel {
            SectionTitle("Delta (s) · Vergleich − Referenz", "oben = langsamer")
            LineChart(
                series = listOf(
                    ChartSeries(xs, deltaValues, Warn, width = 1.8f, fill = Color(0x1FFFC46B), fillBase = 0f)
                ),
                xMin = xMin,
                xMax = xMax,
                yMin = -maxDelta,
                yMax = maxDelta,
                formatY = { value -> (if (value > 0) "+" else "") + "%.2f".format(Locale.US, value) },
                refLines = listOf(0f),
                modifier = Modifier.fillMaxWidth().height(180.dp),
            )
        }

        Panel {
            SectionTitle("Gas & Bremse (%)", "Grün Gas · Rot Bremse")
            val refThrottle = channel(ref, "throttle").map { v -> v?.let { it * 100f } }
            val refBrake = channel(ref, "brake").map { v -> v?.let { it * 100f } }
            val targetThrottle = channel(target, "throttle").map { v -> v?.let { it * 100f } }
            val targetBrake = channel(target, "brake").map { v -> v?.let { it * 100f } }
            LineChart(
                series = listOf(
                    ChartSeries(xs, refThrottle, Color(0x7327E88D), width = 1.1f),
                    ChartSeries(xs, refBrake, Color(0x73FF5A72), width = 1.1f),
                    ChartSeries(xs, targetThrottle, Lime, width = 1.8f, fill = Color(0x3827E88D), fillBase = 0f),
                    ChartSeries(xs, targetBrake, Bad, width = 1.8f, fill = Color(0x47FF5A72), fillBase = 0f),
                ),
                xMin = xMin,
                xMax = xMax,
                yMin = 0f,
                yMax = 100f,
                yTicks = listOf(0f, 25f, 50f, 75f, 100f),
                formatY = { "${it.roundToInt()}" },
                modifier = Modifier.fillMaxWidth().height(220.dp),
            )
        }

        Panel {
            SectionTitle("Lenkung (%)", "Grau Referenz · Violett Vergleich")
            val refSteer = channel(ref, "steer").map { v -> v?.let { it * 100f } }
            val targetSteer = channel(target, "steer").map { v -> v?.let { it * 100f } }
            val steerAbs = max(10f, (refSteer + targetSteer).filterNotNull().maxOfOrNull { abs(it) } ?: 10f)
            LineChart(
                series = listOf(
                    ChartSeries(xs, refSteer, TextDim, width = 1.3f, dashed = true),
                    ChartSeries(xs, targetSteer, Violet, width = 1.8f),
                ),
                xMin = xMin,
                xMax = xMax,
                yMin = -steerAbs,
                yMax = steerAbs,
                formatY = { value -> (if (value > 0) "+" else "") + "%.0f".format(Locale.US, value) },
                refLines = listOf(0f),
                modifier = Modifier.fillMaxWidth().height(160.dp),
            )
        }

        // -- segments ---------------------------------------------------------
        Panel {
            SectionTitle("Segmente", "Antippen für Zoom")
            if (segments.isEmpty()) {
                Text("Keine Segmente", fontSize = 12.sp, color = TextDim)
            } else {
                Row(Modifier.fillMaxWidth().padding(bottom = 4.dp)) {
                    SegmentHeader("#", 28.dp, false)
                    SegmentHeader("Von–Bis (m)", 104.dp, false)
                    SegmentHeader("Ref (s)", 66.dp)
                    SegmentHeader("Vergl. (s)", 66.dp)
                    SegmentHeader("Delta", 62.dp)
                }
                segments.forEach { segment ->
                    val from = (segment.num("start_m") ?: 0.0).toFloat()
                    val to = (segment.num("end_m") ?: 0.0).toFloat()
                    val current = zoom
                    val selected = current != null && abs(current.first - from) < 0.5f && abs(current.second - to) < 0.5f
                    val delta = segment.num("delta_s")
                    val shape = RoundedCornerShape(8.dp)
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .clip(shape)
                            .background(if (selected) Color(0x1427E88D) else Color.Transparent)
                            .clickable {
                                zoom = if (selected) null else Pair(from, to)
                            }
                            .padding(vertical = 7.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        SegmentCell("${segment.int("index")}", 28.dp, false)
                        SegmentCell(
                            "${(segment.num("start_m") ?: 0.0).roundToInt()}–${(segment.num("end_m") ?: 0.0).roundToInt()}",
                            104.dp,
                            false,
                        )
                        SegmentCell(fmtSeconds(segment.num("ref_time_s")), 66.dp)
                        SegmentCell(fmtSeconds(segment.num("target_time_s")), 66.dp)
                        SegmentCell(fmtDelta(delta), 62.dp, color = deltaColor(delta))
                    }
                }
            }
        }

        // -- braking zones ----------------------------------------------------
        Panel {
            SectionTitle("Bremszonen", "Antippen für Zoom")
            if (zones.isEmpty()) {
                Text("Keine Bremszonen erkannt", fontSize = 12.sp, color = TextDim)
            } else {
                zones.forEach { zone ->
                    val start = zone.num("start_m") ?: 0.0
                    val end = zone.num("end_m") ?: 0.0
                    val from = max(0.0, start - 60.0).toFloat()
                    val to = (end + 100.0).toFloat()
                    val current = zoom
                    val selected = current != null && abs(current.first - from) < 1f && abs(current.second - to) < 1f
                    val delta = zone.num("delta_s")
                    val diff = zone.num("brake_point_diff_m")
                    val shape = RoundedCornerShape(10.dp)
                    Column(
                        Modifier
                            .fillMaxWidth()
                            .clip(shape)
                            .background(if (selected) Color(0x1427E88D) else Color.Transparent)
                            .clickable { zoom = if (selected) null else Pair(from, to) }
                            .padding(vertical = 7.dp, horizontal = 2.dp),
                        verticalArrangement = Arrangement.spacedBy(2.dp),
                    ) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                "${start.roundToInt()}–${end.roundToInt()} m",
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = TextMain,
                                modifier = Modifier.weight(1f),
                            )
                            Text(fmtDelta(delta) + " s", fontSize = 12.sp, color = deltaColor(delta))
                        }
                        Text(
                            "Bremsen Ref. ${zone.num("ref_brake_point_m")?.let { "${it.roundToInt()}" } ?: "–"} m · " +
                                "Vergl. ${zone.num("target_brake_point_m")?.let { "${it.roundToInt()}" } ?: "–"} m · " +
                                "Δ ${diff?.let { (if (it > 0) "+" else if (it < 0) "−" else "±") + "${abs(it).roundToInt()} m" } ?: "–"}",
                            fontSize = 11.sp,
                            color = TextMuted,
                        )
                        Text(
                            "Min-Speed Ref. ${zone.num("ref_min_speed_kmh")?.let { "%.0f".format(Locale.US, it) } ?: "–"} / " +
                                "Vergl. ${zone.num("target_min_speed_kmh")?.let { "%.0f".format(Locale.US, it) } ?: "–"} km/h",
                            fontSize = 11.sp,
                            color = TextDim,
                        )
                    }
                }
            }
        }
    }
}

private fun deltaKpi(label: String, segment: JSONObject?, worst: Boolean): KpiItem {
    val delta = segment?.num("delta_s")
    val hasLoss = worst && delta != null && delta > 0.0005
    val hasGain = !worst && delta != null && delta < -0.0005
    val show = hasLoss || hasGain
    val sub = if (show && segment != null) {
        "Segment ${segment.int("index")} · ${(segment.num("start_m") ?: 0.0).roundToInt()}–${(segment.num("end_m") ?: 0.0).roundToInt()} m"
    } else {
        if (worst) "kein Verlust" else "kein Gewinn"
    }
    return KpiItem(
        label = label,
        value = if (show) "${fmtDelta(delta)} s" else "–",
        sub = sub,
        tone = if (show) (if (worst) KpiTone.Negative else KpiTone.Positive) else KpiTone.Normal,
        valueColor = if (show) (if (worst) Bad else Lime) else TextDim,
    )
}

@Composable
private fun SegmentHeader(text: String, width: Dp, end: Boolean = true) {
    Box(
        Modifier.width(width).padding(horizontal = 2.dp),
        contentAlignment = if (end) Alignment.CenterEnd else Alignment.CenterStart,
    ) {
        Text(text.uppercase(), fontSize = 9.sp, fontWeight = FontWeight.SemiBold, color = TextDim, letterSpacing = 1.sp)
    }
}

@Composable
private fun SegmentCell(
    text: String,
    width: Dp,
    end: Boolean = true,
    color: Color = TextMain,
) {
    Text(
        text,
        modifier = Modifier.width(width).padding(horizontal = 2.dp),
        fontSize = 12.sp,
        color = color,
        textAlign = if (end) TextAlign.End else TextAlign.Start,
        maxLines = 1,
    )
}
