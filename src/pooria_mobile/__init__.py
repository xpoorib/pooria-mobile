"""POORIA Mobile - build Android apps in the POORIA language.

The CLI in this package (`pooria-mobile`) scaffolds projects, compiles
POORIA source to verified bytecode (.pbc) with the stock `por` compiler,
runs apps in a desktop simulator, and builds installable Android APK/AAB
artifacts containing the real POORIA VM (libpooria.so, arm64-v8a primary).
"""

__version__ = "0.1.0"

# Pinned upstream runtime. The Android build fetches xpoorib/pooria-language
# at exactly this commit (instead of vendoring a copy), and host builds use
# it to produce the `por` compiler binary. Bump deliberately, with tests.
POORIA_LANGUAGE_REPO = "https://github.com/xpoorib/pooria-language"
POORIA_LANGUAGE_COMMIT = "b52ee819d0db11346a1edef8ec707cb721896152"
POORIA_VERSION = "0.1.0"
