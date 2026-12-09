# Compose: share text with the system share sheet

## When to use
Share a score, a link, or an export with any installed app (messages, mail, notes).

## Files to change
- Add `ShareDemo.kt`. Set `package` to your applicationId.
- Show `ShareDemo()` from `MainScreen.kt`.

## Code
```kotlin path=ShareDemo.kt
package com.example.app

import android.content.Context
import android.content.Intent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

/** Opens the system chooser. Pass an Activity context (LocalContext in Compose is one). */
fun shareText(context: Context, text: String, subject: String = "") {
    val send = Intent(Intent.ACTION_SEND).apply {
        type = "text/plain"
        putExtra(Intent.EXTRA_TEXT, text)
        if (subject.isNotEmpty()) putExtra(Intent.EXTRA_SUBJECT, subject)
    }
    context.startActivity(Intent.createChooser(send, "Share via"))
}

@Composable
fun ShareDemo() {
    val context = LocalContext.current
    Column(modifier = Modifier.padding(16.dp)) {
        Button(onClick = { shareText(context, "My score is 42 in Snip!", "My score") }) {
            Text("Share score")
        }
    }
}
```

## Test idea
Tap the button on a device: the chooser lists apps and the text is pre-filled. Instrumented test can check the intent with Espresso Intents.

## DEMANDS line example
`- [ ] Share button opens the share sheet | manual proof: ShareDemo.kt shareText`

## Pitfalls
- No permission needed for ACTION_SEND.
- From a non-Activity context you must add `Intent.FLAG_ACTIVITY_NEW_TASK`; with `LocalContext` inside an Activity it is not needed.
- For files, use `FileProvider` and `ACTION_SEND` with `Intent.EXTRA_STREAM`; text is the easy path.
