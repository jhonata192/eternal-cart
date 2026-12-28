#!/usr/bin/env python3
"""Sons originais sintetizados da correção 5A (sem sample externo).

Cada som tem contorno/timbre próprio para o mapa semântico:
casco_incoming (alarme grave-médio), casco (whir girando),
casco_hit (baque + clang), drift_charge (plucks de madeira),
drift_charge2 (vidro desce-e-sobe), drift_charging (tick grave de
carga), drift_lost (plucks descendo), drift_fail (buzz duplo com
presença), drift_boost (cantada de pneu + baque), slipstream
(vento suave), slipstream_boost (vento arejado alto + chirp),
recuperacao (marimba sobe-desce)
e raio remasterizado (estalo com presença 800-2500 Hz + bong com
harmônicos, crista baixa). Síntese original do projeto; SHA-256 em
CREDITOS_AUDIO.md. Uso: python3 tools/gerar_sons_5a.py
"""
import os, subprocess, sys
import numpy as np

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "assets", "audio")
rng = np.random.default_rng(20261227)

def t(dur): return np.arange(int(SR * dur)) / SR
def env(x, attack=0.005, decay=None):
    n = len(x); e = np.ones(n)
    a = int(SR * attack); e[:a] = np.linspace(0, 1, a)
    if decay: e *= np.exp(-np.arange(n) / (SR * decay))
    else:
        r = int(SR * 0.03); e[-r:] *= np.linspace(1, 0, r)
    return x * e
def chirp(dur, f0, f1, decay=None, harmonics=(1.0, 0.35, 0.12)):
    tt = t(dur); phase = 2*np.pi*(f0*tt + (f1-f0)*tt**2/(2*dur))
    x = sum(a*np.sin((i+1)*phase) for i, a in enumerate(harmonics))
    return env(x, decay=decay)
def pluck(freq, dur=0.28):
    tt = t(dur)
    x = (np.sin(2*np.pi*freq*tt) + 0.5*np.sin(2*np.pi*2*freq*tt)
         + 0.18*np.sin(2*np.pi*3.01*freq*tt))
    return env(x, attack=0.003, decay=0.09)
def seq(notes, step=0.11, dur=0.42):
    x = np.zeros(int(SR*dur))
    for i, f in enumerate(notes):
        p = pluck(f); start = int(SR*step*i)
        end = min(len(x), start+len(p)); x[start:end] += p[:end-start]
    return x
def noise(dur):
    return rng.standard_normal(int(SR*dur))
def bandpass(x, lo, hi):
    spec = np.fft.rfft(x); freqs = np.fft.rfftfreq(len(x), 1/SR)
    mask = ((freqs >= lo) & (freqs <= hi)).astype(float)
    # bordas suaves (meia oitava)
    mask *= 1/(1+np.exp(-(np.log2(np.maximum(freqs,1)/lo))*6))
    mask *= 1/(1+np.exp((np.log2(np.maximum(freqs,1)/hi))*6))
    return np.fft.irfft(spec*mask, len(x))
def sweep_noise(dur, lo0, hi0, lo1, hi1):
    # ruído com banda varrendo: soma de fatias com crossfade
    x = noise(dur); out = np.zeros_like(x); slices = 24
    for i in range(slices):
        frac = i/(slices-1)
        lo = lo0*(lo1/lo0)**frac; hi = hi0*(hi1/hi0)**frac
        seg = bandpass(x, lo, hi)
        win = np.zeros_like(x); a = int(len(x)*i/slices)
        b = int(len(x)*(i+1)/slices)
        win[a:b] = np.hanning(max(2, b-a))[:b-a] if b > a else 0
        out += seg*win*2
    return out
def finish(x, target_rms_db=-14.5, peak_db=-7.5):
    # Joelho suave com drive crescente até a crista caber em ~7 dB:
    # RMS alvo sem estourar o pico (a versão com drive fixo media
    # RMS 2-5 dB abaixo do alvo depois do teto de pico).
    x = x / (np.max(np.abs(x)) or 1)
    for drive in (1.2, 1.8, 2.6, 3.8, 5.5, 8.0):
        y = np.tanh(x*drive)
        crest = 20*np.log10(np.max(np.abs(y))
                             / (np.sqrt(np.mean(y**2)) or 1))
        if crest <= 7.5:
            break
    x = y
    rms = np.sqrt(np.mean(x**2)) or 1
    x *= 10**(target_rms_db/20)/rms
    peak = np.max(np.abs(x)) or 1
    limit = 10**(peak_db/20)
    if peak > limit: x *= limit/peak
    return x
def save(name, x):
    path = os.path.join(OUT, name)
    pcm = (np.clip(x, -1, 1)*32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le",
                    "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-c:a", "libvorbis", "-q:a", "5", path],
                   input=pcm, check=True)
    print(name, round(len(x)/SR, 2), "s")

# Correção 2 da 5A: redesenho por similaridade espectral medida
# (cosseno de vetor log de 24 bandas 100-12000 Hz, média removida):
# casco_incoming x curve era 0,84, drift_boost x recuperacao 0,94,
# drift_lost x slipstream_boost 0,95, drift_charge x charge2 0,91
# (tier distinguível só contando plucks) e drift_fail enterrado
# (88% da energia <250 Hz). Cada som ganhou nicho espectral próprio;
# matriz completa no ETAPA5A_ITENS.md.

# casco vindo: alarme grave-médio 480/720/480 com harmônicos +
# hiss agudo -- longe do bip de curva (pluck agudo) e do casco.
x = np.zeros(int(SR*0.45))
for i, f in enumerate((480, 720, 480)):
    tt = t(0.13)
    c = env(np.sin(2*np.pi*f*tt) + 0.5*np.sin(2*np.pi*2*f*tt)
            + 0.25*np.sin(2*np.pi*4*f*tt), decay=0.08)
    s0 = int(SR*0.14*i); x[s0:s0+len(c)] += c
x += 0.35*bandpass(noise(0.45), 2500, 6000)*np.exp(-t(0.45)/0.15)
save("casco_incoming.ogg", finish(x, -15.5))
# casco lançado: whir bimodal girando (FM grave ~300 Hz com
# tremolo de 15 Hz + hiss agudo 3-6,5 kHz, vale no meio) --
# síntese original, não mais derivado do flyBy (colidia 0,89
# com opponent_pass; ruído em banda média colidia com o vento
# do vácuo/recuperação).
tt = t(0.65)
inst = 300 + 90*np.sin(2*np.pi*15*tt)
phase = 2*np.pi*np.cumsum(inst)/SR
x = ((np.sin(phase) + 0.4*np.sin(2*phase))
     * np.sin(np.pi*np.arange(len(tt))/len(tt))**0.7)
x += (0.5*bandpass(noise(0.65), 3000, 6500)
      * (0.55 + 0.45*np.sin(2*np.pi*15*tt))
      * np.sin(np.pi*np.arange(len(tt))/len(tt)))
save("casco.ogg", finish(x, -14.5))
# casco acertou: baque grave + clang metálico inarmônico.
tt = t(0.6)
x = 0.9*chirp(0.6, 190, 85, decay=0.10, harmonics=(1, 0.4))
for f, a in ((1240, 0.5), (1870, 0.35), (2510, 0.22), (3320, 0.12)):
    x += a*np.sin(2*np.pi*f*tt)*np.exp(-tt/0.16)
x += 0.3*bandpass(noise(0.6), 1500, 4500)*np.exp(-tt/0.05)
save("casco_hit.ogg", finish(x, -13.5))
# drift: nível 1 plucks de madeira subindo (660/880); nível 2
# VIDRO inarmônico em contorno desce-e-sobe (1318/988/1975) --
# timbre, contorno e ritmo próprios, não "de novo, mais alto"
# nem contar 2x3 plucks sob ruído.
save("drift_charge.ogg", finish(seq([660, 880]), -14.0))
def glass(freq, dur=0.36):
    tt = t(dur)
    x = (np.sin(2*np.pi*freq*tt) + 0.35*np.sin(2*np.pi*3.9*freq*tt)
         + 0.15*np.sin(2*np.pi*7.2*freq*tt))
    return env(x, attack=0.003, decay=0.10)
x = np.zeros(int(SR*0.6))
for start, f in ((0.0, 1318), (0.12, 988), (0.24, 1975)):
    p = glass(f); s0 = int(SR*start)
    e = min(len(x), s0+len(p)); x[s0:e] += p[:e-s0]
save("drift_charge2.ogg", finish(x, -14.5))
save("drift_charging.ogg", finish(pluck(440, 0.18), -17.0))
# drift perdido: vidro descendo 880/587 (plucks graves 587/392
# colidiam 0,93 com o vento do vácuo e 0,89 com o aviso de freio).
x = np.zeros(int(SR*0.5))
for i, f in enumerate((880, 587)):
    p = glass(f); s0 = int(SR*0.14*i)
    e = min(len(x), s0+len(p)); x[s0:e] += p[:e-s0]
save("drift_lost.ogg", finish(x, -15.0))
# drift_fail: buzz duplo descendo 560/420 com harmônicos ímpares
# + clique de ruído -- energia majoritária acima de 400 Hz e RMS
# comparável ao drift_lost (antes zumbido de 185 Hz na banda do
# motor, inaudível).
x = np.zeros(int(SR*0.28))
for i, f in enumerate((560, 420)):
    tt = t(0.13)
    c = env(np.sin(2*np.pi*f*tt) + 0.4*np.sin(2*np.pi*3*f*tt)
            + 0.2*np.sin(2*np.pi*5*f*tt), decay=0.07)
    s0 = int(SR*0.13*i); x[s0:s0+len(c)] += c
x += 0.3*bandpass(noise(0.28), 1800, 4500)*np.exp(-t(0.28)/0.08)
save("drift_fail.ogg", finish(x, -15.0))
# drift boost: cantada de pneu soltando (squeal tonal descendo +
# ruído agudo) sobre baque grave -- nicho bimodal longe da
# marimba da recuperação e do vento do vácuo.
x = (0.7*chirp(0.5, 2600, 1750, decay=0.18, harmonics=(1, 0.25, 0.08))
     + 0.45*env(bandpass(noise(0.5), 2000, 5000))
     * np.linspace(1, 0.3, int(SR*0.5))
     + 0.8*chirp(0.5, 320, 150, decay=0.12, harmonics=(1, 0.3)))
save("drift_boost.ogg", finish(x, -14.5))
# vácuo: vento suave de banda média, envelope de entrada/saída
x = bandpass(noise(1.1), 350, 1400)
x *= np.sin(np.pi*np.arange(len(x))/len(x))**1.5
save("slipstream.ogg", finish(x, -15.5))
# impulso do vácuo: vento AREJADO alto varrendo + chirp agudo --
# longe dos plucks graves do drift_lost (antes 0,95 de similaridade).
x = sweep_noise(0.7, 700, 2400, 1400, 4200)
x = env(x)*np.linspace(0.5, 1.0, len(x)) + 0.35*chirp(0.7, 1150, 2050, decay=0.3)
save("slipstream_boost.ogg", finish(x, -14.5))
# recuperação: marimba sobe e assenta (ritmo ≠ jingle de volta)
save("recuperacao.ogg", finish(seq([523, 784, 659, 1047], step=0.10, dur=0.62), -14.5))
# raio remasterizado: estalo com presença + bong harmônico tremulado,
# energia fora do grave, crista baixa (joelho suave em finish)
tt = t(0.70)
crack = bandpass(noise(0.70), 800, 3200) * np.exp(-tt/0.09) * 2.6
bong = (0.45*np.sin(2*np.pi*220*tt) + 0.65*np.sin(2*np.pi*440*tt)
        + 0.8*np.sin(2*np.pi*880*tt) + 0.55*np.sin(2*np.pi*1320*tt)
        + 0.35*np.sin(2*np.pi*1760*tt))
bong *= (0.8 + 0.2*np.sin(2*np.pi*13*tt)) * np.exp(-tt/0.45)
save("raio.ogg", finish(crack + bong, -14.5, peak_db=-9.0))

# --- Correção 3 da 5A: colisões residuais >0,80 e menores ---
# Medido com tools/medicao_similaridade.py (matriz no
# ETAPA5A_ITENS.md): curve_announce x casco_incoming 0,83,
# raio x drift_charging 0,82, drift_charging x drift_fail 0,81,
# opponent_recuperacao x casco_incoming 0,81. Redesenhos abaixo
# derrubam esses pares para <=0,80 sem criar colisão nova >0,85.
# brake_warning x slipstream (0,86) e oil x slipstream (0,84)
# ficam: vento de banda média em qualquer banda colide com algo
# (testado 180-6000 Hz), e a separação é por contexto/prioridade/
# temporal, demonstrada no ETAPA5A_ITENS.md.

# casco vindo: alarme 360/540/360 com harmônicos ímpares, sem o
# hiss agudo que aproximava do curve_announce/recuperação.
x = np.zeros(int(SR*0.5))
for i, f in enumerate((360, 540, 360)):
    tt = t(0.14)
    c = env(np.sin(2*np.pi*f*tt) + 0.55*np.sin(2*np.pi*3*f*tt)
            + 0.2*np.sin(2*np.pi*5*f*tt), decay=0.09)
    s0 = int(SR*0.15*i); x[s0:s0+len(c)] += c
save("casco_incoming.ogg", finish(x, -15.5))
# casco lançado: hiss girando dominante + FM médio -- menos grave
# sob o motor (antes centroide 397 Hz, 86% da energia <=400 Hz).
tt = t(0.65)
inst = 500 + 125*np.sin(2*np.pi*15*tt)
phase = 2*np.pi*np.cumsum(inst)/SR
x = (0.55*(np.sin(phase) + 0.4*np.sin(2*phase))
     * np.sin(np.pi*np.arange(len(tt))/len(tt))**0.7)
x += (1.4*bandpass(noise(0.65), 2600, 6200)
      * (0.55 + 0.45*np.sin(2*np.pi*15*tt))
      * np.sin(np.pi*np.arange(len(tt))/len(tt)))
save("casco.ogg", finish(x, -14.5))
# drift carregando: tick grave de madeira 180 Hz + clique, RMS
# -14,5 (antes pluck 440 a -17: colidia com raio/drift_fail e
# sumia sob o bip; prioridade no mixer segue abaixo do bip).
tt = t(0.16)
x = env(np.sin(2*np.pi*180*tt) + 0.4*np.sin(2*np.pi*486*tt),
        attack=0.002, decay=0.045)
x += 0.25*bandpass(noise(0.16), 2500, 5000)*np.exp(-tt/0.02)
save("drift_charging.ogg", finish(x, -14.5))
# casco passou (desvio confirmado): baque grave curto + clique
# agudo, bimodal extremo -- longe do alarme e do bip de curva.
tt = t(0.38)
x = chirp(0.38, 240, 132, decay=0.09, harmonics=(1, 0.4))
x += 0.7*bandpass(noise(0.38), 3200, 6500)*np.exp(-tt/0.05)
save("casco_pass.ogg", finish(x, -14.5))
# recuperação: arpejo ascendente 523/659/784/1047 (antes
# 523/784/659/1047 colidia 0,81 com curve_announce).
save("recuperacao.ogg",
     finish(seq([523, 659, 784, 1047], step=0.10, dur=0.62), -14.5))

# --- Correção 4 da 5A: pares críticos nos DOIS métodos ---
# Método espectral (24 bandas) + temporal log-mel/envelope
# (tools/medicao_similaridade.py publica os dois). Pares que
# colidiam: brake_warning x slipstream 0,86, oil x slipstream
# 0,84, oil x opponent_pass 0,81 (espectral); brake/curve_announce/
# recuperacao x casco_incoming 0,84-0,92 (temporal dos juízes).
# Redesenhos: vento do vácuo sobe para 1500-4200 Hz (hiss arejado
# acima do motor, longe do buzz de freio e do respingo grave);
# casco vindo vira warble grave-médio 420±120 Hz a 9 Hz + hiss
# tremulado 2800-5200 (correção 5: ganho do hiss 0,4 -> 1,8; a
# 0,4 media só ~1% da energia acima de 1800 Hz -- hiss alegado,
# não medido; a 1,8 mede ~15% acima de 1800 Hz no asset)
# (alarme contínuo, não três pulsos como o
# freio); recuperação ganha sub-seno 261 Hz sob a marimba;
# óleo vira splash sintetizado (glug grave + gotas 1600-3600 Hz,
# três variantes) longe da passagem de oponente; casco_pass vira
# whoosh descendente com presença (centroide ~1300 Hz, antes
# 255 Hz com 94% da energia <=400 Hz, na banda do motor).
x = bandpass(noise(1.1), 1700, 4600)
x *= np.sin(np.pi*np.arange(len(x))/len(x))**1.5
save("slipstream.ogg", finish(x, -15.5))
tt_ = t(0.55)
inst = 420 + 120*np.sin(2*np.pi*9*tt_)
phase = 2*np.pi*np.cumsum(inst)/SR
x = env((np.sin(phase) + 0.45*np.sin(2*phase)
         + 0.2*np.sin(3*phase))
        * (0.65 + 0.35*np.sin(2*np.pi*9*tt_)), attack=0.01)
x += (1.8*bandpass(noise(0.55), 2800, 5200)
      * (0.5 + 0.5*np.sin(2*np.pi*9*tt_))
      * np.sin(np.pi*np.arange(len(x))/len(x)))
save("casco_incoming.ogg", finish(x, -15.5))
x = seq([523, 659, 784, 1047], step=0.11, dur=0.75)
tt_ = t(0.75)
x = x + 0.35*np.sin(2*np.pi*261*tt_)*np.exp(-tt_/0.4)
save("recuperacao.ogg", finish(x, -14.5))
for variant, (glug, drops) in enumerate(
        ((300, 12), (270, 10), (330, 14))):
    x = np.zeros(int(SR*0.7))
    tt_ = t(0.7)
    x += 0.9*np.sin(2*np.pi*(glug - 100*tt_)*tt_)*np.exp(-tt_/0.2)
    for s0 in np.linspace(0.02, 0.45, drops):
        d = bandpass(noise(0.09), 1600, 3600)*np.exp(-t(0.09)/0.03)
        i = int(SR*s0)
        e = min(len(x), i + len(d))
        x[i:e] += 0.35*d[:e-i]
    save("oil.ogg" if variant == 0 else f"oil_{variant+1}.ogg",
         finish(x, -15.4))
x = sweep_noise(0.45, 1200, 3000, 500, 1300)
x *= np.sin(np.pi*np.arange(len(x))/len(x))**0.8
tt_ = t(0.45)
x = x + 0.5*np.sin(2*np.pi*170*tt_)*np.exp(-tt_/0.09)
save("casco_pass.ogg", finish(x, -14.5))
# drift carregando: tick com presença REAL medida (correção 5:
# o clique 0,55/decay 0,02 media 0,1% da energia em 1800-3500 Hz
# e centroide 267 Hz -- presença alegada, não medida). Clique
# 2,2/decay 0,04: ~1/4 da energia em 1800-3500 Hz (medido no
# asset, teste comportamental cobra >=10%). RMS alvo -14,5 dB a
# volume cheio; no jogo o volume vai de 0,55 (carga zero) a 1,0.
tt_ = t(0.16)
x = env(np.sin(2*np.pi*220*tt_) + 0.4*np.sin(2*np.pi*594*tt_),
        attack=0.002, decay=0.045)
x += 2.2*bandpass(noise(0.16), 1800, 3500)*np.exp(-tt_/0.04)
save("drift_charging.ogg", finish(x, -14.5))
