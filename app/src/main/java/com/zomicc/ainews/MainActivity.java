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
    private static final String[] AGENT_PATHS = {
            "/storage/emulated/0/NanoMuse_workspace/ai-pure/agent.html",
            "/sdcard/NanoMuse_workspace/ai-pure/agent.html"
    };
    private static final int REQ_ALL_FILES = 1;
    private boolean pendingPermReq = false;
    private int mode = 0;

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
            @Override public void onClick(View v) { mode = 0; wv.loadUrl(AIHOT); }
        });

        Button bPure = new Button(this);
        bPure.setText("过滤聚合");
        bPure.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { mode = 1; loadPure(); }
        });

        Button bAgent = new Button(this);
        bAgent.setText("智能体");
        bAgent.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { mode = 2; loadAgent(); }
        });

        bRefresh = new Button(this);
        bRefresh.setText("↻");
        bRefresh.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                if (mode == 1) { loadPure(); }
                else if (mode == 2) { loadAgent(); }
                else { wv.reload(); }
                Toast.makeText(MainActivity.this, "已刷新 ✓", Toast.LENGTH_SHORT).show();
            }
        });

        LinearLayout.LayoutParams wide = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        LinearLayout.LayoutParams small = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.MATCH_PARENT);
        bar.addView(bAihot, wide);
        bar.addView(bPure, wide);
        bar.addView(bAgent, wide);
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
                if ("retry".equals(url)) { if (mode == 2) loadAgent(); else loadPure(); return true; }
                if ("reload".equals(url)) { wv.loadUrl(AIHOT); return true; }
                if (url.startsWith("ds:")) { handleDeepSeek(url.substring(3)); return true; }
                if (url.startsWith("http")) {
                    boolean internal = url.contains("aihot.news") || url.startsWith("https://local.ai-pure/");
                    if (!internal) {
                        try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); }
                        catch (Exception ignored) { }
                        return true;
                    }
                }
                return false;
            }
            @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                progress.setVisibility(View.VISIBLE);
                progress.setProgress(15);
            }
            @Override public void onPageFinished(WebView view, String url) {
                progress.setVisibility(View.GONE);
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    progress.setVisibility(View.GONE);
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

    /** 处理 ds:标题|链接 —— 复制提问词 + 拉起 DeepSeek */
    private void handleDeepSeek(String payload) {
        String dTitle = "", dLink = "";
        try {
            String[] parts = java.net.URLDecoder.decode(payload, "UTF-8").split("\\|", 2);
            dTitle = parts[0];
            if (parts.length > 1) dLink = parts[1];
        } catch (Exception ignored) { }
        String ask = "这条 AI 资讯：【" + dTitle + "】 " + dLink
                + "\n\n请帮我：1) 梳理来龙去脉与关键事实（注明哪些未经证实）；"
                + "2) 分析对一名做 AI Agent / 多智能体开发的全栈工程师有什么影响；"
                + "3) 给出值得继续追问的 3 个问题。";
        android.content.ClipboardManager cb = (android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        cb.setPrimaryClip(android.content.ClipData.newPlainText("ai-pure", ask));
        Intent di = deepseekIntent();
        Toast.makeText(this, di != null
                ? "提问已复制，粘贴发送即可"
                : "提问已复制；未找到本地 DeepSeek，已打开网页版",
                Toast.LENGTH_LONG).show();
        if (di != null) startActivity(di);
        else wv.loadUrl("https://chat.deepseek.com/");
    }

    /** 找到 DeepSeek：记忆包名优先 → 常见包名 → 全盘扫描。找到即永久记忆 */
    private Intent deepseekIntent() {
        String pkg = deepseekPkg();
        if (pkg == null) return null;
        android.content.SharedPreferences sp = getSharedPreferences("ai-pure", MODE_PRIVATE);
        if (!sp.getBoolean("ds_pkg_known", false)) {
            sp.edit().putBoolean("ds_pkg_known", true).apply();
            Toast.makeText(this, "已记住 DeepSeek（" + pkg + "），以后直接打开", Toast.LENGTH_LONG).show();
        }
        return getPackageManager().getLaunchIntentForPackage(pkg);
    }

    private String deepseekPkg() {
        android.content.pm.PackageManager pm = getPackageManager();
        android.content.SharedPreferences sp = getSharedPreferences("ai-pure", MODE_PRIVATE);
        String saved = sp.getString("ds_pkg", "");
        if (!saved.isEmpty()) {
            if (pm.getLaunchIntentForPackage(saved) != null) return saved;
            sp.edit().remove("ds_pkg").apply();
        }
        String[] cands = {"com.deepseek.chat", "com.deepseek.ai", "com.deepseek",
                          "ai.deepseek", "com.deepseek.chat.cn", "com.deepseek.chatbase"};
        for (String c : cands) {
            if (pm.getLaunchIntentForPackage(c) != null) {
                sp.edit().putString("ds_pkg", c).apply();
                return c;
            }
        }
        try {
            for (android.content.pm.PackageInfo pi : pm.getInstalledPackages(0)) {
                if (pi.packageName == null) continue;
                String pn = pi.packageName.toLowerCase();
                boolean hit = pn.contains("deepseek");
                if (!hit && pi.applicationInfo != null) {
                    String lb = String.valueOf(pm.getApplicationLabel(pi.applicationInfo)).toLowerCase();
                    hit = lb.contains("deepseek");
                }
                if (hit && pm.getLaunchIntentForPackage(pi.packageName) != null) {
                    sp.edit().putString("ds_pkg", pi.packageName).apply();
                    return pi.packageName;
                }
            }
        } catch (Throwable ignored) { }
        return null;
    }

    private void loadPure() { loadLocal(PURE_PATHS, "纯净简报"); }
    private void loadAgent() { loadLocal(AGENT_PATHS, "Agent 智能体"); }

    private void loadLocal(String[] paths, String title) {
        File found = null;
        for (String p : paths) {
            File f = new File(p);
            if (f.exists() && f.canRead()) { found = f; break; }
        }
        if (found == null) {
            if (!hasAllFiles() && !pendingPermReq) {
                pendingPermReq = true;
                requestAllFiles();
                return;
            }
            wv.loadDataWithBaseURL("https://local.ai-pure/",
                    "<html><head><meta charset='utf-8'></head>"
                    + "<body style='font-family:sans-serif;padding:24px'>"
                    + "<h2>暂无" + title + "内容</h2>"
                    + "<p>让 nanoMuse 生成后，回到这里刷新。</p>"
                    + "<p><a href='open-permission'><b>点此授权「所有文件访问」</b></a></p>"
                    + "</body></html>", "text/html", "UTF-8", null);
            return;
        }
        try {
            FileInputStream in = new FileInputStream(found);
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
            in.close();
            wv.loadDataWithBaseURL("https://local.ai-pure/",
                    new String(bos.toByteArray(), "UTF-8"), "text/html", "UTF-8", null);
        } catch (Throwable t) {
            Toast.makeText(this, "读取失败：" + t.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private boolean hasAllFiles() {
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            try { return Environment.isExternalStorageManager(); } catch (Throwable t) { return false; }
        }
        return true;
    }

    private void showError(String desc) {
        wv.loadDataWithBaseURL("https://local.ai-pure/",
                "<html><head><meta charset='utf-8'></head>"
                + "<body style='font-family:sans-serif;padding:32px;text-align:center'>"
                + "<h2>加载失败</h2><p>" + (desc == null ? "" : desc) + "</p>"
                + "<p><a href='reload'>重新加载 AIHOT</a></p>"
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
