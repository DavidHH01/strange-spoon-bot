"""Narration with Chatterbox (MIT, free) + kid pitch, word timings with faster-whisper.

usage: python blocky/tts_chatter.py story.json outdir
Writes outdir/NN.wav per line and outdir/timing.json ([{id, dur, words:[{w,s,e}]}]) like tts.py.
Voice: exaggeration 0.8, cfg 0.35, +3 semitones (David found +5 too high)."""
import json, os, subprocess, sys
import torch, torchaudio as ta
from chatterbox.tts import ChatterboxTTS
from faster_whisper import WhisperModel

EXAG, CFG, SEMIS = 0.8, 0.35, 3


def pitch(src, dst, sr, semis):
    r = 2 ** (semis / 12)
    try:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-af", f"rubberband=pitch={r:.4f}", dst], check=True)
    except Exception:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-af",
                        f"asetrate={int(sr * r)},aresample={sr},atempo={1 / r:.4f}", dst], check=True)


def main():
    story, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    st = json.load(open(story))
    m = ChatterboxTTS.from_pretrained(device="cpu")
    wh = WhisperModel("base.en", device="cpu", compute_type="int8")
    timing = []
    for ln in st["lines"]:
        i = int(ln["id"])
        torch.manual_seed(1000 + i)
        w = m.generate(ln["text"], exaggeration=st.get("exaggeration", EXAG), cfg_weight=CFG)
        raw = os.path.join(out, f"raw{i:02d}.wav")
        ta.save(raw, w, m.sr)
        dst = os.path.join(out, f"{i:02d}.wav")
        pitch(raw, dst, m.sr, st.get("pitch", SEMIS))
        os.remove(raw)
        # trim silence at both ends so lines flow tightly
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", dst, "-af",
                        "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,apad=pad_dur=" + str(ln.get("pause", 0.04)),
                        "-ar", "24000", dst + ".t.wav"], check=True)
        os.replace(dst + ".t.wav", dst)
        info = ta.info(dst)
        dur = info.num_frames / info.sample_rate
        segs, _ = wh.transcribe(dst, word_timestamps=True, language="en", initial_prompt=ln["text"])
        words = [{"w": x.word.strip().strip(".,!?;:\"…"), "s": round(x.start, 3), "e": round(x.end, 3)} for s in segs for x in (s.words or [])]
        if not words:   # fallback: spread words by length
            toks = ln["text"].split(); tot = sum(len(t) for t in toks); t0 = 0.0
            for t in toks:
                d = dur * len(t) / tot; words.append({"w": t, "s": round(t0, 3), "e": round(t0 + d, 3)}); t0 += d
        timing.append({"id": i, "dur": round(dur, 3), "words": words})
        print(f"line {i}: {dur:.2f}s {len(words)} words", flush=True)
    json.dump(timing, open(os.path.join(out, "timing.json"), "w"), indent=0)
    print("total", round(sum(t["dur"] for t in timing), 1), "s")


if __name__ == "__main__":
    main()
