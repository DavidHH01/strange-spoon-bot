"""Channel art in the anime style: python anime/brand/make.py -> logo.png (1024x1024), banner.png (2560x1440)"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
os.environ["SCALE"] = "1"
import animelib as A
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
FONT = os.path.join(HERE, "..", "..", "fonts", "Poppins-Bold.ttf")


def setup(w, h, s):
    A.S = s; A.W, A.H = int(w * s), int(h * s)
    A.canvas = Image.new("RGB", (A.W, A.H))


def burst(w, h, cx, cy, inner, outer, ray, n=28):
    """radial gradient + sun rays"""
    g = Image.radial_gradient("L").resize((int(max(w, h) * 2.3 * A.S),) * 2)
    m = Image.new("L", (A.W, A.H), 255); m.paste(g, (int(cx * A.S - g.width / 2), int(cy * A.S - g.height / 2)))
    A.canvas = Image.composite(Image.new("RGB", (A.W, A.H), A.hx(outer)), Image.new("RGB", (A.W, A.H), A.hx(inner)), m)
    R = 2 * max(w, h)
    rays = A.mask(lambda d: [d.polygon([(A.u(cx), A.u(cy))] + [(A.u(cx + R * math.cos(a)), A.u(cy + R * math.sin(a))) for a in (i * 2 * math.pi / n, (i + .5) * 2 * math.pi / n)], fill=255) for i in range(n)])
    A.comp(A.hx(ray), rays.point(lambda v: int(v * .30)))


def sparkles(pts):
    for x, y, z in pts:
        q = [(x, y - z), (x + z, y), (x, y + z), (x - z, y)]
        st = A.mask(lambda d: d.polygon([(A.u(a), A.u(b)) for i in range(4) for a, b in A.qb(q[i], (x, y), q[(i + 1) % 4])], fill=255))
        A.soft(st, A.hx("fff4c0"), A.u(6)); A.comp((255, 255, 255), st)


def text(t, cx, cy, size, fill, rot=0, stroke=.13):
    """chunky title: gradient fill, thick ink outline, offset shadow"""
    f = ImageFont.truetype(FONT, int(size * A.S)); sw = int(size * stroke * A.S)
    b = f.getbbox(t, stroke_width=sw); w, h = b[2] - b[0] + 60, b[3] - b[1] + 80
    def m(s):
        im = Image.new("L", (w, h), 0); ImageDraw.Draw(im).text((30 - b[0], 30 - b[1]), t, font=f, fill=255, stroke_width=s, stroke_fill=255); return im
    lay = Image.new("RGB", (w, h)); full = m(sw); top, bot = A.hx(fill[0]), A.hx(fill[1])
    g = Image.new("RGB", (1, h)); [g.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * min(1, max(0, (y - 30 - sw) / max(1, h - 80 - 2 * sw)))) for i in range(3))) for y in range(h)]
    lay.paste(A.hx("2a1240"), (0, 0, w, h)); lay.paste((255, 255, 255), (0, 0), m(int(sw * .38))); lay.paste(g.resize((w, h)), (0, 0), m(0))
    sh = ImageChops.offset(full, 0, int(size * .07 * A.S)); al = ImageChops.lighter(full, sh)
    lay, al = lay.rotate(rot, Image.BICUBIC, expand=True), al.rotate(rot, Image.BICUBIC, expand=True)
    A.canvas.paste(lay, (int(cx * A.S - lay.width / 2), int(cy * A.S - lay.height / 2)), al)


# ---------------------------------------------------------------- logo: big face + spoon, readable at 48 px, safe inside the circle crop
setup(1080, 1080, 1.9)
burst(1080, 1080, 540, 520, "a866ff", "3a1a8c", "e0c4ff", 20)
A.draw_char("kid", dict(expr="excited", mouth=.75, tilt=-5, arm="down", spoon=True, front=True, adx=22, t=.6), 440, 2050, 1.52)
A.canvas.resize((1024, 1024), Image.LANCZOS).save(HERE + "/logo.png")

# ---------------------------------------------------------------- banner: 2048x1152 units; always-visible area = x 406-1642, y 407-745
setup(2048, 1152, 1.875)
burst(2048, 1152, 1024, 560, "9a5cff", "3a1a8c", "d9b8ff", 36)
for x, y, z, k, r in ((250, 250, .8, "donut", -15), (620, 200, .7, "star", 12), (1010, 165, .7, "pizza", 20), (1400, 215, .75, "gift", -12), (1790, 270, .8, "icecream", 14), (820, 1090, .7, "apple", 10), (1240, 1100, .7, "coin", 0), (1010, 1010, .6, "fish", -10)):
    A.draw_prop(k, dict(t=.3), x, y, z, r)
cast = [("grandma", 120, 1075, .47, dict(expr="smug", arm="up", arm2="hip", mouth=.4, tilt=4)), ("dad", 1950, 1130, .47, dict(expr="shock", arm="up", arm2="cheek", mouth=.8)),
        ("teacher", 1745, 1115, .47, dict(expr="angry", arm="hip", arm2="fist", mouth=.6, tilt=-3)), ("lily", 315, 1060, .49, dict(expr="laugh", arm="up", arm2="belly", mouth=.8, tilt=6))]
A.draw_cat(dict(t=.4, mouth="eat", mo=.6, house=True, left=1), 1540, 985, .60)
for n, x, y, z, P in cast:
    A.draw_char(n, dict(t=.6, **P), x, y, z)
A.draw_char("kid", dict(expr="excited", mouth=.8, tilt=-4, arm="fist", spoon=True, front=True, t=.6), 520, 1080, .53)
text("STRANGE", 1062, 508, 138, ("fff6b0", "ffb01f"), 3)
text("SPOON", 1062, 640, 160, ("ffffff", "ffa6e6"), 3)
sparkles([(790, 440, 26), (1290, 420, 20), (1300, 715, 24), (760, 700, 16), (450, 330, 18), (1650, 360, 22), (1120, 330, 14)])
A.canvas.resize((2560, 1440), Image.LANCZOS).save(HERE + "/banner.png")
# preview: how each device crops it
b = Image.open(HERE + "/banner.png")
o = Image.new("RGB", (1600, 1210), "white"); o.paste(b.resize((1600, 900)), (0, 0))
o.paste(b.crop((0, 508, 2560, 931)).resize((1600, 264)), (0, 924)); o.save("/tmp/p2d/brand.jpg", quality=90)
