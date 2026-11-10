"""Render a Short spec from the repo on GitHub (real voice + drawings) and drop the results in Drive > test_short."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pathlib import Path
import bot, longform
spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
work = Path("short_test_out")
final, secs = longform.build_short(spec, work)
bot.run(["ffmpeg", "-y", "-i", str(final), "-vf", f"fps=12/{secs:.2f},scale=270:-1,tile=6x2", "-frames:v", "1", "-q:v", "4", "preview.jpg"])
drive, _ = bot.google_services()
folder = bot.drive_child_folder(drive, os.environ["DRIVE_FOLDER_ID"], "test_short")
from googleapiclient.http import MediaFileUpload
for f in bot.drive_list(drive, folder):
    drive.files().delete(fileId=f["id"]).execute()
for name, path, mt in (("video.mp4", final, "video/mp4"), ("preview.jpg", "preview.jpg", "image/jpeg"),
                       ("thumbnail.jpg", work / "thumb.jpg", "image/jpeg")):
    drive.files().create(body={"name": name, "parents": [folder]}, media_body=MediaFileUpload(str(path), mimetype=mt)).execute()
print("done", secs)
