/* por_mobile.c - see por_mobile.h. Compiled both into libpooria.so for
 * Android (via jni_bridge.c) and into the desktop test runner
 * (runtime/native/por_runner.c), so the exact code path that runs on
 * device is exercised on every CI host build. */
#include "por_mobile.h"

#include "bc.h"
#include "vm.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int por_mobile_run_pbc(const unsigned char *pbc, size_t pbc_len, char **err_out) {
  if (err_out) *err_out = NULL;
  if (!pbc || pbc_len == 0) {
    if (err_out) *err_out = por_strdup("empty bytecode image");
    return -1;
  }
  char *err = NULL;
  Image *im = pbc_load(pbc, pbc_len, &err);
  if (!im) {
    if (err_out) *err_out = err ? err : por_strdup("bytecode load failed");
    else free(err);
    return -1;
  }
  VM *vm = vm_create(im, &err);
  if (!vm) {
    if (err_out) *err_out = err ? err : por_strdup("vm creation failed");
    else free(err);
    image_free(im);
    return -1;
  }
  int rc = vm_run_program(vm, &err);
  if (rc != 0) {
    if (err_out) *err_out = err ? err : por_strdup("runtime error");
    else free(err);
    vm_destroy(vm);
    image_free(im);
    return -2;
  }
  vm_destroy(vm);
  image_free(im);
  return 0;
}

int por_mobile_run_pbc_file(const char *path, char **err_out) {
  if (err_out) *err_out = NULL;
  FILE *f = fopen(path, "rb");
  if (!f) {
    if (err_out) {
      char buf[1024];
      snprintf(buf, sizeof(buf), "cannot open bytecode file: %s", path);
      *err_out = por_strdup(buf);
    }
    return -3;
  }
  if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return -3; }
  long n = ftell(f);
  if (n <= 0 || fseek(f, 0, SEEK_SET) != 0) { fclose(f); return -3; }
  unsigned char *buf = (unsigned char *)malloc((size_t)n);
  if (!buf) { fclose(f); return -3; }
  size_t got = fread(buf, 1, (size_t)n, f);
  fclose(f);
  if (got != (size_t)n) {
    free(buf);
    if (err_out) *err_out = por_strdup("short read on bytecode file");
    return -3;
  }
  int rc = por_mobile_run_pbc(buf, (size_t)n, err_out);
  free(buf);
  return rc;
}
