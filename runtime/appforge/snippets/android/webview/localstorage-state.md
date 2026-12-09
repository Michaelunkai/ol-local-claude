# WebView: keep app state in localStorage (survives app restarts)

## When to use
The UI is a web app in a WebView and it needs to remember data (counter, list, settings) between app launches without a native database.

## Files to change
- Add `WebStorageActivity.java`. Set `package` to your applicationId.
- Make the activity the launcher or register it in `AndroidManifest.xml`.

## Code
```java path=WebStorageActivity.java
package com.example.app;

import android.annotation.SuppressLint;
import android.os.Bundle;
import android.webkit.WebSettings;
import android.webkit.WebView;

import androidx.appcompat.app.AppCompatActivity;

public class WebStorageActivity extends AppCompatActivity {

    // Same origin on every launch: localStorage is per origin.
    private static final String BASE_URL = "https://app.local/";

    private static final String HTML =
            "<html><body style='font-family:sans-serif;padding:16px'>"
            + "<h1>Counter</h1>"
            + "<p id='n' style='font-size:32px'></p>"
            + "<button style='min-height:48px;font-size:20px' onclick=\"bump()\">+1</button>"
            + "<script>"
            + "function show(){document.getElementById('n').textContent = localStorage.getItem('count') || '0';}"
            + "function bump(){var n = (parseInt(localStorage.getItem('count')||'0',10)+1);"
            + "localStorage.setItem('count', String(n)); show();}"
            + "show();"
            + "</script></body></html>";

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        WebView web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);   // localStorage is OFF unless you enable it
        web.loadDataWithBaseURL(BASE_URL, HTML, "text/html", "UTF-8", null);
        setContentView(web);
    }

    /** Read a stored value from Java, e.g. to show it in a native title. */
    public static void readCount(WebView web, java.util.function.Consumer<String> onValue) {
        web.evaluateJavascript("localStorage.getItem('count')", value -> onValue.accept(value));
    }
}
```

## Test idea
Tap +1 three times, force-close the app, reopen: the counter shows 3. Call `readCount` from a test and expect `"\"3\""` (evaluateJavascript returns a JSON string).

## DEMANDS line example
`- [ ] Counter survives app restart | flow: tap "+1"; expect "1"` (then restart the app and expect "1" again)

## Pitfalls
- `setDomStorageEnabled(true)` is required; without it `localStorage` throws or is undefined.
- A `loadDataWithBaseURL(null, ...)` page has no origin, so localStorage is unreliable. Always give a base URL like `https://app.local/` (as above) or load from `file:///android_asset/`.
- `evaluateJavascript` returns JSON text: strings come back with quotes.
- localStorage is capped (about 5 MB); store big data in a native file.
