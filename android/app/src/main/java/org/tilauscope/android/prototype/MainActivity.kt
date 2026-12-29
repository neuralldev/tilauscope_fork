// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Tilau
// This file is part of TilauScope.

package org.tilauscope.android.prototype

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.net.Uri
import android.os.IBinder
import android.provider.DocumentsContract
import android.provider.Settings
import android.view.WindowManager
import android.util.Base64
import android.webkit.ConsoleMessage
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.Toast
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException

/** Hosts the local roast screen (assets/roast.html); the session lives in SessionService. */
class MainActivity : Activity() {
    private var session: SessionService? = null
    private var pageLoaded = false
    private var rendererGone = false // the WebView is dead: it is never saved, the activity is recreated
    private var recording = false // as the session last said; no page change meanwhile
    private var checking = false // a roaster check holds the link
    private val pendingConnects = mutableListOf<() -> Unit>() // every link waiting for the connect permission
    private val asks = ArrayDeque<Pair<Array<String>, Int>>() // permission requests waiting their turn
    private var asking = false
    private var connectRefused = false // the page is told when Android's settings allow it
    private var quietSave = false // the roast saved as it is by a held New roast: no share sheet over the next preheat
    private var pickedCave: Pair<String, String>? = null // staged BeanCave files and the picked folder's name, until imported
    private var previewPending = false // the picker returned before the service was bound again
    private var pendingImport: String? = null // a roast folder's preview asked before the service was bound again
    private var pendingAlarms: Pair<String, String>? = null // an alarm list picked before the service was bound again: its copy and name
    private var stagedImport: String? = null // the staged roast files of the folder shown in the preview
    private var staged: File? = null // the coffee file on the preview sheet (opened from another app, or downloaded), until imported or dismissed
    private var importing: File? = null // the coffee file an import is reading: no new copy deletes it meanwhile
    private var coffeeWaiting = false // a coffee was opened while a roast is on: its sheet waits for the roast's end
    private var coffeeHeldTold = false
    @Volatile private var pageWords: String? = null // the pages' words, worked out once, again after Settings are saved
    private lateinit var web: WebView

    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder) {
            session = (binder as SessionService.LocalBinder).service.also {
                it.listener = ::deliver
                it.linkListener = ::deliverLink
                it.extractorListener = ::deliverExtractor
                it.ambientListener = ::deliverAmbient
                it.mqttListener = ::deliverMqtt
                it.scaleListener = ::deliverScale
                it.colourListener = ::deliverColour
                it.waterListener = ::deliverWater
                it.moistureListener = ::deliverMoisture
                it.printerListener = ::deliverPrinter
                // Back from Android's settings with Bluetooth allowed: the page connects again.
                if (connectRefused && (Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
                        checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED)) {
                    connectRefused = false
                    if (pageLoaded) web.evaluateJavascript("window.onBluetoothAllowed && onBluetoothAllowed()", null)
                }
                // Test hook: adb shell am start ... --ez simulate_readonly true
                if (intent.hasExtra(EXTRA_READONLY)) {
                    it.execute("set_readonly", intent.getBooleanExtra(EXTRA_READONLY, false))
                    intent.removeExtra(EXTRA_READONLY)
                }
                if (pageLoaded) it.resync()
                if (previewPending) {
                    previewPending = false
                    pickedCave?.let { (stage, name) -> it.execute("cave_preview", stage, name) }
                }
                pendingImport?.let { request -> pendingImport = null; it.execute("roasts_preview", request) }
                pendingAlarms?.let { (path, name) -> pendingAlarms = null; it.execute("import_alarms", path, name) }
                openCoffee(it) // `session` is assigned once this block ends
            }
        }

        override fun onServiceDisconnected(name: ComponentName) {
            session = null
        }
    }

    /** Called by the page on a WebView thread; commands run on the main thread. */
    private inner class Bridge {
        @JavascriptInterface
        fun call(method: String, argument: String) {
            runOnUiThread { command(method, argument) }
        }

        /** {"bytes", "since"} of the diagnostic log, for Settings › General. */
        @JavascriptInterface
        fun logInfo(): String = AppLog.info()

        /** The pages' words in the tablet's language, {"lang", "T"} (mobile/I18N-SPEC.md §3.4); "" leaves them English. */
        @JavascriptInterface
        fun i18n(): String = pageWords ?: readPageWords().also { pageWords = it }

        /** True once per launch of the app, on its first page: the launch jingle (common.js). */
        @JavascriptInterface
        fun firstPage(): Boolean = synchronized(MainActivity) { !jingled.also { jingled = true } }

        /** {"platform", "version", "build"} for Settings › General › About (about.js). */
        @JavascriptInterface
        fun about(): String = packageManager.getPackageInfo(packageName, 0).let {
            JSONObject().put("platform", "android").put("version", it.versionName ?: "").put("build", AppLog.build(it).toString()).toString()
        }

        /** {"name", "code"} of a newer test build on the download page, or "" (UPDATE-SPEC §4). */
        @JavascriptInterface
        fun update(): String = UpdateCheck.update?.toString() ?: ""

        /** ISO code of the system currency, the desktop's default price currency. */
        @JavascriptInterface
        fun currency(): String = try {
            java.util.Currency.getInstance(java.util.Locale.getDefault()).currencyCode
        } catch (error: IllegalArgumentException) {
            "EUR" // a locale without a country, as the desktop's fallback
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        AppLog.start(this)
        val background = Color.rgb(30, 30, 46)
        web = WebView(this).apply {
            setBackgroundColor(background)
            settings.javaScriptEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false // an alarm's bell rings on a sample, not on a touch
            addJavascriptInterface(Bridge(), "TilauBridge")
            webChromeClient = object : WebChromeClient() {
                override fun onConsoleMessage(message: ConsoleMessage): Boolean {
                    AppLog.w("TilauScopeWeb", "${message.message()} (line ${message.lineNumber()})")
                    return true
                }
            }
            webViewClient = object : WebViewClient() {
                // A page change lets every device go: never while recording.
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = recording

                override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) {
                    pageLoaded = false
                    session?.stopScan() // scanning and the link check belong to the page that asked for them
                    // A page reloaded during a roast (renderer gone, activity recreated) keeps every device:
                    // the drop door and the crack counter are read through them. The session knows, not `recording`,
                    // which restarts false with the activity.
                    if (session?.running == true) return
                    session?.disconnectLink()
                    session?.disconnectExtractor()
                    session?.disconnectAmbient()
                    session?.disconnectScale()
                    session?.disconnectColour()
                    session?.disconnectWater()
                    session?.disconnectMoisture()
                    session?.disconnectPrinter()
                }

                override fun onPageFinished(view: WebView, url: String) {
                    pageLoaded = true
                    session?.resync()
                }

                // The page's renderer died (out of memory, killed): the app and the session live on, the page comes back.
                override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                    AppLog.e("TilauScopeWeb", "Page renderer gone (crash: ${detail.didCrash()}), reopening the page")
                    rendererGone = true
                    recreate()
                    return true
                }
            }
            // Back after Android closed the app in the background: the page it was on. Before the
            // first setup, the app opens on the setup assistant.
            if (savedInstanceState?.let { restoreState(it) } == null) {
                val configured = File(filesDir, SessionService.CONFIG_FILE).exists()
                loadUrl("file:///android_asset/" + if (configured) "roast.html" else "setup.html")
            }
        }
        val root = FrameLayout(this).apply {
            setBackgroundColor(background)
            addView(web)
            // The system bars, and on a phone the camera cutout beside the page in landscape (PHONE-SPEC 4.1).
            setOnApplyWindowInsetsListener { view, insets ->
                val cutout = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) insets.displayCutout else null
                view.setPadding(maxOf(insets.systemWindowInsetLeft, cutout?.safeInsetLeft ?: 0),
                    maxOf(insets.systemWindowInsetTop, cutout?.safeInsetTop ?: 0),
                    maxOf(insets.systemWindowInsetRight, cutout?.safeInsetRight ?: 0),
                    maxOf(insets.systemWindowInsetBottom, cutout?.safeInsetBottom ?: 0))
                insets
            }
        }
        setContentView(root)
        // A newer test build on the download page: the page that is open hears of it (UPDATE-SPEC §3, §4).
        UpdateCheck.start(AppLog.build(packageManager.getPackageInfo(packageName, 0))) { found ->
            runOnUiThread { if (pageLoaded && !isDestroyed) web.evaluateJavascript("window.onUpdate && onUpdate($found)", null) }
        }
        if (savedInstanceState == null) acceptCoffee(intent) // opened from another app; a recreated screen has its page already
    }

    /** The app was already running when another app opened a coffee file (the activity is singleTask). */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        acceptCoffee(intent)
    }

    /** A .tilaucoffee offered by an intent is copied into the cache, then shown on the preview sheet. */
    private fun acceptCoffee(offer: Intent) {
        val uri = CoffeeFiles.uriOf(offer) ?: return
        offer.action = null // handled once, not again when the screen is recreated
        offer.data = null
        offer.removeExtra(Intent.EXTRA_STREAM)
        Thread {
            val file = CoffeeFiles.copy(this, uri, keep = importing)
            runOnUiThread {
                if (file == null) {
                    Toast.makeText(this, R.string.coffee_unreadable, Toast.LENGTH_LONG).show()
                } else {
                    staged = file
                    coffeeWaiting = true
                    openCoffee()
                }
            }
        }.start()
    }

    /** Shows the staged coffee on BeanCave's preview sheet. Never over a roast: it waits for the roast's end. */
    private fun openCoffee(bound: SessionService? = session) {
        if (!coffeeWaiting) return
        val service = bound ?: return // asked again once the service is bound
        if (service.running) {
            if (!coffeeHeldTold) {
                coffeeHeldTold = true
                Toast.makeText(this, R.string.coffee_held, Toast.LENGTH_LONG).show()
            }
            return
        }
        coffeeWaiting = false
        coffeeHeldTold = false
        if (pageLoaded && web.url?.contains("beancave.html") == true) web.evaluateJavascript("window.coffeeStaged && coffeeStaged()", null)
        else web.loadUrl("file:///android_asset/beancave.html#coffee")
    }

    private fun dropStaged() {
        staged = null
        File(cacheDir, CoffeeFiles.FOLDER).deleteRecursively()
        File(cacheDir, LIBRARY_FOLDER).deleteRecursively()
    }

    /** The staged file itself, to the computer: the share sheet, from a copy under the provider's folder. */
    private fun sendStagedCoffee() {
        val file = staged ?: return
        Thread {
            val copy = File(RoastFiles.shareFolder(cacheDir), "coffee${CoffeeFiles.EXTENSION}")
            if (runCatching { file.copyTo(copy, overwrite = true) }.isSuccess) runOnUiThread { shareCoffee(copy) }
        }.start()
    }

    private fun shareCoffee(file: File) {
        startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType(RoastFiles.MIME)
            .putExtra(Intent.EXTRA_STREAM, RoastFiles.coffeeUri(packageName, file))
            .putExtra(Intent.EXTRA_TITLE, file.name).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), file.name))
    }

    /** The roast card the page drew ({file, png}: base64), written off the UI thread, then the share sheet; the page is told. */
    private fun shareCard(argument: String) {
        val request = runCatching { JSONObject(argument) }.getOrNull()
        val name = request?.optString("file")?.let { File(it).name }?.takeIf { it.endsWith(".png") }
        if (request == null || name == null) { cardShared(false); return }
        Thread {
            val file = runCatching {
                File(RoastFiles.shareFolder(cacheDir, folder = RoastFiles.CARD_FOLDER), name)
                    .apply { writeBytes(Base64.decode(request.optString("png"), Base64.DEFAULT)) }
            }.getOrNull()
            runOnUiThread {
                if (file != null) startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("image/png")
                    .putExtra(Intent.EXTRA_STREAM, RoastFiles.cardUri(packageName, file))
                    .putExtra(Intent.EXTRA_TITLE, file.name).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), file.name))
                cardShared(file != null)
            }
        }.start()
    }

    private fun cardShared(done: Boolean) {
        if (pageLoaded) web.evaluateJavascript("window.onCardShared && onCardShared($done)", null)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        if (!rendererGone) web.saveState(outState) // a dead page has nothing to keep: the default page opens
    }

    override fun onStart() {
        super.onStart()
        bindService(Intent(this, SessionService::class.java), connection, BIND_AUTO_CREATE)
    }

    override fun onStop() {
        session?.disconnectLink() // out of sight, a roaster check heats nothing
        checking = false
        session?.stopScan()
        session?.listener = null
        session?.linkListener = null
        session?.extractorListener = null
        session?.ambientListener = null
        session?.mqttListener = null
        session?.scaleListener = null
        session?.colourListener = null
        session?.waterListener = null
        session?.moistureListener = null
        session?.printerListener = null
        unbindService(connection)
        session = null
        super.onStop()
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }

    private fun command(method: String, argument: String) {
        val service = session ?: return
        when (method) {
            "start" -> {
                // Starting a recording is the explicit user action that enters the foreground.
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                    checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
                    PackageManager.PERMISSION_GRANTED) {
                    // Refusal only hides the notification; the service still runs.
                    ask(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 0)
                }
                startForegroundService(Intent(this, SessionService::class.java))
                service.execute("start", argument.ifEmpty { "hand" }) // by hand, the plan or a roast
            }
            "mark" -> service.execute("mark", argument)
            // A malformed argument from the page is ignored: a throw here would close the app.
            "set" -> {
                val parts = argument.split(":")
                val value = parts.getOrNull(1)?.toIntOrNull() ?: return
                service.execute("set_lever", parts[0], value)
            }
            "save", "save_quiet" -> {
                quietSave = method == "save_quiet"
                service.execute("export_alog", File(filesDir, RoastFiles.FOLDER).absolutePath)
            }
            "share_log" -> shareLog()
            "card_share" -> shareCard(argument) // the roast card drawn by the page (roast-card.js)
            // Settings › General › About: a licence text beside the pages (assets licenses/), and the published source.
            "licence" -> if (Regex("[A-Za-z0-9_-][A-Za-z0-9._-]*").matches(argument)) {
                val text = try { assets.open("licenses/$argument").bufferedReader().use { it.readText() } } catch (error: IOException) { null }
                if (pageLoaded) web.evaluateJavascript("window.onLicence && onLicence(${JSONObject.quote(argument)}, ${text?.let { JSONObject.quote(it) } ?: "null"})", null)
            }
            "open_update" -> try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(UpdateCheck.APK_URL))) } catch (error: ActivityNotFoundException) { /* no browser */ }
            "open_box_help" -> try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(BOX_HELP))) } catch (error: ActivityNotFoundException) {
                AppLog.w("TilauScope", "No browser to open the box's page")
            }
            "open_source" -> try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(SOURCE_CODE))) } catch (error: ActivityNotFoundException) { /* no browser */ }
            "unmark", "stop", "reset", "roaster_is_off", "box_later", "box_keep", "next_batch", "toggle_signal", "get_setup", "get_cave", "cave_start_empty", "get_coffees", "get_coffee_map", "get_storage", "get_storage_room", "get_planning" -> service.execute(method)
            // The desktop's BeanCave folder: the cave comes with the files that depend on it.
            "cave_pick" -> startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), PICK_CAVE)
            "cave_import" -> pickedCave?.let { (stage, name) -> service.execute("cave_import", stage, name) }
            "cave_export" -> sendCave()
            "save_setup", "save_mqtt", "choose_coffee", "save_coffee", "save_storage", "set_roast_setup", "get_roast", "get_plan", "set_plan_choice", "save_tasting", "roast_label", "blend_label", "blends", "roast_card", "get_roast_energy", "edit_roast" ->
                service.execute(method, argument)
            "get_roasts", "resume_preheat", "resume_follow", "get_alarms", "exit_simulation", "get_energy",
            "resume_auto", "cancel_auto_drop" -> service.execute(method)
            "simulate" -> service.execute(method, argument)
            "mqtt_check" -> service.execute(method, argument)
            "set_speed" -> argument.toIntOrNull()?.let { service.execute(method, it) }
            "set_auto_mark", "set_follow", "delete_roast" -> service.execute(method, argument)
            "set_alarm_list", "get_alarm_list", "edit_alarm", "add_alarm", "delete_alarm", "undo_alarm", "move_alarm",
            "delete_alarm_list" -> service.execute(method, argument)
            "new_alarm_list" -> service.execute(method)
            "alarm_share" -> service.execute("alarm_list_file", argument)
            // An Artisan alarm list (.alrm) from anywhere the tablet reaches: kept, then active.
            "alarms_pick" -> startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*"), PICK_ALARMS)
            // A folder, not files: the app then says what it holds and asks Import in its own words.
            "roasts_import" -> startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), PICK_ROASTS)
            "roasts_import_confirm" -> stagedImport?.let { service.execute("import_roasts", it) }
            "roasts_import_cancel" -> { stagedImport = null; File(cacheDir, "roast-import").deleteRecursively() }
            "roasts_send" -> sendRoasts()
            // A coffee in one file: the staged package, the library and the coffee sent to the computer.
            "coffee_opened" -> staged?.let { service.execute("coffee_preview", it.absolutePath) }
            "coffee_import" -> staged?.let { importing = it; service.execute("coffee_import", it.absolutePath) }
            "coffee_dismiss" -> dropStaged()
            "coffee_file_send" -> sendStagedCoffee()
            "coffee_theirs" -> service.execute(method, argument)
            "coffee_send" -> service.execute(method, argument, File(cacheDir, RoastFiles.COFFEE_FOLDER).absolutePath)
            "library_page" -> service.executeSlow(method, argument) // the network: never on the thread that ticks the roast
            "library_get" -> service.executeSlow(method, argument, File(cacheDir, LIBRARY_FOLDER).absolutePath)
            "library_card" -> service.executeSlow(method, argument, File(cacheDir, LIBRARY_CARD_FOLDER).absolutePath)
            // Publishing a roast of this tablet (wiki/CoffeeLibrary-Spec.md §6): checked and packed on the worker, sent and withdrawn off the roast's thread
            "library_publish_check" -> service.execute(method, argument)
            "library_publish" -> service.execute(method, argument, File(cacheDir, "coffee-publish").absolutePath) // the worker: it reads the BeanCave
            "library_send" -> service.executeSlow(method, argument)
            "library_withdraw" -> service.executeSlow(method, argument)
            "roast_share" -> {
                val parts = argument.split("/", limit = 2)
                val name = parts.getOrNull(1) ?: return
                val (folder, sub) = when (parts[0]) {
                    "computer" -> RoastFiles.COMPUTER_FOLDER to "computer"
                    "shared" -> RoastFiles.SHARED_FOLDER to "shared"
                    else -> RoastFiles.FOLDER to ""
                }
                share(File(File(filesDir, folder), name).absolutePath, sub)
            }
            "scan_start" -> {
                val missing = scanPermissions().filter {
                    checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED
                }
                if (missing.isEmpty()) startScan() else ask(missing.toTypedArray(), SCAN_REQUEST)
            }
            "scan_stop" -> service.stopScan()
            "link_connect" -> withConnect { service.connectLink(argument) }
            "app_settings" -> startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.fromParts("package", packageName, null)))
            "roast_link_connect" -> withConnect { service.connectRoastLink(argument) }
            "link_drop_test" -> service.dropLinkForTest()
            "extractor_connect", "extractor_test_connect" ->
                withConnect { service.connectExtractor(argument, method == "extractor_connect") }
            "extractor_disconnect" -> service.disconnectExtractor()
            "ambient_connect" -> withConnect { service.connectAmbient(argument) }
            "mqtt_connect" -> service.connectMqtt(argument) // the network, not Bluetooth
            "mqtt_disconnect" -> service.disconnectMqtt()
            // {address, name}: the name says which protocol the scale speaks.
            "scale_connect" -> runCatching { JSONObject(argument) }.getOrNull()?.let { scale ->
                withConnect { service.connectScale(scale.optString("address"), scale.optString("name")) }
            }
            "scale_tare" -> service.tareScale()
            "scale_disconnect" -> service.disconnectScale()
            "colour_connect" -> withConnect { service.connectColour(argument) }
            "colour_disconnect" -> service.disconnectColour()
            "water_connect" -> withConnect { service.connectWater(argument) }
            "water_disconnect" -> service.disconnectWater()
            // {address, key}: the M1 key the owner pasted in settings, used to decrypt its link
            "moisture_connect" -> runCatching { JSONObject(argument) }.getOrNull()?.let { m ->
                val key = runCatching { hexToBytes(m.optString("key")) }.getOrNull()
                if (key != null && key.size == 16) withConnect { service.connectMoisture(m.optString("address"), key) }
            }
            "moisture_disconnect" -> service.disconnectMoisture()
            "printer_connect" -> withConnect { service.connectPrinter(argument) }
            "printer_disconnect" -> service.disconnectPrinter()
            "printer_print" -> runCatching { Base64.decode(argument, Base64.DEFAULT) }.getOrNull()?.let { service.printLabel(it) }
            "colour" -> {
                val parts = argument.split(":")
                val value = parts.getOrNull(1)?.toDoubleOrNull() ?: return
                service.execute("set_colour", parts[0], value)
            }
            "weight" -> {
                val parts = argument.split(":")
                val grams = parts.getOrNull(1)?.toIntOrNull() ?: return
                service.execute("set_weight", parts[0], grams)
            }
            "extractor_power" -> service.extractor()?.setPower(argument == "on")
            "extractor_speed" -> argument.toIntOrNull()?.let { service.extractor()?.setSpeed(it) }
            "extractor_mode" -> service.extractor()?.setMode(listOf("STD", "EXT", "FAN").indexOf(argument))
            "extractor_test" -> service.extractor()?.speedTest()
            "link_disconnect" -> service.disconnectLink()
            "check_start", "check_answer", "check_heat" -> service.execute(method, argument)
            "check_share" -> shareCheck(argument)
        }
    }

    private fun scanPermissions() = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        listOf(Manifest.permission.BLUETOOTH_SCAN)
    } else {
        listOf(Manifest.permission.ACCESS_FINE_LOCATION)
    }

    private fun startScan() {
        val service = session ?: return
        scanState(if (service.startScan()) "scanning" else "bluetooth_off")
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, permissions, results)
        val granted = results.isNotEmpty() && results.all { it == PackageManager.PERMISSION_GRANTED }
        when (code) {
            SCAN_REQUEST -> if (granted) startScan() else scanState("denied")
            LINK_REQUEST -> if (granted) {
                if (connectRefused) { // granted at a later prompt: the page drops its warning
                    connectRefused = false
                    if (pageLoaded) web.evaluateJavascript("window.onBluetoothGranted && onBluetoothGranted()", null)
                }
                pendingConnects.toList().forEach { it() }
            } else {
                connectRefused = true
                JSONObject().put("state", "denied").let { deliverLink(it); session?.execute("check_link", it.toString()) }
                deliverExtractor(JSONObject().put("state", "denied"))
                deliverAmbient(JSONObject().put("state", "denied"))
                deliverScale(JSONObject().put("state", "denied"))
                deliverColour(JSONObject().put("state", "denied"))
                deliverWater(JSONObject().put("state", "denied"))
                deliverPrinter(JSONObject().put("state", "denied"))
            }
        }
        if (code == LINK_REQUEST) pendingConnects.clear()
        asking = false
        asks.removeFirstOrNull()?.let { (next, nextCode) -> ask(next, nextCode) }
    }

    /** Android shows one permission request at a time and drops any other made meanwhile: they wait their turn. */
    private fun ask(permissions: Array<String>, code: Int) {
        if (asking) {
            asks.addLast(permissions to code)
        } else {
            asking = true
            requestPermissions(permissions, code)
        }
    }

    private fun scanState(state: String) {
        if (pageLoaded) web.evaluateJavascript("window.onScanState && onScanState(${JSONObject.quote(state)})", null)
    }

    /** Runs [connect] once Android lets the app connect to Bluetooth devices. */
    // "aa bb…" or "aabb…" (spaces tolerated) to bytes; throws on an odd or non-hex string.
    private fun hexToBytes(text: String): ByteArray {
        val clean = text.filterNot { it.isWhitespace() }
        require(clean.length % 2 == 0)
        return ByteArray(clean.length / 2) { clean.substring(it * 2, it * 2 + 2).toInt(16).toByte() }
    }

    private fun withConnect(connect: () -> Unit) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
            checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
            pendingConnects.add(connect)
            if (pendingConnects.size == 1) ask(arrayOf(Manifest.permission.BLUETOOTH_CONNECT), LINK_REQUEST)
        } else {
            connect()
        }
    }

    private fun deliverPrinter(state: JSONObject) {
        if (pageLoaded) web.evaluateJavascript("window.onPrinter && onPrinter($state)", null)
    }

    private fun deliverWater(state: JSONObject) {
        if (pageLoaded) web.evaluateJavascript("window.onWater && onWater($state)", null)
    }

    private fun deliverMoisture(state: JSONObject) {
        if (pageLoaded) web.evaluateJavascript("window.onMoisture && onMoisture($state)", null)
    }

    private fun deliverColour(state: JSONObject) {
        if (pageLoaded) web.evaluateJavascript("window.onColour && onColour($state)", null)
    }

    private fun deliverScale(state: JSONObject) {
        if (pageLoaded) web.evaluateJavascript("window.onScale && onScale($state)", null)
    }

    private fun deliverAmbient(state: JSONObject) {
        if (pageLoaded) web.evaluateJavascript("window.onAmbient && onAmbient($state)", null)
    }

    private fun deliverMqtt(state: JSONObject) {
        if (pageLoaded) web.evaluateJavascript("window.onMqtt && onMqtt($state)", null)
    }

    private fun deliverExtractor(state: JSONObject) {
        if (pageLoaded) web.evaluateJavascript("window.onExtractor && onExtractor($state)", null)
    }

    private fun deliverLink(state: JSONObject) {
        // The roaster check heats for longer than the screen may stay on untouched; asleep, it would be let go.
        checking = !state.optBoolean("roast") && state.optString("state") in setOf("connecting", "verifying", "connected")
        keepScreenOn()
        if (pageLoaded) web.evaluateJavascript("window.onLink && onLink($state)", null)
    }

    /** A roast runs for minutes without a touch: the screen stays on while recording, while its roast link
     *  still cools the roaster (a new batch may wait for it), and during a roaster check. */
    private fun keepScreenOn() {
        val flag = WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
        if (recording || checking || session?.roastLinkHeld == true) window.addFlags(flag) else window.clearFlags(flag)
    }

    /** A roaster check's report, by its file name. */
    private fun shareCheck(argument: String) {
        val file = File(File(filesDir, RoastFiles.CHECK_FOLDER), File(argument).name)
        if (!file.isFile) return
        startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain")
            .putExtra(Intent.EXTRA_STREAM, RoastFiles.checkUri(packageName, file))
            .putExtra(Intent.EXTRA_TITLE, file.name).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), file.name))
    }

    /** The saved roast goes wherever the operator chooses: Drive, mail, a nearby device… */
    /** The diagnostic log, as one text file, wherever the tester sends it. */
    private fun shareLog() {
        val file = AppLog.export(this, File(filesDir, RoastFiles.LOG_FOLDER))
        startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain")
            .putExtra(Intent.EXTRA_STREAM, RoastFiles.logUri(packageName, file))
            .putExtra(Intent.EXTRA_TITLE, file.name).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), file.name))
    }

    private fun share(path: String, sub: String = "") {
        val file = File(path)
        val send = Intent(Intent.ACTION_SEND)
            .setType(RoastFiles.MIME)
            .putExtra(Intent.EXTRA_STREAM, RoastFiles.uri(packageName, file, sub))
            .putExtra(Intent.EXTRA_TITLE, file.name)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(send, file.name))
    }

    /** The tablet's own roasts, all at once, wherever the operator sends them; sorting them is theirs. */
    private fun sendRoasts() {
        val files = File(filesDir, RoastFiles.FOLDER).listFiles { f -> f.name.endsWith(".alog") }.orEmpty()
        if (files.isEmpty()) {
            if (pageLoaded) web.evaluateJavascript("window.onRoastsSent && onRoastsSent(0)", null)
            return
        }
        val send = Intent(Intent.ACTION_SEND_MULTIPLE)
            .setType(RoastFiles.MIME)
            .putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(files.map { RoastFiles.uri(packageName, it) }))
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(send, null))
    }

    /** The BeanCave files the tablet holds, sent together wherever the operator chooses. */
    private fun sendCave() {
        val folder = File(filesDir, SessionService.CAVE_FOLDER)
        val files = CAVE_FILES.map { File(folder, it) }.filter { it.isFile }
        if (files.isEmpty()) return
        val send = Intent(Intent.ACTION_SEND_MULTIPLE)
            .setType(RoastFiles.MIME)
            .putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(files.map { RoastFiles.caveUri(packageName, it) }))
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        startActivity(Intent.createChooser(send, null))
    }

    /** The files of a picked folder that [keep] names, copied to [stage]: the folder's name and the copies. */
    private fun copyFolder(tree: Uri, stage: File, keep: (String) -> Boolean): Pair<String, List<File>> = try {
        listFolder(tree, stage, keep)
    } catch (error: RuntimeException) { // a provider that cannot list the folder (cloud, revoked access): nothing copied
        AppLog.w("TilauScopeAndroid", "The picked folder could not be read", error)
        "" to emptyList()
    }

    private fun listFolder(tree: Uri, stage: File, keep: (String) -> Boolean): Pair<String, List<File>> {
        val folderId = DocumentsContract.getTreeDocumentId(tree)
        val folder = contentResolver.query(DocumentsContract.buildDocumentUriUsingTree(tree, folderId),
            arrayOf(DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)
            ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: ""
        stage.deleteRecursively()
        stage.mkdirs()
        val copied = mutableListOf<File>()
        contentResolver.query(DocumentsContract.buildChildDocumentsUriUsingTree(tree, folderId),
            arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)
            ?.use { rows ->
                while (rows.moveToNext()) {
                    val name = File(rows.getString(1) ?: continue).name
                    if (!keep(name)) continue
                    val target = File(stage, name)
                    val ok = runCatching {
                        contentResolver.openInputStream(DocumentsContract.buildDocumentUriUsingTree(tree, rows.getString(0)))
                            ?.use { input -> target.outputStream().use { input.copyTo(it) } }
                            ?: error("no stream for $name")
                    }.isSuccess
                    if (ok) copied.add(target) else {
                        // Not copied is not absent: the marker makes the session refuse the folder
                        // (cave.NOT_COPIED) instead of deleting the tablet's own file.
                        target.delete()
                        File(stage, name + NOT_COPIED).createNewFile()
                        AppLog.w("TilauScopeAndroid", "$name could not be copied from the picked folder")
                    }
                }
            }
        return folder to copied
    }

    /** The BeanCave files of the picked folder are staged; the session checks them all before anything is replaced. */
    private fun importCave(tree: Uri) {
        val stage = File(cacheDir, "cave-import")
        // A folder on Drive can take seconds: copied off the main thread.
        Thread {
            val (folder, _) = copyFolder(tree, stage) { it in CAVE_FILES }
            runOnUiThread {
                pickedCave = stage.absolutePath to folder
                session?.execute("cave_preview", stage.absolutePath, folder) ?: run { previewPending = true }
            }
        }.start()
    }

    /** The picked .alrm is copied, then kept by the session under its file's name. */
    private fun importAlarms(uri: Uri) {
        Thread {
            val name = contentResolver.query(uri, arrayOf(DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)
                ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: "Alarms"
            val copy = File(cacheDir, "alarm-import.alrm")
            val copied = runCatching {
                contentResolver.openInputStream(uri)?.use { input -> copy.outputStream().use { input.copyTo(it) } }
            }.isSuccess
            // The picker can return before the session is bound again: kept until it is.
            runOnUiThread { if (copied) session?.execute("import_alarms", copy.absolutePath, name) ?: run { pendingAlarms = copy.absolutePath to name } }
        }.start()
    }

    /** The .alog files of the picked folder are copied to a staging folder; the session previews, then imports, from there. */
    private fun importRoasts(data: Intent) {
        val tree = data.data ?: return
        Thread {
            val (folder, copied) = copyFolder(tree, File(cacheDir, "roast-import")) { it.lowercase().endsWith(".alog") }
            val paths = JSONArray(copied.map { it.absolutePath })
            val request = JSONObject().put("folder", folder).put("paths", paths).toString()
            runOnUiThread {
                stagedImport = paths.toString()
                // The picker can return before the session is bound again: kept until it is.
                session?.execute("roasts_preview", request) ?: run { pendingImport = request }
            }
        }.start()
    }

    @Deprecated("Activity results without AndroidX")
    override fun onActivityResult(request: Int, result: Int, data: Intent?) {
        super.onActivityResult(request, result, data)
        if (request == PICK_ROASTS && result == RESULT_OK && data != null) {
            importRoasts(data)
            return
        }
        val uri = data?.data
        if (result != RESULT_OK || uri == null) return
        when (request) {
            PICK_CAVE -> importCave(uri)
            PICK_ALARMS -> importAlarms(uri)
        }
    }

    /** WebView thread: the core works the language out from the saved settings and the system's (i18n.start). */
    private fun readPageWords(): String = try {
        synchronized(Python::class.java) {
            if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
        }
        Python.getInstance().getModule("tilauscope_mobile.i18n").callAttr("start",
            File(filesDir, SessionService.CONFIG_FILE).absolutePath, java.util.Locale.getDefault().toLanguageTag()).toString()
    } catch (error: Exception) {
        AppLog.e("TilauScopeAndroid", "The tablet's language could not be read: English", error)
        ""
    }

    private fun deliver(method: String, result: JSONObject?) {
        if (method == "save_setup" && result != null) pageWords = null // the language may have changed: the next page asks again
        // a download that failed leaves the coffee already on the preview sheet where it is
        if (method == "library_get") result?.optJSONObject("reply")?.optString("path")?.takeIf { it.isNotEmpty() }?.let { staged = File(it) }
        if (method == "coffee_import" && result != null) {
            val done = importing
            importing = null
            // another coffee opened during the import stays on the preview sheet
            if (done == null || staged == done) dropStaged() else done.delete()
        }
        if (method == "coffee_send") result?.optString("reply")?.takeIf { it.isNotEmpty() }?.let { shareCoffee(File(it)) }
        if (coffeeWaiting && result != null && result.has("state")) openCoffee() // the roast may have ended
        if (method == "cave_import" && result != null) { pickedCave = null; File(cacheDir, "cave-import").deleteRecursively() }
        if (method == "import_roasts") { stagedImport = null; File(cacheDir, "roast-import").deleteRecursively() }
        if ((method == "stop" || method == "exit_simulation") && result != null) session?.release()
        // A refused START (no plan ready, no roast to follow) leaves the foreground it entered; a second
        // touch refused because the roast already records keeps it. `recording` is the last state the
        // session gave: it stays true through a lost link (interrupted), when `running` is false.
        if (method == "start" && result == null && !recording && session?.running == false) session?.release()
        if (method == "export_alog" && !quietSave) result?.optString("reply")?.takeIf { it.isNotEmpty() }?.let(::share)
        if (method == "export_alog") quietSave = false
        if (method == "alarm_list_file") result?.optString("reply")?.takeIf { it.isNotEmpty() }?.let { path ->
            val file = File(path)
            startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType(RoastFiles.MIME)
                .putExtra(Intent.EXTRA_STREAM, RoastFiles.alarmsUri(packageName, file))
                .putExtra(Intent.EXTRA_TITLE, file.name).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), file.name))
        }
        if (result != null && result.has("state")) {
            recording = result.optString("state") == "recording"
            keepScreenOn()
        }
        if (!pageLoaded) return
        val payload = result?.toString() ?: "null"
        web.evaluateJavascript("window.onSnapshot && onSnapshot(${JSONObject.quote(method)}, $payload)", null)
    }

    private companion object {
        const val EXTRA_READONLY = "simulate_readonly"
        const val SCAN_REQUEST = 1
        const val LINK_REQUEST = 2
        const val PICK_CAVE = 3
        const val PICK_ROASTS = 5
        const val PICK_ALARMS = 6
        var jingled = false // per process: a new activity of the same run plays no jingle
        const val BOX_HELP = "https://docs.tilauscope.org/hardware/#skywalker-v1-box" // tilaucore.box_version.HELP_URL
        const val SOURCE_CODE = "https://github.com/neuralldev/tilauscope_fork" // as android/NOTICE
        const val LIBRARY_FOLDER = "coffee-library" // in the cache: the package last downloaded from the library
        const val LIBRARY_CARD_FOLDER = "coffee-library-cards" // in the cache: a selected roast's package, only while it is read
        val CAVE_FILES = listOf("beancave.json", "tastings.json", "brewlog.json") // as tilauscope_mobile.cave.FILES
        const val NOT_COPIED = ".not-copied" // as tilauscope_mobile.cave.NOT_COPIED
    }
}
