package com.lmulaptimer.neu.data

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

/** Stores the pairing (URL and token) and talks to the bridge. */
class Repo(context: Context) {

    private val prefs = context.getSharedPreferences("lmu_pairing_prefs", Context.MODE_PRIVATE)

    var baseUrl: String
        get() = prefs.getString("base_url", "") ?: ""
        set(value) {
            prefs.edit().putString("base_url", value.trim()).apply()
        }

    var token: String
        get() = prefs.getString("token", "") ?: ""
        set(value) {
            prefs.edit().putString("token", value.trim()).apply()
        }

    /** Spoken race engineer calls on or off (default: on). */
    var voiceEnabled: Boolean
        get() = prefs.getBoolean("coach_voice", true)
        set(value) {
            prefs.edit().putBoolean("coach_voice", value).apply()
        }

    fun bridge(): Bridge = Bridge(baseUrl, token)

    suspend fun testConnection(): String = withContext(Dispatchers.IO) {
        if (baseUrl.isBlank()) return@withContext "Keine Bridge-URL eingetragen"
        val bridge = bridge()
        val health = bridge.health() ?: return@withContext "Keine Verbindung zu $baseUrl"
        val status = bridge.status()
            ?: return@withContext "Bridge erreichbar, aber Token wird abgelehnt."
        val source = health.optString("source", "?")
        val track = status.optString("track", "")
        val connected = status.optBoolean("connected", false)
        buildString {
            append("Verbunden · Quelle: ").append(source)
            if (track.isNotBlank()) append(" · ").append(track)
            if (!connected) {
                append(" · keine Telemetrie")
                val error = status.optString("error", "")
                if (error.isNotBlank()) append(" (").append(error).append(")")
            }
        }
    }

    suspend fun health(): JSONObject? = getObject("/health")

    suspend fun getObject(
        path: String,
        query: Map<String, String> = emptyMap(),
    ): JSONObject? = withContext(Dispatchers.IO) {
        try {
            bridge().get(path, query)?.let { JSONObject(it) }
        } catch (_: Exception) {
            null
        }
    }

    suspend fun getArray(
        path: String,
        query: Map<String, String> = emptyMap(),
    ): JSONArray? = withContext(Dispatchers.IO) {
        try {
            bridge().get(path, query)?.let { JSONArray(it) }
        } catch (_: Exception) {
            null
        }
    }

    suspend fun postObject(
        path: String,
        query: Map<String, String> = emptyMap(),
    ): JSONObject? = withContext(Dispatchers.IO) {
        try {
            bridge().post(path, query)?.let { JSONObject(it) }
        } catch (_: Exception) {
            null
        }
    }

    /** POST that may wait on a native dialog at the PC (folder chooser). */
    suspend fun postLongObject(
        path: String,
        query: Map<String, String> = emptyMap(),
    ): JSONObject? = withContext(Dispatchers.IO) {
        try {
            bridge().postLong(path, query)?.let { JSONObject(it) }
        } catch (_: Exception) {
            null
        }
    }
}
