# Compose: countdown timer with LaunchedEffect

## When to use
Workout intervals, cooking timers, quiz countdowns. Ticks once per second while running.

## Files to change
- Add `CountdownDemo.kt`. Set `package` to your applicationId.
- Show `CountdownDemo()` from `MainScreen.kt`.

## Code
```kotlin path=CountdownDemo.kt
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
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

@Composable
fun CountdownDemo(startSeconds: Int = 10) {
    var remaining by remember { mutableIntStateOf(startSeconds) }
    var running by remember { mutableStateOf(false) }

    // Restarts when `running` changes; cancelling on pause is automatic.
    LaunchedEffect(running) {
        while (running && remaining > 0) {
            delay(1000L)
            remaining -= 1
        }
        if (remaining == 0) running = false
    }

    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Time left: ${remaining}s", style = MaterialTheme.typography.headlineMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = {
                if (remaining == 0) remaining = startSeconds
                running = !running
            }) { Text(if (running) "Pause" else "Start") }
            OutlinedButton(onClick = {
                running = false
                remaining = startSeconds
            }) { Text("Reset") }
        }
        if (remaining == 0) Text("Time is up", style = MaterialTheme.typography.titleMedium)
    }
}
```

## Test idea
Use `runTest` with `advanceTimeBy` on the pure decrement logic, or a Compose UI test: start, wait 2 s, expect "Time left: 8s" (use `composeTestRule.mainClock.autoAdvance = false` to make it deterministic).

## DEMANDS line example
`- [ ] Countdown shows time left | flow: tap "Start"; expect "Time left: 9s"`

## Pitfalls
- Do not use `Thread.sleep` or a `Timer` that touches state off the main thread.
- A `LaunchedEffect` keyed on `running` is cancelled when `running` changes or the screen leaves composition.
- The delay is not exact (drift of a few ms per tick); for a stopwatch use the frame-based recipe.
