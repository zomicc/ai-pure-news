package com.zomicc.ainews;

import android.app.Application;
import android.os.Handler;
import android.os.Looper;
import android.webkit.WebView;
import android.webkit.WebSettings;

public class App extends Application {
    private static boolean sWarmed = false;

    @Override
    public void onCreate() {
        super.onCreate();
        // WebView 预热：把 chromium 首次初始化挪到启动最早期，
        // 首次打开网页的耗时可降低约 30-50%（初始化通常耗时 200-400ms）。
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override public void run() {
                if (sWarmed) return;
                sWarmed = true;
                try {
                    WebView w = new WebView(getApplicationContext());
                    WebSettings st = w.getSettings();
                    st.setJavaScriptEnabled(true);
                    w.loadUrl("about:blank");
                    w.destroy();
                } catch (Throwable ignored) {
                }
            }
        });
    }
}
