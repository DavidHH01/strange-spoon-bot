"""Voice test 2: younger / anime-boy Chatterbox voices (all free)."""
import subprocess, numpy as np, soundfile as sf, torch, torchaudio as ta
from chatterbox.tts import ChatterboxTTS
lines = ["My spoon just switched off gravity!", "Now everything floats... except me.", "So what should the spoon change next?"]

# reference voices for cloning, made with Kokoro (Apache-2.0)
from kokoro import KPipeline
kp = KPipeline(lang_code="a")
ref_text = ("Hey! You will not believe what happened today. I found the weirdest spoon in my kitchen, "
            "and when I stirred my cereal, the whole house started to float. It was amazing!")
for v in ("af_heart", "af_sky", "af_nicole"):
    a = np.concatenate([r.audio.numpy() for r in kp(ref_text, voice=v, speed=1.0)])
    sf.write(f"ref_{v}.wav", a, 24000)

m = ChatterboxTTS.from_pretrained(device="cpu")


def say(name, ex=0.8, cfg=0.35, ref=None):
    wavs = []
    for ln in lines:
        w = m.generate(ln, exaggeration=ex, cfg_weight=cfg, audio_prompt_path=ref)
        wavs += [w, torch.zeros(1, int(m.sr * 0.25))]
    ta.save(f"out/{name}.wav", torch.cat(wavs, dim=1), m.sr)
    print(name, "ok", flush=True)


def pitch(src, dst, semis):
    r = 2 ** (semis / 12)
    try:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-af", f"rubberband=pitch={r:.4f}", dst], check=True)
    except Exception:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-af",
                        f"asetrate={int(m.sr * r)},aresample={m.sr},atempo={1 / r:.4f}", dst], check=True)


say("base")
pitch("out/base.wav", "out/1_nino_tono_mas3.wav", 3)
pitch("out/base.wav", "out/2_nino_tono_mas5.wav", 5)
say("3_anime_heart", ref="ref_af_heart.wav")
say("4_anime_sky", ref="ref_af_sky.wav")
say("5_anime_nicole", ref="ref_af_nicole.wav")
pitch("out/3_anime_heart.wav", "out/6_anime_heart_tono_mas2.wav", 2)
import os; os.remove("out/base.wav")
