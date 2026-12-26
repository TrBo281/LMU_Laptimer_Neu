package com.lmulaptimer.neu.ui.tabs

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.text.input.KeyboardType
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
import com.lmulaptimer.neu.data.obj
import com.lmulaptimer.neu.data.str
import com.lmulaptimer.neu.ui.Badge
import com.lmulaptimer.neu.ui.BadgeTone
import com.lmulaptimer.neu.ui.BorderSoft
import com.lmulaptimer.neu.ui.EmptyState
import com.lmulaptimer.neu.ui.KpiGrid
import com.lmulaptimer.neu.ui.KpiItem
import com.lmulaptimer.neu.ui.KpiTone
import com.lmulaptimer.neu.ui.Label
import com.lmulaptimer.neu.ui.Lime
import com.lmulaptimer.neu.ui.Notice
import com.lmulaptimer.neu.ui.Panel
import com.lmulaptimer.neu.ui.Picker
import com.lmulaptimer.neu.ui.PickerOption
import com.lmulaptimer.neu.ui.PillButton
import com.lmulaptimer.neu.ui.SectionTitle
import com.lmulaptimer.neu.ui.TextDim
import com.lmulaptimer.neu.ui.TextMain
import com.lmulaptimer.neu.ui.Warn
import com.lmulaptimer.neu.ui.fmtTime
import com.lmulaptimer.neu.ui.tyreTone
import com.lmulaptimer.neu.ui.wearColor
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.util.Locale
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

private val WHEEL_NAMES = listOf("VL", "VR", "HL", "HR")

private data class StintRow(val stint: Int, val laps: Int, val fuel: Double, val add: Double)

private data class PlanResult(
    val needed: Double,
    val toAdd: Double,
    val stints: Int,
    val rows: List<StintRow>,
    val verdictLabel: String?,
    val verdictColor: Color?,
)

@Composable
fun StrategyTab(repo: Repo, sessionId: String) {
    var data by remember(sessionId) { mutableStateOf<JSONObject?>(null) }
    var failed by remember(sessionId) { mutableStateOf(false) }

    LaunchedEffect(sessionId) {
        data = null
        failed = false
        val result = repo.getObject("/api/strategy/session/$sessionId")
        if (result == null) failed = true else data = result
    }

    val strategy = data
    if (strategy == null) {
        if (failed) {
            Notice(title = "Strategie konnte nicht geladen werden", body = "Die Bridge antwortet nicht oder die Session fehlt.")
        } else {
            Text("Lade Strategie…", color = TextDim, fontSize = 13.sp, modifier = Modifier.padding(20.dp))
        }
        return
    }

    val fuel = strategy.obj("fuel")
    val avgFuel = fuel?.num("avg_l")
    if (fuel == null || avgFuel == null) {
        EmptyState(
            title = "Noch keine Runde für die Strategie",
            body = "Fahre eine gültige Runde, dann berechnet die Bridge Kraftstoff, Energie und Reifen.",
        )
        return
    }

    val tyres = strategy.arr("tyres")?.objects().orEmpty()
    val capacity = fuel.num("capacity_l") ?: 70.0
    val remainingKnown = fuel.bool("remaining_known")
    val capacityKnown = fuel.bool("capacity_known")
    val remaining = fuel.num("remaining_l")
    val lapsLeft = fuel.num("laps_left")
    val veAvg = fuel.num("ve_avg")
    val veRemaining = fuel.num("ve_remaining")
    val veLapsLeft = fuel.num("ve_laps_left")

    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        KpiGrid(
            wideColumns = 5,
            items = listOf(
                KpiItem(
                    label = "Verbrauch Ø",
                    value = "%.2f".format(Locale.US, avgFuel),
                    sub = "l/Runde · Median ${fuel.num("median_l")?.let { "%.2f".format(Locale.US, it) } ?: "–"} l · " +
                        "Letzte ${fuel.num("last_l")?.let { "%.2f".format(Locale.US, it) } ?: "–"} l",
                    tone = KpiTone.Accent,
                ),
                KpiItem(
                    label = "Im Tank",
                    value = if (remaining != null) "%.1f l".format(Locale.US, remaining) else "–",
                    sub = if (remainingKnown) "Tankgröße %.0f l".format(Locale.US, capacity)
                    else "Stand nicht gespeichert · Tank %.0f l".format(Locale.US, capacity),
                ),
                KpiItem(
                    label = "Reichweite",
                    value = if (lapsLeft != null) "%.1f Runden".format(Locale.US, lapsLeft) else "–",
                    sub = if (lapsLeft != null) "mit dem aktuellen Tank" else "Kraftstoffstand fehlt",
                ),
                KpiItem(
                    label = "Energie je Runde",
                    value = if (veAvg != null) "%.2f %%".format(Locale.US, veAvg * 100.0) else "–",
                    sub = "Virtuelle Energie (VE)",
                ),
                KpiItem(
                    label = "VE übrig",
                    value = if (veRemaining != null) "%.1f %%".format(Locale.US, veRemaining * 100.0) else "–",
                    sub = if (veLapsLeft != null) "reicht für %.1f Runden".format(Locale.US, veLapsLeft) else "keine VE-Daten",
                ),
            ),
        )

        // -- stint planner ----------------------------------------------------
        var targetText by remember(sessionId) { mutableStateOf<String?>(null) }
        val defaultTarget = if (lapsLeft != null) max(1, ceil(lapsLeft).toInt()) else 10
        val target = targetText?.toIntOrNull()?.coerceIn(1, 500) ?: defaultTarget

        Panel {
            SectionTitle("Stint-Planer")
            if (!remainingKnown || !capacityKnown) {
                val body = buildString {
                    if (!remainingKnown) append("Der Kraftstoffstand am Rundenende wurde damals nicht gespeichert. ")
                    if (!capacityKnown) {
                        append("Die Tankgröße wurde damals nicht gespeichert; der Planer rechnet mit ")
                        append("%.0f l".format(Locale.US, capacity))
                        append(" als Annahme. ")
                    }
                    append("Die Prognose nutzt deshalb einen vollen Tank.")
                }
                Notice(title = "Angaben aus älterer Session fehlen teilweise.", body = body)
            }

            Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = targetText ?: defaultTarget.toString(),
                    onValueChange = { value -> targetText = value.filter { it.isDigit() }.take(3) },
                    label = { Text("Ziel-Runden", fontSize = 11.sp) },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    modifier = Modifier.width(120.dp),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf(-5, -1, 1, 5).forEach { delta ->
                        PillButton(
                            text = if (delta > 0) "+$delta" else "−${-delta}",
                            onClick = { targetText = (target + delta).coerceIn(1, 500).toString() },
                        )
                    }
                }
            }
            Text("Berechnet mit dem Durchschnittsverbrauch.", fontSize = 11.sp, color = TextDim)

            val plan = buildPlan(target, avgFuel, capacity, remaining, veAvg, veRemaining)
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                val columns = if (maxWidth >= 720.dp) 4 else 2
                val gap = 12.dp
                val itemWidth = (maxWidth - gap * (columns - 1)) / columns
                Column(verticalArrangement = Arrangement.spacedBy(gap)) {
                    listOf(
                        Triple("Benötigt", "%.1f l".format(Locale.US, plan.needed), TextMain),
                        Triple(
                            "Nachtanken",
                            "%.1f l".format(Locale.US, plan.toAdd),
                            if (plan.toAdd > 0.05) Warn else Lime,
                        ),
                        Triple(
                            "Stints",
                            "${plan.stints} " + if (plan.stints > 1) "(${plan.stints - 1} Stopp(s))" else "(ohne Stopp)",
                            TextMain,
                        ),
                        Triple("VE-Check", plan.verdictLabel ?: "keine VE-Daten", plan.verdictColor ?: TextDim),
                    ).chunked(columns).forEach { row ->
                        Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
                            row.forEach { (label, value, color) ->
                                Column(Modifier.width(itemWidth)) {
                                    Label(label)
                                    Text(
                                        value,
                                        fontSize = 17.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        color = color,
                                    )
                                }
                            }
                        }
                    }
                }
            }

            val scroll = rememberScrollState()
            Column(Modifier.fillMaxWidth().horizontalScroll(scroll)) {
                Row(Modifier.padding(bottom = 4.dp)) {
                    PlanHeader("Stint", 44.dp, false)
                    PlanHeader("Runden", 62.dp)
                    PlanHeader("Kraftstoff (l)", 100.dp)
                    PlanHeader("Nachtanken (l)", 104.dp)
                    PlanHeader("VE Verbrauch (%)", 118.dp)
                }
                if (plan.rows.isEmpty()) {
                    Text("Kein Plan", fontSize = 12.sp, color = TextDim, modifier = Modifier.padding(vertical = 6.dp))
                } else {
                    plan.rows.forEach { row ->
                        Row(Modifier.padding(vertical = 6.dp)) {
                            PlanCell("${row.stint}", 44.dp, false)
                            PlanCell("${row.laps}", 62.dp)
                            PlanCell("%.1f".format(Locale.US, row.fuel), 100.dp)
                            PlanCell(if (row.add > 0) "%.1f".format(Locale.US, row.add) else "–", 104.dp)
                            PlanCell(
                                if (veAvg != null) "%.1f".format(Locale.US, row.laps * veAvg * 100.0) else "–",
                                118.dp,
                            )
                        }
                    }
                }
            }
        }

        // -- tyres ------------------------------------------------------------
        var selectedLapId by remember(sessionId) { mutableStateOf<String?>(null) }
        Panel {
            SectionTitle("Reifen", "Ø-Temperatur · blau kalt, grün optimal, rot heiß")
            if (tyres.isEmpty()) {
                Notice(
                    title = "Keine Reifendaten für diese Session.",
                    body = "Diese Session stammt aus einer älteren Version der Bridge und wurde ohne Reifenwerte gespeichert. Deshalb fehlen Reifentemperaturen, Druck, Verschleiß und Bremsentemperaturen. Neue Aufzeichnungen speichern diese Werte automatisch.",
                )
            } else {
                val lapOptions = tyres.map { lap ->
                    PickerOption(
                        lap.str("lap_id"),
                        "Runde ${lap.int("lap_number")}${if (lap.bool("valid")) "" else " · ungültig"} · ${lap.str("compound").ifBlank { "–" }}",
                    )
                }
                val effectiveLapId = selectedLapId?.takeIf { id -> lapOptions.any { it.value == id } }
                    ?: tyres.last().str("lap_id")
                Picker(
                    label = "Runde",
                    options = lapOptions,
                    selectedValue = effectiveLapId,
                    onSelect = { selectedLapId = it },
                    modifier = Modifier.fillMaxWidth(),
                )
                val lap = tyres.first { it.str("lap_id") == effectiveLapId }
                val wheels = lap.arr("wheels")?.objects().orEmpty()
                BoxWithConstraints(Modifier.fillMaxWidth()) {
                    val columns = if (maxWidth >= 720.dp) 4 else 2
                    val gap = 10.dp
                    val cardWidth: Dp = (maxWidth - gap * (columns - 1)) / columns
                    Column(verticalArrangement = Arrangement.spacedBy(gap)) {
                        wheels.take(4).chunked(columns).forEach { row ->
                            Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
                                row.forEachIndexed { index, wheel ->
                                    WheelCard(WHEEL_NAMES.getOrElse(index) { wheel.str("name") }, wheel, cardWidth)
                                }
                                repeat(columns - row.size) { Spacer(Modifier.width(cardWidth)) }
                            }
                        }
                    }
                }

                val scroll = rememberScrollState()
                Column(Modifier.fillMaxWidth().horizontalScroll(scroll).padding(top = 4.dp)) {
                    Row(Modifier.padding(bottom = 4.dp)) {
                        TyreHeader("Runde", 62.dp, false)
                        TyreHeader("Mischung", 78.dp, false)
                        TyreHeader("Temp vorn Ø", 92.dp)
                        TyreHeader("Temp hinten Ø", 100.dp)
                        TyreHeader("Druck Ø", 74.dp)
                        TyreHeader("Verschleiß Ende", 106.dp)
                        TyreHeader("Verschleiß/Runde", 120.dp)
                        TyreHeader("Bremse Max", 88.dp)
                    }
                    tyres.forEach { rowLap ->
                        val rowWheels = rowLap.arr("wheels")?.objects().orEmpty()
                        fun avg(list: List<JSONObject>, key: String): Double? =
                            if (list.isEmpty()) null else list.mapNotNull { it.num(key) }.takeIf { it.isNotEmpty() }?.average()
                        fun centerAvg(list: List<JSONObject>): Double? {
                            if (list.isEmpty()) return null
                            val values = list.map { (it.num("temp_left_c") ?: 0.0) + (it.num("temp_center_c") ?: 0.0) + (it.num("temp_right_c") ?: 0.0) }
                            return values.map { it / 3.0 }.average()
                        }
                        val front = rowWheels.take(2)
                        val rear = rowWheels.drop(2).take(2)
                        val wearEnd = avg(rowWheels, "wear_end")
                        val wearDelta = avg(rowWheels, "wear_delta_pct")
                        val brakeMax = rowWheels.mapNotNull { it.num("brake_temp_max_c") }.maxOrNull()
                        val frontTemp = centerAvg(front)
                        val rearTemp = centerAvg(rear)
                        Row(Modifier.padding(vertical = 6.dp)) {
                            PlanCell(
                                "${rowLap.int("lap_number")}${if (rowLap.bool("valid")) "" else " !"}",
                                62.dp,
                                false,
                            )
                            PlanCell(rowLap.str("compound").ifBlank { "–" }, 78.dp, false)
                            PlanCell(frontTemp?.let { "%.1f".format(Locale.US, it) } ?: "–", 92.dp)
                            PlanCell(rearTemp?.let { "%.1f".format(Locale.US, it) } ?: "–", 100.dp)
                            PlanCell(avg(rowWheels, "pressure_kpa")?.let { "%.0f".format(Locale.US, it) } ?: "–", 74.dp)
                            PlanCell(wearEnd?.let { "%.2f".format(Locale.US, it * 100.0) } ?: "–", 106.dp)
                            PlanCell(wearDelta?.let { "%.2f".format(Locale.US, it) } ?: "–", 120.dp)
                            PlanCell(brakeMax?.let { "%.0f".format(Locale.US, it) } ?: "–", 88.dp)
                        }
                    }
                }
            }
        }
    }
}

private fun buildPlan(
    target: Int,
    avg: Double,
    capacity: Double,
    remaining: Double?,
    veAvg: Double?,
    veRemaining: Double?,
): PlanResult {
    val startFuel = remaining ?: capacity
    val needed = avg * target
    val toAdd = max(0.0, needed - startFuel)
    val stints = max(1, ceil(needed / capacity).toInt())
    val rows = mutableListOf<StintRow>()
    var left = target
    var tank = startFuel
    var stintNumber = 1
    while (left > 0 && stintNumber <= 60) {
        val maxLaps = floor((tank + 1e-6) / avg).toInt()
        val lapCount = min(left, max(0, maxLaps))
        if (lapCount > 0) {
            rows.add(StintRow(stintNumber, lapCount, lapCount * avg, if (stintNumber == 1) 0.0 else lapCount * avg))
            left -= lapCount
            tank = 0.0
        } else {
            tank = capacity
        }
        stintNumber += 1
    }
    var verdictLabel: String? = null
    var verdictColor: Color? = null
    if (veAvg != null && veAvg > 0.0 && veRemaining != null && target > 0) {
        val neededVe = veAvg * target
        val pct = (veRemaining / neededVe - 1.0) * 100.0
        when {
            pct > 1.5 -> {
                verdictLabel = "PUSH +%.0f %%".format(Locale.US, pct)
                verdictColor = Lime
            }
            pct < -1.5 -> {
                verdictLabel = "LIFT %.0f %%".format(Locale.US, pct)
                verdictColor = Warn
            }
            else -> {
                verdictLabel = "ON TARGET"
                verdictColor = com.lmulaptimer.neu.ui.Cyan
            }
        }
    }
    return PlanResult(needed, toAdd, stints, rows, verdictLabel, verdictColor)
}

@Composable
private fun WheelCard(name: String, wheel: JSONObject, width: Dp) {
    val temps = listOfNotNull(
        wheel.num("temp_left_c"),
        wheel.num("temp_center_c"),
        wheel.num("temp_right_c"),
    )
    val avgTemp = if (temps.isNotEmpty()) temps.average() else null
    val tone = tyreTone(avgTemp)
    val wearRemaining = ((1.0 - (wheel.num("wear_end") ?: 0.0)) * 100.0).coerceIn(0.0, 100.0)
    val shape = RoundedCornerShape(16.dp)

    Column(
        Modifier
            .width(width)
            .clip(shape)
            .background(Color(0x08FFFFFF))
            .border(1.dp, BorderSoft, shape)
            .padding(10.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(name, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = TextMain)
            Text(wheel.str("compound").ifBlank { "–" }.uppercase(), fontSize = 9.sp, color = TextDim)
        }
        val avgShape = RoundedCornerShape(12.dp)
        Column(
            Modifier
                .fillMaxWidth()
                .clip(avgShape)
                .background(tone.copy(alpha = 0.10f))
                .border(1.dp, tone.copy(alpha = 0.4f), avgShape)
                .padding(vertical = 7.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text("Ø TEMPERATUR", fontSize = 8.sp, color = TextDim, letterSpacing = 0.8.sp)
            Row(verticalAlignment = Alignment.Bottom) {
                Text(
                    if (avgTemp != null) "${avgTemp.roundToInt()}" else "–",
                    fontSize = 26.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = tone,
                )
                Text(" °C", fontSize = 10.sp, color = TextDim, modifier = Modifier.padding(bottom = 4.dp))
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Column(
                Modifier.weight(1f).clip(RoundedCornerShape(10.dp)).background(Color(0x09FFFFFF)).padding(7.dp)
            ) {
                Text("BREMSEN", fontSize = 8.sp, color = TextDim)
                Text(
                    "${(wheel.num("brake_temp_avg_c") ?: 0.0).roundToInt()} °C",
                    fontSize = 16.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = TextMain,
                )
            }
            Column(
                Modifier.weight(1f).clip(RoundedCornerShape(10.dp)).background(Color(0x09FFFFFF)).padding(7.dp)
            ) {
                Text("VERSCHLEISS", fontSize = 8.sp, color = TextDim)
                Text(
                    "%.1f %%".format(Locale.US, wearRemaining),
                    fontSize = 16.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = wearColor(wearRemaining),
                )
            }
        }
        Text(
            "Druck %.1f kPa".format(Locale.US, wheel.num("pressure_kpa") ?: 0.0),
            fontSize = 10.sp,
            color = TextDim,
        )
    }
}

@Composable
private fun PlanHeader(text: String, width: Dp, end: Boolean = true) {
    Box(
        Modifier.width(width).padding(horizontal = 4.dp),
        contentAlignment = if (end) Alignment.CenterEnd else Alignment.CenterStart,
    ) {
        Text(text.uppercase(), fontSize = 9.sp, fontWeight = FontWeight.SemiBold, color = TextDim, letterSpacing = 0.8.sp)
    }
}

@Composable
private fun TyreHeader(text: String, width: Dp, end: Boolean = true) {
    Box(
        Modifier.width(width).padding(horizontal = 4.dp),
        contentAlignment = if (end) Alignment.CenterEnd else Alignment.CenterStart,
    ) {
        Text(text.uppercase(), fontSize = 9.sp, fontWeight = FontWeight.SemiBold, color = TextDim, letterSpacing = 0.8.sp)
    }
}

@Composable
private fun PlanCell(text: String, width: Dp, end: Boolean = true) {
    Text(
        text,
        modifier = Modifier.width(width).padding(horizontal = 4.dp),
        fontSize = 12.sp,
        color = TextMain,
        textAlign = if (end) TextAlign.End else TextAlign.Start,
        maxLines = 1,
    )
}
