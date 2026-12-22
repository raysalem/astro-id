package com.astroid.android.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

enum class SolveMode {
    SKY_SOLVE, // astro-id solve
    MOON       // astro-id moon
}

enum class ObjectGroup {
    CONSTELLATIONS,
    DEEP_SKY,
    SOLAR_SYSTEM,
    ASTERISMS,
    STARS
}

@Serializable
data class AstroObject(
    val id: String = "",
    val name: String,
    val group: String = "star",
    val confidence: Int = 100,
    val subtitle: String? = null
)

@Serializable
data class FrameGrade(
    val verdict: String = "review", // keep / review / reject
    @SerialName("focus_score") val focusScore: Double? = null,
    @SerialName("trailing_px") val trailingPx: Double? = null,
    @SerialName("star_count") val starCount: Int? = null
)

@Serializable
data class SolveResponse(
    val status: String = "ok",
    @SerialName("annotated_image_url") val annotatedImageUrl: String? = null,
    @SerialName("solve_time_sec") val solveTimeSec: Double? = null,
    val grade: FrameGrade? = null,
    val objects: List<AstroObject> = emptyList(),
    val error: String? = null
)

@Serializable
data class BridgeHealthResponse(
    val status: String = "error",
    val details: String? = null
)

object AstroFilter {
    fun mapGroup(raw: String): ObjectGroup = when (raw.trim().lowercase()) {
        "constellation", "constellations" -> ObjectGroup.CONSTELLATIONS
        "messier", "ngc", "ic", "messier_ngc_ic", "dso", "deep_sky", "galaxy", "nebula", "cluster" -> ObjectGroup.DEEP_SKY
        "planet", "planets", "moon", "sun", "solar_system", "lunar" -> ObjectGroup.SOLAR_SYSTEM
        "asterism", "asterisms" -> ObjectGroup.ASTERISMS
        else -> ObjectGroup.STARS
    }

    fun filterObjects(
        objects: List<AstroObject>,
        minConfidence: Int,
        enabledGroups: Set<ObjectGroup>,
        query: String
    ): List<AstroObject> {
        val q = query.trim().lowercase()
        return objects
            .filter { obj ->
                obj.confidence >= minConfidence &&
                    mapGroup(obj.group) in enabledGroups &&
                    (q.isEmpty() || obj.name.lowercase().contains(q) || obj.subtitle?.lowercase()?.contains(q) == true)
            }
            .sortedByDescending { it.confidence }
    }
}
