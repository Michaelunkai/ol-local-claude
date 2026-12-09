# Compose: JSON file persistence of a list (no Room, no libs)

## When to use
A list of records (tasks, expenses, scores) that must survive restarts. Small data (hundreds of items). Uses `org.json`, which is part of the Android framework, so no dependency is added.

## Files to change
- Add `JsonTaskStore.kt`. Set `package` to your applicationId.
- Show `JsonPersistenceDemo()` from `MainScreen.kt`.

## Code
```kotlin path=JsonTaskStore.kt
package com.example.app

import android.content.Context
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class TaskRecord(val id: Int, val title: String, val done: Boolean)

/** Reads and writes the whole list as one JSON array file in filesDir (private to the app). */
object JsonTaskStore {
    private const val FILE_NAME = "tasks.json"

    fun file(context: Context): File = File(context.filesDir, FILE_NAME)

    fun load(file: File): List<TaskRecord> {
        if (!file.exists()) return emptyList()
        val arr = JSONArray(file.readText(Charsets.UTF_8))
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            TaskRecord(o.getInt("id"), o.getString("title"), o.getBoolean("done"))
        }
    }

    fun save(file: File, tasks: List<TaskRecord>) {
        val arr = JSONArray()
        tasks.forEach { t ->
            arr.put(JSONObject().put("id", t.id).put("title", t.title).put("done", t.done))
        }
        // Write to a temp file first so a crash cannot leave a half-written file.
        val tmp = File(file.parentFile, file.name + ".tmp")
        tmp.writeText(arr.toString(), Charsets.UTF_8)
        if (!tmp.renameTo(file)) {
            file.writeText(arr.toString(), Charsets.UTF_8)
            tmp.delete()
        }
    }

    fun nextId(tasks: List<TaskRecord>): Int = (tasks.maxOfOrNull { it.id } ?: 0) + 1
}

@Composable
fun JsonPersistenceDemo() {
    val context = LocalContext.current
    val file = remember { JsonTaskStore.file(context) }
    var tasks by remember { mutableStateOf(JsonTaskStore.load(file)) }

    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Button(onClick = {
            val next = tasks + TaskRecord(JsonTaskStore.nextId(tasks), "Task ${tasks.size + 1}", false)
            tasks = next
            JsonTaskStore.save(file, next)
        }) { Text("Add task") }

        tasks.forEach { t ->
            Text(
                text = (if (t.done) "[x] " else "[ ] ") + t.title,
                style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.clickable {
                    val next = tasks.map { if (it.id == t.id) it.copy(done = !it.done) else it }
                    tasks = next
                    JsonTaskStore.save(file, next)
                },
            )
        }
        Text("${tasks.size} tasks saved in tasks.json")
    }
}
```

## Test idea
JVM test with a temp file: `JsonTaskStore.save(f, listOf(TaskRecord(1,"a",false)))` then `load(f)` must equal the same list. `org.json` on the JVM is a stub: for unit tests add `testImplementation("org.json:json:20240303")` to app/build.gradle.kts, or test on device.

## DEMANDS line example
`- [ ] Tasks survive app restart | file: "tasks.json"`

## Pitfalls
- Do the file IO off the main thread if the list grows (wrap `save` in `withContext(Dispatchers.IO)` inside a `rememberCoroutineScope`). Small lists are fine on the main thread.
- `org.json` on the JVM unit-test classpath throws "not mocked" unless you add the org.json test dependency.
- Keep a version field (`{"v":1,"items":[...]}`) if the format may change later.
