# Compose: dialogs and snackbar messages

## When to use
Confirm-before-delete dialogs, and short "Saved" or "Undo" messages at the bottom of the screen.

## Files to change
- Add `DialogsSnackbarDemo.kt`. Set `package` to your applicationId.
- Show `DialogsSnackbarDemo()` from `MainScreen.kt`.

## Code
```kotlin path=DialogsSnackbarDemo.kt
package com.example.app

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

@Composable
fun DialogsSnackbarDemo() {
    var showConfirm by remember { mutableStateOf(false) }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()

    Scaffold(snackbarHost = { SnackbarHost(snackbar) }) { inner ->
        Column(modifier = Modifier.padding(inner).padding(16.dp)) {
            Button(onClick = { showConfirm = true }) { Text("Delete item") }
            Button(onClick = { scope.launch { snackbar.showSnackbar("Saved") } }) {
                Text("Show snackbar")
            }
        }
    }

    if (showConfirm) {
        AlertDialog(
            onDismissRequest = { showConfirm = false },
            title = { Text("Delete item?") },
            text = { Text("This cannot be undone.") },
            confirmButton = {
                TextButton(onClick = {
                    showConfirm = false
                    scope.launch { snackbar.showSnackbar("Item deleted") }
                }) { Text("Delete") }
            },
            dismissButton = {
                TextButton(onClick = { showConfirm = false }) { Text("Cancel") }
            },
        )
    }
}
```

## Test idea
UI test: tap "Delete item", expect "This cannot be undone.", tap "Cancel", expect it gone.

## DEMANDS line example
`- [ ] Delete asks for confirmation | flow: tap "Delete item"; expect "Delete item?"`

## Pitfalls
- Snackbars need a coroutine: use `rememberCoroutineScope`, not `LaunchedEffect`, when triggered by a click.
- Only one snackbar shows at a time; a new one replaces the old one.
- Put `SnackbarHost` in `Scaffold(snackbarHost = ...)`, otherwise nothing appears.
