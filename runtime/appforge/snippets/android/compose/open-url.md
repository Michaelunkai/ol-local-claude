# Compose: open a URL in the browser

## When to use
Links to a website, a store page, a privacy policy, or a mail/phone link (`mailto:`, `tel:`).

## Files to change
- Add `OpenUrlDemo.kt`. Set `package` to your applicationId.
- Show `OpenUrlDemo()` from `MainScreen.kt`.

## Code
```kotlin path=OpenUrlDemo.kt
package com.example.app

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

/** Returns false when no app can handle the link (for example no browser installed). */
fun openUrl(context: Context, url: String): Boolean {
    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
    return try {
        context.startActivity(intent)
        true
    } catch (e: ActivityNotFoundException) {
        false
    }
}

@Composable
fun OpenUrlDemo() {
    val context = LocalContext.current
    Column(modifier = Modifier.padding(16.dp)) {
        Button(onClick = { openUrl(context, "https://developer.android.com") }) {
            Text("Open developer site")
        }
    }
}
```

## Test idea
Unit-test nothing here; check that `openUrl(ctx, "https://example.com")` returns true on a device with a browser, and `openUrl(ctx, "xyz://nothing")` returns false.

## DEMANDS line example
`- [ ] Link opens the website | manual proof: OpenUrlDemo.kt openUrl`

## Pitfalls
- Only http/https/mailto/tel links are safe; validate user-typed URLs before opening them.
- Android 11+ package visibility: `ACTION_VIEW` for http works without a `<queries>` entry, but for custom schemes add `<queries>` to the manifest.
- Use `Uri.parse`, not string concatenation, so special characters are escaped.
