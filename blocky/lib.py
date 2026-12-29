"""Blocky 3D toolkit for Blender (bpy): characters, sets, lights, cameras and simple animation.

Units: 1 = one stud-ish block. A standard character is ~5 tall (legs 2, torso 2, head 1.1).
Everything is keyframed in frames (FPS below)."""
import math
import os
import random

import bpy
from mathutils import Vector

FPS = 24
HERE = os.path.dirname(os.path.abspath(__file__))
FACES = os.path.join(HERE, "_faces")
# Visual style: "classic" (original), "toon" (flat matte colours + ink outlines),
# "clay" (rounded plasticine look, soft light, fingerprint bumps, shallow focus).
STYLE = os.environ.get("STYLE", "classic")


def set_style(name):
    global STYLE
    STYLE = name or "classic"


# ---------------------------------------------------------------- scene setup
def reset(engine="BLENDER_EEVEE", res=(1080, 1920), scale=50, samples=16):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = engine
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = scale
    sc.render.fps = FPS
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 92
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    if engine == "BLENDER_EEVEE":
        ee = sc.eevee
        ee.taa_render_samples = samples
        for attr, val in (("use_shadows", True), ("use_raytracing", False), ("use_gtao", True),
                          ("shadow_ray_count", 1), ("shadow_step_count", 4)):
            if hasattr(ee, attr):
                try:
                    setattr(ee, attr, val)
                except Exception:
                    pass
    else:
        sc.cycles.samples = samples
        sc.cycles.use_denoising = True
        sc.cycles.max_bounces = 3
        sc.cycles.diffuse_bounces = 2
        sc.cycles.glossy_bounces = 1
        sc.cycles.transparent_max_bounces = 2
        sc.cycles.use_adaptive_sampling = True
        sc.cycles.adaptive_threshold = 0.05
        sc.render.use_persistent_data = False   # True made random parts render pure black
    if STYLE == "toon":
        sc.render.use_freestyle = True
        sc.render.line_thickness_mode = "ABSOLUTE"
        sc.render.line_thickness = 4.0 * scale / 67
        vl = sc.view_layers[0]
        vl.use_freestyle = True
        fs = vl.freestyle_settings
        ls = fs.linesets[0] if len(fs.linesets) else fs.linesets.new("L")
        ls.select_by_visibility = True
        ls.select_silhouette = True
        ls.select_border = True
        ls.select_crease = True
        ls.select_contour = True
        fs.crease_angle = __import__("math").radians(120)
        if ls.linestyle is None:
            ls.linestyle = bpy.data.linestyles.new("Ink")
        ls.linestyle.color = (0.04, 0.03, 0.06)
        ls.linestyle.thickness = 4.0
        noink = bpy.data.collections.new("NoInk")
        sc.collection.children.link(noink)
        ls.select_by_collection = True
        ls.collection = noink
        ls.collection_negation = "EXCLUSIVE"
        sc.view_settings.look = "None"
    if STYLE == "clay":
        sc.view_settings.view_transform = "AgX" if "AgX" in [x.identifier for x in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Standard"
    world = bpy.data.worlds.new("W")
    sc.world = world
    world.use_nodes = True
    return sc


def sky(top=(0.35, 0.62, 1.0), horizon=(0.75, 0.88, 1.0), strength=1.0):
    """Gradient sky that also lights the scene softly."""
    w = bpy.context.scene.world
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs[1].default_value = strength
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = horizon + (1,)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = top + (1,)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])


def sun(rot=(50, 0, 35), energy=3.5, color=(1, 0.97, 0.9), angle=8):
    d = bpy.data.lights.new("Sun", "SUN")
    d.energy = energy
    d.color = color
    d.angle = math.radians(25 if STYLE == "clay" else (2 if STYLE == "toon" else angle))
    o = bpy.data.objects.new("Sun", d)
    o.rotation_euler = [math.radians(a) for a in rot]
    bpy.context.collection.objects.link(o)
    return o


def point(loc, energy=300, color=(1, 0.8, 0.5), radius=0.5):
    d = bpy.data.lights.new("P", "POINT")
    d.energy = energy
    d.color = color
    d.shadow_soft_size = radius
    o = bpy.data.objects.new("P", d)
    o.location = loc
    bpy.context.collection.objects.link(o)
    return o


# ---------------------------------------------------------------- materials
_MATS = {}


def mat(color, rough=0.55, emit=0.0, metal=0.0, name=None):
    key = (tuple(round(c, 3) for c in color), rough, emit, metal)
    if key in _MATS and _MATS[key].name in bpy.data.materials:
        return _MATS[key]
    m = bpy.data.materials.new(name or "M")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = tuple(color[:3]) + (1,)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if STYLE == "toon" and not metal:   # cel shading: 2-tone toon diffuse + flat fill
        nt = m.node_tree
        outn = nt.nodes["Material Output"]
        t = nt.nodes.new("ShaderNodeBsdfToon")
        t.inputs["Color"].default_value = tuple(color[:3]) + (1,)
        t.inputs["Size"].default_value = 0.75
        t.inputs["Smooth"].default_value = 0.03
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = tuple(color[:3]) + (1,)
        em.inputs["Strength"].default_value = 0.28 + emit
        add = nt.nodes.new("ShaderNodeAddShader")
        nt.links.new(t.outputs[0], add.inputs[0])
        nt.links.new(em.outputs[0], add.inputs[1])
        nt.links.new(add.outputs[0], outn.inputs["Surface"])
    if STYLE == "clay" and not metal:
        b.inputs["Roughness"].default_value = 0.78
        nt = m.node_tree
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 3.5
        nz.inputs["Detail"].default_value = 4.0
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.6
        bump.inputs["Distance"].default_value = 0.05
        nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
        if "Subsurface Weight" in b.inputs:
            b.inputs["Subsurface Weight"].default_value = 0.08
            b.inputs["Subsurface Radius"].default_value = (0.3, 0.15, 0.1)
    if emit:
        b.inputs["Emission Color"].default_value = tuple(color[:3]) + (1,)
        b.inputs["Emission Strength"].default_value = emit
    _MATS[key] = m
    return m


def img_mat(path, emit=0.0, alpha=True):
    m = bpy.data.materials.new(os.path.basename(path))
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path, check_existing=True)
    tex.interpolation = "Linear"
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.6
    if alpha:
        nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
        try:
            m.surface_render_method = "DITHERED"
        except Exception:
            pass
    if emit:
        nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emit
    return m


def hexc(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x ** 2.2 for x in c)  # sRGB -> linear


# ---------------------------------------------------------------- primitives
def box(name, size, loc=(0, 0, 0), color=(0.8, 0.8, 0.8), bevel=0.08, parent=None, m=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.location = loc
    o.rotation_euler = [math.radians(a) for a in rot]
    if bevel and STYLE == "clay":
        bevel = min(bevel * 3.0, min(size) * 0.3)
    if bevel:
        bv = o.modifiers.new("bev", "BEVEL")
        bv.width = bevel
        bv.segments = 3
        bv.limit_method = "NONE"
        if STYLE == "clay":   # pillowy plasticine shapes
            sd = o.modifiers.new("sub", "SUBSURF")
            sd.levels = sd.render_levels = 2
            bpy.ops.object.shade_smooth()
    o.data.materials.append(m or mat(color))
    if parent:
        o.parent = parent
    return o


def cyl(name, r, h, loc, color, verts=24, parent=None, rot=(0, 0, 0), m=None):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, vertices=verts, location=loc,
                                        rotation=[math.radians(a) for a in rot])
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.shade_smooth()
    o.data.materials.append(m or mat(color))
    if parent:
        o.parent = parent
    return o


def ball(name, r, loc, color, parent=None, m=None, sub=3):
    bpy.ops.mesh.primitive_ico_sphere_add(radius=r, subdivisions=sub, location=loc)
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.shade_smooth()
    o.data.materials.append(m or mat(color))
    if parent:
        o.parent = parent
    return o


def plane(name, w, h, loc, rot=(90, 0, 0), m=None, color=None, parent=None):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0))
    o = bpy.context.active_object
    o.name = name
    o.scale = (w, h, 1)
    bpy.ops.object.transform_apply(scale=True)
    o.location = loc
    o.rotation_euler = [math.radians(a) for a in rot]
    o.data.materials.append(m or mat(color or (1, 1, 1)))
    if parent:
        o.parent = parent
    if STYLE == "toon" and "NoInk" in bpy.data.collections:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        bpy.data.collections["NoInk"].objects.link(o)
    return o


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    o.location = loc
    bpy.context.collection.objects.link(o)
    if parent:
        o.parent = parent
    return o


def text_img(path, text, size=(1024, 256), bg=(255, 255, 255, 0), fg=(30, 30, 30), font_size=150, stroke=0,
             stroke_fill=(0, 0, 0)):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", size, bg)
    d = ImageDraw.Draw(im)
    f = font(font_size)
    lines = text.split("\n")
    hs = [d.textbbox((0, 0), ln, font=f, stroke_width=stroke) for ln in lines]
    th = sum(b[3] - b[1] for b in hs) + 10 * (len(lines) - 1)
    y = (size[1] - th) / 2
    for ln, b in zip(lines, hs):
        w = b[2] - b[0]
        d.text(((size[0] - w) / 2 - b[0], y - b[1]), ln, font=f, fill=fg, stroke_width=stroke, stroke_fill=stroke_fill)
        y += b[3] - b[1] + 10
    im.save(path)
    return path


def font(sz):
    from PIL import ImageFont
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              os.path.join(HERE, "..", "assets", "fonts", "Poppins-ExtraBold.ttf"),
              os.path.join(HERE, "..", "assets", "Poppins-ExtraBold.ttf")):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    import glob
    fs = glob.glob(os.path.join(HERE, "..", "**", "*.ttf"), recursive=True) + glob.glob("/usr/share/fonts/**/*.ttf", recursive=True)
    return ImageFont.truetype(fs[0], sz)


# ---------------------------------------------------------------- characters
SKIN = hexc("f6c99b")


class Char:
    """Blocky character. Origin at the feet. Parts pivot like an R6 rig."""

    def __init__(self, name, shirt="f57328", pants="2c3550", skin=None, hair="5a3520", hair_style="spiky",
                 hat=None, logo=None, loc=(0, 0, 0), rot=0, scale=1.0, height=1.0, shoes="eeeeee", tie=None,
                 expr="smile", glasses=False, bow=False):
        self.name = name
        skin = hexc(skin) if isinstance(skin, str) else (skin or SKIN)
        sh, pa = hexc(shirt), hexc(pants)
        self.root = empty(name, loc)
        self.root.rotation_euler[2] = math.radians(rot)
        self.root.scale = (scale, scale, scale * height)
        self.body = empty(name + "_body", (0, 0, 0), self.root)
        # legs (pivot at hip)
        self.leg_l = empty(name + "_hipL", (-0.5, 0, 2.0), self.body)
        self.leg_r = empty(name + "_hipR", (0.5, 0, 2.0), self.body)
        for piv in (self.leg_l, self.leg_r):
            box(name + "_leg", (0.96, 0.96, 2.0), (0, 0, -1.0), pa, 0.08, piv)
            box(name + "_shoe", (1.0, 1.06, 0.32), (0, -0.02, -1.86), hexc(shoes), 0.08, piv)
        # torso
        self.torso = box(name + "_torso", (2.0, 1.0, 2.0), (0, 0, 3.0), sh, 0.1, self.body)
        if logo:
            plane(name + "_logo", 1.0, 1.0, (0, -0.505, 3.15), (90, 0, 0), img_mat(logo, alpha=False), parent=self.body)
        if tie:
            box(name + "_tie", (0.32, 0.06, 1.3), (0, -0.52, 3.2), hexc(tie), 0.03, self.body)
        # arms (pivot at shoulder)
        self.arm_l = empty(name + "_shL", (-1.5, 0, 3.8), self.body)
        self.arm_r = empty(name + "_shR", (1.5, 0, 3.8), self.body)
        for piv in (self.arm_l, self.arm_r):
            box(name + "_arm", (0.96, 0.96, 1.4), (0, 0, -0.55), sh, 0.08, piv)
            box(name + "_hand", (0.9, 0.9, 0.62), (0, 0, -1.55), skin, 0.12, piv)
        # head
        self.neck = empty(name + "_neck", (0, 0, 4.0), self.body)
        self.head = box(name + "_head", (1.25, 1.15, 1.15), (0, 0, 0.62), skin, 0.18, self.neck)
        self.faces = {}
        os.makedirs(FACES, exist_ok=True)
        skin8 = tuple(int(255 * (c ** (1 / 2.2))) for c in skin)
        from faces import face as draw_face
        for e in ("neutral", "smile", "happy", "happy_closed", "laugh", "grin", "smug", "shock", "amazed",
                  "scared", "sad", "angry", "worried", "talk"):
            p = os.path.join(FACES, f"{e}_{'%02x%02x%02x' % skin8}.png")
            if not os.path.exists(p):
                draw_face(e, skin8, p)
            f = plane(name + "_face_" + e, 1.08, 1.0, (0, -0.585, 0.62), (90, 0, 0), img_mat(p, alpha=False), parent=self.neck)
            f.hide_render = (e != expr)
            f.hide_viewport = f.hide_render
            self.faces[e] = f
        self.expr = expr
        hc = hexc(hair) if hair else None
        if hair_style == "spiky" and hc:
            box(name + "_hair", (1.32, 1.22, 0.32), (0, 0.02, 1.27), hc, 0.1, self.neck)
            for i, (x, z, r) in enumerate(((-0.4, 1.5, 15), (0, 1.56, -5), (0.4, 1.5, -20), (0.15, 1.45, 30))):
                box(name + "_spike", (0.38, 0.9, 0.42), (x, 0.05, z), hc, 0.1, self.neck, rot=(0, r, 0))
            box(name + "_hairback", (1.32, 0.3, 0.8), (0, 0.5, 0.95), hc, 0.08, self.neck)
        elif hair_style == "long" and hc:
            box(name + "_hair", (1.36, 1.26, 0.34), (0, 0.04, 1.27), hc, 0.12, self.neck)
            box(name + "_hairback", (1.4, 0.4, 1.5), (0, 0.48, 0.55), hc, 0.12, self.neck)
            for x in (-0.66, 0.66):
                box(name + "_hairside", (0.18, 1.1, 1.2), (x, 0.0, 0.7), hc, 0.06, self.neck)
        elif hair_style == "short" and hc:
            box(name + "_hair", (1.32, 1.22, 0.28), (0, 0.03, 1.25), hc, 0.1, self.neck)
            box(name + "_hairback", (1.32, 0.3, 0.7), (0, 0.5, 0.95), hc, 0.08, self.neck)
        elif hair_style == "bald" and hc:
            box(name + "_hairback", (1.32, 0.3, 0.45), (0, 0.5, 0.75), hc, 0.08, self.neck)
        if bow:
            box(name + "_bow", (0.8, 0.3, 0.4), (0, 0.1, 1.5), hexc(bow), 0.12, self.neck)
        if glasses:
            for x in (-0.31, 0.31):
                box(name + "_gl", (0.42, 0.06, 0.34), (x, -0.62, 0.68), (0.05, 0.05, 0.05), 0.04, self.neck)
        if hat == "top":
            cyl(name + "_hatbrim", 0.95, 0.1, (0, 0, 1.25), (0.03, 0.03, 0.04), parent=self.neck)
            cyl(name + "_hat", 0.62, 1.1, (0, 0, 1.8), (0.03, 0.03, 0.04), parent=self.neck)
            cyl(name + "_hatband", 0.63, 0.18, (0, 0, 1.4), hexc("c0392b"), parent=self.neck)
        elif hat == "cap":
            box(name + "_cap", (1.36, 1.26, 0.45), (0, 0.02, 1.3), hexc(hat_color(name)), 0.14, self.neck)
            box(name + "_visor", (1.2, 0.7, 0.1), (0, -0.85, 1.12), hexc(hat_color(name)), 0.05, self.neck)
        elif hat == "chef":
            cyl(name + "_chef", 0.66, 0.9, (0, 0, 1.65), (0.97, 0.97, 0.97), parent=self.neck)
        for o in [self.root] + list(self.root.children_recursive):
            o.pass_index = 1
        self._exprs = []

    # ---- animation helpers (frames)
    def face(self, f, expr):
        """Switch expression at frame f."""
        for e, o in self.faces.items():
            for attr in ("hide_render", "hide_viewport"):
                setattr(o, attr, e != expr)
                o.keyframe_insert(attr, frame=f)
        for fc in _fcurves(self.faces):
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"

    def key_rot(self, part, f, x=0, y=0, z=0):
        part.rotation_euler = (math.radians(x), math.radians(y), math.radians(z))
        part.keyframe_insert("rotation_euler", frame=f)

    def pose(self, f, arms=(0, 0), arms_side=(0, 0), legs=(0, 0), head=(0, 0, 0), lean=0):
        """arms: forward angle (deg, + raises forward), arms_side: outward angle (deg, + away from body)."""
        # the character faces -y: a negative x rotation swings the arm forward,
        # +y on the left arm / -y on the right arm swings it outward
        self.key_rot(self.arm_l, f, -arms[0], arms_side[0], 0)
        self.key_rot(self.arm_r, f, -arms[1], -arms_side[1], 0)
        self.key_rot(self.leg_l, f, legs[0], 0, 0)
        self.key_rot(self.leg_r, f, legs[1], 0, 0)
        self.key_rot(self.neck, f, *head)
        self.key_rot(self.body, f, lean, 0, 0)

    def move(self, f, loc=None, rot=None, scale=None):
        if loc is not None:
            self.root.location = loc
            self.root.keyframe_insert("location", frame=f)
        if rot is not None:
            self.root.rotation_euler[2] = math.radians(rot)
            self.root.keyframe_insert("rotation_euler", frame=f)
        if scale is not None:
            s = scale if isinstance(scale, (tuple, list)) else (scale, scale, scale)
            self.root.scale = s
            self.root.keyframe_insert("scale", frame=f)

    def walk(self, f0, f1, a, b, step=8, swing=35):
        """Walk from a to b between frames f0 and f1 (arms and legs swing)."""
        self.move(f0, loc=a)
        self.move(f1, loc=b)
        dx, dy = b[0] - a[0], b[1] - a[1]
        self.move(f0, rot=math.degrees(math.atan2(dx, -dy)) if (dx or dy) else None)
        f, s = f0, 1
        while f <= f1:
            self.pose(f, arms=(swing * s, -swing * s), legs=(-swing * s, swing * s))
            f += step
            s = -s
        self.pose(f1 + 4)

    def talk(self, f0, f1, expr="talk", base="smile", gest=True):
        """Mouth flaps + head bob + hand gestures between f0 and f1."""
        f, on = f0, True
        while f < f1:
            self.face(f, expr if on else base)
            f += random.choice((3, 4, 5))
            on = not on
        self.face(f1, base)
        if gest:
            f = f0
            while f < f1:
                a = random.choice((0, 20, 35, 50))
                self.pose(f, arms=(random.choice((0, 10)), a), arms_side=(5, random.choice((0, 15))),
                          head=(random.uniform(-6, 6), 0, random.uniform(-8, 8)))
                f += random.randint(14, 22)

    def idle(self, f0, f1, amp=1.0):
        f = f0
        while f < f1:
            self.key_rot(self.neck, f, random.uniform(-3, 3) * amp, 0, random.uniform(-6, 6) * amp)
            f += 24

    def breathe(self, f0, f1):
        f = f0
        up = True
        while f < f1:
            self.torso.scale = (1, 1, 1.02 if up else 1.0)
            self.torso.keyframe_insert("scale", frame=f)
            f += 20
            up = not up


def hat_color(name):
    return "2e86de"


def _fcurves(faces):
    out = []
    for o in faces.values():
        ad = o.animation_data
        if ad and ad.action:
            out += list(_action_fcurves(ad.action))
    return out


def _action_fcurves(action):
    if hasattr(action, "fcurves") and action.fcurves is not None:
        try:
            return list(action.fcurves)
        except Exception:
            pass
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for cb in strip.channelbags:
                out += list(cb.fcurves)
    return out


def ease_all(kind="BEZIER"):
    for o in bpy.data.objects:
        ad = o.animation_data
        if ad and ad.action:
            for fc in _action_fcurves(ad.action):
                for k in fc.keyframe_points:
                    if k.interpolation != "CONSTANT":
                        k.interpolation = kind


# ---------------------------------------------------------------- camera
def camera(loc, target, lens=32, name="Cam"):
    c = bpy.data.cameras.new(name)
    c.lens = lens
    c.clip_end = 2000
    o = bpy.data.objects.new(name, c)
    bpy.context.collection.objects.link(o)
    o.location = loc
    tgt = empty(name + "_tgt", target)
    tc = o.constraints.new("TRACK_TO")
    tc.target = tgt
    tc.track_axis = "TRACK_NEGATIVE_Z"
    tc.up_axis = "UP_Y"
    bpy.context.scene.camera = o
    o["tgt"] = tgt.name
    if STYLE == "clay":
        c.dof.use_dof = True
        c.dof.focus_object = tgt
        c.dof.aperture_fstop = 1.2
    return o, tgt


def cam_move(cam, tgt, f, loc=None, target=None, lens=None):
    if loc is not None:
        cam.location = loc
        cam.keyframe_insert("location", frame=f)
    if target is not None:
        tgt.location = target
        tgt.keyframe_insert("location", frame=f)
    if lens is not None:
        cam.data.lens = lens
        cam.data.keyframe_insert("lens", frame=f)


def shake(cam, f0, f1, amp=0.15):
    base = cam.location.copy()
    for f in range(f0, f1, 2):
        cam.location = base + Vector((random.uniform(-amp, amp), random.uniform(-amp, amp), random.uniform(-amp, amp)))
        cam.keyframe_insert("location", frame=f)
    cam.location = base
    cam.keyframe_insert("location", frame=f1)
