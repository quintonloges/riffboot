package org.riffboot.launcher;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.net.Uri;
import android.view.ViewGroup;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.CookieManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.Toast;

import org.riffboot.launcher.provider.CloneHeroProvider;
import org.riffboot.launcher.provider.ReleaseMetadata;

import java.io.InputStream;
import java.io.ByteArrayInputStream;

public final class EulaActivity extends Activity {
    private WebView webView;
    private Uri canonical;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        ReleaseMetadata release;
        try (InputStream input = getAssets().open(CloneHeroProvider.ASSET_NAME)) {
            release = CloneHeroProvider.load(input);
        } catch (Exception error) {
            Toast.makeText(this, "Official EULA metadata is unavailable", Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        canonical = Uri.parse(release.eulaUrl());

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        Button close = new Button(this);
        close.setText("Close EULA");
        close.setOnClickListener(view -> finish());
        root.addView(close, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        try {
            webView = new WebView(this);
            WebSettings settings = webView.getSettings();
            settings.setJavaScriptEnabled(false);
            settings.setAllowFileAccess(false);
            settings.setAllowContentAccess(false);
            settings.setDomStorageEnabled(false);
            settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
            settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
            settings.setSupportMultipleWindows(false);
            settings.setGeolocationEnabled(false);
            settings.setMediaPlaybackRequiresUserGesture(true);
            settings.setSafeBrowsingEnabled(false);
            disableFormStorage(settings);
            CookieManager cookies = CookieManager.getInstance();
            cookies.setAcceptCookie(false);
            cookies.setAcceptThirdPartyCookies(webView, false);
            webView.setBackgroundColor(Color.WHITE);
            webView.setWebViewClient(new LockedClient());
            root.addView(webView, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
            setContentView(root);
            webView.loadUrl(release.eulaUrl());
        } catch (RuntimeException error) {
            Toast.makeText(this, "Android WebView is unavailable on this image", Toast.LENGTH_LONG).show();
            finish();
        }
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.stopLoading();
            webView.destroy();
        }
        super.onDestroy();
    }

    private boolean isCanonical(Uri value) {
        return isOfficialOrigin(value)
                && canonical.getPath().equals(value.getPath())
                && equal(canonical.getQuery(), value.getQuery());
    }

    private boolean isOfficialOrigin(Uri value) {
        return value != null
                && "https".equalsIgnoreCase(value.getScheme())
                && value.getUserInfo() == null
                && (value.getPort() == -1 || value.getPort() == 443)
                && canonical.getHost().equalsIgnoreCase(value.getHost());
    }

    private static boolean equal(String first, String second) {
        return first == null ? second == null : first.equals(second);
    }

    @SuppressWarnings("deprecation")
    private static void disableFormStorage(WebSettings settings) {
        settings.setSaveFormData(false);
    }

    private static WebResourceResponse blockedResource() {
        return new WebResourceResponse(
                "text/plain", "UTF-8", new ByteArrayInputStream(new byte[0]));
    }

    private final class LockedClient extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            return blockUnlessCanonical(request.getUrl());
        }

        @Override
        @SuppressWarnings("deprecation")
        public boolean shouldOverrideUrlLoading(WebView view, String url) {
            return blockUnlessCanonical(Uri.parse(url));
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(
                WebView view, WebResourceRequest request) {
            return isOfficialOrigin(request.getUrl()) ? null : blockedResource();
        }

        @Override
        @SuppressWarnings("deprecation")
        public WebResourceResponse shouldInterceptRequest(WebView view, String url) {
            return isOfficialOrigin(Uri.parse(url)) ? null : blockedResource();
        }

        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            if (view.getParent() instanceof ViewGroup) {
                ((ViewGroup) view.getParent()).removeView(view);
            }
            view.destroy();
            if (webView == view) webView = null;
            Toast.makeText(EulaActivity.this,
                    "The EULA viewer stopped. You can reopen it safely.", Toast.LENGTH_LONG).show();
            finish();
            return true;
        }

        private boolean blockUnlessCanonical(Uri uri) {
            if (isCanonical(uri)) return false;
            Toast.makeText(EulaActivity.this,
                    "Only the official Clone Hero EULA is available here", Toast.LENGTH_SHORT).show();
            return true;
        }
    }
}
