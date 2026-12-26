package com.lmulaptimer.neu.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// gofast.gg palette: black background, mint accent, glassy panels.
val Bg = Color(0xFF000000)
val Surface1 = Color(0xFF0B0D10)
val Surface2 = Color(0xFF14171C)
val Line = Color(0x1FFFFFFF)
val BorderSoft = Color(0x12FFFFFF)
val TextMain = Color(0xFFFFFFFF)
val TextDim = Color(0x99FFFFFF)
val TextMuted = Color(0xB3FFFFFF)
val TextFaint = Color(0x66FFFFFF)
val Lime = Color(0xFF27E88D)
val Cyan = Color(0xFF6CB8FF)
val Warn = Color(0xFFFFC46B)
val Bad = Color(0xFFFF5A72)
val Violet = Color(0xFFB99BFF)

private val scheme = darkColorScheme(
    primary = Lime,
    onPrimary = Bg,
    secondary = Cyan,
    onSecondary = Bg,
    background = Bg,
    onBackground = TextMain,
    surface = Surface1,
    onSurface = TextMain,
    surfaceVariant = Surface2,
    onSurfaceVariant = TextDim,
    outline = Line,
    error = Bad,
    onError = Bg,
)

@Composable
fun LmuTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, content = content)
}
