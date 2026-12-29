"""Animate the anime test clip: one mp4 segment per narrated line (12 drawings/s, shown on twos at 24 fps).
usage: SCALE=1.5 python anim.py timing.json segs_dir"""
import json, math, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import animelib as A
from PIL import Image

timing = json.load(open(sys.argv[1]))
segs = sys.argv[2]
os.makedirs(segs, exist_ok=True)
FPS, GAP = 24, 0.05
S = A.S
bg = A.draw_bg()
fm = A.finish_masks()
OW, OH = 1080, 1920
BLINKS = (1.3, 3.9, 6.6, 8.8)


ARMP = dict(happy="down", excited="up", shock="cheek", laugh="belly", scared="up", angry="fist", sad="limp", smug="hip")
TILT = dict(happy=0, excited=-5, shock=2, laugh=8, scared=-3, angry=4, sad=-9, smug=7)
story = {l["id"]: l for l in json.load(open(sys.argv[3]))["lines"]}
CAM = {1: ("wide", 1), 2: ("close", 0), 3: ("medium", 0), 4: ("wide", 0), 5: ("close", 1), 6: ("medium", 1), 7: ("close", 0)}
lift = {4: (0, -170), 5: (-170, -170), 6: (-170, -110), 7: (-110, -60)}   # the kid floats too


def ease(x):
    x = min(1, max(0, x)); return x * x * (3 - 2 * x)


def crop_for(meta, k, tl, by):
    shot, inn = CAM[meta["id"]]
    k = k if inn else 1 - k
    if shot == "wide":
        z, cx, cy = 1.0 - 0.07 * k, 540, 1000
    elif shot == "close":
        z, cx, cy = 0.56 - 0.05 * k, 560, 930 + by
    else:
        z, cx, cy = 0.76 - 0.04 * k, 570, 1030 + by
    z *= 1 + 0.10 * math.exp(-tl * 16)          # punch-in on the cut
    z = min(z, 1.0)
    w, h = 1080 * z * S, 1920 * z * S
    x0 = min(max(0, cx * S - w / 2), A.W - w); y0 = min(max(0, cy * S - h / 2), A.H - h)
    return (int(x0), int(y0), int(x0 + w), int(y0 + h))


T, prev = 0.0, "down"
for meta in timing:
    i = meta["id"]; e = story[i]["expr"]
    n = math.ceil((meta["dur"] + GAP) * FPS)
    if os.environ.get("LINES") and str(i) not in os.environ["LINES"].split(","):
        T += n / FPS; prev = ARMP[e]; continue
    d = os.path.join(segs, f"f{i:02d}"); os.makedirs(d, exist_ok=True)
    A0, A1 = A.ARMS[prev], A.ARMS[ARMP[e]]
    l0, l1 = lift.get(i, (0, 0))
    for f in range(n):
        tl = f / FPS; t = T + tl
        if f % 2 == 0:
            on = [w for w in meta["words"] if w["s"] <= tl <= w["e"]]
            mouth = 0.25 + 0.75 * abs(math.sin(math.pi * (tl - on[0]["s"]) * 6)) if on else (0.55 if e in ("shock", "laugh", "excited") else 0.0)
            q = ease(tl / 0.22); ov = 1 + 0.25 * math.sin(math.pi * min(1, tl / 0.35)) * (tl < 0.35)   # overshoot
            mix = lambda a, b: tuple(a[j] + (b[j] - a[j]) * q * ov for j in (0, 1))
            hop = -38 * math.sin(math.pi * min(1, tl / 0.3))
            shake = dict(angry=5, scared=4).get(e, 0) * (1 if f % 4 else -1)
            by = l0 + (l1 - l0) * ease(tl / max(.1, n / FPS)) + hop + (10 * math.sin(2.2 * t) if i in lift else 0)
            if e == "laugh": by += -12 * abs(math.sin(tl * 13))
            P = dict(t=t, expr=e, arm=(mix(A0[0], A1[0]), mix(A0[1], A1[1]), A1[2]), front=ARMP[e] == "cheek",
                     tilt=TILT[e] * q + 1.5 * math.sin(2.5 * t), wave=(16 if e in ("excited", "scared", "angry") else 4) * math.sin(t * 13 if e != "sad" else t * 2),
                     bx=shake, by=by, look=((0, 7) if e == "sad" else (0, 0)),
                     bob=lambda x, t=t: 18 * math.sin(2 * math.pi * 0.45 * t + x * 0.013),
                     adx=7 * math.sin(4.4 * t), ady=6 * math.cos(4.4 * t), hdx=0, hdy=3 * math.sin(25 * tl) if on else 0,
                     tw=lambda j, t=t: 0.55 + 0.55 * abs(math.sin(3.2 * t + j * 1.7)),
                     blink=tl > .5 and (t % 2.3) < 0.1, mouth=mouth,
                     bowl=(1 + 60 * tl if i == 2 else 160) if i >= 2 else 0, paper=(1 + 60 * tl if i == 3 else 130) if i >= 3 else 0)
            last = A.finish(A.draw_frame(P, bg), fm)
        fr = last.crop(crop_for(meta, f / max(1, n - 1), tl, by)).resize((OW, OH), Image.LANCZOS)
        fr.save(os.path.join(d, f"{f:04d}.jpg"), quality=92)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", os.path.join(d, "%04d.jpg"), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", os.path.join(segs, f"{i:02d}.mp4")], check=True)
    print("line", i, n, flush=True); T += n / FPS; prev = ARMP[e]
