"""Blocky sets: town street, town square with stage, old factory (outside / inside), park, kitchen."""
import math
import random

from lib import box, cyl, ball, plane, mat, hexc, img_mat, text_img, point, sun, sky, empty, Char, FACES
import os

HOUSE_COLORS = ["f2c14e", "e76f51", "8ecae6", "a7c957", "f4a6c1", "ffd6a5", "cdb4db", "90e0ef", "f7b267"]
ROOF_COLORS = ["c0392b", "7f4f24", "34495e", "8e44ad", "d35400"]
SHIRTS = ["e63946", "457b9d", "2a9d8f", "f4a261", "8338ec", "ff006e", "3a86ff", "06d6a0", "ffbe0b", "6d597a"]
PANTS = ["264653", "2b2d42", "5c4033", "3d405b", "1d3557", "6c757d"]
HAIRS = ["2b1d14", "5a3520", "d4a373", "1b1b1b", "a0522d", "e9c46a"]
SKINS = ["f6c99b", "e0ac69", "c68642", "8d5524", "ffdbac", "f1c27d"]


def ground(color="7cc95b", size=400):
    plane("ground", size, size, (0, 0, 0), (0, 0, 0), color=hexc(color))


def tree(x, y, s=1.0, leaves="4caf50"):
    cyl("trunk", 0.35 * s, 3 * s, (x, y, 1.5 * s), hexc("7a4b2a"))
    box("leaves", (2.8 * s, 2.8 * s, 2.4 * s), (x, y, 3.8 * s), hexc(leaves), 0.5 * s)
    box("leaves2", (2.0 * s, 2.0 * s, 1.6 * s), (x + 0.2 * s, y - 0.1 * s, 5.2 * s), hexc(leaves), 0.4 * s)


def house(x, y, w=8, d=7, h=6, color=None, roof=None, rot=0, door="7a4b2a", rng=random):
    color = hexc(color or rng.choice(HOUSE_COLORS))
    roofc = hexc(roof or rng.choice(ROOF_COLORS))
    root = empty("house", (x, y, 0))
    root.rotation_euler[2] = math.radians(rot)
    box("walls", (w, d, h), (0, 0, h / 2), color, 0.12, root)
    # pitched roof: two slanted slabs
    ang = 32
    half = w / 2 / math.cos(math.radians(ang)) + 0.4
    for sgn in (-1, 1):
        box("roof", (half, d + 0.8, 0.4), (sgn * w / 4, 0, h + math.tan(math.radians(ang)) * w / 4),
            roofc, 0.08, root, rot=(0, -sgn * ang, 0))
    gable = box("gable", (w * 0.6, d - 0.2, math.tan(math.radians(ang)) * w / 2 * 0.9),
                (0, 0, h + math.tan(math.radians(ang)) * w / 4 * 0.85), color, 0.05, root)
    # front: door + windows (front faces -y)
    box("door", (1.4, 0.2, 2.6), (0, -d / 2 - 0.05, 1.3), hexc(door), 0.06, root)
    win = mat(hexc("9fd3ff"), rough=0.15)
    frame = mat(hexc("ffffff"))
    for wx in (-w / 3.2, w / 3.2):
        box("winframe", (1.9, 0.22, 1.9), (wx, -d / 2 - 0.04, h * 0.55), m=frame, bevel=0.05, parent=root)
        box("win", (1.5, 0.26, 1.5), (wx, -d / 2 - 0.05, h * 0.55), m=win, bevel=0.02, parent=root)
    box("winup", (1.5, 0.26, 1.2), (0, -d / 2 - 0.05, h * 0.85), m=win, bevel=0.02, parent=root)
    return root


def street(seed=1, houses=True, crowd=0, night=False):
    rng = random.Random(seed)
    ground("78c850")
    # road along x
    box("road", (300, 12, 0.1), (0, 0, 0.05), hexc("4a4e57"), 0)
    for x in range(-150, 150, 8):
        box("lane", (3.5, 0.4, 0.12), (x, 0, 0.07), hexc("f1f1f1"), 0)
    for sgn in (-1, 1):
        box("sidewalk", (300, 5, 0.35), (0, sgn * 8.5, 0.17), hexc("d9d9d9"), 0.05)
        box("curb", (300, 0.4, 0.45), (0, sgn * 6.1, 0.22), hexc("bfbfbf"), 0.05)
    if houses:
        for sgn in (-1, 1):
            x = -70
            while x < 70:
                w = rng.choice((8, 9, 10))
                house(x, sgn * 17, w, 7, rng.choice((5.5, 6, 7)), rot=0 if sgn > 0 else 180, rng=rng)
                tree(x + w / 2 + 1.6, sgn * 12.5, rng.uniform(0.8, 1.1))
                for fx in range(int(-w / 2), int(w / 2) + 1, 2):
                    box("fence", (0.3, 0.3, 1.2), (x + fx, sgn * 12.2, 0.95), hexc("ffffff"), 0.05)
                box("fencebar", (w + 3, 0.2, 0.25), (x, sgn * 12.2, 1.2), hexc("ffffff"), 0.03)
                x += w + 4
    for x in range(-60, 61, 20):
        cyl("lamp", 0.15, 6, (x + 10, -11.2, 3), hexc("333333"))
        ball("lampball", 0.45, (x + 10, -11.2, 6.1), hexc("fff4c2"), m=mat(hexc("fff4c2"), emit=4 if night else 0.5))


def stage_square(seed=2, banner_text="NEW PARK!", crowd_n=24, podium=True):
    rng = random.Random(seed)
    ground("78c850")
    box("plaza", (70, 50, 0.2), (0, 0, 0.1), hexc("e8dcc8"), 0)
    for x in range(-34, 35, 4):
        box("tile", (0.12, 50, 0.22), (x, 0, 0.11), hexc("d8cbb5"), 0)
    # stage
    box("stage", (26, 10, 1.6), (0, 10, 0.8), hexc("8b5a3c"), 0.1)
    box("stagefront", (26, 0.3, 1.6), (0, 4.9, 0.8), hexc("c0392b"), 0.05)
    box("backdrop", (26, 0.6, 11), (0, 15, 5.5), hexc("1d3557"), 0.1)
    for i in range(9):
        box("flag", (1.6, 0.2, 2.0), (-12 + i * 3, 14.6, 10.2), hexc(SHIRTS[i % len(SHIRTS)]), 0.05, rot=(0, 0, 0))
    p = os.path.join(FACES, "banner_" + banner_text.replace(" ", "_").replace("!", "") + ".png")
    text_img(p, banner_text, (1600, 400), (255, 214, 10, 255), (29, 53, 87), 230)
    plane("banner", 16, 4, (0, 14.65, 6.5), (90, 0, 0), img_mat(p, alpha=False))
    if podium:
        box("podium", (2.6, 1.8, 2.6), (0, 7.5, 2.9), hexc("6d4c41"), 0.1)
        cyl("mic", 0.06, 1.2, (0, 6.9, 4.6), hexc("333333"), rot=(20, 0, 0))
        ball("micball", 0.2, (0, 6.7, 5.2), hexc("222222"))
    # speakers
    for x in (-12, 12):
        box("speaker", (2.2, 2, 4), (x, 8, 3.6), hexc("222222"), 0.1)
        cyl("cone", 0.6, 0.1, (x, 6.95, 4.4), hexc("555555"), rot=(90, 0, 0))
    for x in (-30, -22, 22, 30):
        tree(x, 22, 1.2)
    for x in range(-40, 41, 12):
        house(x, 40, 10, 7, rng.choice((6, 8, 10)), rot=180, rng=rng)
    crowd = []
    for i in range(crowd_n):
        x = -16 + (i % 8) * 4.4 + rng.uniform(-0.8, 0.8)
        y = -4 - (i // 8) * 4.0 + rng.uniform(-0.6, 0.6)
        c = Char(f"crowd{i}", shirt=rng.choice(SHIRTS), pants=rng.choice(PANTS), skin=rng.choice(SKINS),
                 hair=rng.choice(HAIRS), hair_style=rng.choice(("spiky", "short", "long", "short")),
                 loc=(x, y, 0), rot=180 + rng.uniform(-15, 15), scale=0.95, expr="smile")
        crowd.append(c)
    return crowd


def factory_outside(night=True):
    ground("3e5c3a" if night else "78c850")
    box("lot", (60, 40, 0.15), (0, 10, 0.07), hexc("55575e"), 0)
    box("factory", (34, 16, 14), (0, 22, 7), hexc("8a8f98"), 0.15)
    box("roofline", (35, 17, 0.8), (0, 22, 14.2), hexc("5e636b"), 0.1)
    for x in (-12, 12):
        cyl("chimney", 1.4, 12, (x, 26, 20), hexc("7a3e2c"))
    box("gate", (8, 0.4, 7), (0, 13.9, 3.5), hexc("4a4f57"), 0.05)
    for i in range(6):
        box("gateline", (8, 0.45, 0.15), (0, 13.85, 0.8 + i * 1.1), hexc("3a3f47"), 0)
    winm = mat(hexc("ffd166"), emit=3 if night else 0)
    for x in (-13, -8, 8, 13):
        box("fwin", (3, 0.3, 2.2), (x, 13.9, 9), m=winm, bevel=0.03)
    p = os.path.join(FACES, "factory_sign.png")
    text_img(p, "OLD FACTORY", (1400, 260), (60, 60, 60, 255), (255, 210, 60), 170)
    plane("sign", 12, 2.2, (0, 13.75, 12.2), (90, 0, 0), img_mat(p, alpha=False, emit=0.6))
    # fence
    for x in range(-28, 29, 2):
        cyl("fencepost", 0.08, 3, (x, 0, 1.5), hexc("777777"))
    box("fencewire", (58, 0.05, 0.08), (0, 0, 2.6), hexc("888888"), 0)
    box("fencewire2", (58, 0.05, 0.08), (0, 0, 1.4), hexc("888888"), 0)
    for x in (-24, 24):
        tree(x, 6, 1.1, leaves="2f6b3a")


def factory_inside():
    box("floor", (40, 40, 0.2), (0, 10, -0.1), hexc("4b4f58"), 0)
    box("backwall", (40, 0.5, 18), (0, 22, 9), hexc("3b3f47"), 0.05)
    for x in (-20, 20):
        box("sidewall", (0.5, 40, 18), (x, 10, 9), hexc("3b3f47"), 0.05)
    # the machine
    box("machine", (10, 6, 9), (0, 14, 4.5), hexc("6c7a89"), 0.3)
    box("machine_top", (7, 4.5, 2.5), (0, 14, 10), hexc("5d6d7e"), 0.3)
    for x in (-3.2, 0, 3.2):
        ball("bulb", 0.55, (x, 10.9, 7.6), (1, 0.3, 0.2), m=mat(hexc(("ff4d4d", "4dff88", "ffd24d")[int(x / 3.2) + 1]), emit=6))
    cyl("tube", 0.7, 12, (-6.5, 14, 6), hexc("9aa6b2"), rot=(0, 20, 0))
    cyl("tube2", 0.7, 12, (6.5, 14, 6), hexc("9aa6b2"), rot=(0, -20, 0))
    # stretching platform with two clamps
    cyl("platform", 2.6, 0.6, (0, 6.5, 0.3), hexc("2f3640"))
    ring = mat(hexc("00e5ff"), emit=5)
    cyl("glow", 2.7, 0.12, (0, 6.5, 0.65), (0, 1, 1), m=ring)
    box("arm_up", (1.0, 1.0, 5), (0, 9.5, 12), hexc("2f3640"), 0.1)
    box("clamp", (2.8, 1.6, 0.8), (0, 7.2, 9.6), hexc("2f3640"), 0.1)
    p = os.path.join(FACES, "stretch_sign.png")
    text_img(p, "STRETCH-O-MATIC", (1600, 280), (20, 20, 25, 255), (0, 229, 255), 180)
    plane("msign", 9, 1.6, (0, 10.85, 10.5), (90, 0, 0), img_mat(p, alpha=False, emit=1.5))
    point((0, 4, 9), 2500, (0.4, 0.9, 1.0), 2)
    point((-10, 0, 12), 1500, (1, 0.7, 0.4), 3)
    point((10, -2, 10), 1200, (0.7, 0.8, 1.0), 3)
    for x in (-14, 14):
        box("crate", (3, 3, 3), (x, 16, 1.5), hexc("8b5a3c"), 0.1)
        box("crate2", (2.4, 2.4, 2.4), (x + 0.4, 16, 4.2), hexc("a0522d"), 0.1)


def park():
    ground("6cc04a")
    box("path", (6, 120, 0.1), (0, 20, 0.05), hexc("e9d8a6"), 0)
    cyl("fountain", 4, 1.2, (0, 18, 0.6), hexc("bfc5cc"))
    cyl("water", 3.6, 0.1, (0, 18, 1.2), hexc("4fc3f7"), m=mat(hexc("4fc3f7"), rough=0.1))
    cyl("spout", 0.5, 3, (0, 18, 2.5), hexc("bfc5cc"))
    rng = random.Random(5)
    for i in range(14):
        x = rng.choice((-1, 1)) * rng.uniform(7, 30)
        tree(x, rng.uniform(-5, 50), rng.uniform(0.9, 1.4))
    for i, c in enumerate(("ff595e", "ffca3a", "8ac926", "1982c4", "6a4c93")):
        ball("balloon", 0.8, (-6 + i * 3, 8 + (i % 2) * 2, 9 + (i % 3)), hexc(c), m=mat(hexc(c), rough=0.25))
        cyl("string", 0.02, 6, (-6 + i * 3, 8 + (i % 2) * 2, 5.5 + (i % 3)), hexc("ffffff"))
    box("slide", (2, 8, 0.3), (12, 4, 2.5), hexc("ff595e"), 0.1, rot=(30, 0, 0))
    box("swingbar", (8, 0.4, 0.4), (-12, 6, 6), hexc("1982c4"), 0.1)
    for x in (-15.8, -8.2):
        box("swingleg", (0.4, 0.4, 6.4), (x, 6, 3), hexc("1982c4"), 0.1)


def kitchen():
    box("floor", (30, 30, 0.2), (0, 6, -0.1), hexc("f3e9dc"), 0)
    for x in range(-15, 16, 3):
        for y in range(-9, 22, 3):
            if (x // 3 + y // 3) % 2 == 0:
                box("tile", (3, 3, 0.22), (x + 1.5, y + 1.5, -0.09), hexc("e0d2bf"), 0)
    box("wall", (30, 0.5, 14), (0, 14, 7), hexc("a8dadc"), 0.05)
    box("counter", (14, 3, 4), (0, 11.5, 2), hexc("ffffff"), 0.1)
    box("countertop", (14.4, 3.4, 0.4), (0, 11.5, 4.2), hexc("6d6875"), 0.05)
    box("fridge", (4, 3, 9), (10, 11.5, 4.5), hexc("e9ecef"), 0.25)
    # cookie jar
    cyl("jar", 1.0, 1.8, (-3, 11.2, 5.3), hexc("cdeffa"), m=mat(hexc("cdeffa"), rough=0.05))
    cyl("lid", 1.05, 0.3, (-3, 11.2, 6.3), hexc("e76f51"))
    box("window", (6, 0.3, 4), (-8, 13.7, 9), m=mat(hexc("bde0fe"), emit=1.0), bevel=0.05)
    point((0, 2, 12), 800, (1, 0.95, 0.85), 4)
