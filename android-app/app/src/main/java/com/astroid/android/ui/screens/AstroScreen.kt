package com.astroid.android.ui.screens

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatDelegate
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.os.LocaleListCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.astroid.android.R
import com.astroid.android.model.*
import com.astroid.android.ui.AstroUiState
import com.astroid.android.ui.AstroViewModel
import com.astroid.android.ui.components.ZoomableSkyImage
import com.google.android.gms.location.LocationServices

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AstroScreen(
    viewModel: AstroViewModel,
    isExpandedLayout: Boolean
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current

    var showLanguageMenu by remember { mutableStateOf(false) }
    var showSettingsDialog by remember { mutableStateOf(false) }
    var pendingCameraUri by remember { mutableStateOf<Uri?>(null) }

    val snackbarHostState = remember { SnackbarHostState() }
    val savedMsg = stringResource(R.string.status_saved_gallery)

    LaunchedEffect(state.infoMessage, state.errorMessage) {
        val msg = state.infoMessage ?: state.errorMessage
        if (msg != null) {
            snackbarHostState.showSnackbar(msg)
            viewModel.clearMessages()
        }
    }

    val photoPicker = rememberLauncherForActivityResult(
        ActivityResultContracts.PickVisualMedia()
    ) { uri -> if (uri != null) viewModel.onPhotoSelected(uri) }

    val cameraLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.TakePicture()
    ) { ok -> if (ok) pendingCameraUri?.let(viewModel::onPhotoSelected) }

    val jsonPicker = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri -> if (uri != null) viewModel.importOfflineJson(uri) }

    @SuppressLint("MissingPermission")
    fun fetchGpsSite() {
        val fused = LocationServices.getFusedLocationProviderClient(context)
        fused.lastLocation.addOnSuccessListener { loc ->
            if (loc != null) {
                viewModel.setSite("${"%.4f".format(loc.latitude)},${"%.4f".format(loc.longitude)}")
            }
        }
    }

    val locationPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { granted ->
        if (granted[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
            granted[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        ) {
            fetchGpsSite()
        }
    }

    fun requestGps() {
        val fine = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION)
        val coarse = ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_COARSE_LOCATION)
        if (fine == PackageManager.PERMISSION_GRANTED || coarse == PackageManager.PERMISSION_GRANTED) {
            fetchGpsSite()
        } else {
            locationPermissionLauncher.launch(
                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
            )
        }
    }

    Scaffold(
        snackbarHost = { SnackbarHost(snackbarHostState) },
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(stringResource(R.string.app_name))
                        Text(com.astroid.android.BuildConfig.VERSION_NAME, style = MaterialTheme.typography.labelSmall)
                    }
                },
                actions = {
                    IconButton(onClick = viewModel::toggleNightVision) {
                        Icon(
                            Icons.Default.NightsStay,
                            contentDescription = stringResource(R.string.cd_night_mode),
                            tint = if (state.nightVisionRed) MaterialTheme.colorScheme.primary else LocalContentColor.current
                        )
                    }
                    Box {
                        IconButton(onClick = { showLanguageMenu = true }) {
                            Icon(Icons.Default.Language, contentDescription = stringResource(R.string.cd_language))
                        }
                        DropdownMenu(expanded = showLanguageMenu, onDismissRequest = { showLanguageMenu = false }) {
                            listOf(
                                "en" to stringResource(R.string.lang_en),
                                "fr" to stringResource(R.string.lang_fr),
                                "de" to stringResource(R.string.lang_de),
                                "it" to stringResource(R.string.lang_it),
                                "es" to stringResource(R.string.lang_es),
                                "pt" to stringResource(R.string.lang_pt),
                                "zh" to stringResource(R.string.lang_zh),
                                "ja" to stringResource(R.string.lang_ja),
                                "ko" to stringResource(R.string.lang_ko)
                            ).forEach { (tag, name) ->
                                DropdownMenuItem(
                                    text = { Text(name) },
                                    onClick = {
                                        showLanguageMenu = false
                                        AppCompatDelegate.setApplicationLocales(
                                            LocaleListCompat.forLanguageTags(tag)
                                        )
                                    }
                                )
                            }
                        }
                    }
                    IconButton(onClick = { showSettingsDialog = true }) {
                        Icon(Icons.Default.Settings, contentDescription = stringResource(R.string.cd_settings))
                    }
                }
            )
        }
    ) { padding ->
        val modifier = Modifier
            .fillMaxSize()
            .padding(padding)
            .padding(14.dp)

        val onPickPhoto = {
            photoPicker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
        }
        val onTakePhoto = {
            val uri = viewModel.createCameraUri()
            pendingCameraUri = uri
            cameraLauncher.launch(uri)
        }
        val onImportJson = {
            jsonPicker.launch(arrayOf("application/json", "text/plain", "*/*"))
        }
        val onShareAnnotated = {
            viewModel.prepareShareUri { shareUri ->
                val intent = Intent(Intent.ACTION_SEND).apply {
                    type = "image/jpeg"
                    putExtra(Intent.EXTRA_STREAM, shareUri)
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                }
                context.startActivity(Intent.createChooser(intent, null))
            }
        }

        if (isExpandedLayout) {
            // Samsung Galaxy Z Fold / Tab / DeX & Pixel Tablet two-pane workspace
            Row(modifier = modifier, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                PhotoStageCard(
                    state = state,
                    onPickPhoto = onPickPhoto,
                    onTakePhoto = onTakePhoto,
                    onImportJson = onImportJson,
                    onToggleAnnotated = viewModel::setShowAnnotated,
                    onSaveGallery = { viewModel.saveAnnotatedToGallery(savedMsg) },
                    onShare = onShareAnnotated,
                    modifier = Modifier.weight(1.25f).fillMaxHeight()
                )
                LazyColumn(
                    modifier = Modifier.weight(1f).fillMaxHeight(),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    item {
                        ControlsPanel(state = state, viewModel = viewModel, onRequestGps = ::requestGps)
                    }
                    items(state.filteredObjects, key = { "${it.id}_${it.name}" }) { obj ->
                        AstroObjectRow(obj)
                    }
                }
            }
        } else {
            // Pixel & Samsung Galaxy phone layout
            LazyColumn(
                modifier = modifier,
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                item {
                    PhotoStageCard(
                        state = state,
                        onPickPhoto = onPickPhoto,
                        onTakePhoto = onTakePhoto,
                        onImportJson = onImportJson,
                        onToggleAnnotated = viewModel::setShowAnnotated,
                        onSaveGallery = { viewModel.saveAnnotatedToGallery(savedMsg) },
                        onShare = onShareAnnotated,
                        modifier = Modifier.fillMaxWidth()
                    )
                }
                item {
                    ControlsPanel(state = state, viewModel = viewModel, onRequestGps = ::requestGps)
                }
                items(state.filteredObjects, key = { "${it.id}_${it.name}" }) { obj ->
                    AstroObjectRow(obj)
                }
            }
        }
    }

    if (showSettingsDialog) {
        ServerSettingsDialog(
            currentUrl = state.serverUrl,
            nightVision = state.nightVisionRed,
            healthOk = state.bridgeHealthOk,
            onDismiss = { showSettingsDialog = false },
            onSave = { url ->
                viewModel.saveServerUrl(url)
                showSettingsDialog = false
            },
            onTest = { url ->
                viewModel.saveServerUrl(url)
                viewModel.testConnection()
            },
            onToggleNightVision = viewModel::toggleNightVision
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PhotoStageCard(
    state: AstroUiState,
    onPickPhoto: () -> Unit,
    onTakePhoto: () -> Unit,
    onImportJson: () -> Unit,
    onToggleAnnotated: (Boolean) -> Unit,
    onSaveGallery: () -> Unit,
    onShare: () -> Unit,
    modifier: Modifier = Modifier
) {
    Card(modifier = modifier) {
        Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            val activeModel: Any? = if (state.showAnnotated && state.fullAnnotatedUrl != null) {
                state.fullAnnotatedUrl
            } else {
                state.selectedUri
            }

            if (activeModel != null) {
                ZoomableSkyImage(
                    model = activeModel,
                    contentDescription = stringResource(R.string.cd_sky_photo),
                    modifier = Modifier.fillMaxWidth().height(300.dp)
                )
            } else {
                Box(
                    modifier = Modifier.fillMaxWidth().height(210.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = stringResource(R.string.empty_photo_hint),
                        style = MaterialTheme.typography.bodyMedium
                    )
                }
            }

            if (state.fullAnnotatedUrl != null && state.selectedUri != null) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    FilterChip(
                        selected = state.showAnnotated,
                        onClick = { onToggleAnnotated(true) },
                        label = { Text(stringResource(R.string.toggle_annotated)) }
                    )
                    FilterChip(
                        selected = !state.showAnnotated,
                        onClick = { onToggleAnnotated(false) },
                        label = { Text(stringResource(R.string.toggle_original)) }
                    )
                    Spacer(Modifier.weight(1f))
                    IconButton(onClick = onSaveGallery) {
                        Icon(Icons.Default.Download, contentDescription = stringResource(R.string.action_save_to_gallery))
                    }
                    IconButton(onClick = onShare) {
                        Icon(Icons.Default.Share, contentDescription = stringResource(R.string.action_share))
                    }
                }
            }

            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Button(onClick = onPickPhoto) {
                    Icon(Icons.Default.PhotoLibrary, contentDescription = null)
                    Spacer(Modifier.width(6.dp))
                    Text(stringResource(R.string.action_pick_photo))
                }
                OutlinedButton(onClick = onTakePhoto) {
                    Icon(Icons.Default.PhotoCamera, contentDescription = null)
                    Spacer(Modifier.width(6.dp))
                    Text(stringResource(R.string.action_take_photo))
                }
                OutlinedButton(onClick = onImportJson) {
                    Icon(Icons.Default.DataObject, contentDescription = null)
                    Spacer(Modifier.width(6.dp))
                    Text(stringResource(R.string.action_import_json))
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ControlsPanel(
    state: AstroUiState,
    viewModel: AstroViewModel,
    onRequestGps: () -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
            SegmentedButton(
                selected = state.mode == SolveMode.SKY_SOLVE,
                onClick = { viewModel.setMode(SolveMode.SKY_SOLVE) },
                shape = SegmentedButtonDefaults.itemShape(0, 2)
            ) { Text(stringResource(R.string.mode_sky_solve)) }
            SegmentedButton(
                selected = state.mode == SolveMode.MOON,
                onClick = { viewModel.setMode(SolveMode.MOON) },
                shape = SegmentedButtonDefaults.itemShape(1, 2)
            ) { Text(stringResource(R.string.mode_moon)) }
        }

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            OutlinedTextField(
                value = state.siteLatLon,
                onValueChange = viewModel::setSite,
                label = { Text(stringResource(R.string.label_site_coords)) },
                placeholder = { Text("32.6,-116.3") },
                trailingIcon = {
                    IconButton(onClick = onRequestGps) {
                        Icon(Icons.Default.MyLocation, contentDescription = stringResource(R.string.action_use_gps))
                    }
                },
                singleLine = true,
                modifier = Modifier.weight(1.1f)
            )
            if (state.mode == SolveMode.SKY_SOLVE) {
                OutlinedTextField(
                    value = state.clockOffset,
                    onValueChange = viewModel::setOffset,
                    label = { Text(stringResource(R.string.label_clock_offset)) },
                    placeholder = { Text("+1h05m") },
                    singleLine = true,
                    modifier = Modifier.weight(0.8f)
                )
            } else {
                OutlinedTextField(
                    value = state.captureTimeIso,
                    onValueChange = viewModel::setCaptureTime,
                    label = { Text(stringResource(R.string.label_utc_time)) },
                    placeholder = { Text("2026-11-20T06:00Z") },
                    singleLine = true,
                    modifier = Modifier.weight(1f)
                )
            }
        }

        Button(
            onClick = viewModel::solve,
            enabled = state.selectedUri != null && !state.isLoading,
            modifier = Modifier.fillMaxWidth()
        ) {
            if (state.isLoading) {
                CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                Spacer(Modifier.width(8.dp))
                Text(stringResource(R.string.status_solving))
            } else {
                Icon(Icons.Default.AutoAwesome, contentDescription = null)
                Spacer(Modifier.width(8.dp))
                Text(stringResource(R.string.action_identify_sky))
            }
        }

        state.solveResult?.let { result ->
            result.grade?.let { grade ->
                Card(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        val verdictLabel = when (grade.verdict.lowercase()) {
                            "keep" -> stringResource(R.string.verdict_keep)
                            "reject" -> stringResource(R.string.verdict_reject)
                            else -> stringResource(R.string.verdict_review)
                        }
                        Text(
                            text = stringResource(R.string.grade_header, verdictLabel),
                            style = MaterialTheme.typography.titleMedium
                        )
                        Text(
                            text = stringResource(
                                R.string.grade_metrics,
                                grade.starCount ?: 0,
                                grade.focusScore?.let { "%.1f".format(it) } ?: "-",
                                grade.trailingPx?.let { "%.2f".format(it) } ?: "-"
                            ),
                            style = MaterialTheme.typography.bodySmall
                        )
                        result.solveTimeSec?.let { secs ->
                            Text(
                                text = stringResource(R.string.solve_time_label, "%.1f".format(secs)),
                                style = MaterialTheme.typography.labelSmall
                            )
                        }
                    }
                }
            }

            Text(stringResource(R.string.confidence_threshold, state.minConfidence))
            Slider(
                value = state.minConfidence.toFloat(),
                onValueChange = { viewModel.setMinConfidence(it.toInt()) },
                valueRange = 0f..100f
            )

            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ObjectGroup.entries.forEach { grp ->
                    FilterChip(
                        selected = grp in state.enabledGroups,
                        onClick = { viewModel.toggleGroup(grp) },
                        label = { Text(groupLabel(grp)) }
                    )
                }
            }

            OutlinedTextField(
                value = state.searchQuery,
                onValueChange = viewModel::setSearchQuery,
                label = { Text(stringResource(R.string.label_search_objects)) },
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )

            Text(
                text = stringResource(R.string.objects_found_count, state.filteredObjects.size),
                style = MaterialTheme.typography.titleSmall
            )
        }
    }
}

@Composable
private fun AstroObjectRow(obj: AstroObject) {
    Card(modifier = Modifier.fillMaxWidth()) {
        ListItem(
            headlineContent = { Text(obj.name) },
            supportingContent = {
                val grp = groupLabel(AstroFilter.mapGroup(obj.group))
                Text(if (obj.subtitle.isNullOrBlank()) grp else "$grp · ${obj.subtitle}")
            },
            trailingContent = {
                AssistChip(onClick = {}, label = { Text("${obj.confidence}%") })
            }
        )
    }
}

@Composable
private fun ServerSettingsDialog(
    currentUrl: String,
    nightVision: Boolean,
    healthOk: Boolean?,
    onDismiss: () -> Unit,
    onSave: (String) -> Unit,
    onTest: (String) -> Unit,
    onToggleNightVision: () -> Unit
) {
    var draftUrl by remember(currentUrl) { mutableStateOf(currentUrl) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.server_settings_title)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                OutlinedTextField(
                    value = draftUrl,
                    onValueChange = { draftUrl = it },
                    label = { Text(stringResource(R.string.server_url_label)) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(stringResource(R.string.night_vision_label))
                    Switch(checked = nightVision, onCheckedChange = { onToggleNightVision() })
                }
                OutlinedButton(onClick = { onTest(draftUrl) }, modifier = Modifier.fillMaxWidth()) {
                    Text(stringResource(R.string.action_test_connection))
                }
                if (healthOk != null) {
                    Text(
                        text = stringResource(
                            if (healthOk) R.string.status_bridge_ok else R.string.status_bridge_failed
                        ),
                        color = if (healthOk) MaterialTheme.colorScheme.secondary else MaterialTheme.colorScheme.error
                    )
                }
                Text(com.astroid.android.BuildConfig.VERSION_ID, style = MaterialTheme.typography.labelSmall)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text(stringResource(R.string.action_cancel)) }
        },
        confirmButton = {
            TextButton(onClick = { onSave(draftUrl) }) { Text(stringResource(R.string.action_save)) }
        }
    )
}

@Composable
private fun groupLabel(group: ObjectGroup): String = when (group) {
    ObjectGroup.CONSTELLATIONS -> stringResource(R.string.group_constellations)
    ObjectGroup.DEEP_SKY -> stringResource(R.string.group_deep_sky)
    ObjectGroup.SOLAR_SYSTEM -> stringResource(R.string.group_solar_system)
    ObjectGroup.ASTERISMS -> stringResource(R.string.group_asterisms)
    ObjectGroup.STARS -> stringResource(R.string.group_stars)
}
