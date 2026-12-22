package com.astroid.android.ui

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.astroid.android.data.AstroRepository
import com.astroid.android.data.SettingsStore
import com.astroid.android.model.*
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch

data class AstroUiState(
    val selectedUri: Uri? = null,
    val mode: SolveMode = SolveMode.SKY_SOLVE,
    val serverUrl: String = "http://192.168.1.100:8765",
    val siteLatLon: String = "",
    val clockOffset: String = "+0m",
    val captureTimeIso: String = "",
    val nightVisionRed: Boolean = false,
    val minConfidence: Int = 65,
    val searchQuery: String = "",
    val enabledGroups: Set<ObjectGroup> = setOf(
        ObjectGroup.CONSTELLATIONS,
        ObjectGroup.DEEP_SKY,
        ObjectGroup.SOLAR_SYSTEM,
        ObjectGroup.ASTERISMS
    ),
    val showAnnotated: Boolean = true,
    val isLoading: Boolean = false,
    val solveResult: SolveResponse? = null,
    val errorMessage: String? = null,
    val infoMessage: String? = null,
    val bridgeHealthOk: Boolean? = null
) {
    val fullAnnotatedUrl: String?
        get() = solveResult?.annotatedImageUrl?.let { path ->
            if (path.startsWith("http")) path else serverUrl.trimEnd('/') + path
        }

    val filteredObjects: List<AstroObject>
        get() = AstroFilter.filterObjects(
            objects = solveResult?.objects.orEmpty(),
            minConfidence = minConfidence,
            enabledGroups = enabledGroups,
            query = searchQuery
        )
}

class AstroViewModel(application: Application) : AndroidViewModel(application) {

    private val repo = AstroRepository(application)
    private val settingsStore = SettingsStore(application)

    private val _state = MutableStateFlow(AstroUiState())
    val state: StateFlow<AstroUiState> = _state.asStateFlow()

    init {
        viewModelScope.launch {
            settingsStore.settingsFlow.collect { s ->
                _state.update { curr ->
                    curr.copy(
                        serverUrl = s.serverUrl,
                        siteLatLon = curr.siteLatLon.ifBlank { s.defaultSite },
                        clockOffset = if (curr.clockOffset == "+0m" && s.defaultOffset.isNotBlank()) s.defaultOffset else curr.clockOffset,
                        nightVisionRed = s.nightVisionRed,
                        minConfidence = s.minConfidence
                    )
                }
            }
        }
    }

    fun createCameraUri(): Uri = repo.createCameraCaptureUri()

    fun onPhotoSelected(uri: Uri) {
        val exif = repo.readExif(uri)
        _state.update { curr ->
            val exifSite = if (exif.latitude != null && exif.longitude != null) {
                "${"%.4f".format(exif.latitude)},${"%.4f".format(exif.longitude)}"
            } else curr.siteLatLon
            curr.copy(
                selectedUri = uri,
                siteLatLon = exifSite,
                captureTimeIso = exif.timestampIso ?: curr.captureTimeIso,
                solveResult = null,
                errorMessage = null,
                infoMessage = null,
                showAnnotated = true
            )
        }
    }

    fun setMode(mode: SolveMode) = _state.update { it.copy(mode = mode) }
    fun setSite(site: String) {
        _state.update { it.copy(siteLatLon = site) }
        viewModelScope.launch { settingsStore.saveDefaultSite(site) }
    }
    fun setOffset(offset: String) {
        _state.update { it.copy(clockOffset = offset) }
        viewModelScope.launch { settingsStore.saveDefaultOffset(offset) }
    }
    fun setCaptureTime(time: String) = _state.update { it.copy(captureTimeIso = time) }
    fun setSearchQuery(q: String) = _state.update { it.copy(searchQuery = q) }
    fun setShowAnnotated(show: Boolean) = _state.update { it.copy(showAnnotated = show) }
    fun clearMessages() = _state.update { it.copy(errorMessage = null, infoMessage = null) }

    fun setMinConfidence(value: Int) {
        _state.update { it.copy(minConfidence = value) }
        viewModelScope.launch { settingsStore.saveMinConfidence(value) }
    }

    fun toggleGroup(group: ObjectGroup) {
        _state.update { curr ->
            val next = if (group in curr.enabledGroups) curr.enabledGroups - group else curr.enabledGroups + group
            curr.copy(enabledGroups = next)
        }
    }

    fun toggleNightVision() {
        val next = !_state.value.nightVisionRed
        _state.update { it.copy(nightVisionRed = next) }
        viewModelScope.launch { settingsStore.setNightVisionRed(next) }
    }

    fun saveServerUrl(url: String) {
        _state.update { it.copy(serverUrl = url.trim(), bridgeHealthOk = null) }
        viewModelScope.launch { settingsStore.saveServerUrl(url) }
    }

    fun testConnection() {
        viewModelScope.launch {
            val res = repo.checkBridgeHealth(_state.value.serverUrl)
            _state.update {
                it.copy(bridgeHealthOk = res.isSuccess && res.getOrNull()?.status == "ok")
            }
        }
    }

    fun solve() {
        val curr = _state.value
        val uri = curr.selectedUri ?: return
        _state.update { it.copy(isLoading = true, errorMessage = null, infoMessage = null) }
        viewModelScope.launch {
            val result = repo.solvePhoto(
                serverBaseUrl = curr.serverUrl,
                photoUri = uri,
                mode = curr.mode,
                siteLatLon = curr.siteLatLon,
                clockOffset = curr.clockOffset,
                captureTimeIso = curr.captureTimeIso
            )
            result.onSuccess { resp ->
                _state.update { it.copy(isLoading = false, solveResult = resp, showAnnotated = true) }
            }.onFailure { err ->
                _state.update { it.copy(isLoading = false, errorMessage = err.localizedMessage ?: "Unknown error") }
            }
        }
    }

    fun importOfflineJson(uri: Uri) {
        viewModelScope.launch {
            repo.importLocalJson(uri)
                .onSuccess { resp ->
                    _state.update { it.copy(solveResult = resp, errorMessage = null) }
                }
                .onFailure { err ->
                    _state.update { it.copy(errorMessage = err.localizedMessage ?: "Invalid JSON") }
                }
        }
    }

    fun saveAnnotatedToGallery(successMessage: String) {
        val url = _state.value.fullAnnotatedUrl ?: return
        viewModelScope.launch {
            repo.downloadAndSaveToGallery(url)
                .onSuccess { _state.update { it.copy(infoMessage = successMessage) } }
                .onFailure { err -> _state.update { it.copy(errorMessage = err.localizedMessage) } }
        }
    }

    fun prepareShareUri(onReady: (Uri) -> Unit) {
        val url = _state.value.fullAnnotatedUrl ?: return
        viewModelScope.launch {
            repo.downloadForSharing(url)
                .onSuccess(onReady)
                .onFailure { err -> _state.update { it.copy(errorMessage = err.localizedMessage) } }
        }
    }
}
