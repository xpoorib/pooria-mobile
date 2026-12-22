import java.util.Properties
import java.io.FileInputStream

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// POORIA runtime sources (pinned xpoorib/pooria-language checkout), injected
// by the pooria-mobile CLI as -Ppooria.src=<path> or $POORIA_SRC. When empty,
// CMake falls back to <project>/third_party/pooria-language.
val pooriaSrc: String = providers.gradleProperty("pooria.src").orNull
    ?: System.getenv("POORIA_SRC")
    ?: ""

android {
    namespace = "__APPLICATION_ID__"
    compileSdk = 35

    defaultConfig {
        applicationId = "__APPLICATION_ID__"
        minSdk = 26
        targetSdk = 35
        versionCode = __VERSION_CODE__
        versionName = "__VERSION_NAME__"

        externalNativeBuild {
            cmake {
                // POORIA runtime sources location (see CMakeLists.txt).
                arguments("-DPOORIA_SRC=$pooriaSrc")
            }
        }

        // arm64-v8a is the primary target (Android 15-era 64-bit devices);
        // armeabi-v7a and x86_64 are included for older devices/emulators.
        ndk {
            abiFilters += listOf("arm64-v8a", "armeabi-v7a", "x86_64")
        }
    }

    signingConfigs {
        create("release") {
            val keystorePropertiesFile = rootProject.file("keystore.properties")
            if (keystorePropertiesFile.exists()) {
                val props = Properties()
                FileInputStream(keystorePropertiesFile).use { props.load(it) }
                storeFile = file(props.getProperty("storeFile") ?: "")
                storePassword = props.getProperty("storePassword") ?: ""
                keyAlias = props.getProperty("keyAlias") ?: ""
                keyPassword = props.getProperty("keyPassword") ?: ""
            }
        }
    }

    buildTypes {
        getByName("release") {
            val keystorePropertiesFile = rootProject.file("keystore.properties")
            if (keystorePropertiesFile.exists()) {
                signingConfig = signingConfigs.getByName("release")
            } else {
                println(
                    "WARNING: keystore.properties not found - building an UNSIGNED " +
                        "release artifact (not publishable). See docs/RELEASE.md."
                )
            }
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
        getByName("debug") {
            // Debug builds use the standard Android debug key automatically.
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }

    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.22.1"
        }
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

dependencies {
    // Intentionally dependency-free: the host uses framework APIs only, so
    // builds need just the Android Gradle Plugin + Kotlin plugin.
}
