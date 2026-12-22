/* por_runner.c - desktop test runner for the POORIA Mobile embed layer.
 *
 * Usage: por_runner <app.pbc>
 * Runs the bytecode with por_mobile_run_pbc_file() - the same function the
 * Android JNI bridge calls. POORIA_MOBILE_HOME is taken from the environment
 * (the tests point it at a temp directory). Exit code mirrors the embed
 * result: 0 ok, 1 load failure, 2 runtime error, 3 usage/IO error.
 * This runner is a test/development tool; end users run apps via the
 * `por` binary on desktop and via libpooria.so on Android. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "por_mobile.h"

int main(int argc, char **argv) {
  if (argc != 2) {
    fprintf(stderr, "usage: %s <app.pbc>\n", argv[0]);
    return 3;
  }
  char *err = NULL;
  int rc = por_mobile_run_pbc_file(argv[1], &err);
  if (rc != 0) {
    fprintf(stderr, "por_runner: %s\n", err ? err : "unknown error");
    free(err);
    return rc == -1 ? 1 : (rc == -2 ? 2 : 3);
  }
  return 0;
}
