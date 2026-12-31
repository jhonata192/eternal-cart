package org.eternalcart;

import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.view.Surface;
import android.view.WindowManager;

/**
 * Acelerometro sem proxy PythonJavaClass: o listener vive no Java e
 * o Python so le valores estaticos pela thread principal. O caminho
 * plyer cria proxy Python para o listener, que ja falhou por
 * classloader neste app (mesma familia do TtsBridge).
 */
public final class SensorBridge implements SensorEventListener {
    private static SensorBridge instance;
    private static SensorManager manager;
    private static volatile float x;
    private static volatile float y;
    private static volatile float z;
    private static volatile boolean hasValue;
    private static volatile boolean running;
    private static volatile String lastError = "";

    private SensorBridge() {}

    public static synchronized boolean start(Context context) {
        try {
            if (running) return true;
            if (instance == null) instance = new SensorBridge();
            manager = (SensorManager) context.getSystemService(
                    Context.SENSOR_SERVICE);
            if (manager == null) {
                lastError = "SensorManager indisponivel";
                return false;
            }
            Sensor sensor = manager.getDefaultSensor(
                    Sensor.TYPE_ACCELEROMETER);
            if (sensor == null) {
                lastError = "aparelho sem acelerometro";
                return false;
            }
            hasValue = false;
            running = manager.registerListener(
                    instance, sensor, SensorManager.SENSOR_DELAY_GAME);
            if (!running) lastError = "registerListener recusou";
            return running;
        } catch (Throwable t) {
            lastError = t.getClass().getSimpleName() + ": " + t.getMessage();
            running = false;
            return false;
        }
    }

    public static synchronized void stop() {
        try {
            if (manager != null && instance != null) {
                manager.unregisterListener(instance);
            }
        } catch (Throwable ignored) {
        }
        running = false;
    }

    public static boolean isRunning() { return running; }
    public static boolean hasValue() { return hasValue; }
    public static float getX() { return x; }
    public static float getY() { return y; }
    public static float getZ() { return z; }
    public static String lastError() { return lastError; }

    /** Rotacao da tela: 1 = paisagem, 3 = paisagem reversa. */
    public static int rotation(Context context) {
        try {
            WindowManager wm = (WindowManager) context.getSystemService(
                    Context.WINDOW_SERVICE);
            if (wm == null) return Surface.ROTATION_90;
            return wm.getDefaultDisplay().getRotation();
        } catch (Throwable t) {
            return Surface.ROTATION_90;
        }
    }

    @Override
    public void onSensorChanged(SensorEvent event) {
        if (event != null && event.values != null
                && event.values.length >= 3) {
            x = event.values[0];
            y = event.values[1];
            z = event.values[2];
            hasValue = true;
        }
    }

    @Override
    public void onAccuracyChanged(Sensor sensor, int accuracy) {}
}
