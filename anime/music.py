"""Own royalty-free background loop (playful pizzicato + marimba). usage: music.py out.wav seconds [funny|sad|eerie|epic]"""
import sys, wave
import numpy as np
MOOD = sys.argv[3] if len(sys.argv) > 3 else "funny"
SR, BPM = 44100, {"sad": 84, "eerie": 96, "epic": 134}.get(MOOD, 122)
b = 60 / BPM
rng = np.random.RandomState(2)
n = int(float(sys.argv[2]) * SR); mix = np.zeros(n + SR * 2)
f = lambda m: 440 * 2 ** ((m - 69) / 12)


def add(t, x, g):
    i = int(t * SR)
    if i < n: mix[i:i + len(x)] += g * x[:len(mix) - i]


def pluck(m, d=.5, k=9):
    t = np.arange(int(d * SR)) / SR
    return sum(np.sin(2 * np.pi * f(m) * h * t) * a * np.exp(-t * k * (1 + .6 * h)) for h, a in ((1, 1), (2, .45), (3, .22), (4, .1)))


def marimba(m):
    t = np.arange(int(.45 * SR)) / SR
    return np.sin(2 * np.pi * f(m) * t) * np.exp(-t * 8) + .3 * np.sin(2 * np.pi * f(m) * 3.9 * t) * np.exp(-t * 28)


CH = [(48, (60, 64, 67)), (45, (57, 60, 64)), (41, (57, 60, 65)), (43, (59, 62, 67))]
MEL = [[76, None, 79, 76, None, 74, 72, None], [72, None, 76, 72, None, 71, 69, None], [69, 72, None, 77, 76, None, 72, None], [74, None, 71, None, 67, 71, 74, None]]
if MOOD == "sad":
    CH = [(45, (57, 60, 64)), (41, (57, 60, 65)), (48, (55, 60, 64)), (43, (55, 59, 62))]
    MEL = [[72, None, None, 76, None, None, 74, None], [72, None, None, 69, None, None, None, None], [67, None, None, 72, None, None, 76, None], [74, None, None, None, 71, None, None, None]]
elif MOOD == "eerie":
    CH = [(45, (57, 60, 64)), (46, (58, 62, 65)), (45, (57, 60, 64)), (44, (56, 59, 64))]
    MEL = [[69, None, None, 76, None, 75, None, None], [70, None, None, 74, None, None, None, None], [69, None, 72, None, 76, None, 75, None], [68, None, None, 71, None, None, None, None]]
elif MOOD == "epic":
    CH = [(45, (57, 60, 64)), (41, (57, 60, 65)), (48, (60, 64, 67)), (43, (59, 62, 67))]
    MEL = [[69, 69, 72, 76, None, 74, 72, 74], [72, None, 69, None, 65, 69, 72, None], [76, 76, 79, 76, None, 74, 72, None], [74, None, 71, 74, 79, None, 74, None]]
bar, k = 4 * b, 0
while k * bar < n / SR:
    t0 = k * bar; root, tri = CH[k % 4]
    for q, m in ((0, root), (1.5, root + 7), (2, root), (3, root + 7)): add(t0 + q * b, pluck(m, .5, 6), .34)
    for q in (.5, 1.5, 2.5, 3.5):
        for m in tri: add(t0 + q * b, pluck(m, .25, 14), .11)
    if k >= 1:
        for j, m in enumerate(MEL[k % 4]):
            if m: add(t0 + j * b / 2, marimba(m + (12 if (k // 4) % 2 and j % 4 == 0 else 0)), .17)
    for j in range(8):
        x = rng.randn(int(.05 * SR)); x = np.diff(x, prepend=0) * np.exp(-np.arange(len(x)) / SR * 80); add(t0 + (j + (.08 if j % 2 else 0)) * b / 2, x, .035 if j % 2 else .02)
    for q in (0, 2):
        t = np.arange(int(.18 * SR)) / SR; add(t0 + q * b, np.sin(2 * np.pi * (50 * t + 5 * (1 - np.exp(-t * 30)))) * np.exp(-t * 18), .4)
    k += 1
mix = mix[:n]; mix = np.tanh(mix / np.abs(mix).max() * 1.4) * .8
w = wave.open(sys.argv[1], "w"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32000).astype(np.int16).tobytes()); w.close()
