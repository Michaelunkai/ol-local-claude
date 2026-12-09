# Compose: dark / light theme toggle (System, Light, Dark)

## When to use
Any app with a theme switch in settings. The choice is remembered across rotation here; persist it with the SharedPreferences recipe if it must survive restarts.

## Files to change
- Add `ThemeToggleDemo.kt`. Set `package` to your applicationId.
- In `MainActivity.kt` wrap content: replace `MaterialTheme { Surface { MainScreen() } }` with `AppThemeWithToggle()` (or call it from `MainScreen`).

## Code
```kotlin path=ThemeToggleDemo.kt
package com.example.app

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

enum class ThemeMode { System, Light, Dark }

@Composable
fun AppThemeWithToggle() {
    var mode by rememberSaveable { mutableStateOf(ThemeMode.System) }
    val dark = when (mode) {
        ThemeMode.System -> isSystemInDarkTheme()
        ThemeMode.Light -> false
        ThemeMode.Dark -> true
    }

    MaterialTheme(colorScheme = if (dark) darkColorScheme() else lightColorScheme()) {
        Surface(modifier = Modifier.fillMaxSize()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text("Theme: ${mode.name}", style = MaterialTheme.typography.headlineSmall)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    ThemeMode.entries.forEach { m ->
                        Button(onClick = { mode = m }) { Text(m.name) }
                    }
                }
            }
        }
    }
}
```

## Test idea
Set the mode to Dark and check the background colour differs from Light (screenshot compare). Unit test the `when` mapping with a plain function.

## DEMANDS line example
`- [ ] Dark theme can be chosen | flow: tap "Dark"; expect "Theme: Dark"`

## Pitfalls
- `isSystemInDarkTheme` is in `androidx.compose.foundation`; do not import the old `material` one.
- Keep the whole app inside one `MaterialTheme`; nested themes make colours inconsistent.
- To persist the mode, store `mode.name` in SharedPreferences and read it back with `ThemeMode.valueOf`.
