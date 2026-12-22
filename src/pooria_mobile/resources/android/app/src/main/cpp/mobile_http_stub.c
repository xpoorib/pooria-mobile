/* mobile_http_stub.c - Android replacement for upstream src/http.c.
 *
 * Upstream POORIA performs HTTP through the system `curl` binary
 * (fork+exec). Android apps have no curl in PATH and fork+exec of
 * external binaries is not available to sandboxed apps, so this stub
 * implements the same http.h interface honestly:
 *   - file:// URLs and plain local paths are read directly (200);
 *   - http(s):// fails with a clear error directing apps to the
 *     POORIA Mobile host HTTP bridge (the `http.request` effect,
 *     implemented in Kotlin with HttpURLConnection).
 * This is linked only into the Android build; desktop builds use the
 * upstream http.c unchanged. */
#include "http.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int http_is_local(const char *url) {
  if (!url) return 0;
  if (strncmp(url, "file://", 7) == 0) return 1;
  return url[0] == '/';
}

const char *http_local_path(const char *url) {
  if (url && strncmp(url, "file://", 7) == 0) return url + 7;
  return url;
}

int http_curl_available(void) { return 0; }

static void http_set_error(char *err, size_t errsz, const char *msg) {
  if (err && errsz > 0) snprintf(err, errsz, "%s", msg);
}

static int http_read_local_file(const char *path, uint8_t **out,
                                size_t *out_len, char *err, size_t errsz) {
  FILE *f = fopen(path, "rb");
  if (!f) {
    http_set_error(err, errsz, "cannot open local file");
    return 1;
  }
  size_t cap = 8192, total = 0;
  uint8_t *buf = (uint8_t *)malloc(cap);
  if (!buf) { fclose(f); http_set_error(err, errsz, "out of memory"); return 1; }
  for (;;) {
    if (total == cap) {
      cap *= 2;
      uint8_t *grown = (uint8_t *)realloc(buf, cap);
      if (!grown) { free(buf); fclose(f); http_set_error(err, errsz, "out of memory"); return 1; }
      buf = grown;
    }
    size_t r = fread(buf + total, 1, cap - total, f);
    if (r == 0) break;
    total += r;
  }
  fclose(f);
  *out = buf;
  *out_len = total;
  return 0;
}

int http_fetch(const char *url, const char *dest_path, const HttpOpts *opts,
               char *err, size_t errsz) {
  (void)opts;
  if (!http_is_local(url)) {
    http_set_error(err, errsz,
        "http(s) requires the POORIA Mobile host HTTP bridge on Android "
        "(effect http.request); curl is unavailable in Android apps");
    return 1;
  }
  uint8_t *data = NULL;
  size_t len = 0;
  int rc = http_read_local_file(http_local_path(url), &data, &len, err, errsz);
  if (rc != 0) return rc;
  FILE *f = fopen(dest_path, "wb");
  if (!f) {
    free(data);
    http_set_error(err, errsz, "cannot write destination file");
    return 1;
  }
  if (len > 0 && fwrite(data, 1, len, f) != len) {
    fclose(f);
    free(data);
    http_set_error(err, errsz, "short write on destination file");
    return 1;
  }
  fclose(f);
  free(data);
  return 0;
}

int http_fetch_mem(const char *url, uint8_t **out, size_t *out_len,
                   const HttpOpts *opts, char *err, size_t errsz) {
  (void)opts;
  if (!http_is_local(url)) {
    http_set_error(err, errsz,
        "http(s) requires the POORIA Mobile host HTTP bridge on Android "
        "(effect http.request); curl is unavailable in Android apps");
    return 1;
  }
  return http_read_local_file(http_local_path(url), out, out_len, err, errsz);
}

int http_request_mem(const char *method, const char *url,
                     const char *const *headers, int nheaders,
                     const char *body, size_t body_len,
                     const HttpOpts *opts, int *out_status, char **out_hdrs,
                     uint8_t **out, size_t *out_len, char *err, size_t errsz) {
  (void)method; (void)headers; (void)nheaders;
  (void)body; (void)body_len; (void)opts;
  if (!http_is_local(url)) {
    http_set_error(err, errsz,
        "http(s) requires the POORIA Mobile host HTTP bridge on Android "
        "(effect http.request, see Mobile.fx_http); curl is unavailable "
        "in Android apps");
    return 1;
  }
  if (out_status) *out_status = 200;
  if (out_hdrs) {
    *out_hdrs = (char *)malloc(1);
    if (*out_hdrs) (*out_hdrs)[0] = '\0';
  }
  return http_read_local_file(http_local_path(url), out, out_len, err, errsz);
}
