"""Check an anime story and (optionally) draw a contact sheet so its author can SEE every shot.

python anime/validate.py story.json                  -> errors / warnings (exit 1 on errors)
python anime/validate.py story.json sheet.jpg        -> also renders 3 frames per line (needs pillow + numpy, ~1-2 min)"""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("SCALE", "0.6")
import animelib as A

st = json.load(open(sys.argv[1])); err, warn = [], []
FX = {"lines", "shake", "dust", "debris", "wind", "zap", "poof", "confetti", "hearts"}
SFX = {"pop", "popbig", "rise", "sting", "ding", "whoosh", "thud"}
for k in ("title", "publish_at", "description", "lines", "thumbnail"):
    if not st.get(k): err.append(f"missing {k}")
if st.get("style") != "anime": err.append('"style" must be "anime"')
if len(st.get("title", "")) > 70: err.append("title over 70 characters")
if st.get("mood", "funny") not in ("funny", "sad", "eerie", "epic"): err.append("mood must be funny|sad|eerie|epic")
names = set(A.CAST) | set(st.get("cast", {}))
for n, o in st.get("cast", {}).items():
    if o.get("base", "kid") not in A.CAST: err.append(f"cast {n}: unknown base")
    if o.get("hat") not in (None, "cap", "chef", "police", "crown"): err.append(f"cast {n}: unknown hat")
    if o.get("hair") not in (None, "spiky", "pigtails", "long", "short", "bun", "granny"): err.append(f"cast {n}: unknown hair")
words = 0
for j, l in enumerate(st.get("lines", [])):
    w = f"line {j + 1}: "; sh = l.get("shot", {}); toks = [t.strip(".,!?;:\"'").lower() for t in l.get("text", "").split()]; words += len(toks)
    if l.get("id") != j + 1: err.append(w + "ids must be 1..N in order")
    if len(toks) > 13: warn.append(w + f"{len(toks)} words, split it")
    if sh.get("set") not in A.SETS and sh.get("set") != "street": err.append(w + f"unknown set {sh.get('set')}")
    if not sh.get("items"): err.append(w + "no items")
    for it in sh.get("items", []):
        if "who" in it:
            if it["who"] not in names: err.append(w + f"unknown character {it['who']}")
            if it.get("expr", "happy") not in A.EXPR: err.append(w + f"unknown expr {it.get('expr')}")
            for a in ("arm", "arm2"):
                if it.get(a, "down") not in A.ARMS: err.append(w + f"unknown {a} {it[a]}")
        elif it.get("prop") != "cat" and it.get("prop") not in A.PROPS: err.append(w + f"unknown prop {it.get('prop')}")
        elif it.get("prop") == "cat" and it.get("mouth", "meow") not in ("eat", "shock", "meow"): err.append(w + "cat mouth must be eat|shock|meow")
        if set(it.get("to", {})) - {"x", "y", "size", "tilt"}: err.append(w + '"to" only takes x, y, size, tilt')
    for f in sh.get("fx", []):
        if f not in FX and not (f.startswith("rain:") and f[5:] in A.PROPS): err.append(w + f"unknown fx {f}")
    cams = sh.get("cam", [])
    if any(len(c) != 7 for c in cams) or (cams and cams[0][0] != 0): err.append(w + "cam entries are [start 0-1, zoom, x, y, zoom2, x2, y2], the first starting at 0")
    for x in l.get("sfx", []):
        if x.get("type") not in SFX: err.append(w + f"unknown sfx {x.get('type')}")
        if not any(t.startswith(str(x.get("word", "")).lower()) for t in toks): warn.append(w + f"sfx word '{x.get('word')}' is not in the line")
n = len(st.get("lines", []))
if not 12 <= n <= 18: err.append(f"{n} lines, need 12-18")
if not 110 <= words <= 170: err.append(f"{words} words, need 110-170")
if not 1 <= int(st.get("thumbnail", {}).get("line", 1)) <= max(n, 1): err.append("thumbnail.line out of range")
print(f"{n} lines, {words} words"); [print("WARN ", x) for x in warn]; [print("ERROR", x) for x in err]
if err: sys.exit(1)
if len(sys.argv) > 2:
    from PIL import Image
    import glob
    d = tempfile.mkdtemp(); t = [{"id": l["id"], "dur": .3 * len(l["text"].split()) + .3 + l.get("pause", 0), "words": []} for l in st["lines"]]
    json.dump(t, open(d + "/t.json", "w"))
    r = subprocess.run([sys.executable, HERE + "/render.py", sys.argv[1], d + "/t.json", d], env={**os.environ, "STILLS": "1"}, capture_output=True, text=True)
    [print(x) for x in r.stdout.splitlines() if "WARNING" in x]
    if r.returncode: print(r.stderr[-1500:]); sys.exit(1)
    fs = sorted(glob.glob(d + "/still_*.jpg")); rows = -(-len(fs) // 9)
    o = Image.new("RGB", (9 * 216, rows * 384))
    for i, f in enumerate(fs): o.paste(Image.open(f).resize((216, 384)), (i % 9 * 216, i // 9 * 384))
    o.save(sys.argv[2], quality=88); print("sheet:", sys.argv[2], "(3 frames per line, left to right)")
