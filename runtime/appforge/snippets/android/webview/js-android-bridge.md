# WebView: JS to Android bridge (addJavascriptInterface)

## When to use
The UI is HTML/JS in a WebView (the WebView kind) and the page needs a native capability: toast, file, device info. JS calls `window.Android.xxx()`.

## Files to change
- Add `WebBridgeActivity.java`. Set `package` to your applicationId.
- `AndroidManifest.xml`: the activity must be the launcher (or add `<activity android:name=".WebBridgeActivity" />`).

## Code
```java path=WebBridgeActivity.java
package com.example.app;

import android.annotation.SuppressLint;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

public class WebBridgeActivity extends AppCompatActivity {

    /** Only methods marked @JavascriptInterface are visible to JS. */
    public static class Bridge {
        private final AppCompatActivity activity;

        Bridge(AppCompatActivity activity) {
            this.activity = activity;
        }

        @JavascriptInterface
        public void toast(String message) {
            // JS bridge calls run on a background thread: hop to the UI thread.
            activity.runOnUiThread(() ->
                    Toast.makeText(activity, message, Toast.LENGTH_SHORT).show());
        }

        @JavascriptInterface
        public String appName() {
            return "Snip Bridge";
        }
    }

    private static final String HTML =
            "<html><body style='font-family:sans-serif;padding:16px'>"
            + "<h1>Bridge demo</h1>"
            + "<p id='name'></p>"
            + "<button style='min-height:48px' onclick=\"Android.toast('Hi from JS')\">Show toast</button>"
            + "<script>document.getElementById('name').textContent = 'App: ' + Android.appName();</script>"
            + "</body></html>";

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        WebView web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        web.addJavascriptInterface(new Bridge(this), "Android");
        web.loadDataWithBaseURL(null, HTML, "text/html", "UTF-8", null);
        setContentView(web);
    }
}
```

## Test idea
Open the screen: the "App: Snip Bridge" line appears (proves JS -> Java read). Tap "Show toast": the toast appears (proves JS -> Java call). Both work offline.

## DEMANDS line example
`- [ ] Tapping the button shows a toast from JS | flow: tap "Show toast"; expect "Hi from JS"`

## Pitfalls
- Every page in that WebView can call the bridge. Load only your own bundled HTML (`file:///android_asset/` or `https://appassets.androidplatform.net/`), never arbitrary web pages.
- Return values must be simple types (String, number, boolean); complex objects come back as strings.
- Call `runOnUiThread` for anything that touches views.
- Set `setJavaScriptEnabled(true)` before loading or the page shows raw script.
