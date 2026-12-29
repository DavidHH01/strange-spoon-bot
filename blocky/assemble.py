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
GAP = 0.05
W, H = 1080, 1920
FONT = os.path.join(HERE, "..", "fonts", "Poppins-Bold.ttf")


def read_wav(p):
    with wave.open(p) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return a, sr


# caption height (0 top - 1 bottom); the anime style uses 0.76 so words never cover the mouth
CAP_Y = float(os.environ.get("CAP_Y", "0.64"))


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
    if kind == "ding":
        t = np.arange(int(0.5 * sr)) / sr
        return 0.35 * (np.sin(2 * np.pi * 1568 * t) + 0.5 * np.sin(2 * np.pi * 2093 * t)) * np.exp(-t * 7)
    if kind == "whoosh":
        n = int(0.45 * sr)
        nz = np.random.RandomState(1).randn(n)
        env = np.sin(np.linspace(0, np.pi, n)) ** 2
        return 0.25 * np.convolve(nz, np.ones(30) / 30, mode="same") * env * 6
    if kind == "thud":
        return 0.9 * sweep(140, 50, 0.25, 14)
    if kind == "sting":
        t = np.arange(int(1.0 * sr)) / sr
        return 0.35 * sum(np.sin(2 * np.pi * f * t) for f in (110, 131, 156)) / 3 * np.exp(-t * 2.5)
    return np.zeros(1)


AUTO_SFX = {"shrink": "pop", "grow": "rise", "vanish": "pop", "appear": "pop", "fall": "thud", "pop": "pop",
            "spin": "whoosh", "run_to": "whoosh", "cheer_jump": None}


def story_sfx(path):
    """SFX list from a story.json: explicit line "sfx" entries plus sounds for shrink/grow/fall/appear actions."""
    st = json.load(open(path))
    out = []
    for ln in st.get("lines", []):
        sh = ln.get("shot", {}) or {}
        for d in sh.get("do", []) or []:
            k = AUTO_SFX.get(d.get("act"))
            if k and d.get("word"):
                out.append((ln["id"], str(d["word"]).lower(), k, 0))
            if d.get("act") in ("appear",) and str(d.get("who", "")).startswith(("coin", "c")):
                pass
        for fx in sh.get("fx", []) or []:
            if isinstance(fx, dict) and fx.get("word"):
                out.append((ln["id"], str(fx["word"]).lower(), "sting" if fx.get("type") == "shake" else "whoosh", 0))
        for x in ln.get("sfx", []) or []:
            if x.get("word") and x.get("type") in ("pop", "popbig", "rise", "sting", "ding", "whoosh", "thud"):
                out.append((ln["id"], str(x["word"]).lower(), x["type"], 0))
    return out


def main():
    segs, voice, music, out = sys.argv[1:5]
    sfx = story_sfx(os.environ["STORY"]) if os.environ.get("STORY") else SFX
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
    for sid, word, kind, off in sfx:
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
    seg_path = {i: os.path.abspath(os.path.join(segs, f"{i:02d}.mp4")) for i in ids}
    # Cold open: line 1 is narrated over the story's most spectacular shot (the hook / thumbnail line),
    # so the first second already shows the payoff. That shot still plays again later in its place.
    hook = None
    if os.environ.get("STORY") and (os.environ.get("HOOK", "0") != "0" or json.load(open(os.environ["STORY"])).get("cold_open")):
        st = json.load(open(os.environ["STORY"]))
        hook = st.get("hook_line") or (st.get("thumbnail") or {}).get("line")
    try:
        hook = int(hook) if hook else None
    except (TypeError, ValueError):
        hook = None
    if hook and hook in seg_path and ids and hook != ids[0]:
        n1, nh = lens[ids[0]], lens[hook]
        start = max(0, nh - n1 - 2) / FPS
        hp = os.path.abspath(os.path.join(os.path.dirname(out) or ".", "_hook.mp4"))
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{start:.3f}", "-i", seg_path[hook],
                        "-vf", f"tpad=stop_mode=clone:stop={n1},trim=end_frame={n1},setpts=PTS-STARTPTS",
                        "-r", str(FPS), "-an", "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p", hp], check=True)
        seg_path[ids[0]] = hp
        print("cold open from line", hook)
    with open(lst, "w") as f:
        for i in ids:
            f.write(f"file '{seg_path[i]}'\n")
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                            "-vf", f"scale={W}:{H}:flags=lanczos", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    has_music = bool(music) and os.path.exists(music)
    ins = ["-i", tmp] + (["-stream_loop", "-1", "-i", music] if has_music else [])
    fc = ("[2:a]volume=0.13,afade=t=in:d=1[m];[1:a]volume=1.0[v];[v][m]amix=inputs=2:duration=first:normalize=0[a]"
          if has_music else "[1:a]volume=1.0[a]")
    enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"] + ins + ["-filter_complex", fc,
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
            im.paste(c, ((W - c.width) // 2, int(H * CAP_Y) - c.height // 2), c)
        enc.stdin.write(im.tobytes())
        fi += 1
    enc.stdin.close()
    enc.wait()
    os.remove(tmp)
    print("frames", fi, "of", total)


if __name__ == "__main__":
    main()
