// SPDX-License-Identifier: GPL-2.0-only
package org.fleur.gnss;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.widget.*;

public final class Main extends Activity {
    private final Handler timer = new Handler(android.os.Looper.getMainLooper());
    private TextView status;
    private Button toggle;
    private final Runnable refresh = new Runnable() {
        public void run() {
            status.setText(Feed.status);
            toggle.setText(Feed.active ? "Остановить передачу" : "Передавать в Debian");
            timer.postDelayed(this, 500);
        }
    };
    private void enable() {
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) {
            startForegroundService(new Intent(this, Feed.class));
        } else {
            Feed.status = "Нужно разрешение на точное местоположение";
        }
    }
    @Override public void onRequestPermissionsResult(int code, String[] p, int[] r) {
        super.onRequestPermissionsResult(code,p,r);
        if (code == 7) enable();
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        ScrollView scroll = new ScrollView(this);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(20 * getResources().getDisplayMetrics().density);
        box.setPadding(pad, 2*pad, pad, pad);
        TextView title = new TextView(this);
        title.setText("GPS для Debian");
        title.setTextSize(26);
        box.addView(title);
        TextView description = new TextView(this);
        description.setText("Точное местоположение передаётся в GeoClue только на этом телефоне. Передача продолжится в фоне до остановки. После перезагрузки она выключена.");
        description.setTextSize(16);
        description.setPadding(0, pad, 0, pad);
        box.addView(description);
        status = new TextView(this);
        status.setTextSize(18);
        status.setPadding(0, 0, 0, pad);
        box.addView(status);
        toggle = new Button(this);
        toggle.setAllCaps(false);
        toggle.setOnClickListener(v -> {
            if (Feed.active) {
                stopService(new Intent(this, Feed.class));
            } else if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.ACCESS_COARSE_LOCATION,
                    Manifest.permission.ACCESS_FINE_LOCATION}, 7);
            } else enable();
        });
        box.addView(toggle);
        scroll.addView(box);
        setContentView(scroll);
    }
    @Override protected void onResume() { super.onResume(); refresh.run(); }
    @Override protected void onPause() { timer.removeCallbacks(refresh); super.onPause(); }
}
