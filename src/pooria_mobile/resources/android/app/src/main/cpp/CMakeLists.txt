# POORIA Mobile runtime library (libpooria.so).
#
# The POORIA VM core is NOT vendored into this repository: it is fetched at
# build time from xpoorib/pooria-language at a pinned commit (see
# scripts/fetch-pooria.py) and injected here as POORIA_SRC. This keeps one
# source of truth for the language runtime and avoids reviewing/committing
# signing- or licence-sensitive copies. Resolution order for POORIA_SRC:
#   1. -DPOORIA_SRC=... (the pooria-mobile CLI passes -Ppooria.src=<path>)
#   2. $ENV{POORIA_SRC}
#   3. <project>/third_party/pooria-language (default fetch location)
cmake_minimum_required(VERSION 3.22.1)
project(pooria_mobile C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

if(NOT POORIA_SRC)
  if(DEFINED ENV{POORIA_SRC})
    set(POORIA_SRC "$ENV{POORIA_SRC}")
  else()
    get_filename_component(POORIA_SRC_DEFAULT
      "${CMAKE_CURRENT_SOURCE_DIR}/../../../../third_party/pooria-language"
      ABSOLUTE)
    set(POORIA_SRC "${POORIA_SRC_DEFAULT}")
  endif()
endif()

if(NOT EXISTS "${POORIA_SRC}/src/vm.c")
  message(FATAL_ERROR
    "POORIA runtime sources not found at '${POORIA_SRC}'. "
    "Fetch them with: python3 scripts/fetch-pooria.py "
    "(or set POORIA_SRC / pass -Ppooria.src=<path>). Pinned commit: "
    "b52ee819d0db11346a1edef8ec707cb721896152")
endif()

# Device-minimal VM core: bytecode loader/verifier + VM + natives that run
# without a desktop OS. The package manager, compiler and the curl-based
# HTTP transport (src/http.c) are excluded: package management happens at
# build time on the host, and HTTP on Android goes through the Kotlin host
# bridge (see mobile_http_stub.c).
set(POORIA_CORE_SOURCES
  ${POORIA_SRC}/src/common.c
  ${POORIA_SRC}/src/bc.c
  ${POORIA_SRC}/src/format.c
  ${POORIA_SRC}/src/verify.c
  ${POORIA_SRC}/src/value.c
  ${POORIA_SRC}/src/gc.c
  ${POORIA_SRC}/src/vm.c
  ${POORIA_SRC}/src/natives.c
  ${POORIA_SRC}/src/net.c
  ${POORIA_SRC}/src/binio.c
  ${POORIA_SRC}/src/json.c
  ${POORIA_SRC}/src/fs.c
)

add_library(pooria SHARED
  jni_bridge.c
  por_mobile.c
  mobile_http_stub.c
  ${POORIA_CORE_SOURCES}
)

target_include_directories(pooria PRIVATE
  ${POORIA_SRC}/src
  ${CMAKE_CURRENT_SOURCE_DIR}
)

target_compile_options(pooria PRIVATE
  -O2 -Wall -Wno-unused-parameter -Wno-unused-function
)

target_link_libraries(pooria log m)
