# Compose: settings persisted with SharedPreferences

## When to use
Small key/value settings (name, switches, last choice) that must survive app restarts. Not for lists of records (use the JSON file recipe).

## Files to change
- Add `SettingsPrefsDemo.kt`. Set `package` to your applicationId.
- Show `SettingsPrefsDemo()` from `MainScreen.kt`.

## Code
```kotlin path=SettingsPrefsDemo.kt
package com.example.app

import android.content.Context
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

/** Thin wrapper over SharedPreferences. Create one per screen with remember. */
class SettingsStore(context: Context) {
    private val prefs = context.getSharedPreferences("app_settings", Context.MODE_PRIVATE)

    fun userName(): String = prefs.getString("user_name", "") ?: ""
    fun setUserName(value: String) { prefs.edit().putString("user_name", value).apply() }

    fun notificationsOn(): Boolean = prefs.getBoolean("notifications", true)
    fun setNotificationsOn(value: Boolean) { prefs.edit().putBoolean("notifications", value).apply() }
}

@Composable
fun SettingsPrefsDemo() {
    val context = LocalContext.current
    val store = remember { SettingsStore(context) }
    var name by remember { mutableStateOf(store.userName()) }
    var notifications by remember { mutableStateOf(store.notificationsOn()) }

    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Settings", style = MaterialTheme.typography.headlineSmall)
        OutlinedTextField(
            value = name,
            onValueChange = {
                name = it
                store.setUserName(it)
            },
            label = { Text("Your name") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Notifications", modifier = Modifier.weight(1f))
            Switch(
                checked = notifications,
                onCheckedChange = {
                    notifications = it
                    store.setNotificationsOn(it)
                },
            )
        }
    }
}
```

## Test idea
Write then recreate the store: `SettingsStore(ctx).setUserName("Ana")`, then a new store must return `"Ana"`. Robolectric or an instrumented test.

## DEMANDS line example
`- [ ] Name is remembered after restart | out: "user_name"` (or a manual proof pointing at SettingsStore.kt)

## Pitfalls
- Use `apply()` (async) on the UI thread; use `commit()` only if you must know it wrote.
- Do not store big data here; SharedPreferences loads the whole file into memory.
- Read the value once into `remember` (as shown); reading prefs on every recomposition is wasteful.
