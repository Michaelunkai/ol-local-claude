# Compose: game loop on Canvas with touch input

## When to use
Simple arcade games (tap-to-jump, catch, dodge). A fixed-step loop that runs every display frame with a delta time, drawn on a Canvas. Touch = tap gestures.

## Files to change
- Add `GameLoopDemo.kt`. Set `package` to your applicationId.
- Show `GameLoopDemo()` from `MainScreen.kt` (or `MainActivity.setContent`).

## Code
```kotlin path=GameLoopDemo.kt
package com.example.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp

/** Pure game state. height: 0 = ground, 1 = top of screen. Update with dt in seconds. */
class JumpGame {
    var height by mutableFloatStateOf(0f)
        private set
    var velocity by mutableFloatStateOf(0f)
        private set
    var taps by mutableIntStateOf(0)
        private set

    fun tap() {
        velocity = JUMP_SPEED
        taps += 1
    }

    fun step(dt: Float) {
        velocity -= GRAVITY * dt
        height += velocity * dt
        if (height < 0f) { height = 0f; velocity = 0f }
        if (height > 1f) { height = 1f; velocity = 0f }
    }

    private companion object {
        const val GRAVITY = 2.5f   // screen heights per second squared
        const val JUMP_SPEED = 1.2f
    }
}

@Composable
fun GameLoopDemo() {
    val game = remember { JumpGame() }

    // Frame loop: runs once per display frame; dt is seconds since the last frame.
    LaunchedEffect(Unit) {
        var last = 0L
        while (true) {
            withFrameNanos { now ->
                if (last != 0L) game.step((now - last) / 1_000_000_000f)
                last = now
            }
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .pointerInput(Unit) { detectTapGestures(onTap = { game.tap() }) },
        contentAlignment = Alignment.TopStart,
    ) {
        Canvas(modifier = Modifier.fillMaxSize()) {
            drawRect(Color(0xFF101820))
            val radius = 30.dp.toPx()
            val y = size.height * (0.9f - 0.8f * game.height)
            drawCircle(color = Color.Yellow, radius = radius, center = Offset(size.width / 2f, y))
        }
        Text(
            text = "Taps: ${game.taps}  (tap the screen to jump)",
            modifier = Modifier.padding(16.dp),
        )
    }
}
```

## Test idea
Pure logic: after `tap()` then `step(0.1f)` the height is above 0; after many steps with no tap the height returns to 0. Visual: the ball jumps on each tap.

## DEMANDS line example
`- [ ] Tapping makes the ball jump | flow: tap "tap the screen"; expect "Taps: 1"`

## Pitfalls
- Keep game logic in `JumpGame` (plain class); the Composable only draws and forwards taps.
- Clamp `dt`: after a pause the first delta can be huge (see the `last != 0L` guard). Add `dt.coerceAtMost(0.05f)` for stability on slow devices.
- `dp.toPx()` needs a `Density`; inside `Canvas` it works because DrawScope is a Density.
- Do not allocate new objects per frame in `step`; the state changes already trigger redraws.
