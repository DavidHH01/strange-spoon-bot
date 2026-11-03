#!/usr/bin/env python3
"""
Long-form pilot: a ~25 s 16:9 scene in a flat-vector "animated explainer" look.
Layered sets with parallax, soft lighting and glows, a camera that pushes and pans,
a simple rigged character, data pills with counters, voice + instrumental music.

    python pilot.py --local OUT_DIR      # silent render with fake timing (for checking frames)
    python pilot.py                      # real voice, music from Drive, upload to Drive > Pilots
"""
import argparse
import math
import os
import random
import subprocess
import sys
from pathlib import Path

import cairocffi as cairo
import numpy as np
from PIL import Image, ImageFilter

W, H, FPS = 1920, 1080, 30
FONT = "Poppins"

SCENES = [
    "Tonight, look up at the Moon.",
    "Now imagine it just... vanished.",
    "At first, you'd notice one thing. The nights would get about a hundred times darker.",
    "But by morning, the oceans would notice too.",
    "The Moon drives most of our tides. Without it, they'd shrink to about a third.",
    "And that's only the beginning.",
]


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
    """Gaussian blur of a cairo ARGB surface (via PIL), returns a new surface."""
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data()).copy()
    img = Image.fromarray(buf, "RGBA").filter(ImageFilter.GaussianBlur(radius))
    arr = np.ascontiguousarray(np.asarray(img))
    out = surface()
    np.ndarray((H, W, 4), np.uint8, out.get_data())[:] = arr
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


# ---------------------------------------------------------------- the sets
INK = hexc("1c1d2e")


def harbour_static():
    """Pre-rendered layers of the night harbour (each drawn once)."""
    rnd = random.Random(7)
    # far town on a hill, softly blurred (depth of field)
    far = surface()
    c = cairo.Context(far)
    c.set_source_rgba(*hexc("2a2550"))
    c.move_to(-50, 640)
    c.curve_to(300, 520, 650, 560, 900, 600)
    c.curve_to(1150, 640, 1500, 540, 1980, 610)
    c.line_to(1980, 780); c.line_to(-50, 780); c.close_path(); c.fill()
    for i in range(34):  # little houses
        x = rnd.uniform(-20, 1900)
        base = 640 - 60 * math.sin(x / 1920 * math.pi) + rnd.uniform(-10, 25)
        w, h = rnd.uniform(38, 70), rnd.uniform(40, 90)
        c.set_source_rgba(*hexc("332d5e"))
        c.rectangle(x, base - h, w, h + 80); c.fill()
        c.move_to(x - 6, base - h); c.line_to(x + w / 2, base - h - w * 0.45); c.line_to(x + w + 6, base - h)
        c.close_path(); c.fill()
        for k in range(rnd.randint(1, 3)):
            if rnd.random() < 0.7:
                wx, wy = x + rnd.uniform(6, w - 18), base - h + rnd.uniform(10, h - 14)
                c.set_source_rgba(*hexc("ffd27a", 0.95)); c.rectangle(wx, wy, 11, 13); c.fill()
                glow(c, wx + 5, wy + 6, 26, hexc("ffc861"), 0.35)
    far = blur_surface(far, 2.2)

    # lighthouse on the right headland (sharp, mid distance)
    mid = surface()
    c = cairo.Context(mid)
    c.set_source_rgba(*hexc("231f45"))
    c.move_to(1380, 720); c.curve_to(1480, 610, 1700, 600, 1980, 640); c.line_to(1980, 730); c.close_path(); c.fill()
    c.set_source_rgba(*hexc("e9e4f2")); c.move_to(1640, 470); c.line_to(1676, 470); c.line_to(1690, 625)
    c.line_to(1626, 625); c.close_path(); c.fill()
    c.set_source_rgba(*hexc("d8566b"))
    for yy in (500, 555):
        c.move_to(1636, yy); c.line_to(1680, yy); c.line_to(1683, yy + 22); c.line_to(1633, yy + 22); c.close_path(); c.fill()
    c.set_source_rgba(*hexc("2d2a4a")); rrect(c, 1630, 440, 56, 32, 6); c.fill()
    c.set_source_rgba(*hexc("ffe9a8")); rrect(c, 1638, 446, 40, 20, 4); c.fill()

    # pier, lamp and railing (foreground, sharp)
    fg = surface()
    c = cairo.Context(fg)
    wood, wood_d = hexc("6b4a3f"), hexc("4a3230")
    for px in range(60, 1140, 120):  # posts in the water
        c.set_source_rgba(*wood_d); c.rectangle(px, 820, 26, 260); c.fill()
    c.set_source_rgba(*wood); c.rectangle(-40, 800, 1180, 36); c.fill()
    c.set_source_rgba(*hexc("7d5848")); c.rectangle(-40, 800, 1180, 8); c.fill()
    for px in range(0, 1140, 70):
        c.set_source_rgba(*hexc("5a3d36")); c.rectangle(px, 806, 3, 30); c.fill()
    c.set_source_rgba(*wood_d)  # railing
    for px in range(40, 1120, 160):
        c.rectangle(px, 700, 12, 102); c.fill()
    c.rectangle(-40, 700, 1172, 12); c.fill()
    c.rectangle(-40, 748, 1172, 8); c.fill()
    # lamp post
    c.set_source_rgba(*hexc("2b2b3d")); c.rectangle(1050, 520, 14, 282); c.fill()
    c.move_to(1057, 520); c.curve_to(1057, 480, 1100, 470, 1110, 500); c.set_line_width(10)
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.stroke()
    c.set_source_rgba(*hexc("2b2b3d")); rrect(c, 1090, 498, 40, 22, 6); c.fill()
    c.set_source_rgba(*hexc("ffe2a0")); rrect(c, 1096, 516, 28, 12, 4); c.fill()
    # a coiled rope and a crate for some life
    c.set_source_rgba(*hexc("8c6b4f")); rrect(c, 140, 740, 110, 62, 8); c.fill()
    c.set_source_rgba(*hexc("6d5240")); c.rectangle(140, 768, 110, 6); c.fill()
    c.set_source_rgba(*hexc("c9a46a")); c.set_line_width(7)
    for r in (26, 18, 10):
        c.arc(330, 786, r, math.pi, 2 * math.pi); c.stroke()
    return far, mid, fg


def draw_harbour_sky(c, t, dark, moon_s, moon_flash):
    vgrad(c, -400, -300, W + 800, 1060, [(0, mix(hexc("141a3c"), hexc("05060f"), dark)),
                            (0.6, mix(hexc("3a2f6b"), hexc("0c0c24"), dark)),
                            (1, mix(hexc("b9637a"), hexc("2a1b3a"), dark))])
    rnd = random.Random(3)
    for i in range(240):
        x, y = rnd.uniform(0, W), rnd.uniform(0, 600)
        r = rnd.uniform(0.8, 2.2)
        tw = 0.55 + 0.45 * math.sin(t * rnd.uniform(1, 3) + i)
        a = (0.25 + 0.55 * dark) * tw * (1 - y / 760)
        c.set_source_rgba(1, 0.97, 0.9, a)
        c.arc(x, y, r * (1 + 0.5 * dark), 0, 2 * math.pi); c.fill()
    mx, my, mr = 1380, 230, 70
    if moon_s > 0.01:
        glow(c, mx, my, 420 * moon_s, hexc("cfd8ff"), 0.33)
        glow(c, mx, my, 170 * moon_s, hexc("eef1ff"), 0.5)
        c.save(); c.translate(mx, my); c.scale(moon_s, moon_s)
        g = cairo.RadialGradient(-20, -20, 10, 0, 0, mr)
        g.add_color_stop_rgba(0, *hexc("fffdf2")); g.add_color_stop_rgba(1, *hexc("d9dbe8"))
        c.set_source(g); c.arc(0, 0, mr, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*hexc("c3c6d8", 0.8))
        for cx, cy, cr in ((-22, -12, 13), (18, 20, 9), (24, -26, 7), (-8, 30, 6)):
            c.arc(cx, cy, cr, 0, 2 * math.pi); c.fill()
        c.restore()
    for i, (cx0, cy, sc) in enumerate(((200, 150, 1.0), (900, 90, 0.7), (1650, 330, 0.85), (-300, 380, 1.2))):
        cx = (cx0 + t * (14 + 6 * i)) % (W + 700) - 350
        a = (0.16 + 0.1 * (i % 2)) * (1 - 0.6 * dark)
        c.set_source_rgba(*mix(hexc("6f63a8"), hexc("2a2550"), dark)[:3], a)
        for dx, dy, r in ((0, 0, 60), (55, -18, 48), (110, 2, 56), (-50, 8, 40), (160, 12, 38)):
            c.arc(cx + dx * sc, cy + dy * sc, r * sc, 0, 2 * math.pi); c.fill()
    if moon_flash > 0:  # the moment it vanishes: a ring and sparks
        k = moon_flash
        c.set_source_rgba(1, 1, 1, 0.8 * (1 - k)); c.set_line_width(6 * (1 - k) + 1)
        c.arc(mx, my, 60 + 220 * k, 0, 2 * math.pi); c.stroke()
        rnd = random.Random(11)
        for i in range(16):
            a = i / 16 * 2 * math.pi + rnd.uniform(-0.2, 0.2)
            d = 40 + 260 * k * rnd.uniform(0.6, 1.0)
            c.set_source_rgba(1, 0.97, 0.85, 0.9 * (1 - k))
            c.arc(mx + math.cos(a) * d, my + math.sin(a) * d, 5 * (1 - k) + 1, 0, 2 * math.pi); c.fill()


def draw_sea(c, t, dark, moon_s):
    vgrad(c, -400, 668, W + 800, 520, [(0, mix(hexc("3a3470"), hexc("0b0d24"), dark)),
                              (1, mix(hexc("141738"), hexc("05060f"), dark))])
    c.set_source_rgba(1, 1, 1, 0.06)
    for i in range(14):  # gentle wave lines
        y = 720 + i * 26
        c.set_line_width(2)
        c.move_to(-400, y)
        for x in range(-400, W + 440, 40):
            c.line_to(x, y + 3 * math.sin(x / 90 + t * 1.3 + i))
        c.stroke()
    # a small moored boat, gently rocking
    bx, by = 1250, 770 + 5 * math.sin(t * 1.6)
    c.save(); c.translate(bx, by); c.rotate(0.05 * math.sin(t * 1.3))
    c.set_source_rgba(*mix(hexc("c9544f"), hexc("3a1c2a"), dark))
    c.move_to(-90, -10); c.line_to(90, -10); c.line_to(64, 26); c.line_to(-64, 26); c.close_path(); c.fill()
    c.set_source_rgba(*mix(hexc("f1e6d6"), hexc("4a4660"), dark)); c.rectangle(-90, -16, 180, 8); c.fill()
    c.set_source_rgba(*mix(hexc("8a6a55"), hexc("2a2030"), dark)); c.rectangle(-4, -120, 7, 106); c.fill()
    c.set_source_rgba(*mix(hexc("f4efe6"), hexc("50506a"), dark))
    c.move_to(6, -116); c.line_to(70, -26); c.line_to(6, -26); c.close_path(); c.fill()
    c.restore()
    if moon_s > 0.02:  # moon path on the water
        rnd = random.Random(5)
        for i in range(26):
            y = 705 + i * 14
            w = (30 + i * 9) * (0.6 + 0.4 * math.sin(t * 2 + i)) * moon_s
            x = 1380 + 18 * math.sin(t * 1.5 + i * 0.7) + rnd.uniform(-10, 10)
            c.set_source_rgba(0.93, 0.94, 1, 0.55 * moon_s * (1 - i / 30))
            rrect(c, x - w / 2, y, w, 4, 2); c.fill()


def beach_static():
    rnd = random.Random(9)
    bg = surface()
    c = cairo.Context(bg)
    # dunes / headland far away, blurred
    c.set_source_rgba(*hexc("e7a98a"))
    c.move_to(-20, 600); c.curve_to(400, 540, 800, 580, 1100, 590)
    c.curve_to(1400, 600, 1700, 560, 1960, 590); c.line_to(1960, 640); c.line_to(-20, 640); c.close_path(); c.fill()
    bg = blur_surface(bg, 3)
    fg = surface()
    c = cairo.Context(fg)
    # the tide post with level marks
    c.set_source_rgba(*hexc("6b4a3f")); c.rectangle(1240, 470, 30, 520); c.fill()
    for i, y in enumerate(range(500, 900, 50)):
        c.set_source_rgba(*hexc("f4ece0")); c.rectangle(1270, y, 26 if i % 2 == 0 else 16, 5); c.fill()
    # pebbles and a little crab-free shoreline detail
    for i in range(40):
        x, y = rnd.uniform(0, W), rnd.uniform(930, 1070)
        c.set_source_rgba(*hexc(rnd.choice(["d9b48c", "c99d74", "e8caa0"]), 0.9))
        c.save(); c.translate(x, y); c.scale(1, 0.6); c.arc(0, 0, rnd.uniform(4, 10), 0, 2 * math.pi); c.restore(); c.fill()
    return bg, fg


def draw_beach(c, t, tide, bg, fg):
    """tide: 1 = today's high tide, 0 = the tiny tide without a Moon."""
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
    # sand
    vgrad(c, -400, 640, W + 800, 700, [(0, hexc("f0cf9e")), (1, hexc("dcae7c"))])
    # sea: its edge reaches further up the beach when the tide is high
    edge = lerp(712, 975, tide)
    c.set_source_rgba(*hexc("4f9fc9"))
    sea = cairo.LinearGradient(0, 600, 0, edge)
    sea.add_color_stop_rgba(0, *hexc("2f6f9e")); sea.add_color_stop_rgba(1, *hexc("5fb3d6"))
    c.set_source(sea)
    c.move_to(-400, 600); c.line_to(W + 400, 600); c.line_to(W + 400, edge)
    for x in range(W + 400, -440, -40):
        c.line_to(x, edge + 8 * math.sin(x / 70 + t * 2))
    c.close_path(); c.fill()
    vgrad(c, 0, 600, W, 50, [(0, hexc("2f7fb1", 0.0)), (1, hexc("2f7fb1", 0.25))])
    c.set_source_rgba(1, 1, 1, 0.7); c.set_line_width(5)  # foam line
    c.move_to(-400, edge)
    for x in range(-400, W + 440, 40):
        c.line_to(x, edge + 8 * math.sin(x / 70 + t * 2))
    c.stroke()
    c.set_source_rgba(*hexc("b98d62", 0.35))  # wet sand band left behind
    c.rectangle(-400, edge + 10, W + 800, 18); c.fill()
    if tide < 0.995:  # where today's high tide reaches, for comparison
        k = clamp((1 - tide) / 0.3)
        c.set_source_rgba(1, 1, 1, 0.85 * k); c.set_line_width(5); c.set_dash([22, 16])
        c.move_to(-400, 985); c.line_to(W + 400, 985); c.stroke(); c.set_dash([])
        c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); c.set_font_size(30)
        c.set_source_rgba(1, 1, 1, 0.95 * k); c.move_to(1330, 1035); c.show_text("TODAY'S HIGH TIDE")
    c.set_source_surface(fg); c.paint()


# ------------------------------------------------------------- character
def limb(c, x1, y1, a1, l1, a2, l2, w):
    """Two-segment limb; angles in degrees, 0 = straight down, positive = forward."""
    r1, r2 = math.radians(a1), math.radians(a2)
    x2, y2 = x1 + math.sin(r1) * l1, y1 + math.cos(r1) * l1
    x3, y3 = x2 + math.sin(r2) * l2, y2 + math.cos(r2) * l2
    c.set_line_width(w); c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.move_to(x1, y1); c.line_to(x2, y2); c.line_to(x3, y3); c.stroke()


POSES = {
    "look_up": dict(fa=(18, 10), ba=(-16, -8), head=-14, look=(0.15, -1), eyes=1.0),
    "shock": dict(fa=(150, 170), ba=(-150, -170), head=-6, look=(0.2, -0.8), eyes=1.45),
    "point_up": dict(fa=(150, 160), ba=(-14, -6), head=-10, look=(0.4, -0.9), eyes=1.05),
    "shrug": dict(fa=(55, 140), ba=(-55, -140), head=4, look=(0.6, 0.0), eyes=1.0),
}


def pose_mix(a, b, k):
    out = {}
    for key in a:
        va, vb = a[key], b[key]
        out[key] = tuple(lerp(x, y, k) for x, y in zip(va, vb)) if isinstance(va, tuple) else lerp(va, vb, k)
    return out


def draw_person(c, x, y, s, pose, t, sweater="e3a33b", lit=1.0):
    """Feet at (x, y). A rounded flat character: cream head, big eyes, coloured sweater."""
    c.save(); c.translate(x, y); c.scale(s, s)
    breathe = 2.5 * math.sin(t * 2.2)
    # ground shadow
    c.save(); c.scale(1, 0.22); c.set_source_rgba(0, 0, 0, 0.25); c.arc(0, 0, 48, 0, 2 * math.pi); c.fill(); c.restore()
    ink = mix(hexc("1c1d2e"), hexc("0b0b14"), 1 - lit)
    c.set_source_rgba(*ink)
    limb(c, -9, -110, 4, 58, 2, 54, 13)       # back leg
    limb(c, 9, -110, -4, 58, -2, 54, 13)      # front leg
    hip_y, sh_y = -112, -205 + breathe
    limb(c, -14, sh_y + 14, pose["ba"][0], 50, pose["ba"][1], 46, 11)  # back arm
    # torso
    body = hexc(sweater)
    g = cairo.LinearGradient(-40, 0, 40, 0)
    g.add_color_stop_rgba(0, *mix(body, (0, 0, 0, 1), 0.18 + 0.3 * (1 - lit)))
    g.add_color_stop_rgba(0.6, *mix(body, (0, 0, 0, 1), 0.3 * (1 - lit)))
    g.add_color_stop_rgba(1, *mix(body, (1, 1, 1, 1), 0.12 * lit))
    c.set_source(g); rrect(c, -34, sh_y, 68, hip_y - sh_y + 8, 24); c.fill()
    c.set_source_rgba(*mix(body, (0, 0, 0, 1), 0.25)); c.set_line_width(5)
    c.arc(0, sh_y + 4, 16, 0.1 * math.pi, 0.9 * math.pi); c.stroke()
    c.set_source_rgba(*ink)
    limb(c, 14, sh_y + 14, pose["fa"][0], 50, pose["fa"][1], 46, 11)    # front arm
    # head
    c.save(); c.translate(0, sh_y - 52); c.rotate(math.radians(pose["head"]))
    skin = mix(hexc("f4e4d4"), hexc("8d8aa8"), 0.45 * (1 - lit))
    g = cairo.RadialGradient(-14, -18, 8, 0, 0, 56)
    g.add_color_stop_rgba(0, *mix(skin, (1, 1, 1, 1), 0.15)); g.add_color_stop_rgba(1, *skin)
    c.set_source(g); c.arc(0, 0, 50, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(*hexc("2a2238"))  # hair cap
    c.arc(0, 0, 51, math.pi * 1.08, math.pi * 1.92); c.close_path(); c.fill()
    lx, ly = pose["look"]
    blink = 0.12 if (t % 3.7) < 0.12 else 1.0
    for ex in (-15, 17):
        er = 11 * pose["eyes"]
        c.save(); c.translate(ex + lx * 3, -2 + ly * 3); c.scale(1, blink)
        c.set_source_rgba(1, 1, 1, 1); c.arc(0, 0, er, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*hexc("1c1d2e")); c.arc(lx * er * 0.45, ly * er * 0.45, er * 0.5, 0, 2 * math.pi); c.fill()
        c.restore()
    c.set_source_rgba(*hexc("e89a8f", 0.5))
    for ex in (-28, 30):
        c.arc(ex, 18, 7, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(*hexc("6b3b3b")); c.set_line_width(3.5)
    if pose["eyes"] > 1.2:
        c.arc(2, 26, 7, 0, 2 * math.pi); c.fill()          # "oh!" mouth
    else:
        c.arc(2, 20, 9, 0.15 * math.pi, 0.85 * math.pi); c.stroke()
    c.restore()
    c.restore()


# ----------------------------------------------------------------- overlays
def pill(c, x, y, title, value, k):
    """Data pill like a small card: title above, big value below; k = 0..1 entrance."""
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
    c.set_source_rgba(*hexc("ffd166")); c.set_font_size(26)
    c.move_to(-tw / 2, 46); c.show_text(title)
    c.set_source_rgba(1, 1, 1, 1); c.set_font_size(64)
    c.move_to(-vw / 2, 122); c.show_text(value)
    c.restore()


def caption(c, text, k):
    if k <= 0 or not text:
        return
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(30)
    tw = c.text_extents(text)[4]
    c.set_source_rgba(0, 0, 0, 0.45 * k); rrect(c, W / 2 - tw / 2 - 22, 972, tw + 44, 52, 26); c.fill()
    c.set_source_rgba(1, 1, 1, k); c.move_to(W / 2 - tw / 2, 1008); c.show_text(text)


def vignette(c, strength):
    g = cairo.RadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, H * 1.05)
    g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0, strength)
    c.set_source(g); c.paint()


# ------------------------------------------------------------------- render
def camera(c, zoom, cx, cy, p=1.0):
    """Camera transform with parallax factor p (0 = fixed sky, 1 = foreground)."""
    z = 1 + (zoom - 1) * p
    x = W / 2 + (cx - W / 2) * p
    y = H / 2 + (cy - H / 2) * p
    c.translate(W / 2, H / 2); c.scale(z, z); c.translate(-x, -y)


def render(times, total, out_mp4, caption_words=None):
    """times: start of each scene in seconds (len = len(SCENES)); total: video length."""
    far, mid, fgs = harbour_static()
    bbg, bfg = beach_static()
    surf = surface(); c = cairo.Context(surf)
    T = times + [total]
    t_vanish = T[1] + 0.62 * (T[2] - T[1])
    beach_at = T[3]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
                           "-crf", "18", "-pix_fmt", "yuv420p", str(out_mp4)], stdin=subprocess.PIPE)
    n = int(math.ceil(total * FPS))
    for f in range(n):
        t = f / FPS
        c.set_operator(cairo.OPERATOR_SOURCE); c.set_source_rgb(0, 0, 0); c.paint()
        c.set_operator(cairo.OPERATOR_OVER)
        if t < beach_at + 0.35:
            # ------------------------------------------------ night harbour
            moon_s = 1.0 if t < t_vanish else 1 - back_out(min(1, (t - t_vanish) / 0.45), 2.5) if t < t_vanish + 0.45 else 0.0
            moon_s = clamp(moon_s)
            flash = clamp((t - t_vanish) / 0.9) if t > t_vanish else 0
            flash = 0 if flash >= 1 else flash
            dark = ease((t - t_vanish - 0.3) / 2.5) if t > t_vanish else 0
            # camera: slow push toward the character and moon, then a small pull back when it's dark
            k1 = ease_io(t / max(0.1, t_vanish))
            zoom = lerp(1.0, 1.18, k1)
            cx, cy = lerp(W / 2, 1060, k1), lerp(H / 2, 470, k1)
            if t > t_vanish:
                k2 = ease_io((t - t_vanish) / (beach_at - t_vanish))
                zoom = lerp(1.18, 1.05, k2); cx = lerp(1060, 990, k2); cy = lerp(470, 520, k2)
            shake = 6 * math.exp(-6 * (t - t_vanish)) * math.sin(70 * t) if t > t_vanish else 0
            for layer, p in (("sky", 0.12), ("far", 0.35), ("mid", 0.55), ("sea", 0.7), ("fg", 1.0)):
                c.save(); camera(c, zoom, cx + shake, cy, p)
                if layer == "sky":
                    draw_harbour_sky(c, t, dark, moon_s, flash)
                elif layer == "far":
                    c.set_source_surface(far); c.paint_with_alpha(1 - 0.5 * dark)
                elif layer == "mid":
                    c.set_source_surface(mid); c.paint_with_alpha(1 - 0.35 * dark)
                elif layer == "sea":
                    draw_sea(c, t, dark, moon_s)
                else:
                    c.set_source_surface(fgs); c.paint()
                    # lamp light pool (warmer and more important once the Moon is gone)
                    glow(c, 1110, 520, 260, hexc("ffcf7a"), 0.35 + 0.25 * dark)
                    glow(c, 1000, 800, 330, hexc("ffb85c"), 0.12 + 0.18 * dark)
                    if t < T[1]:
                        pose = POSES["look_up"]
                    elif t < t_vanish:
                        pose = pose_mix(POSES["look_up"], POSES["point_up"], ease((t - T[1]) / 0.6))
                    elif t < t_vanish + 2.2:
                        pose = pose_mix(POSES["point_up"], POSES["shock"], ease((t - t_vanish) / 0.25))
                    else:
                        pose = pose_mix(POSES["shock"], POSES["shrug"], ease((t - t_vanish - 2.2) / 0.5))
                    draw_person(c, 900, 802, 1.2, pose, t, lit=1 - 0.35 * dark)
                c.restore()
            # night darkening and the colour of light
            c.set_source_rgba(0.02, 0.03, 0.1, 0.42 * dark); c.paint()
            if T[2] <= t:
                k = clamp((t - T[2] - 0.6) / 0.5) * clamp((beach_at - t) / 0.4)
                pill(c, W / 2, 110, "WITHOUT THE MOON, NIGHTS GET", "~100x darker", k)
        if t >= beach_at:
            # ---------------------------------------------------- morning beach
            lt = t - beach_at
            alpha = clamp(lt / 0.35)
            tide_k = ease_io((t - T[4] - 1.6) / 2.4) if t > T[4] else 0
            tide = lerp(1.0, 0.32, tide_k)
            zoom = lerp(1.18, 1.06, ease_io(lt / 3.5))
            if t > T[5]:
                zoom = lerp(1.06, 1.14, ease_io((t - T[5]) / 3))
            c.push_group()
            c.save(); camera(c, zoom, W / 2 + 60, H / 2 + 30, 1.0)
            draw_beach(c, lt, tide, bbg, bfg)
            look = dict(POSES["shrug"]); look["look"] = (0.9, 0.2)
            draw_person(c, 760, 1010, 1.2, pose_mix(POSES["look_up"], look, ease(lt / 0.8)), t, sweater="e3a33b")
            c.restore()
            if t > T[4]:
                pct = round(100 - 68 * tide_k)
                pill(c, W / 2, 90, "HIGH TIDE WITHOUT THE MOON", f"{pct}%", clamp((t - T[4] - 0.5) / 0.5))
            c.pop_group_to_source(); c.paint_with_alpha(alpha)
        vignette(c, 0.45)
        if caption_words:
            caption(c, caption_words(t), 1.0)
        # fade in / out
        if t < 0.6:
            c.set_source_rgba(0, 0, 0, 1 - t / 0.6); c.paint()
        if t > total - 1.0:
            c.set_source_rgba(0, 0, 0, clamp((t - (total - 1.0)) / 1.0)); c.paint()
        surf.flush()
        ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close(); ff.wait()


def scene_starts(words, scenes):
    """First word time of each scene, from word timings [{text,start,end}]."""
    starts, i = [], 0
    for s in scenes:
        starts.append(words[min(i, len(words) - 1)]["start"] if words else 0)
        i += len(s.split())
    starts[0] = 0.0
    return starts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", help="output folder for a silent test render")
    a = ap.parse_args()
    text = " ".join(SCENES)
    if a.local:
        out = Path(a.local); out.mkdir(parents=True, exist_ok=True)
        toks = text.split(); step = 0.36
        words = [{"text": w, "start": 0.4 + i * step, "end": 0.4 + (i + 1) * step} for i, w in enumerate(toks)]
        starts = scene_starts(words, SCENES)
        total = words[-1]["end"] + 1.6
        render(starts, total, out / "pilot_silent.mp4")
        print("wrote", out / "pilot_silent.mp4", f"{total:.1f}s")
        return
    import bot
    work = Path("/tmp/pilot"); work.mkdir(exist_ok=True)
    voice = work / "voice.mp3"
    words = bot.make_voice(text, voice)
    offset = 0.5
    for w in words:
        w["start"] += offset; w["end"] += offset
    starts = scene_starts(words, SCENES)
    total = words[-1]["end"] + 1.8
    render(starts, total, work / "video.mp4")
    drive, _ = bot.google_services()
    root = os.environ["DRIVE_FOLDER_ID"]
    inst = bot.drive_child_folder(drive, bot.drive_child_folder(drive, root, "Music"), "Instrumental")
    tracks = [f for f in bot.drive_list(drive, inst) if f["name"].lower().endswith(".mp3")]
    pick = random.Random(4).choice(tracks)
    music = work / "music.mp3"
    bot.drive_download(drive, pick, music)
    gap = bot.MUSIC_GAP
    af = (f"[1:a]adelay={int(offset*1000)}|{int(offset*1000)},aresample=48000,aformat=channel_layouts=stereo,"
          f"highpass=f=80,equalizer=f=3500:t=q:w=1:g=3,acompressor=threshold=0.08:ratio=4:attack=5:release=120:makeup=2,"
          f"loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000,asplit=2[vo1][vo2];"
          f"[2:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I={-16-gap}:TP=-8:LRA=7,aresample=48000,"
          f"afade=t=in:d=1,afade=t=out:st={total-2:.2f}:d=2[mu];"
          f"[mu][vo2]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=400[mud];"
          f"[vo1][mud]amix=inputs=2:duration=first:normalize=0,volume=2dB,alimiter=limit=0.95[a]")
    final = work / "pilot_moon.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(work / "video.mp4"), "-i", str(voice),
                    "-stream_loop", "-1", "-i", str(music), "-filter_complex", af,
                    "-map", "0:v", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-movflags", "+faststart", str(final)], check=True)
    from googleapiclient.http import MediaFileUpload
    folder = bot.drive_child_folder(drive, root, "Pilots")
    drive.files().create(body={"name": final.name, "parents": [folder]},
                         media_body=MediaFileUpload(str(final), mimetype="video/mp4")).execute()
    print("uploaded", final.name, f"{total:.1f}s, music {pick['name']}")


if __name__ == "__main__":
    main()
