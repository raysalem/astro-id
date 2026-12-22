package com.astroid.android.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val AstronomyDarkScheme = darkColorScheme(
    primary = Color(0xFF8BB8FF),
    onPrimary = Color(0xFF002D63),
    secondary = Color(0xFF9CD0B4),
    background = Color(0xFF0A0E17),
    surface = Color(0xFF111726),
    surfaceVariant = Color(0xFF1C2438),
    onBackground = Color(0xFFE6ECF8),
    onSurface = Color(0xFFE6ECF8)
)

// Red night-vision scheme to preserve dark adaptation when stargazing
private val RedNightVisionScheme = darkColorScheme(
    primary = Color(0xFFD93829),
    onPrimary = Color(0xFF140000),
    secondary = Color(0xFFA6261B),
    background = Color(0xFF000000),
    surface = Color(0xFF140404),
    surfaceVariant = Color(0xFF240808),
    onBackground = Color(0xFFFF6B5B),
    onSurface = Color(0xFFFF6B5B),
    outline = Color(0xFF701812)
)

@Composable
fun AstroIdTheme(
    nightVisionRed: Boolean,
    content: @Composable () -> Unit
) {
    MaterialTheme(
        colorScheme = if (nightVisionRed) RedNightVisionScheme else AstronomyDarkScheme,
        content = content
    )
}
