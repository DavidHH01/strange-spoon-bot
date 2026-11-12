#!/usr/bin/env python3
"""
Long-form video engine for Strange Spoon (16:9, 1080p, 6-8 minutes).

A long.json (written by the weekly script task) describes the video as scenes. Each scene
names a SET from the library, the CAST on stage and what they do, emoji PROPS, OVERLAYS
(data pills, counters, tags, titles, bar charts), EFFECTS and a CAMERA move. The engine
renders it with layered parallax sets, lighting, expressive characters, transitions,
synthesized sound effects and ambiences, narration (Edge TTS), crowd reactions and
instrumental music, and makes a hook thumbnail.

Runs on GitHub Actions (longform.yml): Drive > Long > Pending/<folder>/long.json
-> renders -> uploads to YouTube scheduled (private until publish_at) -> moves the folder to
Long > Published with the mp4, thumbnail and a link. Local test:

    python longform.py --local path/to/long.json OUT_DIR [--seconds 40]
"""
import argparse
import asyncio
import datetime as dt
import io
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import traceback
import wave
from pathlib import Path

import cairocffi as cairo
from milo import draw_milo
import numpy as np

import pilot as P
from pilot import (W, H, FPS, SR, FONT, clamp, ease, ease_io, back_out, lerp, hexc, mix, surface,
                   blur_surface, rrect, glow, vgrad, text_center, Track, pose, draw_person, SKINS,
                   draw_earth, draw_moon, burst, pill, tag, vignette, camera, outlined_text)

# English-only voices: the "Multilingual" ones guess the language per sentence and can switch
# to Spanish on short lines like "No explosion."
VOICE = (os.environ.get("VOICE") or "en-US-BrianNeural").replace("MultilingualNeural", "Neural")
VOICE_RATE = os.environ.get("VOICE_RATE") or "+8%"
SETS = ["space", "street", "beach", "room", "forest", "lab", "desert", "underwater", "board"]
TIMES = ["day", "sunset", "night"]
GROUND = {"street": 772, "beach": 1010, "room": 905, "forest": 930, "lab": 905, "desert": 965,
          "board": 975, "space": 1500, "underwater": 990}
SKY = {"day": ("6fb6ea", "bfe3f7", "f5e9cf"), "sunset": ("3b3a7a", "e0768a", "ffc27a"),
       "night": ("10143a", "2e2a62", "5a3f7a")}


# Shorts: the same world rendered into a 1080x1920 frame. The 16:9 world is scaled by VS and the
# frame shows a VIEW_W-wide column of it around the camera centre.
SW, SH = 1080, 1920
VS = SH / H
MODE = {"vertical": False}


def view_w():
    return SW / VS if MODE["vertical"] else W


# ============================================================ set library
def sky(c, time, t, stars=True, x0=-700, y0=-700, w=W + 1400, h=1900):
    top, midc, hor = SKY[time]
    vgrad(c, x0, y0, w, h, [(0, hexc(top)), (0.45, hexc(midc)), (0.62, hexc(hor)), (1, hexc(hor))])
    if time == "night" and stars:
        rnd = random.Random(3)
        for i in range(200):
            x, y = rnd.uniform(-300, W + 300), rnd.uniform(-300, 560)
            tw = 0.55 + 0.45 * math.sin(t * rnd.uniform(1, 3) + i)
            c.set_source_rgba(1, 0.97, 0.9, 0.7 * tw)
            c.arc(x, y, rnd.uniform(0.8, 2.0), 0, 2 * math.pi); c.fill()
    if time == "day":
        for i, (cx0, cy, sc) in enumerate(((200, 160, 1.0), (900, 110, 0.8), (1600, 230, 1.1), (-300, 300, 0.9))):
            cx = (cx0 + t * (10 + 4 * i)) % (W + 900) - 450
            c.set_source_rgba(1, 1, 1, 0.85)
            for dx, dy, r in ((0, 0, 50), (50, -20, 42), (100, 0, 50), (-45, 8, 34), (150, 10, 32)):
                c.arc(cx + dx * sc, cy + dy * sc, r * sc, 0, 2 * math.pi); c.fill()


def sun_moon(c, time, x, y, show_moon=True):
    if time == "night" and show_moon:
        draw_moon(c, x, y, 55)
    elif time == "sunset":
        glow(c, x, y + 260, 520, hexc("ffb36b"), 0.55)
        c.set_source_rgba(*hexc("ffe0a6")); c.arc(x, y + 260, 70, 0, 2 * math.pi); c.fill()
    elif time == "day":
        glow(c, x, y, 330, hexc("fff3c4"), 0.6)
        c.set_source_rgba(*hexc("fff7d6")); c.arc(x, y, 58, 0, 2 * math.pi); c.fill()


class Set:
    """Pre-rendered layers plus a per-frame draw. layers: [(parallax, kind, payload)]."""

    def __init__(self, name, time, opts):
        self.name, self.time, self.opts = name, time, opts
        self.layers = []
        getattr(self, "build_" + name)()

    # ---------------------------------------------------------------- space
    def build_space(self):
        self.layers = [(0.25, "surf", P.space_static()), (1.0, "fn", self.space_fn)]

    def space_fn(self, c, t, st):
        o = self.opts
        ex, ey, er = o.get("earth_x", 860), o.get("earth_y", 560), o.get("earth_r", 300)
        if o.get("sun"):
            glow(c, -150, 380, 900, hexc("ffcf8a"), 0.35)
            c.set_source_rgba(*hexc("fff1c9")); c.arc(-120, 380, 160, 0, 2 * math.pi); c.fill()
        if not o.get("earth", True):
            return
        moon = o.get("moon", True)
        ang = -0.6 + t * 0.12
        mx, my = ex + 600 * math.cos(ang), ey + 160 * math.sin(ang)
        ms = 1.0
        va = st.get("moon_vanish")
        if va is not None:
            ms = (1 + 0.06 * math.sin((t - va) * 60)) if t < va else 1 - back_out(clamp((t - va) / 0.35), 2.2)
            if t > va + 0.35:
                ms = 0
        behind = math.sin(ang) < 0
        oa = 0.12 if moon and ms > 0 else 0

        def orbit(a0, a1):
            if oa <= 0:
                return
            c.set_source_rgba(1, 1, 1, oa); c.set_line_width(2); c.set_dash([6, 14])
            c.save(); c.translate(ex, ey); c.scale(600, 160); c.new_path(); c.arc(0, 0, 1, a0, a1); c.restore(); c.stroke()
            c.set_dash([])
        orbit(math.pi, 2 * math.pi)
        r = 82 * (0.9 + 0.1 * math.sin(ang))
        if moon and behind:
            draw_moon(c, mx, my, r, clamp(ms))
        draw_earth(c, ex, ey, er, t)
        orbit(0, math.pi)
        if moon and not behind:
            draw_moon(c, mx, my, r, clamp(ms))
        if va is not None:
            burst(c, mx, my, clamp((t - va) / 1.1) if t > va else 0)
        st["focus_moon"] = (mx, my)

    # --------------------------------------------------------------- street
    def build_street(self):
        tm = self.time
        rnd = random.Random(31)
        far = surface(); c = cairo.Context(far)
        fcol = {"day": "9fb3cf", "sunset": "6a4f7e", "night": "2b2752"}[tm]
        for i in range(22):
            x, w, h = i * 95 - 40 + rnd.uniform(-20, 20), rnd.uniform(70, 130), rnd.uniform(180, 380)
            c.set_source_rgba(*hexc(fcol)); c.rectangle(x, 640 - h, w, h + 400); c.fill()
            if tm != "day":
                for k in range(int(h / 40)):
                    if rnd.random() < 0.35:
                        c.set_source_rgba(*hexc("ffd27a", 0.8)); c.rectangle(x + rnd.uniform(8, w - 20), 640 - h + 20 + k * 38, 9, 12); c.fill()
        far = blur_surface(far, 2.5)
        mid = surface(); c = cairo.Context(mid)
        xs = -100
        cols = ["c98a9e", "8fa3cf", "d9946e", "7fb3a6", "b49ac7", "9a8ab5", "d6b36e"] if tm == "day" else \
               ["7a4e66", "5d6a8f", "a0644e", "4f7a72", "8a6a8f", "6b5a7e", "9a7a52"]
        while xs < W + 200:
            w, h = rnd.uniform(240, 340), rnd.uniform(420, 600)
            col = hexc(rnd.choice(cols))
            c.set_source_rgba(*col); c.rectangle(xs, 760 - h, w, h + 200); c.fill()
            c.set_source_rgba(*mix(col, (0, 0, 0, 1), 0.25)); c.rectangle(xs, 760 - h, w, 16); c.fill()
            c.rectangle(xs + w - 8, 760 - h, 8, h + 200); c.fill()
            for row in range(int((h - 150) / 110)):
                for colx in range(int((w - 40) / 80)):
                    wx, wy = xs + 30 + colx * 80, 760 - h + 50 + row * 110
                    on = rnd.random() < (0.55 if tm != "day" else 0)
                    win = hexc("ffd98a") if on else (hexc("bfe0f2") if tm == "day" else hexc("1f1d3a"))
                    c.set_source_rgba(*win); rrect(c, wx, wy, 44, 60, 4); c.fill()
                    if tm == "day":
                        c.set_source_rgba(1, 1, 1, 0.45); c.move_to(wx + 6, wy + 50); c.line_to(wx + 30, wy + 8)
                        c.line_to(wx + 38, wy + 8); c.line_to(wx + 14, wy + 50); c.close_path(); c.fill()
                    c.set_source_rgba(*mix(col, (0, 0, 0, 1), 0.35)); c.rectangle(wx - 4, wy + 60, 52, 7); c.fill()
                    if on:
                        glow(c, wx + 22, wy + 30, 70, hexc("ffc861"), 0.18)
            if rnd.random() < 0.7:
                c.set_source_rgba(*mix(col, (0, 0, 0, 1), 0.5)); rrect(c, xs + w / 2 - 34, 640, 68, 120, 6); c.fill()
            if rnd.random() < 0.35:  # shop awning
                c.set_source_rgba(*hexc(rnd.choice(["e85a5a", "4f9fd6", "7cc47a"])))
                c.move_to(xs + 20, 620); c.line_to(xs + w - 20, 620); c.line_to(xs + w - 4, 660); c.line_to(xs + 4, 660); c.close_path(); c.fill()
            xs += w
        fg = surface(); c = cairo.Context(fg)
        vgrad(c, -500, 756, W + 1000, 34, [(0, hexc("a3a0b4")), (1, hexc("85829a"))])
        vgrad(c, -500, 790, W + 1000, 600, [(0, hexc("5b5876")), (1, hexc("3a3852"))])
        for x in range(-300, W + 400, 260):
            c.set_source_rgba(*hexc("e6e1d2", 0.8)); rrect(c, x, 930, 140, 14, 7); c.fill()
        for lx in (330, 1550):
            c.set_source_rgba(*hexc("262638")); c.rectangle(lx - 7, 430, 14, 340); c.fill()
            c.arc(lx, 430, 30, math.pi, 2 * math.pi); c.fill()
            c.set_source_rgba(*hexc("ffe6ad" if tm != "day" else "e8e4d8")); c.arc(lx, 432, 18, 0, math.pi); c.fill()
        self.layers = [(0.12, "fn", lambda c, t, st: (sky(c, tm, t), sun_moon(c, tm, 1500, 200, self.opts.get("moon", True)))),
                       (0.4, "surf", far), (0.7, "surf", mid), (1.0, "surf", fg), (1.0, "fn", self.street_lights)]

    def street_lights(self, c, t, st):
        if self.time != "day":
            for lx in (330, 1550):
                glow(c, lx, 440, 300, hexc("ffd58a"), 0.35 + 0.25 * st.get("dark", 0))
                c.save(); c.translate(lx, 780); c.scale(1, 0.22)
                glow(c, 0, 0, 260, hexc("ffcf7a"), 0.25); c.restore()

    # ---------------------------------------------------------------- beach
    def build_beach(self):
        bg, fg = P.beach_static()
        self.layers = [(1.0, "fn", lambda c, t, st: self.beach_fn(c, t, st, bg, fg))]

    def beach_fn(self, c, t, st, bg, fg):
        if self.time == "day" or self.time == "sunset":
            P.draw_beach(c, t, st.get("tide", 1.0), bg, fg)
        else:
            P.draw_beach(c, t, st.get("tide", 1.0), bg, fg)
            c.set_source_rgba(0.03, 0.04, 0.15, 0.6); c.rectangle(-500, -500, W + 1000, H + 1000); c.fill()

    # ----------------------------------------------------------------- room
    def build_room(self):
        tm = self.time
        rnd = random.Random(41)
        s = surface(); c = cairo.Context(s)
        wall = {"day": "e9d5c3", "sunset": "d9b7a6", "night": "6b5a7a"}[tm]
        vgrad(c, -400, -400, W + 800, 1310, [(0, hexc(wall)), (1, mix(hexc(wall), (0, 0, 0, 1), 0.12))])
        c.set_source_rgba(*mix(hexc(wall), (1, 1, 1, 1), 0.25))
        for i in range(60):  # wallpaper dots
            c.arc(rnd.uniform(-300, W + 300), rnd.uniform(-200, 860), 3, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*mix(hexc(wall), (0, 0, 0, 1), 0.22)); c.rectangle(-400, 860, W + 800, 14); c.fill()
        vgrad(c, -400, 874, W + 800, 600, [(0, hexc("9a6b4f")), (1, hexc("6e4a37"))])
        for x in range(-400, W + 400, 160):
            c.set_source_rgba(0, 0, 0, 0.12); c.rectangle(x, 874, 3, 600); c.fill()
        # window
        wx, wy, ww, wh = 1180, 210, 420, 400
        top, midc, hor = SKY[tm]
        vgrad(c, wx, wy, ww, wh, [(0, hexc(top)), (1, hexc(hor))])
        if tm == "night":
            for i in range(30):
                c.set_source_rgba(1, 1, 0.9, 0.8); c.arc(wx + rnd.uniform(10, ww - 10), wy + rnd.uniform(10, wh - 10), 1.5, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*hexc("f6efe6")); c.set_line_width(18); c.rectangle(wx, wy, ww, wh); c.stroke()
        c.set_line_width(10); c.move_to(wx + ww / 2, wy); c.line_to(wx + ww / 2, wy + wh); c.move_to(wx, wy + wh / 2); c.line_to(wx + ww, wy + wh / 2); c.stroke()
        c.set_source_rgba(*hexc("4f8a8b")); c.rectangle(wx - 70, wy - 30, 60, wh + 80); c.rectangle(wx + ww + 10, wy - 30, 60, wh + 80); c.fill()
        # frames
        for fx, fy, fw, fh in ((260, 260, 130, 160), (430, 300, 100, 120), (570, 250, 120, 140)):
            c.set_source_rgba(*hexc("5a4032")); c.rectangle(fx - 8, fy - 8, fw + 16, fh + 16); c.fill()
            c.set_source_rgba(*hexc(rnd.choice(["f4e3c2", "cfe3e8", "f2d0c9"]))); c.rectangle(fx, fy, fw, fh); c.fill()
            c.set_source_rgba(*hexc(rnd.choice(["e07a5f", "3d85c6", "81b29a"]), 0.8))
            c.arc(fx + fw / 2, fy + fh / 2, min(fw, fh) * 0.28, 0, 2 * math.pi); c.fill()
        # sofa
        c.set_source_rgba(*hexc("3f6fa8")); rrect(c, 560, 690, 520, 120, 30); c.fill()
        rrect(c, 520, 740, 90, 150, 28); c.fill(); rrect(c, 1030, 740, 90, 150, 28); c.fill()
        c.set_source_rgba(*hexc("4f85c4")); rrect(c, 590, 770, 460, 100, 22); c.fill()
        c.set_source_rgba(*hexc("2f527c")); c.rectangle(560, 890, 20, 20); c.rectangle(1060, 890, 20, 20); c.fill()
        # floor lamp and plant
        c.set_source_rgba(*hexc("2b2b3d")); c.rectangle(158, 520, 8, 385); c.fill()
        c.set_source_rgba(*hexc("f2d48a")); c.move_to(110, 520); c.line_to(214, 520); c.line_to(190, 450); c.line_to(134, 450); c.close_path(); c.fill()
        c.set_source_rgba(*hexc("b5674f")); rrect(c, 1700, 800, 110, 105, 14); c.fill()
        c.set_source_rgba(*hexc("5e9e63"))
        for a in range(-60, 61, 20):
            c.save(); c.translate(1755, 800); c.rotate(math.radians(a)); c.save(); c.scale(0.35, 1)
            c.arc(0, -90, 90, 0, 2 * math.pi); c.restore(); c.restore(); c.fill()
        # rug
        c.save(); c.translate(820, 960); c.scale(1, 0.18); c.set_source_rgba(*hexc("c75b5b", 0.85)); c.arc(0, 0, 520, 0, 2 * math.pi); c.fill(); c.restore()
        self.layers = [(1.0, "surf", s), (1.0, "fn", self.room_light)]

    def room_light(self, c, t, st):
        if self.time == "night":
            glow(c, 162, 500, 420, hexc("ffd58a"), 0.45)
        elif self.time == "day":
            c.set_source_rgba(1, 0.97, 0.85, 0.12)  # sunbeam from the window
            c.move_to(1180, 220); c.line_to(1600, 220); c.line_to(1300, 905); c.line_to(700, 905); c.close_path(); c.fill()

    # --------------------------------------------------------------- forest
    def build_forest(self):
        tm = self.time
        rnd = random.Random(51)
        far = surface(); c = cairo.Context(far)
        tone = {"day": ("7fae8c", "5f9474"), "sunset": ("8a6a7a", "6a5070"), "night": ("2a3a4a", "1f2c3a")}[tm]
        for layer, (col, y0, n, sc) in enumerate(((tone[0], 640, 26, 0.7), (tone[1], 700, 20, 1.0))):
            for i in range(n):
                x = rnd.uniform(-200, W + 200); h = rnd.uniform(300, 520) * sc
                c.set_source_rgba(*hexc(col))
                c.move_to(x, y0 - h); c.line_to(x + 90 * sc, y0); c.line_to(x - 90 * sc, y0); c.close_path(); c.fill()
                c.move_to(x, y0 - h * 0.7); c.line_to(x + 120 * sc, y0 + 40); c.line_to(x - 120 * sc, y0 + 40); c.close_path(); c.fill()
            c.rectangle(-300, y0, W + 600, 400); c.fill()
        far = blur_surface(far, 2.0)
        fg = surface(); c = cairo.Context(fg)
        g = {"day": "6aa84f", "sunset": "7a7a4a", "night": "2f4a3a"}[tm]
        vgrad(c, -500, 900, W + 1000, 500, [(0, hexc(g)), (1, mix(hexc(g), (0, 0, 0, 1), 0.3))])
        for x in (120, 1720):  # big trunks framing the shot
            c.set_source_rgba(*hexc("5a3e2e")); c.rectangle(x - 45, -200, 90, 1130); c.fill()
            c.set_source_rgba(*mix(hexc(g), (0, 0, 0, 1), 0.15))
            c.arc(x, 80, 260, 0, 2 * math.pi); c.fill(); c.arc(x + 150, 200, 200, 0, 2 * math.pi); c.fill()
        for i in range(60):
            x = rnd.uniform(-300, W + 300); c.set_source_rgba(*mix(hexc(g), (0, 0, 0, 1), 0.25))
            c.move_to(x, 935); c.line_to(x + 6, 905); c.line_to(x + 12, 935); c.close_path(); c.fill()
        self.layers = [(0.15, "fn", lambda c, t, st: (sky(c, tm, t), sun_moon(c, tm, 1400, 180, self.opts.get("moon", True)))),
                       (0.45, "surf", far), (1.0, "surf", fg), (1.0, "fn", self.forest_fx)]

    def forest_fx(self, c, t, st):
        if self.time == "day":
            for i in range(4):
                a = 0.06 + 0.03 * math.sin(t * 0.8 + i)
                c.set_source_rgba(1, 0.98, 0.85, a)
                x = 400 + i * 380
                c.move_to(x, -100); c.line_to(x + 120, -100); c.line_to(x + 420, 930); c.line_to(x + 220, 930); c.close_path(); c.fill()
        elif self.time == "night":
            rnd = random.Random(2)
            for i in range(26):
                x = rnd.uniform(0, W) + 40 * math.sin(t * 0.7 + i); y = rnd.uniform(500, 880) + 25 * math.sin(t * 1.1 + i * 2)
                glow(c, x, y, 18, hexc("e8ff9a"), 0.6 * (0.5 + 0.5 * math.sin(t * 3 + i)))

    # ------------------------------------------------------------------ lab
    def build_lab(self):
        rnd = random.Random(61)
        s = surface(); c = cairo.Context(s)
        vgrad(c, -400, -400, W + 800, 1310, [(0, hexc("cfe3e6")), (1, hexc("a9c9cf"))])
        c.set_source_rgba(1, 1, 1, 0.25)
        for x in range(-400, W + 400, 120):
            c.rectangle(x, -400, 2, 1300); c.fill()
        vgrad(c, -400, 874, W + 800, 600, [(0, hexc("8a9aa6")), (1, hexc("6a7884"))])
        # big screen on the wall (overlays can sit on it)
        c.set_source_rgba(*hexc("27344a")); rrect(c, 560, 120, 800, 430, 18); c.fill()
        c.set_source_rgba(*hexc("1b2638")); rrect(c, 580, 140, 760, 390, 10); c.fill()
        # bench with glassware
        c.set_source_rgba(*hexc("f2f5f7")); c.rectangle(-100, 700, 760, 30); c.rectangle(1260, 700, 800, 30); c.fill()
        c.set_source_rgba(*hexc("6f8796")); c.rectangle(-100, 730, 760, 175); c.rectangle(1260, 730, 800, 175); c.fill()
        for bx, col in ((120, "5fd38d"), (260, "ff8a5c"), (420, "6fb7ff"), (1380, "f2c94c"), (1560, "c47ad9"), (1760, "5fd38d")):
            c.set_source_rgba(*hexc(col, 0.85)); c.move_to(bx - 30, 700); c.line_to(bx + 30, 700); c.line_to(bx + 12, 630)
            c.line_to(bx + 12, 590); c.line_to(bx - 12, 590); c.line_to(bx - 12, 630); c.close_path(); c.fill()
            c.set_source_rgba(1, 1, 1, 0.6); c.set_line_width(3); c.move_to(bx - 30, 700); c.line_to(bx - 12, 630); c.line_to(bx - 12, 585); c.stroke()
        self.layers = [(1.0, "surf", s), (1.0, "fn", self.lab_fx)]

    def lab_fx(self, c, t, st):
        rnd = random.Random(5)
        for i in range(12):  # bubbles rising in the flasks
            bx = [120, 260, 420, 1380, 1560, 1760][i % 6]
            y = 690 - ((t * 40 + i * 37) % 90)
            c.set_source_rgba(1, 1, 1, 0.7); c.arc(bx + rnd.uniform(-8, 8), y, 4, 0, 2 * math.pi); c.fill()

    # --------------------------------------------------------------- desert
    def build_desert(self):
        tm = self.time
        s = surface(); c = cairo.Context(s)
        for i, (col, y0, amp) in enumerate((("e8b07a", 700, 40), ("d99a62", 790, 55), ("c9844f", 880, 50))):
            c.set_source_rgba(*hexc(col))
            c.move_to(-500, y0)
            for x in range(-500, W + 540, 40):
                c.line_to(x, y0 - amp * math.sin(x / (260 + 80 * i) + i))
            c.line_to(W + 500, 1500); c.line_to(-500, 1500); c.close_path(); c.fill()
        for cx, sc in ((1600, 1.0), (260, 0.7)):  # cacti
            c.set_source_rgba(*hexc("4f8a5b"))
            rrect(c, cx - 22 * sc, 960 - 260 * sc, 44 * sc, 260 * sc, 22 * sc); c.fill()
            rrect(c, cx - 80 * sc, 960 - 200 * sc, 30 * sc, 90 * sc, 15 * sc); c.fill()
            rrect(c, cx - 80 * sc, 960 - 130 * sc, 70 * sc, 26 * sc, 13 * sc); c.fill()
            rrect(c, cx + 50 * sc, 960 - 230 * sc, 30 * sc, 100 * sc, 15 * sc); c.fill()
            rrect(c, cx + 10 * sc, 960 - 150 * sc, 70 * sc, 26 * sc, 13 * sc); c.fill()
        self.layers = [(0.15, "fn", lambda c, t, st: (sky(c, tm, t, stars=True), sun_moon(c, tm, 1380, 200, self.opts.get("moon", True)))),
                       (1.0, "surf", s)]

    # ----------------------------------------------------------- underwater
    def build_underwater(self):
        s = surface(); c = cairo.Context(s)
        vgrad(c, -400, -400, W + 800, 1900, [(0, hexc("2f9fd0")), (0.5, hexc("146a9a")), (1, hexc("08304f"))])
        vgrad(c, -400, 940, W + 800, 500, [(0, hexc("d9c08f")), (1, hexc("b39a6a"))])
        rnd = random.Random(71)
        for i in range(14):
            x = rnd.uniform(-200, W + 200); c.set_source_rgba(*hexc(rnd.choice(["e86a6a", "f2a65a", "c47ad9"])))
            c.arc(x, 960, rnd.uniform(20, 45), math.pi, 2 * math.pi); c.fill()
        self.layers = [(1.0, "surf", s), (1.0, "fn", self.water_fx)]

    def water_fx(self, c, t, st):
        for i in range(5):  # light rays
            c.set_source_rgba(1, 1, 1, 0.05 + 0.03 * math.sin(t + i))
            x = 200 + i * 360 + 40 * math.sin(t * 0.4 + i)
            c.move_to(x, -100); c.line_to(x + 90, -100); c.line_to(x + 300, 950); c.line_to(x + 160, 950); c.close_path(); c.fill()
        rnd = random.Random(9)
        c.set_source_rgba(*hexc("3f9a5a"))
        for i in range(10):  # swaying seaweed
            x = rnd.uniform(0, W); h = rnd.uniform(160, 320)
            c.set_line_width(14); c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.move_to(x, 960)
            c.curve_to(x + 30 * math.sin(t + i), 960 - h / 3, x - 30 * math.sin(t * 1.2 + i), 960 - 2 * h / 3, x + 25 * math.sin(t * 0.9 + i), 960 - h)
            c.stroke()
        for i in range(30):  # bubbles
            x = rnd.uniform(0, W) + 10 * math.sin(t * 2 + i); y = 1000 - ((t * 60 + i * 47) % 1100)
            c.set_source_rgba(1, 1, 1, 0.5); c.set_line_width(2); c.arc(x, y, rnd.uniform(4, 10), 0, 2 * math.pi); c.stroke()

    # ---------------------------------------------------------------- board
    def build_board(self):
        s = surface(); c = cairo.Context(s)
        vgrad(c, -400, -400, W + 800, 1310, [(0, hexc("f0e2c8")), (1, hexc("e0cfaf"))])
        vgrad(c, -400, 900, W + 800, 600, [(0, hexc("a87a56")), (1, hexc("7e5a40"))])
        c.set_source_rgba(*hexc("8a5a3a")); rrect(c, 230, 90, 1460, 720, 18); c.fill()
        c.set_source_rgba(*hexc("2f4f43")); rrect(c, 254, 114, 1412, 672, 8); c.fill()
        c.set_source_rgba(1, 1, 1, 0.04)
        for i in range(40):
            c.arc(random.Random(i).uniform(260, 1660), random.Random(i + 99).uniform(120, 780), 60, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(*hexc("b07a52")); c.rectangle(230, 800, 1460, 22); c.fill()
        self.layers = [(1.0, "surf", s)]

    # -------------------------------------------------------------- drawing
    def draw(self, c, t, st, zoom, cx, cy):
        for p, kind, payload in self.layers:
            c.save(); camera(c, zoom, cx, cy, p)
            if kind == "surf":
                c.set_source_surface(payload); c.paint()
            else:
                payload(c, t, st)
            c.restore()


class PaintedSet:
    """A scene painted by the illustration model from a description (inside a whale, a volcano, ...).
    Falls back to the built-in set when the drawing is not available."""

    def __init__(self, desc, fallback):
        self.desc, self.fallback, self.name = desc, fallback, "painted"
        self.time = fallback.time
        self.surf = None
        try:
            from illustrate import backdrop
            img = backdrop(desc)  # PIL RGB, square
            if img is not None:
                from PIL import Image
                side = int(W * 1.12)  # a bit bigger than the frame so the camera can drift
                img = img.resize((side, side), Image.LANCZOS)
                buf = io.BytesIO(); img.save(buf, "PNG"); buf.seek(0)
                self.surf = cairo.ImageSurface.create_from_png(buf)
        except Exception as e:
            print(f"  (backdrop failed: {e})")
        if self.surf is None:
            self.name = fallback.name

    def draw(self, c, t, st, zoom, cx, cy):
        if self.surf is None:
            return self.fallback.draw(c, t, st, zoom, cx, cy)
        c.save(); camera(c, zoom, cx, cy, 0.85)
        side = self.surf.get_width()
        c.set_source_surface(self.surf, W / 2 - side / 2, H / 2 - side / 2)
        c.get_source().set_filter(cairo.FILTER_GOOD)
        c.paint()
        c.restore()


# ======================================================= cast and actions
ACTIONS = {
    "idle": dict(),
    "smile": dict(mouth="open", brows=0.3),
    "talk": dict(talk=1.0, fa=(30.0, 70.0)),
    "explain": dict(talk=1.0, fa=(75.0, 40.0), brows=0.3),
    "point": dict(fa=(85.0, 5.0), brows=0.3, mouth="open", hf="point"),
    "point_up": dict(fa=(130.0, 25.0), head=-18, look=(0.3, -1), brows=0.6, mouth="open", hf="point"),
    "look_up": dict(head=-22, look=(0.15, -1), brows=0.5, mouth="o"),
    "look_left": dict(look=(-1, 0)),
    "look_right": dict(look=(1, 0)),
    "shock": dict(fa=(135.0, 25.0), ba=(-135.0, -25.0), brows=1.0, mouth="scream", eyes=1.4, squash=-0.5),
    "gasp": dict(fa=(60.0, 125.0), brows=1.0, mouth="o", eyes=1.35),
    "scared": dict(fa=(40.0, 120.0), ba=(-40.0, -120.0), brows=1.0, worry=1.0, mouth="nervous", eyes=1.3, squash=0.4),
    "scream": dict(fa=(40.0, 120.0), ba=(-40.0, -120.0), brows=1.0, worry=1.0, mouth="scream", eyes=1.45, squash=-0.3),
    "shrug": dict(fa=(40.0, 110.0), ba=(-40.0, -110.0), brows=-0.3, mouth="flat"),
    "cheer": dict(fa=(150.0, 10.0), ba=(-150.0, -10.0), brows=0.6, mouth="open", squash=-0.4, hf="fist", hb="fist"),
    "sad": dict(head=10, look=(0.2, 0.7), brows=-0.2, worry=1.0, mouth="frown"),
    "think": dict(fa=(35.0, 140.0), head=8, look=(0.5, -0.6), brows=0.3, mouth="flat", hf="fist"),
    "angry": dict(brows=-1.0, mouth="frown", fa=(20.0, 60.0), ba=(-20.0, -60.0), hf="fist", hb="fist"),
    "wave": dict(fa=(140.0, 30.0), mouth="open", brows=0.4, hf="wave"),
    "facepalm": dict(fa=(40.0, 150.0), head=12, brows=-0.6, mouth="frown"),
    "thumbs_up": dict(fa=(60.0, 90.0), mouth="grin", brows=0.4, hf="thumb"),
    "nervous": dict(fa=(30.0, 110.0), ba=(-30.0, -110.0), worry=0.8, mouth="nervous", look=(-0.6, 0.1), hf="grip", hb="grip"),
    "grin": dict(mouth="grin", brows=0.5, fa=(20.0, 20.0)),
    "peace": dict(fa=(130.0, 20.0), mouth="grin", brows=0.5, hf="peace"),
    "swim": dict(fa=(100.0, 20.0), ba=(-100.0, -20.0), mouth="o", brows=0.4, look=(1.0, 0.0)),
    "fall": dict(fa=(160.0, 10.0), ba=(-160.0, -10.0), mouth="scream", brows=1.0, worry=1.0, eyes=1.45, squash=-0.4),
    "float": dict(fa=(70.0, 30.0), ba=(-70.0, -30.0), mouth="o", brows=0.6, eyes=1.2),
    "amazed": dict(fa=(60.0, 100.0), ba=(-60.0, -100.0), mouth="open", brows=0.9, eyes=1.35, look=(0.4, -0.5)),
}
DEFAULT_CAST = {
    "M": dict(rig="milo"),   # Milo, the channel's protagonist: everything happens to him
    "A": dict(sweater="e3a33b", skin=SKINS[0], hair="cap"),
    "B": dict(sweater="4f9fd6", skin=SKINS[2], hair="bun", hair_color="3b2a20"),
    "C": dict(sweater="d9566b", skin=SKINS[1], hair="spiky", hair_color="5a3a22", pants="3a3550"),
    "D": dict(sweater="7cc47a", skin=SKINS[3], hair="long", hair_color="1d1720"),
    "E": dict(sweater="9b7ad9", skin=SKINS[1], hair="long", hair_color="6b3a1e"),
    "F": dict(sweater="ff8a5c", skin=SKINS[2], hair="cap", hair_color="111111"),
}


def draw_actor(c, x, y, s, p, t, look, lit=1.0, facing=1, seed=0, shadow=True):
    if look.get("rig") == "milo":
        draw_milo(c, x, y, s, p, t, lit=lit, facing=facing, seed=seed, shadow=shadow)
    else:
        draw_person(c, x, y, s, p, t, look, lit=lit, facing=facing, seed=seed)


def actor_track(a, t0, t1):
    """Builds a Track for one actor in a scene from its 'do' list (times are fractions of the scene)."""
    x = a.get("x", 0.5) * W
    start_x = a.get("from_x", a.get("x", 0.5)) * W
    base = dict(ACTIONS.get(a.get("act", "idle"), {}))
    base["yy"] = (a["y"] * H - a["_ground"]) if a.get("y") is not None else 0.0
    base["sz"] = float(a.get("grow_from", 1.0))
    keys = []
    cur = pose(x=start_x, **base)
    if start_x != x:  # walks in
        d = abs(x - start_x) / 300.0
        keys.append((t0, dict(cur, walk=1.0)))
        keys.append((t0 + d, pose(x=x, walk=1.0, **base)))
        keys.append((t0 + d + 0.15, pose(x=x, **base)))
        cur = pose(x=x, **base)
    else:
        keys.append((t0, cur))
    dur = t1 - t0
    for b in sorted(a.get("do", []), key=lambda b: b.get("at", 0)):
        bt = t0 + clamp(b.get("at", 0), 0, 1.5) * dur
        act = b.get("act", "idle")
        if act in ("move_to", "swim_to", "fly_to"):  # glide (no steps) to x / y, e.g. swimming or being sucked in
            nx = b.get("x", cur["x"] / W) * W
            ny = (b["y"] * H - a["_ground"]) if b.get("y") is not None else cur["yy"]
            d = float(b.get("dur", 0.9))
            keys.append((bt, dict(cur)))
            extra = ACTIONS.get(b.get("pose", "swim" if act == "swim_to" else ""), {})
            cur = dict(cur, x=nx, yy=ny, **extra)
            keys.append((bt + d, dict(cur)))
            continue
        if act in ("scale", "shrink", "grow", "vanish"):
            to = 0.0 if act == "vanish" else float(b.get("to", 0.35 if act == "shrink" else 1.6))
            keys.append((bt, dict(cur)))
            cur = dict(cur, sz=to)
            keys.append((bt + float(b.get("dur", 0.6)), dict(cur)))
            continue
        if act == "walk_to":
            nx = b.get("x", 0.5) * W
            d = abs(nx - cur["x"]) / 300.0
            keys.append((bt, dict(cur)))
            keys.append((bt + 0.05, dict(cur, walk=1.0)))
            cur = dict({k: v for k, v in cur.items() if k not in ("x", "walk")}, x=nx, walk=0.0)
            keys.append((bt + d, dict(cur, walk=1.0)))
            keys.append((bt + d + 0.15, dict(cur, walk=0.0)))
            continue
        keys.append((bt, dict(cur)))
        cur = pose(x=cur["x"], yy=cur["yy"], sz=cur["sz"], **ACTIONS.get(act, {}))
        keys.append((bt + 0.35, dict(cur)))
    keys.sort(key=lambda k: k[0])
    return Track(keys, spring=("fa", "ba", "head", "squash"))


# =========================================================== overlays/fx
def counter(c, x, y, title, v0, v1, k_in, k_val, prefix="", suffix="", decimals=0):
    val = lerp(v0, v1, ease_io(k_val))
    txt = f"{prefix}{val:,.{decimals}f}{suffix}"
    pill(c, x, y, title, txt, k_in)


def title_card(c, txt, k, sub=""):
    if k <= 0:
        return
    c.set_source_rgba(0.03, 0.04, 0.12, 0.55 * k); c.paint()
    s = back_out(k, 1.2)
    c.save(); c.translate(W / 2, H / 2); c.scale(s, s)
    outlined_text_center(c, txt, 0, 20 if sub else 30, 96, (1, 1, 1, k))
    if sub:
        text_center(c, sub, 0, 110, 40, hexc("ffd166", k))
    c.restore()


def outlined_text_center(c, txt, x, y, size, fill):
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); c.set_font_size(size)
    lines = wrap(c, txt, W * 0.8)
    for i, line in enumerate(lines):
        tw = c.text_extents(line)[4]
        yy = y + (i - (len(lines) - 1) / 2) * size * 1.15
        c.new_path(); c.move_to(x - tw / 2, yy); c.text_path(line)
        c.set_line_width(12); c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_source_rgba(0.05, 0.05, 0.12, fill[3]); c.stroke_preserve()
        c.set_source_rgba(*fill); c.fill()


def wrap(c, txt, maxw):
    words, lines, cur = txt.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if c.text_extents(t)[4] > maxw and cur:
            lines.append(cur); cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def bars(c, title, items, k, x=W / 2, y=150, w=900):
    if k <= 0:
        return
    n = len(items)
    top = max(i["value"] for i in items) or 1
    h = 120 + n * 90
    c.save(); c.translate(x - w / 2, y)
    c.set_source_rgba(*hexc("1d2350", 0.93 * clamp(k * 2))); rrect(c, 0, 0, w, h, 26); c.fill()
    text_center(c, title.upper(), w / 2, 62, 34, hexc("ffd166", clamp(k * 2)))
    cols = ["ffd166", "6fb7ff", "ff8a8a", "7ddc8f", "c79bff", "ffb36b"]
    for i, it in enumerate(items):
        kk = ease_io(clamp(k * 1.6 - i * 0.12))
        yy = 110 + i * 90
        c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); c.set_font_size(30)
        c.set_source_rgba(1, 1, 1, clamp(k * 2)); c.move_to(40, yy + 40); c.show_text(str(it["label"])[:22])
        bw = (w - 470) * it["value"] / top * kk
        c.set_source_rgba(*hexc(cols[i % len(cols)])); rrect(c, 380, yy + 10, max(bw, 8), 44, 12); c.fill()
        c.set_source_rgba(1, 1, 1, kk); c.move_to(390 + bw + 12, yy + 42); c.show_text(str(it.get("text", it["value"])))
    c.restore()


def caption(c, txt):
    if not txt:
        return
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); c.set_font_size(30)
    tw = c.text_extents(txt)[4]
    c.set_source_rgba(0, 0, 0, 0.5); rrect(c, 40, H - 76, tw + 40, 46, 23); c.fill()
    c.set_source_rgba(1, 1, 1, 0.9); c.move_to(60, H - 43); c.show_text(txt)


# ============================================================== timeline
class Plan:
    """Scene timing (from the narration) and per-scene helper objects."""

    def __init__(self, spec, durs):
        self.spec = spec
        self.scenes = spec["scenes"]
        self.cast = dict(DEFAULT_CAST); self.cast.update(spec.get("cast", {}))
        t = THUMB_T + 0.1 if MODE["vertical"] else 0.8
        self.s, self.e, self.end = [], [], []
        for sc, d in zip(self.scenes, durs):
            self.s.append(t); self.e.append(t + d)
            t += d + float(sc.get("pause", 0.12 if MODE["vertical"] else 0.35))
            self.end.append(t)
        self.total = t + (0.5 if MODE["vertical"] else 1.2)
        self.sets = {}
        self.tracks = []
        for i, sc in enumerate(self.scenes):
            moon = sc.get("moon", spec.get("moon_default", True))
            sp = dict(sc.get("space", {})); sp.setdefault("moon", moon)
            key = (sc.get("set", "street"), sc.get("time", "night"), json.dumps(sp, sort_keys=True), moon)
            if key not in self.sets:
                opts = dict(sp); opts["moon"] = sp["moon"]
                self.sets[key] = Set(key[0] if key[0] in SETS else "street", key[1] if key[1] in TIMES else "night", opts)
            sc["_set"] = self.sets[key]
            bd = sc.get("backdrop")
            if bd and bd.get("draw"):
                sc["_set"] = self.sets.setdefault(("painted", bd["draw"]), PaintedSet(bd["draw"], sc["_set"]))
            g = (sc["ground"] * H) if sc.get("ground") is not None else GROUND.get(sc["_set"].name, 900)
            sc["_ground"] = g
            for a in sc.get("actors", []):
                a["_ground"] = g
            sc["_tracks"] = [(a, actor_track(a, self.s[i], self.e[i])) for a in sc.get("actors", [])]

    def scene_at(self, t):
        for i in range(len(self.scenes)):
            if t < self.end[i]:
                return i
        return len(self.scenes) - 1

    def frac(self, i, f):
        return self.s[i] + f * (self.e[i] - self.s[i])


def cam_for(sc, u, focus):
    z, x, y = _cam(sc, u, focus)
    z = max(1.02, z)
    hw, hh = view_w() / 2 / z, H / 2 / z
    return z, clamp(x, hw, W - hw), clamp(y, hh, H - hh)


def _cam(sc, u, focus):
    fx, fy = focus
    mode = sc.get("camera", "drift")
    if mode == "push_in":
        return lerp(1.04, 1.28, ease_io(u)), lerp(W / 2, fx, ease_io(u)), lerp(H / 2, fy, ease_io(u))
    if mode == "pull_out":
        return lerp(1.3, 1.04, ease_io(u)), lerp(fx, W / 2, ease_io(u)), lerp(fy, H / 2, ease_io(u))
    if mode == "pan_left":
        return 1.14, lerp(fx + 160, fx - 160, ease_io(u)), fy
    if mode == "pan_right":
        return 1.14, lerp(fx - 160, fx + 160, ease_io(u)), fy
    if mode == "tilt_up":
        return lerp(1.16, 1.22, u), fx, lerp(fy + 60, fy - 190, ease_io(u))
    if mode == "static":
        return 1.08, fx, fy
    return lerp(1.06, 1.12, u), fx + 30 * math.sin(u * 2), fy  # drift


def render_scene(c, plan, i, t, st):
    sc = plan.scenes[i]
    s0, s1 = plan.s[i], plan.end[i]
    u = clamp((t - s0 + 0.4) / (s1 - s0 + 0.8))
    name = sc["_set"].name
    focus = sc.get("focus")
    if focus:
        focus = (focus[0] * W, focus[1] * H)
    elif MODE["vertical"] and sc.get("_tracks"):
        # Shorts follow the protagonist (first actor), framed from the knees up a little
        a0, tr0 = sc["_tracks"][0]
        p0 = tr0.at(t)
        focus = (p0["x"], sc["_ground"] + p0.get("yy", 0) - 170)
    else:
        focus = (860, 520) if name == "space" else (W / 2, H / 2)
    zoom, cx, cy = cam_for(sc, u, focus)
    st = dict(st)
    # effects that change state over time
    for fx in sc.get("effects", []):
        at = plan.frac(i, fx.get("at", 0.5))
        if fx["type"] == "darken":
            st["dark"] = max(st.get("dark", 0), fx.get("to", 0.6) * ease((t - at) / 1.8)) if t > at else st.get("dark", 0)
        elif fx["type"] == "shake" and t > at:
            cx += 10 * math.exp(-5 * (t - at)) * math.sin(70 * t)
    if sc.get("space", {}).get("moon_vanish_at") is not None:
        st["moon_vanish"] = plan.frac(i, sc["space"]["moon_vanish_at"])
    tide = sc.get("tide")
    if tide:
        at = plan.frac(i, tide.get("at", 0.3))
        st["tide"] = lerp(tide.get("from", 1.0), tide.get("to", 0.4), ease_io((t - at) / tide.get("dur", 2.6)))
    if sc.get("start_dark"):
        st["dark"] = max(st.get("dark", 0), sc["start_dark"])
    dark = st.get("dark", 0)
    s = sc["_set"]
    s.draw(c, t, st, zoom, cx, cy)
    # props and actors in world space (parallax 1); props marked "front" are drawn over the actors
    c.save(); camera(c, zoom, cx, cy, 1.0)
    draw_props(c, plan, i, t, sc, front=False)
    draw_actors(c, plan, i, t, sc, dark)
    draw_props(c, plan, i, t, sc, front=True)
    c.restore()
    if dark:
        c.set_source_rgba(0.02, 0.03, 0.1, 0.45 * dark); c.paint()
    if not MODE["vertical"]:
        draw_overlays(c, plan, i, t)
    for fx in sc.get("effects", []):
        at = plan.frac(i, fx.get("at", 0.5))
        if fx["type"] == "flash" and at < t < at + 0.8:
            c.set_source_rgba(1, 1, 1, 0.85 * (1 - (t - at) / 0.8)); c.paint()


def draw_props(c, plan, i, t, sc, front):
    for pr in sc.get("props", []):
        if bool(pr.get("front")) != front:
            continue
        at = plan.frac(i, pr.get("at", 0.0))
        if t < at:
            continue
        k = back_out(clamp((t - at) / 0.35))
        px, py = pr.get("x", 0.5) * W, pr.get("y", 0.4) * H
        if pr.get("move_to"):
            mt = plan.frac(i, pr.get("move_at", 0.5))
            mk = ease_io((t - mt) / pr.get("move_dur", 1.2)) if t > mt else 0
            px, py = lerp(px, pr["move_to"][0] * W, mk), lerp(py, pr["move_to"][1] * H, mk)
        if pr.get("float", True):
            py += 8 * math.sin(t * 2 + px)
        if pr.get("vanish_at") is not None:
            vt = plan.frac(i, pr["vanish_at"])
            if t > vt:
                burst(c, px, py, clamp((t - vt) / 1.0))
                k *= 1 - back_out(clamp((t - vt) / 0.3), 2)
        size = pr.get("size", 0.14)
        if pr.get("scale_to") is not None:
            sk = ease_io((t - plan.frac(i, pr.get("scale_at", 0.5))) / pr.get("scale_dur", 0.8))
            k *= lerp(1.0, pr["scale_to"] / max(size, 1e-3), clamp(sk))
        img = prop_image(pr, size * H)
        if img is not None and pr.get("flip"):
            fl = cairo.ImageSurface(cairo.FORMAT_ARGB32, img.get_width(), img.get_height())
            fc = cairo.Context(fl); fc.translate(img.get_width(), 0); fc.scale(-1, 1)
            fc.set_source_surface(img, 0, 0); fc.paint(); img = fl
        if img is not None and MODE["vertical"] and sc.get("_tracks") and size < 0.3:
            # Shorts only show a narrow column around Milo: keep the whole prop inside it
            cx = sc["_tracks"][0][1].at(t)["x"]
            half = view_w() / 2 / 1.12 - img.get_width() * 0.5 - 10
            if half > 0:
                px = clamp(px, cx - half, cx + half)
        if img is not None and k > 0.01:
            from stickman import draw_image
            wob = 0.05 if size < 0.3 else 0.01
            draw_image(c, img, px, py, k, wob * math.sin(t * 1.5 + px))


def draw_actors(c, plan, i, t, sc, dark):
    ground = sc["_ground"]
    order = sorted(sc["_tracks"], key=lambda at: at[0].get("depth", 0))
    in_reactions = bool(sc.get("reactions")) and plan.e[i] < t < plan.end[i] - 0.3
    for a, tr in order:
        p = tr.at(t)
        facing = a.get("facing", 1)
        if p.get("walk"):
            p["walk"] = p["x"] / 38.0
            dx = tr.at(t + 0.1)["x"] - tr.at(t - 0.1)["x"]
            if abs(dx) > 1:  # walkers face the way they walk
                facing = 1 if dx > 0 else -1
        # mouths never move over the narrator, only while bystanders react
        if in_reactions and p.get("mouth") in ("o", "open"):
            p["talk"] = 0.6
        elif not in_reactions:
            p["talk"] = 0.0
        if a.get("act") == "wave" or any(b.get("act") == "wave" for b in a.get("do", [])):
            if abs(p["fa"][0] - 140) < 20:
                p["fa"] = (p["fa"][0], p["fa"][1] + 25 * math.sin(t * 9))
        if a.get("act") == "swim" or any(b.get("act") in ("swim", "swim_to") for b in a.get("do", [])):
            if p["fa"][0] > 80:  # breaststroke
                sw = math.sin(t * 6)
                p["fa"] = (p["fa"][0] + 25 * sw, p["fa"][1]); p["ba"] = (p["ba"][0] - 25 * sw, p["ba"][1])
        look = plan.cast.get(a.get("id", "A"), DEFAULT_CAST["A"])
        sz = p.get("sz", 1.0)
        if sz < 0.02:
            continue
        yy = p.get("yy", 0.0)
        if yy < -5 or a.get("y") is not None:  # off the ground: gentle bob (and no shadow)
            yy += 10 * math.sin(t * 2.2 + p["x"] * 0.01)
        air = yy < -5 or a.get("y") is not None
        draw_actor(c, p["x"], ground + yy + a.get("dy", 0), a.get("scale", 1.35) * sz, p, t, look,
                   lit=1 - 0.45 * dark, facing=facing, seed=sum(map(ord, a.get("id", "A"))) % 7, shadow=not air)


def draw_overlays(c, plan, i, t):
    sc = plan.scenes[i]
    s1 = plan.end[i]
    for ov in sc.get("overlays", []):
        at = plan.frac(i, ov.get("at", 0.2))
        until = plan.frac(i, ov["until"]) if ov.get("until") is not None else s1 - 0.2
        k = clamp((t - at) / 0.45) * clamp((until - t) / 0.3)
        typ = ov.get("type")
        if typ == "pill":
            pill(c, W / 2, ov.get("y", 0.08) * H, ov.get("title", "").upper(), ov.get("value", ""), k)
        elif typ == "counter":
            kv = (t - at - 0.3) / ov.get("dur", 2.4)
            counter(c, W / 2, ov.get("y", 0.08) * H, ov.get("title", "").upper(), ov.get("from", 0), ov.get("to", 100),
                    k, kv, ov.get("prefix", ""), ov.get("suffix", ""), ov.get("decimals", 0))
        elif typ == "tag":
            tag(c, ov.get("x", 0.5) * W, ov.get("y", 0.1) * H, ov.get("text", "").upper(), k)
        elif typ == "title":
            title_card(c, ov.get("text", ""), k, ov.get("sub", ""))
        elif typ == "bars":
            bars(c, ov.get("title", ""), ov.get("items", []), k)
        elif typ == "source":
            caption(c, ov.get("text", "") if k > 0.5 else "")


def word_times(plan):
    """Approximate per-word timing inside each scene's narration (weighted by word length)."""
    out = []
    for i, sc in enumerate(plan.scenes):
        words = sc["say"].split()
        wts = [len(w) + 2 for w in words]
        tot = sum(wts) or 1
        t = plan.s[i]
        span = plan.e[i] - plan.s[i]
        for w, k in zip(words, wts):
            d = span * k / tot
            out.append((i, w, t, t + d)); t += d
    return out


def short_captions(c, plan, t):
    """Big word-by-word captions for Shorts: groups of up to 3 words, the spoken word in yellow."""
    wt = plan._words
    cur = next((j for j, (_, _, a, b) in enumerate(wt) if a <= t < b), None)
    if cur is None:
        return
    i = wt[cur][0]
    same = [j for j, w in enumerate(wt) if w[0] == i]
    pos = same.index(cur)
    g0 = (pos // 3) * 3
    group = same[g0:g0 + 3]
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    size = 84
    c.set_font_size(size)
    txts = [wt[j][1].upper() for j in group]
    space = c.text_extents(" ")[4]
    widths = [c.text_extents(x)[4] for x in txts]
    total = sum(widths) + space * (len(txts) - 1)
    if total > SW - 100:
        size = size * (SW - 100) / total; c.set_font_size(size)
        widths = [c.text_extents(x)[4] for x in txts]; space = c.text_extents(" ")[4]
        total = sum(widths) + space * (len(txts) - 1)
    pop = back_out(clamp((t - wt[group[0]][2]) / 0.15))
    c.save(); c.translate(SW / 2, 1490); c.scale(pop, pop)
    x = -total / 2
    for j, txt, w in zip(group, txts, widths):
        c.new_path(); c.move_to(x, 0); c.text_path(txt)
        c.set_source_rgba(0.04, 0.04, 0.1, 1); c.set_line_width(16); c.set_line_join(cairo.LINE_JOIN_ROUND)
        c.stroke_preserve()
        c.set_source_rgba(*(hexc("ffd23f") if j == cur else (1, 1, 1, 1))); c.fill()
        x += w + space
    c.restore()


_emoji_cache = {}


def prop_image(pr, px):
    """A drawn illustration when the script describes one ("draw"), otherwise / as fallback the emoji."""
    if pr.get("draw"):
        from illustrate import illustration
        img = illustration(pr["draw"], px * 1.15)
        if img is not None:
            return img
    return P_emoji(pr.get("emoji", "❓"), px)


def P_emoji(ch, px):
    from stickman import safe_emoji
    return safe_emoji(ch, int(px))


def transition_needed(a, b):
    return True  # every scene change blends; a change of set also zooms


def same_set(a, b):
    return a["_set"] is b["_set"]


def render(plan, out_mp4, limit=None):
    vert = MODE["vertical"]
    fw, fh = (SW, SH) if vert else (W, H)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, fw, fh); c = cairo.Context(surf)
    if vert:
        plan._words = word_times(plan)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
                           "-s", f"{fw}x{fh}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
                           "-crf", "19", "-pix_fmt", "yuv420p", str(out_mp4)], stdin=subprocess.PIPE)
    total = min(plan.total, limit) if limit else plan.total
    n = int(math.ceil(total * FPS))
    for f in range(n):
        t = f / FPS
        c.set_operator(cairo.OPERATOR_SOURCE); c.set_source_rgb(0, 0, 0); c.paint()
        c.set_operator(cairo.OPERATOR_OVER)
        i = plan.scene_at(t)
        st = {}
        if vert and t < THUMB_T and getattr(plan, "_thumb", None) is not None:
            c.set_source_surface(plan._thumb, 0, 0); c.paint()
            surf.flush(); ff.stdin.write(bytes(surf.get_data()))
            continue
        if vert:  # the 16:9 world, scaled up, centred column
            c.save(); c.scale(VS, VS); c.translate(-(W - view_w()) / 2, 0)
        if i > 0 and transition_needed(plan.scenes[i - 1], plan.scenes[i]) and t < plan.end[i - 1] + 0.2:
            k = ease_io((t - plan.end[i - 1] + 0.2) / 0.4)
            c.push_group(); render_scene(c, plan, i - 1, t, st); c.pop_group_to_source(); c.paint()
            z = 1.0 if same_set(plan.scenes[i - 1], plan.scenes[i]) else 1.12 - 0.12 * k
            c.push_group(); c.translate(W / 2, H / 2); c.scale(z, z); c.translate(-W / 2, -H / 2)
            render_scene(c, plan, i, t, st); c.pop_group_to_source(); c.paint_with_alpha(k)
        elif (i + 1 < len(plan.scenes) and transition_needed(plan.scenes[i], plan.scenes[i + 1])
              and t > plan.end[i] - 0.2):
            k = ease_io((t - plan.end[i] + 0.2) / 0.4)
            c.push_group(); render_scene(c, plan, i, t, st); c.pop_group_to_source(); c.paint()
            z = 1.0 if same_set(plan.scenes[i], plan.scenes[i + 1]) else 1.12 - 0.12 * k
            c.push_group(); c.translate(W / 2, H / 2); c.scale(z, z); c.translate(-W / 2, -H / 2)
            render_scene(c, plan, i + 1, t, st); c.pop_group_to_source(); c.paint_with_alpha(k)
        else:
            render_scene(c, plan, i, t, st)
        if vert:
            c.restore()
            c.save(); c.translate(SW / 2, 170); c.scale(0.98, 0.98); c.translate(-W / 2, 0)
            draw_overlays(c, plan, i, t)
            c.restore()
            g = cairo.LinearGradient(0, 0, 0, SH)  # soft top/bottom shade so captions and UI read
            g.add_color_stop_rgba(0, 0, 0, 0, 0.25); g.add_color_stop_rgba(0.2, 0, 0, 0, 0)
            g.add_color_stop_rgba(0.8, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0, 0.3)
            c.set_source(g); c.paint()
            short_captions(c, plan, t)
        else:
            vignette(c, 0.4)
            if t < 0.8:
                c.set_source_rgba(0, 0, 0, 1 - t / 0.8); c.paint()
            if t > plan.total - 1.2:
                c.set_source_rgba(0, 0, 0, clamp((t - (plan.total - 1.2)) / 1.2)); c.paint()
        surf.flush()
        ff.stdin.write(bytes(surf.get_data()))
        if f % (FPS * 30) == 0:
            print(f"  frame {f}/{n} ({t:.0f}s)", flush=True)
    ff.stdin.close(); ff.wait()


# ================================================================= sound
def sfx_track(plan):
    from scipy.signal import lfilter
    n = int(plan.total * SR) + SR
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(1)

    def add(sig, at, gain=1.0):
        i = int(max(0, at) * SR); j = min(n, i + len(sig))
        if i < n:
            out[i:j] += gain * sig[: j - i]

    def lp(x, k):
        return lfilter([k], [1, -(1 - k)], x).astype(np.float32)

    def env(m, a, d):
        e = np.ones(m, np.float32); ai, di = int(a * SR), int(d * SR)
        e[:ai] = np.linspace(0, 1, ai); e[-di:] *= np.linspace(1, 0, di)
        return e

    def whoosh(d=0.6):
        m = int(d * SR); nz = rng.standard_normal(m).astype(np.float32)
        return lp(nz, 0.12) * np.hanning(m).astype(np.float32) * 1.4

    def boom(d=1.8):
        m = int(d * SR); tt = np.arange(m) / SR
        f = 70 * np.exp(-tt * 1.2) + 32
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 2.2)).astype(np.float32)

    def sparkle(d=1.2):
        m = int(d * SR); tt = np.arange(m) / SR; y = np.zeros(m, np.float32)
        for i, f in enumerate([1760, 2349, 2637, 3136, 3520, 4186]):
            st = int(i * 0.06 * SR)
            y[st:] += 0.15 * np.sin(2 * np.pi * f * tt[: m - st]) * np.exp(-tt[: m - st] * 5)
        return y

    def pop():
        m = int(0.12 * SR); tt = np.arange(m) / SR
        return (np.sin(2 * np.pi * (600 - 3000 * tt) * tt) * np.exp(-tt * 40)).astype(np.float32)

    def tick():
        m = int(0.03 * SR); tt = np.arange(m) / SR
        return (np.sin(2 * np.pi * 2200 * tt) * np.exp(-tt * 200)).astype(np.float32)

    def bed(kind, d):
        m = int(d * SR); tt = np.arange(m) / SR
        if kind == "space":
            y = 0.35 * np.sin(2 * np.pi * 55 * tt) + 0.25 * np.sin(2 * np.pi * 82.4 * tt + np.sin(tt * 0.5))
            y *= 0.6 + 0.4 * np.sin(tt * 0.7); g = 0.45
        elif kind == "night":
            y = 0.12 * np.sin(2 * np.pi * 4300 * tt) * (np.sin(2 * np.pi * 30 * tt) > 0.3) * (np.sin(2 * np.pi * 1.4 * tt) > 0.6); g = 0.6
        elif kind in ("beach", "underwater"):
            y = lp(rng.standard_normal(m).astype(np.float32), 0.03) * 3
            y *= 0.35 + 0.65 * (0.5 + 0.5 * np.sin(2 * np.pi * tt / 5.5)) ** 2; g = 0.7 if kind == "beach" else 0.4
        elif kind == "day":  # distant city / birds
            y = lp(rng.standard_normal(m).astype(np.float32), 0.01) * 2
            for k in range(int(d / 2.3)):
                st = int((k * 2.3 + rng.uniform(0, 1.5)) * SR); L = int(0.12 * SR)
                if st + L < m:
                    tl = np.arange(L) / SR
                    y[st:st + L] += 0.15 * np.sin(2 * np.pi * (3000 + 1500 * np.sin(tl * 60)) * tl) * np.hanning(L)
            g = 0.5
        elif kind == "desert":
            y = lp(rng.standard_normal(m).astype(np.float32), 0.02) * 2 * (0.5 + 0.5 * np.sin(tt * 0.6)); g = 0.5
        else:
            y = np.zeros(m); g = 0
        return (y * env(m, 0.6, 0.6) * g).astype(np.float32)

    # ambience per scene
    for i, sc in enumerate(plan.scenes):
        name, tm = sc["_set"].name, sc["_set"].time
        kind = "space" if name == "space" else "beach" if name == "beach" else "underwater" if name == "underwater" \
            else "desert" if name == "desert" else "night" if tm == "night" and name in ("street", "forest") else \
            "day" if name in ("street", "forest") else None
        if kind:
            a = plan.s[i] - (0.4 if i else 0.8)
            add(bed(kind, plan.end[i] - a + 0.4), a, 1.0)
        if i > 0 and not same_set(plan.scenes[i - 1], sc):
            add(whoosh(), plan.end[i - 1] - 0.35, 0.5)
        for pr in sc.get("props", []):
            add(pop(), plan.frac(i, pr.get("at", 0)), 0.25)
            if pr.get("vanish_at") is not None:
                add(sparkle(), plan.frac(i, pr["vanish_at"]) - 0.4, 0.5); add(boom(), plan.frac(i, pr["vanish_at"]), 0.6)
        for ov in sc.get("overlays", []):
            at = plan.frac(i, ov.get("at", 0.2))
            add(pop(), at, 0.3)
            if ov.get("type") == "counter":
                d = ov.get("dur", 2.4)
                for k in range(30):
                    add(tick(), at + 0.3 + k * d / 30, 0.2)
        for fx in sc.get("effects", []):
            at = plan.frac(i, fx.get("at", 0.5))
            if fx["type"] in ("flash", "shake"):
                add(boom(), at, 0.6)
            if fx["type"] == "flash":
                add(sparkle(1.6), at, 0.5)
        if sc.get("space", {}).get("moon_vanish_at") is not None:
            va = plan.frac(i, sc["space"]["moon_vanish_at"])
            add(sparkle(), va - 0.55, 0.6); add(boom(), va, 0.8); add(sparkle(1.6), va + 0.05, 0.5)
    return out


def write_wav(path, x):
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


async def tts(text, voice, path, rate):
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate=rate)
    await com.save(str(path))


def duration(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                 "default=nw=1:nk=1", str(path)], capture_output=True, text=True).stdout)


def voices(spec, work, local=False):
    """Narration per scene -> durations; with local=True fake durations (no network)."""
    durs, clips = [], []
    for i, sc in enumerate(spec["scenes"]):
        if local:
            durs.append(len(sc["say"].split()) * 0.36)
            continue
        p = work / f"v{i:03d}.mp3"
        for attempt in range(4):
            try:
                v = VOICE if attempt < 2 else VOICE.replace("Neural", "MultilingualNeural")
                asyncio.run(tts(sc["say"], v, p, VOICE_RATE)); break
            except Exception as e:
                print(f"voice retry {attempt + 1}: {e}")
                if attempt == 3:
                    raise
        durs.append(max(0.5, duration(p) - 0.12)); clips.append(p)
        rlen = 0.0
        for j, r in enumerate(sc.get("reactions", [])):
            rp = work / f"r{i:03d}_{j}.mp3"
            try:
                asyncio.run(tts(r["text"], r.get("voice", "en-US-AnaNeural"), rp, "+10%"))
                r["_clip"], r["_dur"] = str(rp), duration(rp)
                rlen += r["_dur"] + 0.1
            except Exception as e:
                print("reaction skipped:", e)
        if rlen:  # the narrator waits until the bystanders have finished
            sc["pause"] = max(float(sc.get("pause", 0.35)), rlen + 0.5)
    return durs, clips


def mix_audio(plan, clips, work, music):
    inputs, parts, k = [], [], 0
    for i, p in enumerate(clips):
        inputs += ["-i", str(p)]
        ms = int(plan.s[i] * 1000)
        parts.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=mono,adelay={ms}|{ms}[c{k}]"); k += 1
    for i, sc in enumerate(plan.scenes):  # reactions in the pause after the scene
        at = plan.e[i] + 0.15
        for r in sc.get("reactions", []):
            if not r.get("_clip"):
                continue
            inputs += ["-i", r["_clip"]]
            ms = int(at * 1000)
            parts.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=mono,volume=0.8,adelay={ms}|{ms}[c{k}]"); k += 1
            at += r["_dur"] + 0.1
    # mix in groups to keep the ffmpeg graph small
    voice = work / "voice.wav"
    fc = ";".join(parts) + ";" + "".join(f"[c{j}]" for j in range(k)) + f"amix=inputs={k}:normalize=0:duration=longest[v]"
    script = work / "voice_graph.txt"; script.write_text(fc)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex_script", str(script), "-map", "[v]",
                    "-t", f"{plan.total:.2f}", str(voice)], check=True)
    write_wav(work / "sfx.wav", sfx_track(plan) * 0.3)
    import bot
    gap = bot.MUSIC_GAP
    fade = (f"afade=t=in:d=0.3,afade=t=out:st={plan.total - 1:.2f}:d=1[mu];" if MODE["vertical"] else
            f"afade=t=in:d=2,afade=t=out:st={plan.total - 3:.2f}:d=3[mu];")
    af = ("[1:a]aresample=48000,aformat=channel_layouts=stereo,highpass=f=80,equalizer=f=3500:t=q:w=1:g=3,"
          "acompressor=threshold=0.08:ratio=4:attack=5:release=120:makeup=2,loudnorm=I=-16:TP=-1.5:LRA=7,"
          "aresample=48000,asplit=2[vo1][vo2];"
          f"[2:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I={-16 - gap}:TP=-8:LRA=7,aresample=48000,"
          + fade +
          "[mu][vo2]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=400[mud];"
          "[3:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.45[fx];"
          "[vo1][mud][fx]amix=inputs=3:duration=first:normalize=0,volume=2dB,alimiter=limit=0.95[a]")
    return voice, af


# ============================================================= thumbnail
def make_thumbnail(spec, path):
    th = spec.get("thumbnail", {})
    surf = surface(); c = cairo.Context(surf)
    sname, tm = th.get("set", "space"), th.get("time", "night")
    opts = dict(th.get("space", {})); opts.setdefault("moon", th.get("moon", True))
    if sname == "space":  # planet low in the corner, leaving room for the words
        opts.setdefault("earth_x", 430); opts.setdefault("earth_y", 900); opts.setdefault("earth_r", 430)
        opts["moon"] = False if th.get("missing") else opts["moon"]
    s = Set(sname if sname in SETS else "space", tm if tm in TIMES else "night", opts)
    s.draw(c, 3.0, {}, 1.02, W / 2, H / 2)
    c.set_source_rgba(0, 0, 0, 0.18); c.paint()
    ex, ey = th.get("focus_x", 0.655) * W, th.get("focus_y", 0.28) * H
    em = th.get("emoji")
    if th.get("missing"):  # dashed ghost of something that is gone
        c.set_source_rgba(1, 1, 1, 0.92); c.set_line_width(10); c.set_dash([28, 18])
        c.arc(ex, ey, 140, 0, 2 * math.pi); c.stroke(); c.set_dash([])
        text_center(c, "?", ex, ey + 66, 200, (1, 1, 1, 0.95))
    elif em or th.get("draw"):
        glow(c, ex, ey, 300, (1, 1, 1), 0.3)
        img = prop_image({"emoji": em, "draw": th.get("draw")}, 380) if th.get("draw") else P_emoji(em, 300)
        if img is not None:
            from stickman import draw_image
            draw_image(c, img, ex, ey, 1.0, -0.06)
    c.set_source_rgba(*hexc("ff3b3b")); c.set_line_width(22); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(ex - 375, ey + 260); c.curve_to(ex - 295, ey + 120, ex - 215, ey + 80, ex - 155, ey + 60); c.stroke()
    c.move_to(ex - 120, ey + 45); c.line_to(ex - 195, ey + 30); c.line_to(ex - 165, ey + 110); c.close_path(); c.fill()
    expr = ACTIONS.get(th.get("expression", "gasp"), ACTIONS["gasp"])
    p = pose(**dict(expr, look=(0.6, -1), eyes=1.6, brows=1.0))
    who = spec.get("cast", {}).get(th.get("actor", "A"), DEFAULT_CAST.get(th.get("actor", "A"), DEFAULT_CAST["A"]))
    draw_actor(c, 1620, 1330, 2.7, p, 0.5, who, facing=-1, seed=1)
    outlined_text(c, th.get("line1", "").upper(), 70, 190, 150, (1, 1, 1, 1))
    outlined_text(c, th.get("line2", "").upper(), 70, 360, 170, hexc("ffd23f"))
    vignette(c, 0.35)
    surf.flush()
    from PIL import Image
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    Image.fromarray(buf[:, :, [2, 1, 0]].copy(), "RGB").resize((1280, 720), Image.LANCZOS).save(path, quality=92)
    return path


# ================================================================= build
def build(spec, work, music=None, local=False, limit=None):
    work.mkdir(parents=True, exist_ok=True)
    durs, clips = voices(spec, work, local)
    plan = Plan(spec, durs)
    print(f"{len(spec['scenes'])} scenes, {plan.total:.1f}s")
    video = work / "video.mp4"
    render(plan, video, limit)
    thumb = make_thumbnail(spec, work / "thumbnail.jpg")
    final = work / "final.mp4"
    if local:
        write_wav(work / "sfx.wav", sfx_track(plan) * 0.3)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(work / "sfx.wav"),
                        "-c:v", "copy", "-c:a", "aac", "-shortest", str(final)], check=True)
        return final, thumb, plan
    voice, af = mix_audio(plan, clips, work, music)
    total = min(plan.total, limit) if limit else plan.total
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(voice),
                    "-stream_loop", "-1", "-i", str(music), "-i", str(work / "sfx.wav"), "-filter_complex", af,
                    "-map", "0:v", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-movflags", "+faststart", str(final)], check=True)
    return final, thumb, plan


THUMB_T = 0.3   # Shorts open on the thumbnail card for this long, so YouTube's frame picker finds it too


def _short_hook_lines(spec):
    th = spec.get("thumbnail") or {}
    if th.get("line1"):
        return [th["line1"].upper()] + ([th["line2"].upper()] if th.get("line2") else [])
    import re
    t = re.sub(r"[^\w\s',.!?%-]", "", spec.get("title", "")).strip().upper()
    words, lines, cur = t.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > 13 and cur:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def _short_subject_emoji(spec):
    th = spec.get("thumbnail") or {}
    if th.get("emoji"):
        return th["emoji"]
    for sc in spec.get("scenes", []):
        for pr in sc.get("props", []):
            if pr.get("emoji") and pr["emoji"] not in ("✨", "💡", "❓", "❗"):
                return pr["emoji"]
    return None


def short_thumbnail(spec, plan):
    """Vertical hook card: scene-1 set, huge subject emoji, Milo reacting big, bold 2-4 line hook."""
    th = spec.get("thumbnail") or {}
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, SW, SH); c = cairo.Context(surf)
    sc0 = next((sc for sc in plan.scenes if sc["_set"].name not in ("space", "underwater")), plan.scenes[0])
    c.save(); c.scale(VS, VS); c.translate(-(W - view_w()) / 2, 0)
    sc0["_set"].draw(c, 2.0, {}, 1.12, W / 2, H / 2 - 40)
    c.restore()
    c.set_source_rgba(0.02, 0.03, 0.12, 0.35); c.paint()
    g = cairo.RadialGradient(SW / 2, 900, 50, SW / 2, 900, 700)
    g.add_color_stop_rgba(0, 1, 0.92, 0.55, 0.55); g.add_color_stop_rgba(1, 1, 0.9, 0.5, 0)
    c.set_source(g); c.paint()
    em = _short_subject_emoji(spec)
    if em or th.get("draw"):
        img = prop_image({"emoji": em, "draw": th.get("draw")}, 470)
        if img is not None:
            from stickman import draw_image
            draw_image(c, img, SW / 2 + 150, 860, 1.0, 0.08)
    expr = ACTIONS.get(th.get("expression", "shock"), ACTIONS["shock"])
    p = pose(**dict(expr, look=(0.7, -0.8), eyes=1.55, brows=1.0))
    if "mouth" not in th:
        p["mouth"] = "scream" if th.get("expression", "shock") in ("shock", "scream", "scared") else p.get("mouth", "open")
    draw_milo(c, SW / 2 - 170, SH + 330, 3.6, p, 0.5, facing=1, seed=1)
    lines = _short_hook_lines(spec)
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    size = 150 if len(lines) <= 2 else (118 if len(lines) <= 4 else 96)
    y = 250
    for k, ln in enumerate(lines):
        c.set_font_size(size)
        tw = c.text_extents(ln)[4]
        sz = size * min(1.0, (SW - 90) / max(tw, 1))
        c.set_font_size(sz); tw = c.text_extents(ln)[4]
        c.save(); c.translate(SW / 2 - tw / 2, y); c.rotate(-0.03)
        c.new_path(); c.move_to(8, 10); c.text_path(ln); c.set_source_rgba(0, 0, 0, 0.5); c.fill()
        c.new_path(); c.move_to(0, 0); c.text_path(ln)
        c.set_source_rgba(0.05, 0.05, 0.12, 1); c.set_line_width(22); c.set_line_join(cairo.LINE_JOIN_ROUND)
        c.stroke_preserve()
        last = k == len(lines) - 1
        c.set_source_rgba(*(hexc("ffd23f") if last else (1, 1, 1, 1))); c.fill()
        c.restore()
        y += sz * 1.08
    surf.flush()
    return surf


def save_jpg(surf, path, size=None):
    from PIL import Image
    w, h = surf.get_width(), surf.get_height()
    buf = np.ndarray((h, w, 4), np.uint8, surf.get_data())
    im = Image.fromarray(buf[:, :, [2, 1, 0]].copy(), "RGB")
    if size:
        im = im.resize(size, Image.LANCZOS)
    im.save(path, quality=92)
    return path


def build_short(spec, work, music=None, local=False):
    """A Milo Short (format "milo"): same scenes/actors/props as long.json, rendered 1080x1920
    with big captions. Returns (final_mp4, seconds)."""
    MODE["vertical"] = True
    try:
        work.mkdir(parents=True, exist_ok=True)
        durs, clips = voices(spec, work, local)
        plan = Plan(spec, durs)
        print(f"short: {len(spec['scenes'])} scenes, {plan.total:.1f}s")
        plan._thumb = short_thumbnail(spec, plan)
        save_jpg(plan._thumb, work / "thumb.jpg")
        video = work / "video.mp4"
        render(plan, video)
        final = work / "final.mp4"
        if local or music is None:
            write_wav(work / "sfx.wav", sfx_track(plan) * 0.3)
            if local:
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(work / "sfx.wav"),
                                "-c:v", "copy", "-c:a", "aac", "-shortest", str(final)], check=True)
                return final, plan.total
        if music is None:  # no music available: voice + sfx only
            music = work / "silence.wav"
            write_wav(music, np.zeros(SR * 2, np.float32))
        voice, af = mix_audio(plan, clips, work, music)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(voice),
                        "-stream_loop", "-1", "-i", str(music), "-i", str(work / "sfx.wav"), "-filter_complex", af,
                        "-map", "0:v", "-map", "[a]", "-t", f"{plan.total:.2f}", "-c:v", "copy", "-c:a", "aac",
                        "-b:a", "192k", "-movflags", "+faststart", str(final)], check=True)
        return final, plan.total
    finally:
        MODE["vertical"] = False


def process_drive():
    import bot
    from googleapiclient.http import MediaFileUpload
    drive, youtube = bot.google_services()
    _ = (drive, youtube)
    root = os.environ["DRIVE_FOLDER_ID"]
    long_root = bot.drive_child_folder(drive, root, "Long")
    pending = bot.drive_child_folder(drive, long_root, "Pending")
    published = bot.drive_child_folder(drive, long_root, "Published")
    inst = bot.drive_child_folder(drive, bot.drive_child_folder(drive, root, "Music"), "Instrumental")
    tracks = [f for f in bot.drive_list(drive, inst) if f["name"].lower().endswith(".mp3")]
    bot.redo_published(drive, youtube, pending, published)  # REDO.txt in a Published folder = rebuild it
    folders = sorted(bot.drive_list(drive, pending, "mimeType = 'application/vnd.google-apps.folder'"), key=lambda f: f["name"])
    folders = [f for f in folders if not f["name"].startswith("replaced ")]
    for folder in folders[:2]:  # at most one long video per run (the loop skips folders still waiting)
        files = bot.drive_list(drive, folder["id"])
        names = {f["name"].lower() for f in files}
        if "error.txt" in names:
            print(f"[{folder['name']}] has ERROR.txt, skipping"); continue
        if "predraw.txt" in names:
            print(f"[{folder['name']}] waiting for its drawings (PREDRAW.txt)"); continue
        spec_f = next((f for f in files if f["name"].lower() == "long.json"), None)
        if not spec_f:
            print(f"[{folder['name']}] no long.json yet"); continue
        work = Path(tempfile.mkdtemp())
        try:
            bot.drive_download(drive, spec_f, work / "long.json")
            spec = json.loads((work / "long.json").read_text(encoding="utf-8"))
            if spec.get("from_repo"):  # a pointer to a script kept in this repository
                spec = json.loads((Path(__file__).parent / spec["from_repo"]).read_text(encoding="utf-8"))
            pick = random.choice(tracks)
            music = work / "music.mp3"
            bot.drive_download(drive, pick, music)
            print(f"[{folder['name']}] rendering, music {pick['name']}")
            final, thumb, plan = build(spec, work, music)

            def retry(fn, what):
                # connections opened before a long render go stale: reconnect and retry
                nonlocal drive, youtube
                for attempt in range(4):
                    try:
                        return fn()
                    except Exception as e:
                        print(f"{what} failed (attempt {attempt + 1}/4): {str(e)[:150]}")
                        if attempt == 3:
                            raise
                        import time
                        time.sleep(10 * (attempt + 1))
                        drive, youtube = bot.google_services()
            drive, youtube = bot.google_services()
            sheet = work / "preview.jpg"   # 12 frames for a quick review in Drive
            try:
                import subprocess
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(final), "-vf",
                                f"fps=12/{max(plan.total, 1):.2f},scale=480:-1,tile=4x3", "-frames:v", "1",
                                "-q:v", "4", str(sheet)], check=True)
            except Exception as e:
                print(f"preview sheet failed: {e}")
            for old in drive.files().list(q=f"'{folder['id']}' in parents and trashed=false and "
                                            "(name='final.mp4' or name='thumbnail.jpg' or name='preview.jpg')",
                                          fields="files(id)").execute().get("files", []):
                drive.files().delete(fileId=old["id"]).execute()   # replaced by this render
            ups = [(final, "video/mp4"), (thumb, "image/jpeg")] + ([(sheet, "image/jpeg")] if sheet.exists() else [])
            for f, mime in ups:
                retry(lambda: drive.files().create(body={"name": f.name, "parents": [folder["id"]]},
                                                   media_body=MediaFileUpload(str(f), mimetype=mime, resumable=True)).execute(),
                      f"Drive upload of {f.name}")
            meta = dict(spec, format="longform")
            vid, at = retry(lambda: bot.youtube_upload(youtube, final, meta), "YouTube upload")
            ok = retry(lambda: bot.youtube_thumbnail(youtube, vid, thumb), "thumbnail")
            url = f"https://youtube.com/watch?v={vid}"
            bot.drive_write_text(drive, folder["id"], "published.txt",
                                 f"{url}\nScheduled for: {at or 'now'}\nThumbnail set: {ok}\nLength: {plan.total:.0f}s\n")
            drive.files().update(fileId=folder["id"], addParents=published, removeParents=pending,
                                 supportsAllDrives=True).execute()
            print(f"[{folder['name']}] uploaded {url} (publish at {at})")
        except Exception as e:
            traceback.print_exc(file=sys.stdout)
            drive, youtube = bot.google_services()
            bot.drive_write_text(drive, folder["id"], "ERROR.txt",
                                 f"{dt.datetime.now().isoformat()}\n{e}\n\nFix and delete this file to retry.")
        break  # one long video per run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", nargs=2, metavar=("LONG_JSON", "OUT_DIR"))
    ap.add_argument("--seconds", type=float, help="render only the first N seconds (tests)")
    ap.add_argument("--short", nargs=2, metavar=("SHORT_JSON", "OUT_DIR"), help="render a Milo Short locally")
    a = ap.parse_args()
    if a.short:
        spec = json.loads(Path(a.short[0]).read_text(encoding="utf-8"))
        print("wrote", build_short(spec, Path(a.short[1]), local=True))
        return
    if a.local:
        spec = json.loads(Path(a.local[0]).read_text(encoding="utf-8"))
        final, thumb, plan = build(spec, Path(a.local[1]), local=True, limit=a.seconds)
        print("wrote", final, thumb)
        return
    import bot
    log = io.StringIO()

    class Tee:
        def __init__(self, *streams):
            self.streams = streams

        def write(self, data):
            for s in self.streams:
                s.write(data)
            return len(data)

        def flush(self):
            for s in self.streams:
                s.flush()
    sys.stdout = Tee(sys.__stdout__, log)
    try:
        process_drive()
    finally:
        sys.stdout = sys.__stdout__
        bot.save_run_log("[LONG-FORM]\n" + log.getvalue())


if __name__ == "__main__":
    main()
