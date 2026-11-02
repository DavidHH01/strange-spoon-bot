#!/usr/bin/env python3
"""Reference study: downloads a YouTube video, cuts it into contact sheets (one frame every
STEP seconds, 4x4 per sheet) and uploads them to Drive > Reference/<video id>.
Only for looking at the style; nothing from it is reused in our videos."""
import glob
import os
import subprocess
import sys

import bot

URL = os.environ.get("REF_URL", "https://www.youtube.com/watch?v=6oZ9fdM0n50")
STEP = float(os.environ.get("REF_STEP", "2"))


def main():
    from googleapiclient.http import MediaFileUpload
    vid = URL.split("v=")[-1].split("&")[0]
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "yt-dlp"], check=True)
    os.makedirs("/tmp/ref", exist_ok=True)
    r = subprocess.run(["yt-dlp", "-f", "bv*[height<=720]+ba/b[height<=720]/b", "--merge-output-format", "mp4",
                        "-o", "/tmp/ref/v.%(ext)s", URL], capture_output=True, text=True)
    print(r.stdout[-1500:], r.stderr[-1500:])
    src = (glob.glob("/tmp/ref/v.*") or [None])[0]
    drive, _ = bot.google_services()
    ref = bot.drive_child_folder(drive, os.environ["DRIVE_FOLDER_ID"], "Reference")
    out = bot.drive_child_folder(drive, ref, vid)
    if not src:
        bot.drive_write_text(drive, out, "download_failed.txt", r.stderr[-3000:])
        sys.exit("download failed")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf",
                    f"fps=1/{STEP},scale=480:-2,drawtext=text='%{{pts\\:hms}}':x=8:y=8:fontsize=22:"
                    "fontcolor=yellow:box=1:boxcolor=black@0.6,tile=4x4",
                    "/tmp/ref/sheet_%03d.jpg"], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vn", "-ac", "1", "-b:a", "64k",
                    "/tmp/ref/audio.mp3"], check=True)
    for p in sorted(glob.glob("/tmp/ref/sheet_*.jpg")) + ["/tmp/ref/audio.mp3"]:
        mime = "image/jpeg" if p.endswith(".jpg") else "audio/mpeg"
        drive.files().create(body={"name": os.path.basename(p), "parents": [out]},
                             media_body=MediaFileUpload(p, mimetype=mime)).execute()
        print("uploaded", p)


if __name__ == "__main__":
    main()
