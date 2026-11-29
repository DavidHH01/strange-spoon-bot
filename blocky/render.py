"""Render shots: python blocky/render.py timing.json outdir [first last] [scale] [samples]"""
import json, math, os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import lib
GAP = 0.12


def shot_frames(meta):
    return {m["id"]: (math.ceil((m["dur"] + GAP) * lib.FPS),
                      [(w["w"], round(w["s"] * lib.FPS), round(w["e"] * lib.FPS)) for w in m["words"]]) for m in meta}


def main():
    timing, out = sys.argv[1], sys.argv[2]
    a = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    b = int(sys.argv[4]) if len(sys.argv) > 4 else 99
    scale = int(sys.argv[5]) if len(sys.argv) > 5 else 50
    samples = int(sys.argv[6]) if len(sys.argv) > 6 else 12
    only_frame = os.environ.get("ONLY")  # "mid" renders one still per shot for review
    meta = json.load(open(timing))
    fr = shot_frames(meta)
    import shots
    for sid in sorted(fr):
        if not (a <= sid <= b):
            continue
        n, W = fr[sid]
        random.seed(sid)
        lib._MATS.clear()
        sc = lib.reset(engine="CYCLES", scale=scale, samples=samples)
        shots.SHOTS[sid](n, W)
        lib.ease_all()
        sc.frame_start, sc.frame_end = 0, n - 1
        d = os.path.join(out, f"{sid:02d}")
        os.makedirs(d, exist_ok=True)
        t = time.time()
        if only_frame:
            fs = [int(n * float(x)) for x in only_frame.split(",")]
            for f in fs:
                sc.frame_set(f)
                sc.render.filepath = os.path.join(d, f"still_{f:04d}.jpg")
                bpy.ops.render.render(write_still=True)
        else:
            sc.render.filepath = os.path.join(d, "")
            bpy.ops.render.render(animation=True)
        print(f"shot {sid}: {n} frames in {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
