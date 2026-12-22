package com.astroid.android.data

import android.content.Context
import androidx.datastore.preferences.core.*
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.dataStore by preferencesDataStore(name = "astro_id_settings")

data class UserSettings(
    val serverUrl: String = "http://192.168.1.100:8765",
    val defaultSite: String = "",
    val defaultOffset: String = "+0m",
    val nightVisionRed: Boolean = false,
    val minConfidence: Int = 65
)

class SettingsStore(private val context: Context) {

    private object Keys {
        val SERVER_URL = stringPreferencesKey("server_url")
        val DEFAULT_SITE = stringPreferencesKey("default_site")
        val DEFAULT_OFFSET = stringPreferencesKey("default_offset")
        val NIGHT_VISION_RED = booleanPreferencesKey("night_vision_red")
        val MIN_CONFIDENCE = intPreferencesKey("min_confidence")
    }

    val settingsFlow: Flow<UserSettings> = context.dataStore.data.map { prefs ->
        UserSettings(
            serverUrl = prefs[Keys.SERVER_URL] ?: "http://192.168.1.100:8765",
            defaultSite = prefs[Keys.DEFAULT_SITE] ?: "",
            defaultOffset = prefs[Keys.DEFAULT_OFFSET] ?: "+0m",
            nightVisionRed = prefs[Keys.NIGHT_VISION_RED] ?: false,
            minConfidence = prefs[Keys.MIN_CONFIDENCE] ?: 65
        )
    }

    suspend fun saveServerUrl(url: String) {
        context.dataStore.edit { it[Keys.SERVER_URL] = url.trim() }
    }

    suspend fun saveDefaultSite(site: String) {
        context.dataStore.edit { it[Keys.DEFAULT_SITE] = site.trim() }
    }

    suspend fun saveDefaultOffset(offset: String) {
        context.dataStore.edit { it[Keys.DEFAULT_OFFSET] = offset.trim() }
    }

    suspend fun setNightVisionRed(enabled: Boolean) {
        context.dataStore.edit { it[Keys.NIGHT_VISION_RED] = enabled }
    }

    suspend fun saveMinConfidence(value: Int) {
        context.dataStore.edit { it[Keys.MIN_CONFIDENCE] = value.coerceIn(0, 100) }
    }
}
