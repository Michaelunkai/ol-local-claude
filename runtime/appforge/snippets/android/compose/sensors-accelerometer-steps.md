# Compose: accelerometer readings and step counter

## When to use
Tilt or shake input, a level/compass-style display, or counting steps. The accelerometer needs no permission. The step counter needs ACTIVITY_RECOGNITION at runtime on API 29+.

## Files to change
- `app/src/main/AndroidManifest.xml`, inside `<manifest>` (only for the step counter):
```xml
<uses-permission android:name="android.permission.ACTIVITY_RECOGNITION" />
```
- Add `SensorsDemo.kt`. Set `package` to your applicationId.
- Show `AccelerometerDemo()` and `StepCounterDemo()` from `MainScreen.kt`.

## Code
```kotlin path=SensorsDemo.kt
package com.example.app

import android.Manifest
import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

@Composable
fun AccelerometerDemo() {
    val context = LocalContext.current
    var reading by remember { mutableStateOf("Waiting for accelerometer...") }

    DisposableEffect(Unit) {
        val sm = context.getSystemService(SensorManager::class.java)
        val sensor = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        val listener = object : SensorEventListener {
            override fun onSensorChanged(event: SensorEvent) {
                reading = "x=%.2f  y=%.2f  z=%.2f m/s2".format(
                    event.values[0], event.values[1], event.values[2]
                )
            }
            override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
        }
        if (sensor == null) {
            reading = "No accelerometer on this device"
        } else {
            sm.registerListener(listener, sensor, SensorManager.SENSOR_DELAY_UI)
        }
        onDispose { sm.unregisterListener(listener) }
    }

    Text(reading, modifier = Modifier.padding(16.dp))
}

@Composable
fun StepCounterDemo() {
    val context = LocalContext.current
    var steps by remember { mutableIntStateOf(0) }
    var status by remember { mutableStateOf("Grant permission to count steps") }
    var granted by remember { mutableStateOf(false) }

    val permission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { ok -> granted = ok }

    DisposableEffect(granted) {
        if (!granted) return@DisposableEffect onDispose {}
        val sm = context.getSystemService(SensorManager::class.java)
        val sensor = sm.getDefaultSensor(Sensor.TYPE_STEP_COUNTER)
        val listener = object : SensorEventListener {
            private var baseline = -1
            override fun onSensorChanged(event: SensorEvent) {
                val total = event.values[0].toInt()   // steps since boot
                if (baseline < 0) baseline = total
                steps = total - baseline              // steps since this screen opened
                status = "Steps since opening: $steps"
            }
            override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
        }
        if (sensor == null) status = "No step counter on this device"
        else sm.registerListener(listener, sensor, SensorManager.SENSOR_DELAY_UI)
        onDispose { sm.unregisterListener(listener) }
    }

    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(status)
        Button(onClick = {
            if (Build.VERSION.SDK_INT < 29 ||
                context.checkSelfPermission(Manifest.permission.ACTIVITY_RECOGNITION) == 0
            ) {
                granted = true
            } else {
                permission.launch(Manifest.permission.ACTIVITY_RECOGNITION)
            }
        }) { Text("Start step counter") }
    }
}
```

## Test idea
Accelerometer: tilt the device, the numbers change. Step counter: walk 20 steps, the count moves; emulators need the extended controls to simulate sensors.

## DEMANDS line example
`- [ ] Shows live accelerometer values | ui: "m/s2"`

## Pitfalls
- Unregister listeners in `onDispose`, or the sensor keeps draining the battery.
- `SENSOR_DELAY_UI` is enough for display; `SENSOR_DELAY_GAME` costs more battery.
- The step counter reports total steps since reboot; the baseline trick above gives steps per session.
- Not every device has a step counter; the code handles the null sensor.
