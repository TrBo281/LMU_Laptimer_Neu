package com.lmulaptimer.neu.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun GofastBackground(content: @Composable BoxScope.() -> Unit) {
    Box(
        Modifier
            .fillMaxSize()
            .drawBehind {
                drawRect(Color.Black)
                drawRect(
                    Brush.verticalGradient(
                        colors = listOf(Color(0xFF07130D), Color.Black),
                        startY = 0f,
                        endY = size.height * 0.45f,
                    )
                )
            }
            .systemBarsPadding(),
        content = content,
    )
}

@Composable
fun Panel(
    modifier: Modifier = Modifier,
    padding: Dp = 16.dp,
    content: @Composable ColumnScope.() -> Unit,
) {
    val shape = RoundedCornerShape(22.dp)
    Column(
        modifier
            .clip(shape)
            .background(Brush.verticalGradient(listOf(Color(0x14FFFFFF), Color(0x06FFFFFF))))
            .border(1.dp, Line, shape)
            .padding(padding),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        content = content,
    )
}

@Composable
fun Label(text: String, modifier: Modifier = Modifier) {
    Text(
        text = text.uppercase(),
        modifier = modifier,
        color = TextFaint,
        fontSize = 10.sp,
        fontWeight = FontWeight.SemiBold,
        letterSpacing = 1.4.sp,
    )
}

@Composable
fun SectionTitle(title: String, note: String? = null, modifier: Modifier = Modifier) {
    Row(
        modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.Bottom,
    ) {
        Text(title, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = TextMain)
        if (!note.isNullOrBlank()) {
            Text(note, fontSize = 11.sp, color = TextDim)
        }
    }
}

enum class KpiTone { Normal, Accent, Positive, Negative, Warn }

@Composable
fun Kpi(
    label: String,
    value: String,
    sub: String? = null,
    tone: KpiTone = KpiTone.Normal,
    valueColor: Color? = null,
    modifier: Modifier = Modifier,
) {
    val shape = RoundedCornerShape(20.dp)
    Box(
        modifier
            .clip(shape)
            .background(Brush.verticalGradient(listOf(Color(0x16FFFFFF), Color(0x08FFFFFF))))
            .border(1.dp, Line, shape)
            .padding(horizontal = 16.dp, vertical = 14.dp)
    ) {
        Column {
            Label(label)
            Spacer(Modifier.height(6.dp))
            val color = valueColor ?: when (tone) {
                KpiTone.Accent -> Lime
                KpiTone.Positive -> Lime
                KpiTone.Negative -> Bad
                KpiTone.Warn -> Warn
                KpiTone.Normal -> TextMain
            }
            Text(
                value,
                fontSize = 24.sp,
                fontWeight = FontWeight.SemiBold,
                color = color,
                maxLines = 1,
            )
            if (!sub.isNullOrBlank()) {
                Spacer(Modifier.height(4.dp))
                Text(sub, fontSize = 11.sp, color = TextDim)
            }
        }
    }
}

enum class BadgeTone { Neutral, Ok, Bad, Warn, Info }

@Composable
fun Badge(text: String, tone: BadgeTone = BadgeTone.Neutral, modifier: Modifier = Modifier) {
    val (fg, bg, border) = when (tone) {
        BadgeTone.Neutral -> Triple(TextMuted, Color(0x0DFFFFFF), Line)
        BadgeTone.Ok -> Triple(Lime, Color(0x1427E88D), Color(0x6627E88D))
        BadgeTone.Bad -> Triple(Bad, Color(0x24FF5A72), Color(0x66FF5A72))
        BadgeTone.Warn -> Triple(Warn, Color(0x21FFC46B), Color(0x66FFC46B))
        BadgeTone.Info -> Triple(Cyan, Color(0x246CB8FF), Color(0x666CB8FF))
    }
    val shape = RoundedCornerShape(50)
    Text(
        text,
        modifier = modifier
            .clip(shape)
            .background(bg)
            .border(1.dp, border, shape)
            .padding(horizontal = 9.dp, vertical = 2.dp),
        color = fg,
        fontSize = 10.sp,
        fontWeight = FontWeight.SemiBold,
        maxLines = 1,
    )
}

enum class NoticeTone { Warn, Ok, Info }

@Composable
fun Notice(
    title: String,
    body: String? = null,
    tone: NoticeTone = NoticeTone.Warn,
    modifier: Modifier = Modifier,
) {
    val color = when (tone) {
        NoticeTone.Warn -> Warn
        NoticeTone.Ok -> Lime
        NoticeTone.Info -> Cyan
    }
    val shape = RoundedCornerShape(16.dp)
    Row(
        modifier
            .fillMaxWidth()
            .clip(shape)
            .background(color.copy(alpha = 0.07f))
            .border(1.dp, color.copy(alpha = 0.35f), shape)
            .padding(horizontal = 14.dp, vertical = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Box(
            Modifier
                .padding(top = 1.dp)
                .clip(RoundedCornerShape(50))
                .border(1.dp, color, RoundedCornerShape(50))
                .width(18.dp)
                .height(18.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text("i", color = color, fontSize = 10.sp, fontWeight = FontWeight.Bold)
        }
        Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(title, color = color, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
            if (!body.isNullOrBlank()) {
                Text(body, color = TextMuted, fontSize = 12.sp, lineHeight = 17.sp)
            }
        }
    }
}

@Composable
fun Meter(progress: Float, color: Color, modifier: Modifier = Modifier) {
    val clamped = progress.coerceIn(0f, 1f)
    val shape = RoundedCornerShape(50)
    Box(
        modifier
            .fillMaxWidth()
            .height(8.dp)
            .clip(shape)
            .background(Color(0x12FFFFFF))
            .border(1.dp, BorderSoft, shape)
    ) {
        Box(
            Modifier
                .fillMaxWidth(clamped)
                .height(8.dp)
                .clip(shape)
                .background(color)
        )
    }
}

@Composable
fun PillButton(
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    primary: Boolean = false,
    enabled: Boolean = true,
) {
    val shape = RoundedCornerShape(50)
    val base = modifier
        .alpha(if (enabled) 1f else 0.45f)
        .clip(shape)
        .then(
            if (primary) Modifier.background(Brush.linearGradient(listOf(Color(0xFF4DF2A9), Lime)))
            else Modifier.background(Color(0x0AFFFFFF)).border(1.dp, Line, shape)
        )
        .clickable(enabled = enabled, onClick = onClick)
        .padding(horizontal = 16.dp, vertical = 9.dp)
    Text(
        text,
        modifier = base,
        color = if (primary) Color(0xFF00170C) else TextMain,
        fontSize = 12.sp,
        fontWeight = FontWeight.SemiBold,
        maxLines = 1,
    )
}

@Composable
fun EmptyState(title: String, body: String, modifier: Modifier = Modifier) {
    val shape = RoundedCornerShape(22.dp)
    Column(
        modifier
            .fillMaxWidth()
            .clip(shape)
            .background(Color(0x04FFFFFF))
            .border(1.dp, Line, shape)
            .padding(horizontal = 18.dp, vertical = 40.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(title, fontSize = 17.sp, fontWeight = FontWeight.SemiBold, color = TextMain)
        Text(body, fontSize = 13.sp, color = TextDim)
    }
}

data class PickerOption(val value: String, val label: String)

@Composable
fun Picker(
    label: String,
    options: List<PickerOption>,
    selectedValue: String?,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier,
    placeholder: String = "–",
) {
    var open by remember { mutableStateOf(false) }
    val selectedLabel = options.firstOrNull { it.value == selectedValue }?.label ?: placeholder
    Column(modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Label(label)
        Box {
            Row(
                Modifier
                    .widthIn(max = 320.dp)
                    .clip(RoundedCornerShape(50))
                    .background(Color(0x0AFFFFFF))
                    .border(1.dp, Line, RoundedCornerShape(50))
                    .clickable { open = true }
                    .padding(horizontal = 14.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    selectedLabel,
                    fontSize = 12.sp,
                    color = TextMain,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                Text("▾", fontSize = 11.sp, color = TextDim)
            }
            DropdownMenu(
                expanded = open,
                onDismissRequest = { open = false },
                containerColor = Surface1,
            ) {
                options.forEach { option ->
                    DropdownMenuItem(
                        text = {
                            Text(
                                option.label,
                                fontSize = 12.sp,
                                color = if (option.value == selectedValue) Lime else TextMain,
                            )
                        },
                        onClick = {
                            open = false
                            onSelect(option.value)
                        },
                    )
                }
            }
        }
    }
}

@Composable
fun InfoGrid(
    items: List<Pair<String, String>>,
    columns: Int = 2,
    modifier: Modifier = Modifier,
) {
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val gap = 12.dp
        val itemWidth = (maxWidth - gap * (columns - 1)) / columns
        Column(verticalArrangement = Arrangement.spacedBy(gap)) {
            items.chunked(columns).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
                    row.forEach { (label, value) ->
                        Column(Modifier.width(itemWidth)) {
                            Label(label)
                            Spacer(Modifier.height(3.dp))
                            Text(value, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = TextMain)
                        }
                    }
                    repeat(columns - row.size) { Spacer(Modifier.width(itemWidth)) }
                }
            }
        }
    }
}

data class KpiItem(
    val label: String,
    val value: String,
    val sub: String? = null,
    val tone: KpiTone = KpiTone.Normal,
    val valueColor: Color? = null,
)

@Composable
fun KpiGrid(
    items: List<KpiItem>,
    modifier: Modifier = Modifier,
    wideColumns: Int = 4,
) {
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val columns = if (maxWidth >= 720.dp) wideColumns else 2
        val gap = 10.dp
        Column(verticalArrangement = Arrangement.spacedBy(gap)) {
            items.chunked(columns).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
                    row.forEach { item ->
                        Kpi(
                            label = item.label,
                            value = item.value,
                            sub = item.sub,
                            tone = item.tone,
                            valueColor = item.valueColor,
                            modifier = Modifier.weight(1f),
                        )
                    }
                    repeat(columns - row.size) { Spacer(Modifier.weight(1f)) }
                }
            }
        }
    }
}

@Composable
fun StatCell(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
    valueColor: Color = TextMain,
    valueSize: Int = 19,
) {
    Column(modifier) {
        Label(label)
        Spacer(Modifier.height(3.dp))
        Text(value, fontSize = valueSize.sp, fontWeight = FontWeight.SemiBold, color = valueColor, maxLines = 1)
    }
}
