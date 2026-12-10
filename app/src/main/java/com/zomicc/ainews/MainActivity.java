package com.zomicc.ainews;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceError;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import java.io.File;

public class MainActivity extends Activity {
    private WebView wv;
    private ProgressBar progress;
    private static final String AIHOT = "https://aihot.news";
    private static final String PURE_PATH = "/sdcard/NanoMuse_workspace/ai-pure/index.html";
    private static final int REQ_ALL_FILES = 1;
    private boolean pendingPure = false;
    private boolean loadErrored = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        // 顶栏：AIHOT / 纯净源 / ↻
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);

        Button bAihot = new Button(this);
        bAihot.setText("AIHOT");
        bAihot.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { wv.loadUrl(AIHOT); }
        });

        Button bPure = new Button(this);
        bPure.setText("纯净源");
        bPure.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { loadPure(); }
        });

        Button bRefresh = new Button(this);
        bRefresh.setText("↻");
        bRefresh.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { wv.reload(); }
        });

        LinearLayout.LayoutParams bpWide = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        LinearLayout.LayoutParams bpSmall = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT);
        bar.addView(bAihot, bpWide);
        bar.addView(bPure, bpWide);
        bar.addView(bRefresh, bpSmall);

        // 顶部细进度条
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setLayoutParams(new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 6));
        progress.setMax(100);
        progress.getProgressDrawable().setColorFilter(0xFF0f766e, android.graphics.PorterDuff.Mode.SRC_IN);

        wv = new WebView(this);
        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        wv.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String url = request.getUrl().toString();
                if ("open-permission".equals(url)) { requestAllFiles(); return true; }
                return false;
            }
            @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                loadErrored = false; progress.setVisibility(View.VISIBLE);
            }
            @Override public void onPageFinished(WebView view, String url) {
                progress.setVisibility(View.GONE);
                if (loadErrored && PURE_PATH.replaceFirst("^file://", "").equals(view.getUrl().replaceFirst("^file://", ""))) {
                    loadPure(); // 纯净源文件刚生成/恢复时自动重载
                }
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    loadErrored = true;
                    view.loadData("<html><head><meta charset='utf-8'></head>"
                        + "<body style='font-family:sans-serif;padding:32px;text-align:center'>"
                        + "<h2>加载失败</h2><p>网络不可用或页面出错。</p>"
                        + "<p><a href='retry'><b>重试</b></a></p></body></html>", "text/html; charset=utf-8", null);
                }
            }
        });
        wv.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView view, int newProgress) { progress.setProgress(newProgress); }
        });

        root.addView(bar, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        root.addView(progress, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 6));
        root.addView(wv, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        setContentView(root);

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
                    + "<p>让 nanoMuse 生成今日纯净简报后，回到这里点「↻」刷新。</p>"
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
