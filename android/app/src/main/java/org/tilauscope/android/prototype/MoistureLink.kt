// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

package org.tilauscope.android.prototype

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothGattService
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.util.Log
import org.json.JSONObject
import java.util.UUID

/**
 * DiFluid CoffMeter M1 moisture & density meter, waiting for its protocol as the desktop driver
 * (moisturemeters/difluid_m1.py): DiFluid has not published it. Every documented DiFluid device has a
 * service of its own and talks on characteristic AA01 with "DF DF" frames, so the link adopts whichever
 * service holds AA01, logs every service it finds and every frame it cannot decode, and hands no reading
 * until [DiFluidFrames.reading] knows the result frame. Nothing is written to the meter; the measurement
 * is started on it. The link looks for the meter again whenever it drops. [onState] receives each change.
 */
@SuppressLint("MissingPermission") // the caller has checked BLUETOOTH_CONNECT
class MoistureLink(private val context: Context, private val onState: (JSONObject) -> Unit) {
    private val thread = HandlerThread("moisture-link").apply { start() }
    private val handler = Handler(thread.looper)
    private val adapter = context.getSystemService(BluetoothManager::class.java)?.adapter

    private var gatt: BluetoothGatt? = null
    private var address: String? = null
    private var wanted = false
    private val retry = RetryDelay()
    private var state = "idle"
    private val frames = DiFluidFrames()
    private var reading: DiFluidFrames.Reading? = null
    private var readingId = 0 // tells the page a new value from a repeated one

    private val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            handler.post {
                if (g !== gatt) return@post
                if (newState == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
                    g.discoverServices()
                } else if (newState == BluetoothProfile.STATE_DISCONNECTED || status != BluetoothGatt.GATT_SUCCESS) {
                    drop()
                }
            }
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            handler.post {
                if (g !== gatt) return@post
                // The meter's table, once per connection: what the decoder will be written from.
                g.services.forEach { s ->
                    Log.d(TAG, "service ${s.uuid}")
                    s.characteristics.forEach { c -> Log.d(TAG, "  characteristic ${c.uuid} properties=${c.properties}") }
                }
                val characteristic = DiFluidFrames.dialogService(g.services)?.getCharacteristic(DiFluidFrames.DIALOG_UUID)
                val cccd = characteristic?.getDescriptor(CCCD_UUID)
                if (cccd == null || !g.setCharacteristicNotification(characteristic, true)) {
                    Log.w(TAG, "no ${DiFluidFrames.DIALOG_UUID} characteristic: not a DiFluid clear-text channel")
                    drop()
                    return@post
                }
                val enable = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    g.writeOrRefuse(cccd, enable)
                } else {
                    @Suppress("DEPRECATION")
                    cccd.value = enable
                    @Suppress("DEPRECATION")
                    g.writeDescriptor(cccd)
                }
            }
        }

        override fun onDescriptorWrite(g: BluetoothGatt, descriptor: BluetoothGattDescriptor, status: Int) {
            handler.post {
                if (g !== gatt) return@post
                if (status != BluetoothGatt.GATT_SUCCESS) drop() else {
                    frames.reset()
                    set("connected")
                    retry.reset()
                }
            }
        }

        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic, value: ByteArray) {
            handler.post { if (g === gatt) parse(value) }
        }

        @Deprecated("Called before Android 13 only")
        override fun onCharacteristicChanged(g: BluetoothGatt, c: BluetoothGattCharacteristic) {
            @Suppress("DEPRECATION")
            val value = c.value ?: return
            handler.post { if (g === gatt) parse(value) }
        }
    }

    /** Any thread. Keeps looking for the meter until [disconnect]. */
    fun connect(address: String): Boolean = handler.post {
        if (wanted && address == this.address) { // asked again (a page, the icon): searched now, at the first pace
            retry.reset()
            if (gatt != null) publish() else { handler.removeCallbacksAndMessages(RECONNECT); open() }
            return@post
        }
        close()
        this.address = address
        wanted = true
        reading = null
        open()
    }

    fun disconnect(): Boolean = handler.post {
        wanted = false
        close()
        set("idle")
    }

    fun release(): Boolean = handler.post {
        wanted = false
        close()
        thread.quitSafely()
    }

    private fun open() {
        val device = address?.let { a -> adapter?.takeIf { it.isEnabled }?.getRemoteDevice(a) } ?: run {
            set("bluetooth_off")
            retryLater() // until Bluetooth is back
            return
        }
        set("connecting")
        gatt = device.connectGatt(context, false, callback, BluetoothDevice.TRANSPORT_LE)
        val attempt = gatt
        handler.postDelayed({ if (gatt === attempt && state == "connecting") drop() }, CONNECT_TIMEOUT_MS)
    }

    private fun parse(data: ByteArray) {
        Log.d(TAG, "${SystemClock.elapsedRealtime()} ${hex(data)}")
        val (complete, rejected) = frames.feed(data)
        rejected.forEach { Log.d(TAG, "rejected (checksum) ${hex(it)}") }
        for (frame in complete) {
            val value = DiFluidFrames.reading(frame)
            if (value == null) {
                // every undecoded frame in full: this log is the source of the decoder
                Log.d(TAG, "undecoded frame function=${frame.function} command=${frame.command} ${hex(frame.data)}")
                continue
            }
            reading = value
            readingId++
            publish()
        }
    }

    private fun close() {
        handler.removeCallbacksAndMessages(RECONNECT)
        gatt?.let {
            it.disconnect()
            it.close()
        }
        gatt = null
    }

    private fun drop() {
        close()
        set("lost") // the last reading stays: the page shows it greyed
        retryLater()
    }

    private fun retryLater() {
        if (wanted) handler.postAtTime({ if (wanted && gatt == null) open() }, RECONNECT,
            SystemClock.uptimeMillis() + retry.next())
    }

    private fun set(value: String) {
        state = value
        publish()
    }

    private fun publish() {
        val r = reading
        onState(JSONObject().put("state", state)
            .put("moisture", r?.moisture ?: JSONObject.NULL)
            .put("density", r?.density ?: JSONObject.NULL)
            .put("temp_c", r?.tempC ?: JSONObject.NULL)
            .put("reading_id", readingId))
    }

    private companion object {
        const val TAG = "MoistureMeter"
        val CCCD_UUID: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
        const val CONNECT_TIMEOUT_MS = 15_000L
        val RECONNECT = Any()
        fun hex(data: ByteArray) = data.joinToString(" ") { "%02x".format(it) }
    }
}

/**
 * The DiFluid frame, as the desktop's OmniProtocol reads it: DF DF | function | command | length | data |
 * checksum (the low byte of the sum of everything before it). A frame may span several notifications:
 * [feed] keeps the unfinished tail.
 */
class DiFluidFrames {
    class Frame(val function: Int, val command: Int, val data: ByteArray)
    data class Reading(val moisture: Double?, val density: Double?, val tempC: Double?)

    private var buf = ByteArray(0)

    fun reset() { buf = ByteArray(0) }

    /** The complete frames in [chunk] and what came before, and the byte runs refused on their checksum. */
    fun feed(chunk: ByteArray): Pair<List<Frame>, List<ByteArray>> {
        val b = buf + chunk
        val frames = mutableListOf<Frame>()
        val rejected = mutableListOf<ByteArray>()
        var i = preamble(b, 0)
        while (i >= 0) {
            if (i + 5 > b.size) break // header incomplete
            val end = i + OVERHEAD + (b[i + 4].toInt() and 0xFF)
            if (end > b.size) break // frame incomplete, wait for the rest
            val frame = b.copyOfRange(i, end)
            val sum = frame.copyOfRange(0, frame.size - 1).sumOf { it.toInt() and 0xFF } and 0xFF
            if (sum == (frame.last().toInt() and 0xFF)) {
                frames.add(Frame(frame[2].toInt() and 0xFF, frame[3].toInt() and 0xFF, frame.copyOfRange(5, frame.size - 1)))
                i = preamble(b, end)
            } else {
                rejected.add(frame) // not a frame start, or corrupted: resync on the next preamble
                i = preamble(b, i + 2)
            }
        }
        buf = when {
            i >= 0 -> b.copyOfRange(i, b.size)
            b.isNotEmpty() && b.last() == HEADER -> byteArrayOf(HEADER) // a lone 0xDF may be half a preamble
            else -> ByteArray(0)
        }
        return frames to rejected
    }

    private fun preamble(b: ByteArray, from: Int): Int {
        for (k in from until b.size - 1) if (b[k] == HEADER && b[k + 1] == HEADER) return k
        return -1
    }

    companion object {
        private const val HEADER = 0xDF.toByte()
        private const val OVERHEAD = 6 // preamble(2) + function + command + length + checksum
        val DIALOG_UUID: UUID = UUID.fromString("0000aa01-0000-1000-8000-00805f9b34fb")

        /** The service that holds the AA01 characteristic, or null. */
        fun dialogService(services: List<BluetoothGattService>): BluetoothGattService? =
            services.firstOrNull { s -> s.characteristics.any { it.uuid == DIALOG_UUID } }

        /** The M1's measurement from a frame. No result frame is known yet (spec L5): never a guess. */
        @Suppress("UNUSED_PARAMETER")
        fun reading(frame: Frame): Reading? = null
    }
}
