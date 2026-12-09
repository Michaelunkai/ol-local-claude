# Compose: list + detail (tap item, see details, back to list)

## When to use
Any app that shows a list of records and a detail view for one of them. Single-pane phone layout.

## Files to change
- Add `ListDetailDemo.kt`. Set `package` to your applicationId.
- Call `ListDetailDemo()` from `MainScreen.kt` (or `MainActivity.setContent`).

## Code
```kotlin path=ListDetailDemo.kt
package com.example.app

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

data class NoteItem(val id: Int, val title: String, val body: String)

private val demoNotes = listOf(
    NoteItem(1, "Groceries", "Milk, eggs, bread"),
    NoteItem(2, "Ideas", "Build a timer app"),
    NoteItem(3, "Trip", "Pack the charger"),
)

@Composable
fun ListDetailDemo() {
    // rememberSaveable keeps the selected id across rotation.
    var selectedId by rememberSaveable { mutableStateOf<Int?>(null) }
    val selected = demoNotes.firstOrNull { it.id == selectedId }

    if (selected == null) {
        LazyColumn(modifier = Modifier.fillMaxSize().padding(16.dp)) {
            items(demoNotes, key = { it.id }) { note ->
                Text(
                    text = note.title,
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { selectedId = note.id }
                        .padding(vertical = 12.dp),
                )
            }
        }
    } else {
        Column(modifier = Modifier.fillMaxSize().padding(16.dp)) {
            Text(selected.title, style = MaterialTheme.typography.headlineSmall)
            Text(selected.body, style = MaterialTheme.typography.bodyLarge)
            Button(onClick = { selectedId = null }) { Text("Back to list") }
        }
    }
}
```

## Test idea
Unit-test a pure `fun findNote(id: Int, notes: List<NoteItem>) = notes.firstOrNull { it.id == id }`. UI: tap "Trip" and expect text "Pack the charger".

## DEMANDS line example
`- [ ] Tap a note to see its body | flow: tap "Trip"; expect "Pack the charger"`

## Pitfalls
- Use `key = { it.id }` in `items` so state survives list changes.
- `rememberSaveable` with `Int?` is fine; do not store the whole object if it is large.
- For real data, load from the JSON or SharedPreferences recipe, not a hard-coded list.
