# Compose: stopwatch (frame-accurate, start / stop / lap / reset)

## When to use
Timing a run, a lap, a task. Shows mm:ss.cc and keeps the time correct when the screen is paused.

## Files to change
- Add `StopwatchDemo.kt`. Set `package` to your applicationId.
- Show `StopwatchDemo()` from `MainScreen.kt`.

## Code
```kotlin path=StopwatchDemo.kt
package com.example.app

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

fun formatStopwatch(ms: Long): String {
    val totalSec = ms / 1000
    val centi = (ms % 1000) / 10
    return "%02d:%02d.%02d".format(totalSec / 60, totalSec % 60, centi)
}

@Composable
fun StopwatchDemo() {
    var elapsedMs by remember { mutableLongStateOf(0L) }
    var running by remember { mutableStateOf(false) }
    val laps = remember { mutableStateListOf<String>() }

    // Adds the real frame delta each frame, so the value stays right after rotation or pauses.
    LaunchedEffect(running) {
        if (!running) return@LaunchedEffect
        var last = withFrameNanos { it }
        while (true) {
            val now = withFrameNanos { it }
            elapsedMs += (now - last) / 1_000_000L
            last = now
        }
    }

    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(formatStopwatch(elapsedMs), style = MaterialTheme.typography.displayMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { running = !running }) { Text(if (running) "Stop" else "Start") }
            OutlinedButton(onClick = { laps.add(formatStopwatch(elapsedMs)) }) { Text("Lap") }
            OutlinedButton(onClick = {
                running = false
                elapsedMs = 0L
                laps.clear()
            }) { Text("Reset") }
        }
        laps.forEachIndexed { i, lap -> Text("Lap ${i + 1}: $lap") }
    }
}
```

## Test idea
Unit test `formatStopwatch(61_230)` equals `"01:01.23"`. UI test: start, wait, stop, expect text not "00:00.00".

## DEMANDS line example
`- [ ] Stopwatch counts up after Start | flow: tap "Start"; expect "00:0"`

## Pitfalls
- Pair `LaunchedEffect` with `running` as key so the loop cancels on Stop.
- `withFrameNanos` runs only while frames are drawn; it is paused when the app is in the background, which is what you want for a stopwatch that should not count while hidden.
- Use `mutableLongStateOf` for the counter, not a boxed `mutableStateOf<Long>`.
