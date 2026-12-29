"""Render a data-driven story: python blocky/render_story.py story.json timing.json outdir [first last] [scale] [samples]
ONLY=0.3,0.8 renders review stills; THUMB=1 renders the thumbnail still only."""
import json, math, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import lib
GAP = 0.12


def frames(meta):
    return {m["id"]: (math.ceil((m["dur"] + GAP) * lib.FPS),
                      [(w["w"], round(w["s"] * lib.FPS), round(w["e"] * lib.FPS)) for w in m["words"]]) for m in meta}


def main():
    story = json.load(open(sys.argv[1]))
    meta = json.load(open(sys.argv[2]))
    out = sys.argv[3]
    a = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    b = int(sys.argv[5]) if len(sys.argv) > 5 else 999
    scale = int(sys.argv[6]) if len(sys.argv) > 6 else 50
    samples = int(sys.argv[7]) if len(sys.argv) > 7 else 10
    fr = frames(meta)
    lib.set_style(os.environ.get("STYLE") or story.get("style"))
    import story as S
    lines = {l["id"]: l for l in story["lines"]}
    thumb = os.environ.get("THUMB")
    if thumb:
        th = story.get("thumbnail", {})
        sid = int(th.get("line", 1))
        a = b = sid
    for sid in sorted(fr):
        if not (a <= sid <= b) or sid not in lines:
            continue
        n, W = fr[sid]
        random.seed(sid)
        lib._MATS.clear()
        sc = lib.reset(engine="CYCLES", scale=scale, samples=samples)
        try:
            S.build(lines[sid].get("shot", {}), story.get("cast", {}), n, W)
        except Exception as e:  # never lose a shot: fall back to a simpler version of it
            import traceback; traceback.print_exc()
            print(f"shot {sid}: simplified after error: {e}", flush=True)
            sp = dict(lines[sid].get("shot", {}) or {})
            for k in ("do", "fx", "crowd"):
                sp.pop(k, None)
            cam = sp.get("camera") if isinstance(sp.get("camera"), dict) else {}
            sp["camera"] = {k: v for k, v in cam.items() if k in ("frame", "from", "move") and isinstance(v, str)}
            lib._MATS.clear()
            sc = lib.reset(engine="CYCLES", scale=scale, samples=samples)
            try:
                S.build(sp, story.get("cast", {}), n, W)
            except Exception as e2:
                print(f"shot {sid}: plain fallback after error: {e2}", flush=True)
                lib._MATS.clear()
                sc = lib.reset(engine="CYCLES", scale=scale, samples=samples)
                S.build({"set": sp.get("set", "street"), "actors": [{"who": "kid", "x": 0, "d": 0.3}],
                         "speaker": "kid", "camera": {"frame": "medium", "on": "kid"}}, story.get("cast", {}), n, W)
        lib.ease_all()
        sc.frame_start, sc.frame_end = 0, n - 1
        d = os.path.join(out, f"{sid:02d}")
        os.makedirs(d, exist_ok=True)
        t = time.time()
        if thumb:
            f = int(float(story.get("thumbnail", {}).get("at", 0.8)) * (n - 1))
            sc.frame_set(f)
            sc.render.filepath = os.path.join(out, "thumb_raw.jpg")
            bpy.ops.render.render(write_still=True)
        elif os.environ.get("ONLY"):
            for x in os.environ["ONLY"].split(","):
                f = int(n * float(x))
                sc.frame_set(min(n - 1, f))
                sc.render.filepath = os.path.join(d, f"still_{f:04d}.jpg")
                bpy.ops.render.render(write_still=True)
        else:
            sc.render.filepath = os.path.join(d, "")
            bpy.ops.render.render(animation=True)
        print(f"shot {sid}: {n} frames in {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
