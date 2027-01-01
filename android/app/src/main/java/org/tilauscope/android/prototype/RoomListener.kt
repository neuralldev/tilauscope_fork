// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

package org.tilauscope.android.prototype

import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.bluetooth.le.BluetoothLeScanner
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject

/**
 * A Govee room probe: it broadcasts its readings and is never connected to. The scan is held to its
 * address, without which Android stops it while the screen is off. The broadcast is handed over as it
 * came, at most once a second: the core reads it (tilauscope_mobile/govee.py). Main thread only.
 */
@SuppressLint("MissingPermission") // the caller has checked the scan permissions
class RoomListener(context: Context, private val onAdvert: (String) -> Unit) {
    private val adapter = context.getSystemService(BluetoothManager::class.java)?.adapter
    private val main = Handler(Looper.getMainLooper())
    private var scanner: BluetoothLeScanner? = null // set while scanning
    private var address: String? = null
    private var name = ""
    private var startedAt = 0L
    private var heardAt = 0L
    private var handedAt = 0L

    private val callback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val fields = BleScanner.manufacturerFields(result.scanRecord)
            if (result.device.address != address || fields.isEmpty()) return
            val now = SystemClock.elapsedRealtime()
            heardAt = now
            if (handedAt != 0L && now - handedAt < HAND_OVER_MS) return
            handedAt = now
            AppLog.state("Room probe", "heard")
            onAdvert(JSONObject().put("name", name).put("mfr", JSONArray(fields)).toString())
        }

        override fun onScanFailed(errorCode: Int) {
            AppLog.w("TilauScopeRoom", "Scan refused ($errorCode)")
        }
    }

    // Android slows then stops a scan that lasts, and Bluetooth may have been off: a silent or an old scan starts again.
    private val watch = object : Runnable {
        override fun run() {
            val now = SystemClock.elapsedRealtime()
            val silent = now - maxOf(startedAt, heardAt) >= SILENT_MS
            if (silent) AppLog.state("Room probe", "silent")
            if (silent || now - startedAt >= RENEW_MS) scan()
            main.postDelayed(this, WATCH_MS)
        }
    }

    fun listen(address: String, name: String) {
        if (address == this.address) return
        stop()
        this.address = address
        this.name = name
        heardAt = 0L
        handedAt = 0L
        scan()
        main.postDelayed(watch, WATCH_MS)
    }

    fun stop() {
        main.removeCallbacks(watch)
        address = null
        end()
    }

    private fun scan() {
        end()
        startedAt = SystemClock.elapsedRealtime()
        val target = address ?: return
        scanner = adapter?.takeIf { it.isEnabled }?.bluetoothLeScanner ?: return // off: tried again by the watch
        runCatching {
            scanner?.startScan(listOf(ScanFilter.Builder().setDeviceAddress(target).build()),
                ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_BALANCED).build(), callback)
        }.onFailure { AppLog.w("TilauScopeRoom", "Scan not started: ${it.message}") }
    }

    private fun end() {
        scanner?.let { runCatching { it.stopScan(callback) } } // Bluetooth may be off by now
        scanner = null
    }

    private companion object {
        const val HAND_OVER_MS = 1000L
        const val WATCH_MS = 5000L
        const val SILENT_MS = 30_000L // over Android's limit of five scan starts in 30 s
        const val RENEW_MS = 300_000L
    }
}
