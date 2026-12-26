package com.lmulaptimer.neu.ui.tabs

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.text.font.FontWeight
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
import com.lmulaptimer.neu.ui.Bad
import com.lmulaptimer.neu.ui.BorderSoft
import com.lmulaptimer.neu.ui.Cyan
import com.lmulaptimer.neu.ui.Label
import com.lmulaptimer.neu.ui.Lime
import com.lmulaptimer.neu.ui.Meter
import com.lmulaptimer.neu.ui.Notice
import com.lmulaptimer.neu.ui.NoticeTone
import com.lmulaptimer.neu.ui.Panel
import com.lmulaptimer.neu.ui.SectionTitle
import com.lmulaptimer.neu.ui.StatCell
import com.lmulaptimer.neu.ui.TextDim
import com.lmulaptimer.neu.ui.TextFaint
import com.lmulaptimer.neu.ui.TextMain
import com.lmulaptimer.neu.ui.Warn
import com.lmulaptimer.neu.ui.deltaColor
import com.lmulaptimer.neu.ui.fmtDelta
import com.lmulaptimer.neu.ui.fmtDistance
import com.lmulaptimer.neu.ui.fmtSeconds
import com.lmulaptimer.neu.ui.fmtTime
import com.lmulaptimer.neu.ui.sessionTypeLabel
import com.lmulaptimer.neu.ui.tyreTone
import com.lmulaptimer.neu.ui.wearColor
import kotlinx.coroutines.delay
import org.json.JSONObject
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

private val WHEEL_NAMES = listOf("VL", "VR", "HL", "HR")

@Composable
fun LiveTab(repo: Repo) {
    var live by remember { mutableStateOf<JSONObject?>(null) }
    var failed by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        while (true) {
            val data = repo.getObject("/api/live")
            if (data != null) {
                live = data
                failed = false
            } else {
                failed = true
            }
            delay(500)
        }
    }

    val data = live
    if (data == null) {
        if (failed) {
            Notice(
                title = "Bridge nicht erreichbar",
                body = "Die Live-Daten konnten nicht geladen werden. Prüfe die Verbindung zum PC.",
            )
        } else {
            Text("Lade Live-Daten…", color = TextDim, fontSize = 13.sp, modifier = Modifier.padding(20.dp))
        }
        return
    }

    val connected = data.bool("connected")
    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        LiveHero(data, connected)
        if (!connected) {
            Notice(
                title = "Keine Verbindung zu LMU.",
                body = data.str("error").ifBlank { "Warte auf LMU_Data. Starte LMU und lade eine Strecke." },
            )
        }
        if (connected) {
            LiveTimes(data)
            LiveFuel(data)
            LiveConditions(data)
            LiveTyres(data)
            LiveTower(data)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LiveHero(data: JSONObject, connected: Boolean) {
    val speed = data.num("speed_kmh")?.roundToInt()
    val gear = data.int("gear")
    val rpm = data.num("rpm") ?: 0.0
    val delta = data.num("delta_best")
    val sector = data.int("sector")
    val throttle = (data.num("throttle") ?: 0.0).coerceIn(0.0, 1.0)
    val brake = (data.num("brake") ?: 0.0).coerceIn(0.0, 1.0)
    val steer = (data.num("steer") ?: 0.0).coerceIn(-1.0, 1.0)
    val demo = data.str("source") == "demo"

    Panel {
        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(18.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Column {
                Label("Speed")
                Row(verticalAlignment = Alignment.Bottom) {
                    Text(
                        if (connected && speed != null) "$speed" else "–",
                        fontSize = 56.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = TextMain,
                        lineHeight = 56.sp,
                    )
                    Text(" km/h", fontSize = 12.sp, color = TextDim, modifier = Modifier.padding(bottom = 8.dp))
                }
            }
            val gearShape = RoundedCornerShape(50)
            Row(
                Modifier
                    .padding(top = 14.dp)
                    .clip(gearShape)
                    .background(Color(0x1427E88D))
                    .border(1.dp, Color(0x6627E88D), gearShape)
                    .padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp),
            ) {
                Text("G", fontSize = 12.sp, color = TextDim)
                Text(if (connected) "$gear" else "–", fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = Lime)
            }
            Column(Modifier.widthIn(min = 150.dp, max = 340.dp).padding(top = 14.dp)) {
                Meter((rpm / 9000.0).toFloat(), Lime, Modifier.fillMaxWidth())
                Spacer(Modifier.height(5.dp))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("${rpm.roundToInt()} RPM", fontSize = 11.sp, color = TextDim)
                }
            }
            Column {
                Label("Delta zur Bestzeit")
                Text(
                    if (connected) "${fmtDelta(delta)} s" else "–",
                    fontSize = 34.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (connected) deltaColor(delta) else TextDim,
                    lineHeight = 36.sp,
                )
                Text(
                    if (connected) "Sektor $sector · ${if (data.bool("in_pits")) "Boxengasse" else "auf der Strecke"}" else "Sektor –",
                    fontSize = 11.sp,
                    color = TextDim,
                )
            }
        }

        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            PedalBar("Gas", "${(throttle * 100).roundToInt()} %", throttle.toFloat(), Lime)
            PedalBar("Bremse", "${(brake * 100).roundToInt()} %", brake.toFloat(), Bad)
            SteerBar(steer)
        }

        Text(
            if (!connected) "–"
            else "${if (demo) "Demo-Fahrt" else "LMU Shared Memory"} · ${(data.num("frames_received") ?: 0.0).roundToInt()} Frames",
            fontSize = 10.sp,
            color = TextFaint,
        )
    }
}

@Composable
private fun PedalBar(name: String, valueText: String, fraction: Float, color: Color) {
    Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Label(name)
            Text(valueText, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = TextMain)
        }
        Meter(fraction, color)
    }
}

@Composable
private fun SteerBar(steer: Double) {
    Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Label("Lenkung")
            Text(
                "${if (steer > 0) "+" else ""}${(steer * 100).roundToInt()} %",
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold,
                color = TextMain,
            )
        }
        Canvas(
            Modifier
                .fillMaxWidth()
                .height(8.dp)
                .clip(RoundedCornerShape(50))
                .background(Color(0x12FFFFFF))
        ) {
            val centerX = size.width / 2f
            drawLine(Color(0x33FFFFFF), Offset(centerX, 0f), Offset(centerX, size.height), 1.2f)
            val width = (abs(steer) * 0.5 * size.width).toFloat()
            val startX = if (steer >= 0) centerX else centerX - width
            drawLine(
                Color(0xFFB99BFF),
                Offset(startX, size.height / 2f),
                Offset(startX + width, size.height / 2f),
                size.height,
                cap = StrokeCap.Round,
            )
        }
    }
}

@Composable
private fun LiveTimes(data: JSONObject) {
    val demo = data.str("source") == "demo"
    val trackLength = data.num("track_length_m") ?: 0.0
    val lapDist = data.num("lap_dist") ?: 0.0
    val fraction = if (trackLength > 0) (lapDist / trackLength).coerceIn(0.0, 1.0) else 0.0
    val s1 = data.num("sector1_ms")
    val s2 = data.num("sector2_ms")
    val s2Only = if (s2 != null && s1 != null) (s2 - s1).coerceAtLeast(0.0) else s2
    val numVehicles = data.int("num_vehicles")

    Panel {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("Runde & Zeiten", fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = TextMain)
            Spacer(Modifier.weight(1f))
            Badge(if (demo) "Demo live" else "Live", BadgeTone.Ok)
        }
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Label("Streckenfortschritt")
            Meter(fraction.toFloat(), Lime)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(fmtDistance(lapDist), fontSize = 11.sp, color = TextDim)
                Text(if (trackLength > 0) fmtDistance(trackLength) else "–", fontSize = 11.sp, color = TextDim)
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            StatCell("Letzte Runde", fmtTime(data.num("last_lap_ms")), Modifier.weight(1f), valueSize = 22)
            StatCell("Beste Runde", fmtTime(data.num("best_lap_ms")), Modifier.weight(1f), valueColor = Lime, valueSize = 22)
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            StatCell("Sektor 1", if (s1 != null && s1 > 0) fmtSeconds(s1 / 1000.0) else "–", Modifier.weight(1f))
            StatCell("Sektor 2", if (s2Only != null && s2Only > 0) fmtSeconds(s2Only / 1000.0) else "–", Modifier.weight(1f))
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            StatCell(
                "Position",
                if (numVehicles > 1) "P${data.int("position")} / $numVehicles" else "–",
                Modifier.weight(1f),
                valueSize = 22,
            )
            StatCell("Runde", "${data.int("lap_number")}", Modifier.weight(1f), valueSize = 22)
        }
    }
}

@Composable
private fun LiveFuel(data: JSONObject) {
    val fuel = data.num("fuel_l") ?: 0.0
    val capacity = data.num("fuel_capacity_l") ?: 0.0
    val fuelPct = if (capacity > 0) (fuel / capacity).coerceIn(0.0, 1.0) else 0.0
    val fuelColor = when {
        fuelPct < 0.15 -> Bad
        fuelPct < 0.30 -> Warn
        else -> Lime
    }
    val ve = (data.num("virtual_energy") ?: 0.0).coerceIn(0.0, 1.0)
    val veColor = if (ve < 0.15) Bad else Warn
    val tyres = data.arr("tyres")?.objects().orEmpty()
    val compound = tyres.firstOrNull()?.str("compound")?.ifBlank { "–" } ?: "–"

    Panel {
        SectionTitle("Kraftstoff & Energie")
        Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("Kraftstoff", fontSize = 12.sp, color = TextDim)
                Text(
                    "%.1f / %.0f l".format(Locale.US, fuel, capacity),
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = TextMain,
                )
            }
            Meter(fuelPct.toFloat(), fuelColor)
        }
        Column(verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("Virtuelle Energie", fontSize = 12.sp, color = TextDim)
                Text(
                    "%.1f %%".format(Locale.US, ve * 100.0),
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = TextMain,
                )
            }
            Meter(ve.toFloat(), veColor)
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            StatCell(
                "System",
                "${sessionTypeLabel(data.str("session_type"))} · ${data.str("car").ifBlank { "?" }}" +
                    data.str("car_class").let { if (it.isNotBlank()) " · $it" else "" },
                Modifier.weight(1f),
                valueSize = 15,
            )
            StatCell("Reifenmischung", compound, Modifier.weight(1f), valueSize = 15)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LiveConditions(data: JSONObject) {
    val wetness = data.num("wetness") ?: 0.0
    val rain = data.num("rain") ?: 0.0
    val items = listOf(
        "Luft" to "%.1f °C".format(Locale.US, data.num("air_temp_c") ?: 0.0),
        "Strecke" to "%.1f °C".format(Locale.US, data.num("track_temp_c") ?: 0.0),
        "Regen" to "${(rain * 100).roundToInt()} %",
        "Nässe" to "${(wetness * 100).roundToInt()} %",
        "TC" to "${data.int("tc")}",
        "ABS" to "${data.int("abs")}",
        "Bremsbalance" to "%.1f %%".format(Locale.US, data.num("brake_bias") ?: 0.0),
        "Grip" to (data.num("grip")?.roundToInt()?.toString() ?: "–"),
    )
    Panel {
        SectionTitle("Wetter & Elektronik")
        items.chunked(2).forEach { pair ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                pair.forEach { (label, value) ->
                    StatCell(label, value, Modifier.weight(1f), valueSize = 17)
                }
            }
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            if (data.bool("in_pits")) Badge("Boxengasse", BadgeTone.Info)
            if (data.bool("invalid")) Badge("Runde ungültig", BadgeTone.Bad)
            if (data.bool("under_yellow")) Badge("Gelbe Flagge", BadgeTone.Warn)
            if (data.bool("blue_flag")) Badge("Blaue Flagge", BadgeTone.Info)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LiveTyres(data: JSONObject) {
    val tyres = data.arr("tyres")?.objects().orEmpty()
    Panel {
        SectionTitle("Reifen", "Ø-Temperatur · blau kalt, grün optimal, rot heiß")
        BoxWithConstraints(Modifier.fillMaxWidth()) {
            val columns = if (maxWidth >= 720.dp) 4 else 2
            val gap = 10.dp
            val cardWidth: Dp = (maxWidth - gap * (columns - 1)) / columns
            Column(verticalArrangement = Arrangement.spacedBy(gap)) {
                (0 until 4).chunked(columns).forEach { row ->
                    Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
                        row.forEach { index ->
                            TyreCard(WHEEL_NAMES[index], tyres.getOrNull(index), cardWidth)
                        }
                        repeat(columns - row.size) { Spacer(Modifier.width(cardWidth)) }
                    }
                }
            }
        }
    }
}

@Composable
private fun TyreCard(name: String, tyre: JSONObject?, width: Dp) {
    val temps = listOfNotNull(
        tyre?.num("temp_left_c"),
        tyre?.num("temp_center_c"),
        tyre?.num("temp_right_c"),
    )
    val avgTemp = if (temps.isNotEmpty()) temps.average() else null
    val tone = tyreTone(avgTemp)
    val wearRemaining = ((1.0 - (tyre?.num("wear_raw") ?: 0.0)) * 100.0).coerceIn(0.0, 100.0)
    val brakeTemp = tyre?.num("brake_temp_c")
    val pressure = tyre?.num("pressure_kpa")
    val compound = tyre?.str("compound").orEmpty()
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
            Text(compound.ifBlank { "–" }.uppercase(), fontSize = 9.sp, color = TextDim)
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
                    if (brakeTemp != null) "${brakeTemp.roundToInt()} °C" else "–",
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
                    if (tyre != null) "%.1f %%".format(Locale.US, wearRemaining) else "–",
                    fontSize = 16.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (tyre != null) wearColor(wearRemaining) else TextDim,
                )
            }
        }
        Text(
            if (pressure != null) "Druck %.1f kPa".format(Locale.US, pressure) else "Druck –",
            fontSize = 10.sp,
            color = TextDim,
        )
    }
}

@Composable
private fun LiveTower(data: JSONObject) {
    val timing = data.arr("timing")?.objects().orEmpty()
    Panel {
        SectionTitle("Timing-Turm")
        if (timing.isEmpty()) {
            Text("Keine Gegnerdaten in dieser Session.", fontSize = 12.sp, color = TextDim)
        } else {
            timing.forEach { entry ->
                val player = entry.bool("is_player")
                val position = entry.int("position")
                val gap = entry.num("gap_s") ?: 0.0
                Row(
                    Modifier.fillMaxWidth().padding(vertical = 3.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Text(
                        "P$position",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = if (player) Lime else TextMain,
                        modifier = Modifier.width(30.dp),
                    )
                    Column(Modifier.weight(1f)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(
                                entry.str("name").ifBlank { "–" },
                                fontSize = 13.sp,
                                fontWeight = if (player) FontWeight.SemiBold else FontWeight.Normal,
                                color = if (player) Lime else TextMain,
                                maxLines = 1,
                            )
                            if (player) Badge("Du", BadgeTone.Ok)
                        }
                        Text(
                            "${entry.str("car_class").ifBlank { "–" }} · ${entry.int("laps")} Runden" +
                                if (entry.bool("in_pits")) " · Box" else "",
                            fontSize = 11.sp,
                            color = TextDim,
                        )
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        val last = entry.num("last_lap_s") ?: 0.0
                        val best = entry.num("best_lap_s") ?: 0.0
                        Text(
                            "${if (last > 0) "%.3f".format(Locale.US, last) else "–"} / ${if (best > 0) "%.3f".format(Locale.US, best) else "–"}",
                            fontSize = 12.sp,
                            color = TextMain,
                        )
                        Text(
                            if (position == 1) "Leader" else "+%.3f".format(Locale.US, gap),
                            fontSize = 11.sp,
                            color = TextDim,
                        )
                    }
                }
            }
        }
    }
}
