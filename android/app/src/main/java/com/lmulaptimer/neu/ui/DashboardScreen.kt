package com.lmulaptimer.neu.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lmulaptimer.neu.data.CoachVoice
import com.lmulaptimer.neu.data.Repo
import com.lmulaptimer.neu.data.arr
import com.lmulaptimer.neu.data.bool
import com.lmulaptimer.neu.data.int
import com.lmulaptimer.neu.data.num
import com.lmulaptimer.neu.data.objects
import com.lmulaptimer.neu.data.str
import com.lmulaptimer.neu.ui.tabs.ExportTab
import com.lmulaptimer.neu.ui.tabs.LapsTab
import com.lmulaptimer.neu.ui.tabs.LiveTab
import com.lmulaptimer.neu.ui.tabs.StrategyTab
import com.lmulaptimer.neu.ui.tabs.TelemetryTab
import kotlinx.coroutines.delay
import org.json.JSONObject

private data class DashboardTab(val id: String, val title: String)

private val TABS = listOf(
    DashboardTab("live", "Live"),
    DashboardTab("laps", "Rundenzeit"),
    DashboardTab("telemetry", "Telemetrie"),
    DashboardTab("strategy", "Strategie"),
    DashboardTab("export", "Session & Excel"),
)

@Composable
fun LmuApp(repo: Repo) {
    var showPairing by remember { mutableStateOf(repo.baseUrl.isBlank()) }
    var dashboardKey by remember { mutableIntStateOf(0) }
    if (showPairing) {
        GofastBackground {
            PairingScreen(
                repo = repo,
                onClose = {
                    dashboardKey += 1
                    showPairing = false
                },
            )
        }
    } else {
        key(dashboardKey) {
            DashboardScreen(repo, onOpenPairing = { showPairing = true })
        }
    }
}

@Composable
fun DashboardScreen(repo: Repo, onOpenPairing: () -> Unit) {
    var activeTab by rememberSaveable { mutableStateOf("live") }
    var health by remember { mutableStateOf<JSONObject?>(null) }
    var sessions by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var sessionId by rememberSaveable { mutableStateOf<String?>(null) }
    var telemetryLapId by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    val scrollState = rememberScrollState()
    val context = LocalContext.current
    val voice = remember { CoachVoice(context) }
    var coach by remember { mutableStateOf<JSONObject?>(null) }
    var voiceEnabled by rememberSaveable { mutableStateOf(repo.voiceEnabled) }

    DisposableEffect(Unit) {
        onDispose { voice.shutdown() }
    }

    LaunchedEffect(activeTab) {
        scrollState.scrollTo(0)
    }

    // The engineer is polled on every tab, so calls are spoken while driving.
    LaunchedEffect(refreshKey) {
        var seq = -1
        while (true) {
            val data = repo.getObject("/api/coach", mapOf("after" to seq.toString()))
            if (data != null) {
                coach = data
                val events = data.arr("events")?.objects().orEmpty()
                if (voiceEnabled && voice.ready && events.isNotEmpty()) {
                    // age_s comes from the bridge clock, so clock differences do not matter.
                    val fresh = events.filter { event ->
                        val age = event.num("age_s")
                        (age == null || age <= 10.0) && !event.bool("spoken_pc")
                    }.takeLast(8)
                    // One interrupt per poll: a high-priority call flushes older speech
                    // once, then every call of this batch is queued in order.
                    val interrupt = fresh.any { it.str("priority") == "high" }
                    fresh.forEachIndexed { index, event ->
                        val speech = event.str("speech")
                        if (speech.isNotBlank()) voice.speak(speech, interrupt = interrupt && index == 0)
                    }
                }
                seq = data.int("seq")
            }
            delay(500)
        }
    }

    LaunchedEffect(refreshKey) {
        while (true) {
            health = repo.health()
            val list = repo.getArray("/api/sessions")?.objects() ?: emptyList()
            sessions = list
            val current = sessionId
            if (current == null || list.none { it.str("id") == current }) {
                sessionId = list.firstOrNull()?.str("id")
            }
            delay(3500)
        }
    }

    GofastBackground {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
            Column(Modifier.fillMaxWidth().widthIn(max = 1080.dp)) {
                TopNav(
                    activeTab = activeTab,
                    health = health,
                    onSelect = { activeTab = it },
                    onOpenPairing = onOpenPairing,
                    modifier = Modifier.padding(horizontal = 12.dp).padding(top = 10.dp),
                )
                Column(
                    Modifier
                        .fillMaxWidth()
                        .weight(1f)
                        .verticalScroll(scrollState)
                        .padding(horizontal = 14.dp)
                        .padding(bottom = 40.dp)
                ) {
                    PageHead(
                        activeTab = activeTab,
                        health = health,
                        sessions = sessions,
                        sessionId = sessionId,
                        onSelectSession = {
                            sessionId = it
                            telemetryLapId = null
                        },
                        onRefresh = { refreshKey += 1 },
                    )
                    val currentSession = sessionId
                    if (currentSession == null && activeTab != "live") {
                        EmptyState(
                            title = "Noch keine Session aufgezeichnet",
                            body = "Starte LMU und fahre ein paar Runden. Zum Ausprobieren: Bridge im Demo-Modus starten.",
                        )
                    } else {
                        when (activeTab) {
                            "live" -> LiveTab(
                                repo = repo,
                                coach = coach,
                                voiceEnabled = voiceEnabled,
                                voiceStatus = voice.status,
                                onToggleVoice = {
                                    voiceEnabled = !voiceEnabled
                                    repo.voiceEnabled = voiceEnabled
                                    if (!voiceEnabled) voice.stop()
                                },
                            )
                            "laps" -> if (currentSession != null) {
                                LapsTab(
                                    repo = repo,
                                    sessionId = currentSession,
                                    onOpenLap = { lapId ->
                                        telemetryLapId = lapId
                                        activeTab = "telemetry"
                                    },
                                )
                            }
                            "telemetry" -> if (currentSession != null) {
                                TelemetryTab(repo, currentSession, telemetryLapId)
                            }
                            "strategy" -> if (currentSession != null) {
                                StrategyTab(repo, currentSession)
                            }
                            "export" -> if (currentSession != null) {
                                ExportTab(repo, currentSession)
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun TopNav(
    activeTab: String,
    health: JSONObject?,
    onSelect: (String) -> Unit,
    onOpenPairing: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val shape = RoundedCornerShape(26.dp)
    Column(
        modifier
            .fillMaxWidth()
            .clip(shape)
            .background(Color(0xF2040507))
            .border(1.dp, Line, shape)
            .padding(10.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Box(
                Modifier
                    .size(34.dp)
                    .clip(CircleShape)
                    .background(Brush.linearGradient(listOf(Color(0xFF7BF7BD), Lime, Color(0xFF0AA763)))),
                contentAlignment = Alignment.Center,
            ) {
                Text("LM", color = Color(0xFF00190D), fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
            }
            Column(Modifier.weight(1f)) {
                Text("LMU Laptimer", fontSize = 14.sp, fontWeight = FontWeight.SemiBold, color = TextMain, maxLines = 1)
                Text(
                    "Bridge ${health?.str("version")?.ifBlank { "–" } ?: "–"}",
                    fontSize = 10.sp,
                    color = TextDim,
                    maxLines = 1,
                )
            }
            val connected = health?.bool("connected") ?: false
            val demo = health?.str("source") == "demo"
            val label = when {
                health == null -> "Verbinde…"
                connected && demo -> "Demo verbunden"
                connected -> "LMU verbunden"
                else -> "Nicht verbunden"
            }
            val connShape = RoundedCornerShape(50)
            Row(
                Modifier
                    .clip(connShape)
                    .background(Color(0x08FFFFFF))
                    .border(1.dp, BorderSoft, connShape)
                    .clickable(onClick = onOpenPairing)
                    .padding(horizontal = 10.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Box(
                    Modifier
                        .size(8.dp)
                        .clip(CircleShape)
                        .background(if (connected) Lime else TextFaint)
                )
                Text(label, fontSize = 11.sp, color = TextMuted, maxLines = 1)
            }
        }
        FlowRow(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            TABS.forEach { tab ->
                val active = tab.id == activeTab
                val tabShape = RoundedCornerShape(50)
                Box(
                    Modifier
                        .clip(tabShape)
                        .background(if (active) Color(0x1427E88D) else Color.Transparent)
                        .border(1.dp, if (active) Color(0x6627E88D) else Color.Transparent, tabShape)
                        .clickable { onSelect(tab.id) }
                        .padding(horizontal = 12.dp, vertical = 7.dp)
                ) {
                    Text(
                        tab.title,
                        fontSize = 12.5.sp,
                        fontWeight = FontWeight.Medium,
                        color = if (active) Lime else TextDim,
                        maxLines = 1,
                    )
                }
            }
        }
    }
}

@Composable
private fun PageHead(
    activeTab: String,
    health: JSONObject?,
    sessions: List<JSONObject>,
    sessionId: String?,
    onSelectSession: (String) -> Unit,
    onRefresh: () -> Unit,
) {
    Column(Modifier.padding(top = 18.dp, bottom = 14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(7.dp),
        ) {
            Box(Modifier.size(6.dp).clip(CircleShape).background(Lime))
            Text(
                "TELEMETRY DASHBOARD",
                color = Lime,
                fontSize = 10.sp,
                fontWeight = FontWeight.SemiBold,
                letterSpacing = 2.sp,
            )
        }
        Text(
            TABS.firstOrNull { it.id == activeTab }?.title ?: "Dashboard",
            fontSize = 32.sp,
            fontWeight = FontWeight.SemiBold,
            color = TextMain,
            letterSpacing = (-0.5).sp,
        )
        val connected = health?.bool("connected") ?: false
        val demo = health?.str("source") == "demo"
        val statusLine = when {
            health == null -> "Verbinde…"
            connected -> {
                val track = health.str("track").ifBlank { "?" }
                val car = health.str("car").ifBlank { "?" }
                "$track · $car · Runde ${health.int("lap_number") + 1}"
            }
            else -> {
                val error = health.str("error")
                if (error.isNotBlank()) "Nicht verbunden · $error" else "Nicht verbunden"
            }
        }
        Text(statusLine, fontSize = 13.sp, color = TextMuted, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(
            when {
                connected && demo -> "Demo-Fahrt (keine echten LMU-Daten)"
                connected -> "Shared Memory lesen aktiv"
                else -> "Warte auf LMU_Data"
            },
            fontSize = 11.sp,
            color = TextFaint,
        )
        Spacer(Modifier.height(8.dp))
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.Bottom,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            val options = sessions.map { summary ->
                val best = summary.num("best_lap_ms")?.let { " · Best ${fmtTime(it)}" } ?: ""
                val label = "${summary.str("track").ifBlank { "Unbekannte Strecke" }} · " +
                    "${summary.str("car").ifBlank { "?" }} · ${dateLabel(summary.str("started_at"))} · " +
                    "${summary.int("lap_count")} Runden$best"
                PickerOption(summary.str("id"), label)
            }
            Picker(
                label = "Session",
                options = options,
                selectedValue = sessionId,
                onSelect = onSelectSession,
                modifier = Modifier.weight(1f),
                placeholder = "Keine Session",
            )
            PillButton("↻ Aktualisieren", onClick = onRefresh)
        }
    }
}
