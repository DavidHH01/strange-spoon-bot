"""Join rendered shots + narration + word captions + music into the final vertical video.

usage: python blocky/assemble.py segs_dir voice_dir music.mp3 out.mp4"""
import json
import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FPS = 24
GAP = 0.12
W, H = 1080, 1920
FONT = os.path.join(HERE, "..", "fonts", "Poppins-Bold.ttf")


def read_wav(p):
    with wave.open(p) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return a, sr


def caption(word, scale=1.0, max_w=W - 120):
    word = word.strip(",.;:!?\"").upper() if len(word) > 1 else word.upper()
    size = 132
    while True:
        f = ImageFont.truetype(FONT, int(size * scale))
        d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        st = int(12 * scale * size / 132)
        b = d.textbbox((0, 0), word, font=f, stroke_width=st)
        if b[2] - b[0] <= max_w or size <= 50:
            break
        size -= 6
    im = Image.new("RGBA", (b[2] - b[0] + 20, b[3] - b[1] + 20), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10 - b[0], 10 - b[1]), word, font=f, fill=(255, 230, 0), stroke_width=st,
                            stroke_fill=(0, 0, 0))
    return im


SFX = [(1, "shrink", "pop", 0), (5, "weird", "sting", 0), (6, "started", "rise", 0), (7, "taller", "rise", 0),
       (10, "giant", "sting", 0), (11, "stretched", "rise", 0), (15, "shrank", "pop", 0), (16, "and", "pop", 0),
       (16, "shrank", "pop", 8), (16, "until", "popbig", 0), (18, "height", "pop", 6)]


def synth(kind, sr=24000):
    def sweep(f0, f1, dur, decay):
        t = np.arange(int(dur * sr)) / sr
        f = f0 + (f1 - f0) * t / dur
        return np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * decay)
    if kind == "pop":
        return 0.7 * sweep(1100, 280, 0.16, 18)
    if kind == "popbig":
        return 0.8 * np.concatenate([sweep(1300, 200, 0.3, 8), sweep(900, 120, 0.25, 10)])
    if kind == "rise":
        a = sweep(180, 900, 0.7, 1.5)
        return 0.45 * a * np.linspace(0.3, 1, len(a))
    if kind == "sting":
        t = np.arange(int(1.0 * sr)) / sr
        return 0.35 * sum(np.sin(2 * np.pi * f * t) for f in (110, 131, 156)) / 3 * np.exp(-t * 2.5)
    return np.zeros(1)


def main():
    segs, voice, music, out = sys.argv[1:5]
    timing = json.load(open(os.path.join(voice, "timing.json")))
    # shot lengths in frames: must match render.py
    lens = {m["id"]: math.ceil((m["dur"] + GAP) * FPS) for m in timing}
    ids = sorted(lens)
    starts, t = {}, 0
    for i in ids:
        starts[i] = t
        t += lens[i]
    total = t
    # ---- audio: voice lines at their shot starts, then music under it
    sr = 24000
    vo = np.zeros(int(total / FPS * sr) + sr, np.float32)
    for i in ids:
        a, sr = read_wav(os.path.join(voice, f"{i:02d}.wav"))
        o = int(starts[i] / FPS * sr)
        vo[o:o + len(a)] += a[: len(vo) - o]
    vo = vo / max(1e-6, np.abs(vo).max()) * 0.85
    words_by = {m["id"]: m["words"] for m in timing}
    for sid, word, kind, off in SFX:
        for x in words_by.get(sid, []):
            if x["w"].lower().strip(".,!?").startswith(word):
                o = int((starts[sid] / FPS + x["s"] + off / FPS) * sr)
                a = synth(kind, sr)
                vo[o:o + len(a)] += a[: max(0, len(vo) - o)]
                break
    vo = np.clip(vo, -1, 1)
    tmp = os.path.join(os.path.dirname(out) or ".", "_vo.wav")
    with wave.open(tmp, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((vo * 32767).astype(np.int16).tobytes())
    # ---- word list in global frames
    words = []
    for m in timing:
        for x in m["words"]:
            words.append((starts[m["id"]] + x["s"] * FPS, starts[m["id"]] + x["e"] * FPS, x["w"]))
    words.sort()
    cache = {}
    # ---- video: decode concatenated shots, draw captions, encode
    lst = os.path.join(os.path.dirname(out) or ".", "_list.txt")
    with open(lst, "w") as f:
        for i in ids:
            f.write(f"file '{os.path.abspath(os.path.join(segs, f'{i:02d}.mp4'))}'\n")
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                            "-vf", f"scale={W}:{H}:flags=lanczos", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", tmp, "-stream_loop", "-1", "-i", music,
                            "-filter_complex",
                            "[2:a]volume=0.13,afade=t=in:d=1[m];[1:a]volume=1.0[v];[v][m]amix=inputs=2:duration=first:normalize=0[a]",
                            "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", out],
                           stdin=subprocess.PIPE)
    fi = 0
    wi = 0
    while True:
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        im = Image.frombuffer("RGB", (W, H), buf)
        while wi + 1 < len(words) and words[wi + 1][0] <= fi:
            wi += 1
        if words and words[wi][0] <= fi <= (words[wi + 1][0] if wi + 1 < len(words) else words[wi][1] + 12) \
                and fi <= words[wi][1] + 14:
            age = fi - words[wi][0]
            sc = 1.18 if age < 1 else (1.08 if age < 2 else 1.0)
            key = (words[wi][2], sc)
            if key not in cache:
                cache[key] = caption(words[wi][2], sc)
            c = cache[key]
            im.paste(c, ((W - c.width) // 2, int(H * 0.64) - c.height // 2), c)
        enc.stdin.write(im.tobytes())
        fi += 1
    enc.stdin.close()
    enc.wait()
    os.remove(tmp)
    print("frames", fi, "of", total)


if __name__ == "__main__":
    main()
