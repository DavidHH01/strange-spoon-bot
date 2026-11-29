"""Narration with Kokoro (open-source, runs on CPU): one wav per line + word timings.
usage: python blocky/tts.py story.json outdir [voice ...]"""
import json, os, sys
import numpy as np, soundfile as sf
from kokoro import KPipeline

story = json.load(open(sys.argv[1])); out = sys.argv[2]
voices = sys.argv[3:] or [story.get("voice", "am_puck")]
pipe = KPipeline(lang_code="a")
for v in voices:
    d = os.path.join(out, v); os.makedirs(d, exist_ok=True)
    meta = []
    for ln in story["lines"]:
        audio, words, off = [], [], 0.0
        for r in pipe(ln["text"], voice=v, speed=story.get("speed", 1.05)):
            a = r.audio.numpy() if hasattr(r.audio, "numpy") else np.asarray(r.audio)
            for t in (r.tokens or []):
                if t.start_ts is not None and t.text.strip() and any(ch.isalnum() for ch in t.text):
                    words.append({"w": t.text, "s": round(off + t.start_ts, 3), "e": round(off + (t.end_ts or t.start_ts), 3)})
            audio.append(a); off += len(a) / 24000
        sf.write(os.path.join(d, f"{ln['id']:02d}.wav"), np.concatenate(audio), 24000)
        meta.append({"id": ln["id"], "dur": round(off, 3), "words": words})
    json.dump(meta, open(os.path.join(d, "timing.json"), "w"), indent=0)
    print(v, "total", round(sum(m["dur"] for m in meta), 1), "s")

