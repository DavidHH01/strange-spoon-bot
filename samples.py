#!/usr/bin/env python3
"""Generates one MP3 per voice into Drive > Strange Spoon > Voice samples, to pick by ear."""
import asyncio
import os

import bot

TEXT = ("Wait, what? Cleopatra lived closer to the Moon landing than to the building "
        "of the Great Pyramid! To her, the pyramids were already ancient ruins.")

VOICES = [
    "en-US-AvaNeural", "en-US-EmmaNeural", "en-US-JennyNeural", "en-US-AriaNeural",
    "en-US-AndrewNeural", "en-US-BrianNeural", "en-US-GuyNeural", "en-US-EricNeural",
    "en-US-ChristopherNeural", "en-US-SteffanNeural", "en-US-RogerNeural",
    "en-GB-RyanNeural", "en-GB-SoniaNeural", "en-AU-WilliamNeural",
]
RATE = os.environ.get("SAMPLE_RATE", "+12%")


async def tts(voice, path):
    import edge_tts
    await edge_tts.Communicate(TEXT, voice, rate=RATE).save(path)


def main():
    from googleapiclient.http import MediaFileUpload
    drive, _ = bot.google_services()
    folder = bot.drive_child_folder(drive, os.environ["DRIVE_FOLDER_ID"], "Voice samples")
    for v in VOICES:
        path = f"/tmp/{v}.mp3"
        try:
            asyncio.run(tts(v, path))
        except Exception as e:
            print(f"{v}: failed ({e})")
            continue
        drive.files().create(body={"name": f"{v}.mp3", "parents": [folder]},
                             media_body=MediaFileUpload(path, mimetype="audio/mpeg"),
                             supportsAllDrives=True).execute()
        print(f"{v}: uploaded")


if __name__ == "__main__":
    main()
