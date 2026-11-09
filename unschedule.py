"""One-off maintenance: stop scheduled (not yet public) videos from going live, without deleting them.

For every folder in Drive > Published (Shorts) and Long > Published whose name starts with one of
the prefixes in UNSCHEDULE (comma separated, e.g. "2026-11-10_,2026-11-14 "), the YouTube video
named in its published.txt is set to private with no publish date, and the folder is renamed
"replaced <old name>" so the script tasks see the slot as free again. Videos that are already
public are left alone. Everything stays recoverable (YouTube Studio > Content)."""
import datetime as dt
import io
import os
import re

import bot


def main():
    prefixes = [p for p in (os.environ.get("UNSCHEDULE") or "").split(",") if p]
    if not prefixes:
        print("UNSCHEDULE is empty, nothing to do"); return
    drive, youtube = bot.google_services()
    root = os.environ["DRIVE_FOLDER_ID"]
    pubs = [bot.drive_child_folder(drive, root, "Published"),
            bot.drive_child_folder(drive, bot.drive_child_folder(drive, root, "Long"), "Published")]
    now = dt.datetime.now(dt.timezone.utc)
    for pub in pubs:
        for f in bot.drive_list(drive, pub, "mimeType = 'application/vnd.google-apps.folder'"):
            if not any(f["name"].startswith(p) for p in prefixes):
                continue
            files = bot.drive_list(drive, f["id"])
            txt = next((x for x in files if x["name"] == "published.txt"), None)
            if not txt:
                print(f"[{f['name']}] no published.txt, skipped"); continue
            body = drive.files().get_media(fileId=txt["id"]).execute().decode("utf-8", "ignore")
            m = re.search(r"(?:shorts/|v=)([\w-]{11})", body)
            if not m:
                print(f"[{f['name']}] no video id, skipped"); continue
            vid = m.group(1)
            items = youtube.videos().list(part="status", id=vid).execute().get("items", [])
            if not items:
                print(f"[{f['name']}] video {vid} not found")
            else:
                st = items[0]["status"]
                if st.get("privacyStatus") == "public":
                    print(f"[{f['name']}] {vid} is already public, left alone"); continue
                # publishAt null cancels the scheduled release; the video stays private
                for priv in ("private",):
                    youtube.videos().update(part="status", body={"id": vid, "status": {
                        "privacyStatus": priv, "selfDeclaredMadeForKids": False, "publishAt": None}}).execute()
                import time
                time.sleep(3)
                after = youtube.videos().list(part="status", id=vid).execute()["items"][0]["status"]
                print(f"[{f['name']}] {vid}: {st.get('privacyStatus')} {st.get('publishAt')} -> "
                      f"{after.get('privacyStatus')} {after.get('publishAt')}")
            if not f["name"].startswith("replaced "):
                drive.files().update(fileId=f["id"], body={"name": "replaced " + f["name"]}).execute()


if __name__ == "__main__":
    import sys
    log = io.StringIO()
    old = sys.stdout

    class Tee:
        def write(self, d):
            old.write(d); log.write(d); return len(d)

        def flush(self):
            old.flush()
    sys.stdout = Tee()
    try:
        main()
    finally:
        sys.stdout = old
        bot.save_run_log("[UNSCHEDULE]\n" + log.getvalue())
