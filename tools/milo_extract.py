"""One-off: cut Milo's parts out of the character sheets into assets/milo/ (sprites at half resolution).
Coordinates are in sheet pixels (2048 px sheets); the origin for the rig is between the feet (1027, 1958)."""
import json, sys, os
import cv2, numpy as np

SRC = sys.argv[1]          # folder with apose.jpg, mouths.jpg, hands.jpg
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
OX, OY = 1027, 1958
HALF = 0.5


def bg_mask(img, thr=238):
    """Foreground = everything not connected to the border through near-white pixels."""
    g = img.min(axis=2)
    white = (g >= thr).astype(np.uint8)
    h, w = white.shape
    ff = white.copy(); m = np.zeros((h + 2, w + 2), np.uint8)
    for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if ff[y, x] == 1:
            cv2.floodFill(ff, m, (x, y), 2)
    return (ff != 2).astype(np.uint8)


def save(name, img, alpha, meta, anchor):
    """img BGR + alpha 0/1 cropped; anchor in crop pixels. Feathers the edge and halves the size."""
    a = cv2.erode(alpha, np.ones((3, 3), np.uint8))
    a = cv2.GaussianBlur(a.astype(np.float32), (5, 5), 1.2)
    rgba = np.dstack([img, (a * 255).clip(0, 255).astype(np.uint8)])
    rgba = cv2.resize(rgba, None, fx=HALF, fy=HALF, interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(OUT, name + ".png"), rgba)
    meta[name] = dict(ax=anchor[0], ay=anchor[1])


meta = {}
ap = cv2.imread(os.path.join(SRC, "apose.jpg"))
fg = bg_mask(ap)
fg_shoe = bg_mask(ap, 248)

# ---- head: hair + ears + face, features painted out
x0, y0, x1, y1 = 690, 90, 1365, 775
head = ap[y0:y1, x0:x1].copy()
hm = fg[y0:y1, x0:x1].copy()
cut = np.zeros_like(hm); cv2.circle(cut, (1022 - x0, 478 - y0), 270, 1, -1)
cut[: 625 - y0] = 1                       # hair and ears above the jaw line
cut[:, :] &= 1
hm = hm & cut
paint = np.zeros(hm.shape, np.uint8)
for ex, ey in ((913, 490), (1137, 490)):
    cv2.circle(paint, (ex - x0, ey - y0), 74, 255, -1)
for bx0, bx1 in ((850, 950), (1105, 1200)):
    cv2.rectangle(paint, (bx0 - x0, 362 - y0), (bx1 - x0, 412 - y0), 255, -1)
cv2.rectangle(paint, (955 - x0, 603 - y0), (1095 - x0, 642 - y0), 255, -1)
head = cv2.inpaint(head, paint, 25, cv2.INPAINT_TELEA)
head = cv2.GaussianBlur(head, (0, 0), 0.01) if False else head
save("head", head, hm, meta, (OX - x0, 773 - y0))     # anchor = neck pivot (x centred on body)

# ---- torso: hoodie body without sleeves (sleeves are drawn by the rig)
poly = np.array([(872, 758), (1182, 758), (1200, 870), (1176, 1000), (1206, 1115), (1216, 1405),
                 (838, 1405), (848, 1115), (878, 1000), (852, 870)], np.int32)
x0, y0, x1, y1 = 830, 750, 1225, 1410
tm = np.zeros(fg.shape, np.uint8); cv2.fillPoly(tm, [poly], 1); tm &= fg
save("torso", ap[y0:y1, x0:x1].copy(), tm[y0:y1, x0:x1], meta, (OX - x0, 1400 - y0))

# ---- shoes (anchor = ankle)
for name, (x0, y0, x1, y1), ank in (("shoe_l", (830, 1815, 1005, 1965), (955, 1850)),
                                     ("shoe_r", (1050, 1815, 1225, 1965), (1100, 1850))):
    m = fg_shoe[y0:y1, x0:x1].copy()
    m[: 1872 - y0] = 0                    # drop the trouser hem, keep the shoe
    save(name, ap[y0:y1, x0:x1].copy(), m, meta, (ank[0] - x0, ank[1] - y0))

# colours
meta["colors"] = dict(
    hoodie=ap[1200, 1000][::-1].tolist(), hoodie_dark=ap[1300, 905][::-1].tolist(),
    pants=ap[1600, 960][::-1].tolist(), skin=ap[650, 1020][::-1].tolist())

# ---- mouths (3x3 sheet; order: smile, open, o, scream, frown, flat, nervous, talk, grin)
MOUTHS = ["smile", "open", "o", "scream", "frown", "flat", "nervous", "talk", "grin"]
ms = cv2.imread(os.path.join(SRC, "mouths.jpg")); mm = bg_mask(ms)
md = cv2.dilate(mm, np.ones((45, 45), np.uint8))
n, lab, st, _ = cv2.connectedComponentsWithStats(md)
boxes = sorted([tuple(st[i, :4]) for i in range(1, n) if st[i, 4] > 3000],
               key=lambda b: (round((b[1] + b[3] / 2) / 400), b[0]))
for name, (x, y, w, h) in zip(MOUTHS, boxes):
    save("mouth_" + name, ms[y:y + h, x:x + w].copy(), mm[y:y + h, x:x + w], meta, (w / 2, h / 2))

# ---- hands (2x4 sheet): anchor = wrist, plus the angle of the forearm stub
HANDS = ["open", "point", "fist", "thumb", "wave", "grip", "peace", "point_side"]
hs = cv2.imread(os.path.join(SRC, "hands.jpg")); hmk = bg_mask(hs)
md = cv2.dilate(hmk, np.ones((45, 45), np.uint8))
n, lab, st, _ = cv2.connectedComponentsWithStats(md)
boxes = sorted([tuple(st[i, :4]) for i in range(1, n) if st[i, 4] > 3000],
               key=lambda b: (round((b[1] + b[3] / 2) / 500), b[0]))
for name, (x, y, w, h) in zip(HANDS, boxes):
    m = hmk[y:y + h, x:x + w]
    rows = [np.nonzero(m[r])[0] for r in range(h)]
    def centre(r):
        xs = rows[r]; return xs.mean() if len(xs) else w / 2
    def width(r):
        xs = rows[r]; return (xs.max() - xs.min()) if len(xs) else 0
    rb = h - 6
    low = list(range(rb - 300, rb - 40))
    rmin = min(low, key=width); stub_w = width(rmin)
    r = rmin
    while r > 0 and width(r) < stub_w * 1.45:
        r -= 1
    palm = r                                   # where the hand widens out of the wrist
    wr = min(rb - 10, palm + 70)               # wrist point a little below the palm
    cx_b, cx_w = centre(rb - 40), centre(wr)
    ang = float(np.degrees(np.arctan2(cx_w - cx_b, (rb - 40) - wr)))   # lean of the stub from vertical
    save("hand_" + name, hs[y:y + h, x:x + w].copy(), m.copy(), meta, (cx_w, wr))
    meta["hand_" + name]["lean"] = ang
    meta["hand_" + name]["len"] = float(wr)    # wrist to the top of the tile

json.dump(meta, open(os.path.join(OUT, "meta.json"), "w"), indent=1, default=float)
print(json.dumps({k: v for k, v in meta.items() if k.startswith("hand")}, default=float))

# ================================================================ side view (faces right)
sd = cv2.imread(os.path.join(SRC, "side.jpg"))
sfg = bg_mask(sd)
sfg_shoe = bg_mask(sd, 248)
SX, SY = 1040, 1958                        # origin between the feet
# head (anchor = neck pivot), eye / brow / mouth painted out
x0, y0, x1, y1 = 720, 90, 1330, 800
head = sd[y0:y1, x0:x1].copy()
hm = sfg[y0:y1, x0:x1].copy()
cut = np.zeros_like(hm); cv2.circle(cut, (997 - x0, 512 - y0), 262, 1, -1); cut[: 560 - y0] = 1
cut[515 - y0: 592 - y0, 1200 - x0:] = 1      # keep the nose
hm &= cut
paint = np.zeros(hm.shape, np.uint8)
cv2.ellipse(paint, (1168 - x0, 500 - y0), (60, 80), 0, 0, 360, 255, -1)
cv2.rectangle(paint, (1115 - x0, 378 - y0), (1205 - x0, 425 - y0), 255, -1)
cv2.rectangle(paint, (1165 - x0, 612 - y0), (1262 - x0, 662 - y0), 255, -1)
head = cv2.inpaint(head, paint, 25, cv2.INPAINT_TELEA)
save("side_head", head, hm, meta, (1030 - x0, 790 - y0))
# torso incl. hood and folded sleeve, cut at the hem (the hanging hand is redrawn by the rig)
x0, y0, x1, y1 = 800, 780, 1230, 1424
tm = sfg[y0:y1, x0:x1].copy()
save("side_torso", sd[y0:y1, x0:x1].copy(), tm, meta, (SX - x0, SY - y0))
# relaxed hand seen from the side (anchor = wrist at the top)
x0, y0, x1, y1 = 975, 1400, 1100, 1540
m = sfg[y0:y1, x0:x1].copy()
skin = (sd[y0:y1, x0:x1, 2] > 200) & (sd[y0:y1, x0:x1, 1] > 140)
m &= skin.astype(np.uint8)
save("hand_side", sd[y0:y1, x0:x1].copy(), m, meta, (1037 - x0, 1418 - y0))
meta["hand_side"]["lean"] = 180.0           # fingers hang down in the sheet
# shoe (anchor = ankle); trouser pixels removed
x0, y0, x1, y1 = 970, 1815, 1200, 1965
m = sfg_shoe[y0:y1, x0:x1].copy()
m &= (sd[y0:y1, x0:x1].min(axis=2) > 120).astype(np.uint8)
save("side_shoe", sd[y0:y1, x0:x1].copy(), m, meta, (1040 - x0, 1878 - y0))
json.dump(meta, open(os.path.join(OUT, "meta.json"), "w"), indent=1, default=float)
