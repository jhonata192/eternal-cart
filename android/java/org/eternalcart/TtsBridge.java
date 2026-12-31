package org.eternalcart;

import android.content.Context;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Ponte Java do TTS: nenhum proxy PythonJavaClass.
 *
 * Teste em aparelho (29/12/2026): criar o OnInitListener via
 * PythonJavaClass na thread de voz nativa falhou com
 * ClassNotFoundException org.jnius.NativeInvocationHandler, porque o
 * FindClass do JNI naquela thread cai no classloader do sistema
 * (DexPathList directory "."), mesmo com a classe no dex. Aqui o
 * listener nasce em Java, dentro do dex do app, e o Python só chama
 * métodos estáticos via pyjnius -- caminho que já provou funcionar
 * para PythonActivity/MediaStore no mesmo aparelho.
 */
public final class TtsBridge {
    private static TextToSpeech tts;
    private static final AtomicBoolean ready = new AtomicBoolean(false);
    private static final AtomicInteger initStatus = new AtomicInteger(Integer.MIN_VALUE);
    private static final AtomicInteger languageResult = new AtomicInteger(Integer.MIN_VALUE);
    private static volatile String lastError = "";
    private static int utteranceCounter = 0;
    private static volatile float volume = 0.9f;
    private static volatile float speechRate = 1.0f;

    public static void setVolume(float value) {
        volume = Math.max(0.0f, Math.min(1.0f, value));
    }

    public static synchronized void setSpeechRate(float value) {
        speechRate = Math.max(0.5f, Math.min(2.0f, value));
        if (tts != null && ready.get()) {
            try { tts.setSpeechRate(speechRate); } catch (Throwable e) { lastError = "setSpeechRate: " + e; }
        }
    }

    private TtsBridge() {
    }

    public static synchronized boolean init(Context context) {
        if (tts != null) {
            return true;
        }
        if (context == null) {
            lastError = "contexto nulo";
            return false;
        }
        try {
            Context appContext = context.getApplicationContext();
            tts = new TextToSpeech(appContext, new TextToSpeech.OnInitListener() {
                @Override
                public void onInit(int status) {
                    initStatus.set(status);
                    if (status == TextToSpeech.SUCCESS) {
                        try {
                            tts.setSpeechRate(speechRate);
                            int result = tts.setLanguage(new Locale("pt", "BR"));
                            languageResult.set(result);
                            if (result == TextToSpeech.LANG_MISSING_DATA
                                    || result == TextToSpeech.LANG_NOT_SUPPORTED) {
                                lastError = "pt-BR indisponivel, resultado " + result;
                            }
                        } catch (Throwable e) {
                            lastError = "setLanguage: " + e;
                        }
                        ready.set(true);
                    } else {
                        lastError = "onInit status " + status;
                    }
                }
            });
            return true;
        } catch (Throwable e) {
            lastError = "criar TextToSpeech: " + e;
            tts = null;
            return false;
        }
    }

    public static boolean isReady() {
        return ready.get();
    }

    public static int getInitStatus() {
        return initStatus.get();
    }

    public static int getLanguageResult() {
        return languageResult.get();
    }

    public static String getLastError() {
        return lastError == null ? "" : lastError;
    }

    /** Retorna TextToSpeech.SUCCESS (0) ou ERROR (-1). */
    public static synchronized int speak(String text, boolean flush) {
        if (tts == null || !ready.get()) {
            lastError = "TTS ainda nao pronto";
            return TextToSpeech.ERROR;
        }
        if (text == null || text.trim().isEmpty()) {
            return TextToSpeech.SUCCESS;
        }
        try {
            int mode = flush ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD;
            String utteranceId = "eternal-cart-" + (++utteranceCounter);
            Bundle params = new Bundle();
            params.putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, volume);
            int result = tts.speak(text, mode, params, utteranceId);
            if (result == TextToSpeech.ERROR) {
                lastError = "speak retornou ERROR";
            }
            return result;
        } catch (Throwable e) {
            lastError = "speak: " + e;
            return TextToSpeech.ERROR;
        }
    }

    public static synchronized int stop() {
        if (tts == null) {
            return TextToSpeech.ERROR;
        }
        try {
            return tts.stop();
        } catch (Throwable e) {
            lastError = "stop: " + e;
            return TextToSpeech.ERROR;
        }
    }
}
