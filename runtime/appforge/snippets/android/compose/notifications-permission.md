# Compose: notifications with POST_NOTIFICATIONS runtime permission

## When to use
Reminders and alerts. Android 13 (API 33) and up require the user to grant POST_NOTIFICATIONS at runtime. minSdk is 26, so the channel code must run on all versions.

## Files to change
- `app/src/main/AndroidManifest.xml`: add inside `<manifest>` (above `<application>`):
```xml
<uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
```
- Add `NotificationsDemo.kt`. Set `package` to your applicationId.
- Show `NotificationsDemo()` from `MainScreen.kt`.

## Code
```kotlin path=NotificationsDemo.kt
package com.example.app

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

private const val REMINDER_CHANNEL_ID = "reminders"

fun ensureReminderChannel(context: Context) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
        val nm = context.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(REMINDER_CHANNEL_ID, "Reminders", NotificationManager.IMPORTANCE_DEFAULT)
        )
    }
}

fun showReminder(context: Context, id: Int, title: String, text: String) {
    ensureReminderChannel(context)
    val notification = Notification.Builder(context, REMINDER_CHANNEL_ID)
        .setSmallIcon(android.R.drawable.ic_dialog_info)
        .setContentTitle(title)
        .setContentText(text)
        .setAutoCancel(true)
        .build()
    context.getSystemService(NotificationManager::class.java).notify(id, notification)
}

@Composable
fun NotificationsDemo() {
    val context = LocalContext.current
    var status by remember { mutableStateOf("Not sent yet") }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            showReminder(context, 1, "Reminder", "Notifications are on")
            status = "Sent"
        } else {
            status = "Permission denied: notifications stay off"
        }
    }

    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(status)
        Button(onClick = {
            val hasPermission = Build.VERSION.SDK_INT < 33 ||
                context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
                PackageManager.PERMISSION_GRANTED
            if (hasPermission) {
                showReminder(context, 1, "Reminder", "Hello from your app")
                status = "Sent"
            } else {
                permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }) { Text("Send reminder") }
    }
}
```

## Test idea
On an API 33+ device: first tap asks for permission, deny -> status says denied; tap again -> asks again; allow -> notification appears in the shade.

## DEMANDS line example
`- [ ] Tap sends a notification | manual proof: NotificationsDemo.kt showReminder`

## Pitfalls
- Without the manifest permission the system silently drops the notification on API 33+.
- The channel must exist before `notify`, and the channel name is user visible.
- Lint warns about `notify` without a permission check; the check above satisfies it at runtime.
- Do not ask for the permission on app start; ask when the user taps something that needs it.
