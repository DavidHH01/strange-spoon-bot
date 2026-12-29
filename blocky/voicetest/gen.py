"""Voice comparison: same lines with Chatterbox (MIT) at several emotion levels."""
import sys, torch, torchaudio as ta
from chatterbox.tts import ChatterboxTTS
lines = ["My spoon just switched off gravity!", "Now everything floats... except me.", "So what should the spoon change next?"]
m = ChatterboxTTS.from_pretrained(device="cpu")
for name, ex, cfg in (("cb_normal", 0.5, 0.5), ("cb_emotion", 0.8, 0.35), ("cb_max", 1.1, 0.3)):
    wavs = []
    for ln in lines:
        w = m.generate(ln, exaggeration=ex, cfg_weight=cfg)
        wavs += [w, torch.zeros(1, int(m.sr * 0.25))]
    ta.save(f"out/{name}.wav", torch.cat(wavs, dim=1), m.sr)
    print(name, "ok", flush=True)
