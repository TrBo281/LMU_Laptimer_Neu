package com.lmulaptimer.neu.ui

import androidx.compose.ui.graphics.Color
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToLong

private val SESSION_TYPES = mapOf(
    "practice" to "Training",
    "qualifying" to "Qualifying",
    "race" to "Rennen",
    "warmup" to "Warmup",
    "testday" to "Testtag",
)

private val REASONS = mapOf(
    "out_lap" to "Outlap",
    "in_lap" to "Inlap",
    "invalidated" to "Ungültig",
    "pit_lane" to "Boxengasse",
    "yellow" to "Gelb",
    "teleport" to "Teleport",
    "incomplete" to "Unvollständig",
    "short" to "Zu kurz",
    "slow" to "Langsam",
)

private val DATE_FORMAT = DateTimeFormatter.ofPattern("dd.MM.yyyy, HH:mm", Locale.US)

fun fmtTime(ms: Double?): String {
    if (ms == null || ms <= 0) return "–"
    val total = ms.roundToLong()
    val minutes = total / 60000
    val seconds = (total % 60000) / 1000
    val millis = total % 1000
    return "%d:%02d.%03d".format(minutes, seconds, millis)
}

fun fmtTimeMs(ms: Long?): String = fmtTime(ms?.toDouble())

fun fmtSeconds(seconds: Double?, digits: Int = 3): String {
    if (seconds == null || seconds.isNaN()) return "–"
    return "%.${digits}f".format(Locale.US, seconds)
}

fun fmtDelta(seconds: Double?, digits: Int = 3): String {
    if (seconds == null || seconds.isNaN()) return "–"
    val sign = if (seconds > 0) "+" else if (seconds < 0) "−" else "±"
    return "$sign${"%.${digits}f".format(Locale.US, abs(seconds))}"
}

fun fmtDeltaMs(ms: Double?, digits: Int = 3): String =
    if (ms == null) "–" else fmtDelta(ms / 1000.0, digits)

fun deltaColor(seconds: Double?): Color {
    if (seconds == null || seconds.isNaN()) return TextDim
    if (seconds > 0.0005) return Bad
    if (seconds < -0.0005) return Lime
    return TextDim
}

fun deltaMsColor(ms: Double?): Color = if (ms == null) TextDim else deltaColor(ms / 1000.0)

fun fmtDistance(meters: Double?): String {
    if (meters == null) return "–"
    return if (meters >= 1000) "%.2f km".format(Locale.US, meters / 1000.0)
    else "${meters.roundToLong()} m"
}

fun dateLabel(iso: String?): String {
    if (iso.isNullOrBlank()) return "–"
    return try {
        OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault()).format(DATE_FORMAT)
    } catch (_: Exception) {
        iso
    }
}

fun sessionTypeLabel(value: String?): String =
    SESSION_TYPES[value] ?: value?.takeIf { it.isNotBlank() } ?: "–"

fun reasonLabels(reasons: List<String>): String =
    reasons.joinToString(", ") { REASONS[it] ?: it }

fun trackFileName(track: String?): String {
    val safe = (track ?: "").replace(Regex("[^A-Za-z0-9]+"), "_").trim('_').ifEmpty { "Strecke" }
    return "LMU_$safe.xlsx"
}

fun tyreTone(tempC: Double?): Color {
    if (tempC == null) return TextDim
    return when {
        tempC < 75.0 -> Cyan
        tempC > 105.0 -> Bad
        else -> Lime
    }
}

fun wearColor(remainingPct: Double): Color = when {
    remainingPct < 30.0 -> Bad
    remainingPct < 60.0 -> Warn
    else -> Lime
}
