package com.lmulaptimer.neu.data

import android.content.Context
import android.media.AudioAttributes
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.Locale

/**
 * Speaks race engineer calls with the Android text-to-speech engine.
 * Uses the German voice and works offline when a German voice is installed.
 */
class CoachVoice(context: Context) {
    private var tts: TextToSpeech? = null
    private var utteranceId = 0

    var ready by mutableStateOf(false)
        private set

    var status by mutableStateOf("Stimme wird geladen…")
        private set

    init {
        val handler = Handler(Looper.getMainLooper())
        val engine = TextToSpeech(context.applicationContext) { code ->
            handler.post { onInit(code) }
        }
        tts = engine
    }

    private fun onInit(code: Int) {
        val engine = tts
        if (code != TextToSpeech.SUCCESS || engine == null) {
            status = "Keine Sprachausgabe auf diesem Gerät"
            return
        }
        engine.setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build()
        )
        val result = engine.setLanguage(Locale.GERMAN)
        when {
            result == TextToSpeech.LANG_MISSING_DATA ->
                status = "Deutsche Stimme fehlt – in den Android-Einstellungen nachladen"
            result == TextToSpeech.LANG_NOT_SUPPORTED ->
                status = "Deutsch wird von der Sprachausgabe nicht unterstützt"
            result < TextToSpeech.LANG_AVAILABLE ->
                status = "Sprachausgabe nicht verfügbar"
            else -> {
                ready = true
                status = "Stimme bereit (Deutsch)"
            }
        }
    }

    fun speak(text: String, interrupt: Boolean) {
        val engine = tts
        if (!ready || engine == null || text.isBlank()) return
        utteranceId += 1
        engine.speak(
            text,
            if (interrupt) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD,
            null,
            "coach-$utteranceId",
        )
    }

    fun stop() {
        if (ready) tts?.stop()
    }

    fun shutdown() {
        tts?.stop()
        tts?.shutdown()
        tts = null
        ready = false
    }
}
