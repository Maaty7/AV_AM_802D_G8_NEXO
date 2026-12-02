import java.io.FileInputStream
import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    id("com.google.devtools.ksp")
}

/**
 * IP del backend de desarrollo — nunca hardcodeada en el código ni en un
 * recurso versionado. Se lee de local.properties (que ya está en
 * .gitignore, igual que sdk.dir), con un valor por defecto si la clave no
 * está, para que el proyecto siga compilando en un checkout nuevo.
 */
val localProperties = Properties().apply {
    val archivo = rootProject.file("local.properties")
    if (archivo.exists()) {
        FileInputStream(archivo).use { load(it) }
    }
}
val backendIpDebug: String = localProperties.getProperty("nexo.backend.ip", "127.0.0.1").trim()

/**
 * URL base completa del backend (p. ej. el túnel HTTPS de ngrok), también
 * desde local.properties: nexo.backend.url=https://<dominio>. Si está, tiene
 * prioridad sobre nexo.backend.ip y solo se acepta HTTPS — con ella la build
 * de debug no permite ningún tráfico sin cifrar.
 */
val backendUrlDebug: String? = localProperties.getProperty("nexo.backend.url")
    ?.trim()
    ?.takeIf { it.isNotEmpty() }
    ?.let { url ->
        require(url.startsWith("https://", ignoreCase = true)) {
            "nexo.backend.url en local.properties debe empezar con https:// (se recibió \"$url\")."
        }
        if (url.endsWith("/")) url else "$url/"
    }

/** BASE_URL de debug: la URL completa si se configuró; si no, HTTP hacia la IP local. */
val baseUrlDebug: String = backendUrlDebug ?: "http://$backendIpDebug:8000/"

/** Host al que se permite HTTP sin cifrar en debug: ninguno si se usa nexo.backend.url. */
val hostSinCifrarDebug: String = if (backendUrlDebug != null) "" else backendIpDebug

/** Genera res/xml/network_security_config.xml para debug con la IP leída arriba — nunca un archivo estático versionado. */
abstract class GenerarNetworkSecurityConfigTask : DefaultTask() {
    /** Host con HTTP sin cifrar permitido; vacío = ninguno (solo HTTPS). */
    @get:Input
    abstract val ip: Property<String>

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun generar() {
        val carpetaXml = outputDir.get().asFile.resolve("xml")
        carpetaXml.mkdirs()
        val host = ip.get()
        val contenido = if (host.isEmpty()) {
            """
            <?xml version="1.0" encoding="utf-8"?>
            <network-security-config>
                <base-config cleartextTrafficPermitted="false" />
            </network-security-config>
            """.trimIndent()
        } else {
            """
            <?xml version="1.0" encoding="utf-8"?>
            <network-security-config>
                <base-config cleartextTrafficPermitted="false" />
                <domain-config cleartextTrafficPermitted="true">
                    <domain includeSubdomains="false">$host</domain>
                </domain-config>
            </network-security-config>
            """.trimIndent()
        }
        carpetaXml.resolve("network_security_config.xml").writeText(contenido)
    }
}

android {
    namespace = "cl.duoc.nexo"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "cl.duoc.nexo"
        minSdk = 26
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    buildTypes {
        debug {
            // Viene de local.properties — ver más arriba. Con
            // nexo.backend.url (túnel HTTPS) se usa esa URL y no se permite
            // tráfico sin cifrar. Si no, se usa nexo.backend.ip: el
            // network_security_config de debug (generado por Gradle, ver
            // GenerarNetworkSecurityConfigTask) permite HTTP únicamente hacia
            // esa IP. En release no existe ese permiso: ahí solo funciona HTTPS.
            buildConfigField("String", "BASE_URL", "\"$baseUrlDebug\"")
        }
        release {
            optimization {
                enable = false
            }
            // Placeholder: no hay backend desplegado en la nube todavía. Cuando
            // exista, reemplazar por la URL HTTPS real.
            buildConfigField("String", "BASE_URL", "\"https://api.nexo.example.com/\"")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

androidComponents {
    onVariants(selector().withBuildType("debug")) { variant ->
        val nombreTarea = "generar${variant.name.replaceFirstChar { it.uppercase() }}NetworkSecurityConfig"
        val tareaGenerar = tasks.register(nombreTarea, GenerarNetworkSecurityConfigTask::class.java) {
            ip.set(hostSinCifrarDebug)
            outputDir.set(layout.buildDirectory.dir("generated/nexo/${variant.name}/res"))
        }
        variant.sources.res?.addGeneratedSourceDirectory(tareaGenerar, GenerarNetworkSecurityConfigTask::outputDir)
    }
}

ksp {
    arg("room.schemaLocation", "$projectDir/schemas")
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.material.icons.extended)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    testImplementation(libs.junit)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
    debugImplementation(libs.androidx.compose.ui.tooling)
    implementation(libs.androidx.room.runtime)
    implementation(libs.androidx.room.ktx)
    ksp(libs.androidx.room.compiler)
    implementation(libs.androidx.work.runtime.ktx)
}