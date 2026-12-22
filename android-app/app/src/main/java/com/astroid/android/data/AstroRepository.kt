package com.astroid.android.data

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.core.content.FileProvider
import androidx.exifinterface.media.ExifInterface
import com.astroid.android.model.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.File
import java.util.concurrent.TimeUnit

data class PhotoExifInfo(
    val timestampIso: String?,
    val latitude: Double?,
    val longitude: Double?
)

class AstroRepository(private val context: Context) {

    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(180, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .build()

    private val json = Json {
        ignoreUnknownKeys = true
        isLenient = true
    }

    fun createCameraCaptureUri(): Uri {
        val dir = File(context.cacheDir, "captures").apply { mkdirs() }
        val file = File(dir, "sky_${System.currentTimeMillis()}.jpg")
        return FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", file)
    }

    fun readExif(uri: Uri): PhotoExifInfo {
        return try {
            context.contentResolver.openInputStream(uri)?.use { stream ->
                val exif = ExifInterface(stream)
                val latLong = exif.latLong
                val rawDate = exif.getAttribute(ExifInterface.TAG_DATETIME_ORIGINAL)
                    ?: exif.getAttribute(ExifInterface.TAG_DATETIME)
                val isoDate = rawDate
                    ?.replaceFirst(":", "-")
                    ?.replaceFirst(":", "-")
                    ?.replace(" ", "T")
                    ?.let { if (it.endsWith("Z")) it else "${it}Z" }
                PhotoExifInfo(
                    timestampIso = isoDate,
                    latitude = latLong?.getOrNull(0),
                    longitude = latLong?.getOrNull(1)
                )
            } ?: PhotoExifInfo(null, null, null)
        } catch (_: Exception) {
            PhotoExifInfo(null, null, null)
        }
    }

    suspend fun checkBridgeHealth(serverBaseUrl: String): Result<BridgeHealthResponse> =
        withContext(Dispatchers.IO) {
            try {
                val url = serverBaseUrl.trimEnd('/') + "/api/health"
                val req = Request.Builder().url(url).get().build()
                client.newCall(req).execute().use { res ->
                    val body = res.body?.string().orEmpty()
                    if (!res.isSuccessful) {
                        return@withContext Result.failure(RuntimeException("HTTP ${res.code}"))
                    }
                    Result.success(json.decodeFromString(BridgeHealthResponse.serializer(), body))
                }
            } catch (e: Exception) {
                Result.failure(e)
            }
        }

    suspend fun solvePhoto(
        serverBaseUrl: String,
        photoUri: Uri,
        mode: SolveMode,
        siteLatLon: String,
        clockOffset: String,
        captureTimeIso: String
    ): Result<SolveResponse> = withContext(Dispatchers.IO) {
        try {
            val bytes = context.contentResolver.openInputStream(photoUri)?.use { it.readBytes() }
                ?: return@withContext Result.failure(IllegalStateException("Could not open selected image"))

            val endpoint = if (mode == SolveMode.MOON) "/api/moon" else "/api/solve"
            val url = serverBaseUrl.trimEnd('/') + endpoint

            val mimeType = context.contentResolver.getType(photoUri) ?: "image/jpeg"
            val ext = when {
                mimeType.contains("dng", true) -> "dng"
                mimeType.contains("png", true) -> "png"
                else -> "jpg"
            }

            val body = MultipartBody.Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart(
                    "file",
                    "sky_photo.$ext",
                    bytes.toRequestBody(mimeType.toMediaType())
                ).apply {
                    if (siteLatLon.isNotBlank()) addFormDataPart("site", siteLatLon.trim())
                    if (clockOffset.isNotBlank() && mode == SolveMode.SKY_SOLVE) {
                        addFormDataPart("offset", clockOffset.trim())
                    }
                    if (captureTimeIso.isNotBlank() && mode == SolveMode.MOON) {
                        addFormDataPart("time", captureTimeIso.trim())
                    }
                }
                .build()

            val request = Request.Builder().url(url).post(body).build()
            client.newCall(request).execute().use { res ->
                val payload = res.body?.string().orEmpty()
                if (!res.isSuccessful) {
                    return@withContext Result.failure(RuntimeException("HTTP ${res.code}: $payload"))
                }
                val parsed = json.decodeFromString(SolveResponse.serializer(), payload)
                if (parsed.status == "error") {
                    Result.failure(RuntimeException(parsed.error ?: "Solve failed"))
                } else {
                    Result.success(parsed)
                }
            }
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    /** Offline parser for local .astro.json or astro-id-results.json files */
    suspend fun importLocalJson(uri: Uri): Result<SolveResponse> = withContext(Dispatchers.IO) {
        try {
            val rawText = context.contentResolver.openInputStream(uri)?.bufferedReader()?.use { it.readText() }
                ?: return@withContext Result.failure(IllegalStateException("Unable to read JSON file"))
            val root = json.parseToJsonElement(rawText)
            val entry = when (root) {
                is JsonArray -> root.firstOrNull()?.jsonObject ?: JsonObject(emptyMap())
                is JsonObject -> root["results"]?.let {
                    if (it is JsonArray) it.firstOrNull()?.jsonObject else null
                } ?: root
                else -> JsonObject(emptyMap())
            }
            Result.success(normalizeDynamicJson(entry))
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    private fun normalizeDynamicJson(obj: JsonObject): SolveResponse {
        val rawList = (obj["objects"] ?: obj["detections"] ?: obj["labels"] ?: obj["items"]) as? JsonArray
        val parsedObjects = rawList?.mapIndexedNotNull { idx, elem ->
            val item = elem as? JsonObject ?: return@mapIndexedNotNull null
            val name = (item["name"] ?: item["label"] ?: item["id"])?.jsonPrimitive?.contentOrNull
                ?: return@mapIndexedNotNull null
            val group = (item["group"] ?: item["category"] ?: item["type"])?.jsonPrimitive?.contentOrNull
                ?: "star"
            val conf = (item["confidence"] ?: item["score"])?.jsonPrimitive?.doubleOrNull
                ?.let { if (it <= 1.0) (it * 100).toInt() else it.toInt() } ?: 100
            AstroObject(id = "obj_$idx", name = name, group = group, confidence = conf.coerceIn(0, 100))
        }.orEmpty()

        val gradeObj = (obj["grade"] ?: obj["quality"]) as? JsonObject
        val grade = gradeObj?.let { g ->
            FrameGrade(
                verdict = (g["verdict"] ?: g["suggestion"] ?: g["decision"])?.jsonPrimitive?.contentOrNull ?: "review",
                focusScore = (g["focus_score"] ?: g["focus"])?.jsonPrimitive?.doubleOrNull,
                trailingPx = (g["trailing_px"] ?: g["trailing"])?.jsonPrimitive?.doubleOrNull,
                starCount = (g["star_count"] ?: g["stars"])?.jsonPrimitive?.intOrNull
            )
        }
        return SolveResponse(status = "ok", grade = grade, objects = parsedObjects)
    }

    suspend fun downloadAndSaveToGallery(imageUrl: String): Result<Uri> = withContext(Dispatchers.IO) {
        try {
            val req = Request.Builder().url(imageUrl).get().build()
            val bytes = client.newCall(req).execute().use { res ->
                if (!res.isSuccessful) throw RuntimeException("HTTP ${res.code}")
                res.body?.bytes() ?: throw IllegalStateException("Empty image")
            }

            val filename = "astro_id_${System.currentTimeMillis()}.jpg"
            val values = ContentValues().apply {
                put(MediaStore.Images.Media.DISPLAY_NAME, filename)
                put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg")
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    put(MediaStore.Images.Media.RELATIVE_PATH, "${Environment.DIRECTORY_PICTURES}/astro-id")
                    put(MediaStore.Images.Media.IS_PENDING, 1)
                }
            }

            val resolver = context.contentResolver
            val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
                ?: return@withContext Result.failure(IllegalStateException("MediaStore insert failed"))

            resolver.openOutputStream(uri)?.use { it.write(bytes) }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                values.clear()
                values.put(MediaStore.Images.Media.IS_PENDING, 0)
                resolver.update(uri, values, null, null)
            }
            Result.success(uri)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun downloadForSharing(imageUrl: String): Result<Uri> = withContext(Dispatchers.IO) {
        try {
            val req = Request.Builder().url(imageUrl).get().build()
            val bytes = client.newCall(req).execute().use { res ->
                if (!res.isSuccessful) throw RuntimeException("HTTP ${res.code}")
                res.body?.bytes() ?: throw IllegalStateException("Empty image")
            }
            val dir = File(context.cacheDir, "exports").apply { mkdirs() }
            val out = File(dir, "astro_id_share_${System.currentTimeMillis()}.jpg")
            out.writeBytes(bytes)
            Result.success(FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", out))
        } catch (e: Exception) {
            Result.failure(e)
        }
    }
}
