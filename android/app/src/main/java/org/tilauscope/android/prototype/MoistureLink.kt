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
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.util.Log
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.spec.IvParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * DiFluid CoffMeter M1 moisture & density meter, the port of the desktop driver
 * (moisturemeters/difluid_m1.py). DiFluid publishes no SDK and the M1 encrypts its link, so the
 * owner of an M1 pastes the AES key (read from the DiFluid app) in the tablet's settings; the key
 * reaches this link on connect and never leaves the device. This class ships only the protocol in
 * clear and uses the key to encrypt the one wake command and to decrypt the result.
 *
 * On FF01 (service 00E0): frame = ``DA DA | escaped payload | T0 T1 | 0A 0A`` (FA escapes FA/DA/0A).
 * The payload is AES-128-CBC of ``01 | group | cmd | 00 | len(u16) | data | CRC16/MODBUS(u16)`` padded
 * to 16. Waking the link with one INFO command makes the meter push its result (group 03 cmd 0A:
 * ts, 0, moisture f32, density f32, temperature f32) when its own button is pressed. We never send
 * START — the measurement is started on the meter, as on the Omni.
 */
@SuppressLint("MissingPermission") // the caller has checked BLUETOOTH_CONNECT
class MoistureLink(private val context: Context, private val onState: (JSONObject) -> Unit) {
    private val thread = HandlerThread("moisture-link").apply { start() }
    private val handler = Handler(thread.looper)
    private val adapter = context.getSystemService(BluetoothManager::class.java)?.adapter

    private var gatt: BluetoothGatt? = null
    private var address: String? = null
    private var codec: M1Codec? = null          // holds the key; null until connect provides it
    private var wanted = false
    private val retry = RetryDelay()
    private var state = "idle"
    private var reading: M1Codec.Reading? = null
    private var readingId = 0 // tells the page a new value from a repeated one

    private val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
            handler.post {
                if (g !== gatt) return@post
                if (newState == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
                    // the wake frame is longer than the default 20 bytes, and the meter refuses a split one
                    if (!g.requestMtu(MTU_REQUEST)) g.discoverServices()
                } else if (newState == BluetoothProfile.STATE_DISCONNECTED || status != BluetoothGatt.GATT_SUCCESS) {
                    drop()
                }
            }
        }

        override fun onMtuChanged(g: BluetoothGatt, value: Int, status: Int) {
            handler.post { if (g === gatt) g.discoverServices() }
        }

        override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
            handler.post {
                if (g !== gatt) return@post
                val characteristic = g.getService(SERVICE_UUID)?.getCharacteristic(DATA_UUID)
                val cccd = characteristic?.getDescriptor(CCCD_UUID)
                if (cccd == null || !g.setCharacteristicNotification(characteristic, true)) {
                    Log.w(TAG, "no $DATA_UUID characteristic: not an M1")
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
                if (status != BluetoothGatt.GATT_SUCCESS) {
                    drop()
                    return@post
                }
                codec?.reset()
                set("connected")
                retry.reset()
                wake(g)   // one INFO command: the meter then pushes a result when its button is pressed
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

    /** Any thread. Keeps looking for the meter with [key] (16 bytes) until [disconnect]. */
    fun connect(address: String, key: ByteArray): Boolean = handler.post {
        if (wanted && address == this.address && codec?.sameKey(key) == true) { // asked again (a page): searched now
            retry.reset()
            if (gatt != null) publish() else { handler.removeCallbacksAndMessages(RECONNECT); open() }
            return@post
        }
        close()
        this.address = address
        this.codec = if (key.size == 16) M1Codec(key) else null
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
        if (codec == null) {   // no usable key: nothing to decrypt, do not hold a connection
            set("lost")
            return
        }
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

    private fun wake(g: BluetoothGatt) {
        val payload = codec?.infoCommand() ?: return
        val c = g.getService(SERVICE_UUID)?.getCharacteristic(DATA_UUID) ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            g.writeOrRefuse(c, payload, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT)
        } else {
            @Suppress("DEPRECATION")
            c.writeType = BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
            @Suppress("DEPRECATION")
            c.value = payload
            @Suppress("DEPRECATION")
            g.writeCharacteristic(c)
        }
    }

    private fun parse(data: ByteArray) {
        Log.d(TAG, "${SystemClock.elapsedRealtime()} ${hex(data)}")
        val value = codec?.feed(data) ?: return
        for (r in value) {
            reading = r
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
        if (wanted && codec != null) handler.postAtTime({ if (wanted && gatt == null) open() }, RECONNECT,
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
        val SERVICE_UUID: UUID = UUID.fromString("000000e0-0000-1000-8000-00805f9b34fb")
        val DATA_UUID: UUID = UUID.fromString("0000ff01-0000-1000-8000-00805f9b34fb")
        val CCCD_UUID: UUID = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
        const val MTU_REQUEST = 185
        const val CONNECT_TIMEOUT_MS = 15_000L
        val RECONNECT = Any()
        fun hex(data: ByteArray) = data.joinToString(" ") { "%02x".format(it) }
    }
}

/**
 * The M1 codec: builds the one command we send and reads the result, with a 16-byte key.
 * Frame on the wire: ``DA DA | escaped(ciphertext | trailer2) | 0A 0A``; the command in clear is
 * ``01 | group | cmd | 00 | len(u16 LE) | data | CRC16/MODBUS(u16 LE)`` padded to 16 and AES-128-CBC
 * encrypted. No secret lives here: the key is the user's and is passed in.
 */
class M1Codec(private val key: ByteArray) {
    class Reading(val moisture: Double, val density: Double, val tempC: Double)

    private var buf = ByteArray(0)

    fun sameKey(other: ByteArray) = key.contentEquals(other)

    fun reset() { buf = ByteArray(0) }

    /** The INFO command (group 5 cmd 2): wakes the link so the meter pushes its results. */
    fun infoCommand(): ByteArray {
        val body = byteArrayOf(1, 5, 2, 0, 0, 0)
        val withCrc = body + le16(crc16Modbus(body))
        val padded = withCrc + ByteArray((16 - withCrc.size % 16) % 16)
        return PREAMBLE + escape(cipher(Cipher.ENCRYPT_MODE, padded)) + INFO_TRAILER + TERMINATOR
    }

    /** The readings in [chunk] and what came before (a result frame may span notifications). */
    fun feed(chunk: ByteArray): List<Reading> {
        var b = buf + chunk
        val out = mutableListOf<Reading>()
        while (true) {
            val start = indexOf(b, PREAMBLE, 0)
            if (start < 0) { // a lone DA may be half a preamble
                b = if (b.isNotEmpty() && b.last() == PREAMBLE[0]) byteArrayOf(PREAMBLE[0]) else ByteArray(0)
                break
            }
            val end = indexOf(b, TERMINATOR, start + 2)
            if (end < 0) { b = b.copyOfRange(start, b.size); break }  // incomplete, wait for the rest
            var last = start // of the frames begun before this end: one cut short leaves its start behind
            while (true) { val next = indexOf(b, PREAMBLE, last + 1); if (next < 0 || next >= end) break; last = next }
            (decode(b.copyOfRange(start + 2, end)) ?: if (last > start + 1) decode(b.copyOfRange(last + 2, end)) else null)
                ?.let { out.add(it) }
            b = b.copyOfRange(end + 2, b.size)
        }
        buf = b
        return out
    }

    private fun decode(escapedWithTrailer: ByteArray): Reading? {
        val body = unescape(escapedWithTrailer)
        // Whole blocks, then the 2-byte trailer. The trailer is not escaped: an FA in it is taken for an
        // escape, a last 0A for the terminator, and either leaves one byte of it.
        val size = (body.size - 1) / 16 * 16
        if (size < 16 || body.size - size > 2) return null
        val ciphertext = body.copyOfRange(0, size)
        val plain = cipher(Cipher.DECRYPT_MODE, ciphertext)
        if (plain.size < 28) return null
        if ((plain[1].toInt() and 0xFF) != 3 || (plain[2].toInt() and 0xFF) != 0x0a) return null
        val length = (plain[4].toInt() and 0xFF) or ((plain[5].toInt() and 0xFF) shl 8)
        if (6 + length > plain.size || length < 22) return null
        val bb = ByteBuffer.wrap(plain).order(ByteOrder.LITTLE_ENDIAN)
        val values = listOf(14, 18, 22).map { bb.getFloat(it).toDouble() }
        if (!values.all { it.isFinite() }) return null // JSON holds no NaN: publishing one would end the app
        return Reading(values[0], values[1], values[2])
    }

    private fun cipher(mode: Int, data: ByteArray): ByteArray =
        Cipher.getInstance("AES/CBC/NoPadding").apply {
            init(mode, SecretKeySpec(key, "AES"), IvParameterSpec(IV))
        }.doFinal(data)

    companion object {
        val IV: ByteArray = hexBytes("534d08da42cc63ee2687c9f8a7e7819b")   // fixed init vector, not secret
        private val PREAMBLE = byteArrayOf(0xDA.toByte(), 0xDA.toByte())
        private val TERMINATOR = byteArrayOf(0x0A, 0x0A)
        private val INFO_TRAILER = byteArrayOf(0x8D.toByte(), 0x90.toByte())  // the trailer the M1 accepts for INFO
        private const val ESC = 0xFA

        fun crc16Modbus(data: ByteArray): Int {
            var crc = 0xFFFF
            for (byte in data) {
                crc = crc xor (byte.toInt() and 0xFF)
                repeat(8) { crc = if (crc and 1 != 0) (crc ushr 1) xor 0xA001 else crc ushr 1 }
            }
            return crc
        }

        private fun le16(value: Int) = byteArrayOf((value and 0xFF).toByte(), ((value ushr 8) and 0xFF).toByte())

        fun escape(payload: ByteArray): ByteArray {
            val out = ArrayList<Byte>(payload.size)
            for (b in payload) {
                val v = b.toInt() and 0xFF
                if (v == ESC || v == 0xDA || v == 0x0A) out.add(ESC.toByte())
                out.add(b)
            }
            return out.toByteArray()
        }

        fun unescape(payload: ByteArray): ByteArray {
            val out = ArrayList<Byte>(payload.size)
            var i = 0
            while (i < payload.size) {
                if ((payload[i].toInt() and 0xFF) == ESC && i + 1 < payload.size) { out.add(payload[i + 1]); i += 2 }
                else { out.add(payload[i]); i++ }
            }
            return out.toByteArray()
        }

        private fun indexOf(b: ByteArray, needle: ByteArray, from: Int): Int {
            var i = from
            while (i <= b.size - needle.size) {
                if (b[i] == needle[0] && b[i + 1] == needle[1]) return i
                i++
            }
            return -1
        }

        private fun hexBytes(s: String) = ByteArray(s.length / 2) { s.substring(it * 2, it * 2 + 2).toInt(16).toByte() }
    }
}
