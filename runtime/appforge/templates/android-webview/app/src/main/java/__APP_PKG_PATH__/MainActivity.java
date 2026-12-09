package __APP_PKG__;

import android.app.Activity;
import android.net.Uri;
import android.os.Bundle;
import android.view.ViewGroup;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import java.io.IOException;
import java.io.InputStream;

/**
 * Full-screen WebView that shows the web app in app/src/main/assets/www/.
 * Do not put UI code here: edit index.html, style.css, app.js, logic.mjs instead.
 */
public class MainActivity extends Activity {

    // Assets are served from this https origin (so ES modules and localStorage work).
    private static final String HOST = "appassets.androidplatform.net";
    private static final String START_URL = "https://" + HOST + "/assets/www/index.html";

    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return serveAsset(request.getUrl());
            }
        });

        // Keep system bars from covering the page (edge-to-edge is enforced on targetSdk 36).
        FrameLayout root = new FrameLayout(this);
        root.setFitsSystemWindows(true);
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);

        webView.loadUrl(START_URL);
    }

    // Serves files from app/src/main/assets/<path> for https://appassets.androidplatform.net/assets/<path>.
    private WebResourceResponse serveAsset(Uri uri) {
        String path = uri.getPath();
        if (!HOST.equals(uri.getHost()) || path == null || !path.startsWith("/assets/")) {
            return null; // let the WebView handle anything else (there should be nothing else)
        }
        String assetPath = path.substring("/assets/".length());
        if (assetPath.isEmpty() || assetPath.endsWith("/") || assetPath.contains("..")) {
            return null;
        }
        try {
            InputStream in = getAssets().open(assetPath);
            return new WebResourceResponse(mimeFor(assetPath), "utf-8", in);
        } catch (IOException e) {
            return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", null,
                    new java.io.ByteArrayInputStream(new byte[0]));
        }
    }

    private static String mimeFor(String path) {
        if (path.endsWith(".html")) return "text/html";
        if (path.endsWith(".css")) return "text/css";
        if (path.endsWith(".js") || path.endsWith(".mjs")) return "text/javascript";
        if (path.endsWith(".json")) return "application/json";
        if (path.endsWith(".svg")) return "image/svg+xml";
        if (path.endsWith(".png")) return "image/png";
        if (path.endsWith(".webp")) return "image/webp";
        return "application/octet-stream";
    }

    // Back button goes back in the web app's history first, then closes the app.
    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
