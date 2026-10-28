#!/usr/bin/env python3
"""Makes vocal-free versions of the tracks in Drive > Music.

Every track in Music that has no instrumental copy yet is cut to its first 90 s, the vocals
are removed with Demucs (open-source source separation) and the result is saved to
Music/Instrumental as "<name> (instrumental).mp3". The bot only uses that subfolder.
A short report goes to Music/Instrumental/report.txt.
"""
import io
import os
import subprocess
import sys
from pathlib import Path

import bot

SECONDS = 90
TMP = Path("/tmp/music_prep")


def main():
    from googleapiclient.http import MediaFileUpload, MediaIoBaseUpload
    drive, _ = bot.google_services()
    root = os.environ["DRIVE_FOLDER_ID"]
    music = bot.drive_child_folder(drive, root, "Music")
    inst = bot.drive_child_folder(drive, music, "Instrumental")
    tracks = [f for f in bot.drive_list(drive, music)
              if f["mimeType"].startswith("audio/") or f["name"].lower().endswith(bot.AUDIO_EXT)]
    done = {f["name"] for f in bot.drive_list(drive, inst)}
    todo = [t for t in tracks if f"{Path(t['name']).stem} (instrumental).mp3" not in done]
    print(f"{len(tracks)} track(s), {len(todo)} to convert")
    if not todo:
        return
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "torch==2.5.1", "torchaudio==2.5.1",
                    "--index-url", "https://download.pytorch.org/whl/cpu"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "demucs", "soundfile"], check=True)
    TMP.mkdir(parents=True, exist_ok=True)
    report = []
    for i, t in enumerate(todo):
        src, cut = TMP / f"src{i}{Path(t['name']).suffix}", TMP / f"cut{i}.wav"
        bot.drive_download(drive, t, src)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-t", str(SECONDS),
                        "-ar", "44100", "-ac", "2", str(cut)], check=True)
        subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-n", "htdemucs",
                        "-o", str(TMP / "sep"), str(cut)], check=True)
        stems = TMP / "sep" / "htdemucs" / cut.stem
        voc = vol(stems / "vocals.wav")
        rest = vol(stems / "no_vocals.wav")
        out = TMP / f"inst{i}.mp3"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(stems / "no_vocals.wav"),
                        "-af", f"afade=t=out:st={SECONDS - 2}:d=2", "-b:a", "192k", str(out)],
                       check=True)
        name = f"{Path(t['name']).stem} (instrumental).mp3"
        drive.files().create(body={"name": name, "parents": [inst]},
                             media_body=MediaFileUpload(str(out), mimetype="audio/mpeg"),
                             supportsAllDrives=True).execute()
        line = f"{t['name']}: vocals {voc:.1f} dB, music {rest:.1f} dB -> {name}"
        print(line)
        report.append(line)
    old = next((f for f in bot.drive_list(drive, inst) if f["name"] == "report.txt"), None)
    body = MediaIoBaseUpload(io.BytesIO("\n".join(report).encode()), mimetype="text/plain")
    if old:
        drive.files().update(fileId=old["id"], media_body=body).execute()
    else:
        drive.files().create(body={"name": "report.txt", "parents": [inst]},
                             media_body=body).execute()


def vol(path):
    """Mean volume in dB (ffmpeg volumedetect)."""
    p = subprocess.run(["ffmpeg", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True)
    for line in p.stderr.splitlines():
        if "mean_volume" in line:
            return float(line.split(":")[1].split()[0])
    return float("nan")


if __name__ == "__main__":
    main()
