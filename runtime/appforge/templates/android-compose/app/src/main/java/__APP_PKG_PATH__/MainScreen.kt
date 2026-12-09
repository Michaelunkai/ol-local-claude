package __APP_PKG__

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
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
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp

/** The starter screen. Add new screens/sections here; keep logic in AppState.kt. */
@Composable
fun MainScreen() {
    var state by remember { mutableStateOf(AppState()) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(
            text = "__APP_NAME__",
            style = MaterialTheme.typography.headlineMedium,
            modifier = Modifier.testTag("title"),
        )

        Text(
            text = "Counter: ${state.counter}",
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.testTag("counter"),
        )

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                onClick = { state = state.decrement() },
                modifier = Modifier.testTag("decrement_button"),
            ) { Text("-") }
            Button(
                onClick = { state = state.increment() },
                modifier = Modifier.testTag("increment_button"),
            ) { Text("+") }
            Button(
                onClick = { state = state.addItem() },
                modifier = Modifier.testTag("add_item_button"),
            ) { Text("Add item") }
            Button(
                onClick = { state = state.clearDone() },
                modifier = Modifier.testTag("clear_done_button"),
            ) { Text("Clear done") }
        }

        Text(
            text = state.summary,
            style = MaterialTheme.typography.bodyLarge,
            modifier = Modifier.testTag("summary"),
        )

        if (state.items.isEmpty()) {
            Text(
                text = "No items yet. Tap Add item.",
                modifier = Modifier.testTag("empty_text"),
            )
        } else {
            LazyColumn(modifier = Modifier.fillMaxWidth()) {
                items(state.items, key = { it.id }) { item ->
                    Text(
                        text = if (item.done) "${item.text} (done)" else item.text,
                        style = MaterialTheme.typography.bodyLarge,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 8.dp)
                            .clickable { state = state.toggleItem(item.id) }
                            .testTag("item_${item.id}"),
                    )
                }
            }
        }
    }
}
