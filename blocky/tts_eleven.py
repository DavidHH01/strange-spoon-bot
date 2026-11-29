"""Narration with ElevenLabs (+ word timings from the character alignment).

usage: python blocky/tts_eleven.py story.json outdir [voice_name_or_id ...]
Writes outdir/<voice>/NN.wav (24 kHz mono) and timing.json like blocky/tts.py.
With no voice given, lists the premade voices and picks young male narrators."""
import base64, json, os, subprocess, sys, urllib.request

KEY = os.environ["ELEVENLABS_API_KEY"]
API = "https://api.elevenlabs.io/v1"
MODEL = os.environ.get("EL_MODEL", "eleven_multilingual_v2")


def call(path, body=None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body else None,
                                 headers={"xi-api-key": KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def voices():
    vs = call("/voices")["voices"]
    for v in vs:
        l = v.get("labels", {})
        print(f'{v["name"]:12} {v["voice_id"]}  {l.get("gender","")} {l.get("age","")} {l.get("accent","")} '
              f'{l.get("use_case","")} {l.get("descriptive", l.get("description",""))}')
    return vs


def words_from(al, offset):
    out, cur, s = [], "", None
    for ch, a, b in zip(al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]):
        if ch.isspace():
            if cur.strip():
                out.append({"w": cur, "s": round(offset + s, 3), "e": round(offset + e, 3)})
            cur, s = "", None
            continue
        if s is None:
            s = a
        cur += ch
        e = b
    if cur.strip():
        out.append({"w": cur, "s": round(offset + s, 3), "e": round(offset + e, 3)})
    return [w for w in out if any(c.isalnum() for c in w["w"])]


def speak(story, vid, d, lines=None):
    os.makedirs(d, exist_ok=True)
    meta, prev = [], None
    for ln in story["lines"]:
        if lines and ln["id"] not in lines:
            continue
        body = {"text": ln["text"], "model_id": MODEL,
                "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.35, "use_speaker_boost": True}}
        r = call(f"/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128", body)
        mp3 = os.path.join(d, f"{ln['id']:02d}.mp3")
        open(mp3, "wb").write(base64.b64decode(r["audio_base64"]))
        wav = mp3[:-4] + ".wav"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", mp3, "-ar", "24000", "-ac", "1", wav], check=True)
        os.remove(mp3)
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                             "csv=p=0", wav]).decode())
        al = r.get("alignment") or r.get("normalized_alignment")
        meta.append({"id": ln["id"], "dur": round(dur, 3), "words": words_from(al, 0)})
    json.dump(meta, open(os.path.join(d, "timing.json"), "w"), indent=0)
    print(d, "total", round(sum(m["dur"] for m in meta), 1), "s")


def main():
    story = json.load(open(sys.argv[1])); out = sys.argv[2]
    vs = voices()
    try:
        u = call("/user/subscription")
        print("credits used", u.get("character_count"), "of", u.get("character_limit"))
    except Exception as e:
        print("subscription:", e)
    want = sys.argv[3:]
    by = {v["name"].split()[0].lower(): v for v in vs} | {v["voice_id"]: v for v in vs}
    if not want:
        want = [v["name"] for v in vs if v.get("labels", {}).get("gender") == "male"
                and v.get("labels", {}).get("age") in ("young", "middle_aged", "middle aged")][:3]
    first = True
    for w in want:
        v = by.get(w.lower()) or by.get(w)
        if not v:
            print("no voice", w); continue
        # the first voice reads the whole story, the others only line 1 as a sample
        speak(story, v["voice_id"], os.path.join(out, v["name"].split()[0].lower()), None if first else [1])
        first = False


if __name__ == "__main__":
    main()
