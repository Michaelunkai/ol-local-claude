# Compose: bottom navigation bar with tabs

## When to use
Three to five top-level sections (Home, Search, Profile) that stay visible at the bottom.

## Files to change
- Add `BottomNavDemo.kt`. Set `package` to your applicationId.
- Show `BottomNavDemo()` from `MainScreen.kt`.
- Icons: the template has no material-icons-extended. Use text or drawable icons (shown as text here).

## Code
```kotlin path=BottomNavDemo.kt
package com.example.app

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

enum class MainTab(val label: String, val glyph: String) {
    Home("Home", "H"),
    Search("Search", "S"),
    Profile("Profile", "P"),
}

@Composable
fun BottomNavDemo() {
    var tab by rememberSaveable { mutableStateOf(MainTab.Home) }

    Scaffold(
        bottomBar = {
            NavigationBar {
                MainTab.entries.forEach { t ->
                    NavigationBarItem(
                        selected = tab == t,
                        onClick = { tab = t },
                        icon = { Text(t.glyph) },
                        label = { Text(t.label) },
                    )
                }
            }
        },
    ) { inner ->
        Box(
            modifier = Modifier.padding(inner).fillMaxSize().padding(16.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = "You are on ${tab.label}",
                style = MaterialTheme.typography.headlineMedium,
            )
        }
    }
}
```

## Test idea
UI test: tap "Profile" in the bar and expect "You are on Profile".

## DEMANDS line example
`- [ ] Bottom bar switches to Search | flow: tap "Search"; expect "You are on Search"`

## Pitfalls
- Each tab should keep its own state; hoist per-tab state out of the `when` when you add real screens.
- `rememberSaveable` keeps the selected tab across rotation.
- `MainTab.entries` is the Kotlin 1.9+ replacement for `values()`.
