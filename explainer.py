#!/usr/bin/env python3
"""
Dark infographic "explainer" renderer for Strange Spoon (format: "explainer").

short.json:
{
  "format": "explainer",
  "label": "THE LEAP YEAR",                       # small orange series label
  "question": "Why does February get a 29th day?", # stays on screen the whole video
  "scenes": [
    {"say": "Every four years, February gets an extra day.",
     "elements": [ {"type": "big", "value": "29", "label": "February", "color": "yellow"},
                   {"type": "emoji", "emoji": "📅", "x": 0.75, "y": 0.25, "size": 0.16, "at": 0.4} ]},
    ...
  ],
  "cta": "Would you have noticed? Comment below"   # optional pill at the end
}

Element coordinates: x = fraction of the width, y = fraction of the stage (0 = top, 1 = bottom of
the picture area). "at" = when it appears, as a fraction of its scene. Colours: white, yellow,
orange, green, blue, pink, red, muted.
"""
import math
import random
import re
import subprocess

import cairocffi as cairo

import stickman as sm

W, H, FPS = 1080, 1920, 30
STAGE_TOP, STAGE_BOT = 430, 1250
FONT = "Poppins"
TRANS = 0.32

COL = {
    "white": (0.96, 0.97, 0.98), "muted": (0.55, 0.6, 0.68), "yellow": (1.0, 0.82, 0.25),
    "orange": (1.0, 0.62, 0.11), "green": (0.18, 0.9, 0.65), "blue": (0.3, 0.79, 0.94),
    "pink": (1.0, 0.31, 0.55), "red": (1.0, 0.33, 0.33), "dark": (0.07, 0.1, 0.17),
    "card": (0.11, 0.15, 0.24),
}
BG_TOP, BG_BOT = (0.06, 0.09, 0.16), (0.03, 0.05, 0.1)


def C(name, default="white"):
    if isinstance(name, (list, tuple)):
        return tuple(name)
    return COL.get(name or default, COL[default])


# ----------------------------------------------------------------- helpers
def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def smooth(t):
    t = clamp(t)
    return t * t * t * (t * (t * 6 - 15) + 10)


def back(t, s=1.4):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def lerp(a, b, t):
    return a + (b - a) * t


def SX(x):
    return x * W


def SY(y):
    return STAGE_TOP + y * (STAGE_BOT - STAGE_TOP)


def font(ctx, size, bold=True):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL,
                         cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)


def text_w(ctx, s):
    return ctx.text_extents(s)[4]


EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]+")
ARROWS = {"→": "->", "←": "<-", "×": "x", "✓": "", "✗": ""}


def text(ctx, s, x, y, size, color, bold=True, align="center", alpha=1.0, max_w=None, spacing=0.0):
    s = str(s)
    for a, b in ARROWS.items():
        s = s.replace(a, b)
    emo = EMOJI_RE.findall(s)
    if emo:
        s = EMOJI_RE.sub("", s).strip()
        w = text(ctx, s, x - size * 0.6, y, size, color, bold, align, alpha, max_w, spacing)
        img = sm.safe_emoji(emo[0], size * 1.1, sticker=False)
        if img is not None and alpha > 0.02:
            ex = (x - size * 0.6 + w / 2 + size * 0.75) if align == "center" else x + w + size * 0.75
            sm.draw_image(ctx, img, ex, y - size * 0.35, 1.0)
        return w + size * 1.2
    font(ctx, size, bold)
    if max_w:
        while text_w(ctx, s) + spacing * len(s) > max_w and size > 18:
            size *= 0.94
            font(ctx, size, bold)
    w = text_w(ctx, s) + spacing * max(0, len(s) - 1)
    x0 = x - w / 2 if align == "center" else (x - w if align == "right" else x)
    ctx.set_source_rgba(*color, alpha)
    if spacing:
        cx = x0
        for ch in s:
            ctx.move_to(cx, y)
            ctx.show_text(ch)
            cx += text_w(ctx, ch) + spacing
    else:
        ctx.move_to(x0, y)
        ctx.show_text(s)
    return w


def wrap(ctx, s, size, max_w, bold=True):
    font(ctx, size, bold)
    lines, cur = [], ""
    for word in s.split():
        cand = f"{cur} {word}".strip()
        if cur and text_w(ctx, cand) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def glow(ctx, x, y, r, color, alpha=0.35):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *color, alpha)
    g.add_color_stop_rgba(1, *color, 0)
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.fill()


def num_parts(value):
    """'1,335 km' -> (1335.0, '', ' km', has_comma, decimals)"""
    m = re.search(r"-?[\d,]*\.?\d+", str(value))
    if not m:
        return None
    raw = m.group(0)
    dec = len(raw.split(".")[1]) if "." in raw else 0
    return float(raw.replace(",", "")), str(value)[: m.start()], str(value)[m.end():], "," in raw, dec


def fmt_num(v, comma, dec):
    s = f"{v:,.{dec}f}" if comma else f"{v:.{dec}f}"
    return s


# ---------------------------------------------------------------- background
class Background:
    def __init__(self, seed=3):
        r = random.Random(seed)
        self.dust = [(r.uniform(0, W), r.uniform(0, H), r.uniform(1, 3.2), r.uniform(0.05, 0.25),
                      r.uniform(-6, 6), r.uniform(-10, -3)) for _ in range(90)]

    def draw(self, ctx, tm):
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgb(0, *BG_TOP)
        g.add_color_stop_rgb(1, *BG_BOT)
        ctx.set_source(g)
        ctx.paint()
        glow(ctx, W * 0.5, H * 0.45, W * 0.75, (0.2, 0.35, 0.7), 0.16)
        for x, y, r, a, vx, vy in self.dust:
            xx = (x + vx * tm) % W
            yy = (y + vy * tm) % H
            ctx.set_source_rgba(0.75, 0.82, 1, a * (0.6 + 0.4 * math.sin(tm * 1.3 + x)))
            ctx.arc(xx, yy, r, 0, 2 * math.pi)
            ctx.fill()
        # subtle grid
        ctx.set_source_rgba(1, 1, 1, 0.025)
        ctx.set_line_width(1)
        for gx in range(0, W, 90):
            ctx.move_to(gx, STAGE_TOP - 40); ctx.line_to(gx, STAGE_BOT + 40)
        for gy in range(STAGE_TOP - 40, STAGE_BOT + 41, 90):
            ctx.move_to(0, gy); ctx.line_to(W, gy)
        ctx.stroke()


# ----------------------------------------------------------------- elements
def el_big(ctx, e, k, lt, tm):
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.45))
    size = e.get("size", 0.2) * W * 0.9
    col = C(e.get("color"), "white")
    val = str(e.get("value", ""))
    if e.get("count", True):
        p = num_parts(val)
        if p:
            n, pre, post, comma, dec = p
            prog = smooth(clamp(lt / max(0.2, e.get("count_time", 0.8))))
            val = pre + fmt_num(n * prog, comma, dec) + post
    if e.get("glow", True):
        glow(ctx, x, y - size * 0.3, size * 1.4, col, 0.18 * k)
    ctx.save()
    sc = lerp(0.85, 1.0, back(k))
    ctx.translate(x, y); ctx.scale(sc, sc); ctx.translate(-x, -y)
    w = text(ctx, val, x, y, size, col, alpha=k, max_w=W * 0.86)
    if e.get("label"):
        text(ctx, e["label"], x, y + size * 0.42, size * 0.24, C("muted"), bold=False, alpha=k, max_w=W * 0.8)
    st = e.get("strike")
    if st is not None and lt > 0:
        sk = smooth((lt - st) / 0.35) if isinstance(st, (int, float)) else 0
        if sk > 0:
            ctx.set_source_rgba(*C("red"), k)
            ctx.set_line_width(size * 0.08)
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            ctx.move_to(x - w / 2 - 10, y - size * 0.32)
            ctx.line_to(x - w / 2 - 10 + (w + 20) * sk, y - size * 0.32)
            ctx.stroke()
    ctx.restore()


def el_text(ctx, e, k, lt, tm):
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.5))
    size = e.get("size", 0.06) * W
    col = C(e.get("color"), "white")
    lines = wrap(ctx, e.get("value", ""), size, W * e.get("width", 0.82), e.get("bold", True))
    for i, l in enumerate(lines):
        text(ctx, l, x, y + i * size * 1.2 + (1 - smooth(k)) * 20, size, col, e.get("bold", True), alpha=k)


def el_pill(ctx, e, k, lt, tm):
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.1))
    size = e.get("size", 0.032) * W
    col = C(e.get("color"), "orange")
    font(ctx, size, True)
    w = text_w(ctx, EMOJI_RE.sub("", e["value"]).strip()) + size * (2.6 if EMOJI_RE.search(e["value"]) else 1.4)
    h = size * 1.7
    ctx.save()
    sc = lerp(0.8, 1, back(k))
    ctx.translate(x, y); ctx.scale(sc, sc); ctx.translate(-x, -y)
    rrect(ctx, x - w / 2, y - h / 2, w, h, h / 2)
    ctx.set_source_rgba(*col, 0.16 * k); ctx.fill_preserve()
    ctx.set_source_rgba(*col, 0.9 * k); ctx.set_line_width(3); ctx.stroke()
    text(ctx, e["value"], x + (size * 0.6 if EMOJI_RE.search(e["value"]) else 0), y + size * 0.36, size, col, alpha=k)
    ctx.restore()


def el_card(ctx, e, k, lt, tm):
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.45))
    w, h = e.get("w", 0.4) * W, e.get("h", 0.26) * W
    col = C(e.get("color"), "yellow")
    yy = y + (1 - smooth(k)) * 40
    rrect(ctx, x - w / 2, yy - h / 2, w, h, 26)
    ctx.set_source_rgba(*C("card"), 0.92 * k); ctx.fill_preserve()
    ctx.set_source_rgba(*col, 0.75 * k); ctx.set_line_width(3); ctx.stroke()
    if e.get("title"):
        text(ctx, e["title"].upper(), x, yy - h / 2 + h * 0.2, h * 0.09, col, alpha=k, max_w=w * 0.88, spacing=2)
    if e.get("value"):
        text(ctx, str(e["value"]), x, yy + h * 0.13, h * 0.3, C("white"), alpha=k, max_w=w * 0.86)
    if e.get("sub"):
        text(ctx, e["sub"], x, yy + h * 0.37, h * 0.085, C("muted"), bold=False, alpha=k, max_w=w * 0.88)
    st = e.get("strike")
    if isinstance(st, (int, float)):
        sk = smooth((lt - st) / 0.3)
        if sk > 0:
            ctx.set_source_rgba(*C("red"), k)
            ctx.set_line_width(10); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            ctx.move_to(x - w * 0.42, yy + h * 0.38); ctx.line_to(x - w * 0.42 + w * 0.84 * sk, yy - h * 0.38 + h * 0.76 * (1 - sk))
            ctx.stroke()


def el_bars(ctx, e, k, lt, tm):
    vals = e.get("values", [1, 2, 3])
    labels = e.get("labels", [])
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.85))
    w, h = e.get("w", 0.8) * W, e.get("h", 0.6) * (STAGE_BOT - STAGE_TOP)
    n = len(vals)
    mx = max(vals) or 1
    bw = w / n * 0.62
    col = C(e.get("color"), "orange")
    hi = e.get("highlight")
    ctx.set_source_rgba(1, 1, 1, 0.25 * k); ctx.set_line_width(3)
    ctx.move_to(x - w / 2, y); ctx.line_to(x + w / 2, y); ctx.stroke()
    for i, v in enumerate(vals):
        bk = smooth((lt - 0.12 * i) / 0.45) * k
        if bk <= 0:
            continue
        bx = x - w / 2 + (i + 0.5) * w / n
        bh = h * v / mx * bk
        c = C("yellow") if hi == i else col
        rrect(ctx, bx - bw / 2, y - bh, bw, bh, min(12, bw / 3))
        ctx.set_source_rgba(*c, 0.9); ctx.fill()
        text(ctx, e.get("fmt", "{}").format(v) if not e.get("value_labels") else e["value_labels"][i],
             bx, y - bh - 18, min(54, bw * 0.5), C("white"), alpha=bk, max_w=w / n)
        if i < len(labels):
            text(ctx, labels[i], bx, y + 46, min(36, bw * 0.4), C("muted"), bold=False, alpha=bk, max_w=w / n)


def el_dots(ctx, e, k, lt, tm):
    n, cols = e.get("count", 60), e.get("cols", 10)
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.45))
    gap = e.get("gap", 0.07) * W
    rows = math.ceil(n / cols)
    col = C(e.get("color"), "green")
    hl = e.get("highlight", 0)
    for i in range(n):
        dk = smooth((lt - i * e.get("stagger", 0.02)) / 0.25) * k
        if dk <= 0:
            continue
        cx = x + (i % cols - (cols - 1) / 2) * gap
        cy = y + (i // cols - (rows - 1) / 2) * gap
        c = C(e.get("highlight_color"), "yellow") if i < hl else col
        ctx.set_source_rgba(*c, dk)
        ctx.arc(cx, cy, gap * 0.32 * lerp(0.4, 1, back(dk)), 0, 2 * math.pi)
        ctx.fill()


def el_clock(ctx, e, k, lt, tm):
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.45))
    r = e.get("size", 0.3) * W
    col = C(e.get("color"), "green")
    ctx.save()
    sc = lerp(0.85, 1, back(k))
    ctx.translate(x, y); ctx.scale(sc, sc)
    ctx.arc(0, 0, r, 0, 2 * math.pi)
    ctx.set_source_rgba(*C("card"), 0.95 * k); ctx.fill_preserve()
    ctx.set_source_rgba(1, 1, 1, 0.35 * k); ctx.set_line_width(5); ctx.stroke()
    sectors = e.get("sectors", 0)
    if sectors:
        sk = smooth((lt - 0.2) / 0.8)
        for i in range(sectors):
            a0 = -math.pi / 2 + 2 * math.pi * i / sectors
            a1 = a0 + 2 * math.pi / sectors * sk
            ctx.move_to(0, 0); ctx.arc(0, 0, r * 0.94, a0, a1); ctx.close_path()
            ctx.set_source_rgba(*col, (0.35 if i % 2 else 0.2) * k); ctx.fill()
    for i in range(60):
        a = 2 * math.pi * i / 60
        l = 0.12 if i % 5 == 0 else 0.05
        ctx.move_to(math.sin(a) * r * 0.92, -math.cos(a) * r * 0.92)
        ctx.line_to(math.sin(a) * r * (0.92 - l), -math.cos(a) * r * (0.92 - l))
        ctx.set_source_rgba(1, 1, 1, (0.8 if i % 5 == 0 else 0.3) * k)
        ctx.set_line_width(5 if i % 5 == 0 else 2)
        ctx.stroke()
    spin = e.get("spin", 1.0)
    m = (e.get("minute", 10) + lt * 60 * spin * 0.25) % 60
    hr = e.get("hour", 10) + m / 60
    for ang, ln, wd, c in ((hr / 12 * 2 * math.pi, 0.5, 12, C("white")), (m / 60 * 2 * math.pi, 0.78, 8, col)):
        ctx.move_to(0, 0); ctx.line_to(math.sin(ang) * r * ln, -math.cos(ang) * r * ln)
        ctx.set_source_rgba(*c, k); ctx.set_line_width(wd); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.stroke()
    ctx.arc(0, 0, 12, 0, 2 * math.pi); ctx.set_source_rgba(*col, k); ctx.fill()
    ctx.restore()


def el_timeline(ctx, e, k, lt, tm):
    pts = e.get("points", [])
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.55))
    w = e.get("w", 0.84) * W
    n = max(1, len(pts))
    col = C(e.get("color"), "orange")
    lk = smooth(lt / 0.6) * k
    ctx.set_source_rgba(1, 1, 1, 0.35 * k); ctx.set_line_width(5); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(x - w / 2, y); ctx.line_to(x - w / 2 + w * lk, y); ctx.stroke()
    for i, p in enumerate(pts):
        px = x - w / 2 + (i / max(1, n - 1)) * w if n > 1 else x
        pk = smooth((lt - 0.25 - 0.3 * i) / 0.35) * k
        if pk <= 0:
            continue
        ctx.arc(px, y, 16 * back(pk), 0, 2 * math.pi)
        ctx.set_source_rgba(*C(p.get("color"), "orange") if isinstance(p, dict) else col, pk); ctx.fill()
        lab = p.get("label", "") if isinstance(p, dict) else str(p)
        sub = p.get("sub", "") if isinstance(p, dict) else ""
        text(ctx, lab, px, y - 44, 46, C("white"), alpha=pk, max_w=w / n * 1.1)
        if sub:
            text(ctx, sub, px, y + 66, 32, C("muted"), bold=False, alpha=pk, max_w=w / n * 1.1)
    to = e.get("marker")
    if to is not None and n > 1:
        mk = smooth((lt - 0.5) / 1.2)
        fx = x - w / 2 + w * lerp(e.get("marker_from", 0), to, mk) / (n - 1)
        glow(ctx, fx, y, 60, C("yellow"), 0.5 * k)
        ctx.arc(fx, y, 12, 0, 2 * math.pi); ctx.set_source_rgba(*C("yellow"), k); ctx.fill()


def el_list(ctx, e, k, lt, tm):
    rows = e.get("rows", [])
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.3))
    size = e.get("size", 0.06) * W
    gap = size * 1.75
    w = e.get("w", 0.7) * W
    for i, r in enumerate(rows):
        rk = smooth((lt - e.get("stagger", 0.35) * i) / 0.3) * k
        if rk <= 0:
            continue
        ry = y + i * gap
        rrect(ctx, x - w / 2, ry - size * 0.95, w, size * 1.4, 18)
        ctx.set_source_rgba(*C("card"), 0.9 * rk); ctx.fill()
        txt = r.get("text", "") if isinstance(r, dict) else str(r)
        mark = r.get("mark") if isinstance(r, dict) else None
        c = C(r.get("color") if isinstance(r, dict) else None, "white")
        text(ctx, txt, x - w / 2 + 36 + (1 - rk) * 30, ry, size * 0.72, c, align="left", alpha=rk, max_w=w * 0.75)
        if mark in ("check", "cross"):
            mx, my, s = x + w / 2 - 60, ry - size * 0.25, size * 0.32
            ctx.set_line_width(9); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            if mark == "check":
                ctx.set_source_rgba(*C("green"), rk)
                ctx.move_to(mx - s, my); ctx.line_to(mx - s * 0.3, my + s * 0.7); ctx.line_to(mx + s, my - s * 0.8)
            else:
                ctx.set_source_rgba(*C("red"), rk)
                ctx.move_to(mx - s, my - s); ctx.line_to(mx + s, my + s)
                ctx.move_to(mx + s, my - s); ctx.line_to(mx - s, my + s)
            ctx.stroke()


def el_compare(ctx, e, k, lt, tm):
    y = SY(e.get("y", 0.45))
    for side, xx, delay in (("left", 0.27, 0), ("right", 0.73, 0.35)):
        d = e.get(side, {})
        sk = smooth((lt - delay) / 0.35) * k
        if sk <= 0:
            continue
        col = C(d.get("color"), "green" if side == "left" else "pink")
        size = e.get("size", 0.15) * W
        glow(ctx, SX(xx), y - size * 0.3, size * 1.2, col, 0.18 * sk)
        text(ctx, str(d.get("value", "")), SX(xx), y, size, col, alpha=sk, max_w=W * 0.42)
        if d.get("label"):
            text(ctx, d["label"], SX(xx), y + size * 0.45, size * 0.26, C("muted"), bold=False, alpha=sk, max_w=W * 0.42)
    vk = smooth((lt - 0.2) / 0.3) * k
    mid = e.get("middle", "vs")
    if mid in ("→", "->", "arrow"):
        ctx.set_source_rgba(*C("muted"), vk); ctx.set_line_width(7); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(W / 2 - 34, y - 28); ctx.line_to(W / 2 + 30, y - 28)
        ctx.move_to(W / 2 + 10, y - 46); ctx.line_to(W / 2 + 32, y - 28); ctx.line_to(W / 2 + 10, y - 10)
        ctx.stroke()
    else:
        text(ctx, mid, W / 2, y - 10, 44, C("muted"), alpha=vk)


def el_meter(ctx, e, k, lt, tm):
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.5))
    w, h = e.get("w", 0.76) * W, 44
    col = C(e.get("color"), "green")
    pct = clamp(e.get("value", 50) / 100.0)
    fk = smooth((lt - 0.2) / 0.9) * pct
    rrect(ctx, x - w / 2, y - h / 2, w, h, h / 2)
    ctx.set_source_rgba(1, 1, 1, 0.12 * k); ctx.fill()
    if fk > 0:
        rrect(ctx, x - w / 2, y - h / 2, max(h, w * fk), h, h / 2)
        ctx.set_source_rgba(*col, k); ctx.fill()
    if e.get("label"):
        text(ctx, e["label"], x - w / 2, y - h, 38, C("white"), align="left", alpha=k, max_w=w * 0.7)
    text(ctx, f"{round(fk * 100)}%", x + w / 2, y - h, 38, col, align="right", alpha=k)


def el_emoji(ctx, e, k, lt, tm):
    img = sm.safe_emoji(e["emoji"], e.get("size", 0.16) * W, sticker=False)
    if img is None:
        return
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.4)) + math.sin(tm * 2 + e.get("x", 0)) * 8
    if e.get("glow", True):
        glow(ctx, x, y, img.get_width() * 0.9, C(e.get("color"), "blue"), 0.25 * k)
    ctx.save()
    ctx.push_group()
    sm.draw_image(ctx, img, x, y, back(k, 1.6), math.sin(tm * 1.7) * 0.04)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(clamp(k * 1.5))
    ctx.restore()


def el_stick(ctx, e, k, lt, tm, dur, idx):
    pose = sm.POSES.get(e.get("pose", "stand"), sm.POSES["stand"])
    face = e.get("face", "neutral")
    for b in e.get("beats", []):
        if lt >= b.get("at", 0) * dur:
            pose = sm.POSES.get(b.get("pose"), pose) if b.get("pose") else pose
            face = b.get("face", face)
    phase = idx * 1.3 + e.get("x", 0.5) * 3
    pose = sm.animate_pose(pose, tm, phase)
    x = SX(e.get("x", 0.3))
    if e.get("to_x") is not None:
        x = lerp(x, SX(e["to_x"]), smooth(lt / max(dur, 0.1)))
    y = SY(e.get("y", 0.95)) + (1 - smooth(k)) * 60
    facing = e.get("facing", 1 if e.get("x", 0.3) < 0.5 else -1)
    hold = sm.safe_emoji(e["hold"], e.get("hold_size", 0.11) * W) if e.get("hold") else None
    ctx.push_group()
    sm.draw_stickman(ctx, x, y, e.get("scale", 1.0) * 1.15, pose, face, facing, sm.Wobble(0), ("x", idx),
                     sm.CHALK, (0.08, 0.11, 0.19), tm, phase, hold)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(clamp(k * 1.4))


def el_people(ctx, e, k, lt, tm, dur, idx):
    n = e.get("count", 6)
    hl = e.get("highlight", 0)
    y = SY(e.get("y", 0.95))
    w = e.get("w", 0.84) * W
    for i in range(n):
        pk = smooth((lt - 0.06 * i) / 0.3) * k
        if pk <= 0:
            continue
        x = W / 2 - w / 2 + (i + 0.5) * w / n
        ink = C(e.get("highlight_color"), "yellow") if i < hl else sm.CHALK
        ctx.push_group()
        sm.draw_stickman(ctx, x, y + (1 - pk) * 40, e.get("scale", 0.45), sm.animate_pose(sm.POSES[e.get("pose", "stand")], tm, i),
                         e.get("face", "neutral"), 1 if i % 2 else -1, sm.Wobble(0), ("p", i), ink,
                         (0.08, 0.11, 0.19), tm, i * 0.9, None)
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(pk)


def el_orbit(ctx, e, k, lt, tm):
    x, y = SX(e.get("x", 0.5)), SY(e.get("y", 0.45))
    rx, ry = e.get("size", 0.36) * W, e.get("size", 0.36) * W * 0.42
    glow(ctx, x, y, rx * 0.5, C("orange"), 0.45 * k)
    ctx.arc(x, y, rx * 0.12, 0, 2 * math.pi); ctx.set_source_rgba(*C("yellow"), k); ctx.fill()
    ctx.save(); ctx.translate(x, y); ctx.scale(1, ry / rx)
    ctx.arc(0, 0, rx, 0, 2 * math.pi); ctx.restore()
    ctx.set_source_rgba(1, 1, 1, 0.3 * k); ctx.set_line_width(3); ctx.set_dash([12, 12]); ctx.stroke(); ctx.set_dash([])
    a = -math.pi / 2 + lt * 2 * math.pi * e.get("speed", 0.25)
    ex, ey = x + math.cos(a) * rx, y + math.sin(a) * ry
    img = sm.safe_emoji(e.get("emoji", "🌍"), e.get("planet", 0.1) * W, sticker=False)
    if img is not None:
        glow(ctx, ex, ey, img.get_width() * 0.8, C("blue"), 0.35 * k)
        sm.draw_image(ctx, img, ex, ey, k)


def el_arrow(ctx, e, k, lt, tm):
    x1, y1, x2, y2 = SX(e.get("x1", 0.3)), SY(e.get("y1", 0.5)), SX(e.get("x2", 0.7)), SY(e.get("y2", 0.5))
    col = C(e.get("color"), "white")
    p = smooth(lt / 0.5) * k
    ex, ey = lerp(x1, x2, p), lerp(y1, y2, p)
    ctx.set_source_rgba(*col, k); ctx.set_line_width(9); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(x1, y1); ctx.line_to(ex, ey); ctx.stroke()
    if p > 0.6:
        a = math.atan2(y2 - y1, x2 - x1)
        for s in (-1, 1):
            ctx.move_to(ex, ey)
            ctx.line_to(ex - 34 * math.cos(a + s * 0.5), ey - 34 * math.sin(a + s * 0.5))
        ctx.stroke()


ELEMENTS = {"big": el_big, "text": el_text, "pill": el_pill, "card": el_card, "bars": el_bars,
            "dots": el_dots, "clock": el_clock, "timeline": el_timeline, "list": el_list,
            "compare": el_compare, "meter": el_meter, "emoji": el_emoji, "orbit": el_orbit,
            "arrow": el_arrow}


def draw_scene(ctx, sc, idx, lt, dur, tm, alpha, shift):
    ctx.save()
    ctx.translate(0, shift)
    cam = 1 + 0.03 * smooth(lt / max(dur, 0.1))
    ctx.translate(W / 2, (STAGE_TOP + STAGE_BOT) / 2); ctx.scale(cam, cam)
    ctx.translate(-W / 2, -(STAGE_TOP + STAGE_BOT) / 2)
    ctx.push_group()
    for e in sc.get("elements", []):
        at = e.get("at", 0) * dur
        k = smooth((lt - at) / 0.4)
        if k <= 0:
            continue
        typ = e.get("type")
        try:
            if typ == "stick":
                el_stick(ctx, e, k, lt - at, tm, dur, idx)
            elif typ == "people":
                el_people(ctx, e, k, lt - at, tm, dur, idx)
            elif typ in ELEMENTS:
                ELEMENTS[typ](ctx, e, k, lt - at, tm)
        except Exception as ex:  # one bad element must not kill the video
            print(f"  (element {typ} skipped: {ex})")
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(alpha)
    ctx.restore()


# ----------------------------------------------------------------- overlay
def draw_header(ctx, short, tm):
    k = smooth(tm / 0.5)
    if short.get("label"):
        text(ctx, short["label"].upper(), W / 2, 150, 30, C("orange"), alpha=k, max_w=W * 0.86, spacing=3)
    lines = wrap(ctx, short.get("question", ""), 66, W * 0.86)[:3]
    for i, l in enumerate(lines):
        text(ctx, l, W / 2, 232 + i * 80, 66, C("white"), alpha=k)


def caption_groups(words, max_words=4, max_chars=22):
    groups, cur = [], []
    for w in words:
        t = w["text"].strip()
        if not t:
            continue
        cand = " ".join(x["text"] for x in cur + [w])
        if cur and (len(cur) >= max_words or len(cand) > max_chars):
            groups.append(cur); cur = []
        cur.append(w)
        if re.search(r"[.!?,;:]$", t):
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)
    return groups


def draw_captions(ctx, groups, tm):
    gi = None
    for i, g in enumerate(groups):
        if g[0]["start"] - 0.05 <= tm:
            gi = i
    if gi is None:
        return
    g = groups[gi]
    end = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g[-1]["end"] + 0.6
    if tm > end + 0.05:
        return
    size = 74
    font(ctx, size, True)
    words = [w["text"].upper() for w in g]
    space = text_w(ctx, " ")
    total = sum(text_w(ctx, w) for w in words) + space * (len(words) - 1)
    if total > W * 0.9:
        size *= W * 0.9 / total
        font(ctx, size, True)
        space = text_w(ctx, " ")
        total = sum(text_w(ctx, w) for w in words) + space * (len(words) - 1)
    pop = back(clamp((tm - g[0]["start"]) / 0.18), 2.0)
    y = 1440
    x = W / 2 - total / 2
    ctx.save()
    ctx.translate(W / 2, y); ctx.scale(lerp(0.9, 1, pop), lerp(0.9, 1, pop)); ctx.translate(-W / 2, -y)
    for w, word in zip(g, words):
        active = w["start"] - 0.03 <= tm
        current = active and (tm < w["end"] + 0.08)
        col = C("yellow") if current else (C("white") if active else (0.6, 0.64, 0.72))
        ctx.move_to(x, y)
        ctx.text_path(word)
        ctx.set_source_rgba(0, 0, 0, 0.55)
        ctx.set_line_width(10); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke_preserve()
        ctx.set_source_rgb(*col)
        ctx.fill()
        x += text_w(ctx, word) + space
    ctx.restore()


def draw_progress(ctx, tm, total):
    y = 1325
    ctx.set_source_rgba(1, 1, 1, 0.12)
    rrect(ctx, 90, y - 4, W - 180, 8, 4); ctx.fill()
    ctx.set_source_rgb(*C("orange"))
    rrect(ctx, 90, y - 4, max(8, (W - 180) * clamp(tm / total)), 8, 4); ctx.fill()


# ----------------------------------------------------------------- render
def render(short, words, total, out_mp4, sfx_wav=None):
    scenes = short["scenes"]
    times = sm.scene_times(scenes, words, total)
    groups = caption_groups(words)
    bg = Background()
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    n = int(math.ceil(total * FPS))
    events = []
    for i, sc in enumerate(scenes):
        t0, t1 = times[i], times[i + 1]
        if i:
            events.append((t0, "whoosh"))
        for e in sc.get("elements", []):
            if e.get("type") in ("big", "card", "pill", "emoji", "compare"):
                events.append((t0 + e.get("at", 0) * (t1 - t0) + 0.05, "pop"))
    cta = short.get("cta")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                           "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out_mp4)],
                          stdin=subprocess.PIPE)
    for f in range(n):
        tm = f / FPS
        i = max(j for j in range(len(scenes)) if times[j] <= tm + 1e-6)
        sc, t0, t1 = scenes[i], times[i], times[i + 1]
        lt = tm - t0
        bg.draw(ctx, tm)
        if i > 0 and lt < TRANS:
            kk = smooth(lt / TRANS)
            draw_scene(ctx, scenes[i - 1], i - 1, t0 - times[i - 1] + lt, t0 - times[i - 1], tm, 1 - kk, -60 * kk)
            draw_scene(ctx, sc, i, lt, t1 - t0, tm, kk, 60 * (1 - kk))
        else:
            draw_scene(ctx, sc, i, lt, t1 - t0, tm, 1.0, 0)
        draw_header(ctx, short, tm)
        draw_progress(ctx, tm, total)
        draw_captions(ctx, groups, tm)
        if cta and tm > times[-2] + 0.3:
            ck = smooth((tm - times[-2] - 0.3) / 0.4)
            el_pill(ctx, {"value": cta, "x": 0.5, "y": 0.0, "color": "orange", "size": 0.034}, ck, 0, tm)
        ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("explainer render failed")
    if sfx_wav:
        sm.write_sfx(events, total, sfx_wav)
    return times
