"""2D puppet concept: same scene in 3 looks. usage: python draw2d.py cartoon|paper|anime out.jpg
Every element is a 'piece' (mask + colour); the look only changes how pieces are composited."""
import math, random, sys
from PIL import Image, ImageDraw, ImageFilter, ImageChops

STYLE, OUT = "anime", None
S = float(__import__("os").environ.get("SCALE", "2"))
W, H = int(1080 * S), int(1920 * S)
random.seed(4)


def hx(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def dark(c, k=0.72):
    return tuple(int(v * k) for v in c)


def mask(fn):
    m = Image.new("L", (W, H), 0)
    fn(ImageDraw.Draw(m))
    return m


GRAIN = None
if STYLE == "paper":
    g = Image.effect_noise((W // 4, H // 4), 40).resize((W, H), Image.BILINEAR)
    GRAIN = g.filter(ImageFilter.GaussianBlur(1.5))


def grow(m, px):
    px = int(px)
    box = m.getbbox()
    if not box:
        return m
    x0, y0, x1, y1 = box
    pad = px + 4
    x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    c = m.crop((x0, y0, x1, y1))
    small = c.resize((max(1, c.width // 4), max(1, c.height // 4)), Image.BILINEAR)
    k = max(3, (px // 4) * 2 + 1)
    small = small.filter(ImageFilter.MaxFilter(k))
    c = small.resize(c.size, Image.BILINEAR).point(lambda v: 255 if v > 90 else 0)
    c = ImageChops.lighter(c, m.crop((x0, y0, x1, y1)))
    out = Image.new("L", (W, H), 0)
    out.paste(c, (x0, y0))
    return out


canvas = Image.new("RGB", (W, H))


def comp(col, m):
    """Paint colour col through mask m, only inside the mask's bounding box (fast)."""
    global canvas
    b = m.getbbox()
    if not b:
        return
    reg = canvas.crop(b)
    reg = Image.composite(Image.new("RGB", reg.size, col), reg, m.crop(b))
    canvas.paste(reg, b[:2])


def compimg(img, m):
    global canvas
    b = m.getbbox()
    if not b:
        return
    canvas.paste(Image.composite(img.crop(b), canvas.crop(b), m.crop(b)), b[:2])


def put(m, col, shade=None, line=True, bg=False):
    """Composite one piece. shade = (dx, dy) offset of the lit area for anime/cartoon cel shading."""
    global canvas
    fill = Image.new("RGB", (W, H), col)
    if STYLE == "paper":
        b = grow(m, 7 * S)
        sh = b.filter(ImageFilter.GaussianBlur(9 * S))
        sh = ImageChops.offset(sh, 7 * S, 10 * S).point(lambda v: int(v * 0.45))
        comp((40, 30, 30), sh)
        if not bg:
            comp((250, 247, 240), b)
        tex = ImageChops.multiply(fill, Image.merge("RGB", [GRAIN.point(lambda v: 215 + v // 6)] * 3))
        canvas = Image.composite(tex, canvas, m)
        return
    if line and not (STYLE == "anime" and bg):
        lw = (9 if STYLE == "cartoon" else 4) * S
        lc = (25, 20, 30) if STYLE == "cartoon" else dark(col, 0.45)
        comp(lc, grow(m, lw))
    canvas = Image.composite(fill, canvas, m)
    if shade:
        lit = ImageChops.offset(m, *shade)
        sh = ImageChops.subtract(m, lit)
        k = 0.78 if STYLE == "cartoon" else 0.68
        comp(dark(col, k), sh)


def ell(cx, cy, rx, ry):
    return lambda d: d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)


def rrect(x0, y0, x1, y1, r):
    return lambda d: d.rounded_rectangle((x0, y0, x1, y1), r, fill=255)


def poly(pts):
    return lambda d: d.polygon(pts, fill=255)


def limb(p0, p1, w):
    def f(d):
        d.line((p0, p1), fill=255, width=w)
        for p in (p0, p1):
            d.ellipse((p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2), fill=255)
    return f


u = lambda v: int(v * S)  # 1080x1920 design units -> canvas

# ================================================================ ANIME v3: organic curves, slim clothes
def grad_fill(m, c_top, c_bot, y0, y1, target=None):
    global canvas
    b = m.getbbox()
    if not b:
        return
    g = Image.new("RGB", (b[2] - b[0], b[3] - b[1]))
    dg = ImageDraw.Draw(g)
    for yy in range(b[1], b[3]):
        t = min(1, max(0, (yy - y0) / max(1, y1 - y0)))
        dg.line(((0, yy - b[1]), (g.width, yy - b[1])), fill=tuple(int(c_top[i] + (c_bot[i] - c_top[i]) * t) for i in range(3)))
    canvas.paste(Image.composite(g, canvas.crop(b), m.crop(b)), b[:2])


def soft(m, col, blur, alpha=1.0):
    global canvas
    bm = m.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * alpha))
    comp(col, bm)


def cr(pts, n=14, closed=True):
    """Catmull-Rom spline through points -> smooth outline."""
    P = list(pts)
    out = []
    L = len(P)
    rng = range(L) if closed else range(L - 1)
    for i in rng:
        p0, p1, p2, p3 = P[(i - 1) % L], P[i], P[(i + 1) % L], P[(i + 2) % L]
        if not closed:
            p0 = P[max(i - 1, 0)]; p3 = P[min(i + 2, L - 1)]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    return out


def blob(pts):
    return mask(lambda d: d.polygon([(u(x), u(y)) for x, y in cr(pts)], fill=255))


def qb(a, c, b, n=16):
    return [((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1])
            for t in [i / n for i in range(n + 1)]]


def lock(bl, br, tip, bend):
    """Curved hair strand: two quadratic sides meeting at a sharp tip."""
    cl = ((bl[0] + tip[0]) / 2 + bend[0], (bl[1] + tip[1]) / 2 + bend[1])
    crr = ((br[0] + tip[0]) / 2 + bend[0] * 0.6, (br[1] + tip[1]) / 2 + bend[1] * 0.6)
    pts = qb(bl, cl, tip) + qb(tip, crr, br)[1:]
    return lambda d: d.polygon([(u(x), u(y)) for x, y in pts], fill=255)


def tube(pts, w0, w1):
    """Tapered smooth limb along a curve."""
    c = cr(pts, 10, closed=False) + [pts[-1]]
    def f(d):
        for i, (x, y) in enumerate(c):
            w = w0 + (w1 - w0) * i / (len(c) - 1)
            d.ellipse((u(x - w / 2), u(y - w / 2), u(x + w / 2), u(y + w / 2)), fill=255)
    return mask(f)


LINE = (60, 32, 26)


def piece(m, col, k=0.76, light=(-1, -0.6), lw=3, rim=True):
    global canvas
    comp(LINE, grow(m, lw * S))
    comp(col, m)
    lit = ImageChops.offset(m, int(-light[0] * u(20)), int(-light[1] * u(20)))
    comp(dark(col, k), ImageChops.subtract(m, lit))
    if rim:
        r = ImageChops.subtract(m, ImageChops.offset(m, u(-6), u(4)))
        comp(tuple(min(255, int(v * 1.06 + 32)) for v in col), r)




def draw_bg():
    global canvas
    # ---------------------------------------------------------------- background (painted, no lines, depth blur)
    grad_fill(Image.new("L", (W, H), 255), hx("2357d9"), hx("ffe6bf"), 0, u(1250))
    def cloud(cx, cy, r, n=8):
        bl = [(cx + random.uniform(-1.7, 1.7) * r, cy + random.uniform(-0.55, 0.25) * r, r * random.uniform(0.5, 1.0)) for _ in range(n)]
        m = mask(lambda d: [d.ellipse((u(x - rr), u(y - rr), u(x + rr), u(y + rr)), fill=255) for x, y, rr in bl])
        m = m.filter(ImageFilter.GaussianBlur(u(3)))
        grad_fill(m, hx("ffffff"), hx("aebde6"), u(cy - r * 1.3), u(cy + r * 1.0))
        lit = mask(lambda d: [d.ellipse((u(x - rr * .85), u(y - rr), u(x + rr * .7), u(y + rr * .25)), fill=255) for x, y, rr in bl])
        soft(ImageChops.multiply(lit, m), hx("fffbf2"), u(8), 0.85)
    cloud(240, 360, 125); cloud(860, 600, 150, 10); cloud(600, 190, 70, 5)
    fl = mask(ell(u(940), u(150), u(70), u(70)))
    soft(fl, hx("fff3cc"), u(90)); soft(fl, (255, 255, 255), u(16))
    rays = Image.new("L", (W, H), 0); dr = ImageDraw.Draw(rays)
    for i in range(11):
        a = 1.65 + i * 0.17
        dr.polygon([(u(940), u(150)), (u(940) + math.cos(a) * W * 1.8, u(150) + math.sin(a) * H),
                    (u(940) + math.cos(a + .035) * W * 1.8, u(150) + math.sin(a + .035) * H)], fill=30)
    soft(rays, (255, 248, 222), u(16))
    # far layer: hills + soft roofs, blurred (depth of field)
    far = canvas.copy()
    saved = canvas
    canvas = far
    hill = blob([(-100, 1150), (150, 1060), (420, 1110), (700, 1030), (1000, 1090), (1200, 1080), (1200, 1300), (-100, 1300)])
    grad_fill(hill, hx("86ade6"), hx("b7d5f0"), u(1030), u(1300))
    for (x, w_, h_, roof) in ((-40, 300, 180, "d1495b"), (230, 260, 230, "3d6fb6"), (520, 280, 170, "e07a5f"), (780, 320, 210, "5e548e")):
        y = 1190
        wall = blob([(x, y), (x, y - h_), (x + w_ * .5, y - h_ - 8), (x + w_, y - h_), (x + w_, y)])
        grad_fill(wall, hx("f3ece0"), hx("c9c2d6"), u(y - h_), u(y))
        rf = blob([(x - 30, y - h_ + 10), (x + w_ * .25, y - h_ - 60), (x + w_ * .5, y - h_ - 115), (x + w_ * .75, y - h_ - 60), (x + w_ + 30, y - h_ + 10), (x + w_ * .5, y - h_ - 10)])
        grad_fill(rf, hx(roof), dark(hx(roof), 0.72), u(y - h_ - 115), u(y - h_ + 10))
    canvas = canvas.filter(ImageFilter.GaussianBlur(u(3)))
    # mid layer: big leafy trees (cloud-like crowns, cel shaded), low wall, utility pole with wires
    def tree(cx, cy, r, col):
        global canvas
        comp(hx("6b4a34"), tube([(cx, cy + r * 1.6), (cx + 8, cy + r * .9), (cx - 4, cy)], 46, 30))
        bl = [(cx + random.uniform(-1, 1) * r, cy + random.uniform(-0.8, 0.5) * r, r * random.uniform(0.45, 0.75)) for _ in range(9)]
        m = mask(lambda d: [d.ellipse((u(x - rr), u(y - rr), u(x + rr), u(y + rr)), fill=255) for x, y, rr in bl])
        grad_fill(m, tuple(min(255, int(v * 1.25)) for v in hx(col)), dark(hx(col), 0.65), u(cy - r * 1.3), u(cy + r))
        lit = mask(lambda d: [d.ellipse((u(x - rr * .8), u(y - rr * .95), u(x + rr * .55), u(y + rr * .2)), fill=255) for x, y, rr in bl])
        comp(tuple(min(255, int(v * 1.35 + 20)) for v in hx(col)), ImageChops.multiply(lit, m))
    tree(110, 980, 190, "3f9e4a"); tree(980, 1030, 170, "4aa356")
    wall_m = blob([(-50, 1330), (1130, 1300), (1130, 1215), (-50, 1250)])
    grad_fill(wall_m, hx("e9dfd0"), hx("bfb2a2"), u(1215), u(1330))
    pole = mask(rrect(u(800), u(560), u(828), u(1320), u(8)))
    grad_fill(pole, hx("8a8f99"), hx("5b606b"), u(560), u(1320))
    comp(hx("5b606b"), mask(rrect(u(770), u(600), u(860), u(616), u(4))))
    wires = Image.new("L", (W, H), 0); dw = ImageDraw.Draw(wires)
    for i, (y0, y1, sag) in enumerate(((608, 520, 70), (608, 470, 90), (612, 700, 60))):
        pts = qb((-20, y0 + i * 40), (400, y0 + sag + 60), (814, 608)) + qb((814, 608), (980, y1 + sag), (1120, y1))[1:]
        dw.line([(u(x), u(y)) for x, y in pts], fill=255, width=u(3))
    comp((50, 50, 62), wires)
    # ground + road (curved)
    gm = blob([(-60, 1320), (300, 1300), (800, 1295), (1140, 1310), (1140, 2000), (-60, 2000)])
    grad_fill(gm, hx("9fe07a"), hx("3e9a3e"), u(1295), H)
    rd = blob([(420, 1300), (660, 1300), (820, 1600), (1060, 2000), (40, 2000), (260, 1600)])
    grad_fill(rd, hx("f8e9c8"), hx("d7b385"), u(1300), H)
    soft(mask(ell(u(540), u(1750), u(230), u(40))), (90, 70, 50), u(18), 0.45)      # kid shadow

    return canvas.copy()


# eye: vertical opening, iris size, brow (inner dy, outer dy), mouth kind, extras
EXPR = {
    "happy":   dict(eye=1.0, iris=1.0, bi=0, bo=0, mouth="smile"),
    "excited": dict(eye=1.12, iris=1.12, bi=-14, bo=-8, mouth="grin", star=True, blush=1),
    "shock":   dict(eye=1.25, iris=0.5, bi=-30, bo=-22, mouth="o", lines=True, blush=0),
    "laugh":   dict(eye="arc", iris=1, bi=-10, bo=-4, mouth="grin", blush=1, tearlets=True),
    "scared":  dict(eye=1.18, iris=0.6, bi=-26, bo=14, mouth="wavy", sweat=True, blue=True, blush=0),
    "angry":   dict(eye=0.72, iris=0.85, bi=30, bo=-14, mouth="teeth", vein=True, blush=0),
    "sad":     dict(eye=0.85, iris=1.1, bi=-18, bo=18, mouth="frown", tears=True, blush=0.5),
    "smug":    dict(eye=0.6, iris=0.95, bi=6, bo=-10, mouth="smirk", wink=True, blush=0.6),
}


def ln(pts, w, col):
    comp(col, mask(lambda d: d.line([(u(x), u(y)) for x, y in pts], fill=255, width=u(w), joint="curve")))


def eyes(P, E, cx, hy, bang_m):
    DK = (38, 18, 12)
    for sx in (-1, 1):
        ex, ey = cx + sx * 70, hy + 45
        op = E["eye"]
        # brows: inner end / outer end move separately (drawn over the fringe, as anime does)
        inn, out = (ex - sx * 38, ey - 74 + E["bi"]), (ex + sx * 40, ey - 72 + E["bo"])
        ln(qb(inn, ((inn[0] + out[0]) / 2, min(inn[1], out[1]) - 8), out), 11, hx("2c160c"))
        if E.get("blush", 0.8):
            soft(mask(ell(u(cx + sx * 115), u(hy + 112), u(34), u(15))), hx("ff7f98"), u(9), 0.85 * E.get("blush", 0.8))
        if op == "arc" or (E.get("wink") and sx == 1):
            ln(qb((ex - 44, ey + 22), (ex, ey - 44), (ex + 44, ey + 22)), 13, DK)
            continue
        if P["blink"]:
            ln(qb((ex - 44, ey + 6), (ex, ey + 30), (ex + 44, ey + 6)), 11, DK)
            continue
        Y = lambda v: ey + 8 + (v - 8) * op
        wm = blob([(ex - 40, Y(-20)), (ex - 15, Y(-50)), (ex + 20, Y(-50)), (ex + 42, Y(-18)), (ex + 38, Y(30)), (ex, Y(52)), (ex - 36, Y(30))])
        comp((255, 255, 255), wm)
        k = E["iris"]
        ix, iy = ex + sx * 3 + P["look"][0], ey + 6 + P["look"][1]
        iris = ImageChops.multiply(mask(ell(u(ix), u(iy), u(31 * k), u(44 * k))), wm)
        grad_fill(iris, hx("2b150b"), hx("d08a44"), u(iy - 44 * k), u(iy + 44 * k))
        if k > 0.7:
            comp((22, 11, 6), ImageChops.multiply(mask(ell(u(ix), u(iy + 2), u(13 * k), u(19 * k))), wm))
        if E.get("star"):
            r = 27
            pts = [(ix + (r if i % 2 == 0 else r * 0.45) * math.sin(i * math.pi / 5), iy - (r if i % 2 == 0 else r * 0.45) * math.cos(i * math.pi / 5)) for i in range(10)]
            comp(hx("fff3b0"), ImageChops.multiply(mask(lambda d: d.polygon([(u(x), u(y)) for x, y in pts], fill=255)), wm))
        else:
            comp((255, 255, 255), ImageChops.multiply(mask(ell(u(ix - 13 * k), u(iy - 17 * k), u(12 * k), u(15 * k))), wm))
            comp((255, 255, 255), ImageChops.multiply(mask(ell(u(ix + 11 * k), u(iy + 18 * k), u(6 * k), u(6 * k))), wm))
        if E.get("tears"):
            soft(ImageChops.multiply(mask(ell(u(ex), u(Y(50)), u(38), u(16))), wm), hx("a8dcff"), 2, 0.95)
        slant = E["bi"] * 0.5 if E["bi"] > 10 else 0          # angry: lids slope to the nose
        a, b = (ex - sx * 46, Y(-10) + slant), (ex + sx * 48, Y(-16))
        ln(qb(a, (ex, Y(-66) + slant), b), 13, DK)
        comp(DK, mask(lock((ex + sx * 40, Y(-26)), (ex + sx * 44, Y(-12)), (ex + sx * 64, Y(-34)), (0, 0))))
        ln(qb((ex - 22, Y(52)), (ex, Y(58)), (ex + 22, Y(52))), 4, dark(hx("ffe1c9"), 0.7))


def mouth_(P, E, cx, hy):
    mo, kind = P["mouth"], E["mouth"]
    RED, TNG, WH = hx("8c1d2b"), hx("ff7b8a"), (255, 255, 255)

    def shape(top, bot, teeth=0, tongue=True):
        m = mask(lambda d: d.polygon([(u(x), u(y)) for x, y in top + bot[1:]], fill=255))
        comp(LINE, grow(m, 3 * S)); comp(RED, m)
        ys = [y for _, y in top + bot]; lo, hi = min(ys), max(ys)
        if tongue:
            comp(TNG, ImageChops.multiply(mask(ell(u(cx), u(hi), u(34), u((hi - lo) * 0.38))), m))
        if teeth:
            comp(WH, ImageChops.multiply(mask(rrect(u(cx - 90), u(lo - 5), u(cx + 90), u(lo + teeth), 0)), m))

    y = hy + 130
    if kind == "grin":
        h = 40 + 45 * mo
        a, b = (cx - 62, y - 8), (cx + 62, y - 8)
        shape(qb(a, (cx, y + 8), b), qb(b, (cx + 10, y + h * 2), a), teeth=14)
    elif kind == "o":
        rx, ry = 20 + 10 * mo, 24 + 26 * mo
        pts = [(cx + rx * math.cos(t / 12 * math.pi), y + 22 + ry * math.sin(t / 12 * math.pi)) for t in range(25)]
        shape(pts[12:], pts[:13], tongue=mo > 0.4)
    elif kind == "wavy":      # trembling, open, corners pulled down
        q = 3 * math.sin(P["t"] * 30)
        if mo < 0.2:
            ln(cr([(cx - 46, y + 20), (cx - 24, y + 10 + q), (cx, y + 18 - q), (cx + 24, y + 10 + q), (cx + 46, y + 20)], 8, closed=False), 7, LINE)
        else:
            h = 26 + 26 * mo
            m = blob([(cx - 50, y + 22 + q), (cx - 26, y + 4), (cx + 26, y + 4), (cx + 50, y + 22 - q), (cx + 34, y + 6 + h), (cx, y + h - q), (cx - 34, y + 6 + h)])
            comp(LINE, grow(m, 3 * S)); comp(RED, m)
            comp(WH, ImageChops.multiply(mask(rrect(u(cx - 60), u(y - 10), u(cx + 60), u(y + 13), 0)), m))
    elif kind == "teeth":
        h = 26 + 30 * mo
        a, b = (cx - 54, y + 22), (cx + 54, y + 22)
        m = mask(lambda d: d.polygon([(u(px), u(py)) for px, py in qb(a, (cx, y - 16), b) + [(cx + 50, y + 22 + h * .7), (cx - 50, y + 22 + h * .7)]], fill=255))
        comp(LINE, grow(m, 3 * S)); comp(WH, m)
        gap = mask(rrect(u(cx - 60), u(y + 22 + h * .18 - 2 - 8 * mo), u(cx + 60), u(y + 22 + h * .18 + 2 + 8 * mo), 0))
        comp(RED, ImageChops.multiply(gap, m))
        for i in range(-2, 3):
            comp(LINE, ImageChops.multiply(mask(lambda d, i=i: d.line(((u(cx + i * 21), u(y - 10)), (u(cx + i * 21), u(y + 70))), fill=255, width=u(3))), ImageChops.subtract(m, gap)))
    elif kind == "frown":
        if mo < 0.2:
            ln(qb((cx - 34, y + 34), (cx, y + 2), (cx + 34, y + 34)), 7, LINE)
        else:
            a, b = (cx - 34, y + 32), (cx + 34, y + 32)
            shape(qb(a, (cx, y - 6), b), qb(b, (cx, y + 36 + 34 * mo), a))
    elif kind == "smirk":
        if mo < 0.2:
            ln(qb((cx - 30, y + 22), (cx + 20, y + 34), (cx + 52, y - 4)), 7, LINE)
        else:
            a, b = (cx - 26, y + 16), (cx + 54, y - 6)
            shape(qb(a, (cx + 20, y + 14), b), qb(b, (cx + 26, y + 30 + 50 * mo), a), teeth=10 + 8)
    else:
        if mo < 0.15:
            ln(qb((cx - 34, y + 10), (cx, y + 30), (cx + 34, y + 10)), 7, LINE)
        else:
            a, b = (cx - 30 - 10 * mo, y + 4), (cx + 30 + 10 * mo, y + 4)
            shape(qb(a, (cx, y + 10), b), qb(b, (cx, y + 10 + 60 * mo), a))


def extras(P, E, cx, hy):
    t = P["t"]
    if E.get("blue"):       # fear shadow on the upper face
        soft(ImageChops.multiply(mask(rrect(u(cx - 170), u(hy - 40), u(cx + 170), u(hy + 60), 0)), P["_skin"]), hx("6f7fd6"), u(12), 0.3)
    drops = []
    if E.get("sweat"):
        drops += [(cx + 150, hy - 60 + 70 * ((t * 0.9) % 1), 20), (cx - 158, hy - 20 + 60 * ((t * 0.9 + .5) % 1), 15)]
    if E.get("tears"):
        drops += [(cx - 74, hy + 100 + 80 * ((t * 0.8) % 1), 15), (cx + 78, hy + 100 + 80 * ((t * 0.8 + .4) % 1), 15)]
    if E.get("tearlets"):
        drops += [(cx - 128, hy + 45, 12), (cx + 128, hy + 45, 12)]
    for x, y, r in drops:
        piece(blob([(x, y - r * 1.7), (x + r * .7, y - r * .1), (x + r * .55, y + r * .8), (x, y + r), (x - r * .55, y + r * .8), (x - r * .7, y - r * .1)]), hx("9fdcff"), lw=2, rim=False)
    if E.get("vein"):
        k = 1 + 0.18 * math.sin(t * 14); vx, vy = cx + 118, hy - 118
        for a in range(4):
            an = a * math.pi / 2 + .3
            q = lambda r, da: (vx + r * k * math.cos(an + da), vy + r * k * math.sin(an + da))
            ln(qb(q(44, -.45), q(8, 0), q(44, .45)), 11, hx("ff2d3d"))


def arm(sh, el, ha, col, skin, open_=False):
    piece(tube([sh, el, ha], 50, 42), col)
    x, y = ha
    if open_:
        dx, dy = ha[0] - el[0], ha[1] - el[1]; an = math.atan2(dy, dx)
        m = mask(lambda d: [ell(u(x + 22 * math.cos(an)), u(y + 22 * math.sin(an)), u(29), u(29))(d)] +
                 [limb((u(x + 22 * math.cos(an)), u(y + 22 * math.sin(an))), (u(x + 22 * math.cos(an) + 48 * math.cos(an + o)), u(y + 22 * math.sin(an) + 48 * math.sin(an + o))), u(17))(d) for o in (-1.25, -.5, 0, .5)])
        piece(m, skin, lw=2)
    else:
        piece(mask(ell(u(x), u(y + 8), u(30), u(32))), skin, lw=2)


# free (left) arm: elbow, hand, open fingers  -- relative to cx, base
ARMS = {"down": ((-150, -520), (-165, -410), False), "up": ((-225, -700), (-255, -860), True), "hip": ((-225, -520), (-128, -430), False),
        "cheek": ((-215, -600), (-168, -742), True), "fist": ((-215, -560), (-205, -700), False), "belly": ((-205, -520), (-70, -480), False),
        "point": ((-190, -590), (-290, -650), True), "limp": ((-140, -520), (-140, -400), False)}


def draw_frame(P, bgimg):
    global canvas
    canvas = bgimg.copy()
    # floating ball + dog (gravity off)
    piece(mask(ell(u(205), u(830 + P["bob"](205)), u(60), u(60))), hx("ff5d8f"), lw=2)
    soft(mask(ell(u(185), u(808 + P["bob"](205)), u(15), u(11))), (255, 255, 255), 2)
    for (x, y, r) in ((880, 900, 30), (940, 780, 24), (70, 640, 26)):
        y = y + P["bob"](x)
        piece(mask(ell(u(x), u(y), u(r), u(r * .92))), hx("e63946"), lw=2)
        comp(hx("6b4a34"), mask(limb((u(x), u(y - r)), (u(x + 4), u(y - r - 14)), u(5))))
        soft(mask(ell(u(x - r * .35), u(y - r * .35), u(r * .25), u(r * .18))), (255, 255, 255), 2)
    if P.get("bowl"):
        x, y = 215, 1130 + P["bob"](50) - P["bowl"]
        for i in range(6):
            piece(mask(ell(u(x - 70 + i * 28), u(y - 70 - 34 * (i % 3) + P["bob"](i * 90)), u(15), u(15))), hx(("ffd166", "ff70a6", "06d6a0")[i % 3]), lw=2)
        piece(mask(lambda d: d.chord((u(x - 95), u(y - 95), u(x + 95), u(y + 85)), 0, 180, fill=255)), hx("4cc9f0"), lw=3)
        piece(mask(ell(u(x), u(y - 5), u(95), u(20))), hx("ffffff"), lw=3, rim=False)
    if P.get("paper"):
        for n, (x, y, a) in enumerate(((880, 1190, .25), (180, 700, -.3), (930, 640, .5))):
            y += P["bob"](x + 200) - P["paper"] * .4; a += .15 * math.sin(P["t"] * 2 + n)
            R_ = lambda px, py: (u(x + px * math.cos(a) - py * math.sin(a)), u(y + px * math.sin(a) + py * math.cos(a)))
            piece(mask(lambda d: d.polygon([R_(-62, -80), R_(62, -80), R_(62, 80), R_(-62, 80)], fill=255)), hx("fffdf5"), k=.9, lw=3, rim=False)
            for q in range(5):
                comp(hx("7a8fc9"), mask(lambda d: d.line((R_(-42, -48 + q * 24), R_(42 - 14 * (q % 2), -48 + q * 24)), fill=255, width=u(6))))
    # ---------------------------------------------------------------- the kid (slimmer, organic)
    cx, base = 540 + P["bx"], 1750 + P["by"]
    E = EXPR[P["expr"]]
    SKIN, ORANGE, HAIR, PANTS = hx("ffe1c9"), hx("ff7a1a"), hx("4a2a17"), hx("2a3566")
    for sx in (-1, 1):   # legs: slim, slight taper, rounded sneakers
        piece(tube([(cx + sx * 40, base - 330), (cx + sx * 46, base - 200), (cx + sx * 52, base - 80)], 60, 48), PANTS)
        piece(mask(lambda d, sx=sx: d.rounded_rectangle((u(cx + sx * 58 - 52), u(base - 84), u(cx + sx * 58 + 54), u(base - 24)), u(30), fill=255)), hx("f6f6f6"), k=0.82)
        piece(mask(lambda d, sx=sx: d.rounded_rectangle((u(cx + sx * 58 - 52), u(base - 38), u(cx + sx * 58 + 54), u(base - 24)), u(7), fill=255)), hx("ff7a1a"), rim=False, lw=2)
    # back arm (relaxed, bent elbow)
    # hoodie: fitted, rounded shoulders, slight waist, hem
    body = blob([(cx - 112, base - 665), (cx - 40, base - 690), (cx + 40, base - 690), (cx + 112, base - 665), (cx + 128, base - 560),
                 (cx + 118, base - 420), (cx + 124, base - 330), (cx, base - 318), (cx - 124, base - 330), (cx - 118, base - 420),
                 (cx - 128, base - 560)])
    piece(body, ORANGE, k=0.74)
    piece(blob([(cx - 124, base - 352), (cx, base - 342), (cx + 124, base - 352), (cx + 126, base - 318), (cx, base - 305), (cx - 126, base - 318)]),
          dark(ORANGE, 0.85), rim=False, lw=2)
    piece(blob([(cx - 72, base - 450), (cx + 72, base - 450), (cx + 88, base - 372), (cx - 88, base - 372)]), dark(ORANGE, 0.9), rim=False, lw=2)
    # fold lines (soft creases)
    fold = Image.new("L", (W, H), 0); df = ImageDraw.Draw(fold)
    for a, c, b in (((cx - 100, base - 600), (cx - 80, base - 540), (cx - 96, base - 480)), ((cx + 96, base - 470), (cx + 80, base - 420), (cx + 100, base - 380))):
        df.line([(u(x), u(y)) for x, y in qb(a, c, b)], fill=255, width=u(4))
    comp(dark(ORANGE, 0.7), fold)
    for sx in (-1, 1):
        st = tube([(cx + sx * 26, base - 680), (cx + sx * 30, base - 620), (cx + sx * 26, base - 575)], 8, 8)
        piece(st, hx("fff1e0"), rim=False, lw=1)
    logo = mask(lambda d: [ell(u(cx + 6), u(base - 535), u(22), u(29))(d), limb((u(cx + 1), u(base - 508)), (u(cx - 12), u(base - 466)), u(11))(d)])
    comp((255, 255, 255), logo)
    # hood behind neck
    piece(blob([(cx - 95, base - 690), (cx - 60, base - 735), (cx + 60, base - 735), (cx + 95, base - 690), (cx, base - 660)]), dark(ORANGE, 0.9), lw=2)
    el, ha, op_ = P["arm"]
    front_arm = lambda: arm((cx - 112, base - 635), (cx + el[0], base + el[1]), (cx + ha[0] + P["wave"], base + ha[1] + P["wave"] * .5), ORANGE, SKIN, op_)
    if not P["front"]:
        front_arm()
    # raised arm with the spoon (curved)
    cx += P["adx"]; base += P["ady"]
    piece(tube([(cx + 112, base - 640), (cx + 190, base - 700), (cx + 245, base - 815)], 50, 42), ORANGE)
    g = mask(ell(u(cx + 290), u(base - 1060), u(140), u(140)))
    soft(g, hx("d4a3ff"), u(65), 0.95)
    piece(tube([(cx + 268, base - 830), (cx + 280, base - 920), (cx + 290, base - 990)], 22, 18), hx("e8eef6"), k=0.7, lw=2)
    piece(blob([(cx + 290, base - 1140), (cx + 340, base - 1100), (cx + 345, base - 1030), (cx + 312, base - 985), (cx + 268, base - 985),
                (cx + 238, base - 1030), (cx + 242, base - 1100)]), hx("e8eef6"), k=0.66, lw=2)
    soft(mask(ell(u(cx + 291), u(base - 1062), u(28), u(44))), hx("b45cff"), u(5))
    soft(mask(ell(u(cx + 291), u(base - 1062), u(13), u(22))), (255, 255, 255), u(9))
    for i in range(9):
        a = i * 0.7 + 0.3; rr = 120 + (i % 3) * 32
        x, y, sz = cx + 291 + rr * math.cos(a), base - 1062 + rr * math.sin(a), (13 + (i % 3) * 7) * P["tw"](i)
        st = mask(lambda d: d.polygon([(u(px), u(py)) for px, py in
                 qb((x, y - sz), (x, y), (x + sz, y)) + qb((x + sz, y), (x, y), (x, y + sz))[1:] + qb((x, y + sz), (x, y), (x - sz, y))[1:] + qb((x - sz, y), (x, y), (x, y - sz))[1:]], fill=255))
        soft(st, hx("fff4c0"), u(4)); comp((255, 255, 255), st)
    # hand gripping (mitten + thumb)
    piece(blob([(cx + 238, base - 845), (cx + 275, base - 860), (cx + 302, base - 835), (cx + 295, base - 795), (cx + 255, base - 785), (cx + 232, base - 810)]), SKIN, lw=2)
    piece(blob([(cx + 268, base - 862), (cx + 290, base - 880), (cx + 300, base - 860), (cx + 285, base - 845)]), SKIN, lw=2, rim=False)

    cx -= P["adx"]; base -= P["ady"]
    # head
    cx += P["hdx"]; base += P["hdy"]
    hy = base - 880
    before = canvas.copy()
    piece(tube([(cx, base - 700), (cx, base - 770)], 60, 56), dark(SKIN, 0.9), rim=False, lw=2)
    face = blob([(cx - 165, hy - 30), (cx - 150, hy - 140), (cx - 60, hy - 195), (cx + 60, hy - 195), (cx + 150, hy - 140), (cx + 165, hy - 30),
                 (cx + 150, hy + 70), (cx + 95, hy + 150), (cx, hy + 190), (cx - 95, hy + 150), (cx - 150, hy + 70)])
    for sx in (-1, 1):
        piece(blob([(cx + sx * 150, hy - 10), (cx + sx * 185, hy - 5), (cx + sx * 190, hy + 50), (cx + sx * 160, hy + 75)]), SKIN, rim=False, lw=2)
    piece(face, SKIN, k=0.87, light=(-1, -0.2))
    # hair: cap + curved locks (top spikes and falling bangs)
    hair_fns = [lambda d: d.polygon([(u(x), u(y)) for x, y in cr([(cx - 185, hy + 10), (cx - 195, hy - 130), (cx - 110, hy - 225), (cx, hy - 245),
                                                                        (cx + 115, hy - 225), (cx + 195, hy - 130), (cx + 185, hy + 10), (cx, hy - 90)])], fill=255)]
    spikes = [((cx - 190, hy - 90), (cx - 140, hy - 190), (cx - 255, hy - 175), (-20, -20)),
              ((cx - 150, hy - 180), (cx - 60, hy - 225), (cx - 175, hy - 300), (-15, -15)),
              ((cx - 70, hy - 220), (cx + 30, hy - 235), (cx - 40, hy - 335), (-10, -10)),
              ((cx + 10, hy - 235), (cx + 110, hy - 215), (cx + 90, hy - 330), (15, -10)),
              ((cx + 90, hy - 220), (cx + 175, hy - 160), (cx + 225, hy - 270), (20, -5)),
              ((cx + 160, hy - 170), (cx + 195, hy - 70), (cx + 265, hy - 140), (20, 5))]
    bangs = [((cx - 175, hy - 120), (cx - 110, hy - 120), (cx - 168, hy + 20), (-10, 5)),
             ((cx - 125, hy - 125), (cx - 45, hy - 125), (cx - 100, hy + 30), (-8, 8)),
             ((cx - 60, hy - 130), (cx + 20, hy - 130), (cx - 20, hy + 5), (-6, 8)),
             ((cx + 5, hy - 130), (cx + 85, hy - 125), (cx + 60, hy + 35), (8, 8)),
             ((cx + 70, hy - 125), (cx + 150, hy - 120), (cx + 135, hy + 15), (10, 6)),
             ((cx + 130, hy - 120), (cx + 182, hy - 100), (cx + 182, hy + 40), (12, 0))]
    for bl, br, tip, bend in spikes + bangs:
        hair_fns.append(lock(bl, br, tip, bend))
    hair = mask(lambda d: [f(d) for f in hair_fns])
    bang_m = mask(lambda d: [lock(*b)(d) for b in bangs])
    fsh = ImageChops.multiply(ImageChops.offset(bang_m, u(6), u(24)), face)
    comp(dark(SKIN, 0.83), fsh)
    piece(hair, HAIR, k=0.66, light=(-1, -1))
    # hair shine: small curved streaks
    shine = Image.new("L", (W, H), 0); ds = ImageDraw.Draw(shine)
    for a, c, b in (((cx - 120, hy - 175), (cx - 90, hy - 200), (cx - 50, hy - 205)), ((cx - 30, hy - 210), (cx + 10, hy - 215), (cx + 40, hy - 210))):
        ds.line([(u(x), u(y)) for x, y in qb(a, c, b)], fill=255, width=u(9))
    comp(hx("8c5c3e"), ImageChops.multiply(shine, hair))
    ears = mask(lambda d: [ell(u(cx + q * 168), u(hy + 30), u(40), u(52))(d) for q in (-1, 1)])
    eyes(P, E, cx, hy, bang_m)
    ln(qb((cx + 6, hy + 100), (cx + 10, hy + 112), (cx, hy + 116)), 5, dark(SKIN, 0.72))
    mouth_(P, E, cx, hy)
    P["_skin"] = ImageChops.subtract(face, hair)
    extras(P, E, cx, hy)
    if P["tilt"]:
        hm = grow(ImageChops.lighter(ImageChops.lighter(face, hair), ears), 3 * S)
        d_ = ImageChops.difference(before, canvas).convert("L").point(lambda v: 255 if v > 3 else 0)
        hm = ImageChops.lighter(hm, d_)
        piv = (u(cx), u(base - 700))
        lay = canvas.rotate(P["tilt"], Image.BICUBIC, center=piv); rm = hm.rotate(P["tilt"], Image.BICUBIC, center=piv)
        canvas = before; compimg(lay, rm)
    cx -= P["hdx"]; base -= P["hdy"]
    if P["front"]:
        front_arm()

    return canvas


def finish_masks():
    lm = mask(ell(u(1000), u(140), u(380), u(380))).filter(ImageFilter.GaussianBlur(u(120))).point(lambda v: int(v * 0.3))
    vig = Image.new("L", (W, H), 85); ImageDraw.Draw(vig).ellipse((u(-220), u(-120), u(1300), u(2040)), fill=0)
    return lm, vig.filter(ImageFilter.GaussianBlur(u(130)))


def finish(img, fm):
    lm, vm = fm
    img = Image.composite(Image.new("RGB", img.size, hx("ffd59e")), img, lm)
    return Image.composite(Image.new("RGB", img.size, (20, 25, 60)), img, vm)
