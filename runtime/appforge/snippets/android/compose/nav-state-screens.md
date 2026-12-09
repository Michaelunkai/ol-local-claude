# Compose: multi-screen navigation without extra libs (state-based)

## When to use
Two to ~6 screens (home, settings, detail). No need for Navigation-Compose. Back button must pop screens.

## Files to change
- Add `NavStateDemo.kt` (path below). Keep `package` = your applicationId (see app/build.gradle.kts).
- In `MainScreen.kt` replace the body with `NavStateDemo()` (or call it from `MainActivity.setContent`).

## Code
```kotlin path=NavStateDemo.kt
package com.example.app

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

sealed interface Screen {
    data object Home : Screen
    data object Settings : Screen
    data class Detail(val id: Int) : Screen
}

/** Back stack held in Compose state. Push = navigate, pop = back. */
class NavStack(start: Screen) {
    private val stack = mutableStateListOf(start)
    val current: Screen get() = stack.last()
    val canGoBack: Boolean get() = stack.size > 1
    fun push(screen: Screen) { stack.add(screen) }
    fun pop() { if (stack.size > 1) stack.removeAt(stack.lastIndex) }
}

@Composable
fun NavStateDemo() {
    val nav = remember { NavStack(Screen.Home) }
    BackHandler(enabled = nav.canGoBack) { nav.pop() }

    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        when (val s = nav.current) {
            Screen.Home -> {
                Text("Home", style = MaterialTheme.typography.headlineMedium)
                Button(onClick = { nav.push(Screen.Settings) }) { Text("Open settings") }
                Button(onClick = { nav.push(Screen.Detail(1)) }) { Text("Open item 1") }
            }
            Screen.Settings -> {
                Text("Settings", style = MaterialTheme.typography.headlineMedium)
                Button(onClick = { nav.pop() }) { Text("Back") }
            }
            is Screen.Detail -> {
                Text("Detail for item ${s.id}", style = MaterialTheme.typography.headlineMedium)
                Button(onClick = { nav.pop() }) { Text("Back") }
            }
        }
    }
}
```

## Test idea
JVM unit test: `val n = NavStack(Screen.Home); n.push(Screen.Settings); assertEquals(Screen.Settings, n.current); n.pop(); assertEquals(Screen.Home, n.current)`. Pop on root must stay on Home.

## DEMANDS line example
`- [ ] Open settings from home and go back | ui: "Open settings" | ui: "Settings"`

## Pitfalls
- `BackHandler` comes from `androidx.activity.compose` (activity-compose is already in the template).
- Do not pop the root: `pop()` guards with `size > 1`.
- Keep `Screen` a sealed interface so `when` is exhaustive (compile error if you forget a screen).
- For deep links or saved back stack across rotation, store the ids, not the objects, or use rememberSaveable with a Saver.
