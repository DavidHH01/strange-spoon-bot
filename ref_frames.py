#!/usr/bin/env python3
"""Reference study: copies a reference video from Drive > Reference to a temporary branch
(ref-tmp) of this private repo so it can be analysed frame by frame. Delete the branch after."""
import os
import subprocess

import bot

FILE_ID = os.environ.get("REF_FILE_ID", "1xhhkENICd8xK8HFPV-uvvg2paHyB97dH")


def main():
    drive, _ = bot.google_services()
    meta = drive.files().get(fileId=FILE_ID, fields="id,name,mimeType").execute()
    os.makedirs("/tmp/ref", exist_ok=True)
    bot.drive_download(drive, meta, "/tmp/ref/ref.mp4")
    print("downloaded", os.path.getsize("/tmp/ref/ref.mp4"))


if __name__ == "__main__":
    main()
