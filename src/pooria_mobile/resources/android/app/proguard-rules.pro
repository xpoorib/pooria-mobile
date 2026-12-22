# POORIA Mobile release rules.
# Minification is disabled by default in the template build (safer for the
# JNI entry points and reflection-free framework code). If you enable
# isMinifyEnabled, keep the native methods reachable:
-keepclasseswithmembernames class com.pooria.mobile.PooriaRuntime {
    native <methods>;
}
