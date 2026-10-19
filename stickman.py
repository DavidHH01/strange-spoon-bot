#!/usr/bin/env python3
"""
Stickman motion-graphics renderer for Strange Spoon ("notebook doodle" style).

A short.json with a "scenes" list is animated entirely in code (no AI video):

    "scenes": [
      {
        "say": "The pyramid builders got paid in beer.",      # part of the narration
        "bg": "sand",                                          # cream|sand|sky|mint|pink|lilac|night
        "actors": [ {"x": 0.32, "pose": "hold_up", "hold": "🍺", "face": "happy"} ],
        "props":  [ {"shape": "pyramid", "x": 0.72, "size": 0.42},
                    {"emoji": "🍞", "x": 0.2, "y": 0.3, "size": 0.14, "at": 0.5} ],
        "text":   {"value": "PAID IN BEER?!", "y": 0.15},
        "beats":  [ {"at": 0.6, "actor": 0, "pose": "cheer", "face": "happy"} ]
      }, ...
    ]

x / y are fractions of the 1080x1920 frame (an actor's y is its feet; default the ground).
"at" is a fraction of the scene's duration. The narration is the scenes' "say" texts joined,
and every scene starts exactly when the voice reaches its words.
"""
import io
import json
import math
import os
import random
import re
import subprocess
import urllib.request
import wave
from pathlib import Path

import cairocffi as cairo

W, H, FPS = 1080, 1920, 30
GROUND = 0.69
TRANS = 0.38                       # seconds of the slide between scenes
INK = (0.13, 0.13, 0.16)
CHALK = (0.95, 0.95, 0.9)
YELLOW = (1.0, 0.85, 0.1)
RED = (0.86, 0.2, 0.2)
GREEN = (0.15, 0.6, 0.33)
PAPERS = {
    "cream": (0.988, 0.973, 0.93), "sand": (0.99, 0.945, 0.86), "sky": (0.93, 0.96, 0.99),
    "mint": (0.93, 0.975, 0.94), "pink": (0.99, 0.94, 0.94), "lilac": (0.955, 0.94, 0.99),
    "night": (0.15, 0.2, 0.22),
}
LABEL_FONT = os.environ.get("LABEL_FONT", "Permanent Marker")
EMOJI_DIR = os.environ.get("EMOJI_DIR", "")
EMOJI_CACHE = Path(os.environ.get("EMOJI_CACHE", "/tmp/emoji-cache"))
EMOJI_CDN = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.1.0/assets/svg/{}.svg"


# ----------------------------------------------------------------- easing
def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def smooth(t):
    t = clamp(t)
    return t * t * t * (t * (t * 6 - 15) + 10)


def ease_out_back(t, s=1.5):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def lerp(a, b, t):
    return a + (b - a) * t


# ------------------------------------------------------------------ poses
# degrees: 0 = down, 90 = forward (facing side), 180 = up, -90 = backward
# arms "fa"/"ba" (front/back): (upper, lower); legs "fl"/"bl": (thigh, shin)
POSES = {
    "stand":    {"fa": (14, 4),    "ba": (-14, -4),   "fl": (6, 0),    "bl": (-6, 0),    "lean": 0},
    "point":    {"fa": (92, 88),   "ba": (-12, -2),   "fl": (10, 0),   "bl": (-8, 0),    "lean": 4},
    "point_up": {"fa": (122, 168), "ba": (-12, -2),   "fl": (6, 0),    "bl": (-6, 0),    "lean": -2},
    "wave":     {"fa": (108, 160), "ba": (-12, -2),   "fl": (6, 0),    "bl": (-6, 0),    "lean": 0},
    "cheer":    {"fa": (112, 150), "ba": (-112, -150), "fl": (16, 4),  "bl": (-16, -4),  "lean": 0},
    "shock":    {"fa": (96, 148),  "ba": (-96, -148), "fl": (14, 2),   "bl": (-14, -2),  "lean": -6},
    "shrug":    {"fa": (40, 135),  "ba": (-40, -135), "fl": (6, 0),    "bl": (-6, 0),    "lean": 0, "head": -6},
    "think":    {"fa": (30, 160),  "ba": (18, 92),    "fl": (6, 0),    "bl": (-6, 0),    "lean": 0, "head": 10},
    "hold":     {"fa": (34, 98),   "ba": (-12, -2),   "fl": (6, 0),    "bl": (-6, 0),    "lean": 2},
    "hold_up":  {"fa": (122, 168), "ba": (-12, -2),   "fl": (8, 0),    "bl": (-8, 0),    "lean": -3},
    "pull":     {"fa": (82, 86),   "ba": (72, 80),    "fl": (32, 6),   "bl": (-26, -14), "lean": -20},
    "push":     {"fa": (84, 94),   "ba": (74, 88),    "fl": (-4, -10), "bl": (-36, -18), "lean": 20},
    "sad":      {"fa": (4, 0),     "ba": (-4, 0),     "fl": (4, 0),    "bl": (-4, 0),    "lean": 9, "head": 24},
    "facepalm": {"fa": (52, 168),  "ba": (-10, -2),   "fl": (6, 0),    "bl": (-6, 0),    "lean": 6, "head": 14},
    "sit":      {"fa": (30, 70),   "ba": (12, 60),    "fl": (88, 0),   "bl": (82, -4),   "lean": -4},
    "walk":     {"fa": (14, 4),    "ba": (-14, -4),   "fl": (6, 0),    "bl": (-6, 0),    "lean": 4, "cycle": "walk"},
    "run":      {"fa": (40, 110),  "ba": (-40, 30),   "fl": (6, 0),    "bl": (-6, 0),    "lean": 14, "cycle": "run"},
}


def pose_lerp(a, b, t):
    out = {k: (lerp(a[k][0], b[k][0], t), lerp(a[k][1], b[k][1], t)) for k in ("fa", "ba", "fl", "bl")}
    out["lean"] = lerp(a.get("lean", 0), b.get("lean", 0), t)
    out["head"] = lerp(a.get("head", 0), b.get("head", 0), t)
    out["cycle"] = b.get("cycle") if t > 0.5 else a.get("cycle")
    return out


def animate_pose(p, tm, phase):
    """Secondary motion so nobody is ever frozen: sway, breathing, walk cycles."""
    p = dict(p)
    sw = math.sin(tm * 2.1 + phase)
    p["fa"] = (p["fa"][0] + 3 * sw, p["fa"][1] + 5 * sw)
    p["ba"] = (p["ba"][0] - 3 * sw, p["ba"][1] - 5 * sw)
    p["lean"] = p.get("lean", 0) + 1.2 * math.sin(tm * 1.3 + phase)
    p["head"] = p.get("head", 0) + 2.5 * math.sin(tm * 1.7 + phase)
    cyc = p.get("cycle")
    if cyc:
        sp, amp = (7.5, 28) if cyc == "walk" else (12.0, 46)
        s = math.sin(tm * sp + phase)
        p["fl"] = (amp * s, amp * s - 24 * max(0, -s))
        p["bl"] = (-amp * s, -amp * s - 24 * max(0, s))
        p["fa"] = (p["fa"][0] - 0.7 * amp * s, p["fa"][1] - 0.7 * amp * s)
        p["ba"] = (p["ba"][0] + 0.7 * amp * s, p["ba"][1] + 0.7 * amp * s)
    return p


# ---------------------------------------------------------------- drawing
class Wobble:
    """Subtle hand-drawn 'line boil'."""
    def __init__(self, frame):
        self.boil = frame // 5

    def rng(self, *key):
        return random.Random(hash((self.boil,) + key))


def wobbly_line(ctx, pts, wob, key, amp=1.4):
    r = wob.rng(*key)
    ctx.move_to(*pts[0])
    for i in range(1, len(pts)):
        (x0, y0), (x1, y1) = pts[i - 1], pts[i]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1
        off = r.uniform(-amp, amp)
        nx, ny = -dy / ln * off, dx / ln * off
        ctx.curve_to(x0 + dx * 0.33 + nx, y0 + dy * 0.33 + ny, x0 + dx * 0.66 + nx, y0 + dy * 0.66 + ny, x1, y1)


def stroke(ctx, color=INK, width=12.0):
    ctx.set_source_rgb(*color)
    ctx.set_line_width(width)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke()


def bendy(ctx, a, j, b):
    """A limb as one smooth curve (soft knees and elbows)."""
    ctx.move_to(*a)
    c1 = (lerp(a[0], j[0], 0.85), lerp(a[1], j[1], 0.85))
    c2 = (lerp(b[0], j[0], 0.85), lerp(b[1], j[1], 0.85))
    ctx.curve_to(c1[0], c1[1], c2[0], c2[1], b[0], b[1])


def limb(origin, a1, a2, l1, l2, facing):
    r1, r2 = math.radians(a1), math.radians(a2)
    j = (origin[0] + math.sin(r1) * l1 * facing, origin[1] + math.cos(r1) * l1)
    e = (j[0] + math.sin(r2) * l2 * facing, j[1] + math.cos(r2) * l2)
    return origin, j, e


def draw_stickman(ctx, x, y, scale, pose, face, facing, wob, key, ink, paper, tm, phase, hold_img=None):
    u = 100 * scale
    lw = 0.13 * u
    thigh, shin, torso = 0.8 * u, 0.78 * u, 1.12 * u
    ua, fa_ = 0.7 * u, 0.66 * u
    lean = math.radians(pose.get("lean", 0)) * facing
    # build the skeleton around a hip at (0, 0), then drop it so the lowest foot is on y
    legs = {s: limb((0, 0), pose[s][0], pose[s][1], thigh, shin, facing) for s in ("bl", "fl")}
    lowest = max(legs["bl"][2][1], legs["fl"][2][1])
    breathe = math.sin(tm * 3.0 + phase) * 0.025 * u
    ox, oy = x, y - lowest
    def P(pt):
        return (pt[0] + ox, pt[1] + oy)
    neck = (math.sin(lean) * torso, -math.cos(lean) * torso + breathe)
    sh = (neck[0] * 0.9, neck[1] * 0.9)
    arms = {s: limb(sh, pose[s][0], pose[s][1], ua, fa_, facing) for s in ("ba", "fa")}
    ctx.save()
    # back limbs slightly lighter for depth
    for s in ("bl",):
        a, j, e = legs[s]
        bendy(ctx, P(a), P(j), P(e)); stroke(ctx, ink, lw)
        _foot(ctx, P(e), facing, u, ink, lw)
    a, j, e = arms["ba"]
    bendy(ctx, P(a), P(j), P(e)); stroke(ctx, ink, lw)
    _hand(ctx, P(e), u, ink)
    a, j, e = legs["fl"]
    bendy(ctx, P(a), P(j), P(e)); stroke(ctx, ink, lw)
    _foot(ctx, P(e), facing, u, ink, lw)
    # torso, slightly curved
    hip, nk = P((0, 0)), P(neck)
    mid = ((hip[0] + nk[0]) / 2 - 0.04 * u * facing, (hip[1] + nk[1]) / 2)
    bendy(ctx, hip, mid, nk); stroke(ctx, ink, lw)
    # head
    hr = 0.7 * u
    ht = lean + math.radians(pose.get("head", 0)) * facing
    hc = (nk[0] + math.sin(ht) * (hr + 0.06 * u), nk[1] - math.cos(ht) * (hr + 0.06 * u))
    a, j, e = arms["fa"]
    raised = e[1] < sh[1] - 0.15 * u
    if raised:
        bendy(ctx, P(a), P(j), P(e)); stroke(ctx, ink, lw)
        _hand(ctx, P(e), u, ink)
    rr = wob.rng(*key, "h")
    ctx.new_path()
    ctx.save()
    ctx.translate(hc[0], hc[1])
    ctx.scale(1 + rr.uniform(-0.01, 0.01), 1 + rr.uniform(-0.01, 0.01))
    ctx.arc(0, 0, hr, 0, 2 * math.pi)
    ctx.restore()
    ctx.set_source_rgb(*[min(1, c + 0.02) for c in paper]) if ink == CHALK else ctx.set_source_rgb(1, 1, 1)
    ctx.fill_preserve()
    stroke(ctx, ink, lw)
    blink = (tm + phase * 1.7) % 3.3 < 0.12
    draw_face(ctx, hc, hr, face, facing, ink, blink, ht)
    # front arm last (in front of body)
    if not raised:
        bendy(ctx, P(a), P(j), P(e)); stroke(ctx, ink, lw)
        _hand(ctx, P(e), u, ink)
    if hold_img is not None:
        hx, hy = P(e)
        draw_image(ctx, hold_img, hx + 0.05 * u * facing, hy - hold_img.get_height() * 0.28, 1.0)
    ctx.restore()


def _hand(ctx, p, u, ink):
    ctx.new_path()
    ctx.arc(p[0], p[1], 0.1 * u, 0, 2 * math.pi)
    ctx.set_source_rgb(*ink)
    ctx.fill()


def _foot(ctx, p, facing, u, ink, lw):
    ctx.move_to(p[0] - 0.04 * u * facing, p[1])
    ctx.line_to(p[0] + 0.2 * u * facing, p[1])
    stroke(ctx, ink, lw)


def draw_face(ctx, c, r, face, facing, ink, blink, tilt):
    ctx.save()
    ctx.translate(*c)
    ctx.rotate(tilt * 0.5)
    ex = 0.2 * r * facing
    ey = -0.1 * r
    ctx.set_source_rgb(*ink)
    for dx in (-0.3 * r, 0.3 * r):
        ctx.new_path()
        if blink:
            ctx.move_to(ex + dx - 0.1 * r, ey); ctx.line_to(ex + dx + 0.1 * r, ey)
            ctx.set_line_width(0.07 * r); ctx.stroke()
            continue
        big = 1.35 if face == "shock" else 1.0
        ctx.save()
        ctx.translate(ex + dx, ey)
        ctx.scale(0.085 * r * big, 0.13 * r * big)
        ctx.arc(0, 0, 1, 0, 2 * math.pi)
        ctx.restore()
        ctx.fill()
        ctx.arc(ex + dx + 0.03 * r, ey - 0.05 * r, 0.03 * r * big, 0, 2 * math.pi)  # sparkle
        ctx.set_source_rgb(1, 1, 1) if ink != CHALK else ctx.set_source_rgb(0.15, 0.2, 0.22)
        ctx.fill()
        ctx.set_source_rgb(*ink)
    mx, my = ex, 0.36 * r
    ctx.new_path()
    ctx.set_line_width(0.075 * r)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if face == "happy":
        ctx.move_to(mx - 0.26 * r, my - 0.06 * r)
        ctx.curve_to(mx - 0.2 * r, my + 0.26 * r, mx + 0.2 * r, my + 0.26 * r, mx + 0.26 * r, my - 0.06 * r)
        ctx.close_path()
        ctx.fill()
        ctx.set_source_rgba(1, 0.45, 0.5, 0.35)  # blush
        for dx in (-0.5 * r, 0.5 * r):
            ctx.arc(ex + dx, my - 0.12 * r, 0.11 * r, 0, 2 * math.pi)
            ctx.fill()
    elif face == "smug":
        ctx.move_to(mx - 0.22 * r, my + 0.02 * r)
        ctx.curve_to(mx, my + 0.1 * r, mx + 0.18 * r, my + 0.02 * r, mx + 0.3 * r, my - 0.12 * r)
        ctx.stroke()
    elif face == "sad":
        ctx.arc(mx, my + 0.2 * r, 0.22 * r, math.radians(205), math.radians(335))
        ctx.stroke()
        for s in (-1, 1):
            ctx.move_to(ex + s * 0.42 * r, ey - 0.26 * r)
            ctx.line_to(ex + s * 0.18 * r, ey - 0.36 * r)
        ctx.stroke()
    elif face == "shock":
        ctx.save(); ctx.translate(mx, my + 0.04 * r); ctx.scale(0.13 * r, 0.18 * r)
        ctx.arc(0, 0, 1, 0, 2 * math.pi); ctx.restore(); ctx.fill()
        for dx in (-0.3 * r, 0.3 * r):
            ctx.move_to(ex + dx - 0.12 * r, ey - 0.36 * r)
            ctx.curve_to(ex + dx - 0.04 * r, ey - 0.44 * r, ex + dx + 0.04 * r, ey - 0.44 * r, ex + dx + 0.12 * r, ey - 0.38 * r)
        ctx.stroke()
    elif face == "angry":
        ctx.move_to(mx - 0.18 * r, my + 0.06 * r)
        ctx.curve_to(mx - 0.06 * r, my - 0.04 * r, mx + 0.06 * r, my - 0.04 * r, mx + 0.18 * r, my + 0.06 * r)
        for s in (-1, 1):
            ctx.move_to(ex + s * 0.44 * r, ey - 0.34 * r)
            ctx.line_to(ex + s * 0.14 * r, ey - 0.2 * r)
        ctx.stroke()
    else:
        ctx.move_to(mx - 0.16 * r, my); ctx.line_to(mx + 0.16 * r, my)
        ctx.stroke()
    ctx.restore()


# ----------------------------------------------------------------- paper
_grain = {}


def paper_grain(variant):
    if variant not in _grain:
        import numpy as np
        rng = np.random.default_rng(variant)
        gw, gh = W // 2, H // 2
        a = (rng.random((gh, gw)) ** 3 * 26).astype(np.uint8)
        data = np.zeros((gh, gw, 4), dtype=np.uint8)
        data[..., 3] = a  # premultiplied black with low alpha
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, gw, gh)
        buf = surf.get_data()
        stride = surf.get_stride()
        arr = np.frombuffer(buf, dtype=np.uint8).reshape(gh, stride)
        arr[:, : gw * 4] = data.reshape(gh, gw * 4)
        surf.mark_dirty()
        _grain[variant] = surf
    return _grain[variant]


def draw_paper(ctx, color, night, frame):
    ctx.set_source_rgb(*color)
    ctx.paint()
    # ruled lines + margin, like a school notebook
    line_c = (1, 1, 1, 0.07) if night else (0.45, 0.62, 0.86, 0.33)
    ctx.set_source_rgba(*line_c)
    ctx.set_line_width(2.4)
    y = 230
    while y < H:
        ctx.move_to(0, y); ctx.line_to(W, y)
        y += 74
    ctx.stroke()
    if not night:
        ctx.set_source_rgba(0.9, 0.3, 0.35, 0.45)
        ctx.set_line_width(3)
        ctx.move_to(118, 0); ctx.line_to(118, H)
        ctx.stroke()
        for hy in (H * 0.18, H * 0.5, H * 0.82):  # punched holes
            ctx.arc(52, hy, 20, 0, 2 * math.pi)
            ctx.set_source_rgba(0, 0, 0, 0.08)
            ctx.fill()
    ctx.save()
    ctx.scale(2, 2)
    ctx.set_source_surface(paper_grain((frame // 6) % 3), 0, 0)
    ctx.paint_with_alpha(0.25 if night else 1.0)
    ctx.restore()
    # soft vignette
    g = cairo.RadialGradient(W / 2, H * 0.45, H * 0.3, W / 2, H * 0.45, H * 0.75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, 0.18 if night else 0.08)
    ctx.set_source(g)
    ctx.paint()


# ----------------------------------------------------------------- emoji
_img_cache = {}


def _emoji_svg(ch):
    cps = [f"{ord(c):x}" for c in ch]
    names = list(dict.fromkeys(["-".join(cps), "-".join(c for c in cps if c != "fe0f")]))
    for n in names:
        for d in ([Path(EMOJI_DIR)] if EMOJI_DIR else []) + [EMOJI_CACHE]:
            f = d / f"{n}.svg"
            if f.exists():
                return f.read_bytes()
    for n in names:
        try:
            data = urllib.request.urlopen(EMOJI_CDN.format(n), timeout=20).read()
            EMOJI_CACHE.mkdir(parents=True, exist_ok=True)
            (EMOJI_CACHE / f"{n}.svg").write_bytes(data)
            return data
        except Exception:
            continue
    raise ValueError(f"Emoji not found: {ch!r}")


def emoji_image(ch, px, sticker=True):
    """The emoji as a 'sticker': white outline and a soft shadow."""
    px = int(px)
    key = (ch, px, sticker)
    if key not in _img_cache:
        import cairosvg
        png = cairosvg.svg2png(bytestring=_emoji_svg(ch), output_width=px, output_height=px)
        img = cairo.ImageSurface.create_from_png(io.BytesIO(png))
        if not sticker:
            _img_cache[key] = img
            return img
        pad = max(6, int(px * 0.06))
        out = cairo.ImageSurface(cairo.FORMAT_ARGB32, px + pad * 2 + 8, px + pad * 2 + 8)
        c = cairo.Context(out)
        c.set_source_rgba(0, 0, 0, 0.13)
        c.mask_surface(img, pad + 6, pad + 8)
        c.set_source_rgb(1, 1, 1)
        for k in range(20):
            a = 2 * math.pi * k / 20
            c.mask_surface(img, pad + math.cos(a) * pad, pad + math.sin(a) * pad)
        c.set_source_surface(img, pad, pad)
        c.paint()
        _img_cache[key] = out
    return _img_cache[key]


_warned = set()


def safe_emoji(ch, px, sticker=True):
    try:
        return emoji_image(ch, px, sticker)
    except Exception as e:
        if ch not in _warned:
            print(f"  (skipping emoji {ch!r}: {e})")
            _warned.add(ch)
        return None


def draw_image(ctx, img, cx, cy, s, rot=0.0):
    if s <= 0.01:
        return
    w, h = img.get_width(), img.get_height()
    ctx.save()
    ctx.translate(cx, cy)
    ctx.rotate(rot)
    ctx.scale(s, s)
    ctx.set_source_surface(img, -w / 2, -h / 2)
    ctx.get_source().set_filter(cairo.FILTER_GOOD)
    ctx.paint()
    ctx.restore()


# ---------------------------------------------------------------- shapes
def _round_rect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def draw_shape(ctx, kind, cx, cy, size, s, wob, key, opts, ink):
    if s <= 0.01:
        return
    sz = size * W
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(s, s)
    ctx.translate(-cx, -cy)
    if kind == "pyramid":
        base = cy
        pts = [(cx - sz * 0.6, base), (cx, base - sz * 0.62), (cx + sz * 0.6, base)]
        ctx.move_to(*pts[0]); ctx.line_to(*pts[1]); ctx.line_to(*pts[2]); ctx.close_path()
        ctx.set_source_rgb(0.93, 0.78, 0.5); ctx.fill()
        ctx.move_to(*pts[1]); ctx.line_to(cx + sz * 0.6, base); ctx.line_to(cx + sz * 0.06, base)
        ctx.close_path(); ctx.set_source_rgba(0.6, 0.42, 0.18, 0.3); ctx.fill()
        for i in range(1, 6):
            yy = base - sz * 0.62 * i / 6
            half = sz * 0.6 * (1 - i / 6)
            wobbly_line(ctx, [(cx - half + 6, yy), (cx + half - 6, yy)], wob, key + (i,), 1.0)
            stroke(ctx, (0.6, 0.45, 0.25), 3.5)
        wobbly_line(ctx, pts + [pts[0]], wob, key, 1.4)
        stroke(ctx, ink, 8)
    elif kind in ("block", "box"):
        w_, h_ = sz, sz * 0.6
        ctx.rectangle(cx - w_ / 2, cy - h_, w_, h_)
        ctx.set_source_rgb(0.86, 0.79, 0.64) if kind == "block" else ctx.set_source_rgb(0.84, 0.66, 0.44)
        ctx.fill()
        pts = [(cx - w_ / 2, cy), (cx - w_ / 2, cy - h_), (cx + w_ / 2, cy - h_), (cx + w_ / 2, cy), (cx - w_ / 2, cy)]
        wobbly_line(ctx, pts, wob, key, 1.4); stroke(ctx, ink, 8)
    elif kind == "tomb":
        w_, h_ = sz * 0.6, sz * 0.5
        ctx.rectangle(cx - w_ / 2, cy - h_, w_, h_)
        ctx.set_source_rgb(0.82, 0.74, 0.6); ctx.fill()
        ctx.rectangle(cx - w_ * 0.12, cy - h_ * 0.55, w_ * 0.24, h_ * 0.55)
        ctx.set_source_rgb(0.2, 0.17, 0.14); ctx.fill()
        pts = [(cx - w_ / 2, cy), (cx - w_ / 2, cy - h_), (cx + w_ / 2, cy - h_), (cx + w_ / 2, cy)]
        wobbly_line(ctx, pts, wob, key, 1.4); stroke(ctx, ink, 7)
    elif kind == "sun":
        ctx.arc(cx, cy, sz * 0.22, 0, 2 * math.pi)
        ctx.set_source_rgb(*YELLOW); ctx.fill_preserve(); stroke(ctx, (0.95, 0.6, 0.05), 5)
        rot = opts.get("_t", 0) * 0.4
        for i in range(10):
            a = i * math.pi / 5 + rot
            ctx.move_to(cx + math.cos(a) * sz * 0.3, cy + math.sin(a) * sz * 0.3)
            ctx.line_to(cx + math.cos(a) * sz * 0.42, cy + math.sin(a) * sz * 0.42)
        stroke(ctx, (0.95, 0.6, 0.05), 8)
    elif kind == "rope":
        x2, y2 = opts.get("x2", 0.5) * W, opts.get("y2", GROUND) * H
        sag = 14 + 4 * math.sin(opts.get("_t", 0) * 6)
        ctx.move_to(cx, cy)
        ctx.curve_to(lerp(cx, x2, 0.33), lerp(cy, y2, 0.33) + sag, lerp(cx, x2, 0.66), lerp(cy, y2, 0.66) + sag, x2, y2)
        stroke(ctx, (0.55, 0.38, 0.2), 8)
    elif kind == "cross":
        for (a, b) in (((-1, -1), (1, 1)), ((1, -1), (-1, 1))):
            wobbly_line(ctx, [(cx + a[0] * sz / 2, cy + a[1] * sz / 2), (cx + b[0] * sz / 2, cy + b[1] * sz / 2)], wob, key + (a,), 2)
            stroke(ctx, RED, sz * 0.085)
    elif kind == "check":
        wobbly_line(ctx, [(cx - sz * 0.4, cy), (cx - sz * 0.1, cy + sz * 0.3), (cx + sz * 0.45, cy - sz * 0.35)], wob, key, 2)
        stroke(ctx, GREEN, sz * 0.1)
    elif kind == "arrow":
        dx = opts.get("dir", 1)
        x0, x1 = cx - dx * sz / 2, cx + dx * sz / 2
        ctx.move_to(x0, cy); ctx.curve_to(cx - dx * sz * 0.15, cy - sz * 0.22, cx + dx * sz * 0.15, cy - sz * 0.22, x1, cy)
        stroke(ctx, RED, 11)
        ctx.move_to(x1 - dx * sz * 0.17, cy - sz * 0.15); ctx.line_to(x1, cy); ctx.line_to(x1 - dx * sz * 0.2, cy + sz * 0.08)
        stroke(ctx, RED, 11)
    elif kind == "bubble":
        bw, bh = sz, sz * 0.75
        tail = opts.get("tail", -1)
        ctx.new_path()
        _round_rect(ctx, cx - bw / 2, cy - bh / 2, bw, bh, bh * 0.38)
        ctx.set_source_rgb(1, 1, 1); ctx.fill_preserve(); stroke(ctx, INK, 7)
        for k, rr in ((0.62, 0.07), (0.8, 0.045)):  # thought dots
            ctx.arc(cx + tail * bw * 0.2 * (1 + k), cy + bh / 2 + bh * 0.3 * k * 1.4, bh * rr, 0, 2 * math.pi)
            ctx.set_source_rgb(1, 1, 1); ctx.fill_preserve(); stroke(ctx, INK, 6)
        img = safe_emoji(opts["emoji"], bh * 0.62, sticker=False) if opts.get("emoji") else None
        if img is not None:
            draw_image(ctx, img, cx, cy, 1.0)
        elif opts.get("value"):
            draw_label(ctx, opts["value"], cx, cy, bh * 0.0012, 1.0, 0, ink=INK, highlight=None)
    elif kind == "counter":
        prog = opts.get("_prog", 1.0)
        txt = opts.get("prefix", "") + f"{int(opts.get('value', 0) * smooth(prog)):,}" + opts.get("suffix", "")
        draw_label(ctx, txt, cx, cy, size, 1.0, -0.03, ink=INK, highlight=YELLOW)
    ctx.restore()


def draw_label(ctx, text, cx, cy, size, s, rot, ink=INK, highlight=YELLOW, reveal=1.0):
    """Marker text; 'reveal' wipes it in left-to-right as if being written."""
    if s <= 0.01 or reveal <= 0:
        return
    ctx.save()
    ctx.translate(cx, cy)
    ctx.rotate(rot)
    ctx.scale(s, s)
    ctx.select_font_face(LABEL_FONT)
    fs = size * W * 0.36
    ctx.set_font_size(fs)
    lines = text.split("\n")
    ext = [ctx.text_extents(l) for l in lines]
    while max(e[4] for e in ext) > W * 0.84 and fs > 30:
        fs *= 0.93
        ctx.set_font_size(fs)
        ext = [ctx.text_extents(l) for l in lines]
    lh = fs * 1.15
    total = lh * len(lines)
    maxw = max(e[4] for e in ext)
    ctx.rectangle(-maxw / 2 - fs, -total, (maxw + 2 * fs) * reveal, total * 2)
    ctx.clip()
    for i, (l, e) in enumerate(zip(lines, ext)):
        x = -e[4] / 2
        base = -total / 2 + lh * (i + 1) - fs * 0.25
        if highlight:
            ctx.set_source_rgba(*highlight, 0.85)
            ctx.move_to(x - fs * 0.15, base - fs * 0.3)
            ctx.line_to(x + e[4] + fs * 0.15, base - fs * 0.36)
            ctx.set_line_width(fs * 0.62)
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            ctx.stroke()
        ctx.move_to(x, base)
        ctx.text_path(l)
        ctx.set_source_rgb(*ink)
        ctx.fill()
    ctx.restore()


# ---------------------------------------------------------------- timing
def scene_times(scenes, words, total):
    """Start time of each scene: when the voice reaches the first word of its 'say'."""
    narration = " ".join(s["say"].strip() for s in scenes)
    low = narration.lower()
    starts_char, pos = [], 0
    for s in scenes:
        starts_char.append(pos)
        pos += len(s["say"].strip()) + 1
    word_char, cur = [], 0
    for w in words:
        token = re.sub(r"[^\w']", "", w["text"].lower())
        idx = low.find(token, cur) if token else -1
        if idx < 0:
            idx = cur
        word_char.append(idx)
        cur = idx + max(1, len(token))
    times = []
    for i, c in enumerate(starts_char):
        if i == 0:
            times.append(0.0)
            continue
        t = next((w["start"] for w, wc in zip(words, word_char) if wc >= c), None)
        if t is None:
            t = total * c / max(1, len(narration))
        times.append(max(t - 0.15, times[-1] + 0.45))
    times.append(total)
    return times


def narration_of(short):
    return " ".join(s["say"].strip() for s in short["scenes"])


# ----------------------------------------------------------------- render
def _actor_state(actor, beats, lt, dur):
    pose_name, face = actor.get("pose", "stand"), actor.get("face", "neutral")
    prev_pose = cur_pose = POSES.get(pose_name, POSES["stand"])
    change_t = -10.0
    for b in beats:
        bt = b.get("at", 0) * dur
        if lt >= bt:
            if "pose" in b:
                prev_pose, cur_pose, change_t = cur_pose, POSES.get(b["pose"], POSES["stand"]), bt
            face = b.get("face", face)
    k = (lt - change_t) / 0.42
    pose = pose_lerp(prev_pose, cur_pose, lerp(smooth(k), ease_out_back(k, 1.0), 0.35))
    x = actor.get("x", 0.5)
    if actor.get("to_x") is not None:
        x = lerp(x, actor["to_x"], smooth(lt / max(dur, 0.01)))
    return pose, face, x


def draw_scene(ctx, sc, idx, lt, dur, tm, frame, xoff, night):
    wob = Wobble(frame)
    ink = CHALK if night else INK
    paper = PAPERS.get(sc.get("bg", "cream"), PAPERS["cream"])
    ctx.save()
    ctx.translate(xoff, 0)
    cam = 1.0 + 0.035 * smooth(lt / max(dur, 0.1))
    ctx.translate(W / 2, H * 0.48)
    ctx.scale(cam, cam)
    ctx.translate(-W / 2, -H * 0.48)
    if sc.get("ground", True):
        ctx.move_to(-60, H * GROUND)
        ctx.curve_to(W * 0.3, H * GROUND + 6, W * 0.7, H * GROUND - 6, W + 60, H * GROUND)
        stroke(ctx, ink, 9)
        r = random.Random(idx)
        for _ in range(9):  # little grass / pebble doodles
            gx, gy = r.uniform(30, W - 30), H * GROUND + r.uniform(30, 160)
            ctx.move_to(gx, gy); ctx.line_to(gx + r.uniform(12, 26), gy)
            stroke(ctx, (*ink[:3],) if night else (0.55, 0.55, 0.6), 4)
    for j, p in enumerate(sc.get("props", [])):
        at = p["at"] * dur if "at" in p else 0.12 + 0.14 * j
        k = (lt - at) / 0.42
        if k <= 0:
            continue
        s = ease_out_back(k, 1.6)
        px, py = p.get("x", 0.5) * W, p.get("y", GROUND) * H
        floaty = p.get("float", "emoji" in p or p.get("shape") == "bubble")
        bob = math.sin(tm * 2.0 + j * 1.3) * 7 if floaty else 0
        if "emoji" in p and "shape" not in p:
            img = safe_emoji(p["emoji"], p.get("size", 0.18) * W)
            if img is None:
                continue
            yy = py - (img.get_height() / 2.15 if "y" not in p else 0) + bob
            rot = math.sin(tm * 1.8 + j) * 0.05 if p.get("wiggle", True) else 0
            draw_image(ctx, img, px, yy, s, rot)
            if p.get("cross"):
                ck = (lt - at - 0.5) / 0.3
                if ck > 0:
                    draw_shape(ctx, "cross", px, yy, p.get("size", 0.18) * 1.05, ease_out_back(ck), wob, ("x", idx, j), {}, ink)
        else:
            opts = dict(p)
            opts["_prog"] = clamp((lt - at) / max(0.3, dur * 0.6))
            opts["_t"] = tm
            draw_shape(ctx, p["shape"], px, py + bob, p.get("size", 0.3), s, wob, ("s", idx, j), opts, ink)
    for a_i, actor in enumerate(sc.get("actors", [])):
        beats = [b for b in sc.get("beats", []) if b.get("actor", 0) == a_i]
        pose, face, x = _actor_state(actor, beats, lt, dur)
        ent = (lt - actor.get("at", 0) * dur) / 0.35
        if ent <= 0:
            continue
        phase = idx * 1.7 + a_i * 2.3
        pose = animate_pose(pose, tm, phase)
        facing = actor.get("facing", 1 if x < 0.5 else -1)
        hold = actor.get("hold")
        hold_img = safe_emoji(hold, actor.get("hold_size", 0.13) * W) if hold else None
        rise = (1 - smooth(ent)) * 90
        draw_stickman(ctx, x * W, actor.get("y", GROUND) * H + rise, actor.get("scale", 1.0) * 1.45,
                      pose, face, facing, wob, ("a", idx, a_i), ink, paper, tm, phase, hold_img)
    ctx.restore()
    if sc.get("text"):
        tx = sc["text"]
        at = tx.get("at", 0) * dur + 0.1
        k = (lt - at) / 0.4
        if k > 0:
            plain = tx.get("style", "box") == "plain"
            draw_label(ctx, tx["value"].upper(), W / 2 + xoff, tx.get("y", 0.15) * H, tx.get("size", 0.3),
                       lerp(0.92, 1.0, smooth(k)), math.radians(tx.get("rot", -3)),
                       ink=(RED if plain and not night else (CHALK if night else INK)),
                       highlight=None if plain else YELLOW, reveal=smooth(k * 1.2))


def render(short, words, total, out_mp4, sfx_wav=None):
    scenes = short["scenes"]
    times = scene_times(scenes, words, total)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    n = int(math.ceil(total * FPS))
    events = []
    for i, sc in enumerate(scenes):
        t0, t1 = times[i], times[i + 1]
        if i:
            events.append((t0, "whoosh"))
        for j, p in enumerate(sc.get("props", [])):
            events.append((t0 + (p["at"] * (t1 - t0) if "at" in p else 0.12 + 0.14 * j), "pop"))
        if sc.get("text"):
            events.append((t0 + sc["text"].get("at", 0) * (t1 - t0) + 0.1, "scribble"))
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                           "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out_mp4)],
                          stdin=subprocess.PIPE)
    for f in range(n):
        tm = f / FPS
        i = max(k for k in range(len(scenes)) if times[k] <= tm + 1e-6)
        sc, t0, t1 = scenes[i], times[i], times[i + 1]
        lt = tm - t0
        night = sc.get("bg") == "night"
        paper = PAPERS.get(sc.get("bg", "cream"), PAPERS["cream"])
        if i > 0 and lt < TRANS:
            k = smooth(lt / TRANS)
            prev = scenes[i - 1]
            p_night = prev.get("bg") == "night"
            p_paper = PAPERS.get(prev.get("bg", "cream"), PAPERS["cream"])
            # the camera pans across the notebook: old page slides out, new one in
            ctx.save()
            ctx.rectangle(0, 0, W * (1 - k), H); ctx.clip()
            ctx.translate(-W * k, 0)
            draw_paper(ctx, p_paper, p_night, f)
            ctx.restore()
            ctx.save()
            ctx.rectangle(W * (1 - k), 0, W * k + 1, H); ctx.clip()
            ctx.translate(W * (1 - k), 0)
            draw_paper(ctx, paper, night, f)
            ctx.restore()
            draw_scene(ctx, prev, i - 1, times[i] - times[i - 1] + lt, times[i] - times[i - 1], tm, f, -W * k, p_night)
            draw_scene(ctx, sc, i, lt, t1 - t0, tm, f, W * (1 - k), night)
        else:
            draw_paper(ctx, paper, night, f)
            draw_scene(ctx, sc, i, lt, t1 - t0, tm, f, 0, night)
        ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("stickman render failed")
    if sfx_wav:
        write_sfx(events, total, sfx_wav)
    return times


# --------------------------------------------------------------- sound fx
def write_sfx(events, total, path, sr=48000):
    import numpy as np
    buf = np.zeros(int((total + 1) * sr), dtype=np.float32)
    rng = np.random.default_rng(7)
    for t, kind in events:
        i = int(t * sr)
        if kind == "pop":
            d = int(0.1 * sr); tt = np.arange(d) / sr
            f = 420 + 1300 * tt / 0.1
            sig = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-tt * 40) * 0.45
        elif kind == "scribble":
            d = int(0.38 * sr); tt = np.arange(d) / sr
            noise = rng.standard_normal(d).astype(np.float32)
            noise = noise - np.convolve(noise, np.ones(6) / 6, mode="same")  # high-pass: pencil hiss
            env = (0.55 + 0.45 * np.sin(2 * np.pi * 11 * tt)) * np.sin(np.pi * tt / 0.38)
            sig = noise * env * 0.22
        else:  # whoosh
            d = int(0.32 * sr); tt = np.arange(d) / sr
            noise = rng.standard_normal(d).astype(np.float32)
            noise = np.convolve(noise, np.ones(22) / 22, mode="same")
            sig = noise * np.sin(np.pi * tt / 0.32) ** 2 * 1.1
        j = min(len(buf), i + len(sig))
        if i < len(buf):
            buf[i:j] += sig[: j - i]
    buf = np.clip(buf, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((buf * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    import sys
    spec = json.load(open(sys.argv[1]))
    total = float(sys.argv[3]) if len(sys.argv) > 3 else 20
    toks = narration_of(spec).split()
    words = [{"text": t, "start": k * total / len(toks), "end": (k + 0.9) * total / len(toks)}
             for k, t in enumerate(toks)]
    render(spec, words, total, sys.argv[2], sfx_wav=sys.argv[2] + ".sfx.wav")
