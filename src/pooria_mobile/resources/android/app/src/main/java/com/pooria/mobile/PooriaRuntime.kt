package com.pooria.mobile

import android.content.Context
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Executors

/**
 * Hosts the POORIA VM (libpooria.so) and speaks the file protocol defined by
 * lib/Mobile.pooria:
 *
 *   before a run:  <filesDir>/.pooria-mobile/event.json + state.json
 *   after  a run:  <filesDir>/.pooria-mobile/result.json
 *                  {"ui": ..., "state": ..., "effects": [...]}
 *
 * Effects returned by POORIA are executed by [Effects]; their results are
 * fed back in a follow-up run whose event type is "effects_result" (at most
 * [MAX_EFFECT_ROUNDS] chained rounds, which is enough for the common
 * permission -> action flows in the examples).
 *
 * The VM always runs on a single background thread: POORIA programs run to
 * completion synchronously, so they must never block the UI thread.
 */
class PooriaRuntime(
    private val context: Context,
    private val bridge: DeviceBridge?
) {
    /** Operations that must happen through the foreground Activity. */
    interface DeviceBridge {
        /** Blocks the calling (background) thread until the camera returns. */
        fun capturePhotoBlocking(): JSONObject

        /** Blocks until the user answers the system permission dialog. */
        fun requestPermissionsBlocking(permissions: List<String>): JSONObject
    }

    companion object {
        private const val MAX_EFFECT_ROUNDS = 3
        private const val TAG = "PooriaRuntime"

        init {
            System.loadLibrary("pooria")
        }

        /** Runs one complete POORIA program from verified bytecode. Returns 0 on success. */
        @JvmStatic
        external fun nativeRun(pbc: ByteArray, homeDir: String): Int

        @JvmStatic
        external fun nativeVmVersion(): String
    }

    private val executor = Executors.newSingleThreadExecutor { runnable ->
        Thread(runnable, "pooria-vm").apply { isDaemon = true }
    }
    private val mainHandler = Handler(Looper.getMainLooper())
    private val mobileDir: File = File(context.filesDir, ".pooria-mobile")
    private val stateFile: File = File(mobileDir, "state.json")
    private val eventFile: File = File(mobileDir, "event.json")
    private val resultFile: File = File(mobileDir, "result.json")

    @Volatile
    var currentState: JSONObject = JSONObject()
        private set

    @Volatile
    var currentScreen: String = "home"
        private set

    /**
     * Most recent "device" map seen in an incoming event. Echoed into
     * effects_result events so POORIA code calling Mobile.device() sees the
     * same device info on every run - not an empty map after the first
     * round-trip (the desktop simulator always sends it).
     */
    @Volatile
    private var lastDevice: JSONObject? = null

    @Volatile
    private var cachedPbc: ByteArray? = null

    init {
        if (stateFile.exists()) {
            try {
                currentState = JSONObject(stateFile.readText())
            } catch (e: Exception) {
                android.util.Log.w(TAG, "ignoring unreadable persisted state", e)
                currentState = JSONObject()
            }
        }
    }

    private fun loadPbc(): ByteArray {
        val cached = cachedPbc
        if (cached != null) return cached
        val bytes = context.assets.open("app.pbc").use { it.readBytes() }
        cachedPbc = bytes
        return bytes
    }

    /** Dispatches an event asynchronously; [onResult] runs on the main thread. */
    fun dispatch(event: JSONObject, onResult: (JSONObject) -> Unit) {
        executor.execute {
            val result = runPipeline(event)
            mainHandler.post { onResult(result) }
        }
    }

    /**
     * Synchronous pipeline (also used by the background job service):
     * run POORIA, execute any effects, feed their results back, repeat a
     * bounded number of times. Returns the final result object, which always
     * has "ui" (possibly an error screen built by the host) on success paths.
     */
    fun runPipeline(firstEvent: JSONObject): JSONObject {
        var result = runOnce(firstEvent)
        var rounds = 0
        while (rounds < MAX_EFFECT_ROUNDS) {
            val effects = result.optJSONArray("effects") ?: break
            if (effects.length() == 0) break
            val services = executeEffects(effects)
            if (services.size == 0) break
            val nextEvent = JSONObject()
                .put("type", "effects_result")
                .put("screen", currentScreen)
                .put("payload", JSONObject())
                .put("services", JSONObject(services as Map<*, *>))
            lastDevice?.let { nextEvent.put("device", it) }
            result = runOnce(nextEvent)
            rounds++
        }
        return result
    }

    private fun executeEffects(effects: JSONArray): Map<String, JSONObject> {
        val services = LinkedHashMap<String, JSONObject>()
        for (i in 0 until effects.length()) {
            val fx = effects.optJSONObject(i) ?: continue
            val id = fx.optString("id", "")
            if (id.isEmpty()) continue
            val kind = fx.optString("kind", "")
            val params = fx.optJSONObject("params") ?: JSONObject()
            val serviceResult = try {
                Effects.execute(context, bridge, kind, params)
            } catch (e: Exception) {
                JSONObject().put("error", "$kind failed: ${e.message}")
            }
            services[id] = serviceResult
        }
        return services
    }

    private fun runOnce(event: JSONObject): JSONObject {
        event.optJSONObject("device")?.let { lastDevice = it }
        return try {
            mobileDir.mkdirs()
            if (resultFile.exists()) resultFile.delete()
            eventFile.writeText(event.toString())
            stateFile.writeText(currentState.toString())

            val pbc = loadPbc()
            if (pbc.isEmpty()) {
                return errorResult("Bundled app.pbc is empty. Rebuild with: pooria-mobile build")
            }
            val rc = nativeRun(pbc, context.filesDir.absolutePath)
            if (rc != 0) {
                return errorResult(
                    "POORIA runtime stopped with code $rc. " +
                        "See logcat (tag PooriaVM) for the VM trace."
                )
            }
            if (!resultFile.exists()) {
                return errorResult(
                    "The POORIA program finished without calling Mobile.respond(). " +
                        "Every run must end with Mobile.show(...) or Mobile.respond(...)."
                )
            }
            val result = JSONObject(resultFile.readText())
            val newState = result.optJSONObject("state")
            if (newState != null) {
                currentState = newState
                stateFile.writeText(currentState.toString())
            }
            val ui = result.optJSONObject("ui")
            if (ui != null) {
                currentScreen = ui.optString("screen", currentScreen)
            }
            result
        } catch (e: Exception) {
            android.util.Log.e(TAG, "POORIA run failed", e)
            errorResult("POORIA host error: ${e.message}")
        }
    }

    private fun errorResult(message: String): JSONObject {
        val text = JSONObject().put("kind", "text").put("text", message)
        val column = JSONObject()
            .put("kind", "column")
            .put("children", JSONArray().put(text))
        val ui = JSONObject()
            .put("screen", currentScreen)
            .put("title", "POORIA Mobile error")
            .put("body", column)
        return JSONObject()
            .put("error", message)
            .put("ui", ui)
            .put("state", currentState)
            .put("effects", JSONArray())
    }
}
