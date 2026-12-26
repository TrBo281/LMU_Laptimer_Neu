package com.lmulaptimer.neu.data

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

/** Minimal bridge client: GET/POST with token, JSON helpers for the dashboard. */
class Bridge(private val baseUrl: String, private val token: String) {

    private val root: String = baseUrl.trim().trimEnd('/')

    private companion object {
        val sharedClient: OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(3, TimeUnit.SECONDS)
            .readTimeout(8, TimeUnit.SECONDS)
            .build()
        // For calls that wait on a native dialog at the PC (folder chooser).
        val dialogClient: OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(3, TimeUnit.SECONDS)
            .readTimeout(605, TimeUnit.SECONDS)
            .build()
        val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()
    }

    private fun encode(value: String): String = URLEncoder.encode(value, "UTF-8")

    private fun url(path: String, query: Map<String, String>): String {
        if (query.isEmpty()) return root + path
        val queryString = query.entries.joinToString("&") { "${encode(it.key)}=${encode(it.value)}" }
        return root + path + "?" + queryString
    }

    private fun send(
        path: String,
        query: Map<String, String> = emptyMap(),
        method: String = "GET",
        longWait: Boolean = false,
    ): String? {
        if (root.isBlank()) return null
        val builder = Request.Builder().url(url(path, query))
        if (token.isNotBlank()) builder.header("X-Bridge-Token", token)
        if (method == "POST") builder.post("".toRequestBody(JSON_MEDIA))
        val client = if (longWait) dialogClient else sharedClient
        return try {
            client.newCall(builder.build()).execute().use { response ->
                if (response.isSuccessful) response.body.string() else null
            }
        } catch (_: Exception) {
            null
        }
    }

    fun get(path: String, query: Map<String, String> = emptyMap()): String? = send(path, query)

    fun post(path: String, query: Map<String, String> = emptyMap()): String? = send(path, query, "POST")

    fun postLong(path: String, query: Map<String, String> = emptyMap()): String? =
        send(path, query, "POST", longWait = true)

    private inline fun <T> parse(raw: String?, block: (String) -> T): T? = try {
        if (raw == null) null else block(raw)
    } catch (_: Exception) {
        null
    }

    fun health(): JSONObject? = parse(get("/health")) { JSONObject(it) }

    fun status(): JSONObject? = parse(get("/api/status")) { JSONObject(it) }
}
