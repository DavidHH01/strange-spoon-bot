"""Drawn props for the cartoon engine: an AI illustration of a short description, in the channel's flat
cartoon style, with its white background removed, cached on disk.
Backend: Cloudflare Workers AI, FLUX.1 [schnell], inside the free daily allowance (secrets CF_ACCOUNT_ID and
CF_API_TOKEN). Without them, or on failure, returns None so callers fall back to the emoji."""
import hashlib
import io
import os
import time
import urllib.parse
import urllib.error
import urllib.request

import numpy as np

try:
    import cairocffi as cairo
except ImportError:  # pragma: no cover
    import cairo

STYLE = ("cute 2D flat vector cartoon illustration, soft cel shading, bold clean shapes, vibrant saturated colors, "
         "kids animated explainer style like Kurzgesagt meets Pixar, single subject fully visible and centered, "
         "isolated on a plain pure white background, no text, no frame, no ground, no shadow")
CACHE = os.environ.get("ILL_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "ss_ill")
_mem = {}
QUOTA = {"hit": False}
STATS = {"new": 0}  # drawings generated in this run  # set when Cloudflare's free daily allowance is used up (resets 00:00 UTC)


def _key(desc):
    return hashlib.sha1(desc.strip().lower().encode()).hexdigest()[:16]


BG_STYLE = ("empty environment only, 2D flat vector cartoon background painting for a kids animated explainer, "
            "detailed, soft lighting, vibrant colors, clean shapes, wide open empty floor area in the lower middle")


# prompts the NSFW filter rejects for no good reason -> safe wording (the cache key stays the original)
SAFE = {"a striped woolly sock lying in a soft heap": "a colorful striped knitted winter sock, cartoon object"}
RISKY = ("lying", "heap", "soft", "fleshy", "naked", "bare", "skin", "woolly", "body", "wet", "bed")


def _fetch(desc, seed, style=None, _retry=True):
    import base64
    import re as _re
    import json
    if QUOTA["hit"]:
        raise RuntimeError("daily drawing allowance used up")
    acct, tok = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not (acct and tok):
        raise RuntimeError("no CF_ACCOUNT_ID / CF_API_TOKEN")
    prompt = SAFE.get(desc.strip(), desc.strip())
    body = json.dumps({"prompt": f"{prompt}, {style or STYLE}", "steps": 8}).encode()
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/@cf/black-forest-labs/flux-1-schnell",
        data=body, headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read()[:300]
        if e.code == 429 or b"daily free allocation" in body:
            QUOTA["hit"] = True
        if _retry and b"NSFW" in body:   # reword once: drop words the filter tends to misread
            safe = " ".join(w for w in _re.split(r"\s+", SAFE.get(desc.strip(), desc))
                            if w.lower().strip(",.") not in RISKY)
            return _fetch("cartoon object for kids: " + safe, seed, style, _retry=False)
        raise RuntimeError(f"HTTP {e.code}: {body!r}")
    return base64.b64decode(res["result"]["image"])


def cut_out(rgb):
    """RGBA from an RGB array: the near-white region connected to the border becomes transparent."""
    from scipy import ndimage
    a = rgb.astype(np.int16)
    whiteish = (a.min(axis=2) > 228) & ((a.max(axis=2) - a.min(axis=2)) < 22)
    lab, _ = ndimage.label(whiteish)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    bg = np.isin(lab, list(border))
    fg = ~bg
    fg = ndimage.binary_opening(fg, iterations=1)
    lab2, n = ndimage.label(fg)  # drop specks and the flat "ground shadow" ellipses the model likes to add
    if n > 1:
        sizes = ndimage.sum(fg, lab2, range(1, n + 1))
        objs = ndimage.find_objects(lab2)
        big = int(np.argmax(sizes))
        main_bottom = objs[big][0].stop
        keep_ids = []
        for i, (sz, sl) in enumerate(zip(sizes, objs)):
            h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
            mh = objs[big][0].stop - objs[big][0].start
            cy = (sl[0].start + sl[0].stop) / 2
            flat_below = h < 0.38 * w and cy > objs[big][0].start + 0.6 * mh
            if i == big or (sz > 0.01 * sizes.max() and not flat_below):
                keep_ids.append(i + 1)
        fg = np.isin(lab2, keep_ids)
    fg = ndimage.binary_fill_holes(fg) | (fg & ~bg)
    alpha = ndimage.gaussian_filter(fg.astype(np.float32), 0.8)
    out = np.dstack([rgb, (alpha * 255).clip(0, 255).astype(np.uint8)])
    ys, xs = np.nonzero(alpha > 0.1)
    if len(xs) == 0:
        return None
    pad = 6
    return out[max(0, ys.min() - pad):ys.max() + pad, max(0, xs.min() - pad):xs.max() + pad]


def remove_plate(rgba):
    from scipy import ndimage
    """Drop the pale flat 'floor' ellipse the model paints under standing things (and the white gaps
    between legs that the hole-fill closed): light, low-saturation, wide, at the very bottom, and touching
    the transparent background."""
    a = rgba[:, :, :3].astype(np.int16)
    alpha = rgba[:, :, 3] > 30
    ys, xs = np.nonzero(alpha)
    if len(ys) == 0:
        return rgba
    top, bot = ys.min(), ys.max(); H = bot - top + 1
    light = alpha & (a.min(axis=2) > 165) & ((a.max(axis=2) - a.min(axis=2)) < 45)
    plate = light & (a.min(axis=2) < 240)   # the floor ellipse is a pale grey/lilac, not pure white
    lab, n = ndimage.label(plate)
    if n == 0:
        return rgba
    kill = np.zeros_like(alpha)
    objs = ndimage.find_objects(lab)
    total = alpha.sum()
    for i, sl in enumerate(objs):
        comp = lab[sl] == i + 1
        area = comp.sum()
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if area < 0.01 * total or h > 0.45 * w or sl[0].stop < bot - 0.04 * H or sl[0].start < top + 0.55 * H:
            continue
        m = lab == i + 1
        ring = ndimage.binary_dilation(m, iterations=3) & ~m
        if (~alpha[ring]).mean() < 0.25:
            continue
        kill |= m
    if not kill.any():
        return rgba
    # also the white pockets between the legs right above the plate
    above = light & ~kill
    lab2, n2 = ndimage.label(above)
    near = ndimage.binary_dilation(kill, iterations=4)
    for i, sl in enumerate(ndimage.find_objects(lab2)):
        m = lab2 == i + 1
        if (m & near).any() and sl[0].start > top + 0.5 * H and (a[m].min(axis=1) > 225).mean() > 0.6:
            kill |= m
    kill |= ndimage.binary_dilation(kill, iterations=3) & alpha & (a.min(axis=2) > 140) & ((a.max(axis=2) - a.min(axis=2)) < 45)
    out = rgba.copy()
    soft = ndimage.gaussian_filter(kill.astype(np.float32), 0.8)
    out[:, :, 3] = (out[:, :, 3] * (1 - soft)).clip(0, 255).astype(np.uint8)
    # crop again
    ys, xs = np.nonzero(out[:, :, 3] > 25)
    return out[max(0, ys.min() - 6):ys.max() + 6, max(0, xs.min() - 6):xs.max() + 6]


_drive = {}


def _drive_lib():
    """Drive folder "Illustrations" (under the channel root) that keeps every drawing ever made, so the
    same description is never generated twice. None when Drive is not configured (local tests)."""
    if "lib" in _drive:
        return _drive["lib"]
    _drive["lib"] = None
    try:
        if os.environ.get("DRIVE_FOLDER_ID") and os.environ.get("GOOGLE_REFRESH_TOKEN"):
            import bot
            drive, _ = bot.google_services()
            folder = bot.drive_child_folder(drive, os.environ["DRIVE_FOLDER_ID"], "Illustrations")
            _drive["lib"] = (drive, folder)
    except Exception as e:
        print(f"  (illustration library unavailable: {e})")
    return _drive["lib"]


def _from_library(name, path):
    lib = _drive_lib()
    if not lib:
        return False
    drive, folder = lib
    try:
        hits = drive.files().list(q=f"'{folder}' in parents and name = '{name}' and trashed = false",
                                  fields="files(id,name,mimeType)").execute().get("files", [])
        if hits:
            import bot
            bot.drive_download(drive, hits[0], path)
            return True
    except Exception as e:
        print(f"  (library read failed: {e})")
    return False


def write_index():
    """Drive root > illustrations_index.txt: one line per saved drawing ("prop" or "backdrop" + its exact
    description), so the script writers can reuse a drawing by repeating its description word for word."""
    lib = _drive_lib()
    if not lib:
        return
    drive, folder = lib
    try:
        rows, token = [], None
        while True:
            res = drive.files().list(q=f"'{folder}' in parents and trashed = false", pageSize=1000, pageToken=token,
                                     fields="nextPageToken, files(name, description, createdTime)").execute()
            rows += res.get("files", []); token = res.get("nextPageToken")
            if not token:
                break
        rows.sort(key=lambda f: f.get("createdTime", ""))
        lines = [("backdrop" if f["name"].startswith("bg") else "prop") + " | " + (f.get("description") or "").strip()
                 for f in rows if f.get("description")]
        body = "\n".join(lines) + "\n"
        from googleapiclient.http import MediaIoBaseUpload
        root = os.environ["DRIVE_FOLDER_ID"]
        media = MediaIoBaseUpload(io.BytesIO(body.encode()), mimetype="text/plain")
        old = drive.files().list(q=f"'{root}' in parents and name = 'illustrations_index.txt' and trashed = false",
                                 fields="files(id)").execute().get("files", [])
        if old:
            drive.files().update(fileId=old[0]["id"], media_body=media).execute()
        else:
            drive.files().create(body={"name": "illustrations_index.txt", "parents": [root]}, media_body=media).execute()
    except Exception as e:
        print(f"  (index write failed: {e})")


def _to_library(name, path, desc):
    lib = _drive_lib()
    if not lib:
        return
    drive, folder = lib
    if not _drive.get("atexit"):
        import atexit
        atexit.register(write_index)
        _drive["atexit"] = True
    try:
        from googleapiclient.http import MediaFileUpload
        mt = "image/jpeg" if name.endswith(".jpg") else "image/png"
        drive.files().create(body={"name": name, "parents": [folder], "description": desc[:500]},
                             media_body=MediaFileUpload(path, mimetype=mt)).execute()
    except Exception as e:
        print(f"  (library write failed: {e})")


def illustration_png(desc):
    """Path of the cut-out PNG for this description: from the local cache, else the Drive library,
    else drawn now (and then stored in both)."""
    os.makedirs(CACHE, exist_ok=True)
    name = _key(desc) + ".png"
    path = os.path.join(CACHE, name)
    if os.path.exists(path) or _from_library(name, path):
        return path
    from PIL import Image
    last = None
    for attempt in range(3):
        try:
            data = _fetch(desc, seed=int(_key(desc)[:6], 16) + attempt)
            rgb = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
            rgba = cut_out(rgb)
            if rgba is None or rgba.shape[0] < 40:
                raise ValueError("empty cut-out")
            Image.fromarray(rgba, "RGBA").save(path)
            print(f"  (drew '{desc}')")
            STATS["new"] += 1
            _to_library(name, path, desc)
            return path
        except Exception as e:  # network hiccup: wait and retry (not when the daily allowance is gone)
            last = e
            if QUOTA["hit"] or "NSFW" in str(e):
                break
            time.sleep(3 + 5 * attempt)
    print(f"  (could not draw '{desc}': {last})")
    return None


def illustration(desc, px):
    """Cairo surface of the illustration, longest side = px, with a soft drop shadow."""
    key = (desc, int(px))
    if key in _mem:
        return _mem[key]
    path = illustration_png(desc)
    if not path:
        _mem[key] = None
        return None
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    try:   # older drawings in the library still carry the floor ellipse
        im = Image.fromarray(remove_plate(np.asarray(im)), "RGBA")
    except Exception as e:
        print(f"  (plate removal skipped: {e})")
    s = px / max(im.size)
    im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, "PNG"); buf.seek(0)
    img = cairo.ImageSurface.create_from_png(buf)
    pad = 14
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, img.get_width() + pad * 2, img.get_height() + pad * 2)
    c = cairo.Context(out)
    c.set_source_rgba(0, 0, 0, 0.16); c.mask_surface(img, pad + 5, pad + 9)
    c.set_source_surface(img, pad, pad); c.paint()
    _mem[key] = out
    return out


def backdrop(desc):
    """A full painted scene (PIL RGB, square) for a story location; cached like the props."""
    from PIL import Image
    os.makedirs(CACHE, exist_ok=True)
    name = "bg2_" + _key(desc) + ".jpg"
    path = os.path.join(CACHE, name)
    if not (os.path.exists(path) or _from_library(name, path)):
        try:
            data = _fetch(desc, 0, BG_STYLE)
            Image.open(io.BytesIO(data)).convert("RGB").save(path, quality=92)
            print(f"  (painted backdrop '{desc}')")
            STATS["new"] += 1
            _to_library(name, path, desc)
        except Exception as e:
            print(f"  (could not paint backdrop '{desc}': {e})")
            return None
    return Image.open(path).convert("RGB")
