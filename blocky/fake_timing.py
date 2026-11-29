"""Estimated word timings (2.7 words/s) to preview a story before the real narration exists."""
import json, sys
story = json.load(open(sys.argv[1])); out = []
for ln in story["lines"]:
    t, words = 0.2, []
    for w in ln["text"].split():
        d = 0.12 + 0.055 * len(w)
        words.append({"w": w, "s": round(t, 3), "e": round(t + d, 3)})
        t += d + (0.25 if w[-1] in ",.?!" else 0.04)
    out.append({"id": ln["id"], "dur": round(t + 0.2, 3), "words": words})
json.dump(out, open(sys.argv[2], "w"))
