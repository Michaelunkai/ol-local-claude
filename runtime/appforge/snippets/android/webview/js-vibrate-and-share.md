# WebView: vibration and share sheet called from JavaScript

## When to use
A web-based UI that needs a buzz on a timer end or a "share my score" button. The native side does the work through a JS bridge.

## Files to change
- `app/src/main/AndroidManifest.xml`, inside `<manifest>`:
```xml
<uses-permission android:name="android.permission.VIBRATE" />
```
- Add `WebShareVibrateActivity.java`. Set `package` to your applicationId.

## Code
```java path=WebShareVibrateActivity.java
package com.example.app;

import android.annotation.SuppressLint;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;

import androidx.appcompat.app.AppCompatActivity;

public class WebShareVibrateActivity extends AppCompatActivity {

    public static class NativeBridge {
        private final AppCompatActivity activity;

        NativeBridge(AppCompatActivity activity) {
            this.activity = activity;
        }

        /** JS: Android.vibrate(120) */
        @JavascriptInterface
        public void vibrate(long millis) {
            VibrationEffect effect = VibrationEffect.createOneShot(millis, VibrationEffect.DEFAULT_AMPLITUDE);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                activity.getSystemService(VibratorManager.class).getDefaultVibrator().vibrate(effect);
            } else {
                activity.getSystemService(Vibrator.class).vibrate(effect);
            }
        }

        /** JS: Android.share("My score: 42") */
        @JavascriptInterface
        public void share(String text) {
            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType("text/plain");
            send.putExtra(Intent.EXTRA_TEXT, text);
            activity.startActivity(Intent.createChooser(send, "Share via"));
        }
    }

    private static final String HTML =
            "<html><body style='font-family:sans-serif;padding:16px'>"
            + "<button style='min-height:48px' onclick=\"Android.vibrate(120)\">Buzz</button> "
            + "<button style='min-height:48px' onclick=\"Android.share('My score: 42')\">Share</button>"
            + "</body></html>";

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        WebView web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        web.addJavascriptInterface(new NativeBridge(this), "Android");
        web.loadDataWithBaseURL(null, HTML, "text/html", "UTF-8", null);
        setContentView(web);
    }
}
```

## Test idea
Tap Buzz: the phone vibrates for 120 ms. Tap Share: the system chooser appears with "My score: 42" filled in.

## DEMANDS line example
`- [ ] Buzz button vibrates the phone | flow: tap "Buzz"; manual proof: WebShareVibrateActivity.java vibrate`

## Pitfalls
- Without VIBRATE in the manifest the call throws SecurityException inside the bridge; the page just appears to do nothing.
- JS numbers cross as `long` only if they are whole numbers: send `120`, not `120.5`.
- `addJavascriptInterface` methods run on a background thread; `startActivity` from there is fine, but UI changes are not.
- Bridge exposes native power to the page: keep the page bundled and trusted.
