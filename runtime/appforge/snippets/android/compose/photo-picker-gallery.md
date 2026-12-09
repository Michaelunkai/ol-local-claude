# Compose: pick an image from the gallery (Android Photo Picker)

## When to use
Avatar, background, attach a picture. The system Photo Picker needs NO storage permission and works on API 24+ through the Activity result API.

## Files to change
- Add `PhotoPickerDemo.kt`. Set `package` to your applicationId.
- Show `PhotoPickerDemo()` from `MainScreen.kt`.

## Code
```kotlin path=PhotoPickerDemo.kt
package com.example.app

import android.graphics.BitmapFactory
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

@Composable
fun PhotoPickerDemo() {
    val context = LocalContext.current
    var image by remember { mutableStateOf<ImageBitmap?>(null) }

    val picker = rememberLauncherForActivityResult(
        ActivityResultContracts.PickVisualMedia()
    ) { uri: Uri? ->
        if (uri != null) {
            // Decode on the main thread only for small images; for big photos decode with a sample size.
            image = context.contentResolver.openInputStream(uri)?.use { stream ->
                BitmapFactory.decodeStream(stream)
            }?.asImageBitmap()
        }
    }

    Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Button(onClick = {
            picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
        }) { Text("Pick image") }

        val current = image
        if (current != null) {
            Image(
                bitmap = current,
                contentDescription = "Picked image",
                modifier = Modifier.fillMaxWidth().height(240.dp),
            )
        } else {
            Text("No image picked yet")
        }
    }
}
```

## Test idea
Tap "Pick image", choose a photo, expect the preview. Nothing to unit-test; manual proof.

## DEMANDS line example
`- [ ] User can pick a photo from the gallery | manual proof: PhotoPickerDemo.kt PickVisualMedia`

## Pitfalls
- Do not add READ_MEDIA_IMAGES for the picker; it is not needed.
- Large photos (12 MP) can exceed memory when decoded at full size: use `BitmapFactory.Options.inSampleSize` (for example 4) before decoding.
- The picked `Uri` is valid only while the app has access; copy the data if you need it later.
