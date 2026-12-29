"""Data-driven shots: builds a Blender scene for one line of a story.json (see STORY_FORMAT.md).

shot(spec, cast, n, W): spec = line["shot"], cast = story["cast"], n = frames, W = [(word, f0, f1)].
Everything is forgiving: unknown keys are ignored, values are clamped, missing ones get defaults."""
import math
import os
import random

import bpy
from mathutils import Vector

import lib
import sets
import logo
from lib import (Char, camera, cam_move, shake, sky, sun, point, box, cyl, ball, plane, mat, hexc, empty,
                 img_mat, text_img, FACES)

SPOON = os.path.join(FACES, "spoon.png")

# ------------------------------------------------------------------ characters
PRESETS = {
    "kid": dict(shirt="f57328", pants="2c3550", hair="5a3520", hair_style="spiky", logo="spoon"),
    "girl": dict(shirt="ff4fa3", pants="ffffff", hair="c68642", hair_style="long", bow="ff006e"),
    "dad": dict(shirt="2a9d8f", pants="3d405b", hair="2b1d14", hair_style="short", height=1.3, scale=1.12),
    "mom": dict(shirt="8338ec", pants="264653", hair="5a3520", hair_style="long", height=1.2, scale=1.08),
    "grandma": dict(shirt="f4a6c1", pants="6d597a", hair="e0e0e0", hair_style="long", height=1.1, scale=1.0),
    "grandpa": dict(shirt="a7c957", pants="5c4033", hair="e0e0e0", hair_style="bald", height=1.15, scale=1.0),
    "mayor": dict(shirt="1f1f24", pants="1f1f24", tie="c0392b", hair="bdbdbd", hair_style="bald", hat="top",
                  shoes="111111", stache=True, height=1.15, scale=1.05),
    "rich": dict(shirt="ffd60a", pants="1f1f24", tie="1f1f24", hair="d4a373", hair_style="short", hat="top",
                 shoes="111111", height=1.15, scale=1.05),
    "teacher": dict(shirt="6d597a", pants="2b2d42", hair="2b1d14", hair_style="long", glasses=True, height=1.2,
                    scale=1.08),
    "cop": dict(shirt="1d3557", pants="1d3557", hair="1b1b1b", hair_style="short", hat="cap", height=1.25, scale=1.1),
    "chef": dict(shirt="ffffff", pants="2b2d42", hair="5a3520", hair_style="short", hat="chef", height=1.2, scale=1.08),
    "bully": dict(shirt="e63946", pants="2b2d42", hair="1b1b1b", hair_style="spiky", height=1.1, scale=1.1),
    "friend": dict(shirt="06d6a0", pants="3d405b", hair="e9c46a", hair_style="short"),
}
SKINS = sets.SKINS


def make_char(who, cast, expr="smile", scale=None):
    c = dict(PRESETS.get(who, {}))
    spec = cast.get(who, {}) if isinstance(cast, dict) else {}
    if isinstance(spec, dict):
        c.update(PRESETS.get(spec.get("preset", ""), {}))
        c.update({k: v for k, v in spec.items() if k != "preset"})
    if not c:
        rng = random.Random(who)
        c = dict(shirt=rng.choice(sets.SHIRTS), pants=rng.choice(sets.PANTS), hair=rng.choice(sets.HAIRS),
                 hair_style=rng.choice(("spiky", "short", "long")), skin=rng.choice(SKINS))
    stache = c.pop("stache", False)
    lg = c.pop("logo", None)
    if lg == "spoon":
        os.makedirs(FACES, exist_ok=True)
        if not os.path.exists(SPOON):
            logo.spoon(SPOON)
        lg = SPOON
    elif lg:
        lg = None
    kw = {k: c[k] for k in ("shirt", "pants", "skin", "hair", "hair_style", "hat", "height", "shoes", "tie",
                           "glasses", "bow") if k in c}
    s = float(scale if scale is not None else c.get("scale", 1.0))
    ch = Char(who, logo=lg, expr=expr, scale=s, **kw)
    ch.base_scale = s
    ch.height_k = float(c.get("height", 1.0))
    if stache:
        box(who + "_stache", (0.7, 0.1, 0.14), (0, -0.6, 0.4), hexc("bdbdbd"), 0.05, ch.neck)
    return ch


# ------------------------------------------------------------------ sets
def V(x, y, z=0.0):
    return Vector((x, y, z))


def _day(time):
    if time == "night":
        sky(top=(0.02, 0.03, 0.09), horizon=(0.08, 0.1, 0.22), strength=0.6)
        sun(rot=(60, 0, -40), energy=0.5, color=(0.6, 0.7, 1.0))
    elif time == "sunset":
        sky(top=(0.15, 0.1, 0.25), horizon=(0.9, 0.5, 0.35), strength=0.9)
        sun(rot=(80, 0, 120), energy=2.2, color=(1, 0.6, 0.4))
    else:
        sky()
        sun(rot=(52, 0, 35), energy=4.2)


def _indoor(time):
    sky(top=(0.85, 0.88, 0.95), horizon=(1, 1, 1), strength=0.7)
    sun(rot=(45, 0, 20), energy=1.5 if time != "night" else 0.3)


# zone = origin (feet height in z), half width along "right", depth along "back", fwd = toward the camera
SETS = {
    "street": dict(build=lambda o, t: (_day(t), sets.street(seed=o.get("seed", 3), night=t == "night")),
                   zones={"main": dict(o=V(0, -8.2, 0.35), w=12, d=2.5, fwd=V(0, 1))}, clamp=(-60, 60, -12, 12.5)),
    "square": dict(build=lambda o, t: (_day(t), sets.stage_square(seed=2, banner_text=str(o.get("banner", "TOWN HALL"))[:18].upper(),
                                                                  crowd_n=int(min(32, max(0, o.get("crowd", 16)))),
                                                                  podium=o.get("podium", True))),
                   zones={"stage": dict(o=V(0, 6.6, 1.6), w=11, d=6, fwd=V(0, -1)),
                          "plaza": dict(o=V(0, 1.5, 0.2), w=20, d=2.5, fwd=V(0, -1))},
                   avoid=[(-18, 18, -14, -2.5)], crowd_box=True),
    "park": dict(build=lambda o, t: (_day(t), sets.park()),
                 zones={"main": dict(o=V(0, 2, 0), w=10, d=8, fwd=V(0, -1))}),
    "kitchen": dict(build=lambda o, t: (_indoor(t), sets.kitchen()),
                    zones={"main": dict(o=V(0, 5, 0), w=10, d=4, fwd=V(0, -1)),
                           "counter": dict(o=V(0, 11.0, 4.4), w=5, d=0.4, fwd=V(0, -1))}),
    "factory_out": dict(build=lambda o, t: (_day(t), sets.factory_outside(night=t == "night")),
                        zones={"main": dict(o=V(0, 6, 0.1), w=14, d=7, fwd=V(0, -1))}),
    "factory_in": dict(build=lambda o, t: (sky(top=(0.02, 0.02, 0.05), horizon=(0.05, 0.05, 0.1), strength=0.3),
                                           sets.factory_inside(), point((-7, -7, 7), 1500, (1, 0.85, 0.7), 2)),
                       zones={"main": dict(o=V(0, 1, 0), w=12, d=4, fwd=V(0, -1)),
                              "machine": dict(o=V(0, 6.5, 0.6), w=1, d=0.2, fwd=V(0, -1))}),
    "bedroom": dict(build=lambda o, t: (_indoor(t), sets.bedroom()),
                    zones={"main": dict(o=V(0, 4, 0), w=10, d=6, fwd=V(0, -1)),
                           "bed": dict(o=V(-8, 9.5, 2.4), w=2.5, d=1, fwd=V(0, -1))}),
    "classroom": dict(build=lambda o, t: (_indoor(t), sets.classroom()),
                      zones={"main": dict(o=V(0, 6, 0), w=12, d=4, fwd=V(0, -1))}),
    "living_room": dict(build=lambda o, t: (_indoor(t), sets.living_room()),
                        zones={"main": dict(o=V(0, 4, 0), w=10, d=4, fwd=V(0, -1)),
                               "sofa": dict(o=V(0, 9.2, 2.2), w=4, d=0.3, fwd=V(0, -1))}),
    "shop": dict(build=lambda o, t: (_indoor(t), sets.shop()),
                 zones={"main": dict(o=V(0, 2, 0), w=12, d=6, fwd=V(0, -1)),
                        "behind_counter": dict(o=V(0, 8.5, 0), w=3, d=0.5, fwd=V(0, -1))}),
    "office": dict(build=lambda o, t: (_indoor(t), sets.office()),
                   zones={"main": dict(o=V(0, 3, 0), w=10, d=4, fwd=V(0, -1)),
                          "desk": dict(o=V(0, 10.5, 0), w=3, d=0.3, fwd=V(0, -1))}),
}


def zone_of(setname, zname):
    z = SETS[setname]["zones"]
    return z.get(zname) or next(iter(z.values()))


def basis(zone):
    fwd = zone["fwd"].normalized()
    view = -fwd
    right = Vector((view.y, -view.x, 0))
    return fwd, right


def place(setname, a):
    """World position of an actor/prop spec: x -1..1 (screen left..right), d 0..1 (front..back), z extra."""
    zone = zone_of(setname, a.get("zone", ""))
    fwd, right = basis(zone)
    x = max(-1.2, min(1.2, float(a.get("x", 0))))
    d = max(0.0, min(1.0, float(a.get("d", 0.3))))
    p = zone["o"] + right * (x * zone["w"]) - fwd * (d * zone["d"])
    p.z = zone["o"].z + float(a.get("z", 0))
    return p, zone


def facing_rot(dirv):
    return math.degrees(math.atan2(dirv.x, -dirv.y))


# ------------------------------------------------------------------ timing helpers
def word_frame(W, n, ref, default_frac=0.0):
    """ref: {"word": "..."} or {"at": 0..1}. Returns a frame."""
    if isinstance(ref, dict):
        w = str(ref.get("word", "")).lower().strip(".,!?'\"")
        if w:
            for t, s, e in W:
                if t.lower().strip(".,!?'\"").startswith(w):
                    return int(s + int(ref.get("delay", 0) * lib.FPS))
        if "at" in ref:
            return int(max(0, min(1, float(ref["at"]))) * (n - 1))
    return int(default_frac * (n - 1))


EXPRS = {"neutral", "smile", "happy", "happy_closed", "laugh", "grin", "smug", "shock", "amazed", "scared", "sad",
         "angry", "worried", "talk"}
EXPR_ALIAS = {"surprised": "shock", "shocked": "shock", "excited": "happy", "proud": "smug", "cry": "sad",
              "crying": "sad", "mad": "angry", "nervous": "worried", "evil": "smug", "confident": "smug",
              "gasp": "shock", "suspicious": "smug", "thinking": "worried", "bored": "neutral", "cheer": "laugh"}

POSES = {  # arms (forward L, R), arms_side (L, R), head (x, y, z)
    "idle": dict(arms=(0, 0), arms_side=(4, 4)),
    "arms_out": dict(arms=(0, 0), arms_side=(70, 70)),
    "cheer": dict(arms=(0, 0), arms_side=(155, 155)),
    "point": dict(arms=(0, 85), arms_side=(4, 8)),
    "point_left": dict(arms=(85, 0), arms_side=(8, 4)),
    "point_up": dict(arms=(0, 0), arms_side=(4, 165)),
    "shrug": dict(arms=(30, 30), arms_side=(40, 40), head=(0, 0, 8)),
    "facepalm": dict(arms=(0, 140), arms_side=(4, 25), head=(15, 0, 0)),
    "think": dict(arms=(0, 120), arms_side=(4, 30), head=(-6, 0, 10)),
    "hands_hips": dict(arms=(-10, -10), arms_side=(35, 35)),
    "scared": dict(arms=(60, 60), arms_side=(10, 10), head=(-8, 0, 0)),
    "hold": dict(arms=(0, 60), arms_side=(4, 6)),
    "present": dict(arms=(35, 35), arms_side=(45, 45)),
    "sad": dict(arms=(0, 0), arms_side=(2, 2), head=(18, 0, 0)),
    "look_up": dict(arms=(0, 0), arms_side=(8, 8), head=(-22, 0, 0)),
    "look_down": dict(arms=(0, 0), arms_side=(6, 6), head=(22, 0, 0)),
}
ANIMATED = {"wave", "clap", "dance", "jump", "shake", "cheer_jump", "cry"}


# ------------------------------------------------------------------ props
def prop(p, setname, i):
    t = str(p.get("type", "box")).lower()
    pos, zone = place(setname, p)
    s = max(0.05, min(20.0, float(p.get("size", 1.0))))
    col = hexc(p.get("color", "e63946")) if isinstance(p.get("color"), str) else (0.8, 0.2, 0.2)
    root = empty(f"prop{i}", pos)
    fwd, right = basis(zone)
    root.rotation_euler[2] = math.radians(facing_rot(fwd))
    root.scale = (s, s, s)
    P = root
    if t == "can":
        cyl("can", 0.5, 1.2, (0, 0, 0.6), col, parent=P, m=mat(col, rough=0.3, metal=0.4))
    elif t == "cookie":
        cyl("cookie", 0.6, 0.22, (0, 0, 0.6), hexc("c68642"), parent=P, rot=(80, 0, 0))
        for dx, dz in ((-0.2, 0.75), (0.15, 0.5), (0.05, 0.85)):
            ball("chip", 0.09, (dx, -0.12, dz), hexc("3d2314"), parent=P)
    elif t in ("cake", "pie"):
        cyl("cake", 1.0, 0.8, (0, 0, 0.4), hexc("ffafcc"), parent=P)
        cyl("icing", 1.02, 0.15, (0, 0, 0.85), hexc("ffffff"), parent=P)
        for k in range(5):
            a = k * 72
            cyl("candle", 0.06, 0.5, (0.6 * math.cos(math.radians(a)), 0.6 * math.sin(math.radians(a)), 1.15), hexc("ffd60a"), parent=P)
    elif t == "gift":
        box("gift", (1.6, 1.6, 1.4), (0, 0, 0.7), col, 0.08, P)
        box("ribbon", (0.3, 1.65, 1.45), (0, 0, 0.7), hexc("ffd60a"), 0.02, P)
        box("ribbon2", (1.65, 0.3, 1.45), (0, 0, 0.7), hexc("ffd60a"), 0.02, P)
    elif t in ("coin", "gold"):
        cyl("coin", 0.6, 0.15, (0, 0, 0.6), hexc("ffd60a"), parent=P, rot=(80, 0, 0),
            m=mat(hexc("ffd60a"), rough=0.2, metal=1.0))
    elif t in ("money", "cash"):
        for k in range(4):
            box("bill", (1.6, 0.8, 0.12), (0, 0, 0.06 + k * 0.13), hexc("52b788"), 0.02, P)
    elif t == "trophy":
        gm = mat(hexc("ffd60a"), rough=0.2, metal=1.0)
        box("base", (1.0, 1.0, 0.4), (0, 0, 0.2), hexc("5c4033"), 0.05, P)
        cyl("stem", 0.12, 0.8, (0, 0, 0.8), hexc("ffd60a"), parent=P, m=gm)
        cyl("cup", 0.55, 0.8, (0, 0, 1.5), hexc("ffd60a"), parent=P, m=gm)
    elif t == "spoon":   # the magic Strange Spoon: silver, glowing bowl, sparkles
        sm = mat(hexc("dfe6ee"), rough=0.15, metal=1.0)
        glow = mat(hexc("c77dff"), emit=12)
        box("handle", (0.18, 0.08, 1.5), (0, 0, 0.75), m=sm, bevel=0.04, parent=P)
        b = ball("bowl", 0.36, (0, 0, 1.75), None, parent=P, m=sm)
        b.scale = (1.0, 0.45, 1.3)
        ball("glow", 0.24, (0, -0.1, 1.75), None, parent=P, m=glow)
        for i in range(6):
            a = i * 1.047
            ball(f"spark{i}", 0.09, (0.7 * math.cos(a), 0, 1.75 + 0.7 * math.sin(a)), None, parent=P, m=glow, sub=1)
        lt = point((0, -0.6, 1.8), energy=260, color=(0.75, 0.55, 1.0), radius=0.3)
        lt.parent = P
    elif t == "phone":
        box("phone", (0.7, 0.12, 1.3), (0, 0, 0.65), hexc("222222"), 0.08, P)
        box("screen", (0.6, 0.02, 1.1), (0, -0.07, 0.65), m=mat(hexc("4cc9f0"), emit=2), bevel=0.02, parent=P)
    elif t == "book":
        box("book", (1.2, 0.3, 1.6), (0, 0, 0.8), col, 0.05, P)
    elif t == "ball":
        ball("ball", 0.6, (0, 0, 0.6), col, parent=P)
    elif t == "balloon":
        ball("balloon", 0.8, (0, 0, 4.5), col, parent=P, m=mat(col, rough=0.25))
        cyl("string", 0.02, 4, (0, 0, 2), hexc("ffffff"), parent=P)
    elif t == "car":
        box("body", (4.5, 2.2, 1.2), (0, 0, 1.0), col, 0.3, P)
        box("top", (2.6, 2.0, 1.0), (-0.2, 0, 2.0), col, 0.3, P)
        box("glass", (2.4, 2.05, 0.7), (-0.2, 0, 2.05), m=mat(hexc("9fd3ff"), rough=0.1), bevel=0.2, parent=P)
        for x in (-1.5, 1.5):
            for y in (-1.1, 1.1):
                cyl("wheel", 0.55, 0.4, (x, y, 0.55), hexc("222222"), parent=P, rot=(90, 0, 0))
    elif t == "mic":
        cyl("stand", 0.06, 3.6, (0, 0, 1.8), hexc("333333"), parent=P)
        ball("mic", 0.2, (0, 0, 3.7), hexc("222222"), parent=P)
    elif t in ("tvcamera", "camera"):
        box("tvbody", (1.0, 2.0, 1.1), (0, 0, 3.8), hexc("333333"), 0.1, P)
        cyl("lens", 0.35, 0.8, (0, -1.3, 3.8), hexc("111111"), parent=P, rot=(90, 0, 0))
        for a in (0, 120, 240):
            box("tripod", (0.15, 0.15, 3.6), (math.sin(math.radians(a)) * 0.5, math.cos(math.radians(a)) * 0.5, 1.6),
                hexc("222222"), 0.03, P)
    elif t in ("machine", "robot"):
        box("machine", (4, 3, 5), (0, 0, 2.5), hexc("6c7a89"), 0.3, P)
        for k, c in enumerate(("ff4d4d", "4dff88", "ffd24d")):
            ball("bulb", 0.35, (-1.2 + k * 1.2, -1.55, 3.8), hexc(c), parent=P, m=mat(hexc(c), emit=6))
    elif t == "crate":
        box("crate", (2, 2, 2), (0, 0, 1), hexc("8b5a3c"), 0.1, P)
    elif t == "table":
        box("top", (4, 2.4, 0.3), (0, 0, 2.6), col, 0.05, P)
        for x in (-1.8, 1.8):
            for y in (-1.0, 1.0):
                box("leg", (0.25, 0.25, 2.5), (x, y, 1.25), col, 0.03, P)
    elif t == "chair":
        box("seat", (1.6, 1.6, 0.25), (0, 0, 1.6), col, 0.05, P)
        box("back", (1.6, 0.25, 1.8), (0, 0.7, 2.5), col, 0.05, P)
        for x in (-0.7, 0.7):
            for y in (-0.7, 0.7):
                box("leg", (0.2, 0.2, 1.5), (x, y, 0.75), col, 0.03, P)
    elif t in ("xmas_tree", "christmas_tree"):
        for k, (r, z) in enumerate(((1.6, 1.2), (1.25, 2.4), (0.9, 3.5))):
            bpy.ops.mesh.primitive_cone_add(radius1=r, depth=1.6, location=(0, 0, z))
            o = bpy.context.active_object; o.parent = P; o.data.materials.append(mat(hexc("2d6a4f")))
        cyl("trunk", 0.25, 0.6, (0, 0, 0.3), hexc("6d4c41"), parent=P)
        for k in range(10):
            a = k * 1.3
            ball("ornament", 0.14, (math.cos(a) * (1.3 - k * 0.09), math.sin(a) * (1.3 - k * 0.09), 0.9 + k * 0.28),
                 hexc(("e63946", "ffd60a", "3a86ff")[k % 3]), parent=P, m=mat(hexc(("e63946", "ffd60a", "3a86ff")[k % 3]), emit=1.5))
        ball("star", 0.25, (0, 0, 4.4), hexc("ffd60a"), parent=P, m=mat(hexc("ffd60a"), emit=4))
    elif t == "snowman":
        for r, z in ((0.9, 0.85), (0.65, 2.2), (0.45, 3.2)):
            ball("snow", r, (0, 0, z), hexc("f8f9fa"), parent=P)
        bpy.ops.mesh.primitive_cone_add(radius1=0.1, depth=0.5, location=(0, -0.6, 3.2), rotation=(math.radians(90), 0, 0))
        o = bpy.context.active_object; o.parent = P; o.data.materials.append(mat(hexc("f77f00")))
    elif t == "present_pile":
        for k in range(5):
            box("gift", (1.0, 1.0, 0.8), ((k % 3 - 1) * 1.1, (k // 3) * 0.9, 0.4 + (k // 3) * 0.0),
                hexc(sets.SHIRTS[k % len(sets.SHIRTS)]), 0.06, P)
    elif t == "rocket":
        cyl("body", 0.7, 4, (0, 0, 2.5), hexc("f1faee"), parent=P)
        bpy.ops.mesh.primitive_cone_add(radius1=0.7, depth=1.4, location=(0, 0, 5.2))
        o = bpy.context.active_object; o.parent = P; o.data.materials.append(mat(hexc("e63946")))
        for a in (0, 120, 240):
            box("fin", (0.12, 1.0, 1.2), (math.sin(math.radians(a)) * 0.8, math.cos(math.radians(a)) * 0.8, 0.9), hexc("e63946"), 0.03, P, rot=(0, 0, -a))
    elif t in ("dog", "cat", "pet"):
        c2 = col if isinstance(p.get("color"), str) else hexc("c68642" if t == "dog" else "6c757d")
        box("body", (1.6, 0.8, 0.8), (0, 0, 0.9), c2, 0.2, P)
        box("head", (0.8, 0.8, 0.8), (0.95, 0, 1.4), c2, 0.2, P)
        for x in (-0.55, 0.55):
            for y in (-0.25, 0.25):
                box("leg", (0.25, 0.25, 0.6), (x, y, 0.3), c2, 0.05, P)
        for y in (-0.22, 0.22):
            box("ear", (0.2, 0.15, 0.35 if t == "cat" else 0.25), (0.85, y, 1.9), c2, 0.03, P)
            ball("eye", 0.07, (1.36, y * 0.8, 1.5), hexc("111111"), parent=P)
        box("tail", (0.8, 0.15, 0.15), (-1.1, 0, 1.3), c2, 0.05, P, rot=(0, -35, 0))
    elif t == "tree":
        sets.tree(pos.x, pos.y, s)
    elif t == "sign":
        txt = str(p.get("text", ""))[:24].upper() or "!"
        path = os.path.join(FACES, f"sign_{abs(hash(txt)) % 10**8}.png")
        text_img(path, txt, (1400, 400), (255, 214, 10, 255), (29, 53, 87), 200)
        cyl("post", 0.12, 3, (0, 0.1, 1.5), hexc("5c4033"), parent=P)
        plane("sign", 3.5, 1.0, (0, 0, 3.4), (90, 0, 0), img_mat(path, alpha=False), parent=P)
    elif t in ("sphere", "orb"):
        ball("orb", 0.6, (0, 0, 0.6), col, parent=P, m=mat(col, emit=float(p.get("glow", 0))))
    elif t in ("cylinder", "pillar"):
        cyl("cyl", 0.5, 1.0, (0, 0, 0.5), col, parent=P)
    else:  # box
        box("box", (1, 1, 1), (0, 0, 0.5), col, 0.08, P, m=mat(col, emit=float(p.get("glow", 0))))
    return root


# ------------------------------------------------------------------ the shot
def build(spec, cast, n, W):
    spec = spec or {}
    setname = spec.get("set", "street")
    if setname not in SETS:
        setname = "street"
    time = spec.get("time", "day")
    opts = spec.get("set_opts", {}) or {}
    res = SETS[setname]["build"](opts, time)
    if opts.get("snow") and setname not in INDOOR:
        for o in bpy.data.objects:
            if o.name.startswith(("ground", "leaves", "roof")) and o.type == "MESH":
                o.data.materials.clear()
                o.data.materials.append(mat(hexc("f1f5f9") if o.name.startswith("ground") else hexc("e9f1f7")))
    crowd = []
    if isinstance(res, tuple):
        for r in res:
            if isinstance(r, list):
                crowd = r
    rng = random.Random(hash(str(spec)) & 0xffff)

    # props
    props = {}
    for i, p in enumerate((spec.get("props") or [])[:8]):
        try:
            props[p.get("id", f"p{i}")] = (prop(p, setname, i), p)
        except Exception as e:
            print("prop skipped:", e)

    # actors
    actors = {}
    for a in (spec.get("actors") or [])[:6]:
        who = str(a.get("who", "kid"))
        if who in actors:
            continue
        pos, zone = place(setname, a)
        ch = make_char(who, cast, expr=EXPR_ALIAS.get(a.get("expr", "smile"), a.get("expr", "smile")),
                       scale=a.get("scale"))
        ch.move(0, loc=tuple(pos))
        fwd, right = basis(zone)
        ch.zone = zone
        ch.setname = setname
        face = a.get("face", "cam")
        ch.move(0, rot=_face_rot(face, fwd, right, ch, actors))
        ch.move(0, scale=_svec(ch))
        ch.pose(0, **POSES["idle"])
        ch.breathe(0, n)
        actors[who] = ch

    # crowd reactions on the square
    crowd_expr = spec.get("crowd")
    if crowd and isinstance(crowd_expr, dict):
        f = word_frame(W, n, crowd_expr, 0.3)
        e = EXPR_ALIAS.get(crowd_expr.get("expr", "shock"), crowd_expr.get("expr", "shock"))
        for i, c in enumerate(crowd):
            c.face(f + i % 3, e if e in EXPRS else "shock")
            if crowd_expr.get("act") in ("cheer", "cheer_jump"):
                base = c.root.location.copy()
                for j, ff in enumerate(range(f + i % 4, n, 8)):
                    c.move(ff, loc=(base.x, base.y, base.z + (0.8 if j % 2 == 0 else 0)))
                    c.pose(ff, arms=(0, 0), arms_side=(150, 150) if j % 2 == 0 else (120, 120))

    # speaker lip flap
    sp = spec.get("speaker")
    if isinstance(sp, list):
        sp = sp[0] if sp else None
    if isinstance(sp, str) and sp in actors:
        base = actors[sp].faces and actors[sp].expr
        for w, s, e in W:
            actors[sp].face(s, "talk")
            actors[sp].face(max(s + 2, e), base)
        if spec.get("gestures", True):
            f, f1 = (W[0][1], W[-1][2]) if W else (0, n)
            while f < f1:
                actors[sp].pose(f, arms=(rng.choice((0, 15, 30)), rng.choice((10, 35, 55))),
                                arms_side=(rng.choice((4, 10)), rng.choice((0, 12))),
                                head=(rng.uniform(-5, 5), 0, rng.uniform(-8, 8)))
                f += rng.randint(14, 22)

    # actions
    for d in (spec.get("do") or [])[:24]:
        try:
            _do(d, actors, props, setname, n, W, rng)
        except Exception as e:
            print("action skipped:", d, e)

    # camera
    cam = _camera(spec.get("camera") or {}, actors, setname, n, W, speaker=sp if isinstance(sp, str) else None)

    for fx in (spec.get("fx") or [])[:6]:
        f = word_frame(W, n, fx, 0.5)
        if fx.get("type") == "shake":
            shake(cam, f, min(n - 1, f + 12), 0.12)
        elif fx.get("type") == "flash":
            l = point(cam.location + Vector((0, 0, 1)), 0, (1, 1, 1), 2)
            l.data.energy = 0
            l.data.keyframe_insert("energy", frame=max(0, f - 1))
            l.data.energy = 20000
            l.data.keyframe_insert("energy", frame=f)
            l.data.energy = 0
            l.data.keyframe_insert("energy", frame=f + 6)
    return actors


def _svec(ch, k=1.0):
    s = ch.base_scale * k
    return (s, s, s * ch.height_k)


def _face_rot(face, fwd, right, ch, actors):
    if isinstance(face, (int, float)):
        return facing_rot(fwd) + float(face)
    face = str(face)
    if face in ("cam", "front"):
        return facing_rot(fwd)
    if face == "back":
        return facing_rot(-fwd)
    if face == "left":
        return facing_rot(-right * 0.8 + fwd * 0.3)
    if face == "right":
        return facing_rot(right * 0.8 + fwd * 0.3)
    if isinstance(face, str) and face in actors:
        d = actors[face].root.location - ch.root.location
        d.z = 0
        if d.length > 0.01:
            return facing_rot(d.normalized() * 0.75 + fwd * 0.25)
    return facing_rot(fwd)


def _do(d, actors, props, setname, n, W, rng):
    who = d.get("who")
    if isinstance(who, list):
        for w in who:
            _do(dict(d, who=w), actors, props, setname, n, W, rng)
        return
    if not isinstance(who, str):
        return
    act = str(d.get("act", ""))
    f = word_frame(W, n, d, 0.0)
    f = max(0, min(n - 2, f))
    dur = int(float(d.get("dur", 1.0)) * lib.FPS)
    if who in props and act in ("move_to", "fly_to", "grow", "shrink", "vanish", "appear", "spin"):
        root = props[who][0]
        _prop_act(root, props[who][1], act, d, f, dur, setname, n)
        return
    ch = actors.get(who)
    if not ch:
        return
    if act in ("walk_to", "run_to", "shrink", "grow", "pop", "vanish", "appear", "jump", "cheer_jump", "fall", "spin"):
        ch.dynamic = True
    a = EXPR_ALIAS.get(act, act)
    if a in EXPRS:
        ch.face(f, a)
        ch.expr = a
        return
    if act in POSES:
        ch.pose(f, **POSES[act])
        if act == "sad":
            ch.face(f, "sad")
        return
    if act in ("walk_to", "run_to"):
        tgt, _ = place(setname, {"x": d.get("x", 0), "d": d.get("d", 0.3), "zone": d.get("zone", ""), "z": d.get("z", 0)})
        start = ch.root.location.copy()
        f1 = min(n - 1, f + max(6, dur if "dur" in d else int(abs((tgt - start).length) / (0.45 if act == "run_to" else 0.22))))
        ch.move(f, loc=tuple(start))
        ch.walk(f, f1, tuple(start), tuple(tgt), step=5 if act == "run_to" else 8, swing=50 if act == "run_to" else 35)
        ch.move(f1 + 1, rot=_face_rot(d.get("then_face", "cam"), *basis(ch.zone), ch, actors))
        return
    if act == "turn":
        ch.move(max(0, f - 1), rot=math.degrees(ch.root.rotation_euler[2]))
        ch.move(f + 4, rot=_face_rot(d.get("face", "cam"), *basis(ch.zone), ch, actors))
        return
    if act in ("shrink", "grow", "pop"):
        to = max(0.02, min(8.0, float(d.get("to", 0.5 if act == "shrink" else 1.6))))
        cur = ch.root.scale[0] / max(1e-6, ch.base_scale)
        if d.get("slow"):
            ch.move(f, scale=_svec(ch, cur))
            ch.move(min(n - 1, f + max(8, dur)), scale=_svec(ch, to))
        else:
            ch.move(f, scale=_svec(ch, cur))
            ch.move(f + 6, scale=_svec(ch, to * (0.92 if to < cur else 1.06)))
            ch.move(f + 10, scale=_svec(ch, to))
        ch.root.scale = _svec(ch, to)
        return
    if act == "vanish":
        ch.move(f, scale=_svec(ch, ch.root.scale[0] / max(1e-6, ch.base_scale)))
        ch.move(f + 5, scale=_svec(ch, 0.001))
        return
    if act == "appear":
        ch.move(max(0, f - 1), scale=_svec(ch, 0.001))
        ch.move(0, scale=_svec(ch, 0.001))
        ch.move(f + 5, scale=_svec(ch, 1.0))
        return
    if act == "wave":
        for k, ff in enumerate(range(f, min(n, f + max(dur, 24)), 6)):
            ch.pose(ff, arms=(0, 0), arms_side=(4, 150 if k % 2 == 0 else 120))
        return
    if act in ("clap",):
        for k, ff in enumerate(range(f, min(n, f + max(dur, 24)), 4)):
            ch.pose(ff, arms=(70, 70), arms_side=(-8 if k % 2 == 0 else 15, -8 if k % 2 == 0 else 15))
        return
    if act in ("jump", "cheer_jump"):
        base = ch.root.location.copy()
        for k, ff in enumerate(range(f, min(n - 1, f + max(dur, 16)), 8)):
            ch.move(ff, loc=(base.x, base.y, base.z + (1.2 * ch.base_scale if k % 2 == 0 else 0)))
            if act == "cheer_jump":
                ch.pose(ff, arms=(0, 0), arms_side=(155, 155) if k % 2 == 0 else (120, 120))
        return
    if act == "dance":
        for k, ff in enumerate(range(f, min(n, f + max(dur, 32)), 6)):
            ch.pose(ff, arms=(30 if k % 2 else -10, -10 if k % 2 else 30), arms_side=(60, 60),
                    head=(0, 0, 15 if k % 2 else -15), lean=0)
        return
    if act == "shake":
        base = ch.root.location.copy()
        for k, ff in enumerate(range(f, min(n, f + max(dur, 18)), 2)):
            ch.move(ff, loc=(base.x + (0.12 if k % 2 else -0.12), base.y, base.z))
        ch.move(min(n - 1, f + max(dur, 18) + 1), loc=tuple(base))
        return
    if act == "cry":
        ch.face(f, "sad")
        ch.pose(f, **POSES["sad"])
        return
    if act == "spin":
        r0 = math.degrees(ch.root.rotation_euler[2])
        ch.move(f, rot=r0)
        ch.move(f + max(dur, 12), rot=r0 + 360)
        return
    if act == "fall":
        ch.key_rot(ch.body, f, 0, 0, 0)
        ch.key_rot(ch.body, f + 8, -85, 0, 0)
        return
    if act == "talk":
        f1 = min(n - 1, f + max(dur, 12))
        ch.talk(f, f1, base=ch.expr if ch.expr in EXPRS else "smile", gest=bool(d.get("gestures", True)))
        return


def _prop_act(root, p, act, d, f, dur, setname, n):
    s = root.scale[0]
    if act in ("move_to", "fly_to"):
        tgt, _ = place(setname, {"x": d.get("x", 0), "d": d.get("d", 0.3), "zone": d.get("zone", ""), "z": d.get("z", 0)})
        root.keyframe_insert("location", frame=f)
        root.location = tgt
        root.keyframe_insert("location", frame=min(n - 1, f + max(6, dur)))
    elif act in ("grow", "shrink"):
        to = float(d.get("to", s * (1.8 if act == "grow" else 0.4)))
        root.keyframe_insert("scale", frame=f)
        root.scale = (to, to, to)
        root.keyframe_insert("scale", frame=min(n - 1, f + max(6, dur)))
    elif act == "vanish":
        root.keyframe_insert("scale", frame=f)
        root.scale = (0.001,) * 3
        root.keyframe_insert("scale", frame=f + 5)
    elif act == "appear":
        root.scale = (0.001,) * 3
        root.keyframe_insert("scale", frame=0)
        root.keyframe_insert("scale", frame=max(0, f - 1))
        root.scale = (s, s, s)
        root.keyframe_insert("scale", frame=f + 5)
    elif act == "spin":
        root.keyframe_insert("rotation_euler", frame=f)
        root.rotation_euler[2] += math.radians(360)
        root.keyframe_insert("rotation_euler", frame=min(n - 1, f + max(12, dur)))


# ------------------------------------------------------------------ camera
FRAMES = {"close": (4.0, 4.3), "closeup": (4.0, 4.3), "medium": (6.5, 3.6), "full": (11.0, 2.7), "wide": (18, 2.5)}


def _head(ch, k=4.45):
    s = ch.base_scale
    return ch.root.location + Vector((0, 0, s * ch.height_k * k))


def _facing(ch):
    t = ch.root.rotation_euler[2]
    return Vector((math.sin(t), -math.cos(t), 0))


def _toward(ch, fwd):
    """Camera side for a single actor: mostly where they look, a bit toward the set's front."""
    v = _facing(ch) * 0.6 + fwd * 0.4
    v.z = 0
    if v.length < 0.2:
        return fwd
    v.normalize()
    return v


def _cam_pos(target, fwd, right, dist, frm):
    ang = {"left": -35, "right": 35, "front": 0, "high": 0, "low": 0, "over": 150}.get(frm, 0)
    if isinstance(frm, (int, float)):
        ang = float(frm)
    a = math.radians(ang)
    dirv = fwd * math.cos(a) + right * math.sin(a)
    p = target + dirv * dist
    if frm == "high":
        p.z += dist * 0.55
    elif frm == "low":
        p.z = max(0.8, target.z - dist * 0.25)
    else:
        p.z += dist * 0.06
    return p


INDOOR = {"kitchen", "bedroom", "classroom", "living_room", "shop", "office", "factory_in"}


def _avoid(p, setname):
    cl = SETS[setname].get("clamp") or ((-14, 14, -60, 13) if setname in INDOOR else None)
    if cl:
        p.x = max(cl[0], min(cl[1], p.x))
        p.y = max(cl[2], min(cl[3], p.y))
    if setname in INDOOR:
        p.z = min(p.z, 12.5)
    for x0, x1, y0, y1 in SETS[setname].get("avoid", []):
        if x0 <= p.x <= x1 and y0 <= p.y <= y1:
            p.z = max(p.z, 8.5)
    return p


def _camera(c, actors, setname, n, W, speaker=None):
    zone = zone_of(setname, c.get("zone", ""))
    fwd, right = basis(zone)
    frame = c.get("frame", "medium")
    on = c.get("on")
    frm = c.get("from", "front")
    if isinstance(on, list):
        on = [o for o in on if o in actors]
    if isinstance(on, str) and on in actors:
        dist, hk = FRAMES.get(frame, FRAMES["medium"])
        ch = actors[on]
        s = ch.base_scale * max(ch.height_k, 1.0)
        target = _head(ch, hk)
        dist *= max(0.15, s)
        fwd = _toward(ch, fwd)
        right = Vector((-fwd.y, fwd.x, 0)) * -1
        right = Vector((( -fwd).y, -(-fwd).x, 0))
    elif isinstance(on, list) and on:
        pts = [_head(actors[o], 3.4) for o in on]
        target = sum(pts, Vector()) / len(pts)
        span = max((a - b).length for a in pts for b in pts) if len(pts) > 1 else 3
        dist = max(9.0, span * 1.6 + 6)
        if frame == "wide":
            dist *= 1.6
    else:
        target = zone["o"] + Vector((0, 0, 3.5))
        dist = 16 if frame != "wide" else 24
    lens = 35
    move = c.get("move", "push_in")
    p1 = _cam_pos(target, fwd, right, dist, frm)
    t1 = target.copy()
    if move == "push_in":
        p0 = _cam_pos(target, fwd, right, dist * 1.3, frm)
        t0 = t1
    elif move == "pull_out":
        p0 = p1
        p1 = _cam_pos(target, fwd, right, dist * 1.5, frm)
        t0 = t1
    elif move in ("pan_left", "pan_right"):
        sgn = -1 if move == "pan_left" else 1
        p0 = p1 - right * sgn * dist * 0.35
        t0 = t1 - right * sgn * dist * 0.25
    elif move == "tilt_up":
        p0 = p1
        t0 = t1 - Vector((0, 0, min(2.2, max(1.2, dist * 0.2))))
    elif move == "orbit":
        p0 = _cam_pos(target, fwd, right, dist, -25 if frm == "front" else frm)
        p1 = _cam_pos(target, fwd, right, dist, 25)
        t0 = t1
    elif move == "zoom_in":
        p0, t0 = p1, t1
        lens = 28
    else:  # static (tiny drift)
        p0 = p1 + right * dist * 0.03
        t0 = t1
    p0, p1 = _avoid(p0, setname), _avoid(p1, setname)
    cam, tgt = camera(tuple(p0), tuple(t0), lens=lens)
    cam_move(cam, tgt, 0, tuple(p0), tuple(t0), lens)
    cam_move(cam, tgt, n - 1, tuple(p1), tuple(t1), 50 if move == "zoom_in" else lens)
    # optional cut to a second framing on a word
    cut = c.get("cut")
    if isinstance(cut, dict) and isinstance(cut.get("on"), list):
        cut = dict(cut, on=next((o for o in cut["on"] if isinstance(o, str) and o in actors), None))
    if isinstance(cut, dict) and isinstance(cut.get("on"), str) and cut.get("on") in actors:
        fc = word_frame(W, n, cut, 0.6)
        sub = dict(cut)
        sub.pop("cut", None)
        tmp_cam_state = (_cam_target_for(sub, actors, setname))
        if tmp_cam_state:
            pc, tc, lc = tmp_cam_state
            cam_move(cam, tgt, max(0, fc - 1), tuple(cam.location), tuple(tgt.location))
            cam_move(cam, tgt, fc, tuple(pc), tuple(tc), lc)
            cam_move(cam, tgt, n - 1, tuple(pc + (pc - tc).normalized() * -0.6), tuple(tc), lc)
    elif c.get("cuts", True) and n >= 46:
        _auto_cuts(cam, tgt, actors, setname, n, W, speaker, (p0, t0, p1, t1, lens), fwd, right, dist, frm)
    return cam


def _auto_cuts(cam, tgt, actors, setname, n, W, speaker, base, fwd, right, dist, frm):
    """Fast editing: split a long shot into 2-3 framings, cutting on word starts.
    Variants: the planned framing, a close-up of the speaker, a reaction shot of another actor, another angle."""
    p0, t0, p1, t1, lens = base
    still = [k for k, ch in actors.items() if not getattr(ch, "dynamic", False)]
    pieces = max(2, min(4, round(n / 44)))
    starts = [w[1] for w in W if 12 < w[1] < n - 18]
    cuts = []
    for k in range(1, pieces):
        ideal = n * k / pieces
        if starts:
            f = min(starts, key=lambda x: abs(x - ideal))
            if all(abs(f - c) >= 20 for c in cuts) and f >= 20 and n - f >= 20:
                cuts.append(f)
    if not cuts:
        return
    options = []
    sp = speaker if speaker in still else (still[0] if still else None)
    if sp:
        options.append(("close", sp))
    others = [k for k in still if k != sp]
    if others:
        options.append(("medium", others[0]))
    options.append(("alt", None))
    bounds = [0] + sorted(cuts) + [n]

    def lerp(a, b, x):
        return a + (b - a) * x

    for i in range(len(bounds) - 1):
        s, e = bounds[i], bounds[i + 1] - 1
        if i == 0:   # planned framing, its move squeezed into the first piece
            q0, r0, q1, r1, L = p0, t0, lerp(p0, p1, 0.6), lerp(t0, t1, 0.6), lens
        else:
            kind, who = options[(i - 1) % len(options)]
            got = None
            if who:
                got = _cam_target_for({"on": who, "frame": kind, "from": "front"}, actors, setname)
            if got:
                pc, tc, L = got
                q0, r0 = pc, tc
                q1, r1 = pc + (tc - pc).normalized() * min(0.8, (tc - pc).length * 0.12), tc
            else:   # same subject from 30 degrees to the side, a bit closer
                side = 30 if i % 2 else -30
                q0 = _avoid(_cam_pos(t1, fwd, right, dist * 0.85, side), setname)
                q1 = _avoid(_cam_pos(t1, fwd, right, dist * 0.78, side * 0.8), setname)
                r0 = r1 = t1
                L = lens
        cam_move(cam, tgt, s, tuple(q0), tuple(r0), L)
        cam_move(cam, tgt, max(s + 1, e), tuple(q1), tuple(r1), L)


def _cam_target_for(c, actors, setname):
    zone = zone_of(setname, c.get("zone", ""))
    fwd, right = basis(zone)
    on = c.get("on")
    frame = c.get("frame", "close")
    if isinstance(on, str) and on in actors:
        dist, hk = FRAMES.get(frame, FRAMES["medium"])
        ch = actors[on]
        dist *= max(0.15, ch.base_scale * max(ch.height_k, 1.0))
        t = _head(ch, hk)
        fwd = _toward(ch, fwd)
        right = Vector(((-fwd).y, -(-fwd).x, 0))
        return _avoid(_cam_pos(t, fwd, right, dist, c.get("from", "front")), setname), t, 35
    return None
