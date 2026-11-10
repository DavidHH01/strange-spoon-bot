"""Milo, the channel's protagonist: a cut-out rig built from the character sheets in assets/milo/.

draw_milo(c, x, y, s, p, t, lit, facing) takes the same pose dict as pilot.draw_person, so every
ACTION in longform works on him. Extra pose keys (all optional): hf / hb = hand shape of the
front / back hand (open, point, fist, thumb, wave, grip, peace), worry = 0..1 raises the inner
ends of the brows (sad, scared), mouth also accepts scream / grin / nervous.
Sprites are stored at half the sheet resolution; geometry below is in sheet pixels with the origin
between the feet, and K scales a sheet pixel to the engine's person units (person ~ 310 tall)."""
import json, math, os
try:
    import cairocffi as cairo
except ImportError:  # pragma: no cover
    import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets", "milo")
K = 330 / 1850.0          # Milo stands a bit taller than the extras
_META = None
_IMG = {}

HOODIE = (245 / 255, 115 / 255, 40 / 255)
HOODIE_DARK = (206 / 255, 82 / 255, 22 / 255)
HOODIE_LIGHT = (252 / 255, 140 / 255, 66 / 255)
PANTS = (39 / 255, 46 / 255, 75 / 255)
PANTS_DARK = (27 / 255, 32 / 255, 55 / 255)
SKIN_RIM = (226 / 255, 150 / 255, 108 / 255)
PUPIL = (77 / 255, 40 / 255, 34 / 255)
BROW = (80 / 255, 42 / 255, 34 / 255)

HIP = (68, -558)
THIGH, SHIN = 228, 222
SHOULDER = (140, -1040)
UPPER, FORE = 225, 215
NECK = (0, -1185)
EYES = ((-112, -283), (112, -283))   # relative to the neck pivot
BROWS_Y = -392
MOUTH = (0, -152)
HAND_SCALE = 0.56
MOUTH_SCALE = 0.34


def _meta():
    global _META
    if _META is None:
        _META = json.load(open(os.path.join(ASSETS, "meta.json")))
    return _META


def _img(name):
    if name not in _IMG:
        _IMG[name] = cairo.ImageSurface.create_from_png(os.path.join(ASSETS, name + ".png"))
    return _IMG[name]


def _sprite(c, name, scale=1.0, mirror=False, rot=0.0, lean=0.0):
    """Paint sprite `name` with its anchor at the current origin."""
    m = _meta()[name]
    c.save()
    c.rotate(rot)
    if mirror:
        c.scale(-1, 1)
    c.rotate(math.radians(lean))
    c.scale(2 * scale, 2 * scale)          # sprites are half resolution
    c.set_source_surface(_img(name), -m["ax"] / 2, -m["ay"] / 2)
    c.get_source().set_filter(cairo.FILTER_GOOD)
    c.paint()
    c.restore()


def _joint(x, y, a, l):
    r = math.radians(a)
    return x + math.sin(r) * l, y + math.cos(r) * l


def _leg(c, hx, hy, a, knee):
    kx, ky = _joint(hx, hy, a, THIGH)
    ax, ay = _joint(kx, ky, a + knee, SHIN)
    for col, w in ((PANTS_DARK, 100), (PANTS, 88)):
        c.set_source_rgb(*col); c.set_line_width(w)
        c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
        c.move_to(hx, hy); c.line_to(kx, ky); c.line_to(ax, ay); c.stroke()
    return ax, ay


def _arm(c, sx, sy, a1, a2, hand, side):
    """side=+1 for the arm on the +x side. a1 from straight down, a2 elbow bend (same convention as pilot.limb)."""
    ex, ey = _joint(sx, sy, a1, UPPER)
    wx, wy = _joint(ex, ey, a1 + a2, FORE)
    fa = math.radians(a1 + a2)
    hm = _meta().get("hand_" + hand) or _meta()["hand_open"]
    # hand first: the cuff covers the wrist stub
    c.save(); c.translate(wx, wy)
    _sprite(c, "hand_" + hand if ("hand_" + hand) in _meta() else "hand_open", HAND_SCALE,
            mirror=side > 0, rot=math.pi - fa, lean=hm.get("lean", 0) * (1 if side > 0 else -1))
    c.restore()
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    for col, w, off in ((HOODIE_DARK, 116, 0), (HOODIE, 100, -4)):
        c.set_source_rgb(*col); c.set_line_width(w)
        c.move_to(sx + off, sy + off); c.line_to(ex + off, ey + off); c.line_to(wx, wy); c.stroke()
    # cuff
    dx, dy = math.sin(fa), math.cos(fa)
    c.set_source_rgb(*HOODIE_DARK); c.set_line_width(104); c.set_line_cap(cairo.LINE_CAP_BUTT)
    c.move_to(wx - dx * 34, wy - dy * 34); c.line_to(wx + dx * 6, wy + dy * 6); c.stroke()
    return wx, wy


def _mouth_name(p, t, seed):
    talk = p.get("talk", 0)
    if talk > 0.01:
        o = abs(math.sin(t * 13 + seed)) * talk
        return ("smile", 1.0) if o < 0.25 else ("open", 0.45 + 0.55 * o)
    m = p.get("mouth", "smile")
    return ({"open": "open", "o": "o", "frown": "frown", "flat": "flat", "scream": "scream",
             "grin": "grin", "nervous": "nervous", "talk": "talk"}.get(m, "smile"), 1.0)


def _face(c, p, t, seed, facing_shift):
    lx, ly = p.get("look", (0.6, 0.0))
    fx, fy = facing_shift + lx * 16, ly * 12
    eyes = p.get("eyes", 1.0)
    blink = 0.1 if ((t + seed * 0.7) % 3.7) < 0.12 else 1.0
    er = 60 * eyes
    pr = 30 / max(0.8, eyes) ** 0.6
    for ex, ey in EYES:
        c.save(); c.translate(ex + fx, ey + fy); c.scale(1, blink)
        c.set_source_rgb(*SKIN_RIM); c.arc(0, 0, er + 7, 0, 2 * math.pi); c.fill()
        c.set_source_rgb(1, 1, 1); c.arc(0, 0, er, 0, 2 * math.pi); c.fill()
        px, py = lx * (er - pr) * 0.75, ly * (er - pr) * 0.75
        c.set_source_rgb(*PUPIL); c.arc(px, py, pr, 0, 2 * math.pi); c.fill()
        c.set_source_rgba(1, 1, 1, 0.95); c.arc(px - pr * 0.35, py - pr * 0.4, pr * 0.28, 0, 2 * math.pi); c.fill()
        c.restore()
    b = p.get("brows", 0.0)
    worry = p.get("worry", 0.0)
    c.set_source_rgb(*BROW); c.set_line_width(15); c.set_line_cap(cairo.LINE_CAP_ROUND)
    for (ex, _), inner in zip(EYES, (1, -1)):
        y = BROWS_Y + fy - 26 * b - (er - 60) * 0.8
        tilt_in = (24 * -min(b, 0)) - 26 * worry       # frown pulls the inner end down, worry lifts it
        x_in, x_out = ex + fx + inner * 40, ex + fx - inner * 42
        c.move_to(x_out, y + 4 - 6 * worry)
        c.curve_to(x_out + inner * 26, y - 10, x_in - inner * 26, y - 8 + tilt_in * 0.6, x_in, y + tilt_in)
        c.stroke()
    name, open_k = _mouth_name(p, t, seed)
    c.save(); c.translate(MOUTH[0] + fx * 0.8, MOUTH[1] + fy * 0.6)
    c.scale(1, open_k)
    _sprite(c, "mouth_" + name, MOUTH_SCALE)
    c.restore()


def draw_milo(c, x, y, s, p, t, lit=1.0, facing=1, seed=0, shadow=True):
    dim = 1 - lit
    c.save(); c.translate(x, y); c.scale(s, s)
    if shadow:
        c.save(); c.scale(1, 0.2); c.set_source_rgba(0, 0, 0, 0.28 * lit + 0.1)
        c.arc(0, 0, 58, 0, 2 * math.pi); c.fill(); c.restore()
    c.scale(facing * K, K)
    c.push_group()
    walk = p.get("walk", 0)
    ph = walk
    stride = math.sin(ph) if walk else 0
    bob = abs(math.sin(ph)) * 30 if walk else 0
    breathe = 9 * math.sin(t * 2.0 + seed)
    sq = p.get("squash", 0)
    c.save(); c.scale(1 + 0.08 * sq, 1 - 0.08 * sq)
    hip_y = HIP[1] + bob
    # legs + shoes
    for side, a in ((-1, -26 * stride), (1, 26 * stride)):
        knee = -4 if a >= 0 else -(8 + 1.1 * abs(a))
        ax, ay = _leg(c, side * HIP[0], hip_y, a, knee)
        c.save(); c.translate(ax + 4 * side, ay)
        _sprite(c, "shoe_l" if side < 0 else "shoe_r", 1.0, rot=math.radians(0.25 * a))
        c.restore()
    # torso
    c.save(); c.translate(0, hip_y); c.scale(1, 1 + breathe / 900)
    _sprite(c, "torso")
    c.restore()
    sh_y = SHOULDER[1] + bob + breathe * 0.6
    swing = -22 * stride if walk else 0
    ba, fa = p.get("ba", (-12.0, -6.0)), p.get("fa", (14.0, 6.0))
    _arm(c, -SHOULDER[0], sh_y, ba[0] - swing - 6, ba[1], p.get("hb", "open"), -1)
    # head
    c.save(); c.translate(NECK[0], NECK[1] + bob + breathe * 0.7)
    c.rotate(math.radians(p.get("head", 0)))
    _sprite(c, "head")
    _face(c, p, t, seed, facing_shift=18)
    c.restore()
    _arm(c, SHOULDER[0], sh_y, fa[0] + swing + 6, fa[1], p.get("hf", "open"), 1)
    c.restore()  # squash
    if dim > 0.01:  # shade the whole figure for night / shadow scenes
        c.set_operator(cairo.OPERATOR_ATOP)
        c.set_source_rgba(0.12, 0.12, 0.25, 0.55 * dim); c.paint()
        c.set_operator(cairo.OPERATOR_OVER)
    c.pop_group_to_source(); c.paint()
    c.restore()
