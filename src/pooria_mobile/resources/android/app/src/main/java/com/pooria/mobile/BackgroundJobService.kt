package com.pooria.mobile

import android.app.job.JobParameters
import android.app.job.JobService
import org.json.JSONObject

/**
 * Runs one POORIA "background" event when a job scheduled through the
 * background.schedule effect fires. Execution stays inside the limits the
 * OS imposes on jobs (deferred windows, battery saver, expedited-job quotas
 * on Android 12+): [onStartJob] returns quickly, the (short) POORIA run
 * happens on a worker thread, and the job finishes itself.
 *
 * Interactive effects (camera, permission dialogs) are unavailable here:
 * their results come back as {"error": ...} service results, which is
 * reported honestly to the POORIA program.
 */
class BackgroundJobService : JobService() {
    override fun onStartJob(params: JobParameters?): Boolean {
        val appContext = applicationContext
        Thread {
            try {
                val runtime = PooriaRuntime(appContext, null)
                val event = JSONObject()
                    .put("type", "background")
                    .put("screen", runtime.currentScreen)
                    .put("payload", JSONObject())
                    .put("services", JSONObject())
                    .put("device", JSONObject().put("platform", "android-background"))
                runtime.runPipeline(event)
            } catch (e: Exception) {
                android.util.Log.e("PooriaBackground", "background POORIA run failed", e)
            } finally {
                jobFinished(params, false)
            }
        }.apply { name = "pooria-background" }.start()
        return true
    }

    override fun onStopJob(params: JobParameters?): Boolean = false
}
