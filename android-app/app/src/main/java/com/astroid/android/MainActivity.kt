package com.astroid.android

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.appcompat.app.AppCompatActivity
import androidx.compose.material3.windowsizeclass.ExperimentalMaterial3WindowSizeClassApi
import androidx.compose.material3.windowsizeclass.WindowWidthSizeClass
import androidx.compose.material3.windowsizeclass.calculateWindowSizeClass
import androidx.compose.runtime.getValue
import androidx.core.content.IntentCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.astroid.android.ui.AstroViewModel
import com.astroid.android.ui.screens.AstroScreen
import com.astroid.android.ui.theme.AstroIdTheme

class MainActivity : AppCompatActivity() {

    private val viewModel: AstroViewModel by viewModels()

    @OptIn(ExperimentalMaterial3WindowSizeClassApi::class)
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        handleIncomingShare(intent)

        setContent {
            val state by viewModel.state.collectAsStateWithLifecycle()
            val windowSize = calculateWindowSizeClass(this)
            val isExpanded = windowSize.widthSizeClass >= WindowWidthSizeClass.Medium

            AstroIdTheme(nightVisionRed = state.nightVisionRed) {
                AstroScreen(
                    viewModel = viewModel,
                    isExpandedLayout = isExpanded
                )
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIncomingShare(intent)
    }

    private fun handleIncomingShare(intent: Intent?) {
        if (intent?.action == Intent.ACTION_SEND && intent.type?.startsWith("image/") == true) {
            IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)
                ?.let(viewModel::onPhotoSelected)
        }
    }
}
