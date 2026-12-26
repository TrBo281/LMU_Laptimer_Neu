package com.lmulaptimer.neu.ui

import android.graphics.Paint
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt

data class ChartSeries(
    val xs: List<Float>,
    val ys: List<Float?>,
    val color: Color,
    val width: Float = 2f,
    val dashed: Boolean = false,
    val fill: Color? = null,
    val fillBase: Float? = null,
    val markers: Boolean = false,
)

private fun niceTicks(min: Float, max: Float, count: Int = 4): List<Float> {
    if (!(max > min)) return listOf(min)
    val raw = (max - min) / count
    val magnitude = 10.0.pow(floor(log10(raw.toDouble()))).toFloat()
    val steps = listOf(1f, 2f, 2.5f, 5f, 10f)
    var step = magnitude
    for (s in steps) {
        if (s * magnitude >= raw) {
            step = s * magnitude
            break
        }
    }
    val start = ceil(min / step) * step
    val ticks = mutableListOf<Float>()
    var value = start
    while (value <= max + step * 1e-4f) {
        ticks.add((value * 1000f).roundToInt() / 1000f)
        value += step
    }
    return ticks.ifEmpty { listOf(min, max) }
}

@Composable
fun LineChart(
    series: List<ChartSeries>,
    xMin: Float,
    xMax: Float,
    yMin: Float,
    yMax: Float,
    modifier: Modifier = Modifier,
    yTicks: List<Float>? = null,
    formatY: (Float) -> String = { "%.0f".format(it) },
    formatX: (Float) -> String = { value ->
        if (value >= 1000f) "%.2f km".format(java.util.Locale.US, value / 1000f)
        else "${value.roundToInt()} m"
    },
    refLines: List<Float> = emptyList(),
) {
    Canvas(modifier) {
        val left = 44.dp.toPx()
        val right = 8.dp.toPx()
        val top = 8.dp.toPx()
        val bottom = 20.dp.toPx()
        val plotW = size.width - left - right
        val plotH = size.height - top - bottom
        if (plotW <= 10f || plotH <= 10f) return@Canvas
        if (!(xMax > xMin) || !(yMax > yMin)) return@Canvas

        fun sx(x: Float) = left + ((x - xMin) / (xMax - xMin)) * plotW
        fun sy(y: Float) = top + (1f - (y - yMin) / (yMax - yMin)) * plotH

        val textPaint = Paint().apply {
            isAntiAlias = true
            textSize = 10.sp.toPx()
        }

        // grid + y labels
        textPaint.color = TextFaint.toArgb()
        textPaint.textAlign = Paint.Align.RIGHT
        for (tick in yTicks ?: niceTicks(yMin, yMax)) {
            if (tick < yMin - 1e-4f || tick > yMax + 1e-4f) continue
            val y = sy(tick)
            drawLine(Color(0x0FFFFFFF), Offset(left, y), Offset(left + plotW, y), 1f)
            drawContext.canvas.nativeCanvas.drawText(formatY(tick), left - 6.dp.toPx(), y + 3.dp.toPx(), textPaint)
        }

        // x labels
        textPaint.color = Color(0x66FFFFFF).toArgb()
        textPaint.textAlign = Paint.Align.CENTER
        for (i in 0..4) {
            val value = xMin + (xMax - xMin) * i / 4f
            val x = sx(value).coerceIn(left + 16.dp.toPx(), left + plotW - 16.dp.toPx())
            drawContext.canvas.nativeCanvas.drawText(formatX(value), x, top + plotH + 14.dp.toPx(), textPaint)
        }

        // reference lines
        for (line in refLines) {
            if (line < yMin || line > yMax) continue
            drawLine(Color(0x40FFFFFF), Offset(left, sy(line)), Offset(left + plotW, sy(line)), 1f)
        }

        // clip the plot area
        val plotClip = Path().apply {
            addRect(androidx.compose.ui.geometry.Rect(left, top, left + plotW, top + plotH))
        }
        clipPath(plotClip) {
            for (item in series) {
                val count = min(item.xs.size, item.ys.size)
                if (count == 0) continue
                val dash = if (item.dashed) PathEffect.dashPathEffect(floatArrayOf(9f, 7f)) else null

                // fill under the line (per contiguous run)
                val fillColor = item.fill
                if (fillColor != null) {
                    val base = sy(item.fillBase ?: yMin)
                    var start = -1
                    for (i in 0..count) {
                        val valid = i < count && item.ys[i] != null
                        if (valid && start < 0) start = i
                        if (!valid && start >= 0) {
                            val path = Path()
                            path.moveTo(sx(item.xs[start]), base)
                            for (j in start until i) {
                                path.lineTo(sx(item.xs[j]), sy(item.ys[j]!!))
                            }
                            path.lineTo(sx(item.xs[i - 1]), base)
                            path.close()
                            drawPath(path, fillColor)
                            start = -1
                        }
                    }
                }

                val path = Path()
                var started = false
                for (i in 0 until count) {
                    val value = item.ys[i] ?: run { started = false; null }
                    if (value == null) continue
                    val px = sx(item.xs[i])
                    val py = sy(value)
                    if (!started) {
                        path.moveTo(px, py)
                        started = true
                    } else {
                        path.lineTo(px, py)
                    }
                }
                drawPath(
                    path,
                    item.color,
                    style = Stroke(
                        width = item.width.dp.toPx(),
                        cap = StrokeCap.Round,
                        join = StrokeJoin.Round,
                        pathEffect = dash,
                    ),
                )
                if (item.markers) {
                    for (i in 0 until count) {
                        val value = item.ys[i] ?: continue
                        drawCircle(item.color, 2.6.dp.toPx(), Offset(sx(item.xs[i]), sy(value)))
                    }
                }
            }
        }

        drawRect(Color(0x1FFFFFFF), Offset(left, top), androidx.compose.ui.geometry.Size(plotW, plotH), style = Stroke(1f))
    }
}


// -- track map ------------------------------------------------------------

data class MapTrace(
    val posX: List<Double?>,
    val posZ: List<Double?>,
    val throttle: List<Double?>,
    val brake: List<Double?>,
)

private fun MapTrace.points(): List<Triple<Double, Double, Int>> {
    val result = mutableListOf<Triple<Double, Double, Int>>()
    val count = min(posX.size, posZ.size)
    for (i in 0 until count) {
        val x = posX[i]
        val z = posZ[i]
        if (x != null && z != null) result.add(Triple(x, z, i))
    }
    return result
}

fun mapUsable(ref: MapTrace, target: MapTrace): Boolean {
    val all = ref.points() + target.points()
    if (all.size < 10) return false
    val minX = all.minOf { it.first }
    val maxX = all.maxOf { it.first }
    val minZ = all.minOf { it.second }
    val maxZ = all.maxOf { it.second }
    return maxX - minX >= 5.0 && maxZ - minZ >= 5.0
}

@Composable
fun TrackMap(ref: MapTrace, target: MapTrace, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val refPts = ref.points()
        val targetPts = target.points()
        val all = refPts + targetPts
        if (all.size < 10) return@Canvas
        val minX = all.minOf { it.first }
        val maxX = all.maxOf { it.first }
        val minZ = all.minOf { it.second }
        val maxZ = all.maxOf { it.second }
        val spanX = max(maxX - minX, 1.0)
        val spanZ = max(maxZ - minZ, 1.0)
        val pad = 18.dp.toPx()
        val scale = min((size.width - 2 * pad) / spanX, (size.height - 2 * pad) / spanZ).toFloat()
        val offX = (size.width - spanX.toFloat() * scale) / 2f
        val offY = (size.height - spanZ.toFloat() * scale) / 2f
        fun project(x: Double, z: Double): Offset = Offset(
            offX + (x - minX).toFloat() * scale,
            size.height - offY - (z - minZ).toFloat() * scale,
        )

        // subtle grid
        var gx = 40.dp.toPx()
        while (gx < size.width) {
            drawLine(Color(0x0AFFFFFF), Offset(gx, 8.dp.toPx()), Offset(gx, size.height - 8.dp.toPx()), 1f)
            gx += 56.dp.toPx()
        }
        var gy = 40.dp.toPx()
        while (gy < size.height) {
            drawLine(Color(0x0AFFFFFF), Offset(8.dp.toPx(), gy), Offset(size.width - 8.dp.toPx(), gy), 1f)
            gy += 56.dp.toPx()
        }

        // reference lap: neutral dashed outline
        if (refPts.size > 1) {
            val path = Path()
            refPts.forEachIndexed { index, (x, z) ->
                val p = project(x, z)
                if (index == 0) path.moveTo(p.x, p.y) else path.lineTo(p.x, p.y)
            }
            drawPath(
                path,
                Color(0x8CA0AAB9),
                style = Stroke(2.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(10f, 8f))),
            )
        }

        // heatmap of the comparison lap: mint = throttle, red = brake
        val heatPts = if (targetPts.size > 10) targetPts else refPts
        val heat = if (targetPts.size > 10) target else ref
        val heatThrottle = heat.throttle
        val heatBrake = heat.brake
        for (i in 0 until heatPts.size - 1) {
            val (ax, az, ai) = heatPts[i]
            val (bx, bz, bi) = heatPts[i + 1]
            val p0 = project(ax, az)
            val p1 = project(bx, bz)
            val thr = ((heatThrottle.getOrNull(ai) ?: 0.0) + (heatThrottle.getOrNull(bi) ?: 0.0)) / 2.0
            val brk = ((heatBrake.getOrNull(ai) ?: 0.0) + (heatBrake.getOrNull(bi) ?: 0.0)) / 2.0
            drawLine(Color(0x8C000000), p0, p1, 5.2.dp.toPx(), cap = StrokeCap.Round)
            val color = when {
                brk < 0.06 && thr < 0.06 -> Color(0x66A0AAB9)
                brk >= thr -> Color(1f, 92f / 255f, 116f / 255f, (0.28 + 0.72 * brk.coerceIn(0.0, 1.0)).toFloat())
                else -> Color(39f / 255f, 232f / 255f, 141f / 255f, (0.24 + 0.76 * thr.coerceIn(0.0, 1.0)).toFloat())
            }
            drawLine(color, p0, p1, 3.2.dp.toPx(), cap = StrokeCap.Round)
        }

        // start / finish marker
        heatPts.firstOrNull()?.let { (x, z, _) ->
            val p = project(x, z)
            val half = 4.dp.toPx()
            drawRect(Color.White, Offset(p.x - half, p.y - half), androidx.compose.ui.geometry.Size(half * 2, half * 2))
        }
    }
}
