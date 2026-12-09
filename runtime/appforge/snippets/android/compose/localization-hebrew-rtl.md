# Compose: localization (strings per language) and Hebrew RTL layout

## When to use
Any app that ships in more than one language. Hebrew (and Arabic) read right-to-left: the layout must mirror.

## Files to change
- `app/src/main/res/values/strings_greeting.xml` (default English), write this file:
```xml path=res/values/strings_greeting.xml
<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="greeting_title">Hello from Compose</string>
    <string name="greeting_body">This text follows the system language.</string>
</resources>
```
- `app/src/main/res/values-iw/strings_greeting.xml` (Hebrew; Android uses the `iw` qualifier for Hebrew):
```xml path=res/values-iw/strings_greeting.xml
<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="greeting_title">שלום מ-Compose</string>
    <string name="greeting_body">הטקסט הזה עוקב אחרי שפת המערכת.</string>
</resources>
```
- Add `LocalizedRtlDemo.kt`. Set `package` to your applicationId.
- Show `LocalizedRtlDemo()` from `MainScreen.kt`.

## Code
```kotlin path=LocalizedRtlDemo.kt
package com.example.app

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp

@Composable
fun LocalizedRtlDemo() {
    // Compose already mirrors the layout for an RTL system language.
    // This toggle forces RTL so you can preview Hebrew layout on an English phone.
    var forceRtl by remember { mutableStateOf(false) }
    val direction = if (forceRtl) LayoutDirection.Rtl else LayoutDirection.Ltr

    CompositionLocalProvider(LocalLayoutDirection provides direction) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(
                text = stringResource(R.string.greeting_title),
                style = MaterialTheme.typography.headlineSmall,
            )
            Text(stringResource(R.string.greeting_body))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = { forceRtl = !forceRtl }) {
                    Text(if (forceRtl) "Force LTR" else "Force RTL (preview)")
                }
            }
        }
    }
}
```

## Test idea
Switch the phone language to Hebrew: the title shows the Hebrew string and the layout mirrors. Tap "Force RTL" on an English phone to check the mirror without changing language.

## DEMANDS line example
`- [ ] App text shows in Hebrew when the phone is Hebrew | ui: "Hello from Compose"` (English check; repeat with a Hebrew phone) or `- [ ] Hebrew layout is RTL | manual proof: LocalizedRtlDemo.kt forceRtl`

## Pitfalls
- Use `values-iw` for Hebrew. `values-he` is accepted on newer Android, but `iw` works on every minSdk 26 device.
- Never hard-code text in Kotlin; every visible string goes in `res/values*/`.
- Do not use `padding(start=)` for layout that must mirror; `Modifier.padding(start = ...)` already flips in RTL, but absolute `left`/`right` do not.
- Keep the Hebrew XML file UTF-8 (the template default).
- `R.string.*` are generated: if the build says unresolved, the XML file is missing or malformed.
