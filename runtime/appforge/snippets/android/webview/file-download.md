# WebView: file download through the system DownloadManager

## When to use
A web page links to a file (CSV export, PDF, image) and the user must save it to the phone. The WebView alone does not save files.

## Files to change
- `app/src/main/AndroidManifest.xml`, inside `<manifest>` (needed for any network download):
```xml
<uses-permission android:name="android.permission.INTERNET" />
```
- Add `WebDownloadActivity.java`. Set `package` to your applicationId.

## Code
```java path=WebDownloadActivity.java
package com.example.app;

import android.annotation.SuppressLint;
import android.app.DownloadManager;
import android.os.Bundle;
import android.os.Environment;
import android.net.Uri;
import android.webkit.URLUtil;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

public class WebDownloadActivity extends AppCompatActivity {

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        WebView web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);

        // Called instead of navigating when the page links to a downloadable file.
        web.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) ->
                startDownload(url, userAgent, contentDisposition, mimeType));

        web.loadDataWithBaseURL(null,
                "<html><body><a href='https://example.com/data.csv' style='font-size:20px'>Download CSV</a></body></html>",
                "text/html", "UTF-8", null);
        setContentView(web);
    }

    private void startDownload(String url, String userAgent, String contentDisposition, String mimeType) {
        String fileName = URLUtil.guessFileName(url, contentDisposition, mimeType);

        DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
        request.addRequestHeader("User-Agent", userAgent);
        request.setMimeType(mimeType);
        request.setTitle(fileName);
        request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
        // App-specific Downloads folder: no storage permission needed.
        request.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, fileName);

        DownloadManager manager = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
        manager.enqueue(request);
        Toast.makeText(this, "Downloading " + fileName, Toast.LENGTH_SHORT).show();
    }
}
```

## Test idea
Tap "Download CSV": a notification shows progress, then "Download complete". The file is in the app's Android/data/.../files/Download folder.

## DEMANDS line example
`- [ ] Tapping the export link downloads the file | flow: tap "Download CSV"; expect "Downloading"`

## Pitfalls
- Without INTERNET in the manifest the download fails silently with an error notification.
- Only download links you trust; the listener fires for any file link the page shows.
- `DOWNLOAD_SERVICE` is a Context constant; do not use the string "download".
- Files saved here are in app storage: other apps cannot see them without a share action.
