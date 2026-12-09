# Compose: sound effects with SoundPool

## When to use
Short sound effects (click, coin, hit) that must play with low latency. Music or long audio: use MediaPlayer/ExoPlayer instead.

## Files to change
- Put the sound at `app/src/main/assets/click.ogg` (any short .ogg/.wav you own; do not ship copyrighted sounds without a licence).
- Add `SoundEffectsDemo.kt`. Set `package` to your applicationId.
- Show `SoundEffectsDemo()` from `MainScreen.kt`.

## Code
```kotlin path=SoundEffectsDemo.kt
package com.example.app

import android.content.Context
import android.media.AudioAttributes
import android.media.SoundPool
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

/** Loads one short sound from assets and plays it on demand. */
class SoundEffectPlayer(context: Context, assetName: String) {
    private val pool = SoundPool.Builder()
        .setMaxStreams(4)
        .setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_GAME)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
        )
        .build()

    private var soundId = 0
    private var ready = false

    init {
        pool.setOnLoadCompleteListener { _, _, status -> ready = status == 0 }
        val fd = context.assets.openFd(assetName)
        soundId = pool.load(fd, 1)
        fd.close()
    }

    fun play(volume: Float = 1f) {
        if (ready) pool.play(soundId, volume, volume, 1, 0, 1f)
    }

    fun release() = pool.release()
}

@Composable
fun SoundEffectsDemo() {
    val context = LocalContext.current
    val player = remember { SoundEffectPlayer(context, "click.ogg") }
    var plays by remember { mutableStateOf(0) }

    DisposableEffect(Unit) {
        onDispose { player.release() }
    }

    Column(modifier = Modifier.padding(16.dp)) {
        Button(onClick = {
            player.play()
            plays += 1
        }) { Text("Play click ($plays)") }
    }
}
```

## Test idea
Tap the button; you should hear the click. Unit tests cannot check audio; use a manual proof.

## DEMANDS line example
`- [ ] Tapping plays a click sound | manual proof: SoundEffectsDemo.kt player.play`

## Pitfalls
- If `click.ogg` is missing, `openFd` throws at runtime (not at compile time).
- `load` is async: the first play right after creation may be silent. The `ready` flag covers it.
- Always `release()` the pool when the screen leaves; `DisposableEffect` does that.
- SoundPool does not play while the app is in the background.
