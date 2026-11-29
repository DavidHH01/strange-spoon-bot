"""Shots of the test story "In my town, every lie makes you shrink".

Each shot(n, W) builds its own scene. n = number of frames, W = list of (word, start_frame, end_frame)
for the narration of that line (frames relative to the shot start)."""
import math
import os
import random

import bpy
from lib import (Char, camera, cam_move, shake, sky, sun, point, box, cyl, ball, plane, mat, hexc, empty,
                 img_mat, text_img, FACES, ease_all)
import sets
import logo

SPOON = os.path.join(FACES, "spoon.png")


def at(W, word, default=0):
    """Frame where `word` (lowercase, no punctuation) is first said."""
    for w, s, e in W:
        if w.lower().strip(".,!?'\"").startswith(word):
            return s
    return default


def kid(loc=(0, 0, 0), rot=180, expr="smile", **k):
    os.makedirs(FACES, exist_ok=True)
    if not os.path.exists(SPOON):
        logo.spoon(SPOON)
    return Char("kid", shirt="f57328", pants="2c3550", hair="5a3520", logo=SPOON, loc=loc, rot=rot, expr=expr, **k)


def dad(loc=(0, 0, 0), rot=180, expr="smile", **k):
    k.setdefault("height", 1.3)
    k.setdefault("scale", 1.12)
    return Char("dad", shirt="2a9d8f", pants="3d405b", hair="2b1d14", hair_style="short", loc=loc, rot=rot,
                expr=expr, **k)


def sis(loc=(0, 0, 0), rot=180, expr="grin", scale=0.18, **k):
    return Char("sis", shirt="ff4fa3", pants="ffffff", hair="c68642", hair_style="long", bow="ff006e", loc=loc,
                rot=rot, expr=expr, scale=scale, **k)


def mayor(loc=(0, 0, 0), rot=180, expr="smug", scale=1.0, **k):
    c = Char("mayor", shirt="1f1f24", pants="1f1f24", tie="c0392b", hair="bdbdbd", hair_style="bald",
                hat="top", loc=loc, rot=rot, expr=expr, scale=scale, shoes="111111", **k)
    box("mayor_stache", (0.7, 0.1, 0.14), (0, -0.6, 0.4), hexc("bdbdbd"), 0.05, c.neck)
    return c


def day():
    sky()
    sun(rot=(52, 0, 35), energy=4.2)


def night():
    sky(top=(0.02, 0.03, 0.09), horizon=(0.08, 0.1, 0.22), strength=0.6)
    sun(rot=(60, 0, -40), energy=0.5, color=(0.6, 0.7, 1.0))


def narrate(c, W, base="smile", talk="talk", gest=True):
    """Lip-flap the narrator while each word is said."""
    for w, s, e in W:
        c.face(s, talk)
        c.face(max(s + 2, e), base)
    if gest and W:
        f, f1 = W[0][1], W[-1][2]
        while f < f1:
            c.pose(f, arms=(random.choice((0, 15, 30)), random.choice((10, 35, 55))),
                   arms_side=(random.choice((4, 10)), random.choice((0, 12))),
                   head=(random.uniform(-5, 5), 0, random.uniform(-8, 8)))
            f += random.randint(14, 22)


def pop_scale(c, f, s0, s1, frames=6):
    """Quick cartoon resize with a little overshoot."""
    c.move(f, scale=s0)
    c.move(f + frames, scale=s1 * (0.92 if s1 < s0 else 1.06))
    c.move(f + frames + 4, scale=s1)


# --------------------------------------------------------------------------- shots
def s1(n, W):
    day(); sets.street(seed=3)
    k = kid((0, -8.2, 0.35), 180, "happy")
    k.walk(0, int(n * 0.45), (-6, -8.2, 0.35), (0, -8.2, 0.35))
    k.move(int(n * 0.45) + 1, rot=180)
    narrate(k, W, "happy", gest=False)
    k.pose(int(n * 0.5), arms=(0, 20), arms_side=(5, 150))
    k.pose(int(n * 0.6), arms=(0, 20), arms_side=(5, 120))
    k.pose(int(n * 0.7), arms=(0, 20), arms_side=(5, 150))
    # a neighbour behind him tells a fib and shrinks
    nb = Char("nb", shirt="8338ec", pants="2b2d42", hair="1b1b1b", hair_style="short", loc=(6, -9.5, 0.35), rot=200,
              expr="smug")
    f = at(W, "shrink", int(n * 0.7))
    nb.talk(int(n * 0.3), f - 2, base="smug", gest=False)
    nb.face(f, "shock")
    pop_scale(nb, f, 1.0, 0.82)
    cam, t = camera((0, 6, 4.5), (1, -8, 3.6), lens=30)
    cam_move(cam, t, 0, (-2, 8, 5))
    cam_move(cam, t, n, (1.5, 4, 4.2), (2, -8.5, 3.2))


def s2(n, W):
    day(); sets.street(seed=3)
    k = kid((-2.2, -8.2, 0.35), 160, "happy")
    d = dad((1.8, -8.6, 0.35), 195, "smile")
    narrate(k, W, "happy", gest=False)
    k.pose(0, arms=(0, 0))
    k.pose(int(n * 0.15), arms=(0, 0), arms_side=(5, 100), head=(0, 0, -25))
    d.pose(0)
    d.pose(int(n * 0.5), arms=(0, 0), arms_side=(10, 10))
    d.face(at(W, "never", int(n * .6)), "happy_closed")
    d.pose(at(W, "never", int(n * .6)), arms=(0, 0), arms_side=(60, 60))
    d.pose(at(W, "not", int(n * .85)), arms=(0, 0), arms_side=(20, 20))
    cam, t = camera((-1, 4, 2.5), (0, -8.4, 4.0), lens=26)
    cam_move(cam, t, 0, target=(-1.5, -8.2, 3.6))
    cam_move(cam, t, int(n * 0.45), target=(1.6, -8.5, 8.0), loc=(0, 3, 3.0))
    cam_move(cam, t, n, target=(1.6, -8.5, 8.3), loc=(0.5, 2, 3.2))


def s3(n, W):
    sets.kitchen(); sky(top=(0.9, 0.9, 0.95), horizon=(1, 1, 1), strength=0.8)
    sun(rot=(45, 0, 20), energy=2.5)
    s = sis((-1.5, 11.0, 4.4), 10, "grin", scale=0.17)
    # one cookie next to her, same size
    ck = cyl("cookie", 0.45, 0.18, (-0.3, 10.8, 4.75), hexc("c68642"), rot=(70, 0, 0))
    for dx, dz in ((-0.15, 0.1), (0.12, -0.08), (0.05, 0.2)):
        ball("chip", 0.07, (-0.3 + dx, 10.68, 4.75 + dz), hexc("3d2314"))
    for i in range(6):
        ball("crumb", 0.06, (-1.2 + i * 0.25, 10.7 + (i % 2) * 0.2, 4.42), hexc("c68642"))
    f = at(W, "now", int(n * 0.55))
    s.face(f, "worried")
    s.pose(0, arms=(0, 0))
    s.pose(f, arms=(0, 0), arms_side=(40, 40))
    k = kid((4.5, 6.5, 0), 20, "smug")
    narrate(k, W, "smug", gest=False)
    cam, t = camera((1.5, 4.5, 6.5), (-1.0, 11, 4.6), lens=40)
    cam_move(cam, t, 0, (2.5, 3, 7), (-0.5, 11, 4.8), 35)
    cam_move(cam, t, n, (0.5, 6.8, 5.6), (-1.0, 11, 4.6), 55)


def s4(n, W, crowd=True):
    day(); sets.stage_square(seed=2, banner_text="TOWN HALL", crowd_n=16 if crowd else 0, podium=True)
    cyl("can", 0.5, 1.2, (0, 6.9, 4.8), hexc("d62828"), m=mat(hexc("d62828"), rough=0.3, metal=0.4))
    cyl("can_top", 0.5, 0.04, (0, 6.9, 5.42), hexc("cccccc"), m=mat(hexc("cccccc"), rough=0.2, metal=0.9))
    m = mayor((0, 6.9, 5.42), 0, "smug", scale=0.16)
    m.talk(0, n, base="smug", gest=True)
    cam, t = camera((0, -6, 7), (0, 6.9, 5.6), lens=55)
    cam_move(cam, t, 0, (0, -4, 6.6), (0, 6.9, 5.9), 45)
    cam_move(cam, t, n, (0, 1.5, 6.1), (0, 6.9, 5.9), 70)


def s5(n, W):
    day(); sets.street(seed=4)
    k = kid((0, -8.2, 0.35), 180, "worried")
    narrate(k, W, "worried", gest=False)
    k.pose(0, arms=(0, 0), arms_side=(0, 0))
    k.pose(int(n * 0.3), arms=(0, 40), arms_side=(0, 20), head=(8, 0, 10))
    sky(top=(0.25, 0.4, 0.7), horizon=(0.5, 0.6, 0.8))
    cam, t = camera((0, 1, 4.6), (0, -8.2, 4.4), lens=35)
    cam_move(cam, t, 0, (0, 2, 4.6), lens=35)
    cam_move(cam, t, n, (0, -1, 4.6), lens=50)


def s6(n, W):
    day(); crowd = sets.stage_square(seed=2, banner_text="NEW PARK!", crowd_n=16)
    m = mayor((0, 6.5, 1.6), 0, "smug", scale=0.16)
    m.talk(0, int(n * 0.45), base="smug", gest=True)
    f = at(W, "started", int(n * 0.7))
    m.face(f - 4, "happy")
    m.move(0, scale=0.16)
    m.move(f, scale=0.16)
    m.move(n, scale=0.9)
    for c in crowd:
        c.face(f, random.choice(("shock", "amazed")))
    cam, t = camera((0, -2.5, 3.2), (0, 6.5, 2.4), lens=45)
    cam_move(cam, t, 0, (0, -2.0, 3.0), (0, 6.5, 2.2), 50)
    cam_move(cam, t, f, (0, -2.5, 3.6), (0, 6.5, 2.6), 45)
    cam_move(cam, t, n, (0, -2.8, 5.5), (0, 6.5, 4.6), 30)


def s7(n, W):
    day(); crowd = sets.stage_square(seed=2, banner_text="NEW PARK!", crowd_n=16)
    m = mayor((0, 6.5, 1.6), 0, "happy", scale=0.9)
    m.move(0, scale=0.9)
    m.move(int(n * 0.35), scale=1.6)
    m.pose(0, arms=(0, 0), arms_side=(30, 30))
    m.pose(int(n * 0.4), arms=(0, 0), arms_side=(150, 150))
    f = at(W, "everyone", int(n * 0.3))
    for i, c in enumerate(crowd):
        c.face(f, random.choice(("happy", "laugh", "happy_closed")))
        base = c.root.location.copy()
        for j, ff in enumerate(range(f + i % 4, n, 8)):
            c.move(ff, loc=(base.x, base.y, base.z + (0.9 if j % 2 == 0 else 0)))
            c.pose(ff, arms=(0, 0), arms_side=(150, 150) if j % 2 == 0 else (120, 120))
    k = kid((20, -1, 0.2), 25, "worried")
    k.face(at(W, "honest", int(n * 0.8)), "smug")
    cam, t = camera((1.5, 13, 13), (0, -8, 2), lens=24)
    cam_move(cam, t, 0, (1.5, 13, 12), (0, -8, 2.5))
    cam_move(cam, t, at(W, "honest", int(n * 0.75)) - 1, (2, 12, 14), (0, -8, 2), 24)
    cam_move(cam, t, at(W, "honest", int(n * 0.75)), (25, -6.5, 4.6), (20, -1, 4.3), 40)
    cam_move(cam, t, n, (24.5, -6, 4.6), (20, -1, 4.3), 46)


def s8(n, W):
    day(); sets.factory_outside(night=False)
    m = mayor((-8, 4, 0.1), 0, "smug", scale=1.0)
    m.walk(0, int(n * 0.85), (-10, 4, 0.1), (-1, 13, 0.1), step=6, swing=30)
    m.idle(0, n)
    k = kid((19, -3.5, 0.1), 235, "shock")
    sets.tree(20.5, -1.5, 1.2)
    cam, t = camera((23, -10, 5.5), (-4, 8, 3), lens=40)
    cam_move(cam, t, 0, (23, -10, 5.5), (-8, 5, 3), 40)
    cam_move(cam, t, n, (23, -9, 5.5), (-2, 11, 3), 45)


def s9(n, W):
    night(); sets.factory_outside(night=True)
    k = kid((0, -10, 0.1), 0, "worried")
    k.walk(0, n, (0, -12, 0.1), (0, 6, 0.1), step=7, swing=30)
    fl = bpy.data.lights.new("flash", "SPOT")
    fl.energy = 2500
    fl.spot_size = math.radians(40)
    fl.color = (1, 0.95, 0.8)
    fo = bpy.data.objects.new("flash", fl)
    bpy.context.collection.objects.link(fo)
    fo.parent = k.root
    fo.location = (0.9, -1.0, 2.6)
    fo.rotation_euler = (math.radians(80), 0, 0)
    cyl("torch", 0.18, 0.8, (1.6, -0.9, 2.3), hexc("222222"), parent=k.root, rot=(80, 0, 0))
    point((0, 20, 16), 800, (1, 0.85, 0.5), 4)
    cam, t = camera((-6, -24, 3), (0, -8, 3), lens=30)
    cam_move(cam, t, 0, (-5, -22, 2.5), (0, -10, 3))
    cam_move(cam, t, n, (-4, -6, 3.0), (0, 8, 5))


def s10(n, W):
    sky(top=(0.02, 0.02, 0.05), horizon=(0.05, 0.05, 0.1), strength=0.3)
    sets.factory_inside()
    k = kid((-5, -2, 0), 20, "amazed")
    point((-7, -7, 7), 1500, (1, 0.85, 0.7), 2)
    f = at(W, "giant", int(n * 0.3))
    k.face(f, "shock")
    k.pose(f, arms=(0, 0), arms_side=(60, 60))
    cam, t = camera((-9, -10, 3), (-4, 0, 4), lens=30)
    cam_move(cam, t, 0, (-9, -10, 3), (-4, 0, 4))
    cam_move(cam, t, f, (-8, -12, 3.5), (0, 10, 7), 26)
    cam_move(cam, t, n, (-6, -16, 3), (0, 12, 8), 24)


def s11(n, W):
    sky(top=(0.02, 0.02, 0.05), horizon=(0.05, 0.05, 0.1), strength=0.3)
    sets.factory_inside()
    m = mayor((0, 6.5, 0.6), 0, "laugh", scale=0.3)
    m.move(0, scale=(0.3, 0.3, 0.3))
    m.move(int(n * 0.55), scale=(0.95, 0.95, 1.15))
    m.move(int(n * 0.65), scale=(1.0, 1.0, 1.0))
    m.pose(0, arms=(0, 0), arms_side=(150, 150))
    k = kid((-10, 2, 0), 70, "shock")
    point((-14, -3, 6), 1500, (1, 0.85, 0.7), 2)
    box("crate_hide", (3, 3, 3), (-8.2, 2.2, 1.5), hexc("8b5a3c"), 0.1)
    f = at(W, "erased", int(n * 0.85))
    cam, t = camera((-3, -9, 4), (0, 6.5, 3), lens=34)
    cam_move(cam, t, 0, (-3, -9, 4), (0, 6.5, 2.5))
    cam_move(cam, t, int(n * 0.6), (-2, -8, 4), (0, 6.5, 4.5))
    cam_move(cam, t, f - 1, (-2, -8, 4), (0, 6.5, 4.5))
    cam_move(cam, t, f, (-3.4, -0.4, 4.6), (-10, 2, 4.4), 40)
    cam_move(cam, t, n, (-4.2, -0.1, 4.5), (-10, 2, 4.4), 46)


def s12(n, W):
    sky(top=(0.15, 0.1, 0.25), horizon=(0.4, 0.25, 0.35), strength=0.8)
    sets.street(seed=5)
    sun(rot=(80, 0, 120), energy=1.8, color=(1, 0.6, 0.4))
    k = kid((0, -8.2, 0.35), 180, "angry")
    narrate(k, W, "angry", gest=False)
    k.pose(0, arms=(0, 0))
    k.face(at(W, "plan", int(n * 0.7)), "smug")
    k.pose(at(W, "plan", int(n * 0.7)), arms=(50, 50), arms_side=(10, 10))
    cam, t = camera((0, 0, 4.5), (0, -8.2, 4.5), lens=40)
    cam_move(cam, t, 0, (0, 0, 4.5), lens=40)
    cam_move(cam, t, n, (0, -3, 4.6), lens=55)


def tv_camera(x, y, rot=0):
    r = empty("tvcam", (x, y, 0))
    r.rotation_euler[2] = math.radians(rot)
    for a in (0, 120, 240):
        box("tripod", (0.15, 0.15, 3.6), (math.sin(math.radians(a)) * 0.5, math.cos(math.radians(a)) * 0.5, 1.6),
            hexc("222222"), 0.03, r, rot=(math.cos(math.radians(a)) * -12, math.sin(math.radians(a)) * 12, 0))
    box("tvbody", (1.0, 2.0, 1.1), (0, 0, 3.8), hexc("333333"), 0.1, r)
    cyl("lens", 0.35, 0.8, (0, -1.3, 3.8), hexc("111111"), parent=r, rot=(90, 0, 0))
    ball("tally", 0.12, (0, -0.6, 4.45), hexc("ff2222"), parent=r, m=mat(hexc("ff2222"), emit=8))
    return r


def ceremony(banner="PARK OPENING", crowd_n=16):
    day()
    crowd = sets.stage_square(seed=2, banner_text=banner, crowd_n=crowd_n)
    tv_camera(-9, -1, 30)
    return crowd


def s13(n, W):
    crowd = ceremony()
    m = mayor((2.8, 7.4, 1.6), 0, "smug", scale=1.2)
    m.pose(0, arms=(0, 0), arms_side=(20, 20))
    k = kid((8, 2, 0.2), 0, "smug")
    k.walk(0, int(n * 0.7), (10, -1, 0.2), (4, 4.2, 0.2), step=7)
    k.move(int(n * 0.7) + 2, rot=-30)
    cyl("kmic", 0.08, 0.9, (1.6, -0.8, 2.6), hexc("222222"), parent=k.root, rot=(60, 0, 0))
    k.pose(int(n * 0.72), arms=(0, 70), arms_side=(0, 10))
    cam, t = camera((17, 0, 4.5), (9, 1, 3.8), lens=30)
    cam_move(cam, t, 0, (17, 0, 4.5), (9, 1, 3.8))
    cam_move(cam, t, n, (11, -1.5, 4.8), (3, 5, 5), 30)


def s14(n, W):
    crowd = ceremony()
    k = kid((4, 4.2, 0.2), -30, "smug")
    cyl("kmic", 0.08, 0.9, (1.6, -0.8, 2.6), hexc("222222"), parent=k.root, rot=(60, 0, 0))
    k.pose(0, arms=(0, 70), arms_side=(0, 10))
    narrate(k, W, "smug", gest=False)
    k.pose(0, arms=(0, 70), arms_side=(0, 10))
    m = mayor((2.8, 7.4, 1.6), 0, "smug", scale=1.2)
    cam, t = camera((7.5, -2, 4.6), (3.5, 5, 4.4), lens=38)
    cam_move(cam, t, 0, (7.5, -2, 4.6), lens=38)
    cam_move(cam, t, n, (6.6, -0.5, 4.6), lens=46)


def s15(n, W):
    crowd = ceremony()
    m = mayor((2.8, 7.4, 1.6), 0, "smug", scale=1.2)
    f_say = at(W, "of", int(n * 0.45))
    m.talk(f_say, f_say + 18, base="happy", gest=False)
    m.pose(f_say, arms=(0, 0), arms_side=(70, 70))
    f = at(W, "shrank", int(n * 0.85))
    m.face(f - 6, "shock")
    pop_scale(m, f, 1.2, 0.85)
    for c in crowd:
        c.face(f + 2, random.choice(("shock", "amazed", "scared")))
    cam, t = camera((2.8, -2, 6.6), (2.8, 7.4, 7.4), lens=45)
    cam_move(cam, t, 0, (2.8, -2, 6.6), (2.8, 7.4, 7.4), 45)
    cam_move(cam, t, f, (2.8, 0, 6.4), (2.8, 7.4, 7.0), 55)
    cam_move(cam, t, n, (2.8, -3, 6.2), (2.8, 7.4, 5.6), 45)
    shake(cam, f, f + 10, 0.08)


def s16(n, W):
    crowd = ceremony()
    m = mayor((2.8, 7.4, 1.6), 0, "scared", scale=0.85)
    f1, f2, f3 = at(W, "and", 0), at(W, "shrank", int(n * .3)), at(W, "until", int(n * .55))
    pop_scale(m, max(0, f1), 0.85, 0.55)
    pop_scale(m, f2 + 8, 0.55, 0.3)
    pop_scale(m, f3, 0.3, 0.05, frames=10)
    m.pose(0, arms=(0, 0), arms_side=(60, 60))
    for i, c in enumerate(crowd):
        c.face(f3 + 4, random.choice(("laugh", "shock", "happy_closed")))
    cam, t = camera((2.8, -4, 4.8), (2.8, 7.4, 4.4), lens=40)
    cam_move(cam, t, 0, (2.8, -4, 4.8), (2.8, 7.4, 4.4), 40)
    cam_move(cam, t, f3, (2.8, 1, 3.4), (2.8, 7.4, 2.4), 55)
    cam_move(cam, t, n, (2.8, 4.0, 2.2), (2.8, 7.4, 1.75), 90)


def s17(n, W):
    day(); sets.park()
    d = dad((0, 2, 0), 0, "happy")
    sash = box("sash", (2.1, 1.08, 0.35), (0, 0, 3.3), hexc("ffd60a"), 0.05, d.body, rot=(0, 40, 0))
    k = kid((-4, 1.5, 0), 10, "happy")
    s = sis((2.6, 0.8, 0), -5, "happy", scale=0.2)
    for c, a in ((d, 150), (k, 150)):
        for j, ff in enumerate(range(int(n * 0.4), n, 9)):
            c.pose(ff, arms=(0, 0), arms_side=(a, a) if j % 2 == 0 else (a - 30, a - 30))
    rng = random.Random(9)
    for i in range(5):
        Char(f"pk{i}", shirt=rng.choice(sets.SHIRTS), pants=rng.choice(sets.PANTS), skin=rng.choice(sets.SKINS),
             hair=rng.choice(sets.HAIRS), hair_style=rng.choice(("spiky", "long", "short")),
             loc=(rng.uniform(-14, 14), rng.uniform(10, 25), 0), rot=rng.uniform(-40, 40), scale=0.8, expr="laugh")
    cam, t = camera((0, -16, 5), (0, 4, 4), lens=30)
    cam_move(cam, t, 0, (-6, -18, 8), (0, 6, 4))
    cam_move(cam, t, n, (0, -12, 4.5), (-0.5, 2, 4.4), 34)


def s18(n, W):
    day(); sets.street(seed=3)
    k = kid((0, -8.2, 0.35), 180, "smug")
    narrate(k, W, "smug", gest=True)
    f = at(W, "height", int(n * 0.85))
    k.face(f + 6, "shock")
    pop_scale(k, f + 6, 1.0, 0.88)
    cam, t = camera((0, 0.5, 4.4), (0, -8.2, 4.3), lens=40)
    cam_move(cam, t, 0, (0, 0.5, 4.4), lens=40)
    cam_move(cam, t, f, (0, -1.5, 4.4), lens=48)
    cam_move(cam, t, n, (0, -1.5, 4.1), (0, -8.2, 3.9), 48)


SHOTS = {i: globals()[f"s{i}"] for i in range(1, 19)}
