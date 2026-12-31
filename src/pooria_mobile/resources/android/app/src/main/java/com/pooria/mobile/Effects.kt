package com.pooria.mobile

import android.Manifest
import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.database.sqlite.SQLiteDatabase
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.os.Build
import android.os.Bundle
import android.os.Looper
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Device-service effects requested by POORIA programs. Every effect returns
 * a JSONObject that becomes services[id] on the next POORIA run; failures are
 * returned as {"error": "..."} instead of raising, so POORIA code can branch
 * on Mobile.service_error(id).
 *
 * Implemented with framework APIs only (no AndroidX), minSdk 26:
 * networking (HttpURLConnection), notifications (channels), SQLite
 * (SQLiteDatabase), sensors (SensorManager), location (LocationManager),
 * microphone (MediaRecorder), media playback (MediaPlayer), background work
 * (JobScheduler), and Keystore-backed secure storage.
 */
object Effects {
    private const val HTTP_MAX_BYTES = 2 * 1024 * 1024
    private const val CHANNEL_ID = "pooria_mobile"
    private const val KEYSTORE_ALIAS = "pooria_mobile_key_v1"
    private const val SQLITE_FILE = "pooria.db"

    fun execute(
        context: Context,
        bridge: PooriaRuntime.DeviceBridge?,
        kind: String,
        params: JSONObject
    ): JSONObject {
        return when (kind) {
            "http.request" -> httpRequest(params)
            "camera.capture" -> bridge?.capturePhotoBlocking()
                ?: err("camera.capture requires the foreground app (no Activity bridge)")
            "permission.request" -> {
                val perms = params.optJSONArray("permissions") ?: JSONArray()
                val list = ArrayList<String>()
                for (i in 0 until perms.length()) list.add(perms.optString(i))
                bridge?.requestPermissionsBlocking(list)
                    ?: err("permission.request requires the foreground app (no Activity bridge)")
            }
            "location.current" -> currentLocation(context)
            "sensor.read" -> readSensor(context, params.optString("sensor", "accelerometer"))
            "mic.record" -> recordMic(context, params.optInt("seconds", 3))
            "notify.show" -> showNotification(context, params)
            "secure.get" -> secureGet(context, params.optString("key", ""))
            "secure.set" -> secureSet(
                context, params.optString("key", ""), params.optString("value", "")
            )
            "sqlite.query" -> sqliteQuery(context, params.optString("sql", ""))
            "sqlite.exec" -> sqliteExec(context, params.optString("sql", ""))
            "media.play" -> mediaPlay(context, params.optString("src", ""))
            "media.stop" -> mediaStop()
            "background.schedule" -> scheduleBackground(
                context, params.optInt("delay_seconds", 0)
            )
            else -> err("unsupported effect kind: $kind")
        }
    }

    private fun err(message: String): JSONObject = JSONObject().put("error", message)

    private fun ok(): JSONObject = JSONObject().put("ok", true)

    // -- HTTP -----------------------------------------------------------------

    private fun httpRequest(params: JSONObject): JSONObject {
        val urlText = params.optString("url", "")
        if (urlText.isEmpty()) return err("http.request: missing url")
        val method = params.optString("method", "GET").uppercase()
        val body = params.optString("body", "")
        val timeoutMs = params.optInt("timeout_ms", 15000).coerceIn(1000, 60000)
        var connection: HttpURLConnection? = null
        return try {
            val connectionLocal = (URL(urlText).openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = timeoutMs
                readTimeout = timeoutMs
                instanceFollowRedirects = true
                setRequestProperty("User-Agent", "POORIA-Mobile/0.1")
                params.optJSONObject("headers")?.let { headers ->
                    val names = headers.keys()
                    while (names.hasNext()) {
                        val name = names.next()
                        setRequestProperty(name, headers.optString(name, ""))
                    }
                }
                if (body.isNotEmpty() && (method == "POST" || method == "PUT" || method == "PATCH")) {
                    doOutput = true
                    outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                }
            }
            connection = connectionLocal
            val status = connectionLocal.responseCode
            val stream = if (status >= 400) connectionLocal.errorStream else connectionLocal.inputStream
            val text = stream?.use { input ->
                // Bounded read: enforce the limit *while* reading instead of
                // buffering an arbitrarily large response first (a hostile or
                // broken server must not be able to exhaust app memory).
                val out = ByteArrayOutputStream()
                val chunk = ByteArray(8192)
                var total = 0
                while (true) {
                    val read = input.read(chunk)
                    if (read < 0) break
                    total += read
                    if (total > HTTP_MAX_BYTES) {
                        return err("http.request: response exceeds ${HTTP_MAX_BYTES} bytes")
                    }
                    out.write(chunk, 0, read)
                }
                String(out.toByteArray(), Charsets.UTF_8)
            } ?: ""
            val headers = JSONObject()
            for ((name, values) in connectionLocal.headerFields) {
                if (name != null && values.isNotEmpty()) headers.put(name, values[0])
            }
            JSONObject()
                .put("status", status)
                .put("body", text)
                .put("headers", headers)
        } catch (e: Exception) {
            err("http.request failed: ${e.message}")
        } finally {
            connection?.disconnect()
        }
    }

    // -- Location ---------------------------------------------------------------

    private fun hasPermission(context: Context, permission: String): Boolean {
        return context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
    }

    private fun currentLocation(context: Context): JSONObject {
        val fine = hasPermission(context, Manifest.permission.ACCESS_FINE_LOCATION)
        val coarse = hasPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION)
        if (!fine && !coarse) {
            return err(
                "permission_denied: location requires ACCESS_FINE_LOCATION " +
                    "(request it with the permission.request effect first)"
            )
        }
        val manager = context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val providers = listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
            .filter { manager.allProviders.contains(it) }
        // Fast path: a recent last-known fix.
        for (provider in providers) {
            try {
                val last = manager.getLastKnownLocation(provider)
                if (last != null && System.currentTimeMillis() - last.time < 60_000) {
                    return locationJson(last)
                }
            } catch (e: Exception) {
                // fall through to a live request
            }
        }
        val latch = CountDownLatch(1)
        var best: Location? = null
        val listener = object : LocationListener {
            override fun onLocationChanged(location: Location) {
                synchronized(this) {
                    val current = best
                    if (current == null || location.accuracy < current.accuracy) best = location
                }
                latch.countDown()
            }

            override fun onLocationChanged(locations: MutableList<Location>) {}

            override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}

            override fun onProviderEnabled(provider: String) {}

            override fun onProviderDisabled(provider: String) {}
        }
        return try {
            for (provider in providers) {
                try {
                    manager.requestLocationUpdates(
                        provider, 0L, 0f, listener, Looper.getMainLooper()
                    )
                } catch (e: Exception) {
                    // provider unavailable; try the next one
                }
            }
            latch.await(4, TimeUnit.SECONDS)
            val result = synchronized(listener) { best }
            if (result != null) {
                locationJson(result)
            } else {
                // Last resort: any last-known fix, however old.
                var fallback: Location? = null
                for (provider in providers) {
                    val last = try {
                        manager.getLastKnownLocation(provider)
                    } catch (e: Exception) {
                        null
                    }
                    if (last != null && (fallback == null || last.time > fallback.time)) {
                        fallback = last
                    }
                }
                if (fallback != null) locationJson(fallback)
                else err("location unavailable: no fix from GPS/network (is location on?)")
            }
        } finally {
            try {
                manager.removeUpdates(listener)
            } catch (e: Exception) {
                // listener may not be registered
            }
        }
    }

    private fun locationJson(location: Location): JSONObject {
        return JSONObject()
            .put("latitude", location.latitude)
            .put("longitude", location.longitude)
            .put("accuracy", location.accuracy.toDouble())
            .put("altitude", location.altitude)
            .put("bearing", location.bearing.toDouble())
            .put("provider", location.provider ?: "")
            .put("time_ms", location.time)
    }

    // -- Sensors ------------------------------------------------------------------

    private fun readSensor(context: Context, sensorName: String): JSONObject {
        val manager = context.getSystemService(Context.SENSOR_SERVICE) as SensorManager
        val type = when (sensorName) {
            "accelerometer" -> Sensor.TYPE_ACCELEROMETER
            "gyroscope" -> Sensor.TYPE_GYROSCOPE
            "gravity" -> Sensor.TYPE_GRAVITY
            "light" -> Sensor.TYPE_LIGHT
            "pressure" -> Sensor.TYPE_PRESSURE
            "proximity" -> Sensor.TYPE_PROXIMITY
            "magnetic_field" -> Sensor.TYPE_MAGNETIC_FIELD
            else -> return err("sensor.read: unknown sensor '$sensorName'")
        }
        val sensor = manager.getDefaultSensor(type)
            ?: return err("sensor.read: sensor '$sensorName' is not available on this device")
        val latch = CountDownLatch(1)
        var values: FloatArray? = null
        val listener = object : SensorEventListener {
            override fun onSensorChanged(event: SensorEvent) {
                values = event.values.copyOf()
                latch.countDown()
            }

            override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
        }
        return try {
            manager.registerListener(listener, sensor, SensorManager.SENSOR_DELAY_NORMAL)
            if (latch.await(2, TimeUnit.SECONDS)) {
                val snapshot = values
                if (snapshot == null) {
                    err("sensor.read: no event received from '$sensorName'")
                } else {
                    val array = JSONArray()
                    for (value in snapshot) array.put(value.toDouble())
                    JSONObject().put("sensor", sensorName).put("values", array)
                }
            } else {
                err("sensor.read: timed out waiting for '$sensorName'")
            }
        } finally {
            manager.unregisterListener(listener)
        }
    }

    // -- Microphone ---------------------------------------------------------------

    private fun recordMic(context: Context, seconds: Int): JSONObject {
        if (!hasPermission(context, Manifest.permission.RECORD_AUDIO)) {
            return err(
                "permission_denied: mic.record requires RECORD_AUDIO " +
                    "(request it with the permission.request effect first)"
            )
        }
        val boundedSeconds = seconds.coerceIn(1, 15)
        val dir = File(context.cacheDir, "audio").apply { mkdirs() }
        val output = File(dir, "rec_${System.currentTimeMillis()}.3gp")
        val recorder: MediaRecorder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            MediaRecorder(context)
        } else {
            MediaRecorder()
        }
        return try {
            recorder.setAudioSource(MediaRecorder.AudioSource.MIC)
            recorder.setOutputFormat(MediaRecorder.OutputFormat.THREE_GPP)
            recorder.setAudioEncoder(MediaRecorder.AudioEncoder.AMR_NB)
            recorder.setOutputFile(output.absolutePath)
            recorder.prepare()
            recorder.start()
            Thread.sleep(boundedSeconds * 1000L)
            recorder.stop()
            JSONObject()
                .put("ok", true)
                .put("path", output.absolutePath)
                .put("duration_ms", boundedSeconds * 1000)
                .put("size_bytes", output.length())
        } catch (e: Exception) {
            err("mic.record failed: ${e.message}")
        } finally {
            try {
                recorder.release()
            } catch (e: Exception) {
                // already released
            }
        }
    }

    // -- Notifications --------------------------------------------------------------

    private fun showNotification(context: Context, params: JSONObject): JSONObject {
        if (Build.VERSION.SDK_INT >= 33 &&
            !hasPermission(context, Manifest.permission.POST_NOTIFICATIONS)
        ) {
            return err(
                "permission_denied: notifications require POST_NOTIFICATIONS on Android 13+ " +
                    "(request it with the permission.request effect first)"
            )
        }
        return try {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE)
                as android.app.NotificationManager
            val channel = android.app.NotificationChannel(
                CHANNEL_ID, "POORIA Mobile", android.app.NotificationManager.IMPORTANCE_DEFAULT
            )
            manager.createNotificationChannel(channel)
            val launch = context.packageManager.getLaunchIntentForPackage(context.packageName)
            val pending = if (launch != null) {
                android.app.PendingIntent.getActivity(
                    context, 0, launch,
                    android.app.PendingIntent.FLAG_UPDATE_CURRENT or
                        android.app.PendingIntent.FLAG_IMMUTABLE
                )
            } else {
                null
            }
            val builder = android.app.Notification.Builder(context, CHANNEL_ID)
                .setSmallIcon(android.R.drawable.stat_notify_chat)
                .setContentTitle(params.optString("title", "POORIA Mobile"))
                .setContentText(params.optString("body", ""))
                .setAutoCancel(true)
            if (pending != null) builder.setContentIntent(pending)
            manager.notify(params.optString("id", "pooria").hashCode(), builder.build())
            ok()
        } catch (e: Exception) {
            err("notify.show failed: ${e.message}")
        }
    }

    // -- Secure storage (Android Keystore, AES-GCM) --------------------------------

    private fun secureKey(): SecretKey {
        val keyStore = KeyStore.getInstance("AndroidKeyStore")
        keyStore.load(null)
        (keyStore.getKey(KEYSTORE_ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(
            android.security.keystore.KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore"
        )
        val spec = android.security.keystore.KeyGenParameterSpec.Builder(
            KEYSTORE_ALIAS,
            android.security.keystore.KeyProperties.PURPOSE_ENCRYPT or
                android.security.keystore.KeyProperties.PURPOSE_DECRYPT
        )
            .setBlockModes(android.security.keystore.KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(android.security.keystore.KeyProperties.ENCRYPTION_PADDING_NONE)
            .build()
        generator.init(spec)
        return generator.generateKey()
    }

    private fun secureSet(context: Context, key: String, value: String): JSONObject {
        if (key.isEmpty()) return err("secure.set: missing key")
        return try {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, secureKey())
            val combined = cipher.iv + cipher.doFinal(value.toByteArray(Charsets.UTF_8))
            // commit() (not apply()): a secret handed to secure.set must be
            // durable before we report success, even if the process is killed
            // right after this effect returns.
            context.getSharedPreferences("pooria_secure", Context.MODE_PRIVATE)
                .edit()
                .putString(key, Base64.encodeToString(combined, Base64.NO_WRAP))
                .commit()
            ok()
        } catch (e: Exception) {
            err("secure.set failed: ${e.message}")
        }
    }

    private fun secureGet(context: Context, key: String): JSONObject {
        if (key.isEmpty()) return err("secure.get: missing key")
        return try {
            val stored = context.getSharedPreferences("pooria_secure", Context.MODE_PRIVATE)
                .getString(key, null)
                ?: return JSONObject().put("ok", true).put("found", false).put("value", "")
            val combined = Base64.decode(stored, Base64.NO_WRAP)
            val iv = combined.copyOfRange(0, 12)
            val data = combined.copyOfRange(12, combined.size)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, secureKey(), GCMParameterSpec(128, iv))
            val plain = cipher.doFinal(data).toString(Charsets.UTF_8)
            JSONObject().put("ok", true).put("found", true).put("value", plain)
        } catch (e: Exception) {
            err("secure.get failed: ${e.message}")
        }
    }

    // -- SQLite ------------------------------------------------------------------------

    private fun openDatabase(context: Context): SQLiteDatabase {
        val file = context.getDatabasePath(SQLITE_FILE)
        file.parentFile?.mkdirs()
        return SQLiteDatabase.openOrCreateDatabase(file, null)
    }

    private fun sqliteQuery(context: Context, sql: String): JSONObject {
        if (sql.isBlank()) return err("sqlite.query: missing sql")
        var db: SQLiteDatabase? = null
        return try {
            db = openDatabase(context)
            val cursor = db.rawQuery(sql, null)
            val rows = JSONArray()
            cursor.use {
                while (it.moveToNext()) {
                    val row = JSONObject()
                    for (i in 0 until it.columnCount) {
                        val name = it.getColumnName(i)
                        when (it.getType(i)) {
                            android.database.Cursor.FIELD_TYPE_NULL -> row.put(name, JSONObject.NULL)
                            android.database.Cursor.FIELD_TYPE_INTEGER -> row.put(name, it.getLong(i))
                            android.database.Cursor.FIELD_TYPE_FLOAT -> row.put(name, it.getDouble(i))
                            else -> row.put(name, it.getString(i))
                        }
                    }
                    rows.put(row)
                }
            }
            JSONObject().put("ok", true).put("rows", rows)
        } catch (e: Exception) {
            err("sqlite.query failed: ${e.message}")
        } finally {
            db?.close()
        }
    }

    private fun sqliteExec(context: Context, sql: String): JSONObject {
        if (sql.isBlank()) return err("sqlite.exec: missing sql")
        var db: SQLiteDatabase? = null
        return try {
            db = openDatabase(context)
            db.execSQL(sql)
            ok()
        } catch (e: Exception) {
            err("sqlite.exec failed: ${e.message}")
        } finally {
            db?.close()
        }
    }

    // -- Media playback ------------------------------------------------------------------

    private object MediaHolder {
        var player: MediaPlayer? = null
    }

    private fun mediaPlay(context: Context, src: String): JSONObject {
        if (src.isEmpty()) return err("media.play: missing src")
        return try {
            mediaStop()
            val player = MediaPlayer()
            if (src.startsWith("content://") || src.startsWith("http")) {
                player.setDataSource(context, android.net.Uri.parse(src))
            } else {
                player.setDataSource(src)
            }
            player.prepare()
            player.start()
            MediaHolder.player = player
            ok()
        } catch (e: Exception) {
            err("media.play failed: ${e.message}")
        }
    }

    private fun mediaStop(): JSONObject {
        val player = MediaHolder.player
        MediaHolder.player = null
        try {
            player?.stop()
        } catch (e: Exception) {
            // player may not be started/prepared
        }
        try {
            player?.release()
        } catch (e: Exception) {
            // already released
        }
        return ok()
    }

    // -- Background work (JobScheduler; OS restrictions apply) ------------------------------

    private fun scheduleBackground(context: Context, delaySeconds: Int): JSONObject {
        return try {
            val scheduler = context.getSystemService(Context.JOB_SCHEDULER_SERVICE)
                as JobScheduler
            val delayMs = delaySeconds.coerceIn(0, 86_400) * 1000L
            val info = JobInfo.Builder(
                4101, ComponentName(context, BackgroundJobService::class.java)
            )
                .setMinimumLatency(delayMs)
                .setOverrideDeadline(delayMs + 30_000L)
                .build()
            val result = scheduler.schedule(info)
            if (result == JobScheduler.RESULT_SUCCESS) {
                ok()
            } else {
                err("background.schedule: JobScheduler rejected the job")
            }
        } catch (e: Exception) {
            err("background.schedule failed: ${e.message}")
        }
    }

}
