package com.pooria.mobile

import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.provider.MediaStore
import android.util.TypedValue
import android.view.View
import android.view.WindowInsets
import android.window.OnBackInvokedCallback
import android.window.OnBackInvokedDispatcher
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONObject
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/**
 * The POORIA Mobile host activity. It owns:
 *  - the title bar and the content area the [UiRenderer] draws into,
 *  - tap/back events sent to POORIA (with input values collected at tap time),
 *  - the Activity-bound effects: camera capture and runtime permissions,
 *    executed via [PooriaRuntime.DeviceBridge] blocking calls from the VM
 *    background thread.
 *
 * Platform notes: edge-to-edge insets are applied on API 30+ (Android 15
 * enforces edge-to-edge for targetSdk 35); configuration changes do not
 * recreate the activity, the renderer simply re-lays-out in dp units.
 */
class MainActivity : Activity(), PooriaRuntime.DeviceBridge {
    private lateinit var runtime: PooriaRuntime
    private lateinit var titleView: TextView
    private lateinit var contentHolder: FrameLayout

    private companion object {
        const val REQUEST_CAMERA = 4102
        const val REQUEST_PERMISSIONS = 4103
    }

    @Volatile
    private var cameraLatch: CountDownLatch? = null

    @Volatile
    private var cameraResult: JSONObject? = null

    @Volatile
    private var cameraFile: File? = null

    @Volatile
    private var permissionLatch: CountDownLatch? = null

    @Volatile
    private var permissionResult: JSONObject? = null

    @Volatile
    private var pendingPermissions: List<String> = emptyList()

    // Predictive-back callback registered on API 33+ (see registerBackCallback).
    private var backCallback: OnBackInvokedCallback? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = LinearLayout(this)
        root.orientation = LinearLayout.VERTICAL
        root.setBackgroundColor(Color.parseColor("#FAFAFA"))

        titleView = TextView(this)
        titleView.setTextColor(Color.WHITE)
        titleView.setBackgroundColor(Color.parseColor("#3F51B5"))
        titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20f)
        val titlePadding = dp(16)
        titleView.setPadding(titlePadding, dp(12), titlePadding, dp(12))
        root.addView(
            titleView,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            )
        )

        contentHolder = FrameLayout(this)
        root.addView(
            contentHolder,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f
            )
        )
        setContentView(root)
        applyWindowInsets(root)
        registerBackCallback()

        runtime = PooriaRuntime(applicationContext, this)
        dispatch(bootEvent())
    }

    /**
     * Back-button handling across API levels. Apps targeting Android 15
     * (API 35, our targetSdk) are opted into predictive back by default,
     * which means the legacy [onBackPressed] override below is NOT called;
     * without this callback the system would simply finish the activity and
     * POORIA would never see its "back" event. On API 33+ we therefore
     * register an [OnBackInvokedCallback]; on API 26-32 the legacy override
     * remains the dispatch path. The two never fire for the same press: the
     * system uses the callback mechanism when it is enabled by default, and
     * the legacy path when it is not.
     */
    private fun registerBackCallback() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val callback = OnBackInvokedCallback { dispatchBackEvent() }
            backCallback = callback
            onBackInvokedDispatcher.registerOnBackInvokedCallback(
                OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback
            )
        }
    }

    override fun onDestroy() {
        val callback = backCallback
        if (callback != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            onBackInvokedDispatcher.unregisterOnBackInvokedCallback(callback)
        }
        backCallback = null
        super.onDestroy()
    }

    private fun dispatchBackEvent() {
        val event = JSONObject()
            .put("type", "back")
            .put("screen", runtime.currentScreen)
            .put("device", deviceInfo())
            .put("payload", JSONObject())
            .put("services", JSONObject())
        dispatch(event)
    }

    private fun applyWindowInsets(root: View) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.setDecorFitsSystemWindows(false)
            root.setOnApplyWindowInsetsListener { view, insets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars())
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                WindowInsets.CONSUMED
            }
            root.requestApplyInsets()
        }
    }

    private fun deviceInfo(): JSONObject {
        val metrics = resources.displayMetrics
        val vmVersion = try {
            PooriaRuntime.nativeVmVersion()
        } catch (e: Exception) {
            "unavailable"
        }
        return JSONObject()
            .put("platform", "android")
            .put("sdk", Build.VERSION.SDK_INT)
            .put("abi", Build.SUPPORTED_ABIS.firstOrNull() ?: "")
            .put("width_dp", (metrics.widthPixels / metrics.density).toInt())
            .put("height_dp", (metrics.heightPixels / metrics.density).toInt())
            .put("pooria_vm", vmVersion)
            .put("app", packageName)
    }

    private fun bootEvent(): JSONObject {
        return JSONObject()
            .put("type", "boot")
            .put("screen", "home")
            .put("device", deviceInfo())
            .put("payload", JSONObject())
            .put("services", JSONObject())
    }

    private fun dispatch(event: JSONObject) {
        runtime.dispatch(event) { result -> renderResult(result) }
    }

    private fun onUiTap(id: String, inputs: JSONObject, longPress: Boolean) {
        val payload = JSONObject().put("inputs", inputs).put("long_press", longPress)
        val event = JSONObject()
            .put("type", "tap")
            .put("id", id)
            .put("screen", runtime.currentScreen)
            .put("device", deviceInfo())
            .put("payload", payload)
            .put("services", JSONObject())
        dispatch(event)
    }

    private fun renderResult(result: JSONObject) {
        val ui = result.optJSONObject("ui")
        if (ui == null) {
            titleView.text = "POORIA Mobile"
            contentHolder.removeAllViews()
            val fallback = TextView(this)
            fallback.text = "The POORIA program returned no UI.\n\n$result"
            fallback.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            contentHolder.addView(fallback)
            return
        }
        titleView.text = ui.optString("title", "POORIA Mobile")
        contentHolder.removeAllViews()
        val renderer = UiRenderer(this) { id, inputs, longPress ->
            onUiTap(id, inputs, longPress)
        }
        val body = ui.optJSONObject("body") ?: ui
        val view = renderer.render(body)
        contentHolder.addView(
            view,
            FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT
            )
        )
        if (result.has("error")) {
            val retry = Button(this)
            retry.text = "Retry"
            retry.setOnClickListener { dispatch(bootEvent()) }
            val wrapper = LinearLayout(this)
            wrapper.orientation = LinearLayout.VERTICAL
            wrapper.addView(
                view,
                LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f
                )
            )
            wrapper.addView(retry)
            contentHolder.removeAllViews()
            contentHolder.addView(wrapper)
        }
    }

    // Legacy back path for API 26-32. On API 33+ with predictive back
    // enabled (the targetSdk 35 default) the OnBackInvokedCallback
    // registered in registerBackCallback() handles the press instead.
    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        dispatchBackEvent()
    }

    // -- DeviceBridge: camera ----------------------------------------------------

    override fun capturePhotoBlocking(): JSONObject {
        val latch = CountDownLatch(1)
        cameraLatch = latch
        cameraResult = null
        val started = AtomicReference<String?>(null)
        runOnUiThread {
            try {
                startCameraCapture()
            } catch (e: Exception) {
                started.set(e.message)
                latch.countDown()
            }
        }
        val finished = latch.await(180, TimeUnit.SECONDS)
        val result = cameraResult
        cameraLatch = null
        cameraFile = null
        return when {
            !finished -> errJson("camera.capture timed out waiting for the camera app")
            started.get() != null -> errJson("camera.capture could not start: ${started.get()}")
            result != null -> result
            else -> errJson("camera.capture cancelled")
        }
    }

    private fun startCameraCapture() {
        val intent = Intent(MediaStore.ACTION_IMAGE_CAPTURE)
        val dir = File(cacheDir, "photos").apply { mkdirs() }
        val file = File(dir, "pooria_${System.currentTimeMillis()}.jpg")
        cameraFile = file
        val uri = PooriaFilesProvider.uriFor(this, file)
        intent.putExtra(MediaStore.EXTRA_OUTPUT, uri)
        intent.addFlags(
            Intent.FLAG_GRANT_WRITE_URI_PERMISSION or
                Intent.FLAG_GRANT_READ_URI_PERMISSION
        )
        startActivityForResult(intent, REQUEST_CAMERA)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQUEST_CAMERA) return
        val file = cameraFile
        val latch = cameraLatch
        cameraResult = when {
            resultCode != RESULT_OK || file == null || !file.exists() || file.length() == 0L ->
                errJson("camera.capture cancelled or produced no photo")
            else -> {
                val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                BitmapFactory.decodeFile(file.absolutePath, bounds)
                JSONObject()
                    .put("ok", true)
                    .put("path", file.absolutePath)
                    .put("width", bounds.outWidth)
                    .put("height", bounds.outHeight)
                    .put("size_bytes", file.length())
            }
        }
        latch?.countDown()
    }

    // -- DeviceBridge: permissions -------------------------------------------------

    override fun requestPermissionsBlocking(permissions: List<String>): JSONObject {
        val needed = permissions.filter {
            checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED
        }
        if (needed.isEmpty()) {
            val granted = JSONObject()
            for (permission in permissions) granted.put(permission, true)
            return JSONObject()
                .put("ok", true)
                .put("granted", true)
                .put("permissions", granted)
        }
        val latch = CountDownLatch(1)
        permissionLatch = latch
        permissionResult = null
        pendingPermissions = needed
        runOnUiThread {
            requestPermissions(needed.toTypedArray(), REQUEST_PERMISSIONS)
        }
        val finished = latch.await(120, TimeUnit.SECONDS)
        val result = permissionResult
        permissionLatch = null
        return when {
            !finished -> errJson("permission.request timed out")
            result != null -> result
            else -> errJson("permission.request produced no result")
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != REQUEST_PERMISSIONS) return
        val map = JSONObject()
        var allGranted = permissions.isNotEmpty()
        for (i in permissions.indices) {
            val granted = grantResults.getOrElse(i) { PackageManager.PERMISSION_DENIED } ==
                PackageManager.PERMISSION_GRANTED
            map.put(permissions[i], granted)
            if (!granted) allGranted = false
        }
        // Permissions already granted before this request are also reported.
        for (permission in pendingPermissions) {
            if (!map.has(permission)) {
                map.put(
                    permission,
                    checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
                )
            }
        }
        permissionResult = if (allGranted) {
            JSONObject().put("ok", true).put("granted", true).put("permissions", map)
        } else {
            errJson("permission_denied").put("granted", false).put("permissions", map)
        }
        permissionLatch?.countDown()
    }

    private fun errJson(message: String): JSONObject = JSONObject().put("error", message)

    private fun dp(value: Int): Int {
        return (value * resources.displayMetrics.density).toInt()
    }
}
