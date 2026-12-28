/* por_mobile.h - shared POORIA embed entry points for POORIA Mobile.
 *
 * Uses only the public POORIA VM API (src/bc.h, src/vm.h of the pinned
 * pooria-language checkout): load verified bytecode (.pbc) and run a
 * complete program. The host protocol is file-based (see Mobile.pooria):
 * the caller writes .pooria-mobile/event.json + state.json under
 * $POORIA_MOBILE_HOME, runs the bytecode, then reads result.json. */
#ifndef POR_MOBILE_H
#define POR_MOBILE_H

#include <stddef.h>

/* Load and run one verified .pbc image held in memory.
 * Returns 0 on success, -1 on load failure, -2 on runtime error.
 * On failure, when err_out is non-NULL, *err_out is set to a malloc'd
 * message the caller must free(). */
int por_mobile_run_pbc(const unsigned char *pbc, size_t pbc_len, char **err_out);

/* Run a .pbc file from disk (desktop runner / tests). Same return codes;
 * returns -3 when the file cannot be read. */
int por_mobile_run_pbc_file(const char *path, char **err_out);

#endif /* POR_MOBILE_H */
