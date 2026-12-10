package com.zomicc.ainews;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import java.io.File;

public class MainActivity extends Activity {
    private WebView wv;
    private static final String AIHOT = "https://aihot.news";
    private static final String PURE_PATH = "/sdcard/NanoMuse_workspace/ai-pure/index.html";
    private static final int REQ_ALL_FILES = 1;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);

        Button bAihot = new Button(this);
        bAihot.setText("AIHOT");
        Button bPure = new Button(this);
        bPure.setText("纯净源");

        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        bar.addView(bAihot, bp);
        bar.addView(bPure, bp);

        wv = new WebView(this);
        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        wv.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if ("open-permission".equals(url)) {
                    requestAllFiles();
                    return true;
                }
                return false;
            }
        });
        wv.setWebChromeClient(new WebChromeClient());

        root.addView(bar, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        root.addView(wv, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.MATCH_PARENT));

        setContentView(root);

        bAihot.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { wv.loadUrl(AIHOT); }
        });
        bPure.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { loadPure(); }
        });

        wv.loadUrl(AIHOT);
    }

    private void loadPure() {
        File f = new File(PURE_PATH);
        if (f.exists()) {
            wv.loadUrl("file://" + f.getAbsolutePath());
        } else {
            wv.loadData("<html><head><meta charset='utf-8'></head>"
                    + "<body style='font-family:sans-serif;padding:24px'>"
                    + "<h2>暂无今日简报</h2>"
                    + "<p>让 nanoMuse 生成今日纯净简报后，回到这里刷新即可。</p>"
                    + "<p>若始终无法读取，<a href='open-permission'>点此授权「所有文件访问」</a>。</p>"
                    + "</body></html>", "text/html; charset=utf-8", null);
        }
    }

    private void requestAllFiles() {
        try {
            startActivityForResult(new Intent(
                    android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                    Uri.parse("package:" + getPackageName())), REQ_ALL_FILES);
        } catch (Exception e) {
            try {
                startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
            } catch (Exception ignored) { }
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_ALL_FILES) loadPure();
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK && wv != null && wv.canGoBack()) {
            wv.goBack();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }
}
