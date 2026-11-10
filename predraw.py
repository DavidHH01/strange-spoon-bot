"""Nightly, right after the free drawing allowance resets: draw (into the Drive library) every illustration
that long videos marked PREDRAW.txt will need, as far as the allowance goes. When a video has all its
drawings, PREDRAW.txt becomes REDO.txt so the long-form job re-renders it with the drawings."""
import json
import os

import bot
import illustrate


def needs(spec):
    out = []
    th = spec.get("thumbnail") or {}
    if th.get("draw"):
        out.append(("prop", th["draw"]))
    for sc in spec.get("scenes", []):
        if (sc.get("backdrop") or {}).get("draw"):
            out.append(("bg", sc["backdrop"]["draw"]))
        for pr in sc.get("props", []):
            if pr.get("draw"):
                out.append(("prop", pr["draw"]))
    seen, uniq = set(), []
    for k in out:
        if k not in seen:
            seen.add(k); uniq.append(k)
    return uniq


MAX_NEW = int(os.environ.get("PREDRAW_MAX", "22"))  # leave part of the daily allowance for Shorts fixes


def main():
    root = os.environ["DRIVE_FOLDER_ID"]
    drive, _ = bot.google_services()
    long_root = bot.drive_child_folder(drive, root, "Long")
    for parent in ("Pending", "Published"):
        pf = bot.drive_child_folder(drive, long_root, parent)
        for folder in sorted(bot.drive_list(drive, pf, "mimeType = 'application/vnd.google-apps.folder'"),
                             key=lambda f: f["name"]):
            files = bot.drive_list(drive, folder["id"])
            mark = next((f for f in files if f["name"] == "PREDRAW.txt"), None)
            spec_f = next((f for f in files if f["name"] == "long.json"), None)
            if not (mark and spec_f):
                continue
            spec = json.loads(drive.files().get_media(fileId=spec_f["id"]).execute().decode("utf-8"))
            todo = needs(spec)
            ok = 0
            for kind, desc in todo:
                if illustrate.QUOTA["hit"] or illustrate.STATS["new"] >= MAX_NEW:
                    break
                got = illustrate.backdrop(desc) if kind == "bg" else illustrate.illustration_png(desc)
                ok += got is not None
            print(f"[{folder['name']}] {ok}/{len(todo)} drawings ready")
            if ok == len(todo):
                new = "REDO.txt" if parent == "Published" else "predraw_done.txt"
                drive.files().update(fileId=mark["id"], body={"name": new}).execute()
                print(f"[{folder['name']}] all drawings ready: {new} (the long-form job renders it next)")
            if illustrate.QUOTA["hit"] or illustrate.STATS["new"] >= MAX_NEW:
                print(f"{illustrate.STATS['new']} new drawings tonight; continuing tomorrow")
                return


if __name__ == "__main__":
    main()
