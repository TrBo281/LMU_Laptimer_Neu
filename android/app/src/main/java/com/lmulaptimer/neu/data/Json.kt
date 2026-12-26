package com.lmulaptimer.neu.data

import org.json.JSONArray
import org.json.JSONObject

/** Small null-safe readers for the bridge JSON. Missing values return null or a fallback. */

fun JSONObject.str(key: String, fallback: String = ""): String =
    if (!has(key) || isNull(key)) fallback else optString(key, fallback)

fun JSONObject.strOrNull(key: String): String? =
    if (!has(key) || isNull(key)) null else optString(key).takeIf { it.isNotBlank() }

fun JSONObject.num(key: String): Double? =
    if (!has(key) || isNull(key)) null else optDouble(key).takeIf { !it.isNaN() && !it.isInfinite() }

fun JSONObject.intOrNull(key: String): Int? =
    if (!has(key) || isNull(key)) null else optInt(key)

fun JSONObject.int(key: String, fallback: Int = 0): Int =
    if (!has(key) || isNull(key)) fallback else optInt(key, fallback)

fun JSONObject.longOrNull(key: String): Long? =
    if (!has(key) || isNull(key)) null else optLong(key)

fun JSONObject.bool(key: String): Boolean = has(key) && !isNull(key) && optBoolean(key, false)

fun JSONObject.obj(key: String): JSONObject? =
    if (!has(key) || isNull(key)) null else optJSONObject(key)

fun JSONObject.arr(key: String): JSONArray? =
    if (!has(key) || isNull(key)) null else optJSONArray(key)

fun JSONArray.objects(): List<JSONObject> =
    (0 until length()).mapNotNull { optJSONObject(it) }

fun JSONArray.doubles(): List<Double> =
    (0 until length()).mapNotNull { if (isNull(it)) null else optDouble(it).takeIf { v -> !v.isNaN() } }

fun JSONArray.doubleOrNull(index: Int): Double? =
    if (index < 0 || index >= length() || isNull(index)) null else optDouble(index).takeIf { !it.isNaN() }
