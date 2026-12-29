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
    c = small.resize(c.size, Image.BILINEAR).point(lambda v: min(255, max(0, (v - 60) * 3)))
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
    c = cr(pts, 40, closed=False) + [pts[-1]]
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
        ln(qb(inn, ((inn[0] + out[0]) / 2, min(inn[1], out[1]) - 8), out), 11, dark(hx(P.get("_brow", "4a2a17")), 0.6))
        if E.get("blush", 0.8):
            bl = mask(ell(u(cx + sx * 115), u(hy + 112), u(34), u(15))).filter(ImageFilter.GaussianBlur(u(9))).point(lambda v: int(v * .85 * E.get("blush", .8)))
            comp(hx("ff7f98"), ImageChops.multiply(bl, P["_skin"]) if P.get("_skin") else bl)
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
        grad_fill(iris, *[hx(c) for c in P.get("_iris", ("2b150b", "d08a44"))], u(iy - 44 * k), u(iy + 44 * k))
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
        if not P.get("_plain"):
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
        y -= 10; h = 24 + 26 * mo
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


# ====================================================================== CAST
# leg = extra height, bw = body width factor, top: hoodie | shirt | dress | suit
CAST = {
    "kid":     dict(hair="spiky", hc="4a2a17", iris=("2b150b", "d08a44"), top="hoodie", tc="ff7a1a", pants="2a3566", leg=0, bw=1.0),
    "lily":    dict(hair="pigtails", hc="d9573f", iris=("0b3b2b", "4fd08a"), top="dress", tc="35b8c9", pants="fff1e0", leg=-20, bw=0.92, lashes=True, freckles=True),
    "mom":     dict(hair="long", hc="6b3a20", iris=("2b150b", "b8763a"), top="shirt", tc="e85d75", pants="3b4a7a", leg=120, bw=1.02, lashes=True, apron="fff4e3"),
    "dad":     dict(hair="short", hc="33211a", iris=("1a1a2b", "5a7fb8"), top="shirt", tc="4c8c5a", pants="5b4a3a", leg=150, bw=1.28, stubble=True, thick=True),
    "teacher": dict(hair="bun", hc="2b2438", iris=("24123b", "9b6bd6"), top="suit", tc="6a5acd", pants="2e2a48", leg=120, bw=0.98, lashes=True, glasses="2b2438"),
    "grandma": dict(hair="granny", hc="d6d3df", iris=("23303b", "7fa8c0"), top="dress", tc="9a6fb0", pants="e9d9c8", leg=20, bw=1.15, glasses="c9973a", wrinkles=True),
}


def hair_back(sp, cx, hy):
    H_ = hx(sp["hc"])
    st = sp["hair"]
    if st == "pigtails":
        for q in (-1, 1):
            piece(blob([(cx + q * 150, hy - 90), (cx + q * 235, hy - 110), (cx + q * 285, hy - 10), (cx + q * 275, hy + 120), (cx + q * 235, hy + 215),
                        (cx + q * 215, hy + 120), (cx + q * 180, hy + 40)]), H_, k=0.68)
            piece(mask(ell(u(cx + q * 178), u(hy - 72), u(24), u(28))), hx("ffd166"), lw=2)
    elif st == "long":
        piece(blob([(cx - 185, hy - 80), (cx - 120, hy - 220), (cx + 120, hy - 220), (cx + 185, hy - 80), (cx + 205, hy + 90), (cx + 215, hy + 250),
                    (cx + 130, hy + 285), (cx, hy + 260), (cx - 130, hy + 285), (cx - 215, hy + 250), (cx - 205, hy + 90)]), H_, k=0.66)
    elif st in ("bun", "granny"):
        piece(mask(ell(u(cx + (55 if st == "bun" else 0)), u(hy - 270), u(82), u(74))), H_, k=0.68)


def hair_front(sp, cx, hy):
    """returns list of draw functions for cap + locks, and the fringe locks alone."""
    st = sp["hair"]
    cap = lambda pts: (lambda d: d.polygon([(u(x), u(y)) for x, y in cr(pts)], fill=255))
    L = lambda a, b, t, bd=(0, 0): ((cx + a[0], hy + a[1]), (cx + b[0], hy + b[1]), (cx + t[0], hy + t[1]), bd)
    base_cap = [(-185, 10), (-195, -130), (-110, -225), (0, -245), (115, -225), (195, -130), (185, 10), (0, -90)]
    top = []
    if st == "spiky":
        top = [L((-190, -90), (-140, -190), (-255, -175), (-20, -20)), L((-150, -180), (-60, -225), (-175, -300), (-15, -15)), L((-70, -220), (30, -235), (-40, -335), (-10, -10)),
               L((10, -235), (110, -215), (90, -330), (15, -10)), L((90, -220), (175, -160), (225, -270), (20, -5)), L((160, -170), (195, -70), (265, -140), (20, 5))]
        fr = [L((-175, -120), (-110, -120), (-168, 20), (-10, 5)), L((-125, -125), (-45, -125), (-100, 30), (-8, 8)), L((-60, -130), (20, -130), (-20, 5), (-6, 8)),
              L((5, -130), (85, -125), (60, 35), (8, 8)), L((70, -125), (150, -120), (135, 15), (10, 6)), L((130, -120), (182, -100), (182, 40), (12, 0))]
    elif st == "pigtails":
        fr = [L((-185, -120), (-105, -130), (-172, 60), (-12, 0)), L((-140, -140), (-50, -140), (-98, -8), (-4, 8)), L((-75, -140), (15, -140), (-32, -4), (0, 8)),
              L((-10, -140), (80, -140), (34, -4), (0, 8)), L((55, -140), (145, -140), (100, -8), (4, 8)), L((105, -130), (185, -120), (172, 60), (12, 0))]
    elif st == "long":
        fr = [L((-20, -215), (90, -190), (-178, 40), (-70, -40)), L((-60, -200), (40, -200), (-120, -5), (-50, -20)), L((20, -210), (130, -190), (178, 60), (50, -40)), L((60, -180), (150, -150), (128, -10), (30, -20))]
    elif st == "short":
        base_cap = [(-178, 0), (-185, -130), (-120, -215), (0, -238), (130, -222), (188, -130), (178, 0), (130, -105), (0, -125), (-130, -105)]
        top = [L((-60, -215), (40, -230), (70, -290), (0, -20)), L((20, -225), (120, -205), (165, -268), (10, -15))]
        fr = [L((-150, -130), (-60, -150), (-128, -55), (-6, 4)), L((-80, -150), (30, -155), (-30, -70), (-6, 6)), L((10, -155), (110, -145), (75, -72), (6, 6)), L((90, -145), (165, -120), (150, -50), (6, 4))]
    elif st == "bun":
        fr = [L((-30, -215), (60, -200), (-172, 0), (-60, -50)), L((10, -210), (110, -195), (174, 10), (45, -50)), L((-180, -60), (-150, -80), (-176, 110), (-12, 0)), L((150, -80), (180, -60), (176, 110), (12, 0))]
    else:
        fr = [L((-120, -170), (0, -210), (-165, -10), (-40, -30)), L((0, -210), (120, -170), (165, -10), (40, -30)), L((-60, -180), (60, -180), (0, -95), (0, 0))]
    return [cap([(cx + a, hy + b) for a, b in base_cap])] + [lock(*k) for k in top + fr], [lock(*k) for k in fr]


def spoon_arm(P, cx, base, col, skin):
    cx += P["adx"]; base += P["ady"]
    piece(tube([(cx + 112, base - 640), (cx + 190, base - 700), (cx + 245, base - 815)], 50, 42), col)
    if not P.get("dead"):
        soft(mask(ell(u(cx + 290), u(base - 1060), u(140), u(140))), hx("d4a3ff"), u(65), 0.95)
    piece(tube([(cx + 268, base - 830), (cx + 280, base - 920), (cx + 290, base - 990)], 22, 18), hx("e8eef6"), k=0.7, lw=2)
    piece(blob([(cx + 290, base - 1140), (cx + 340, base - 1100), (cx + 345, base - 1030), (cx + 312, base - 985), (cx + 268, base - 985),
                (cx + 238, base - 1030), (cx + 242, base - 1100)]), hx("e8eef6"), k=0.66, lw=2)
    soft(mask(ell(u(cx + 291), u(base - 1062), u(28), u(44))), hx("8d929c" if P.get("dead") else "b45cff"), u(5))
    if not P.get("dead"): soft(mask(ell(u(cx + 291), u(base - 1062), u(13), u(22))), (255, 255, 255), u(9))
    for i in range(0 if P.get("dead") else 9):
        a = i * 0.7 + 0.3; rr = 120 + (i % 3) * 32
        x, y, z = cx + 291 + rr * math.cos(a), base - 1062 + rr * math.sin(a), (13 + (i % 3) * 7) * P["tw"](i)
        q = [(x, y - z), (x + z, y), (x, y + z), (x - z, y)]
        st = mask(lambda d: d.polygon([(u(px), u(py)) for n in range(4) for px, py in qb(q[n], (x, y), q[(n + 1) % 4])], fill=255))
        soft(st, hx("fff4c0"), u(4)); comp((255, 255, 255), st)
    piece(blob([(cx + 238, base - 845), (cx + 275, base - 860), (cx + 302, base - 835), (cx + 295, base - 795), (cx + 255, base - 785), (cx + 232, base - 810)]), skin, lw=2)
    piece(blob([(cx + 268, base - 862), (cx + 290, base - 880), (cx + 300, base - 860), (cx + 285, base - 845)]), skin, lw=2, rim=False)


def draw_char(name, P, x=540, y=1750, size=1.0):
    """Same as _draw_char but at any size (everything, line width included, scales together)."""
    global S
    keep = S
    S = S * size
    try:
        _draw_char(name, P, x / size, y / size)
    finally:
        S = keep


def _draw_char(name, P, x, y):
    """Draw one cast member with feet at (x, y). P: t, expr, arm, arm2 (names in ARMS, or None + spoon=True), tilt, wave, blink, mouth, look..."""
    global canvas
    sp = CAST[name]
    P = {**dict(t=0, expr="happy", arm="down", arm2="down", spoon=False, tilt=0, wave=0, blink=False, mouth=0, look=(0, 0), adx=0, ady=0, hdx=0, hdy=0, tw=lambda i: 1), **P}
    E = EXPR[P["expr"]]
    SKIN, TOP, PAN = hx("ffe1c9"), hx(sp["tc"]), hx(sp["pants"])
    cx, foot, base, bw = x, y, y - sp["leg"], sp["bw"]
    X = lambda v: cx + v * bw
    dress = sp["top"] == "dress"
    for q in (-1, 1):
        ph = P.get("step")
        fx_, fy_ = (0, 0) if ph is None else (58 * math.cos(ph + (q > 0) * math.pi), -max(0, 62 * math.sin(ph + (q > 0) * math.pi)))
        foot0, foot = foot, foot + fy_
        piece(tube([(X(q * 40), base - 330), (X(q * 44) + fx_ * .6 + (14 if ph is not None else 0), (base + foot0) / 2 - 200 + fy_ * .6), (X(q * 48) + fx_, foot - 80)], 46 if dress else 60 * min(bw, 1.15), 42 if dress else 48), PAN)
        sx = X(q * 48) + q * 8 + fx_
        shoe = hx("f6f6f6") if name in ("kid", "lily") else hx("4a3328")
        piece(mask(rrect(u(sx - 52), u(foot - 84), u(sx + 54), u(foot - 24), u(30))), shoe, k=0.8)
        piece(mask(rrect(u(sx - 52), u(foot - 38), u(sx + 54), u(foot - 24), u(7))), TOP if name in ("kid", "lily") else dark(shoe, .6), rim=False, lw=2)
        foot = foot0
    hx0, hy = cx + P["hdx"], base - 880 + P["hdy"]
    if sp["hair"] in ("long",):
        hair_back(sp, hx0, hy)
    if dress:
        body = blob([(X(-100), base - 665), (X(-36), base - 690), (X(36), base - 690), (X(100), base - 665), (X(98), base - 540), (X(120), base - 420), (X(178), base - 240),
                     (X(90), base - 222), (X(0), base - 232), (X(-90), base - 222), (X(-178), base - 240), (X(-120), base - 420), (X(-98), base - 540)])
    else:
        body = blob([(X(-112), base - 665), (X(-40), base - 690), (X(40), base - 690), (X(112), base - 665), (X(128), base - 560), (X(118), base - 420), (X(124), base - 330),
                     (X(0), base - 318), (X(-124), base - 330), (X(-118), base - 420), (X(-128), base - 560)])
    piece(body, TOP, k=0.74)
    if sp["top"] == "hoodie":
        piece(blob([(X(-124), base - 352), (X(0), base - 342), (X(124), base - 352), (X(126), base - 318), (X(0), base - 305), (X(-126), base - 318)]), dark(TOP, .85), rim=False, lw=2)
        piece(blob([(X(-72), base - 450), (X(72), base - 450), (X(88), base - 372), (X(-88), base - 372)]), dark(TOP, .9), rim=False, lw=2)
        for q in (-1, 1):
            piece(tube([(X(q * 26), base - 680), (X(q * 30), base - 620), (X(q * 26), base - 575)], 8, 8), hx("fff1e0"), rim=False, lw=1)
        comp((255, 255, 255), mask(lambda d: [ell(u(cx + 6), u(base - 535), u(22), u(29))(d), limb((u(cx + 1), u(base - 508)), (u(cx - 12), u(base - 466)), u(11))(d)]))
        piece(blob([(X(-95), base - 690), (X(-60), base - 735), (X(60), base - 735), (X(95), base - 690), (X(0), base - 660)]), dark(TOP, .9), lw=2)
    elif sp["top"] == "suit":
        piece(blob([(X(-44), base - 690), (X(44), base - 690), (X(0), base - 500)]), hx("fffaf2"), rim=False, lw=2)
        for q in (-1, 1):
            piece(mask(poly([(u(X(q * 48)), u(base - 698)), (u(X(q * 84)), u(base - 630)), (u(X(q * 52)), u(base - 606)), (u(X(q * 2)), u(base - 492))])), dark(TOP, .85), rim=False, lw=2)
        for yy in (450, 400):
            comp(hx("ffd166"), mask(ell(u(cx), u(base - yy), u(8), u(8))))
    elif dress:
        ln(qb((X(-104), base - 480), (cx, base - 460), (X(104), base - 480)), 16, dark(TOP, .7))
        for q in (-1, 1):
            piece(blob([(cx, base - 682), (X(q * 62), base - 700), (X(q * 74), base - 648), (X(q * 24), base - 632)]), hx("fffaf2"), rim=False, lw=2)
    else:
        piece(blob([(X(-46), base - 694), (X(46), base - 694), (cx, base - 634)]), SKIN, rim=False, lw=2)
        for q in (-1, 1):
            piece(mask(poly([(u(X(q * 46)), u(base - 704)), (u(X(q * 70)), u(base - 652)), (u(X(q * 34)), u(base - 612)), (u(cx), u(base - 640))])), dark(TOP, .88), rim=False, lw=2)
        if not sp.get("apron"):
            ln([(cx, base - 634), (cx, base - 335)], 4, dark(TOP, .6))
            for yy in (570, 500, 430, 360):
                comp(hx("fff4e0"), mask(ell(u(cx), u(base - yy), u(7), u(7))))
    if sp.get("apron"):
        AP = hx(sp["apron"])
        for q in (-1, 1):
            ln([(X(q * 58), base - 560), (X(q * 74), base - 680)], 13, dark(AP, .85))
        piece(blob([(X(-66), base - 572), (X(66), base - 572), (X(78), base - 470), (X(112), base - 430), (X(112), base - 240), (cx, base - 226), (X(-112), base - 240), (X(-112), base - 430), (X(-78), base - 470)]), AP, k=.88, rim=False)
        piece(mask(lambda d: d.chord((u(cx - 52), u(base - 440), u(cx + 52), u(base - 330)), 0, 180, fill=255)), dark(AP, .92), rim=False, lw=2)
    shoulder = 112 * bw

    def free(q, a):
        el, ha, op = ARMS[a] if isinstance(a, str) else a
        k = bw if q else 1
        arm((cx - q * shoulder, base - 635), (cx + q * (el[0] * 1.0 - (shoulder - 112)), base + el[1]), (cx + q * (ha[0] - (shoulder - 112)) + P["wave"], base + ha[1] + P["wave"] * .5), TOP, SKIN, op)
    # ARMS are defined for the screen-left arm (negative x); q=1 keeps them, q=-1 mirrors them
    late = []
    for q, a in ((1, P["arm"]), (-1, None if P["spoon"] else P["arm2"])):
        if a is None:
            continue
        if a == "cheek" or (a == "up" and sp["hair"] in ("pigtails", "long")):
            late.append((q, a))
        else:
            free(q, a)
    if P["spoon"] and not P.get("front"):
        spoon_arm(P, cx, base, TOP, SKIN)
    # ---- head
    cx = hx0
    before = canvas.copy()
    if sp["hair"] not in ("long",):
        hair_back(sp, cx, hy)
    piece(tube([(cx, base - 700), (cx, base - 770)], 60, 56), dark(SKIN, .9), rim=False, lw=2)
    jaw = 1.0 if not sp.get("thick") else 1.12
    face = blob([(cx - 165, hy - 30), (cx - 150, hy - 140), (cx - 60, hy - 195), (cx + 60, hy - 195), (cx + 150, hy - 140), (cx + 165, hy - 30),
                 (cx + 150 * min(jaw, 1.05), hy + 70), (cx + 95 * jaw, hy + 150), (cx, hy + 190), (cx - 95 * jaw, hy + 150), (cx - 150 * min(jaw, 1.05), hy + 70)])
    for q in (-1, 1):
        piece(blob([(cx + q * 150, hy - 10), (cx + q * 185, hy - 5), (cx + q * 190, hy + 50), (cx + q * 160, hy + 75)]), SKIN, rim=False, lw=2)
    piece(face, SKIN, k=0.87, light=(-1, -0.2))
    if sp.get("stubble"):
        jawl = blob([(cx - 172, hy + 48), (cx - 128, hy + 92), (cx - 70, hy + 96), (cx, hy + 84), (cx + 70, hy + 96), (cx + 128, hy + 92), (cx + 172, hy + 48),
                     (cx + 180, hy + 230), (cx - 180, hy + 230)]).filter(ImageFilter.GaussianBlur(u(5)))
        comp(hx("8a6a5c"), ImageChops.multiply(jawl, face).point(lambda v: int(v * .34)))
    fns, frf = hair_front(sp, cx, hy)
    hair = mask(lambda d: [f(d) for f in fns]); bang_m = mask(lambda d: [f(d) for f in frf])
    comp(dark(SKIN, .83), ImageChops.multiply(ImageChops.offset(bang_m, u(6), u(20)), face))
    piece(hair, hx(sp["hc"]), k=.66 if sp["hair"] != "granny" else .8, light=(-1, -1))
    shine = tuple(min(255, int(v * 1.35 + 28)) for v in hx(sp["hc"]))
    for a, c, b in (((-120, -175), (-90, -200), (-50, -205)), ((-30, -210), (10, -215), (40, -210))):
        ln(qb((cx + a[0], hy + a[1]), (cx + c[0], hy + c[1]), (cx + b[0], hy + b[1])), 9, shine)
    if sp.get("hat"):
        draw_hat(sp["hat"], cx, hy, sp.get("hatc", "e63946"))
    P["_iris"], P["_brow"], P["_plain"], P["_skin"] = sp["iris"], sp["hc"], sp.get("thick"), ImageChops.subtract(face, hair)
    eyes(P, E, cx, hy, bang_m)
    if sp.get("lashes") and not P["blink"] and E["eye"] != "arc":
        for q in (-1, 1):
            if E.get("wink") and q == 1:
                continue
            for dy, L_ in ((-34, 26), (-18, 22)):
                ln([(cx + q * 112, hy + 45 + dy * E["eye"]), (cx + q * (112 + L_), hy + 45 + dy * E["eye"] - 14)], 6, (38, 18, 12))
    if sp.get("freckles"):
        for q in (-1, 1):
            for a, b in ((92, 108), (112, 102), (104, 120)):
                comp(hx("e39a78"), mask(ell(u(cx + q * a), u(hy + b), u(4), u(4))))
    if sp.get("wrinkles"):
        for q in (-1, 1):
            ln(qb((cx + q * 62, hy + 112), (cx + q * 76, hy + 128), (cx + q * 72, hy + 146)), 4, dark(SKIN, .74))
    ln(qb((cx + 6, hy + 100), (cx + 10, hy + 112), (cx, hy + 116)), 5, dark(SKIN, .72))
    mouth_(P, E, cx, hy)
    if sp.get("glasses"):
        G = hx(sp["glasses"])
        for q in (-1, 1):
            r = mask(ell(u(cx + q * 72), u(hy + 50), u(64), u(66)))
            comp((255, 255, 255), r.point(lambda v: v * 26 // 255))
            comp(G, ImageChops.subtract(grow(r, 7 * S), r))
            ln([(cx + q * 136, hy + 42), (cx + q * 166, hy + 30)], 7, G)
        ln(qb((cx - 12, hy + 46), (cx, hy + 36), (cx + 12, hy + 46)), 7, G)
    P["_skin"] = ImageChops.subtract(face, hair)
    extras(P, E, cx, hy)
    if P["tilt"]:
        d_ = ImageChops.difference(before, canvas).convert("L").point(lambda v: 255 if v > 6 else 0)
        d_ = ImageChops.lighter(d_, ImageChops.lighter(face, hair))
        piv = (u(cx), u(base - 700))
        lay, rm = canvas.rotate(P["tilt"], Image.BICUBIC, center=piv), d_.rotate(P["tilt"], Image.BICUBIC, center=piv)
        canvas = before; compimg(lay, rm)
    cx = x
    if P["spoon"] and P.get("front"):
        spoon_arm(P, cx, base, TOP, SKIN)
    for q, a in late:
        free(q, a)


# ====================================================================== SETS (floor line ~1330, feet ~1750)
def _full(): return Image.new("L", (W, H), 255)
def _r(x0, y0, x1, y1, r=0): return mask(rrect(u(x0), u(y0), u(x1), u(y1), u(r)))
def _g(m, a, b, y0, y1): grad_fill(m, hx(a), hx(b), u(y0), u(y1))
def _q(pts): return mask(poly([(u(x), u(y)) for x, y in pts]))


def _window(x0, y0, x1, y1, frame="fffaf0", curtain=None):
    _g(_r(x0 - 16, y0 - 16, x1 + 16, y1 + 16, 10), frame, "e3d6c6", y0, y1)
    w = _r(x0, y0, x1, y1, 4); _g(w, "3f86ea", "ffe9c4", y0, y1)
    cl = mask(lambda d: [ell(u(x0 + (x1 - x0) * a), u(y1 - 70 - b), u(r), u(r * .8))(d) for a, b, r in ((.2, 10, 60), (.42, 40, 75), (.68, 5, 62))])
    soft(ImageChops.multiply(cl, w), (255, 255, 255), u(3), .92)
    gr = mask(lambda d: [ell(u(x0 + (x1 - x0) * a), u(y1 + 10), u(90), u(50))(d) for a in (.1, .5, .95)]); comp(hx("63b85a"), ImageChops.multiply(gr, w))
    comp(hx(frame), _r((x0 + x1) / 2 - 7, y0, (x0 + x1) / 2 + 7, y1)); comp(hx(frame), _r(x0, (y0 + y1) / 2 - 7, x1, (y0 + y1) / 2 + 7))
    if curtain:
        for q, xx in ((1, x0 - 40), (-1, x1 + 40)):
            c = blob([(xx, y0 - 40), (xx + q * 130, y0 - 40), (xx + q * 95, (y0 + y1) / 2), (xx + q * 50, y1 - 20), (xx + q * 70, y1 + 60), (xx - q * 5, y1 + 60)])
            _g(c, curtain, "%02x%02x%02x" % dark(hx(curtain), .75), y0 - 40, y1 + 60)
            for o in (28, 58): ln(qb((xx + q * o * 1.3, y0 - 20), (xx + q * o, (y0 + y1) / 2), (xx + q * o * .7, y1 + 40)), 5, dark(hx(curtain), .78))
        comp(hx("8a6a4a"), _r(x0 - 70, y0 - 58, x1 + 70, y0 - 42, 8))


def _light(x0, x1, y0):
    """sunbeam from a window + its patch on the floor"""
    soft(_q([(x0, y0), (x1, y0), (x1 + 260, 1800), (x0 + 120, 1800)]), hx("fff0c4"), u(30), .20)
    soft(_q([(x0 + 60, 1430), (x1 + 100, 1430), (x1 + 250, 1660), (x0 + 130, 1660)]), hx("fff3cf"), u(10), .40)


def _planks(a, b, y0=1330, line=None):
    _g(_r(0, y0, 1080, 1930), a, b, y0, 1920)
    for i in range(-8, 20):
        ln([(540 + (i * 100 - 540) * .75, y0), (540 + (i * 100 - 540) * 2.1, 1930)], 4, hx(line))
    soft(_r(0, y0, 1080, y0 + 50), hx("3a2a2a"), u(22), .3)


def set_kitchen():
    _g(_full(), "ffeccb", "f7cfa0", 0, 1330)
    for yy in range(840, 1080, 60):
        for xx in range(0, 1080, 90): comp(hx("fff8ea" if (xx // 90 + yy // 60) % 2 else "bfe3e0"), _r(xx + 3, yy + 3, xx + 87, yy + 57, 5))
    _window(390, 400, 720, 780, curtain="ff8a7a")
    for x0, x1 in ((-20, 300), (800, 1100)):
        _g(_r(x0, 330, x1, 760, 14), "5fb0a8", "3f8a86", 330, 760)
        m = (x0 + x1) / 2
        for a, b in ((x0 + 22, m - 8), (m + 8, x1 - 22)):
            _g(_r(a, 356, b, 734, 10), "79c7bd", "52a09a", 356, 734)
        for q in (-24, 24): comp(hx("ffd98a"), _r(m + q - 5, 650, m + q + 5, 705, 5))
    _g(_r(0, 1115, 1080, 1345), "5fb0a8", "367a78", 1115, 1345)
    for x0 in (15, 285, 815):
        _g(_r(x0, 1140, x0 + 250, 1325, 10), "79c7bd", "4a9791", 1140, 1325); comp(hx("ffd98a"), _r(x0 + 90, 1160, x0 + 160, 1172, 5))
    _g(_r(555, 1100, 805, 1345, 8), "f4f4f6", "b9bdc8", 1100, 1345); _g(_r(585, 1175, 775, 1310, 14), "3b3f52", "20222f", 1175, 1310)
    for i in range(4): comp(hx("50556a"), mask(ell(u(605 + i * 50), u(1145), u(12), u(12))))
    _g(_r(-10, 1078, 1090, 1120, 6), "fff6e6", "d9c4a4", 1078, 1120)
    piece(_r(600, 985, 750, 1078, 16), hx("e85d4a"), lw=2); piece(_r(585, 968, 765, 990, 8), hx("c94737"), lw=2, rim=False)
    for i in range(3): soft(mask(ell(u(650 + i * 28), u(925 - i * 38), u(24 + i * 6), u(20 + i * 5))), (255, 255, 255), u(12), .5)
    for i, c in enumerate(("ffd166", "ef6f6c", "7bc86c")): piece(_r(60 + i * 75, 990 + i * 14, 120 + i * 75, 1078, 12), hx(c), lw=2); 
    _planks("e9b77f", "a86f43", line="bb8453"); _light(390, 720, 780)


def set_classroom():
    _g(_full(), "fdf3d8", "f0dcae", 0, 1330)
    _g(_r(0, 1090, 1080, 1330), "a9d3c2", "7fb3a2", 1090, 1330); comp(hx("8a5f3c"), _r(0, 1080, 1080, 1096))
    _g(_r(250, 380, 1130, 960, 10), "b07b4c", "7e5330", 380, 960); _g(_r(276, 406, 1130, 934, 4), "2f7a62", "1f5848", 406, 934)
    chalk = hx("e6f4ea")
    ln(cr([(330, 480), (380, 455), (420, 500), (470, 460), (520, 495), (570, 465)], 8, False), 6, chalk)
    for y in (540, 575, 610): ln([(330, y), (560 - (y % 50), y)], 5, chalk)
    comp(chalk, ImageChops.subtract(mask(ell(u(930), u(560), u(80), u(80))), mask(ell(u(930), u(560), u(75), u(75))))); ln([(930, 560), (930, 480)], 5, chalk); ln([(930, 560), (1000, 598)], 5, chalk)
    comp(hx("caa070"), _r(276, 934, 1130, 950)); comp((255, 255, 255), _r(480, 926, 530, 936, 3)); comp(hx("ffb3c1"), _r(560, 926, 600, 936, 3))
    _window(-60, 420, 170, 900)
    piece(mask(ell(u(640), u(270), u(62), u(62))), hx("fffdf6"), lw=5, rim=False); ln([(640, 270), (640, 228)], 7, LINE); ln([(640, 270), (670, 284)], 7, LINE)
    for i in range(9):
        xx = 260 + i * 95; comp(hx(("ff6b6b", "ffd166", "4ecdc4", "9b6bd6")[i % 4]), _q([(xx, 330), (xx + 70, 330), (xx + 35, 372)]))
    ln([(240, 330), (1110, 330)], 4, hx("8a5f3c"))
    _planks("d9a66c", "9c6a3e", line="b07e4e")
    for x0, y0, k in ((-60, 1230, 1.0), (770, 1230, 1.0)):
        for a in (30, 320): _g(_r(x0 + a, y0 + 60, x0 + a + 20, y0 + 330), "8d95a5", "5d6472", y0, y0 + 330)
        piece(_q([(x0 + 25, y0), (x0 + 345, y0), (x0 + 375, y0 + 62), (x0 - 5, y0 + 62)]), hx("f0be7c"), lw=2); piece(_r(x0 - 5, y0 + 62, x0 + 375, y0 + 84, 5), hx("c98f4e"), lw=2, rim=False)
    piece(_r(70, 1190, 190, 1222, 5), hx("4c8fe0"), lw=2); piece(_r(80, 1160, 180, 1190, 5), hx("ff7a6b"), lw=2)
    piece(mask(ell(u(960), u(1192), u(32), u(31))), hx("e63946"), lw=2); ln([(960, 1165), (968, 1145)], 6, hx("6b4a34"))
    _light(-20, 200, 900)


def set_bedroom(night=False):
    _g(_full(), "8fb7ea", "c9dcf5", 0, 1330)
    random.seed(9)
    for i in range(26):
        x, y = random.uniform(0, 1080), random.uniform(60, 1250); r = random.uniform(9, 16)
        pts = [(x + (r if j % 2 == 0 else r * .45) * math.sin(j * math.pi / 5), y - (r if j % 2 == 0 else r * .45) * math.cos(j * math.pi / 5)) for j in range(10)]
        comp(hx("a9c9f1"), _q(pts))
    _window(90, 380, 400, 800, curtain="ffb347")
    _g(_r(660, 640, 1100, 664, 6), "c98f5a", "a06c3c", 640, 664)
    xx = 690
    for c, w_, h_ in (("ef476f", 38, 150), ("ffd166", 46, 125), ("06d6a0", 34, 160), ("4c6ef5", 50, 138), ("ff924c", 36, 118)):
        piece(_r(xx, 640 - h_, xx + w_, 640, 4), hx(c), lw=2); xx += w_ + 5
    piece(mask(ell(u(1010), u(590), u(48), u(48))), hx("ff7043"), lw=2); ln(qb((962, 590), (1010, 612), (1058, 590)), 5, LINE)
    piece(_r(700, 300, 900, 450, 6), hx("26386e"), lw=3, rim=False)                                       # rocket poster
    piece(blob([(800, 322), (826, 365), (822, 410), (778, 410), (774, 365)]), hx("f4f4f8"), lw=2); comp(hx("58c4f0"), mask(ell(u(800), u(364), u(11), u(11)))); comp(hx("ffb627"), _q([(786, 412), (814, 412), (800, 440)]))
    _planks("e3b68a", "ad7a50", line="c0905f")
    _g(_r(590, 920, 1120, 1330, 40), "c98f5a", "8f5d33", 920, 1330)                                          # bed
    _g(_r(600, 1180, 1120, 1480, 30), "b57a48", "7e5230", 1180, 1480)
    piece(blob([(640, 1130), (720, 1060), (900, 1060), (960, 1130), (900, 1190), (700, 1190)]), hx("fffdf8"), k=.88, lw=2)
    piece(blob([(580, 1200), (760, 1150), (1000, 1160), (1130, 1150), (1130, 1430), (900, 1440), (700, 1430), (585, 1420)]), hx("4c78e0"), lw=2)
    for a in range(4): ln(qb((640 + a * 125, 1185), (630 + a * 125, 1300), (650 + a * 125, 1420)), 9, hx("7fa2f0"))
    rug = mask(ell(u(480), u(1745), u(430), u(105))); _g(rug, "ff9a8b", "e0685f", 1640, 1850); comp(hx("ffc2b5"), ImageChops.subtract(mask(ell(u(480), u(1745), u(370), u(84))), mask(ell(u(480), u(1745), u(350), u(76)))))
    piece(_r(60, 1330, 210, 1470, 12), hx("ffd166"), lw=2)
    for a, b, c in ((95, 1322, "ff5d8f"), (160, 1312, "58c4f0")): piece(mask(ell(u(a), u(b), u(34), u(34))), hx(c), lw=2)
    piece(_r(60, 1365, 210, 1470, 12), hx("ffd166"), lw=2)
    _light(90, 400, 800)


SETS = {"kitchen": set_kitchen, "classroom": set_classroom, "bedroom": set_bedroom}


def make_set(name):
    global canvas
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    if name == "street":
        random.seed(4)
        draw_bg()
        for x, y, k in ((300, 1222, 1.05), (690, 1222, 1.05), (495, 1212, 1.3)):
            small_house(x, y, k)
        canvas = canvas.filter(ImageFilter.GaussianBlur(u(1.6)))
        return canvas.copy()
    SETS[name]()
    canvas = canvas.filter(ImageFilter.GaussianBlur(u(1.6)))      # slight depth of field
    return canvas.copy()


def shadow(x, y=1750, w=200):
    soft(mask(ell(u(x), u(y - 18), u(w), u(30))), (60, 40, 40), u(16), .45)


# ====================================================================== CAT (sitting, facing us; ~900 tall at size 1)
def draw_cat(P, x, y, size=1.0):
    global S
    keep = S; S = S * size
    try:
        _cat(P, x / size, y / size)
    finally:
        S = keep


def small_house(x, y, k=1.0):
    piece(_r(x - 75 * k, y - 60 * k, x + 75 * k, y + 60 * k, 6), hx("fff1d6"), lw=3)
    piece(_q([(x - 98 * k, y - 55 * k), (x, y - 135 * k), (x + 98 * k, y - 55 * k)]), hx("d1495b"), lw=3)
    comp(hx("8a5a3c"), _r(x - 18 * k, y + 5 * k, x + 18 * k, y + 60 * k, 5))
    for q in (-1, 1): comp(hx("8fd3f4"), _r(x + q * 46 * k - 14 * k, y - 25 * k, x + q * 46 * k + 14 * k, y + 5 * k, 3))


def _cat(P, cx, base):
    t, mode, mo = P["t"], P.get("mouth", "meow"), P.get("mo", .5)
    C, L_, D = hx("8f97b8"), hx("f5efe6"), hx("666d92")
    w = 40 * math.sin(t * 3)
    piece(tube([(cx + 190, base - 70), (cx + 330, base - 120), (cx + 350 + w * .5, base - 290), (cx + 300 + w, base - 400)], 78, 54), C)
    piece(blob([(cx - 130, base - 520), (cx + 130, base - 520), (cx + 225, base - 230), (cx + 235, base - 40), (cx + 120, base - 8), (cx - 120, base - 8), (cx - 235, base - 40), (cx - 225, base - 230)]), C)
    comp(L_, blob([(cx - 70, base - 470), (cx + 70, base - 470), (cx + 105, base - 220), (cx, base - 90), (cx - 105, base - 220)]))
    for q in (-1, 1):
        piece(mask(ell(u(cx + q * 82), u(base - 42), u(70), u(42))), L_, lw=3)
        for a in (-20, 8): ln([(cx + q * 82 + a, base - 34), (cx + q * 82 + a, base - 12)], 5, LINE)
    hy = base - 640 + 6 * math.sin(t * 5)
    for q in (-1, 1):
        piece(blob([(cx + q * 95, hy - 165), (cx + q * 200, hy - 305), (cx + q * 212, hy - 180), (cx + q * 225, hy - 60)]), C)
        comp(hx("ffb3c1"), blob([(cx + q * 132, hy - 170), (cx + q * 188, hy - 255), (cx + q * 196, hy - 165), (cx + q * 190, hy - 110)]))
    head = blob([(cx - 235, hy), (cx - 200, hy - 140), (cx - 80, hy - 200), (cx + 80, hy - 200), (cx + 200, hy - 140), (cx + 235, hy), (cx + 185, hy + 125), (cx, hy + 175), (cx - 185, hy + 125)])
    piece(head, C, k=.8)
    for a, l in ((-50, 60), (0, 85), (50, 60)): ln([(cx + a, hy - 188), (cx + a * .8, hy - 188 + l)], 20, D)
    for q in (-1, 1):
        for d in (0, 36): ln([(cx + q * 222, hy + 5 + d), (cx + q * 172, hy + 12 + d)], 15, D)
    comp(L_, ImageChops.multiply(mask(lambda d: [ell(u(cx - 55), u(hy + 72), u(82), u(66))(d), ell(u(cx + 55), u(hy + 72), u(82), u(66))(d), ell(u(cx), u(hy + 125), u(90), u(52))(d)]), head))
    big = mode == "shock"
    for q in (-1, 1):
        ex, ey = cx + q * 105, hy - 22
        e = mask(ell(u(ex), u(ey), u(58), u(62)))
        comp(LINE, grow(e, 5 * S)); comp((255, 255, 255) if big else hx("ffe98a"), e)
        if not big: grad_fill(e, hx("f6b73c"), hx("fff0a0"), u(ey - 60), u(ey + 60))
        comp((25, 18, 28), mask(ell(u(ex), u(ey + 4), u(13 if big else 34), u(15 if big else 46))))
        comp((255, 255, 255), mask(ell(u(ex - 14), u(ey - 20), u(6 if big else 14), u(6 if big else 16))))
        if P.get("angry"): ln([(ex - q * 62, ey - 48), (ex + q * 50, ey - 84)], 17, D)
        for d in (-14, 16): ln(qb((cx + q * 135, hy + 66 + d), (cx + q * 215, hy + 50 + d * 1.6), (cx + q * 300, hy + 62 + d * 2.4)), 5, (255, 255, 255))
    h = 26 + 105 * mo
    if mo > .08:
        m = blob([(cx - 78, hy + 72), (cx, hy + 62), (cx + 78, hy + 72), (cx + 60, hy + 72 + h * .8), (cx, hy + 80 + h), (cx - 60, hy + 72 + h * .8)])
        comp(LINE, grow(m, 4 * S)); comp(hx("8c1d2b"), m)
        comp(hx("ff7b8a"), ImageChops.multiply(mask(ell(u(cx), u(hy + 80 + h), u(48), u(h * .42))), m))
        for q in (-1, 1): comp((255, 255, 255), ImageChops.multiply(_q([(cx + q * 30, hy + 60), (cx + q * 58, hy + 60), (cx + q * 45, hy + 104)]), m))
    ln(qb((cx - 52, hy + 72), (cx - 28, hy + 92), (cx, hy + 62)), 7, LINE); ln(qb((cx, hy + 62), (cx + 28, hy + 92), (cx + 52, hy + 72)), 7, LINE)
    piece(blob([(cx - 24, hy + 30), (cx + 24, hy + 30), (cx, hy + 58)]), hx("ff8fa3"), lw=3, rim=False)
    # what it is eating, chewed away bite by bite
    k = P.get("left", 1)
    if P.get("paper") and k > .05:
        piece(_q([(cx - 55, hy + 95), (cx + 55, hy + 85), (cx + 62, hy + 95 + 150 * k), (cx - 48, hy + 105 + 150 * k)]), hx("fffdf5"), k=.9, lw=3, rim=False)
        for i in range(int(5 * k)): ln([(cx - 36, hy + 122 + i * 26), (cx + 40, hy + 118 + i * 26)], 6, hx("7a8fc9"))
    if P.get("house") and k > .05: small_house(cx, hy + 160, .95 * (.45 + .55 * k))
    for q in ((-1, 1) if (P.get("house") or P.get("paper")) else ()):
        piece(tube([(cx + q * 150, base - 400), (cx + q * 190, base - 440), (cx + q * 96, hy + 205)], 82, 74), C); piece(mask(ell(u(cx + q * 88), u(hy + 200), u(46), u(42))), L_, lw=3)


# ====================================================================== PROPS (bottom centre at x,y; ~200 px tall at size 1)
def _e(x, y, rx, ry=None): return mask(ell(u(x), u(y), u(rx), u(ry or rx)))
def _shine(x, y, r): soft(_e(x, y, r, r * .7), (255, 255, 255), u(3), .85)


def p_ball(x, y, P): piece(_e(x, y - 95, 95), hx(P.get("color", "ff5d8f"))); comp((255, 255, 255), ImageChops.multiply(_r(x - 95, y - 110, x + 95, y - 80), _e(x, y - 95, 92))); _shine(x - 35, y - 135, 18)
def p_apple(x, y, P):
    piece(blob([(x, y - 160), (x + 70, y - 175), (x + 95, y - 100), (x + 50, y - 8), (x, y - 16), (x - 50, y - 8), (x - 95, y - 100), (x - 70, y - 175)]), hx(P.get("color", "e63946")))
    ln([(x, y - 160), (x + 10, y - 205)], 12, hx("6b4a34")); piece(blob([(x + 10, y - 190), (x + 50, y - 220), (x + 70, y - 195), (x + 35, y - 178)]), hx("63b85a"), lw=2, rim=False); _shine(x - 45, y - 130, 16)
def p_cookie(x, y, P):
    piece(_e(x, y - 95, 98), hx("d99a55"))
    for a, b in ((-45, -130), (10, -150), (50, -105), (-10, -85), (-55, -70), (35, -50)): piece(_e(x + a, y + b, 15, 14), hx("5b3322"), lw=1, rim=False)
def p_cake(x, y, P):
    piece(_r(x - 110, y - 110, x + 110, y, 14), hx("f7c98b")); piece(blob([(x - 116, y - 120), (x, y - 135), (x + 116, y - 120), (x + 112, y - 80), (x + 70, y - 60), (x + 35, y - 85), (x, y - 55), (x - 40, y - 85), (x - 75, y - 58), (x - 112, y - 82)]), hx(P.get("color", "ff8fb8")), lw=3)
    for a in (-60, 0, 60): comp(hx("58c4f0"), _r(x + a - 6, y - 180, x + a + 6, y - 125, 3)); soft(_e(x + a, y - 192, 9, 15), hx("ffb627"), 2)
def p_donut(x, y, P):
    piece(_e(x, y - 95, 98), hx("e0a868")); piece(_e(x, y - 97, 84), hx(P.get("color", "ff8fc7")), lw=2); piece(_e(x, y - 95, 32), hx("fff1dc"), lw=3, rim=False)
    for i in range(10): a = i * .628; ln([(x + 58 * math.cos(a), y - 97 + 58 * math.sin(a)), (x + 58 * math.cos(a) + 12 * math.cos(i), y - 97 + 58 * math.sin(a) + 12 * math.sin(i))], 7, hx(("fff3b0", "58c4f0", "7bdc6c")[i % 3]))
def p_pizza(x, y, P):
    piece(_q([(x - 105, y - 180), (x + 105, y - 180), (x, y)]), hx("ffd166")); piece(blob([(x - 115, y - 195), (x, y - 212), (x + 115, y - 195), (x + 108, y - 165), (x, y - 178), (x - 108, y - 165)]), hx("d99a55"), lw=3)
    for a, b in ((-40, -135), (35, -140), (0, -80)): piece(_e(x + a, y + b, 21), hx("e4574c"), lw=2, rim=False)
def p_icecream(x, y, P):
    piece(_q([(x - 58, y - 115), (x + 58, y - 115), (x, y)]), hx("e0a868")); piece(_e(x, y - 135, 72, 66), hx(P.get("color", "ff9ec4"))); piece(_e(x, y - 200, 54, 48), hx("fff3d6")); piece(_e(x, y - 250, 16), hx("e63946"), lw=2)
def p_egg(x, y, P): piece(blob([(x, y - 200), (x + 50, y - 165), (x + 76, y - 85), (x + 48, y - 14), (x, y), (x - 48, y - 14), (x - 76, y - 85), (x - 50, y - 165)]), hx(P.get("color", "fff4e0"))); _shine(x - 28, y - 135, 15)
def p_coin(x, y, P): piece(_e(x, y - 90, 90), hx("ffc93c")); piece(_e(x, y - 90, 66), hx("ffdb70"), lw=2, rim=False); piece(_q([(x + (38 if j % 2 == 0 else 16) * math.sin(j * math.pi / 5), y - 90 - (38 if j % 2 == 0 else 16) * math.cos(j * math.pi / 5)) for j in range(10)]), hx("ffc93c"), lw=2, rim=False)
def p_money(x, y, P): piece(_r(x - 110, y - 120, x + 110, y, 8), hx("7ccf8a")); piece(_r(x - 94, y - 104, x + 94, y - 16, 5), hx("a8e6b0"), lw=2, rim=False); piece(_e(x, y - 60, 32), hx("7ccf8a"), lw=2, rim=False)
def p_gift(x, y, P):
    c = hx(P.get("color", "ef476f")); piece(_r(x - 95, y - 140, x + 95, y, 8), c); piece(_r(x - 105, y - 165, x + 105, y - 120, 8), c); comp(hx("ffd166"), _r(x - 16, y - 163, x + 16, y - 3))
    for q in (-1, 1): piece(blob([(x, y - 165), (x + q * 40, y - 215), (x + q * 80, y - 200), (x + q * 55, y - 168)]), hx("ffd166"), lw=3)
def p_book(x, y, P): piece(_r(x - 80, y - 200, x + 80, y, 10), hx(P.get("color", "4c6ef5"))); comp(dark(hx(P.get("color", "4c6ef5")), .7), _r(x - 78, y - 198, x - 52, y - 2)); comp(hx("ffe9a8"), _r(x - 30, y - 160, x + 60, y - 115, 5))
def p_phone(x, y, P): piece(_r(x - 58, y - 200, x + 58, y, 18), hx("2b2d42")); _g(_r(x - 48, y - 182, x + 48, y - 20, 8), "7cd4ff", "b18cff", y - 182, y - 20)
def p_balloon(x, y, P): ln(qb((x, y - 95), (x + 22, y - 50), (x - 6, y)), 4, LINE); piece(blob([(x, y - 270), (x + 78, y - 205), (x + 48, y - 125), (x, y - 95), (x - 48, y - 125), (x - 78, y - 205)]), hx(P.get("color", "ff4d6d"))); _shine(x - 32, y - 215, 16)
def p_star(x, y, P): piece(_q([(x + (100 if j % 2 == 0 else 45) * math.sin(j * math.pi / 5), y - 100 - (100 if j % 2 == 0 else 45) * math.cos(j * math.pi / 5)) for j in range(10)]), hx(P.get("color", "ffd43b")))
def p_heart(x, y, P): piece(blob([(x, y - 145), (x + 50, y - 185), (x + 96, y - 145), (x + 70, y - 70), (x, y), (x - 70, y - 70), (x - 96, y - 145), (x - 50, y - 185)]), hx(P.get("color", "ff4d6d"))); _shine(x - 48, y - 145, 14)
def p_rock(x, y, P): piece(_q([(x - 105, y), (x - 90, y - 95), (x - 30, y - 165), (x + 45, y - 150), (x + 100, y - 70), (x + 108, y)]), hx("9a9fb0")); ln([(x - 20, y - 120), (x + 10, y - 80), (x - 8, y - 45)], 5, hx("666b7d"))
def p_box(x, y, P): piece(_r(x - 100, y - 170, x + 100, y, 6), hx("c98f5a")); comp(hx("e9c08f"), _r(x - 18, y - 168, x + 18, y - 3))
def p_house(x, y, P): small_house(x, y - 60, 1)
def p_paper(x, y, P):
    piece(_r(x - 72, y - 190, x + 72, y, 4), hx("fffdf5"), k=.92)
    for i in range(6): ln([(x - 48, y - 160 + i * 24), (x + 48 - 20 * (i % 2), y - 160 + i * 24)], 6, hx("7a8fc9"))
def p_table(x, y, P):
    for q in (-1, 1): piece(_r(x + q * 150 - 14, y - 190, x + q * 150 + 14, y, 5), hx("a0683a"))
    piece(_r(x - 200, y - 215, x + 200, y - 180, 10), hx("d99a5b"))
def p_plant(x, y, P):
    for a, h in ((-.6, 190), (0, 240), (.6, 190), (-.3, 220), (.3, 220)): piece(blob([(x, y - 90), (x + math.sin(a) * h * .5 - 24, y - 90 - math.cos(a) * h * .5), (x + math.sin(a) * h, y - 90 - math.cos(a) * h), (x + math.sin(a) * h * .5 + 24, y - 90 - math.cos(a) * h * .5)]), hx("4fb35a"), lw=2)
    piece(_q([(x - 62, y - 100), (x + 62, y - 100), (x + 44, y), (x - 44, y)]), hx("e07a5f"))
def p_car(x, y, P):
    c = hx(P.get("color", "ff595e")); piece(blob([(x - 120, y - 120), (x - 80, y - 200), (x + 70, y - 200), (x + 125, y - 120)]), c); piece(blob([(x - 86, y - 122), (x - 60, y - 180), (x - 8, y - 180), (x - 8, y - 122)]), hx("bfe9ff"), lw=2); piece(blob([(x + 12, y - 122), (x + 12, y - 180), (x + 58, y - 180), (x + 92, y - 122)]), hx("bfe9ff"), lw=2)
    piece(_r(x - 210, y - 135, x + 210, y - 35, 34), c); comp(hx("fff3b0"), _e(x + 192, y - 95, 13, 17))
    for q in (-1, 1): piece(_e(x + q * 118, y - 38, 42), hx("2b2d42")); comp(hx("d9dce6"), _e(x + q * 118, y - 38, 18))
def p_rocket(x, y, P):
    k = 1 + .25 * math.sin(P.get("t", 0) * 30); piece(blob([(x - 30, y - 40), (x + 30, y - 40), (x + 14, y + 30 * k), (x, y + 75 * k), (x - 14, y + 30 * k)]), hx("ffb627"), lw=2)
    for q in (-1, 1): piece(_q([(x + q * 48, y - 130), (x + q * 100, y - 30), (x + q * 42, y - 50)]), hx("ef476f"))
    piece(blob([(x, y - 330), (x + 58, y - 230), (x + 55, y - 90), (x + 34, y - 38), (x - 34, y - 38), (x - 55, y - 90), (x - 58, y - 230)]), hx("f4f4f8")); piece(_e(x, y - 205, 25), hx("58c4f0"))
def p_ghost(x, y, P):
    t = P.get("t", 0); piece(blob([(x, y - 260), (x + 95, y - 200), (x + 105, y - 70), (x + 100, y + 5), (x + 60, y - 25 + 8 * math.sin(t * 6)), (x + 20, y + 5), (x - 20, y - 25 - 8 * math.sin(t * 6)), (x - 60, y + 5), (x - 100, y - 20), (x - 105, y - 70), (x - 95, y - 200)]), hx("f3f0ff"), k=.86)
    for q in (-1, 1): comp((35, 25, 45), _e(x + q * 36, y - 165, 14, 20)); comp((255, 255, 255), _e(x + q * 36 - 4, y - 172, 5)); comp(hx("ffb3c9"), _e(x + q * 64, y - 135, 13, 8))
    comp((35, 25, 45), _e(x, y - 125, 14, 10 + 8 * abs(math.sin(t * 5))))
def p_snowman(x, y, P):
    piece(_e(x, y - 95, 110, 98), hx("fbfdff"), k=.86); piece(_e(x, y - 250, 80, 76), hx("fbfdff"), k=.86); ln([(x - 70, y - 190), (x + 70, y - 190)], 26, hx("ef476f"))
    for q in (-1, 1): comp((30, 25, 35), _e(x + q * 27, y - 268, 9)); ln([(x + q * 95, y - 130), (x + q * 170, y - 190)], 9, hx("6b4a34"))
    piece(_q([(x, y - 258), (x + 58, y - 240), (x, y - 234)]), hx("ff924c"), lw=2); ln(qb((x - 30, y - 225), (x, y - 208), (x + 30, y - 225)), 6, LINE)
def p_bird(x, y, P):
    t = P.get("t", 0); c = hx(P.get("color", "58b8f0")); w = 60 * math.sin(t * 16)
    piece(_q([(x - 70, y - 80), (x - 135, y - 110), (x - 130, y - 55)]), c); piece(_e(x, y - 85, 85, 70), c); piece(_q([(x + 78, y - 105), (x + 125, y - 88), (x + 78, y - 70)]), hx("ffb627"), lw=2)
    piece(blob([(x - 30, y - 100), (x + 30, y - 100), (x + 5, y - 110 - w), (x - 45, y - 115 - w)]), dark(c, .85)); comp((255, 255, 255), _e(x + 45, y - 108, 19)); comp((25, 20, 30), _e(x + 50, y - 106, 10))
def p_fish(x, y, P):
    c = hx(P.get("color", "ff924c")); w = 16 * math.sin(P.get("t", 0) * 12); piece(_q([(x - 75, y - 80), (x - 150, y - 130 + w), (x - 150, y - 30 + w)]), c); piece(_e(x, y - 80, 100, 62), c); comp((255, 255, 255), _e(x + 55, y - 95, 19)); comp((25, 20, 30), _e(x + 60, y - 94, 10)); ln(qb((x + 60, y - 55), (x + 75, y - 48), (x + 90, y - 58)), 5, LINE)


def p_dog(x, y, P):
    """sitting puppy, ~420 tall"""
    t = P.get("t", 0); C = hx(P.get("color", "d9a066")); L_ = hx("fff4e4"); w = 26 * math.sin(t * 14)
    piece(tube([(x + 90, y - 50), (x + 150, y - 95), (x + 165 + w, y - 165)], 38, 22), C); piece(blob([(x - 65, y - 230), (x + 65, y - 230), (x + 115, y - 70), (x + 80, y - 4), (x - 80, y - 4), (x - 115, y - 70)]), C); comp(L_, _e(x, y - 110, 48, 80))
    for q in (-1, 1): piece(_e(x + q * 45, y - 18, 38, 22), L_, lw=3)
    hy = y - 305 + 4 * math.sin(t * 6); piece(_e(x, hy, 125, 108), C); comp(L_, _e(x, hy + 45, 62, 50))
    for q in (-1, 1): piece(blob([(x + q * 85, hy - 92), (x + q * 140, hy - 70), (x + q * 165, hy + 35), (x + q * 125, hy + 60), (x + q * 100, hy - 10)]), dark(C, .72)); comp((30, 20, 25), _e(x + q * 50, hy - 8, 19, 24)); comp((255, 255, 255), _e(x + q * 50 - 7, hy - 17, 8))
    comp((40, 25, 30), _e(x, hy + 26, 20, 14)); ln(qb((x - 30, hy + 52), (x - 10, hy + 64), (x, hy + 40)), 5, LINE); ln(qb((x, hy + 40), (x + 10, hy + 64), (x + 30, hy + 52)), 5, LINE)
    if P.get("mo", 0) > .1: piece(_e(x, hy + 76, 17, 10 + 16 * P["mo"]), hx("ff7b8a"), lw=2, rim=False)


PROPS = {k[2:]: v for k, v in list(globals().items()) if k.startswith("p_") and callable(v)}


def draw_prop(kind, P, x, y, size=1.0, rot=0):
    global S, canvas
    keep = S; S = S * size
    before = canvas.copy() if rot else None
    try:
        PROPS[kind](x / size, y / size, P)
    finally:
        S = keep
    if rot:
        d_ = ImageChops.difference(before, canvas).convert("L").point(lambda v: 255 if v > 5 else 0).filter(ImageFilter.MaxFilter(3))
        piv = (u(x), u(y - 100 * size)); lay, m = canvas.rotate(rot, Image.BICUBIC, center=piv), d_.rotate(rot, Image.BICUBIC, center=piv)
        canvas = before; compimg(lay, m)


def draw_hat(kind, cx, hy, col="e63946"):
    c = hx(col)
    if kind == "cap": piece(blob([(cx - 185, hy - 120), (cx - 130, hy - 250), (cx, hy - 285), (cx + 130, hy - 250), (cx + 185, hy - 120)]), c); piece(blob([(cx - 60, hy - 150), (cx + 170, hy - 150), (cx + 265, hy - 105), (cx + 150, hy - 100), (cx - 50, hy - 110)]), dark(c, .85))
    elif kind == "chef": piece(_r(cx - 130, hy - 270, cx + 130, hy - 160, 12), hx("fffdf8"), k=.88); piece(mask(lambda d: [ell(u(cx + a), u(hy - 320 - b), u(85), u(75))(d) for a, b in ((-90, 0), (0, 35), (90, 0))]), hx("fffdf8"), k=.88)
    elif kind == "police": piece(blob([(cx - 170, hy - 160), (cx - 200, hy - 260), (cx, hy - 330), (cx + 200, hy - 260), (cx + 170, hy - 160)]), hx("2b3f78")); piece(_r(cx - 175, hy - 180, cx + 175, hy - 135, 12), hx("1d2747")); piece(_e(cx, hy - 235, 28), hx("ffd166"), lw=2)
    elif kind == "crown": piece(_q([(cx - 130, hy - 190), (cx - 150, hy - 330), (cx - 70, hy - 260), (cx, hy - 350), (cx + 70, hy - 260), (cx + 150, hy - 330), (cx + 130, hy - 190)]), hx("ffd43b")); [comp(hx("ef476f"), _e(cx + a, hy - 218, 13)) for a in (-75, 0, 75)]


# ====================================================================== MORE SETS
def set_park():
    global canvas
    grad_fill(_full(), hx("2f6fe0"), hx("ffeccb"), 0, u(1230))
    random.seed(12)
    for cx, cy, r in ((230, 330, 120), (850, 520, 140), (560, 200, 70)):
        bl = [(cx + random.uniform(-1.6, 1.6) * r, cy + random.uniform(-.5, .25) * r, r * random.uniform(.5, .95)) for _ in range(9)]
        m = mask(lambda d: [ell(u(a), u(b), u(c), u(c))(d) for a, b, c in bl]); _g(m, "ffffff", "b9c9ec", cy - r, cy + r)
    comp(hx("9ac9a4"), blob([(-60, 1130), (250, 1010), (560, 1090), (860, 990), (1140, 1090), (1140, 1300), (-60, 1300)]))
    _g(_r(-10, 1180, 1090, 1930), "a5e07c", "4aa548", 1180, 1920)
    for cx, cy, r, c in ((90, 860, 200, "4fae57"), (980, 830, 210, "58b85c"), (400, 1040, 95, "6cc06a"), (690, 1050, 85, "62b866")):
        comp(hx("7a5238"), _r(cx - r * .13, cy, cx + r * .13, cy + r * 1.75))
        bl = [(cx + math.cos(i * 1.05) * r * .55, cy + math.sin(i * 1.05) * r * .42, r * .55) for i in range(6)] + [(cx, cy, r * .7)]
        m = mask(lambda d: [ell(u(a), u(b), u(k), u(k))(d) for a, b, k in bl]); _g(m, c, "%02x%02x%02x" % dark(hx(c), .7), cy - r, cy + r)
        soft(ImageChops.multiply(mask(lambda d: [ell(u(a - k * .25), u(b - k * .3), u(k * .55), u(k * .5))(d) for a, b, k in bl]), m), tuple(min(255, int(v * 1.25 + 15)) for v in hx(c)), u(4), .8)
    _g(blob([(420, 1190), (560, 1190), (700, 1480), (1000, 1960), (100, 1960), (380, 1480)]), "f7e7c4", "ddbd8c", 1190, 1930)
    for y in (1235, 1272): piece(_r(120, y, 400, y + 24, 6), hx("c98f5a"), lw=2)                 # bench
    for x in (145, 365): piece(_r(x, 1230, x + 16, 1385, 4), hx("6b7280"), lw=2)
    piece(_r(110, 1312, 410, 1338, 6), hx("c98f5a"), lw=2)
    for x in (780, 905): piece(_r(x, 1040, x + 14, 1390, 4), hx("ef6f6c"), lw=2)                      # slide
    piece(blob([(770, 1105), (930, 1105), (905, 1125), (1075, 1400), (1020, 1405), (880, 1140), (770, 1130)]), hx("ffd166"), lw=2)
    for i in range(26):
        x, y = random.uniform(0, 1080), random.uniform(1420, 1900)
        if abs(x - 540) < 120 + (y - 1250) * .75: continue
        for a in range(5): comp(hx(("ffffff", "ffd6e8", "fff3b0")[i % 3]), _e(x + 9 * math.cos(a * 1.257), y + 9 * math.sin(a * 1.257), 7))
        comp(hx("ffb627"), _e(x, y, 6))


def set_shop():
    _g(_full(), "fff1dd", "ffd9b8", 0, 1330)
    for i in range(-1, 12): _g(_r(i * 100, 150, i * 100 + 50, 330), "ef6f6c", "d95550", 150, 330); _g(_r(i * 100 + 50, 150, i * 100 + 100, 330), "fffaf2", "eee0d0", 150, 330)
    for i in range(-1, 24): comp(hx("d95550" if i % 2 == 0 else "eee0d0"), _e(i * 50 + 25, 330, 25, 26))
    cols = ("ef476f", "ffd166", "06d6a0", "4c8fe0", "ff924c", "9b6bd6")
    for r_, y in enumerate((620, 850, 1080)):
        _g(_r(-10, y, 1090, y + 26), "d9a66c", "a8733f", y, y + 26); soft(_r(0, y + 26, 1080, y + 60), (90, 50, 30), u(8), .25)
        x, i = 20, r_ * 2
        while x < 1060:
            c = hx(cols[i % 6]); k = (i * 7 + r_) % 3
            if k == 0: piece(_r(x, y - 130, x + 80, y, 8), c, lw=2); comp((255, 250, 240), _r(x + 12, y - 92, x + 68, y - 48, 5))
            elif k == 1: piece(_r(x + 5, y - 95, x + 75, y, 20), c, lw=2); piece(_r(x + 20, y - 118, x + 60, y - 92, 5), hx("fffaf2"), lw=2)
            else: piece(_e(x + 40, y - 45, 42), c, lw=2)
            x += 98; i += 1
    _planks("e8c39a", "b98a5e", line="cfa277")
    _g(_r(660, 1180, 1100, 1470, 12), "c98f5a", "8a5a34", 1180, 1470); piece(_r(640, 1160, 1100, 1196, 8), hx("f0c48e"), lw=2)
    piece(_r(790, 1060, 960, 1160, 12), hx("5b6480"), lw=2); piece(_r(810, 1076, 900, 1112, 4), hx("aef0c4"), lw=2, rim=False)


def set_living_room():
    _g(_full(), "ffe3cf", "f6c4a4", 0, 1330)
    for i in range(0, 12): comp(hx("fbd3b8"), _r(i * 100 + 20, 0, i * 100 + 50, 1300))
    _window(620, 380, 960, 790, curtain="7fb7a6")
    piece(_r(110, 400, 420, 640, 8), hx("c98f5a"), lw=2); w = _r(132, 422, 398, 618); _g(w, "7cc4ff", "ffe6b3", 422, 618); comp(hx("5fae6a"), ImageChops.multiply(_e(200, 640, 170, 80), w)); comp(hx("fff3c4"), _e(330, 480, 25))
    _g(_r(0, 1290, 1080, 1332), "fffaf2", "e0cfc0", 1290, 1332); _planks("d9a273", "9f6a43", line="b57f55")
    c = "e8776a"
    piece(blob([(60, 960), (120, 915), (560, 915), (620, 960), (630, 1230), (50, 1230)]), hx(c), lw=3); piece(_r(70, 1160, 610, 1330, 26), hx("f08a7c"), lw=3); comp(dark(hx(c), .7), _r(337, 1165, 343, 1300))
    for x in (10, 580): piece(_r(x, 1060, x + 95, 1370, 40), hx(c), lw=3)
    for x, k in ((150, "ffd166"), (520, "7fb7a6")): piece(blob([(x - 55, 1055), (x + 50, 1045), (x + 60, 1150), (x - 50, 1160)]), hx(k), lw=2)
    piece(_r(940, 900, 956, 1400, 5), hx("6b5a4a"), lw=2); piece(_q([(890, 900), (870, 780), (1025, 780), (1005, 900)]), hx("fff0b8"), lw=2); soft(_e(948, 900, 190, 200), hx("fff0b8"), u(60), .4)
    rug = _e(560, 1745, 460, 110); _g(rug, "7f9fe0", "5672b8", 1640, 1850); comp(hx("c4d3f7"), ImageChops.subtract(_e(560, 1745, 400, 90), _e(560, 1745, 378, 81)))
    _light(620, 960, 790)


SETS.update(park=set_park, shop=set_shop, living_room=set_living_room)
_make_day = make_set


def make_set(name, night=False):
    global canvas
    _make_day(name)
    if night:
        canvas = ImageChops.multiply(canvas, Image.new("RGB", (W, H), (92, 104, 178)))
        if name in ("street", "park"):
            random.seed(4)
            for i in range(70): soft(_e(random.uniform(0, 1080), random.uniform(0, 780), random.uniform(2, 5)), (255, 250, 220), 1, .9)
            soft(_e(850, 230, 95), hx("fff6d0"), u(50), .7); comp(hx("fff6d8"), _e(850, 230, 78))
        else:
            soft(_e(540, 700, 520, 620), hx("ffcf87"), u(170), .28)
    return canvas.copy()
