#!/usr/bin/env python3
"""Uploads voice samples to Drive > Strange Spoon > Voice samples 2, processed like the real videos."""
import asyncio
import os
import subprocess

import bot

TEXT = ("Wait, what? February gets an extra day every four years! "
        "And the reason is wild: one pope simply deleted ten whole days. Would you have noticed?")

# (voice, rate, pitch)
VOICES = [
    ("en-US-GuyNeural", "+15%", "+4Hz"),
    ("en-US-GuyNeural", "+20%", "+8Hz"),
    ("en-US-AndrewMultilingualNeural", "+15%", "+0Hz"),
    ("en-US-BrianMultilingualNeural", "+15%", "+2Hz"),
    ("en-US-AvaMultilingualNeural", "+12%", "+0Hz"),
    ("en-US-EmmaMultilingualNeural", "+12%", "+0Hz"),
    ("en-US-AndrewNeural", "+18%", "+4Hz"),
    ("en-US-EricNeural", "+15%", "+4Hz"),
    ("en-US-SteffanNeural", "+15%", "+3Hz"),
]


async def tts(voice, rate, pitch, path):
    import edge_tts
    await edge_tts.Communicate(TEXT, voice, rate=rate, pitch=pitch).save(path)


def main():
    from googleapiclient.http import MediaFileUpload
    drive, _ = bot.google_services()
    folder = bot.drive_child_folder(drive, os.environ["DRIVE_FOLDER_ID"], "Voice samples 2")
    for i, (v, rate, pitch) in enumerate(VOICES, 1):
        raw, out = f"/tmp/raw{i}.mp3", f"/tmp/s{i}.mp3"
        try:
            asyncio.run(tts(v, rate, pitch, raw))
        except Exception as e:
            print(f"{v}: failed ({e})")
            continue
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-af",
                        "highpass=f=80,equalizer=f=3500:t=q:w=1:g=3,"
                        "acompressor=threshold=0.08:ratio=4:attack=5:release=120:makeup=2,"
                        "loudnorm=I=-14:TP=-1.5", out], check=True)
        name = f"{i:02d} {v.replace('en-US-', '').replace('Neural', '')} rate{rate} pitch{pitch}.mp3"
        drive.files().create(body={"name": name, "parents": [folder]},
                             media_body=MediaFileUpload(out, mimetype="audio/mpeg"),
                             supportsAllDrives=True).execute()
        print("uploaded", name)


if __name__ == "__main__":
    main()
