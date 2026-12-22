package com.astroid.android

import com.astroid.android.model.AstroFilter
import com.astroid.android.model.AstroObject
import com.astroid.android.model.ObjectGroup
import org.junit.Assert.assertEquals
import org.junit.Test

class AstroFilteringTest {

    @Test
    fun filtersByConfidenceGroupAndQuery() {
        val sample = listOf(
            AstroObject("1", "Orion", "constellation", 95),
            AstroObject("2", "M31 Andromeda", "messier", 82),
            AstroObject("3", "Jupiter", "planet", 99),
            AstroObject("4", "Betelgeuse", "star", 60)
        )

        val result = AstroFilter.filterObjects(
            objects = sample,
            minConfidence = 80,
            enabledGroups = setOf(ObjectGroup.CONSTELLATIONS, ObjectGroup.DEEP_SKY, ObjectGroup.SOLAR_SYSTEM),
            query = ""
        )

        assertEquals(listOf("Jupiter", "Orion", "M31 Andromeda"), result.map { it.name })
    }
}
