"""Render an anime story: python anime/render.py story.json timing.json segs_dir [first last]
Env SCALE (1.25 default), STILLS=1 -> only 3 frames per shot into segs_dir/still_NN_k.jpg."""
import json, math, os, random, subprocess, sys
os.environ.setdefault("SCALE", "1.25")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import animelib as A
from PIL import Image, ImageFilter

FPS, GAP = 24, 0.05
story = json.load(open(sys.argv[1])); timing = {t["id"]: t for t in json.load(open(sys.argv[2]))}
segs = sys.argv[3]; first, last = (int(v) for v in sys.argv[4:6]) if len(sys.argv) > 5 else (1, 999)
os.makedirs(segs, exist_ok=True)
STILLS = os.environ.get("STILLS"); S0 = A.S; FM = A.finish_masks(); BG = {}
for _n, _o in story.get("cast", {}).items():      # {"bully": {"base": "kid", "hc": "222222", ...}}
    A.CAST[_n] = {**A.CAST[_o.get("base", "kid")], **{k: v for k, v in _o.items() if k != "base"}}
ease = lambda x: (lambda v: v * v * (3 - 2 * v))(min(1, max(0, x)))
WILD = {"excited": 14, "scared": 16, "angry": 12, "shock": 6}


def back(x):   # ease with overshoot
    x = min(1, max(0, x)) - 1
    return x * x * (2.7 * x + 1.7) + 1


def fx_under(sh, tl, D):
    if "wind" in sh.get("fx", []):
        r = random.Random(3)
        for i in range(9):
            x, y = r.uniform(0, 1080), (r.uniform(0, 1500) + tl * 1300) % 1500 - 100
            A.comp((255, 255, 255), A.mask(A.limb((A.u(x), A.u(y)), (A.u(x - 12), A.u(y + 90)), A.u(4))).point(lambda v: v // 2))


RAIN = {}


def rain(kind, tl, n=16, size=.42):
    """any prop falling from the sky (sprites are cached, so it is cheap)"""
    if kind not in RAIN:
        S_ = A.S; w = int(420 * S_ * size); keep = A.canvas
        A.canvas = Image.new("RGB", (A.W, A.H), (0, 255, 0)); A.draw_prop(kind, dict(t=0), 540, 1000, size)
        box = (int(540 * S_ - w / 2), int(1000 * S_ - w * .85), int(540 * S_ + w / 2), int(1000 * S_ + w * .15))
        sp = A.canvas.crop(box); m = A.ImageChops.difference(sp, Image.new("RGB", sp.size, (0, 255, 0))).convert("L").point(lambda v: 255 if v > 12 else 0)
        RAIN[kind] = (sp, m); A.canvas = keep
    sp, m = RAIN[kind]; r = random.Random(7)
    for i in range(n):
        x, v, ph, a = r.uniform(0, 1080), r.uniform(900, 1500), r.uniform(0, 2100), r.uniform(-150, 150)
        y = (ph + tl * v) % 2100 - 150
        A.canvas.paste(sp.rotate(a * tl + ph), (int(x * A.S - sp.width / 2), int(y * A.S - sp.height / 2)), m.rotate(a * tl + ph))


def fx_over(sh, tl, D):
    for f in sh.get("fx", []):
        if f.startswith("rain:"): rain(f[5:], tl)
    if "confetti" in sh.get("fx", []) or "hearts" in sh.get("fx", []):
        r = random.Random(11); hearts = "hearts" in sh["fx"]
        for i in range(34 if not hearts else 12):
            x, y = r.uniform(0, 1080) + 30 * math.sin(tl * 3 + i), r.uniform(0, 1900); v = r.uniform(300, 700)
            if hearts: A.draw_prop("heart", {}, x, 1900 - (1900 - y + tl * v) % 1900, r.uniform(.18, .4))
            else:
                y = (y + tl * v) % 1900; a = tl * 6 + i; c, s_ = 13 * math.cos(a), 9
                A.comp(A.hx(("ef476f", "ffd166", "06d6a0", "4c8fe0", "ff924c")[i % 5]), A._q([(x - c, y - s_), (x + c, y - s_ + 4), (x + c, y + s_), (x - c, y + s_ - 4)]))
    fx = sh.get("fx", []); u = A.u
    if "debris" in fx:
        band = A._r(-10, -10, 1090, 165)          # ceiling; once broken, the head sticks out through a jagged hole
        if tl > .16:
            hole = A._q([(330, -20), (352, 60), (318, 108), (392, 128), (418, 180), (500, 150), (560, 190), (650, 160), (745, 192), (812, 150), (890, 182), (930, 122), (1002, 104), (962, 52), (992, -20)])
            band = A.ImageChops.subtract(band, hole)
        A.piece(band, A.hx("fff3dc"), k=.86, lw=4, rim=False)
        if tl > .16:
            for c in ([(318, 108), (262, 84), (232, 122), (170, 96)], [(1002, 104), (1034, 76), (1066, 100)], [(330, 30), (280, 22), (240, 48)]): A.ln(c, 6, A.LINE)
        r = random.Random(5)
        for i in range(16):
            q = max(0, tl - .16 - i * .02)
            if not q: continue
            x, y, z = 660 + r.uniform(-400, 400) * min(1, q * 1.6 + .3), 40 + 1500 * q * q + 150 * q, r.uniform(14, 40)
            a = q * r.uniform(-7, 7)
            A.piece(A._q([(x + z * math.cos(a + k), y + z * math.sin(a + k)) for k in (0, 1.4, 2.9, 4.6)]), A.hx("f3dcb4"), lw=2)
        A.soft(A.mask(A.ell(u(660), u(90), u(430), u(110))), (255, 246, 226), u(40), max(0, .8 - tl * .5) if tl > .1 else 0)
    if "dust" in fx:
        r = random.Random(8)
        for i in range(14):
            x, y = r.uniform(0, 1080), (r.uniform(0, 1500) + tl * 900) % 1600
            A.comp(A.hx("d9c39a"), A.mask(A.ell(u(x), u(y), u(r.uniform(4, 10)), u(r.uniform(4, 10)))))
    if "poof" in fx and tl < 1.0:
        k = ease(tl / .9); px, py = sh.get("poof_at", [540, 1480])
        for i in range(13):
            a = i * 2.4; d = 90 + 330 * k * (.6 + .4 * ((i * 7) % 5) / 4); rr = (170 - 10 * (i % 4)) * (1 - k) + 1
            m = A.mask(A.ell(u(px + d * math.cos(a)), u(py + d * .75 * math.sin(a)), u(rr), u(rr)))
            A.piece(m, A.hx("fbf8ff"), k=.86, lw=3, rim=False)
    if "zap" in fx:
        k = ease((tl - .35) / .5)
        if k > 0:
            x0, y0, x1, y1 = sh.get("zap", [433, 950, 610, 935])
            r = random.Random(int(tl * 12))
            pts = [(x0 + (x1 - x0) * k * i / 8 + (r.uniform(-34, 34) if 0 < i < 8 else 0), y0 + (y1 - y0) * k * i / 8 + (r.uniform(-34, 34) if 0 < i < 8 else 0)) for i in range(9)]
            m = A.mask(lambda d: d.line([(u(x), u(y)) for x, y in pts], fill=255, width=u(26), joint="curve"))
            A.soft(m, A.hx("c77dff"), u(24), 1); A.comp(A.hx("e3c2ff"), m)
            A.comp((255, 255, 255), A.mask(lambda d: d.line([(u(x), u(y)) for x, y in pts], fill=255, width=u(10), joint="curve")))


def speed_lines(img, seed):
    """manga focus lines around the frame edge, drawn after the camera"""
    W, H = img.size; r = random.Random(seed); m = Image.new("L", img.size, 0); d = A.ImageDraw.Draw(m)
    for i in range(46):
        a = r.uniform(0, 2 * math.pi); r0 = r.uniform(.50, .66); w = r.uniform(.006, .02)
        p = lambda ang, rad: (W / 2 + math.cos(ang) * W * rad * 1.05, H * .46 + math.sin(ang) * H * rad * .82)
        d.polygon([p(a, r0), p(a - w, 1.5), p(a + w, 1.5)], fill=215)
    return Image.composite(Image.new("RGB", img.size, (255, 255, 255)), img, m)


def actor(it, tl, D, T, words, idx):
    it = dict(it); to = it.get("to", {}); k = tl / (max(.05, it.get("dur", 1) * D))
    k = (tl / max(.05, it["dur"]) if it.get("dur", 1) < .5 else k)
    q = back(k) if it.get("dur", 1) < .5 else (min(1, k) if it.get("run") else ease(k))
    v = {n: it.get(n, 0) + (to[n] - it.get(n, 0)) * q for n in to}
    x, y, z, tilt = (v.get(n, it.get(n, d)) for n, d in (("x", 540), ("y", 1750), ("size", 1.0), ("tilt", 0)))
    t = T + tl
    on = [w for w in words if w["s"] <= tl <= w["e"]]
    if it.get("prop") == "cat":
        m = it.get("mouth")
        mo = (.5 + .5 * math.sin(t * 11)) if m == "eat" else (.35 if m == "shock" else (.55 * max(0, math.sin((tl - .5) * 5)) if tl > .5 else 0))
        sq = 1
        A.shadow(x, y + 20 * z, 300 * z)
        A.draw_cat(dict(t=t, mouth=m, mo=mo, paper=it.get("paper"), house=it.get("house"), angry=m == "eat", left=1 - .9 * ease((tl / D - .25) / .7)), x, y, z * sq)
        return
    if it.get("prop"):
        yy = y + (24 * math.sin(2.8 * t + idx * 1.3) if it.get("float") else 0) - (90 * z * abs(math.sin(t * 7 + idx)) if it.get("bounce") else 0)
        if not it.get("float") and y > 1300: A.shadow(x, y + 14, 110 * z)
        A.draw_prop(it["prop"], dict(t=t, color=it.get("color") or None, mo=abs(math.sin(t * 9))) if it.get("color") else dict(t=t, mo=abs(math.sin(t * 9))), x, yy, z, tilt + it.get("spin", 0) * tl)
        return
    e = it.get("expr", "happy"); talker = it.get("talk", False)
    mouth = .25 + .75 * abs(math.sin(math.pi * (tl - on[0]["s"]) * 6)) if on and talker else (.6 if e in ("shock", "laugh", "excited", "scared") else 0)
    hop = 34 * math.sin(math.pi * min(1, max(0, tl - idx * .06) / .28)) * (not it.get("fly"))
    wild = WILD.get(e, 3)
    bx = (4 if int(tl * 12) % 2 else -4) if e in ("scared", "angry") else 0
    by = -hop * z - (10 * abs(math.sin(tl * 13)) if e == "laugh" else 0) + (22 * math.sin(t * 5) if it.get("fly") else 0)
    dead = it.get("dead"); dead = dead is not None and tl / D >= dead
    if dead and it["dead"] > 0: e, mouth = "shock", .5
    P = dict(t=t, expr=e, arm=it.get("arm", "down"), arm2=it.get("arm2", "down"), spoon=it.get("spoon", False), dead=dead,
             tilt=tilt + 1.6 * math.sin(2.4 * t + idx), wave=wild * math.sin(t * (12 if wild > 5 else 2.2) + idx), blink=e not in ("shock", "scared", "excited") and tl > .4 and ((t + idx * .9) % 2.4) < .1,
             mouth=mouth, look=it.get("look", (0, 0)), adx=7 * math.sin(4.4 * t), ady=6 * math.cos(4.4 * t), hdy=3 * math.sin(25 * tl) if on and talker else 0,
             tw=lambda j: .55 + .55 * abs(math.sin(3.2 * t + j * 1.7)), step=t * 17 if it.get("run") else (0.9 + .5 * math.sin(t * 7) if it.get("fly") else None))
    if it.get("run"): by -= 16 * abs(math.sin(t * 17)) * z
    if not it.get("fly"): A.shadow(x, y, 190 * z)
    A.draw_char(it["who"], P, x + bx * z, y + by, z)


def camera(sh, tl, D):
    cams = sh.get("cam", [[0, 1, 540, 960, .94, 540, 960]]); k = tl / D
    c = [c for c in cams if c[0] <= k][-1]; i = cams.index(c); end = cams[i + 1][0] if i + 1 < len(cams) else 1
    q = (k - c[0]) / max(.01, end - c[0]); z, x, y = (c[1 + j] + (c[4 + j] - c[1 + j]) * q for j in range(3))
    z = min(1, z * (1 + .10 * math.exp(-(tl - c[0] * D) * 16)))
    if "shake" in sh.get("fx", []):
        a = 13 * (.35 + .65 * math.exp(-tl * 1.1)); f = int(tl * 24); x += a * math.sin(f * 2.1); y += a * math.cos(f * 2.9)
        z = min(z, .97)
    w, h = 1080 * z * S0, 1920 * z * S0
    x0, y0 = min(max(0, x * S0 - w / 2), A.W - w), min(max(0, y * S0 - h / 2), A.H - h)
    return tuple(int(v) for v in (x0, y0, x0 + w, y0 + h))


WARN = set()


def safe(fn, *a):
    before, s0 = A.canvas.copy(), A.S
    try:
        fn(*a)
    except Exception as e:
        A.canvas, A.S = before, s0
        if repr(e) not in WARN:
            WARN.add(repr(e)); print("WARNING skipped", fn.__name__, type(e).__name__, e, flush=True)


THUMB = story.get("thumbnail", {}) if os.environ.get("THUMB") else None      # clean frame of the thumbnail line -> $THUMB

T = 0.0
for line in story["lines"]:
    i, sh = line["id"], line["shot"]; tm = timing[i]; n = math.ceil((tm["dur"] + GAP) * FPS); D = n / FPS
    if not first <= i <= last or (THUMB is not None and i != int(THUMB.get("line", 1))):
        T += D; continue
    key = (sh["set"], sh.get("time"))
    if key not in BG: BG[key] = A.make_set(sh["set"], sh.get("time") == "night")
    items = [dict(it) for it in sh["items"]]
    if not any(it.get("talk") for it in items):
        for it in items:
            if it.get("who") == "kid": it["talk"] = True
    d = os.path.join(segs, f"f{i:02d}"); os.makedirs(d, exist_ok=True)
    if THUMB is not None:
        STILLS = "1"
    frames = [int(n * float(THUMB.get("at", .6))) // 2 * 2] if THUMB is not None else [int(n * k) // 2 * 2 for k in (.12, .5, .9)] if STILLS else range(n)
    for f in frames:
        tl = f / FPS
        if f % 2 == 0:
            A.canvas = BG[key].copy()
            safe(fx_under, sh, tl, D)
            for q, it in enumerate(items): safe(actor, it, tl, D, T, tm["words"], q)
            safe(fx_over, sh, tl, D)
            img = A.finish(A.canvas, FM)
        fr = img.crop(camera(sh, tl, D)).resize((1080, 1920), Image.LANCZOS)
        if "lines" in sh.get("fx", []): fr = speed_lines(fr, f // 3)
        if "zap" in sh.get("fx", []) and tl > D - .12: fr = Image.blend(fr, Image.new("RGB", fr.size, (255, 255, 255)), .75)
        if THUMB is not None:
            fr.save(os.environ["THUMB"], quality=95); continue
        fr.save(os.path.join(segs, f"still_{i:02d}_{f:03d}.jpg") if STILLS else os.path.join(d, f"{f:04d}.jpg"), quality=92)
    if not STILLS:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", os.path.join(d, "%04d.jpg"), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", os.path.join(segs, f"{i:02d}.mp4")], check=True)
        subprocess.run(["rm", "-rf", d])
    print("line", i, n, flush=True); T += D
