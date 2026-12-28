#!/usr/bin/env python3
"""Similaridade entre sinais nos DOIS métodos (correção 4 da 5A).

Método 1 -- espectral: cosseno de vetor log de energia em 24
bandas log 100-12000 Hz (arquivo inteiro, média removida).

Método 2 -- temporal log-mel/envelope: quadros de 25 ms a cada
10 ms, 24 bandas mel 100-8000 Hz em log, normalizados no tempo
para 32 quadros (interpolaçãolinear por banda), concatenados com
o envelope RMS também normalizado para 32 amostras (peso 2);
cosseno com média removida. Captura contorno temporal (ritmo,
ataque, envelope) que o método espectral ignora.

Publica as duas matrizes dos sinais de corrida/itens, os pares
críticos das correções (aceite: <= 0,80 nos dois métodos, sem
colisão nova > 0,85), a identidade de oponente (mesmo arquivo
reamostrado a ``OPPONENT_PITCHES``) e o centroide/energia grave
do ``casco_pass``. Uso: python3 tools/medicao_similaridade.py
(requer numpy + ffmpeg).
"""
import itertools
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "assets", "audio")
SR = 44100
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
from kart_acessivel.audio import (  # noqa: E402
    OPPONENT_PITCH, OPPONENT_PITCHES)

SIGNALS = [
    "curve", "curve_announce", "item_near", "brake_warning",
    "casco_incoming", "casco", "casco_hit", "turbo", "shield",
    "oil", "recuperacao", "raio", "drift_charge", "drift_charge2",
    "drift_charging", "drift_boost", "drift_lost", "drift_fail",
    "slipstream", "slipstream_boost", "opponent_pass", "lap",
    "item_box", "error", "casco_pass",
    # Correção 5: variantes na matriz (antes só declaradas fora):
    # shield_2/shield_3 (níveis do escudo), item_used e
    # opponent_shield (shield reamostrado a 0,90x, como o mixer).
    "shield_2", "shield_3", "item_used", "opponent_shield",
]

CRITICAL = [
    ("brake_warning", "casco_incoming"),
    ("curve_announce", "casco_incoming"),
    ("curve_announce", "recuperacao"),
    ("casco_incoming", "recuperacao"),
    ("brake_warning", "slipstream"),
    ("oil", "slipstream"),
    ("oil", "opponent_pass"),
    ("casco_incoming", "curve"),
    ("drift_boost", "recuperacao"),
    ("drift_lost", "slipstream_boost"),
    ("slipstream_boost", "turbo"),
    ("drift_lost", "drift_fail"),
    ("drift_charge", "drift_charge2"),
    ("raio", "drift_charging"),
    ("drift_charging", "drift_fail"),
    ("casco_pass", "casco_incoming"),
    ("casco_pass", "curve"),
    ("casco_pass", "offroad"),
    ("item_used", "shield"),
    ("item_used", "item_box"),
    ("item_used", "casco_incoming"),
    ("shield_3", "turbo"),
    ("opponent_shield", "casco_incoming"),
    ("opponent_shield", "curve"),
]


def load(name):
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i",
         os.path.join(ROOT, name + ".ogg"),
         "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
        capture_output=True, check=True)
    return np.frombuffer(proc.stdout, dtype=np.float32).astype(float)


def band_vector(x):
    """Método 1: vetor log de 24 bandas (média removida)."""
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    edges = np.geomspace(100, 12000, 25)
    bands = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (freqs >= lo) & (freqs < hi)
        bands.append(spec[mask].sum())
    vector = np.log10(np.array(bands) + 1e-12)
    return vector - vector.mean()


def _mel_edges(bands=24, lo=100.0, hi=8000.0):
    def mel(f):
        return 2595 * np.log10(1 + f / 700)

    def inv(m):
        return 700 * (10 ** (m / 2595) - 1)
    return inv(np.linspace(mel(lo), mel(hi), bands + 1))


def _time_normalize(a, frames=32):
    xp = np.linspace(0, 1, len(a))
    xq = np.linspace(0, 1, frames)
    if a.ndim == 2:
        return np.array([np.interp(xq, xp, a[:, j])
                         for j in range(a.shape[1])]).T
    return np.interp(xq, xp, a)


def temporal_vector(x, frames=32, env_weight=2.0):
    """Método 2: log-mel temporal (32 quadros) + envelope RMS."""
    win = int(SR * 0.025)
    hop = int(SR * 0.010)
    edges = _mel_edges()
    freqs = np.fft.rfftfreq(win, 1 / SR)
    rows, env = [], []
    for i in range(0, max(1, len(x) - win + 1), hop):
        seg = x[i:i + win]
        if len(seg) < win:
            seg = np.pad(seg, (0, win - len(seg)))
        spec = np.abs(np.fft.rfft(seg * np.hanning(win))) ** 2
        rows.append([spec[(freqs >= lo) & (freqs < hi)].sum()
                     for lo, hi in zip(edges[:-1], edges[1:])])
        env.append(np.sqrt(np.mean(seg ** 2)))
    mel = np.log10(np.array(rows) + 1e-10)
    mel = _time_normalize(mel, frames)
    mel = mel - mel.mean()
    env = _time_normalize(np.array(env), frames)
    env = env / (env.max() or 1.0)
    env = env - env.mean()
    return np.concatenate([mel.ravel(), env_weight * env])


def cosine(a, b):
    return float(a @ b / np.linalg.norm(a) / np.linalg.norm(b))


def resample_pitch(x, pitch):
    """Reamostra como o mixer (tom = velocidade de leitura)."""
    n = int(len(x) / pitch)
    return np.interp(np.arange(n) * pitch, np.arange(len(x)), x)


def _matrix(title, vectors, names):
    print(title)
    print("      " + " ".join(f"{i:5d}" for i in range(len(names))))
    for i, name in enumerate(names):
        row = " ".join(
            f"{cosine(vectors[name], vectors[other]):5.2f}"
            for other in names)
        print(f"{i:3d} {name[:12]:12s} {row}")
    print("\nLegenda:", ", ".join(
        f"{i}={name}" for i, name in enumerate(names)))
    print("\nPares > 0,80:")
    found = False
    for a, b in itertools.combinations(names, 2):
        value = cosine(vectors[a], vectors[b])
        if value > 0.80:
            print(f"  {a} x {b}: {value:.2f}")
            found = True
    if not found:
        print("  (nenhum)")


def main():
    audio = {name: load(name) for name in SIGNALS
             if name != "opponent_shield"}
    audio["opponent_shield"] = resample_pitch(
        audio["shield"], OPPONENT_PITCHES["opponent_shield"])
    audio["offroad"] = load("offroad")
    spectral = {n: band_vector(x) for n, x in audio.items()}
    temporal = {n: temporal_vector(x) for n, x in audio.items()}
    _matrix("Matriz espectral (cosseno log 24 bandas, "
            "média removida):", spectral, SIGNALS)
    print()
    _matrix("Matriz temporal (log-mel 24 bandas x 32 quadros "
            "+ envelope RMS, média removida):", temporal, SIGNALS)
    print("\nPares críticos (espectral / temporal, aceite "
          "<= 0,80 nos dois):")
    for a, b in CRITICAL:
        print(f"  {a} x {b}: {cosine(spectral[a], spectral[b]):.2f}"
              f" / {cosine(temporal[a], temporal[b]):.2f}")
    print("\nIdentidade de oponente (tom por item):")
    for item in ("turbo", "shield", "oil", "casco",
                 "recuperacao", "raio", "drift_boost"):
        own = load(item)
        pitch = OPPONENT_PITCHES.get(
            "opponent_" + item, OPPONENT_PITCH)
        opponent = resample_pitch(own, pitch)
        print(f"  {item} ({pitch}x): proprio x oponente "
              f"{cosine(spectral[item], band_vector(opponent)):.2f}"
              f"/{cosine(temporal[item], temporal_vector(opponent)):.2f}"
              f"; oponente x curve "
              f"{cosine(band_vector(opponent), spectral['curve']):.2f}"
              f"; oponente x casco_incoming "
              f"{cosine(band_vector(opponent), spectral['casco_incoming']):.2f}"
              f"/{cosine(temporal_vector(opponent), temporal['casco_incoming']):.2f}")
    # Presença medida (correção 5): fração da energia em
    # 1800-3500 Hz e acima de 1800 Hz dos dois sinais cuja
    # presença era alegada sem medição.
    for name in ("drift_charging", "casco_incoming"):
        x = audio[name]
        spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
        freqs = np.fft.rfftfreq(len(x), 1 / SR)
        total = spec.sum()
        band = float(spec[(freqs >= 1800) & (freqs < 3500)].sum()
                     / total)
        above = float(spec[freqs >= 1800].sum() / total)
        centroid = float((freqs * spec).sum() / total)
        print(f"\n{name}: centroide {centroid:.0f} Hz, "
              f"{band:.1%} da energia em 1800-3500 Hz, "
              f"{above:.1%} acima de 1800 Hz")
    x = audio["casco_pass"]
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    centroid = float((freqs * spec).sum() / spec.sum())
    low = float(spec[freqs <= 400].sum() / spec.sum())
    print(f"\ncasco_pass: centroide {centroid:.0f} Hz, "
          f"{low:.0%} da energia <=400 Hz, duração "
          f"{len(x) / SR:.2f} s")


if __name__ == "__main__":
    main()
