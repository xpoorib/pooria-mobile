/* jni_bridge.c - JNI entry points used by PooriaRuntime.kt.
 *
 * Library name: libpooria.so. Kotlin side: System.loadLibrary("pooria").
 *
 * nativeRun(pbc, homeDir):
 *   - sets POORIA_MOBILE_HOME to the app-private files directory so the
 *     pure-POORIA Mobile shim finds event.json/state.json/result.json;
 *   - loads the verified .pbc image and runs the program to completion;
 *   - returns 0 on success, otherwise a negative code (see por_mobile.h).
 * The VM runs on a dedicated background thread owned by the host (never
 * the UI thread), so a long POORIA computation cannot frame-drop the UI;
 * a POORIA program that never terminates cannot be preempted (documented
 * MVP limitation - programs must terminate each run). */
#define _POSIX_C_SOURCE 200809L /* setenv */
#include <jni.h>
#include <android/log.h>
#include <stdlib.h>
#include <string.h>

#include "common.h"
#include "por_mobile.h"

JNIEXPORT jint JNICALL
Java_com_pooria_mobile_PooriaRuntime_nativeRun(JNIEnv *env, jobject thiz,
                                               jbyteArray pbc, jstring home_dir) {
  (void)thiz;
  if (pbc == NULL || home_dir == NULL) return -10;
  const char *home = (*env)->GetStringUTFChars(env, home_dir, NULL);
  if (home == NULL) return -11;
  setenv("POORIA_MOBILE_HOME", home, 1);
  (*env)->ReleaseStringUTFChars(env, home_dir, home);

  jsize len = (*env)->GetArrayLength(env, pbc);
  if (len <= 0) return -12;
  unsigned char *buf = (unsigned char *)malloc((size_t)len);
  if (buf == NULL) return -13;
  (*env)->GetByteArrayRegion(env, pbc, 0, len, (jbyte *)buf);

  char *err = NULL;
  int rc = por_mobile_run_pbc(buf, (size_t)len, &err);
  free(buf);
  if (err != NULL) {
    /* POORIA writes its uncaught-error trace to stderr (logcat on
     * Android); this line identifies the embed-level failure there too. */
    __android_log_print(2 /* ANDROID_LOG_ERROR */, "PooriaVM",
                        "nativeRun failed rc=%d: %s", rc, err);
    free(err);
  }
  return rc;
}

JNIEXPORT jstring JNICALL
Java_com_pooria_mobile_PooriaRuntime_nativeVmVersion(JNIEnv *env, jobject thiz) {
  (void)thiz;
  return (*env)->NewStringUTF(env, POR_VERSION);
}
