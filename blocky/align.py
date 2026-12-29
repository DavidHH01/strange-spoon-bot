"""Caption words always come from the script; whisper only supplies the times."""
import difflib, re

norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())


def align(text, heard, speech_end):
    toks = [t for t in re.split(r"[\s]+|\.\.\.", text) if norm(t)]
    a, b = [norm(t) for t in toks], [norm(h["w"]) for h in heard]
    t = [None] * len(toks)
    for i, j, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(n):
            t[i + k] = [heard[j + k]["s"], heard[j + k]["e"]]
    i = 0
    while i < len(toks):                       # words whisper misheard: share the gap by length
        if t[i]:
            i += 1; continue
        j = i
        while j < len(toks) and not t[j]:
            j += 1
        s = t[i - 1][1] if i else 0.0
        e = t[j][0] if j < len(toks) else max(speech_end, s + 0.12 * (j - i))
        tot = sum(len(x) for x in a[i:j])
        for k in range(i, j):
            d = (e - s) * len(a[k]) / tot
            start = t[k - 1][1] if k > i else s
            t[k] = [start, start + d]
        i = j
    return [{"w": w.strip(".,!?;:\"…"), "s": round(x[0], 3), "e": round(max(x[1], x[0] + 0.06), 3)} for w, x in zip(toks, t)]
