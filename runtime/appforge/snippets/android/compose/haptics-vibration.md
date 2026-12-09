# Compose: haptic feedback and vibration

## When to use
Tactile confirmation for taps, a success buzz, a timer end. Haptics (`LocalHapticFeedback`) are short and need no permission; raw vibration needs the VIBRATE permission.

## Files to change
- `app/src/main/AndroidManifest.xml`, inside `<manifest>`:
```xml
<uses-permission android:name="android.permission.VIBRATE" />
```
- Add `HapticsDemo.kt`. Set `package` to your applicationId.
- Show `HapticsDemo()` from `MainScreen.kt`.

## Code
```kotlin path=HapticsDemo.kt
package com.example.app

import android.content.Context
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.unit.dp

/** Vibrates for [millis] ms. Uses VibratorManager on API 31+. */
fun vibrate(context: Context, millis: Long) {
    val effect = VibrationEffect.createOneShot(millis, VibrationEffect.DEFAULT_AMPLITUDE)
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        context.getSystemService(VibratorManager::class.java).defaultVibrator.vibrate(effect)
    } else {
        @Suppress("DEPRECATION")
        context.getSystemService(Vibrator::class.java).vibrate(effect)
    }
}

@Composable
fun HapticsDemo() {
    val haptic = LocalHapticFeedback.current
    val context = LocalContext.current
    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Button(onClick = { haptic.performHapticFeedback(HapticFeedbackType.LongPress) }) {
            Text("Haptic tap")
        }
        Button(onClick = { vibrate(context, 80L) }) { Text("Vibrate 80 ms") }
    }
}
```

## Test idea
On a device: tap "Haptic tap" and feel a short pulse; tap "Vibrate 80 ms" for a longer one. Emulators have no motor.

## DEMANDS line example
`- [ ] Tap gives a vibration | manual proof: HapticsDemo.kt vibrate`

## Pitfalls
- Do not vibrate on every recomposition or scroll frame; trigger only from a user action or event.
- Without VIBRATE in the manifest the vibrate call throws a SecurityException.
- `VibrationEffect` needs API 26+; minSdk here is 26, so no version check is needed for the effect itself.
