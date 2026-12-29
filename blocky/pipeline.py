"""Daily blocky-story pipeline glue (runs in GitHub Actions).

  python blocky/pipeline.py find  work/         -> picks the next story in Drive Blocky/Pending, downloads it
  python blocky/pipeline.py music work/         -> downloads one instrumental track to work/music.mp3
  python blocky/pipeline.py thumb work/         -> composes work/thumbnail.jpg from work/thumb_raw.jpg
  python blocky/pipeline.py upload work/        -> uploads final.mp4 (scheduled) + thumbnail, files to Drive, moves folder

Drive layout (under the bot's root folder): Blocky/Pending/<YYYY-MM-DD slug>/story.json -> Blocky/Published/...
A folder with ERROR.txt or published.txt is skipped. The story's publish_at decides the order."""
import datetime as dt
import json
import os
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import bot  # noqa: E402


def folders(drive):
    root = os.environ["DRIVE_FOLDER_ID"]
    b = bot.drive_child_folder(drive, root, "Blocky")
    return bot.drive_child_folder(drive, b, "Pending"), bot.drive_child_folder(drive, b, "Published")


def out(k, v):
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f:
            f.write(f"{k}={v}\n")
    print(f"{k}={v}")


def find(work):
    drive, _ = bot.google_services()
    pending, _ = folders(drive)
    now = dt.datetime.now(dt.timezone.utc)
    h = float(os.environ.get("HORIZON_H", "40"))
    try:  # a manual run can look further ahead: "horizon 72" in blocky/daily_go.txt
        for ln in (HERE / "daily_go.txt").read_text().splitlines():
            if ln.startswith("horizon "):
                h = float(ln.split()[1])
    except Exception:
        pass
    horizon = now + dt.timedelta(hours=h)
    best = None
    for f in sorted(bot.drive_list(drive, pending, "mimeType = 'application/vnd.google-apps.folder'"),
                    key=lambda x: x["name"]):
        if f["name"].startswith("replaced "):
            continue
        files = bot.drive_list(drive, f["id"])
        names = {x["name"].lower(): x for x in files}
        if "error.txt" in names or "published.txt" in names or "story.json" not in names:
            continue
        bot.drive_download(drive, names["story.json"], work / "story.json")
        try:
            st = json.loads((work / "story.json").read_text())
            t = dt.datetime.fromisoformat(st["publish_at"].replace("Z", "+00:00"))
        except Exception as e:
            bot.drive_write_text(drive, f["id"], "ERROR.txt", f"story.json unreadable: {e}")
            continue
        if t > horizon:
            continue
        if os.environ.get("STYLE") and st.get("style") != os.environ["STYLE"]:
            continue   # stories written for another look stay parked in Pending
        if best is None or t < best[0]:
            best = (t, f, st)
    if not best:
        out("found", "false")
        return
    t, f, st = best
    (work / "story.json").write_text(json.dumps(st))
    names = {x["name"].lower(): x for x in bot.drive_list(drive, f["id"])}
    pre = "final.mp4" in names or bool(st.get("prebuilt_url"))
    if st.get("prebuilt_url"):  # rendered elsewhere and stored in the repo
        import urllib.request
        urllib.request.urlretrieve(st["prebuilt_url"], work / "final.mp4")
        if "thumbnail.jpg" in names:
            bot.drive_download(drive, names["thumbnail.jpg"], work / "thumbnail.jpg")
    elif pre:  # rendered elsewhere: just upload it
        bot.drive_download(drive, names["final.mp4"], work / "final.mp4")
        if "thumbnail.jpg" in names:
            bot.drive_download(drive, names["thumbnail.jpg"], work / "thumbnail.jpg")
    out("prerendered", "true" if pre else "false")
    (work / "folder.json").write_text(json.dumps({"id": f["id"], "name": f["name"]}))
    ids = [l["id"] for l in st["lines"]]
    out("found", "true")
    out("folder", f["name"].replace(" ", "_"))
    out("shots", json.dumps(ids))


def music(work):
    drive, _ = bot.google_services()
    root = os.environ["DRIVE_FOLDER_ID"]
    mf = bot.drive_child_folder(drive, bot.drive_child_folder(drive, root, "Music"), "Instrumental")
    tracks = [x for x in bot.drive_list(drive, mf) if x["name"].lower().endswith(bot.AUDIO_EXT)]
    if tracks:
        t = random.choice(tracks)
        bot.drive_download(drive, t, work / "music.mp3")
        print("music:", t["name"])


def thumb(work):
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    st = json.loads((work / "story.json").read_text())
    th = st.get("thumbnail", {})
    im = Image.open(work / "thumb_raw.jpg").convert("RGB").resize((1080, 1920), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    fnt = str(HERE.parent / "fonts" / "Poppins-Bold.ttf")

    def line(text, y, color):
        text = str(text).upper()
        size = 150
        while size > 60:
            f = ImageFont.truetype(fnt, size)
            b = d.textbbox((0, 0), text, font=f, stroke_width=14)
            if b[2] - b[0] <= 1000:
                break
            size -= 8
        d.text(((1080 - (b[2] - b[0])) / 2 - b[0], y), text, font=f, fill=color, stroke_width=14, stroke_fill=(0, 0, 0))

    if th.get("top"):
        line(th["top"], 190, (255, 255, 255))
    if th.get("bottom"):
        line(th["bottom"], 370, (255, 214, 10))
    im.save(work / "thumbnail.jpg", quality=92)


def upload(work):
    drive, youtube = bot.google_services()
    pending, published = folders(drive)
    st = json.loads((work / "story.json").read_text())
    folder = json.loads((work / "folder.json").read_text())
    short = {"title": st["title"], "description": st.get("description", ""), "tags": st.get("tags", []),
             "publish_at": st.get("publish_at")}
    vid, when = bot.youtube_upload(youtube, work / "final.mp4", short)
    print("uploaded", vid, "publishAt", when)
    if (work / "thumbnail.jpg").exists():
        bot.youtube_thumbnail(youtube, vid, work / "thumbnail.jpg")
    from googleapiclient.http import MediaFileUpload
    have = {x["name"].lower() for x in bot.drive_list(drive, folder["id"])}
    for name, mime in (("final.mp4", "video/mp4"), ("thumbnail.jpg", "image/jpeg"), ("preview.jpg", "image/jpeg")):
        p = work / name
        if p.exists() and name not in have:
            drive.files().create(body={"name": name, "parents": [folder["id"]]},
                                 media_body=MediaFileUpload(str(p), mimetype=mime, resumable=True),
                                 fields="id", supportsAllDrives=True).execute()
    bot.drive_write_text(drive, folder["id"], "published.txt",
                         f"https://youtube.com/shorts/{vid}\npublish_at {when}\n")
    drive.files().update(fileId=folder["id"], addParents=published, removeParents=pending,
                         supportsAllDrives=True).execute()


def fail(work, msg):
    drive, _ = bot.google_services()
    folder = json.loads((work / "folder.json").read_text())
    bot.drive_write_text(drive, folder["id"], "ERROR.txt", msg)


if __name__ == "__main__":
    cmd, work = sys.argv[1], Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    {"find": find, "music": music, "thumb": thumb, "upload": upload}[cmd](work) if cmd != "fail" else fail(work, sys.argv[3])
