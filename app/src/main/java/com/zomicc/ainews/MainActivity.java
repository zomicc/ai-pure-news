package com.zomicc.ainews;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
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
import android.widget.Toast;
import java.io.File;
import java.io.FileInputStream;
import java.io.ByteArrayOutputStream;

public class MainActivity extends Activity {
    private WebView wv;
    private ProgressBar progress;
    private Button bRefresh;
    private static final String AIHOT = "https://aihot.news";
    private static final String[] PURE_PATHS = {
            "/storage/emulated/0/NanoMuse_workspace/ai-pure/index.html",
            "/sdcard/NanoMuse_workspace/ai-pure/index.html"
    };
    private static final int REQ_ALL_FILES = 1;
    private boolean pendingPermReq = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);

        Button bAihot = new Button(this);
        bAihot.setText("AIHOT");
        bAihot.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { wv.loadUrl(AIHOT); }
        });

        Button bPure = new Button(this);
        bPure.setText("信息过滤聚合");
        bPure.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { loadPure(); }
        });

        bRefresh = new Button(this);
        bRefresh.setText("↻");
        bRefresh.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { doRefresh(); }
        });

        LinearLayout.LayoutParams wide = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        LinearLayout.LayoutParams small = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT);
        bar.addView(bAihot, wide);
        bar.addView(bPure, wide);
        bar.addView(bRefresh, small);

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.getProgressDrawable().setColorFilter(0xFF0f766e, android.graphics.PorterDuff.Mode.SRC_IN);

        wv = new WebView(this);
        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        wv.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String url = request.getUrl().toString();
                if ("open-permission".equals(url)) { requestAllFiles(); return true; }
                if ("retry".equals(url)) { loadPure(); return true; }
                if ("reload".equals(url)) { wv.loadUrl(AIHOT); return true; }
                return false;
            }
            @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                progress.setVisibility(View.VISIBLE);
                progress.setProgress(15);
            }
            @Override public void onPageFinished(WebView view, String url) {
                progress.setVisibility(View.GONE);
                endRefresh();
                Toast.makeText(MainActivity.this, "已刷新 ✓", Toast.LENGTH_SHORT).show();
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    progress.setVisibility(View.GONE);
                    endRefresh();
                    showError(String.valueOf(error.getDescription()));
                }
            }
        });
        wv.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView view, int p) { progress.setProgress(p); }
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

    private void doRefresh() {
        bRefresh.setText("刷新中…");
        bRefresh.setEnabled(false);
        progress.setVisibility(View.VISIBLE);
        progress.setProgress(10);
        wv.reload();
        // file:// 等 loadData 类加载可能不触发 onPageStarted，兜底 4 秒后结束
        wv.postDelayed(new Runnable() {
            @Override public void run() { endRefresh(); }
        }, 4000);
    }

    private void endRefresh() {
        if (bRefresh != null) { bRefresh.setText("↻"); bRefresh.setEnabled(true); }
        progress.setVisibility(View.GONE);
    }

    private void loadPure() {
        File found = null;
        for (String p : PURE_PATHS) {
            File f = new File(p);
            if (f.exists() && f.canRead()) { found = f; break; }
        }
        if (found == null) {
            if (!hasAllFiles() && !pendingPermReq) {
                pendingPermReq = true;
                requestAllFiles();
                return;
            }
            showNoData();
            return;
        }
        try {
            FileInputStream in = new FileInputStream(found);
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
            in.close();
            String html = new String(bos.toByteArray(), "UTF-8");
            wv.loadDataWithBaseURL("https://local.ai-pure/", html, "text/html", "UTF-8", null);
        } catch (Throwable t) {
            showNoData();
        }
    }

    private boolean hasAllFiles() {
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            try { return Environment.isExternalStorageManager(); } catch (Throwable t) { return false; }
        }
        return true;
    }

    private void showNoData() {
        String diag = "<p style='color:#888;font-size:12px'>诊断：文件未找到或无读取权限<br>"
                + "查找路径：" + PURE_PATHS[0] + "</p>";
        wv.loadDataWithBaseURL("https://local.ai-pure/",
                "<html><head><meta charset='utf-8'></head>"
                + "<body style='font-family:sans-serif;padding:24px'>"
                + "<h2>暂无今日简报</h2>"
                + "<p>点下方链接授权「所有文件访问」，然后点 ↻ 刷新。</p>"
                + "<p><a href='open-permission'><b>点此授权「所有文件访问」</b></a></p>"
                + "<p><a href='retry'>重试</a></p>" + diag
                + "</body></html>", "text/html", "UTF-8", null);
    }

    private void showError(String desc) {
        wv.loadDataWithBaseURL("https://local.ai-pure/",
                "<html><head><meta charset='utf-8'></head>"
                + "<body style='font-family:sans-serif;padding:32px;text-align:center'>"
                + "<h2>加载失败</h2><p>" + (desc == null ? "" : desc) + "</p>"
                + "<p><a href='reload'>重新加载 AIHOT</a></p>"
                + "<p><a href='retry'>打开信息过滤聚合</a></p>"
                + "</body></html>", "text/html", "UTF-8", null);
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
        if (requestCode == REQ_ALL_FILES) { pendingPermReq = false; loadPure(); }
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
