// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

package org.tilauscope.android.prototype

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import java.io.File
import java.io.FileNotFoundException

/**
 * Hands roasts to the app the operator shares them with, read only, for that share
 * alone (granted per intent). Only files of the tablet's roasts folder, of the
 * computer's (path "computer/<name>"), the BeanCave files (path "cave/<name>"), the diagnostic log (path "log/<name>"),
 * a roaster check's report (path "check/<name>"), or an
 * alarm list as shared, in the unit shown (path "alarms/<name>"), the coffee package prepared to send (path "coffee/<name>", in the cache),
 * or the roast card drawn to share (path "card/<name>", in the cache, a PNG).
 */
class RoastFiles : ContentProvider() {
    override fun onCreate() = true

    private fun file(uri: Uri): File {
        sharedFile(uri)?.let { return it }
        val sub = if (uri.pathSegments.size == 2) uri.pathSegments[0] else ""
        val folder = (if (sub == "coffee") File(context!!.cacheDir, COFFEE_FOLDER) else File(context!!.filesDir, when (sub) {
            "computer" -> COMPUTER_FOLDER
            "shared" -> SHARED_FOLDER
            "cave" -> SessionService.CAVE_FOLDER
            "alarms" -> ALARMS_FOLDER
            "log" -> LOG_FOLDER
            "check" -> CHECK_FOLDER
            else -> FOLDER
        })).canonicalFile
        val target = File(folder, uri.lastPathSegment ?: "").canonicalFile
        if (target.parentFile != folder || !target.isFile) throw FileNotFoundException(uri.toString())
        return target
    }

    /** A coffee package or a roast card: "coffee|card/<its folder>/<name>", one folder per file under the cache's share folder. */
    private fun sharedFile(uri: Uri): File? {
        val path = uri.pathSegments
        if (path.size != 3 || path[0] !in SHARED) return null
        val root = File(context!!.cacheDir, SHARED.getValue(path[0])).canonicalFile
        val folder = File(root, path[1]).canonicalFile
        val target = File(folder, path[2]).canonicalFile
        if (folder.parentFile != root || target.parentFile != folder || !target.isFile) throw FileNotFoundException(uri.toString())
        return target
    }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor =
        ParcelFileDescriptor.open(file(uri), ParcelFileDescriptor.MODE_READ_ONLY)

    override fun query(uri: Uri, projection: Array<out String>?, selection: String?,
                       selectionArgs: Array<out String>?, sortOrder: String?): Cursor {
        val target = file(uri)
        return MatrixCursor(arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)).apply {
            addRow(arrayOf(target.name, target.length()))
        }
    }

    override fun getType(uri: Uri) = when (uri.pathSegments.firstOrNull()) {
        "log", "check" -> "text/plain"
        "card" -> "image/png"
        else -> MIME
    }

    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?) = 0
    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?) = 0

    companion object {
        const val FOLDER = "roasts"
        const val COMPUTER_FOLDER = "roasts-computer" // imported from the computer, never sent back as tablet roasts
        const val SHARED_FOLDER = "roasts-shared" // roasts another roaster shared, opened from a .tilaucoffee: not the tablet's own (path "shared/<name>")
        const val MIME = "application/octet-stream" // an .alog has no registered type
        const val ALARMS_FOLDER = "alarms-shared" // an alarm list's copy in the unit shown, for the share sheet
        const val LOG_FOLDER = "log-shared" // the diagnostic log as one file, for the share sheet
        const val CHECK_FOLDER = "roaster_checks" // the reports, as the session writes them (roaster_check.FOLDER)
        const val COFFEE_FOLDER = "coffee-share" // in the cache: the .tilaucoffee prepared for the share sheet
        const val CARD_FOLDER = "card-share" // in the cache: the roast card drawn for the share sheet
        private val SHARED = mapOf("coffee" to COFFEE_FOLDER, "card" to CARD_FOLDER)
        fun uri(packageName: String, file: File, sub: String = ""): Uri =
            Uri.parse("content://$packageName.roasts/${if (sub.isEmpty()) "" else "$sub/"}${Uri.encode(file.name)}")
        fun caveUri(packageName: String, file: File): Uri = Uri.parse("content://$packageName.roasts/cave/${Uri.encode(file.name)}")
        fun checkUri(packageName: String, file: File): Uri = Uri.parse("content://$packageName.roasts/check/${Uri.encode(file.name)}")
        fun alarmsUri(packageName: String, file: File): Uri = Uri.parse("content://$packageName.roasts/alarms/${Uri.encode(file.name)}")
        fun coffeeUri(packageName: String, file: File): Uri =
            Uri.parse("content://$packageName.roasts/coffee/${Uri.encode(file.parentFile?.name ?: "")}/${Uri.encode(file.name)}")
        fun cardUri(packageName: String, file: File): Uri =
            Uri.parse("content://$packageName.roasts/card/${Uri.encode(file.parentFile?.name ?: "")}/${Uri.encode(file.name)}")
        const val SHARE_KEPT_MS = 3_600_000L // a package sent stays an hour: the app it went to may read it later (Tilau, 2026-11-21)

        /** A folder of its own for a new package (or card); those sent over an hour ago go (as the session's pack()). */
        fun shareFolder(cacheDir: File, now: Long = System.currentTimeMillis(), folder: String = COFFEE_FOLDER): File {
            val root = File(cacheDir, folder).apply { mkdirs() }
            root.listFiles()?.filter { now - it.lastModified() > SHARE_KEPT_MS }?.forEach { it.deleteRecursively() }
            return File(root, System.nanoTime().toString()).apply { mkdirs() }
        }
        fun logUri(packageName: String, file: File): Uri = Uri.parse("content://$packageName.roasts/log/${Uri.encode(file.name)}")
    }
}
