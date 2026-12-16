"""Gino's kids'-show tune for the glossy videos: a cheerful, original 16-second loop (marimba melody, ukulele-like
plucks, soft bass and a gentle beat at 120 bpm) that clips.py plays quietly under his meadow sounds in daytime videos.
Run: python models/gino-glossy/kids_tune.py   (needs numpy + ffmpeg; writes gino/sounds/kids.mp3)"""
import pathlib
import subprocess
import wave

import numpy as np

SR, BEAT, BEATS = 44100, 0.5, 32
N = int(SR * BEAT * BEATS)
rng = np.random.default_rng(3)
OUT = pathlib.Path(__file__).resolve().parents[2] / "gino" / "sounds" / "kids.mp3"


def env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / d)


def tone(f, dur, kind):
    n = int(SR * dur)
    t = np.arange(n) / SR
    if kind == "marimba":
        return (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t / 0.05)) * env(n, 0.002, 0.25)
    if kind == "bass":
        return (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)) * env(n, 0.005, 0.35)
    p = max(2, int(SR / f))  # "pluck": a plucked string (Karplus-Strong)
    buf, x = rng.uniform(-1, 1, p), np.zeros(n)
    for i in range(n):
        x[i] = buf[i % p]
        buf[i % p] = 0.5 * (buf[i % p] + buf[(i + 1) % p]) * 0.996
    return x * 0.8


def put(out, x, at, gain):  # wraps around the end, so the loop is seamless
    i = int(at * SR) % N
    for k in range(0, len(x), N):
        part = x[k:k + N] * gain
        j = min(N, i + len(part))
        out[i:j] += part[:j - i]
        out[:len(part) - (j - i)] += part[j - i:]


def midi(m):
    return 440 * 2 ** ((m - 69) / 12)


MELODY = [(0, 72, .5), (.5, 74, .5), (1, 76, 1), (2, 79, 1), (3, 76, 1), (4, 77, .5), (4.5, 76, .5), (5, 74, 1),
          (6, 71, 1), (7, 67, 1), (8, 72, .5), (8.5, 74, .5), (9, 76, 1), (10, 79, .5), (10.5, 81, .5), (11, 79, 1),
          (12, 77, .5), (12.5, 76, .5), (13, 74, .5), (13.5, 71, .5), (14, 72, 2), (16, 76, .5), (16.5, 76, .5),
          (17, 79, 1), (18, 76, .5), (18.5, 76, .5), (19, 79, 1), (20, 81, .5), (20.5, 79, .5), (21, 77, .5),
          (21.5, 76, .5), (22, 74, 2), (24, 72, .5), (24.5, 74, .5), (25, 76, .5), (25.5, 77, .5), (26, 79, 1),
          (27, 84, 1), (28, 79, 1), (29, 76, 1), (30, 72, 2)]
CHORDS = [(0, [48, 55, 64]), (4, [43, 55, 62]), (8, [45, 57, 64]), (12, [41, 53, 60]), (16, [48, 55, 64]),
          (20, [43, 55, 62]), (24, [41, 53, 57]), (28, [43, 55, 62])]

mix = np.zeros(N)
for b, m, length in MELODY:
    put(mix, tone(midi(m), length * BEAT + 0.4, "marimba"), b * BEAT, 0.22)
for b, chord in CHORDS:
    for k in range(4):
        at = (b + k) * BEAT
        put(mix, tone(midi(chord[0]), 0.45, "bass"), at, 0.25)
        for c in chord[1:]:
            put(mix, tone(midi(c + 12), 0.4, "pluck"), at + BEAT / 2, 0.07)
for i in range(BEATS):
    at, t = i * BEAT, np.arange(int(0.25 * SR)) / SR
    put(mix, np.sin(2 * np.pi * (55 + 90 * np.exp(-t / 0.03)) * t) * np.exp(-t / 0.12), at, 0.3)  # soft kick
    if i % 2:
        n = int(0.15 * SR)
        put(mix, rng.uniform(-1, 1, n) * np.exp(-np.arange(n) / SR / 0.04), at, 0.1)  # little clap
mix *= 0.8 / np.abs(mix).max()
wav = OUT.with_suffix(".wav")
with wave.open(str(wav), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav), "-c:a", "libmp3lame", "-b:a", "96k", str(OUT)], check=True)
wav.unlink()
print("wrote", OUT)
