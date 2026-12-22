plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

// Version id (owner rule): name-X.Y.Z-sha, "+" after the sha when the tree has uncommitted changes.
val appSemver = "0.1.0"
val gitSha: String = runCatching {
    val sha = providers.exec { commandLine("git", "rev-parse", "--short=7", "HEAD") }.standardOutput.asText.get().trim()
    val dirty = providers.exec { commandLine("git", "status", "--porcelain") }.standardOutput.asText.get().isNotBlank()
    sha + if (dirty) "+" else ""
}.getOrDefault("nogit")
val versionId = "astro-id-android-$appSemver-$gitSha"

android {
    namespace = "com.astroid.android"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.astroid.android"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = appSemver
        buildConfigField("String", "VERSION_ID", "\"$versionId\"")
        resourceConfigurations += listOf("en", "fr", "es", "it", "de")
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    androidResources {
        generateLocaleConfig = false  // hand-written res/xml/locales_config.xml (9 languages) is the list
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.material3)
    implementation(libs.androidx.material3.windowsize)
    implementation(libs.androidx.material.icons)
    implementation(libs.androidx.exifinterface)
    implementation(libs.androidx.datastore.preferences)
    implementation(libs.okhttp)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.coil.compose)
    implementation(libs.coil.network.okhttp)
    implementation(libs.play.services.location)

    testImplementation(libs.junit)
}
