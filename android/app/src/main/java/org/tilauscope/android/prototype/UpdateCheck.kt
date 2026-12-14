// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

package org.tilauscope.android.prototype

import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** A newer test build on the fork's pre-release (android/UPDATE-SPEC.md): checked once per launch of the app,
 *  kept for the life of the process. The request carries nothing about the tablet. */
object UpdateCheck {
    const val INFO_URL = "https://github.com/neuralldev/tilauscope_fork/releases/download/android-test/TilauScope-Android.json"
    const val APK_URL = "https://github.com/neuralldev/tilauscope_fork/releases/download/android-test/TilauScope-Android.apk"
    private const val MAX_BYTES = 4096
    private const val TIMEOUT_MS = 10_000
    private val NAME = Regex("\\d+\\.\\d+\\.\\d+")

    private var started = false
    var enabled = true // false in the JVM tests: no network there
    @Volatile var update: JSONObject? = null // {"name", "code"} once a newer build is known
        private set

    /** The published build, when it is newer than [installed]; null for an older or the same build, or a malformed body. */
    fun newer(body: String, installed: Long): JSONObject? {
        if (body.length > MAX_BYTES) return null
        val info = try { JSONObject(body) } catch (error: JSONException) { return null }
        val code = info.opt("code") as? Int ?: return null
        val name = info.opt("name") as? String ?: return null
        if (code <= 0 || !NAME.matches(name) || code <= installed) return null
        return JSONObject().put("name", name).put("code", code)
    }

    /** Starts the check on its own thread, once per process; [found] runs on that thread when a newer build is there. */
    fun start(installed: Long, found: (JSONObject) -> Unit) {
        synchronized(this) { if (started || !enabled) return; started = true }
        Thread({
            // Anything thrown on this thread would close the app: no network, a refused redirect, a bad answer alike.
            try {
                val newer = newer(fetch(), installed) ?: return@Thread
                AppLog.i("UpdateCheck", "Update available ${newer.getString("name")}-${newer.getInt("code")}")
                update = newer
                found(newer)
            } catch (error: Exception) {
                AppLog.w("UpdateCheck", "No update information: ${error.message}")
            }
        }, "update-check").apply { isDaemon = true }.start()
    }

    private fun fetch(): String {
        val connection = URL(INFO_URL).openConnection() as HttpURLConnection
        try {
            connection.connectTimeout = TIMEOUT_MS
            connection.readTimeout = TIMEOUT_MS
            connection.instanceFollowRedirects = true // GitHub sends the file from its own host, over https
            if (connection.responseCode != HttpURLConnection.HTTP_OK || connection.url.protocol != "https")
                throw IOException("HTTP ${connection.responseCode} from ${connection.url.host}")
            val bytes = connection.inputStream.use { it.readAtMost(MAX_BYTES + 1) }
            return String(bytes, Charsets.UTF_8)
        } finally {
            connection.disconnect()
        }
    }

    /** Up to [limit] bytes: a body past the limit reads as too long, never as cut short. */
    private fun java.io.InputStream.readAtMost(limit: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(1024)
        while (out.size() < limit) {
            val n = read(buffer, 0, minOf(buffer.size, limit - out.size()))
            if (n < 0) break
            out.write(buffer, 0, n)
        }
        return out.toByteArray()
    }
}
