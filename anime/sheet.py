"""Reference sheets: python anime/sheet.py outdir"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import animelib as A
from PIL import Image
out = sys.argv[1]; S = A.S; fm = A.finish_masks()

# cast line-up, 3 per row
rows = [[("kid", "excited", "up", "down", 5), ("lily", "laugh", "belly", "up", -7), ("mom", "happy", "hip", "down", 4)],
        [("dad", "shock", "cheek", "up", 0), ("teacher", "angry", "hip", "point", 3), ("grandma", "smug", "down", "hip", -5)]]
bgs = {}
o = Image.new("RGB", (3 * 540, 2 * 960))
for r, row in enumerate(rows):
    for c, (n, e, a, b, t) in enumerate(row):
        A.canvas = Image.new("RGB", (A.W, A.H), A.hx(("cfe8ff", "ffe3ec", "fff0cc", "dff5e1", "e8e0ff", "f3e6da")[r * 3 + c]))
        A.shadow(540)
        A.draw_char(n, dict(expr=e, arm=a, arm2=b, tilt=t, mouth=.6, t=.6))
        o.paste(A.canvas.crop(tuple(int(v * S) for v in (108, 384, 972, 1920))).resize((540, 960), Image.LANCZOS), (c * 540, r * 960))
o.save(f"{out}/cast.jpg", quality=92)

sc = {"kitchen": [("mom", 790, 1690, .80, dict(expr="shock", arm="down", arm2="cheek", mouth=.8)), ("kid", 290, 1760, .80, dict(expr="excited", arm="up", spoon=True, mouth=.7, tilt=-4))],
      "classroom": [("teacher", 800, 1690, .80, dict(expr="angry", arm="point", arm2="hip", mouth=.6, tilt=3)), ("kid", 270, 1760, .80, dict(expr="scared", arm="up", arm2="down", mouth=.4))],
      "bedroom": [("lily", 800, 1750, .80, dict(expr="laugh", arm="belly", arm2="up", mouth=.7, tilt=-6)), ("kid", 280, 1760, .80, dict(expr="smug", arm="hip", spoon=True, mouth=.4, tilt=5))]}
o = Image.new("RGB", (3 * 720, 1280))
for i, (k, ch) in enumerate(sc.items()):
    A.canvas = A.make_set(k)
    for n, x, y, z, P in ch:
        A.shadow(x, y, 200 * z); A.draw_char(n, dict(t=.6, **P), x, y, z)
    o.paste(A.finish(A.canvas, fm).resize((720, 1280), Image.LANCZOS), (i * 720, 0))
o.save(f"{out}/sets.jpg", quality=92)
