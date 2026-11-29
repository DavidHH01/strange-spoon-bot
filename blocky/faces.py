"""Face textures for blocky characters (PIL). Each expression -> PNG, painted on the head's front."""
from PIL import Image, ImageDraw
import os

def face(expr, skin=(255, 214, 170), path=None, size=512):
    im = Image.new("RGBA", (size, size), skin + (255,))
    d = ImageDraw.Draw(im)
    s = size / 512
    def E(x0, y0, x1, y1, **k): d.ellipse([x0 * s, y0 * s, x1 * s, y1 * s], **k)
    def L(pts, w, fill=(40, 25, 20)): d.line([(x * s, y * s) for x, y in pts], fill=fill, width=int(w * s), joint="curve")
    ink = (35, 22, 18)
    big = expr in ("shock", "scared", "amazed")
    closed = expr in ("happy_closed", "laugh")
    for cx in (175, 337):
        if closed:
            L([(cx - 40, 240), (cx, 210), (cx + 40, 240)], 16)
        else:
            r = 46 if big else 38
            E(cx - r, 235 - r * 1.15, cx + r, 235 + r * 1.15, fill=ink)
            E(cx - r * .45, 235 - r * .8, cx + r * .05, 235 - r * .25, fill=(255, 255, 255))
            E(cx + r * .15, 235 + r * .2, cx + r * .4, 235 + r * .45, fill=(255, 255, 255))
    # brows: positive tilt lowers the inner ends (angry), negative raises them (sad, scared)
    tilt = {"angry": 22, "sad": -18, "scared": -16, "worried": -16, "smug": 0}.get(expr, 0)
    y = 152 - (14 if big else 0)
    L([(127, y), (223, y + tilt)], 18)            # left brow, inner end on the right
    if expr == "smug":
        L([(289, y - 14), (385, y - 4)], 18)
    else:
        L([(289, y + tilt), (385, y)], 18)        # right brow, inner end on the left
    # cheeks
    if expr in ("happy", "happy_closed", "laugh", "grin"):
        for cx in (130, 382):
            E(cx - 34, 300, cx + 34, 335, fill=(255, 150, 140, 255))
    # mouth
    m = {
        "neutral": lambda: L([(220, 365), (292, 365)], 14),
        "smile": lambda: L([(200, 345), (256, 385), (312, 345)], 15),
        "happy": lambda: d.chord([195 * s, 300 * s, 317 * s, 410 * s], 0, 180, fill=(120, 30, 40)),
        "happy_closed": lambda: d.chord([195 * s, 300 * s, 317 * s, 410 * s], 0, 180, fill=(120, 30, 40)),
        "laugh": lambda: d.chord([185 * s, 290 * s, 327 * s, 430 * s], 0, 180, fill=(120, 30, 40)),
        "grin": lambda: (d.rounded_rectangle([195 * s, 340 * s, 317 * s, 392 * s], 20 * s, fill=(255, 255, 255), outline=ink, width=int(8 * s))),
        "smug": lambda: L([(215, 370), (270, 372), (310, 345)], 15),
        "shock": lambda: E(226, 335, 286, 415, fill=(120, 30, 40)),
        "amazed": lambda: E(222, 335, 290, 405, fill=(120, 30, 40)),
        "scared": lambda: d.rounded_rectangle([200 * s, 345 * s, 312 * s, 395 * s], 18 * s, fill=(120, 30, 40)),
        "sad": lambda: L([(205, 385), (256, 355), (307, 385)], 15),
        "angry": lambda: L([(205, 380), (256, 365), (307, 380)], 16),
        "worried": lambda: L([(205, 378), (230, 368), (256, 378), (282, 368), (307, 378)], 12),
        "talk": lambda: E(222, 340, 290, 395, fill=(120, 30, 40)),
    }
    m.get(expr, m["smile"])()
    if path:
        im.save(path)
    return im

EXPRS = ["neutral", "smile", "happy", "happy_closed", "laugh", "grin", "smug", "shock", "amazed", "scared", "sad", "angry", "worried", "talk"]

if __name__ == "__main__":
    import sys
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    for e in EXPRS:
        face(e, path=os.path.join(out, e + ".png"))
