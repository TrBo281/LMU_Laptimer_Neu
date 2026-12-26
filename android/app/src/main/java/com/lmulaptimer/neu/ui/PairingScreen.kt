package com.lmulaptimer.neu.ui

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import com.lmulaptimer.neu.BuildConfig
import com.lmulaptimer.neu.data.Repo
import com.lmulaptimer.neu.data.discoverBridge
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun PairingScreen(repo: Repo, onClose: (() -> Unit)? = null) {
    var url by remember { mutableStateOf(repo.baseUrl) }
    var token by remember { mutableStateOf(repo.token) }
    var status by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var bridgeVersion by remember { mutableStateOf("–") }
    var bridgeSource by remember { mutableStateOf("–") }
    var qr by remember { mutableStateOf<Bitmap?>(null) }
    var discovering by remember { mutableStateOf(false) }
    var discoveryStatus by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current

    fun persist() {
        repo.baseUrl = url
        repo.token = token
    }

    val scanQr = rememberLauncherForActivityResult(ScanContract()) { result ->
        val contents = result.contents
        if (contents.isNullOrBlank()) {
            status = "QR-Scan abgebrochen."
        } else {
            val parts = contents.split('|', limit = 2)
            if (parts.size == 2 && parts[0].isNotBlank() && parts[1].isNotBlank()) {
                url = parts[0].trim()
                token = parts[1].trim()
                persist()
                status = "Pairing übernommen: URL und Token gesetzt."
            } else {
                status = "QR-Code enthält nicht das Format URL|Token."
            }
        }
    }

    val cameraPermission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            scanQr.launch(
                ScanOptions()
                    .setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                    .setPrompt("Bridge-QR-Code scannen")
                    .setBeepEnabled(false)
                    .setOrientationLocked(true)
            )
        } else {
            status = "Kamera-Berechtigung wird für den QR-Scan benötigt."
        }
    }

    fun startDiscovery() {
        if (discovering) return
        discovering = true
        discoveryStatus = "Suche Bridge im WLAN…"
        scope.launch {
            val found = discoverBridge(context)
            if (found != null) {
                url = found.url
                persist()
                discoveryStatus = "Bridge gefunden: ${found.url}"
                status = "Bridge gefunden. Falls nötig noch den Token eintragen."
            } else {
                discoveryStatus = "Keine Bridge gefunden. URL von Hand eintragen."
            }
            discovering = false
        }
    }

    // Android 16+ gates local-network access behind a runtime permission.
    val localNetworkPermission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            startDiscovery()
        } else {
            discoveryStatus = "Ohne lokale Netzwerk-Berechtigung findet die Suche die Bridge nicht."
        }
    }

    LaunchedEffect(url, token) {
        qr = if (url.isBlank() || token.isBlank()) {
            null
        } else {
            withContext(Dispatchers.Default) { makeQr("${url.trim()}|${token.trim()}") }
        }
    }

    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("Pairing", fontSize = 24.sp, fontWeight = FontWeight.Bold, color = TextMain)
            if (onClose != null && url.isNotBlank() && token.isNotBlank()) {
                PillButton("Zum Dashboard →", onClick = onClose, primary = true)
            }
        }
        Text(
            "Die Bridge läuft auf dem PC mit LMU. Beide Geräte müssen im selben WLAN sein.",
            fontSize = 12.sp,
            color = TextDim,
        )

        Panel(Modifier.fillMaxWidth()) {
            OutlinedTextField(
                value = url,
                onValueChange = { url = it; persist() },
                label = { Text("Bridge-URL", fontSize = 11.sp) },
                placeholder = { Text("http://192.168.178.39:8756", fontSize = 12.sp) },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(),
            )
            OutlinedTextField(
                value = token,
                onValueChange = { token = it; persist() },
                label = { Text("Token", fontSize = 11.sp) },
                singleLine = true,
                textStyle = MaterialTheme.typography.bodyMedium.copy(fontFamily = FontFamily.Monospace),
                modifier = Modifier.fillMaxWidth(),
            )
            Text(
                "URL und Token stehen auf der Pairing-Seite der Bridge: http://127.0.0.1:8756/pair",
                fontSize = 11.sp,
                color = TextDim,
            )
        }

        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(
                onClick = {
                    persist()
                    busy = true
                    status = "Prüfe Verbindung…"
                    scope.launch {
                        status = repo.testConnection()
                        val health = repo.health()
                        bridgeVersion = health?.optString("version", "–") ?: "–"
                        bridgeSource = health?.optString("source", "–") ?: "–"
                        busy = false
                    }
                },
                enabled = !busy,
                colors = ButtonDefaults.buttonColors(containerColor = Surface2, contentColor = TextMain),
                modifier = Modifier.weight(1f),
            ) {
                Text("Testen", fontSize = 13.sp)
            }
            OutlinedButton(
                onClick = {
                    if (discovering) return@OutlinedButton
                    if (Build.VERSION.SDK_INT >= 36 &&
                        ContextCompat.checkSelfPermission(
                            context,
                            Manifest.permission.ACCESS_LOCAL_NETWORK,
                        ) != PackageManager.PERMISSION_GRANTED
                    ) {
                        localNetworkPermission.launch(Manifest.permission.ACCESS_LOCAL_NETWORK)
                    } else {
                        startDiscovery()
                    }
                },
                enabled = !discovering,
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Cyan),
                modifier = Modifier.weight(1f),
            ) {
                Text(if (discovering) "Suche…" else "Bridge suchen", fontSize = 13.sp)
            }
        }

        if (discoveryStatus.isNotBlank()) {
            Text(discoveryStatus, fontSize = 12.sp, color = TextDim)
        }

        if (status.isNotBlank()) {
            Panel(Modifier.fillMaxWidth()) {
                Text(status, fontSize = 13.sp, color = TextMain)
            }
        }

        Panel(Modifier.fillMaxWidth()) {
            Label("Pairing & Versionen")
            Row(verticalAlignment = Alignment.CenterVertically) {
                val bitmap = qr
                if (bitmap != null) {
                    Image(
                        bitmap = bitmap.asImageBitmap(),
                        contentDescription = "Pairing-QR-Code",
                        modifier = Modifier.width(140.dp).height(140.dp),
                    )
                } else {
                    Text(
                        "URL und Token eintragen – dann erscheint hier der QR-Code.",
                        fontSize = 11.sp,
                        color = TextDim,
                        modifier = Modifier.width(140.dp),
                    )
                }
                Column(Modifier.weight(1f).padding(start = 12.dp)) {
                    Text("App ${BuildConfig.VERSION_NAME}", fontSize = 12.sp, color = TextMain)
                    Text("Bridge $bridgeVersion", fontSize = 12.sp, color = TextMain)
                    Text("Quelle: $bridgeSource", fontSize = 11.sp, color = TextDim)
                    Text(
                        "Der QR-Code enthält URL|Token zum Abgleich auf einem zweiten Gerät.",
                        fontSize = 10.sp,
                        color = TextDim,
                    )
                    OutlinedButton(
                        onClick = {
                            if (ContextCompat.checkSelfPermission(
                                    context,
                                    Manifest.permission.CAMERA,
                                ) == PackageManager.PERMISSION_GRANTED
                            ) {
                                scanQr.launch(
                                    ScanOptions()
                                        .setDesiredBarcodeFormats(ScanOptions.QR_CODE)
                                        .setPrompt("Bridge-QR-Code scannen")
                                        .setBeepEnabled(false)
                                        .setOrientationLocked(true)
                                )
                            } else {
                                cameraPermission.launch(Manifest.permission.CAMERA)
                            }
                        },
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = Cyan),
                    ) {
                        Text("QR-Code scannen", fontSize = 11.sp)
                    }
                }
            }
        }

        Panel(Modifier.fillMaxWidth()) {
            Label("Emulator")
            OutlinedButton(
                onClick = { repo.baseUrl = "http://10.0.2.2:8756"; url = repo.baseUrl },
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Cyan),
            ) {
                Text("Emulator-URL setzen (10.0.2.2)", fontSize = 12.sp)
            }
        }
    }
}

private fun makeQr(text: String, size: Int = 480): Bitmap? = try {
    val matrix = QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, size, size)
    val bitmap = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
    for (x in 0 until size) {
        for (y in 0 until size) {
            bitmap.setPixel(
                x,
                y,
                if (matrix[x, y]) android.graphics.Color.BLACK else android.graphics.Color.WHITE,
            )
        }
    }
    bitmap
} catch (_: Exception) {
    null
}
