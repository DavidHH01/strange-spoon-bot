#!/usr/bin/env python3
"""
Long-form pilot v2 (~40 s, 16:9): "What if the Moon disappeared?"

Space opening -> the Moon vanishes -> people in a street look up and react -> nights get darker
-> tides shrink at a beach -> back to a Moon-less Earth. Flat-vector sets with parallax and
lighting, expressive rigged characters (brows, mouths, head turns, walk cycles, overshoot),
synthesized sound effects and ambiences, crowd reactions, narration and instrumental music.

    python pilot.py --local OUT_DIR      # render with fake voice timing (to check frames)
    python pilot.py                      # real voices, music from Drive, upload to Drive > Pilots
"""
import argparse
import asyncio
import math
import os
import random
import subprocess
import wave
from pathlib import Path

import cairocffi as cairo
import numpy as np
from PIL import Image, ImageFilter

W, H, FPS, SR = 1920, 1080, 30, 48000
FONT = "Poppins"

# (narration, pause after it in seconds)
SCENES = [
    ("This is the Moon. It has circled our planet for four and a half billion years.", 0.5),
    ("Now imagine that tonight, without any warning, it simply... vanished.", 1.4),
    ("Down on Earth, people would look up, and see nothing at all.", 2.2),
    ("The first thing they'd notice? The night. Without moonlight, it gets about a hundred times darker.", 0.6),
    ("By morning, the oceans would notice too. The Moon drives most of our tides. Without it, they'd shrink to about a third.", 0.6),
    ("And that's only the beginning.", 1.6),
]
# crowd reactions during the pause after scene 3: (seconds after scene 3's voice ends, voice, text)
REACTIONS = [(0.05, "en-US-AnaNeural", "Huh?"), (0.55, "en-GB-RyanNeural", "Where did it go?"),
             (1.25, "en-US-JennyNeural", "No way!")]


# ------------------------------------------------------------------ helpers
def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ease(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease_io(t):
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def back_out(t, s=1.7):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def lerp(a, b, t):
    return a + (b - a) * t


def hexc(h, a=1.0):
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)


def mix(c1, c2, t):
    return tuple(lerp(a, b, t) for a, b in zip(c1, c2))


def surface():
    return cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)


def blur_surface(surf, radius):
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data()).copy()
    img = Image.fromarray(buf, "RGBA").filter(ImageFilter.GaussianBlur(radius))
    out = surface()
    np.ndarray((H, W, 4), np.uint8, out.get_data())[:] = np.asarray(img)
    out.mark_dirty()
    return out


def rrect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def glow(ctx, x, y, r, color, alpha):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *color[:3], alpha)
    g.add_color_stop_rgba(0.35, *color[:3], alpha * 0.45)
    g.add_color_stop_rgba(1, *color[:3], 0)
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.fill()


def vgrad(ctx, x, y, w, h, stops):
    g = cairo.LinearGradient(0, y, 0, y + h)
    for o, c in stops:
        g.add_color_stop_rgba(o, *c)
    ctx.set_source(g)
    ctx.rectangle(x, y, w, h)
    ctx.fill()


def text_center(c, txt, x, y, size, color, weight=cairo.FONT_WEIGHT_BOLD):
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, weight)
    c.set_font_size(size)
    tw = c.text_extents(txt)[4]
    c.set_source_rgba(*color)
    c.move_to(x - tw / 2, y)
    c.show_text(txt)


# ------------------------------------------------------------- animation
class Track:
    """Keyframed values. keys: [(time, {name: value})]; numbers ease in/out between keys,
    names listed in `spring` overshoot a little (secondary motion); strings switch at the key."""

    def __init__(self, keys, spring=()):
        self.keys = sorted(keys, key=lambda k: k[0])
        self.spring = set(spring)

    def at(self, t):
        ks = self.keys
        if t <= ks[0][0]:
            return dict(ks[0][1])
        for (t0, a), (t1, b) in zip(ks, ks[1:]):
            if t < t1:
                k = (t - t0) / max(1e-6, t1 - t0)
                out = {}
                for name in set(a) | set(b):
                    va, vb = a.get(name, b.get(name)), b.get(name, a.get(name))
                    if isinstance(va, str):
                        out[name] = vb if k > 0.15 else va
                    elif isinstance(va, tuple):
                        e = back_out(k, 1.4) if name in self.spring else ease_io(k)
                        out[name] = tuple(lerp(x, y, e) for x, y in zip(va, vb))
                    else:
                        e = back_out(k, 1.4) if name in self.spring else ease_io(k)
                        out[name] = lerp(va, vb, e)
                return out
        return dict(ks[-1][1])


BASE_POSE = dict(x=0.0, fa=(14.0, 6.0), ba=(-12.0, -6.0), head=0.0, look=(0.6, 0.0), brows=0.0,
                 mouth="smile", eyes=1.0, squash=0.0, walk=0.0, talk=0.0)


def pose(**kw):
    p = dict(BASE_POSE)
    p.update(kw)
    return p


# ------------------------------------------------------------- character
SKINS = ["f4e2cf", "e8c4a4", "c99a76", "8d5f45"]


def limb(c, x1, y1, a1, l1, a2, l2, w):
    r1, r2 = math.radians(a1), math.radians(a1 + a2)
    x2, y2 = x1 + math.sin(r1) * l1, y1 + math.cos(r1) * l1
    x3, y3 = x2 + math.sin(r2) * l2, y2 + math.cos(r2) * l2
    c.set_line_width(w)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.move_to(x1, y1); c.line_to(x2, y2); c.line_to(x3, y3); c.stroke()
    return x3, y3


def draw_person(c, x, y, s, p, t, look_cfg, lit=1.0, facing=1, seed=0):
    """look_cfg: dict(sweater, skin, hair, pants). p: pose dict (see BASE_POSE)."""
    rnd = random.Random(seed)
    sweater, skin, hair = hexc(look_cfg["sweater"]), hexc(look_cfg["skin"]), look_cfg.get("hair", "cap")
    pants = hexc(look_cfg.get("pants", "2b2d45"))
    dim = 1 - lit
    c.save(); c.translate(x, y); c.scale(s, s)
    # ground shadow
    c.save(); c.scale(1, 0.2); c.set_source_rgba(0, 0, 0, 0.28 * lit + 0.1)
    c.arc(0, 0, 50, 0, 2 * math.pi); c.fill(); c.restore()
    c.scale(facing, 1)
    ph = p["walk"]
    stride = math.sin(ph) if p["walk"] else 0
    bob = abs(math.sin(ph)) * 6 if p["walk"] else 0
    breathe = 2.2 * math.sin(t * 2.0 + seed)
    sq = p["squash"]
    c.save(); c.scale(1 + 0.08 * sq, 1 - 0.08 * sq)
    hip_y = -112 + bob
    ink = mix(hexc("1c1d2e"), hexc("0b0b14"), dim)
    c.set_source_rgba(*mix(pants, (0, 0, 0, 1), 0.35 * dim))
    # knees only bend backwards: the leg behind the body bends most (that reads as walking forward)
    for hx, a in ((-8, -28 * stride), (8, 28 * stride)):
        knee = -4 if a >= 0 else -(8 + 1.1 * abs(a))
        limb(c, hx, hip_y, a, 58, knee, 54, 14)
    sh_y = -206 + bob + breathe
    arm_swing = -22 * stride if p["walk"] else 0  # arms swing opposite to the legs
    c.set_source_rgba(*ink)
    limb(c, -13, sh_y + 16, p["ba"][0] - arm_swing, 50, p["ba"][1], 46, 12)
    g = cairo.LinearGradient(-40, 0, 40, 0)
    g.add_color_stop_rgba(0, *mix(sweater, (0, 0, 0, 1), 0.2 + 0.35 * dim))
    g.add_color_stop_rgba(0.65, *mix(sweater, (0, 0, 0, 1), 0.35 * dim))
    g.add_color_stop_rgba(1, *mix(sweater, (1, 1, 1, 1), 0.14 * lit))
    c.set_source(g); rrect(c, -35, sh_y, 70, hip_y - sh_y + 10, 26); c.fill()
    c.set_source_rgba(*mix(sweater, (0, 0, 0, 1), 0.28)); c.set_line_width(5)
    c.arc(0, sh_y + 4, 16, 0.1 * math.pi, 0.9 * math.pi); c.stroke()
    # head
    c.save(); c.translate(3, sh_y - 54); c.rotate(math.radians(p["head"]))
    sk = mix(skin, hexc("7d7a98"), 0.45 * dim)
    g = cairo.RadialGradient(-14, -18, 8, 0, 0, 56)
    g.add_color_stop_rgba(0, *mix(sk, (1, 1, 1, 1), 0.15)); g.add_color_stop_rgba(1, *sk)
    hc = mix(hexc(look_cfg.get("hair_color", "2a2238")), (0, 0, 0, 1), 0.3 * dim)
    if hair == "long":  # falls behind the head down to the jaw, both sides
        c.set_source_rgba(*hc); rrect(c, -58, -40, 116, 98, 40); c.fill()
    c.set_source(g); c.arc(0, 0, 50, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(*hc)

    def fringe(top=-26):
        # top of the head down to a gently scalloped fringe well above the eyes
        c.new_path(); c.arc(0, 0, 51, math.pi * 1.13, math.pi * 1.87)
        x0 = math.cos(math.pi * 1.87) * 51
        c.curve_to(x0 - 10, top + 8, 20, top + 10, 4, top + 4)
        c.curve_to(-10, top + 10, -34, top + 8, math.cos(math.pi * 1.13) * 51, math.sin(math.pi * 1.13) * 51)
        c.close_path(); c.fill()
    if hair in ("cap", "long"):
        fringe()
    elif hair == "bun":
        fringe(-28); c.arc(0, -56, 18, 0, 2 * math.pi); c.fill()
    elif hair == "spiky":
        c.new_path(); c.move_to(-46, -24)
        for i in range(7):
            a = math.pi * (1.12 + i * 0.11)
            c.line_to(math.cos(a) * 62, math.sin(a) * 62)
            a2 = math.pi * (1.175 + i * 0.11)
            c.line_to(math.cos(a2) * 47, math.sin(a2) * 47)
        c.line_to(46, -24); c.curve_to(20, -30, -20, -30, -46, -24); c.close_path(); c.fill()
    lx, ly = p["look"]
    blink = 0.12 if ((t + seed * 0.7) % 3.4) < 0.11 else 1.0
    er = 11 * p["eyes"]
    for ex in (-14, 18):
        c.save(); c.translate(ex + lx * 4, -2 + ly * 4); c.scale(1, blink)
        c.set_source_rgba(1, 1, 1, 1); c.arc(0, 0, er, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*hexc("1c1d2e")); c.arc(lx * er * 0.42, ly * er * 0.42, er * 0.52, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(1, 1, 1, 0.9); c.arc(lx * er * 0.42 - 2, ly * er * 0.42 - 3, er * 0.14, 0, 2 * math.pi); c.fill()
        c.restore()
    # brows: -1 frown, +1 raised
    b = p["brows"]
    c.set_source_rgba(*hexc("2a2238")); c.set_line_width(4.5); c.set_line_cap(cairo.LINE_CAP_ROUND)
    for ex, sgn in ((-14, -1), (18, 1)):
        yb = -2 + ly * 4 - er - 9 - 7 * b
        c.move_to(ex + lx * 4 - 9, yb + sgn * 3 * min(0, b) * -1 + (2 if b < 0 and sgn < 0 else 0))
        c.line_to(ex + lx * 4 + 9, yb - sgn * 3 * min(0, b) * -1)
        c.stroke()
    c.set_source_rgba(*hexc("e89a8f", 0.45))
    for ex in (-28, 31):
        c.arc(ex, 18, 7, 0, 2 * math.pi); c.fill()
    m = p["mouth"]
    mx, my = 3 + lx * 3, 23
    talk = p["talk"]
    if talk > 0.01:  # chatting: mouth opens and closes
        o = abs(math.sin(t * 13 + seed)) * talk
        c.set_source_rgba(*hexc("6b3b3b")); c.save(); c.translate(mx, my); c.scale(1, 0.25 + o)
        c.arc(0, 0, 8, 0, 2 * math.pi); c.restore(); c.fill()
    elif m == "o":
        c.set_source_rgba(*hexc("6b3b3b")); c.save(); c.translate(mx, my + 3); c.scale(0.8, 1.1)
        c.arc(0, 0, 9, 0, 2 * math.pi); c.restore(); c.fill()
    elif m == "open":
        c.set_source_rgba(*hexc("6b3b3b")); c.move_to(mx - 13, my - 2)
        c.curve_to(mx - 10, my + 18, mx + 10, my + 18, mx + 13, my - 2); c.close_path(); c.fill()
    elif m == "frown":
        c.set_source_rgba(*hexc("6b3b3b")); c.set_line_width(4)
        c.arc(mx, my + 12, 9, 1.2 * math.pi, 1.8 * math.pi); c.stroke()
    elif m == "flat":
        c.set_source_rgba(*hexc("6b3b3b")); c.set_line_width(4)
        c.move_to(mx - 8, my + 2); c.line_to(mx + 8, my + 2); c.stroke()
    else:
        c.set_source_rgba(*hexc("6b3b3b")); c.set_line_width(4)
        c.arc(mx, my - 4, 10, 0.15 * math.pi, 0.85 * math.pi); c.stroke()
    c.restore()  # head
    c.set_source_rgba(*ink)  # front arm drawn last, so raised hands show in front of the head
    hx, hy = limb(c, 15, sh_y + 16, p["fa"][0] + arm_swing, 50, p["fa"][1], 46, 12)
    c.set_source_rgba(*mix(skin, (0, 0, 0, 1), 0.4 * dim)); c.arc(hx, hy, 8, 0, 2 * math.pi); c.fill()
    c.restore()  # squash
    c.restore()


# ---------------------------------------------------------------- SPACE
def space_static():
    rnd = random.Random(21)
    s = surface(); c = cairo.Context(s)
    vgrad(c, 0, 0, W, H, [(0, hexc("050714")), (1, hexc("0b0f26"))])
    glow(c, -200, 380, 1100, hexc("ffcf8a"), 0.16)        # the Sun, off screen left
    glow(c, 1500, 900, 700, hexc("5b3fa3"), 0.12)         # faint nebula
    glow(c, 300, 950, 500, hexc("2f6fb0"), 0.08)
    for i in range(500):
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), rnd.choice([0.7, 0.9, 1.1, 1.5, 2.0])
        c.set_source_rgba(1, 1, rnd.uniform(0.85, 1), rnd.uniform(0.3, 0.9))
        c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    return s


CONTINENTS = []
_r = random.Random(4)
for _ in range(7):
    cx, cy = _r.uniform(0, 2 * math.pi), _r.uniform(-0.7, 0.7)
    pts = [(cx + math.cos(a) * _r.uniform(0.25, 0.55), cy + math.sin(a) * _r.uniform(0.18, 0.4))
           for a in np.linspace(0, 2 * math.pi, 9, endpoint=False)]
    CONTINENTS.append(pts)


def draw_earth(c, x, y, r, t):
    c.save()
    glow(c, x, y, r * 1.35, hexc("6fb7ff"), 0.35)       # atmosphere
    c.arc(x, y, r, 0, 2 * math.pi); c.clip()
    g = cairo.RadialGradient(x - r * 0.4, y - r * 0.3, r * 0.1, x, y, r)
    g.add_color_stop_rgba(0, *hexc("4fa3e0")); g.add_color_stop_rgba(1, *hexc("1d4f95"))
    c.set_source(g); c.paint()
    rot = t * 0.05
    c.set_source_rgba(*hexc("5fae6a"))
    for pts in CONTINENTS:  # longitude wraps around; project onto the disc
        proj = []
        for lon, lat in pts:
            L = (lon + rot) % (2 * math.pi) - math.pi
            if abs(L) > math.pi / 2:
                proj = []
                break
            proj.append((x + r * math.sin(L) * math.cos(lat), y + r * math.sin(lat)))
        if proj:
            c.move_to(*proj[0])
            for i in range(len(proj)):
                p1, p2 = proj[i], proj[(i + 1) % len(proj)]
                c.curve_to(p1[0], p1[1], (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, p2[0], p2[1])
            c.close_path(); c.fill()
    c.set_source_rgba(1, 1, 1, 0.5)  # clouds
    rr = random.Random(8)
    for i in range(14):
        L = (rr.uniform(0, 2 * math.pi) + t * 0.07) % (2 * math.pi) - math.pi
        if abs(L) < 1.4:
            lat = rr.uniform(-0.9, 0.9)
            cx, cy = x + r * math.sin(L) * math.cos(lat), y + r * math.sin(lat)
            c.save(); c.translate(cx, cy); c.scale(1.6 * math.cos(L) + 0.3, 0.45)
            c.arc(0, 0, rr.uniform(14, 30), 0, 2 * math.pi); c.restore(); c.fill()
    g = cairo.LinearGradient(x - r * 0.2, 0, x + r, 0)  # night side
    g.add_color_stop_rgba(0, 0, 0, 0.05, 0); g.add_color_stop_rgba(1, 0, 0, 0.05, 0.78)
    c.set_source(g); c.paint()
    c.restore()


def draw_moon(c, x, y, r, s=1.0, lit_dir=-1):
    if s <= 0.01:
        return
    c.save(); c.translate(x, y); c.scale(s, s)
    glow(c, 0, 0, r * 2.2, hexc("e8ecff"), 0.22)
    g = cairo.RadialGradient(lit_dir * r * 0.4, -r * 0.3, r * 0.1, 0, 0, r)
    g.add_color_stop_rgba(0, *hexc("fbfaf3")); g.add_color_stop_rgba(1, *hexc("a9abbd"))
    c.set_source(g); c.arc(0, 0, r, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(*hexc("9da0b4", 0.75))
    for cx, cy, cr in ((-0.3, -0.2, 0.2), (0.25, 0.3, 0.13), (0.35, -0.35, 0.1), (-0.1, 0.42, 0.09), (0.05, -0.05, 0.07)):
        c.arc(cx * r, cy * r, cr * r, 0, 2 * math.pi); c.fill()
    g = cairo.LinearGradient(-r, 0, r, 0)
    g.add_color_stop_rgba(0, 0, 0, 0.05, 0); g.add_color_stop_rgba(1, 0, 0, 0.05, 0.55)
    c.set_source(g); c.arc(0, 0, r, 0, 2 * math.pi); c.fill()
    c.restore()


def burst(c, x, y, k, color=(1, 0.97, 0.85)):
    """Vanishing flash: ring, sparks, light flash. k = 0..1."""
    if not 0 < k < 1:
        return
    glow(c, x, y, 260 * (1 - k) + 40, (1, 1, 1), 0.9 * (1 - k) ** 2)
    c.set_source_rgba(1, 1, 1, 0.85 * (1 - k)); c.set_line_width(7 * (1 - k) + 1)
    c.arc(x, y, 40 + 320 * ease(k), 0, 2 * math.pi); c.stroke()
    rnd = random.Random(11)
    for i in range(28):
        a = i / 28 * 2 * math.pi + rnd.uniform(-0.15, 0.15)
        d = 30 + 420 * ease(k) * rnd.uniform(0.5, 1.0)
        c.set_source_rgba(*color, 0.95 * (1 - k))
        c.arc(x + math.cos(a) * d, y + math.sin(a) * d, 6 * (1 - k) + 1.5, 0, 2 * math.pi); c.fill()


# --------------------------------------------------------------- STREET
def street_static():
    rnd = random.Random(31)
    far = surface(); c = cairo.Context(far)
    for i in range(22):  # far skyline
        x, w, h = i * 95 - 40 + rnd.uniform(-20, 20), rnd.uniform(70, 130), rnd.uniform(180, 380)
        c.set_source_rgba(*hexc("2b2752")); c.rectangle(x, 640 - h, w, h + 400); c.fill()
        for k in range(int(h / 40)):
            if rnd.random() < 0.35:
                c.set_source_rgba(*hexc("ffd27a", 0.8)); c.rectangle(x + rnd.uniform(8, w - 20), 640 - h + 20 + k * 38, 9, 12); c.fill()
    far = blur_surface(far, 2.5)
    mid = surface(); c = cairo.Context(mid)
    xs = 0
    cols = ["7a4e66", "5d6a8f", "a0644e", "4f7a72", "8a6a8f", "6b5a7e", "9a7a52"]
    while xs < W + 100:
        w, h = rnd.uniform(240, 340), rnd.uniform(420, 600)
        col = hexc(rnd.choice(cols))
        c.set_source_rgba(*col); c.rectangle(xs, 760 - h, w, h + 200); c.fill()
        c.set_source_rgba(*mix(col, (0, 0, 0, 1), 0.25)); c.rectangle(xs, 760 - h, w, 16); c.fill()
        c.rectangle(xs + w - 8, 760 - h, 8, h + 200); c.fill()
        for row in range(int((h - 150) / 110)):
            for colx in range(int((w - 40) / 80)):
                wx, wy = xs + 30 + colx * 80, 760 - h + 50 + row * 110
                on = rnd.random() < 0.55
                c.set_source_rgba(*(hexc("ffd98a") if on else hexc("1f1d3a")))
                rrect(c, wx, wy, 44, 60, 4); c.fill()
                c.set_source_rgba(*mix(col, (0, 0, 0, 1), 0.35)); c.rectangle(wx - 4, wy + 60, 52, 7); c.fill()
                if on:
                    glow(c, wx + 22, wy + 30, 70, hexc("ffc861"), 0.18)
        if rnd.random() < 0.7:  # door
            c.set_source_rgba(*mix(col, (0, 0, 0, 1), 0.5)); rrect(c, xs + w / 2 - 34, 640, 68, 120, 6); c.fill()
        xs += w
    fg = surface(); c = cairo.Context(fg)
    vgrad(c, -400, 756, W + 800, 34, [(0, hexc("8d8aa0")), (1, hexc("6f6c86"))])     # pavement
    vgrad(c, -400, 790, W + 800, 600, [(0, hexc("4b4866")), (1, hexc("2f2d45"))])  # road
    for x in range(-100, W + 200, 260):
        c.set_source_rgba(*hexc("d9d4c4", 0.75)); rrect(c, x, 930, 140, 14, 7); c.fill()
    for lx in (330, 1550):  # street lamps
        c.set_source_rgba(*hexc("262638")); c.rectangle(lx - 7, 430, 14, 340); c.fill()
        c.arc(lx, 430, 30, math.pi, 2 * math.pi); c.fill()
        c.set_source_rgba(*hexc("ffe6ad")); c.arc(lx, 432, 18, 0, math.pi); c.fill()
    return far, mid, fg


def draw_street_sky(c, t, dark):
    vgrad(c, -600, -600, W + 1200, 2400, [(0, mix(hexc("1a1f48"), hexc("04050d"), dark)),
                                          (1, mix(hexc("5a3f7a"), hexc("120d24"), dark))])
    rnd = random.Random(3)
    for i in range(220):
        x, y = rnd.uniform(-200, W + 200), rnd.uniform(-200, 560)
        tw = 0.55 + 0.45 * math.sin(t * rnd.uniform(1, 3) + i)
        c.set_source_rgba(1, 0.97, 0.9, (0.25 + 0.6 * dark) * tw)
        c.arc(x, y, rnd.uniform(0.8, 2.0) * (1 + 0.5 * dark), 0, 2 * math.pi); c.fill()


# ---------------------------------------------------------------- BEACH
def beach_static():
    rnd = random.Random(9)
    bg = surface(); c = cairo.Context(bg)
    c.set_source_rgba(*hexc("e7a98a"))
    c.move_to(-20, 600); c.curve_to(400, 540, 800, 580, 1100, 590)
    c.curve_to(1400, 600, 1700, 560, 1960, 590); c.line_to(1960, 640); c.line_to(-20, 640); c.close_path(); c.fill()
    bg = blur_surface(bg, 3)
    fg = surface(); c = cairo.Context(fg)
    # beach umbrella and towel
    c.set_source_rgba(*hexc("8a6a55")); c.rectangle(1306, 760, 8, 290); c.fill()
    c.move_to(1150, 790); c.curve_to(1200, 690, 1420, 690, 1470, 790); c.close_path()
    c.set_source_rgba(*hexc("e85a5a")); c.fill_preserve(); c.clip()
    for i in range(0, 6, 2):
        c.set_source_rgba(*hexc("fff3e0")); c.rectangle(1150 + i * 54, 680, 54, 120); c.fill()
    c.reset_clip()
    c.save(); c.translate(1250, 1040); c.scale(1, 0.35)
    c.set_source_rgba(*hexc("4fa3d9")); rrect(c, -110, -60, 220, 120, 14); c.fill()
    c.set_source_rgba(*hexc("ffffff", 0.8)); c.rectangle(-110, -16, 220, 14); c.rectangle(-110, 16, 220, 14); c.fill()
    c.restore()
    # sandcastle
    c.set_source_rgba(*hexc("e3bb84"))
    c.rectangle(1560, 990, 120, 50); c.fill()
    for bx in (1560, 1600, 1640):
        c.rectangle(bx, 978, 24, 14); c.fill()
    c.rectangle(1600, 950, 40, 40); c.fill()
    c.set_source_rgba(*hexc("d9534f")); c.move_to(1620, 950); c.line_to(1620, 915); c.stroke()
    c.move_to(1620, 915); c.line_to(1645, 924); c.line_to(1620, 932); c.close_path(); c.fill()
    for i in range(40):
        x, y = rnd.uniform(0, W), rnd.uniform(1000, 1075)
        c.set_source_rgba(*hexc(rnd.choice(["d9b48c", "c99d74", "e8caa0"]), 0.9))
        c.save(); c.translate(x, y); c.scale(1, 0.6); c.arc(0, 0, rnd.uniform(4, 10), 0, 2 * math.pi); c.restore(); c.fill()
    return bg, fg


def draw_beach(c, t, tide, bg, fg):
    vgrad(c, -400, -300, W + 800, 940, [(0, hexc("7fb2d9")), (0.55, hexc("f2c9a6")), (1, hexc("ffd9a0"))])
    sun_y = 500 - 40 * ease(t / 8)
    glow(c, 1500, sun_y, 620, hexc("ffd9a0"), 0.7)
    glow(c, 1500, sun_y, 200, hexc("fff3d6"), 0.8)
    c.set_source_rgba(*hexc("fff8e6")); c.arc(1500, sun_y, 62, 0, 2 * math.pi); c.fill()
    c.set_source_surface(bg); c.paint()
    c.set_source_rgba(*hexc("5a4a5e")); c.set_line_width(4); c.set_line_cap(cairo.LINE_CAP_ROUND)
    for i, (x0, y0) in enumerate(((300, 260), (420, 220), (1100, 300))):
        x, y = x0 + t * (40 + 8 * i), y0 + 10 * math.sin(t + i)
        f = 14 * math.sin(t * 7 + i)
        c.move_to(x - 26, y - f); c.curve_to(x - 14, y - 12, x - 4, y - 6, x, y)
        c.curve_to(x + 4, y - 6, x + 14, y - 12, x + 26, y - f); c.stroke()
    vgrad(c, -400, 640, W + 800, 700, [(0, hexc("f0cf9e")), (1, hexc("dcae7c"))])
    edge = lerp(712, 975, tide)
    sea = cairo.LinearGradient(0, 600, 0, edge)
    sea.add_color_stop_rgba(0, *hexc("2f6f9e")); sea.add_color_stop_rgba(1, *hexc("5fb3d6"))
    c.set_source(sea)
    c.move_to(-400, 600); c.line_to(W + 400, 600); c.line_to(W + 400, edge)
    for x in range(W + 400, -440, -40):
        c.line_to(x, edge + 8 * math.sin(x / 70 + t * 2))
    c.close_path(); c.fill()
    c.set_source_rgba(1, 1, 1, 0.7); c.set_line_width(5)
    c.move_to(-400, edge)
    for x in range(-400, W + 440, 40):
        c.line_to(x, edge + 8 * math.sin(x / 70 + t * 2))
    c.stroke()
    c.set_source_rgba(*hexc("b98d62", 0.35)); c.rectangle(-400, edge + 10, W + 800, 18); c.fill()
    if tide < 0.995:
        k = clamp((1 - tide) / 0.3)
        c.set_source_rgba(1, 1, 1, 0.85 * k); c.set_line_width(5); c.set_dash([22, 16])
        c.move_to(-400, 985); c.line_to(W + 400, 985); c.stroke(); c.set_dash([])
        text_center(c, "TODAY'S HIGH TIDE", 420, 1035, 30, (1, 1, 1, 0.95 * k))
    c.set_source_surface(fg); c.paint()


# ----------------------------------------------------------------- overlays
def pill(c, x, y, title, value, k):
    if k <= 0:
        return
    s = back_out(k)
    c.save(); c.translate(x, y); c.scale(s, s)
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(26); tw = c.text_extents(title)[4]
    c.set_font_size(64); vw = c.text_extents(value)[4]
    w = max(tw, vw) + 70
    c.set_source_rgba(0, 0, 0, 0.25); rrect(c, -w / 2 + 4, 8, w, 150, 22); c.fill()
    c.set_source_rgba(*hexc("1d2350", 0.95)); rrect(c, -w / 2, 0, w, 150, 22); c.fill()
    c.set_source_rgba(*hexc("ffd166")); c.set_line_width(3); rrect(c, -w / 2, 0, w, 150, 22); c.stroke()
    text_center(c, title, 0, 46, 26, hexc("ffd166"))
    text_center(c, value, 0, 122, 64, (1, 1, 1, 1))
    c.restore()


def tag(c, x, y, txt, k):
    """Small label like '4.5 BILLION YEARS'."""
    if k <= 0:
        return
    c.save(); c.translate(x, y); c.scale(back_out(k), back_out(k))
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); c.set_font_size(32)
    tw = c.text_extents(txt)[4]
    c.set_source_rgba(*hexc("ffffff", 0.94)); rrect(c, -tw / 2 - 24, -32, tw + 48, 60, 30); c.fill()
    text_center(c, txt, 0, 10, 32, hexc("1d2350"))
    c.restore()


def vignette(c, strength):
    g = cairo.RadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, H * 1.05)
    g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0, strength)
    c.set_source(g); c.paint()


def camera(c, zoom, cx, cy, p=1.0):
    z = 1 + (zoom - 1) * p
    x = W / 2 + (cx - W / 2) * p
    y = H / 2 + (cy - H / 2) * p
    c.translate(W / 2, H / 2); c.scale(z, z); c.translate(-x, -y)


# ------------------------------------------------------------------- timeline
class Timeline:
    def __init__(self, starts, ends, total):
        self.s, self.e, self.total = starts, ends, total
        self.vanish = ends[1] - 0.2                         # on "vanished"
        self.street = starts[2] - 0.25
        self.look = starts[2] + 0.55 * (ends[2] - starts[2])  # "look up"
        self.dark = starts[3] + 0.4 * (ends[3] - starts[3])
        self.beach = starts[4] - 0.25
        self.tide = starts[4] + 0.55 * (ends[4] - starts[4])
        self.outro = starts[5] - 0.3


def build_people(tl):
    """Four characters in the street, keyed to the story beats (times are absolute)."""
    L, D = tl.look, tl.dark
    S = tl.street
    looks = [dict(sweater="e3a33b", skin=SKINS[0], hair="cap"),
             dict(sweater="4f9fd6", skin=SKINS[2], hair="bun", hair_color="3b2a20"),
             dict(sweater="d9566b", skin=SKINS[1], hair="spiky", hair_color="5a3a22", pants="3a3550"),
             dict(sweater="7cc47a", skin=SKINS[3], hair="long", hair_color="1d1720")]
    up = dict(head=-22.0, look=(0.15, -1.0))
    tracks = [
        # A walks in from the left with a smile, stops, looks up, points
        Track([(S, pose(x=-200, walk=1, look=(1, 0))),
               (L - 0.3, pose(x=520, walk=1, look=(1, 0))),
               (L, pose(x=560, look=(1, 0))),
               (L + 0.35, pose(x=560, **up, brows=0.6, mouth="o")),
               (L + 0.9, pose(x=560, **up, brows=1, mouth="o", eyes=1.35, fa=(128.0, 30.0), squash=-0.6)),
               (D, pose(x=560, **up, brows=0.8, mouth="frown", fa=(128.0, 30.0))),
               (D + 0.8, pose(x=560, head=4, look=(1, 0.1), brows=-0.4, mouth="frown", fa=(40.0, 110.0), ba=(-40.0, -110.0)))],
              spring=("fa", "ba", "head", "squash")),
        # B and C chat, then look up one after the other
        Track([(S, pose(x=880, talk=1, fa=(30.0, 70.0), look=(1, 0))),
               (L - 0.1, pose(x=880, talk=0.6, fa=(40.0, 80.0), look=(1, 0))),
               (L + 0.25, pose(x=880, **up, brows=0.7, mouth="o", fa=(10.0, 4.0))),
               (L + 1.1, pose(x=880, **up, brows=1, mouth="open", eyes=1.3, fa=(135.0, 25.0), ba=(-135.0, -25.0), squash=-0.5)),
               (D, pose(x=880, head=-6, look=(-1, 0), brows=0.5, mouth="flat", fa=(120.0, 60.0), ba=(-120.0, -60.0))),
               (D + 0.8, pose(x=880, head=-6, look=(-1, 0), brows=-0.6, mouth="frown", fa=(60.0, 140.0), ba=(-60.0, -140.0)))],
              spring=("fa", "ba", "head", "squash")),
        Track([(S, pose(x=1080, talk=0.0, look=(-1, 0), mouth="smile")),
               (L, pose(x=1080, talk=0.8, look=(-1, 0))),
               (L + 0.5, pose(x=1080, **up, brows=0.5, mouth="o")),
               (L + 1.0, pose(x=1080, **up, brows=1, mouth="o", eyes=1.4, fa=(150.0, 120.0), ba=(-150.0, -120.0))),
               (D + 0.4, pose(x=1080, head=-12, look=(-1, -0.4), brows=0.8, mouth="o", fa=(150.0, 120.0), ba=(-150.0, -120.0)))],
              spring=("fa", "ba", "head")),
        # a kid points up first
        Track([(S, pose(x=1340, look=(-1, 0), mouth="smile")),
               (L - 0.2, pose(x=1340, look=(-0.3, -1), head=-15)),
               (L + 0.1, pose(x=1340, head=-20, look=(-0.3, -1), brows=0.8, mouth="open", fa=(130.0, 25.0), squash=-0.5)),
               (D + 0.5, pose(x=1340, head=-20, look=(-0.3, -1), brows=0.8, mouth="o", fa=(130.0, 25.0)))],
              spring=("fa", "head", "squash")),
    ]
    scales = [1.45, 1.45, 1.45, 1.05]
    facings = [1, 1, -1, -1]
    return looks, tracks, scales, facings


def render(tl, out_mp4):
    space_bg = space_static()
    sfar, smid, sfg = street_static()
    bbg, bfg = beach_static()
    looks, tracks, scales, facings = build_people(tl)
    kid = Track([(tl.beach, pose(x=560, look=(1, 0))),
                 (tl.tide, pose(x=560, look=(1, 0.2), brows=0.4)),
                 (tl.tide + 0.4, pose(x=600, walk=1, look=(1, 0.3), brows=0.8, mouth="o")),
                 (tl.tide + 2.4, pose(x=860, walk=1, look=(1, 0.3), brows=0.8, mouth="o")),
                 (tl.tide + 2.7, pose(x=880, look=(1, 0.3), brows=1, mouth="open", eyes=1.3, fa=(60.0, 140.0), ba=(-60.0, -140.0)))],
                spring=("fa", "ba"))
    surf = surface(); c = cairo.Context(surf)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
                           "-crf", "18", "-pix_fmt", "yuv420p", str(out_mp4)], stdin=subprocess.PIPE)
    n = int(math.ceil(tl.total * FPS))
    for f in range(n):
        t = f / FPS
        c.set_operator(cairo.OPERATOR_SOURCE); c.set_source_rgb(0, 0, 0); c.paint()
        c.set_operator(cairo.OPERATOR_OVER)

        def space(t, outro=False):
            # orbit: the Moon swings around Earth; the camera drifts in
            if outro:
                k = ease_io((t - tl.outro) / (tl.total - tl.outro))
                zoom, cx, cy = lerp(1.25, 1.0, k), lerp(820, W / 2, k), H / 2
            else:
                k = ease_io(t / max(0.1, tl.vanish))
                zoom, cx, cy = lerp(1.08, 1.45, k), lerp(980, 1180, k), lerp(H / 2, 520, k)
                if t > tl.vanish:
                    zoom += 0.02 * math.exp(-4 * (t - tl.vanish)) * math.sin(60 * t)
            c.save(); camera(c, zoom, cx, cy, 0.25); c.set_source_surface(space_bg); c.paint(); c.restore()
            c.save(); camera(c, zoom, cx, cy, 1.0)
            ex, ey, er = 860, 560, 300
            ang = -0.6 + t * 0.12
            mx, my = ex + 600 * math.cos(ang), ey + 160 * math.sin(ang)
            ms = 1.0
            if not outro and t > tl.vanish - 0.6:  # shimmer, then gone
                ms = 1 - back_out(clamp((t - tl.vanish) / 0.35), 2.2) if t > tl.vanish else 1 + 0.06 * math.sin((t - tl.vanish) * 60)
            if outro:
                ms = 0
            behind = math.sin(ang) < 0
            orbit_a = 0.12 * (1 - clamp((t - tl.vanish) / 1.5)) if not outro else 0

            def orbit(a0, a1):
                if orbit_a <= 0:
                    return
                c.set_source_rgba(1, 1, 1, orbit_a); c.set_line_width(2); c.set_dash([6, 14])
                c.save(); c.translate(ex, ey); c.scale(600, 160); c.new_path(); c.arc(0, 0, 1, a0, a1); c.restore(); c.stroke()
                c.set_dash([])
            orbit(math.pi, 2 * math.pi)           # far half: behind the planet
            if behind:
                draw_moon(c, mx, my, 82 * (0.9 + 0.1 * math.sin(ang)), clamp(ms))
            draw_earth(c, ex, ey, er, t)
            orbit(0, math.pi)                     # near half: in front of it
            if not behind:
                draw_moon(c, mx, my, 82 * (0.9 + 0.1 * math.sin(ang)), clamp(ms))
            if not outro:
                burst(c, mx, my, clamp((t - tl.vanish) / 1.1) if t > tl.vanish else 0)
            c.restore()
            if not outro:
                tag(c, W / 2, 110, "4.5 BILLION YEARS IN ORBIT", clamp((t - tl.s[0] - 2.2) / 0.4) * clamp((tl.e[0] + 0.4 - t) / 0.3))
            else:
                k = clamp((t - tl.outro - 0.6) / 0.6)
                text_center(c, "...and that's only the beginning.", W / 2, 950, 58, (1, 1, 1, k), cairo.FONT_WEIGHT_BOLD)

        def street(t):
            dark = ease((t - tl.dark) / 2.0) if t > tl.dark else 0
            k = ease_io((t - tl.street) / 2.0)
            zoom, cx, cy = lerp(1.32, 1.18, k), lerp(820, 960, k), lerp(600, 540, k)
            if t > tl.look:  # tilt up toward the sky when everybody looks up
                k2 = ease_io((t - tl.look) / 1.6)
                cy = lerp(cy, 380, k2); zoom = lerp(zoom, 1.22, k2)
            if t > tl.dark:
                k3 = ease_io((t - tl.dark) / 2.5)
                cy = lerp(380, 540, k3); zoom = lerp(1.22, 1.12, k3)
            for layer, p in (("sky", 0.15), ("far", 0.4), ("mid", 0.7), ("fg", 1.0)):
                c.save(); camera(c, zoom, cx, cy, p)
                if layer == "sky":
                    draw_street_sky(c, t, dark)
                elif layer == "far":
                    c.set_source_surface(sfar); c.paint_with_alpha(1 - 0.45 * dark)
                elif layer == "mid":
                    c.set_source_surface(smid); c.paint()
                    c.set_source_rgba(0.02, 0.02, 0.08, 0.35 * dark); c.rectangle(-300, -300, W + 600, 1100); c.fill()
                else:
                    c.set_source_surface(sfg); c.paint()
                    for lx in (330, 1550):
                        glow(c, lx, 440, 300, hexc("ffd58a"), 0.35 + 0.25 * dark)
                        c.save(); c.translate(lx, 780); c.scale(1, 0.22)
                        glow(c, 0, 0, 260, hexc("ffcf7a"), 0.25 + 0.2 * dark); c.restore()
                    for i, (tr, lk, sc, fc) in enumerate(zip(tracks, looks, scales, facings)):
                        p = tr.at(t)
                        if p.get("walk"):
                            p["walk"] = p["x"] / 38.0  # leg phase follows distance walked
                        draw_person(c, p["x"], 772, sc, p, t, lk, lit=1 - 0.4 * dark, facing=fc, seed=i)
                c.restore()
            c.set_source_rgba(0.02, 0.03, 0.1, 0.4 * dark); c.paint()
            pill(c, W / 2, 90, "WITHOUT MOONLIGHT, NIGHTS GET", "~100x darker",
                 clamp((t - tl.dark - 1.0) / 0.5) * clamp((tl.beach - t) / 0.3))

        def beach(t):
            lt = t - tl.beach
            tide_k = ease_io((t - tl.tide) / 2.6) if t > tl.tide else 0
            tide = lerp(1.0, 0.32, tide_k)
            zoom = lerp(1.18, 1.06, ease_io(lt / 3.5))
            c.save(); camera(c, zoom, W / 2 + 60, H / 2 + 30, 1.0)
            draw_beach(c, lt, tide, bbg, bfg)
            p = kid.at(t)
            if p.get("walk"):
                p["walk"] = p["x"] / 38.0
            draw_person(c, p["x"], 1010, 1.3, p, t, dict(sweater="ff8a5c", skin=SKINS[1], hair="spiky", hair_color="5a3a22"), seed=7)
            c.restore()
            if t > tl.tide - 0.8:
                pct = round(100 - 68 * tide_k)
                pill(c, W / 2, 90, "HIGH TIDE WITHOUT THE MOON", f"{pct}%", clamp((t - tl.tide + 0.8) / 0.5))

        # which set, with quick zoom-dissolves between them
        cuts = [(tl.street, space, street), (tl.beach, street, beach), (tl.outro, beach, lambda tt: space(tt, True))]
        drawn = False
        for at, a, b in cuts:
            if at - 0.2 <= t < at + 0.2:  # transition window
                k = ease_io((t - at + 0.2) / 0.4)
                c.push_group(); a(t); c.pop_group_to_source(); c.paint()
                c.push_group(); c.translate(W / 2, H / 2); c.scale(1.12 - 0.12 * k, 1.12 - 0.12 * k); c.translate(-W / 2, -H / 2)
                b(t); c.pop_group_to_source(); c.paint_with_alpha(k)
                drawn = True
                break
        if not drawn:
            if t < tl.street:
                space(t)
            elif t < tl.beach:
                street(t)
            elif t < tl.outro:
                beach(t)
            else:
                space(t, True)
        vignette(c, 0.42)
        if t < 0.8:
            c.set_source_rgba(0, 0, 0, 1 - t / 0.8); c.paint()
        if t > tl.total - 1.2:
            c.set_source_rgba(0, 0, 0, clamp((t - (tl.total - 1.2)) / 1.2)); c.paint()
        surf.flush()
        ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close(); ff.wait()


# --------------------------------------------------------------------- sound
def sfx_track(tl):
    n = int(tl.total * SR) + SR
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(1)

    def add(sig, at, gain=1.0):
        i = int(at * SR)
        j = min(n, i + len(sig))
        if i < n:
            out[i:j] += gain * sig[: j - i]

    def env(length, a, d):
        e = np.ones(length, np.float32)
        ai, di = int(a * SR), int(d * SR)
        e[:ai] = np.linspace(0, 1, ai)
        e[-di:] *= np.linspace(1, 0, di)
        return e

    def lowpass(x, k):
        y = np.empty_like(x); acc = 0.0
        for i in range(len(x)):  # tiny one-pole filter; fine for short sounds
            acc += k * (x[i] - acc); y[i] = acc
        return y

    def whoosh(d=0.6):
        m = int(d * SR)
        noise = rng.standard_normal(m).astype(np.float32)
        k = np.linspace(0.02, 0.25, m) * np.hanning(m) + 0.01
        y = np.empty(m, np.float32); acc = 0.0
        for i in range(m):
            acc += k[i] * (noise[i] - acc); y[i] = acc
        return y * np.hanning(m) * 1.6

    def boom(d=1.8):
        m = int(d * SR); tt = np.arange(m) / SR
        f = 70 * np.exp(-tt * 1.2) + 32
        y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 2.2)
        return (y + 0.25 * lowpass(rng.standard_normal(m).astype(np.float32), 0.02) * np.exp(-tt * 3)).astype(np.float32)

    def sparkle(d=1.2):
        m = int(d * SR); tt = np.arange(m) / SR; y = np.zeros(m, np.float32)
        for i, f in enumerate([1760, 2349, 2637, 3136, 3520, 4186]):
            st = int(i * 0.06 * SR)
            seg = np.sin(2 * np.pi * f * tt[: m - st]) * np.exp(-tt[: m - st] * 5)
            y[st:] += 0.15 * seg
        return y

    def pop():
        m = int(0.12 * SR); tt = np.arange(m) / SR
        return (np.sin(2 * np.pi * (600 - 3000 * tt) * tt) * np.exp(-tt * 40)).astype(np.float32)

    def tick():
        m = int(0.03 * SR); tt = np.arange(m) / SR
        return (np.sin(2 * np.pi * 2200 * tt) * np.exp(-tt * 200)).astype(np.float32)

    # ambiences
    def drone(a, b):
        m = int((b - a) * SR); tt = np.arange(m) / SR
        y = 0.35 * np.sin(2 * np.pi * 55 * tt) + 0.25 * np.sin(2 * np.pi * 82.4 * tt + np.sin(tt * 0.5))
        y *= 0.6 + 0.4 * np.sin(tt * 0.7)
        return (y * env(m, 1.0, 0.6)).astype(np.float32)

    def crickets(a, b):
        m = int((b - a) * SR); tt = np.arange(m) / SR
        chirp = (np.sin(2 * np.pi * 4300 * tt) * (np.sin(2 * np.pi * 30 * tt) > 0.3)
                 * (np.sin(2 * np.pi * 1.4 * tt) > 0.6))
        return (0.12 * chirp * env(m, 0.5, 0.5)).astype(np.float32)

    def waves(a, b):
        m = int((b - a) * SR); tt = np.arange(m) / SR
        nz = rng.standard_normal(m).astype(np.float32)
        k = 0.03
        y = np.empty(m, np.float32); acc = 0.0
        for i in range(m):
            acc += k * (nz[i] - acc); y[i] = acc
        swell = 0.35 + 0.65 * (0.5 + 0.5 * np.sin(2 * np.pi * tt / 5.5)) ** 2
        return (y * 3.0 * swell * env(m, 0.8, 0.8)).astype(np.float32)

    add(drone(0, tl.street + 0.3), 0, 0.5)
    add(crickets(0, tl.beach - tl.street + 0.3), tl.street, 0.6)
    add(waves(0, tl.outro - tl.beach + 0.3), tl.beach, 0.8)
    add(drone(0, tl.total - tl.outro), tl.outro, 0.45)
    add(sparkle(), tl.vanish - 0.55, 0.7)
    add(boom(), tl.vanish, 0.9)
    add(sparkle(1.6), tl.vanish + 0.05, 0.6)
    for at in (tl.street, tl.beach, tl.outro):
        add(whoosh(), at - 0.35, 0.55)
    add(pop(), tl.s[0] + 2.2, 0.3)                       # orbit tag
    add(pop(), tl.dark + 1.0, 0.35); add(pop(), tl.tide - 0.8, 0.35)
    for i in range(36):                                  # tide counter ticks
        add(tick(), tl.tide + i * (2.6 / 36), 0.25)
    return out


def write_wav(path, x):
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


# --------------------------------------------------------------------- main
async def tts(text, voice, path, rate="+0%"):
    import edge_tts
    words = []
    com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    with open(path, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append(ch["offset"] / 1e7)
    return words


def duration(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                 "default=nw=1:nk=1", str(path)], capture_output=True, text=True).stdout)


def outlined_text(c, txt, x, y, size, fill, stroke=(0.05, 0.05, 0.12, 1), sw=14, rot=0.0):
    """Big thumbnail text: dark outline + drop shadow + fill, left-aligned at (x, y)."""
    c.save(); c.translate(x, y); c.rotate(rot)
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(size)
    c.new_path(); c.move_to(8, 10); c.text_path(txt)
    c.set_source_rgba(0, 0, 0, 0.45); c.fill()
    c.new_path(); c.move_to(0, 0); c.text_path(txt)
    c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_line_width(sw); c.set_source_rgba(*stroke); c.stroke_preserve()
    c.set_source_rgba(*fill); c.fill()
    c.restore()


def make_thumbnail(path):
    """1280x720 hook thumbnail: a shocked face, the empty spot where the Moon was, 2-3 huge words."""
    surf = surface(); c = cairo.Context(surf)
    c.set_source_surface(space_static()); c.paint()
    glow(c, 1260, 330, 520, hexc("6f8cff"), 0.25)
    draw_earth(c, 430, 900, 430, 3.0)
    # where the Moon should be: a dashed ghost outline with a big question mark
    mx, my, mr = 1255, 300, 130
    c.set_source_rgba(1, 1, 1, 0.9); c.set_line_width(9); c.set_dash([26, 18])
    c.arc(mx, my, mr, 0, 2 * math.pi); c.stroke(); c.set_dash([])
    glow(c, mx, my, mr * 1.6, (1, 1, 1), 0.18)
    text_center(c, "?", mx, my + 62, 190, (1, 1, 1, 0.95))
    # red arrow pointing at the empty spot
    c.set_source_rgba(*hexc("ff3b3b")); c.set_line_width(22); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(880, 560); c.curve_to(960, 420, 1040, 380, 1100, 360); c.stroke()
    c.move_to(1135, 345); c.line_to(1060, 330); c.line_to(1090, 410); c.close_path(); c.fill()
    # a big shocked character in the bottom right, looking up at it
    p = pose(head=-12, look=(0.6, -1), brows=1, mouth="o", eyes=1.6,
             fa=(70.0, 125.0), ba=(-70.0, -125.0), squash=-0.3)
    draw_person(c, 1620, 1330, 2.7, p, 0.5, dict(sweater="e3a33b", skin=SKINS[0], hair="cap"), facing=-1, seed=1)
    outlined_text(c, "THE MOON", 70, 190, 150, (1, 1, 1, 1))
    outlined_text(c, "VANISHED?!", 70, 360, 170, hexc("ffd23f"))
    vignette(c, 0.35)
    surf.flush()
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    img = Image.fromarray(buf[:, :, [2, 1, 0]].copy(), "RGB").resize((1280, 720), Image.LANCZOS)
    img.save(path, quality=92)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", help="output folder for a silent test render")
    a = ap.parse_args()
    work = Path(a.local) if a.local else Path("/tmp/pilot")
    work.mkdir(parents=True, exist_ok=True)
    starts, ends, t = [], [], 0.8
    clips = []
    for i, (txt, pause) in enumerate(SCENES):
        if a.local:
            d = len(txt.split()) * 0.34
        else:
            p = work / f"v{i}.mp3"
            asyncio.run(tts(txt, os.environ.get("VOICE") or "en-US-BrianMultilingualNeural", p,
                            os.environ.get("VOICE_RATE") or "+8%"))
            d = duration(p) - 0.15
            clips.append((p, t))
        starts.append(t); ends.append(t + d)
        t += d + pause
    total = t + 0.8
    tl = Timeline(starts, ends, total)
    render(tl, work / "video.mp4")
    sfx = sfx_track(tl)
    if a.local:
        write_wav(work / "sfx.wav", sfx * 0.5)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(work / "video.mp4"), "-i", str(work / "sfx.wav"),
                        "-c:v", "copy", "-c:a", "aac", "-shortest", str(work / "pilot_local.mp4")], check=True)
        make_thumbnail(work / "thumbnail.jpg")
        print("wrote", work / "pilot_local.mp4", f"{total:.1f}s")
        return
    # crowd reactions in the pause after scene 3
    for k, (dt, voice, txt) in enumerate(REACTIONS):
        p = work / f"r{k}.mp3"
        asyncio.run(tts(txt, voice, p, "+10%"))
        clips.append((p, ends[2] + 0.15 + dt))
    # one voice track: narration + reactions placed on the timeline
    inputs, parts = [], []
    for k, (p, at) in enumerate(clips):
        inputs += ["-i", str(p)]
        ms = int(at * 1000)
        gain = 0.8 if k >= len(SCENES) else 1.0
        parts.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=mono,volume={gain},adelay={ms}|{ms}[c{k}]")
    mixin = "".join(f"[c{k}]" for k in range(len(clips)))
    fc = ";".join(parts) + f";{mixin}amix=inputs={len(clips)}:normalize=0:duration=longest[v]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[v]",
                    "-t", f"{total:.2f}", str(work / "voice.wav")], check=True)
    write_wav(work / "sfx.wav", sfx * 0.3)
    import bot
    drive, _ = bot.google_services()
    root = os.environ["DRIVE_FOLDER_ID"]
    inst = bot.drive_child_folder(drive, bot.drive_child_folder(drive, root, "Music"), "Instrumental")
    tracks = [f for f in bot.drive_list(drive, inst) if f["name"].lower().endswith(".mp3")]
    pick = next((f for f in tracks if "Ghost Of Andromeda" in f["name"]), random.Random(4).choice(tracks))
    music = work / "music.mp3"
    bot.drive_download(drive, pick, music)
    gap = bot.MUSIC_GAP
    af = ("[1:a]aresample=48000,aformat=channel_layouts=stereo,highpass=f=80,equalizer=f=3500:t=q:w=1:g=3,"
          "acompressor=threshold=0.08:ratio=4:attack=5:release=120:makeup=2,loudnorm=I=-16:TP=-1.5:LRA=7,"
          "aresample=48000,asplit=2[vo1][vo2];"
          f"[2:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I={-16 - gap}:TP=-8:LRA=7,aresample=48000,"
          f"afade=t=in:d=1.5,afade=t=out:st={total - 2.5:.2f}:d=2.5[mu];"
          "[mu][vo2]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=400[mud];"
          "[3:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.45[fx];"
          "[vo1][mud][fx]amix=inputs=3:duration=first:normalize=0,volume=2dB,alimiter=limit=0.95[a]")
    final = work / "pilot_moon_v3.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(work / "video.mp4"), "-i", str(work / "voice.wav"),
                    "-stream_loop", "-1", "-i", str(music), "-i", str(work / "sfx.wav"), "-filter_complex", af,
                    "-map", "0:v", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-movflags", "+faststart", str(final)], check=True)
    from googleapiclient.http import MediaFileUpload
    folder = bot.drive_child_folder(drive, root, "Pilots")
    drive.files().create(body={"name": final.name, "parents": [folder]},
                         media_body=MediaFileUpload(str(final), mimetype="video/mp4")).execute()
    thumb = make_thumbnail(work / "pilot_moon_thumbnail.jpg")
    drive.files().create(body={"name": thumb.name, "parents": [folder]},
                         media_body=MediaFileUpload(str(thumb), mimetype="image/jpeg")).execute()
    print("uploaded", final.name, f"{total:.1f}s, music {pick['name']}")


if __name__ == "__main__":
    main()
