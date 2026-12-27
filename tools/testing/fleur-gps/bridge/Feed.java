// SPDX-License-Identifier: GPL-2.0-only
package org.fleur.gnss;

import android.app.*;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.location.*;
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.os.IBinder;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ArrayBlockingQueue;

public final class Feed extends Service {
    static volatile String status = "Передача выключена";
    static volatile boolean active;
    private volatile boolean running;
    private volatile LocalSocket current;
    private Thread writer;
    private LocationManager gps;
    private final ArrayBlockingQueue<byte[]> queue = new ArrayBlockingQueue<>(8);
    private final LocationListener listener = location -> {};
    private final OnNmeaMessageListener nmea = (line, timestamp) -> {
        if (!running || !allowed()) return;
        line = line.trim();
        if (line.length() > 128 || !line.matches("\\$(GN|GP)(GGA|RMC),[ -~]+\\*[0-9a-fA-F]{2}")) return;
        queue.offer((line + "\r\n").getBytes(StandardCharsets.US_ASCII));
    };

    private boolean allowed() {
        return checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION)
            == PackageManager.PERMISSION_GRANTED && gps.isProviderEnabled(LocationManager.GPS_PROVIDER);
    }

    private void send() {
        while (running) {
            try (LocalSocket sock = new LocalSocket()) {
                current = sock;
                sock.connect(new LocalSocketAddress("/dev/fleur-nmea", LocalSocketAddress.Namespace.FILESYSTEM));
                if (sock.getPeerCredentials().getUid() != 0) throw new IOException();
                sock.setSoTimeout(2000);
                queue.clear();
                if (running) status = "Ожидание сигнала GPS";
                while (running) {
                    byte[] data = queue.take();
                    if (running && allowed()) {
                        sock.getOutputStream().write(data);
                        if (running) status = "Передача NMEA включена";
                    }
                }
            } catch (InterruptedException e) {
                return;
            } catch (IOException | SecurityException e) {
                if (running) status = "Нет связи с локальной службой Debian";
                try { Thread.sleep(3000); } catch (InterruptedException stop) { return; }
            } finally { current = null; }
        }
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        if (active) return START_NOT_STICKY;
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("gps", "Передача GPS", NotificationManager.IMPORTANCE_LOW));
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, Main.class), PendingIntent.FLAG_IMMUTABLE);
        startForeground(1, new Notification.Builder(this, "gps").setSmallIcon(android.R.drawable.ic_menu_mylocation)
            .setContentTitle("GPS для Debian").setContentText("Нажмите, чтобы остановить передачу в приложении")
            .setContentIntent(open).setOngoing(true).build());
        gps = getSystemService(LocationManager.class);
        try {
            if (!allowed() || !gps.addNmeaListener(getMainExecutor(), nmea)) {
                status = "Проверьте GPS и разрешение точной геолокации";
                stopSelf();
                return START_NOT_STICKY;
            }
            gps.requestLocationUpdates(LocationManager.GPS_PROVIDER, 1000L, 0f, listener);
            running = active = true;
            writer = new Thread(this::send, "local-nmea");
            writer.start();
        } catch (IllegalArgumentException | SecurityException e) {
            status = "GPS недоступен";
            stopSelf();
        }
        return START_NOT_STICKY;
    }
    @Override public void onDestroy() {
        running = false;
        if (writer != null) writer.interrupt();
        LocalSocket sock = current;
        if (sock != null) try { sock.close(); } catch (IOException ignored) {}
        if (gps != null) {
            gps.removeUpdates(listener);
            gps.removeNmeaListener(nmea);
        }
        queue.clear();
        if (active) status = "Передача выключена";
        active = false;
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent i) { return null; }
}
