#!/usr/bin/env python3
"""
Strange Spoon bot
-----------------
Looks in Google Drive for Shorts that are ready (a folder with short.json + the
generated clips), builds the final vertical video (joined clips, narrator voice,
word-by-word subtitles, hook text on the first frame) and uploads it to YouTube.

Drive layout (inside the folder whose ID is in DRIVE_FOLDER_ID):
    Pending/
        2026-10-10_1/
            short.json      <- written by Claude every morning
            clip1.mp4       <- you drop the Veo / Sora clips here
            clip2.mp4
    Published/              <- finished folders are moved here automatically

A folder that fails gets an ERROR.txt explaining why. Delete ERROR.txt to retry.

Local test (no Google needed):
    python bot.py --local path/to/folder [--fake-voice]
"""
import argparse
import asyncio
import datetime as dt
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONTS_DIR = HERE / "fonts"
FONT_NAME = "Anton"

W, H, FPS = 1080, 1920, 30
# English-only voices: the "Multilingual" ones guess the language per sentence and can switch
# to Spanish on short lines like "No explosion."
VOICE = (os.environ.get("VOICE") or "en-US-BrianNeural").replace("MultilingualNeural", "Neural")
VOICE_RATE = os.environ.get("VOICE_RATE") or "+12%"
VOICE_PITCH = os.environ.get("VOICE_PITCH") or "+2Hz"
SFX_VOLUME = float(os.environ.get("SFX_VOLUME") or "0.35")
MUSIC_GAP = float(os.environ.get("MUSIC_GAP") or "21")  # dB the music sits under the voice
AUDIO_EXT = (".mp3", ".m4a", ".wav", ".ogg", ".aac", ".flac")
CLIP_VOLUME = float(os.environ.get("CLIP_VOLUME", "0.18"))  # Veo sound under the voice
MAX_PER_RUN = int(os.environ.get("MAX_PER_RUN", "3"))
# with no fixed clip count, a folder is ready once its newest clip is this old
WAIT_MINUTES = int(os.environ.get("WAIT_MINUTES", "30"))
CATEGORY_ID = os.environ.get("CATEGORY_ID", "27")  # 27 = Education
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv", ".m4v")


# ----------------------------------------------------------------- utilities
def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd[:4])}...\n{p.stderr[-2000:]}")
    return p.stdout


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


def has_audio(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "a",
               "-show_entries", "stream=index", "-of", "csv=p=0", str(path)])
    return bool(out.strip())


def load_short(text):
    data = json.loads(text.lstrip("﻿").strip())
    if data.get("scenes") and not data.get("narration"):
        data["narration"] = " ".join(sc["say"].strip() for sc in data["scenes"])
    for key in ("title", "narration"):
        if not data.get(key):
            raise ValueError(f"short.json is missing '{key}'")
    data.setdefault("description", "")
    data.setdefault("tags", [])
    data.setdefault("hook", "")
    data.setdefault("clips", 0)  # 0 = any number of clips
    return data


# ------------------------------------------------------------------- voice
async def _edge_tts(text, out_mp3, voice=None):
    import edge_tts
    words = []
    com = edge_tts.Communicate(text, voice or VOICE, rate=VOICE_RATE, pitch=VOICE_PITCH, boundary="WordBoundary")
    with open(out_mp3, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"text": chunk["text"], "start": start,
                              "end": start + chunk["duration"] / 1e7})
    return words


def make_voice(text, out_mp3, fake=False):
    """Returns word timings [{text,start,end}] in seconds."""
    if fake:  # offline test: a soft tone with evenly spaced fake words
        tokens = text.split()
        dur = max(2.0, len(tokens) * 0.36)
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono:d={dur}",
             "-t", str(dur), str(out_mp3)])
        step = dur / len(tokens)
        return [{"text": t, "start": i * step, "end": (i + 1) * step - 0.03}
                for i, t in enumerate(tokens)]
    engine = (os.environ.get("VOICE_ENGINE") or "edge").lower()
    if engine != "kokoro":
        for attempt in range(3):
            # last attempt: the Multilingual twin of the voice, in case the English-only one is unavailable
            voice = VOICE if attempt < 2 else VOICE.replace("Neural", "MultilingualNeural")
            try:
                words = asyncio.run(_edge_tts(text, out_mp3, voice))
                if words:
                    return words
                raise RuntimeError("no audio returned")
            except Exception as e:
                print(f"Edge voice failed (attempt {attempt + 1}/3): {str(e)[:150]}")
                time.sleep(5)
        print("Edge voice is unavailable: using the backup voice (Kokoro).")
    try:
        return _kokoro_tts(text, out_mp3)
    except Exception as e:
        raise VoiceUnavailable(f"No voice engine worked: {e}") from e


class VoiceUnavailable(RuntimeError):
    """Temporary: the folder is retried on the next run instead of getting ERROR.txt."""


def _ensure_kokoro():
    try:
        import kokoro  # noqa: F401
        import soundfile  # noqa: F401
    except ImportError:
        print("Installing the backup voice (first time in this run, ~2 min)...")
        pip = [sys.executable, "-m", "pip", "install", "-q"]
        subprocess.run(pip + ["torch", "--index-url", "https://download.pytorch.org/whl/cpu"], check=True)
        subprocess.run(pip + ["kokoro>=0.9.4", "soundfile"], check=True)


def _kokoro_tts(text, out_mp3):
    """Open-source voice that runs locally (no external service). Returns word timings."""
    _ensure_kokoro()
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    voice = os.environ.get("KOKORO_VOICE") or "am_puck"
    speed = float(os.environ.get("KOKORO_SPEED") or "1.1")
    pipe = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")
    chunks, words, t0 = [], [], 0.0
    for r in pipe(text, voice=voice, speed=speed):
        if r.audio is None:
            continue
        a = r.audio.cpu().numpy() if hasattr(r.audio, "cpu") else np.asarray(r.audio)
        for tok in (getattr(r, "tokens", None) or []):
            t = (tok.text or "").strip()
            if not t:
                continue
            if not re.search(r"\w", t):  # punctuation: glue to the previous word
                if words:
                    words[-1]["text"] += t
                continue
            if tok.start_ts is None or tok.end_ts is None:
                continue
            words.append({"text": t, "start": t0 + tok.start_ts, "end": t0 + tok.end_ts})
        chunks.append(a)
        t0 += len(a) / 24000
    if not chunks:
        raise RuntimeError("the backup voice produced no audio")
    if not words:  # no timestamps: spread the words by length
        toks, pos = text.split(), 0
        total_chars = sum(len(x) for x in toks)
        for x in toks:
            start = pos / total_chars * t0
            pos += len(x)
            words.append({"text": x, "start": start, "end": pos / total_chars * t0})
    wav = str(out_mp3) + ".wav"
    sf.write(wav, np.concatenate(chunks), 24000)
    run(["ffmpeg", "-y", "-i", wav, "-b:a", "192k", str(out_mp3)])
    print(f"Backup voice OK ({voice}, {t0:.1f}s, {len(words)} words)")
    return words


# --------------------------------------------------------------- subtitles
def ass_time(t):
    t = max(0.0, t)
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ass_escape(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


def group_words(words, max_words=3, max_chars=16):
    groups, cur = [], []
    for w in words:
        clean = w["text"].strip()
        if not clean:
            continue
        cand = " ".join(x["text"] for x in cur + [w])
        if cur and (len(cur) >= max_words or len(cand) > max_chars):
            groups.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?,;:]$", clean):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def wrap_hook(text, width=16):
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    return "\\N".join(lines)


def write_ass(path, words, offset, total, hook, sub_margin=560):
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{FONT_NAME},118,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,8,3,2,60,60,{sub_margin},1
Style: Hook,{FONT_NAME},112,&H0000E5FF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,1,0,1,9,4,8,70,70,300,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    if hook:
        lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(1.8)},Hook,,0,0,0,,"
                     f"{{\\fad(0,250)}}{wrap_hook(ass_escape(hook.upper()))}")
    groups = group_words(words)
    for i, g in enumerate(groups):
        start = g[0]["start"] + offset
        end = (groups[i + 1][0]["start"] + offset) if i + 1 < len(groups) else g[-1]["end"] + offset + 0.4
        end = min(end, total)
        text = ass_escape(" ".join(w["text"] for w in g).upper())
        pop = "{\\fscx88\\fscy88\\t(0,90,\\fscx106\\fscy106)\\t(90,160,\\fscx100\\fscy100)}"
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Sub,,0,0,0,,{pop}{text}")
    Path(path).write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


# ------------------------------------------------------------------- video
def build_stickman(short, work, fake_voice=False):
    """Animated stickman video drawn in code (no clips). Returns joined.mp4, voice, words."""
    import stickman
    renderer = stickman
    if short.get("format") == "explainer":
        import explainer as renderer
    short.setdefault("narration", stickman.narration_of(short))
    voice = work / "voice.mp3"
    words = make_voice(short["narration"], voice, fake=fake_voice)
    offset = 0.15
    total = duration(voice) + offset + (2.2 if short.get("format") == "explainer" else 0.9)
    shifted = [dict(w, start=w["start"] + offset, end=w["end"] + offset) for w in words]
    anim, sfx = work / "anim.mp4", work / "sfx.wav"
    renderer.render(short, shifted, total, anim, sfx_wav=sfx)
    joined = work / "joined.mp4"
    run(["ffmpeg", "-y", "-i", str(anim), "-i", str(sfx), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-t", f"{total:.2f}", str(joined)])
    return joined, voice, words


def build_video(short, clip_paths, workdir, out_path, fake_voice=False, music=None):
    if short.get("format") == "milo":  # Milo cartoon Short, drawn by the long-form engine in 9:16
        import shutil
        import longform
        final, secs = longform.build_short(short, Path(workdir) / "milo", music=music)
        import illustrate
        if illustrate.QUOTA["hit"]:
            # some drawings fell back to emoji: wait for tomorrow's allowance unless it is about to go live
            at = short.get("publish_at")
            hours = 99.0
            if at:
                try:
                    hours = (dt.datetime.fromisoformat(at.replace("Z", "+00:00")) -
                             dt.datetime.now(dt.timezone.utc)).total_seconds() / 3600
                except ValueError:
                    pass
            if hours > 3:
                raise VoiceUnavailable("daily drawing allowance used up; this Short waits for it to reset (00:00 UTC)")
        shutil.copy(final, out_path)
        return secs
    work = Path(workdir)
    if short.get("scenes"):
        joined, voice, words = build_stickman(short, work, fake_voice)
        explainer_fmt = short.get("format") == "explainer"
        return _finish(short, work, joined, voice, words, out_path, music,
                       clip_volume=SFX_VOLUME, sub_margin=250, burn_subs=not explainer_fmt)
    # 1) normalise every clip to 1080x1920, 30 fps, stereo audio
    norm = []
    for i, clip in enumerate(clip_paths):
        dst = work / f"n{i}.mp4"
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H},fps={FPS},setsar=1,format=yuv420p")
        cmd = ["ffmpeg", "-y", "-i", str(clip)]
        if has_audio(clip):
            amap = ["-map", "0:v:0", "-map", "0:a:0"]
        else:
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            amap = ["-map", "0:v:0", "-map", "1:a:0", "-shortest"]
        cmd += amap + ["-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                       "-c:a", "aac", "-ar", "48000", "-ac", "2", str(dst)]
        run(cmd)
        norm.append(dst)

    # 2) join clips
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in norm))
    joined = work / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
    video_len = duration(joined)

    # 3) narrator voice, sped up a little if it does not fit the clips
    voice = work / "voice.mp3"
    words = make_voice(short["narration"], voice, fake=fake_voice)
    return _finish(short, work, joined, voice, words, out_path, music)


def _finish(short, work, joined, voice, words, out_path, music, clip_volume=None, sub_margin=560,
            burn_subs=True):
    """Fit the voice to the video, add subtitles, hook, music and render the final mp4."""
    video_len = duration(joined)
    offset = 0.15
    voice_len = duration(voice)
    needed = voice_len + offset + 0.6
    # if the clips are shorter than the voice: first a gentle slow motion (max 1.5x),
    # then speak a little faster (max 1.12x), and only then freeze the last frame
    slow = min(1.5, needed / video_len) if needed > video_len else 1.0
    video_len *= slow
    tempo = min(1.12, needed / video_len) if needed > video_len else 1.0
    for w in words:
        w["start"] /= tempo
        w["end"] /= tempo
    spoken = voice_len / tempo
    # end ~1.5 s after the voice: no long silent tail if the clip is longer
    total = max(min(video_len, spoken + offset + 1.5), spoken + offset + 0.5)
    pad = max(0.0, total - video_len)  # freeze last frame if voice is still longer

    # 4) subtitles + hook
    subs = work / "subs.ass"
    if burn_subs:
        write_ass(subs, words, offset, total, short.get("hook", ""), sub_margin)
    else:  # the renderer already draws captions and the question
        write_ass(subs, [], offset, total, "", sub_margin)

    # 5) final render
    vf = f"setpts={slow:.4f}*PTS," if slow > 1 else ""
    vf += f"tpad=stop_mode=clone:stop_duration={pad:.2f}," if pad > 0 else ""
    vf += f"ass={subs.name}:fontsdir={FONTS_DIR}"
    bg_tempo = f"atempo={1/slow:.4f}," if slow > 1 else ""
    af = (f"[0:a]{bg_tempo}volume={CLIP_VOLUME if clip_volume is None else clip_volume},apad[bg];"
          f"[1:a]atempo={tempo:.4f},adelay={int(offset*1000)}|{int(offset*1000)},"
          f"aresample=48000,aformat=channel_layouts=stereo,"
          f"highpass=f=80,equalizer=f=3500:t=q:w=1:g=3,"
          f"acompressor=threshold=0.08:ratio=4:attack=5:release=120:makeup=2,"
          f"loudnorm=I=-16:TP=-1.5:LRA=7,aresample=48000[vo];"
          )
    inputs = ["-i", joined.name, "-i", voice.name]
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(Path(music).resolve())]
        # the music is levelled to a fixed loudness MUSIC_GAP dB under the voice, whatever the track
        af += (f"[2:a]aresample=48000,aformat=channel_layouts=stereo,"
               f"loudnorm=I={-16 - MUSIC_GAP}:TP=-8:LRA=7,aresample=48000,"
               f"afade=t=in:d=0.8,afade=t=out:st={max(0.0, total-1.5):.2f}:d=1.5[mu];"
               f"[vo]asplit=2[vo1][vo2];"
               f"[mu][vo2]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=400[mud];"
               f"[bg][vo1][mud]amix=inputs=3:duration=longest:normalize=0,"
               f"volume=2dB,alimiter=limit=0.95[a]")
    else:
        af += ("[bg][vo]amix=inputs=2:duration=longest:normalize=0,"
               "volume=2dB,alimiter=limit=0.95[a]")
    p = subprocess.run(
        ["ffmpeg", "-y", *inputs,
         "-filter_complex", f"[0:v]{vf}[v];{af}", "-map", "[v]", "-map", "[a]",
         "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(Path(out_path).resolve())],
        capture_output=True, text=True, cwd=work)
    if p.returncode != 0:
        raise RuntimeError("Final render failed:\n" + p.stderr[-2000:])
    return total


# ------------------------------------------------------------------ google
def google_services():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(
        None,
        refresh_token=os.environ["GOOGLE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
    )
    return (build("drive", "v3", credentials=creds, cache_discovery=False),
            build("youtube", "v3", credentials=creds, cache_discovery=False))


def drive_list(drive, parent, extra=""):
    q = f"'{parent}' in parents and trashed = false" + (f" and {extra}" if extra else "")
    items, token = [], None
    while True:
        r = drive.files().list(q=q, fields="nextPageToken, files(id,name,mimeType,createdTime,modifiedTime)",
                               pageSize=200, pageToken=token,
                               supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
        items += r.get("files", [])
        token = r.get("nextPageToken")
        if not token:
            return items


def drive_child_folder(drive, parent, name):
    for f in drive_list(drive, parent, "mimeType = 'application/vnd.google-apps.folder'"):
        if f["name"] == name:
            return f["id"]
    meta = {"name": name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent]}
    return drive.files().create(body=meta, fields="id", supportsAllDrives=True).execute()["id"]


def drive_download(drive, file, dest):
    from googleapiclient.http import MediaIoBaseDownload
    if file["mimeType"] == "application/vnd.google-apps.document":
        req = drive.files().export_media(fileId=file["id"], mimeType="text/plain")
    else:
        req = drive.files().get_media(fileId=file["id"], supportsAllDrives=True)
    with io.FileIO(dest, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            _, done = dl.next_chunk()


def drive_write_text(drive, parent, name, text):
    from googleapiclient.http import MediaIoBaseUpload
    media = MediaIoBaseUpload(io.BytesIO(text.encode()), mimetype="text/plain")
    drive.files().create(body={"name": name, "parents": [parent]}, media_body=media,
                         fields="id", supportsAllDrives=True).execute()


def youtube_upload(youtube, video_path, short):
    from googleapiclient.http import MediaFileUpload
    desc = short["description"].strip()
    if short.get("scenes") and "twemoji" not in desc.lower():
        desc += "\n\nEmoji graphics: Twemoji (CC-BY 4.0)"
    if "#shorts" not in desc.lower() and short.get("format") != "longform":
        desc += "\n\n#shorts"
    status = {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": True}
    when = short.get("publish_at")
    if when:
        t = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone.utc)
        if t > dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10):
            status["privacyStatus"] = "private"
            status["publishAt"] = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    body = {
        "snippet": {
            "title": short["title"][:100],
            "description": desc[:4900],
            "tags": short.get("tags", [])[:15],
            "categoryId": CATEGORY_ID,
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": status,
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True,
                            chunksize=8 * 1024 * 1024)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"], status.get("publishAt")


def make_thumbnail(video_path, out_jpg):
    """A frame from the first second, while the yellow hook is on screen."""
    run(["ffmpeg", "-y", "-ss", "0.6", "-i", str(video_path), "-frames:v", "1",
         "-q:v", "3", str(out_jpg)])
    return out_jpg


def youtube_thumbnail(youtube, video_id, jpg):
    """Custom thumbnail; needs a phone-verified channel. Never fails the upload."""
    from googleapiclient.http import MediaFileUpload
    try:
        youtube.thumbnails().set(videoId=video_id,
                                 media_body=MediaFileUpload(str(jpg), mimetype="image/jpeg")).execute()
        return True
    except Exception as e:
        print(f"Thumbnail not set (the video is fine): {str(e)[:200]}")
        return False


# -------------------------------------------------------------------- main
def redo_published(drive, youtube, pending, published):
    """A Published folder containing REDO.txt is rebuilt: its YouTube video is deleted and
    the folder goes back to Pending, so the next step renders and uploads it again."""
    for folder in drive_list(drive, published, "mimeType = 'application/vnd.google-apps.folder'"):
        files = drive_list(drive, folder["id"])
        redo = next((f for f in files if f["name"].lower() == "redo.txt"), None)
        if not redo:
            continue
        pub = next((f for f in files if f["name"].lower() == "published.txt"), None)
        try:
            if pub:
                buf = io.BytesIO()
                from googleapiclient.http import MediaIoBaseDownload
                dl = MediaIoBaseDownload(buf, drive.files().get_media(fileId=pub["id"]))
                done_ = False
                while not done_:
                    _, done_ = dl.next_chunk()
                m = re.search(r"(?:shorts/|v=)([\w-]{6,})", buf.getvalue().decode("utf-8", "ignore"))
                if m:
                    try:
                        youtube.videos().delete(id=m.group(1)).execute()
                        print(f"[{folder['name']}] REDO: deleted YouTube video {m.group(1)}")
                    except Exception as e:
                        print(f"[{folder['name']}] REDO: could not delete video ({str(e)[:120]})")
                drive.files().update(fileId=pub["id"], body={"name": "old_published.txt"},
                                     supportsAllDrives=True).execute()
            drive.files().update(fileId=redo["id"], body={"name": "redo_done.txt"},
                                 supportsAllDrives=True).execute()
            drive.files().update(fileId=folder["id"], addParents=pending, removeParents=published,
                                 supportsAllDrives=True).execute()
            print(f"[{folder['name']}] REDO: moved back to Pending")
        except Exception as e:
            print(f"[{folder['name']}] REDO failed: {e}")


def process_drive():
    root = os.environ["DRIVE_FOLDER_ID"]
    drive, youtube = google_services()
    pending = drive_child_folder(drive, root, "Pending")
    published = drive_child_folder(drive, root, "Published")
    music_folder = drive_child_folder(drive, root, "Music")
    # only vocal-free versions (made by music_prep.py into Music/Instrumental)
    music_folder = drive_child_folder(drive, music_folder, "Instrumental")
    tracks = [f for f in drive_list(drive, music_folder)
              if f["mimeType"].startswith("audio/") or f["name"].lower().endswith(AUDIO_EXT)]
    print(f"{len(tracks)} music track(s) available")
    redo_published(drive, youtube, pending, published)

    folders = sorted(drive_list(drive, pending, "mimeType = 'application/vnd.google-apps.folder'"),
                     key=lambda f: f["name"])
    done = 0
    for folder in folders:
        if done >= MAX_PER_RUN:
            print(f"Reached MAX_PER_RUN={MAX_PER_RUN}; the rest waits for the next run.")
            break
        files = drive_list(drive, folder["id"])
        names = {f["name"].lower() for f in files}
        if "error.txt" in names:
            print(f"[{folder['name']}] has ERROR.txt, skipping (delete it to retry)")
            continue
        spec = next((f for f in files if f["name"].lower().startswith("short")), None)
        clips = sorted((f for f in files if f["mimeType"].startswith("video/")
                        or f["name"].lower().endswith(VIDEO_EXT)), key=lambda f: f["name"].lower())
        if not spec:
            print(f"[{folder['name']}] no short.json yet")
            continue
        if "published.txt" in names:  # uploaded but not moved last time
            drive.files().update(fileId=folder["id"], addParents=published,
                                 removeParents=pending, supportsAllDrives=True).execute()
            continue
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            try:
                drive_download(drive, spec, tmp / "short.json")
                short = load_short((tmp / "short.json").read_text(encoding="utf-8"))
                tfile = next((f for f in files if f["name"].lower() == "thumb.json"), None)
                if tfile:  # thumbnail text/emoji override added after the script was written
                    drive_download(drive, tfile, tmp / "thumb.json")
                    short["thumbnail"] = json.loads((tmp / "thumb.json").read_text(encoding="utf-8"))
                need = int(short["clips"])
                if short.get("scenes"):
                    clips, need = [], -1  # animated in code: nothing to wait for
                    print(f"[{folder['name']}] building stickman animation...")
                elif not clips:
                    print(f"[{folder['name']}] waiting for clips")
                    continue
                if need > 0 and len(clips) < need:
                    print(f"[{folder['name']}] waiting for clips ({len(clips)}/{need})")
                    continue
                if need == 0:
                    newest = max(dt.datetime.fromisoformat(
                        max(c.get("createdTime", ""), c.get("modifiedTime", "")).replace("Z", "+00:00"))
                        for c in clips)
                    age = (dt.datetime.now(dt.timezone.utc) - newest).total_seconds() / 60
                    if age < WAIT_MINUTES:
                        print(f"[{folder['name']}] {len(clips)} clip(s); waiting in case more "
                              f"are coming ({age:.0f}/{WAIT_MINUTES} min)")
                        continue
                if clips:
                    print(f"[{folder['name']}] building video from {len(clips)} clips...")
                local = []
                for i, c in enumerate(clips):
                    dst = tmp / f"src{i}{Path(c['name']).suffix or '.mp4'}"
                    drive_download(drive, c, dst)
                    local.append(dst)
                out = tmp / "final.mp4"
                music = None
                if tracks:
                    pick = random.choice(tracks)
                    music = tmp / f"music{Path(pick['name']).suffix or '.mp3'}"
                    drive_download(drive, pick, music)
                    print(f"[{folder['name']}] music: {pick['name']}")
                secs = build_video(short, local, tmp, out, music=music)
                print(f"[{folder['name']}] video ready ({secs:.1f}s), uploading...")
                vid, at = youtube_upload(youtube, out, short)
                card = tmp / "milo" / "thumb.jpg"  # Milo Shorts draw their own hook card
                if youtube_thumbnail(youtube, vid, card if card.exists() else make_thumbnail(out, tmp / "thumb.jpg")):
                    print(f"[{folder['name']}] thumbnail set")
                url = f"https://youtube.com/shorts/{vid}"
                if short.get("format") == "milo":  # keep a copy in Drive to review before it goes live
                    try:
                        from googleapiclient.http import MediaFileUpload
                        for f in files:
                            if f["name"] in ("video.mp4", "preview.jpg", "thumbnail.jpg"):
                                drive.files().delete(fileId=f["id"]).execute()
                        drive.files().create(body={"name": "video.mp4", "parents": [folder["id"]]},
                                             media_body=MediaFileUpload(str(out), mimetype="video/mp4")).execute()
                        if card.exists():
                            drive.files().create(body={"name": "thumbnail.jpg", "parents": [folder["id"]]},
                                                 media_body=MediaFileUpload(str(card), mimetype="image/jpeg")).execute()
                        sheet = tmp / "preview.jpg"  # 8 frames side by side, for a quick look
                        run(["ffmpeg", "-y", "-i", str(out), "-vf",
                             f"fps=8/{max(secs, 1):.2f},scale=270:-1,tile=4x2", "-frames:v", "1", "-q:v", "4", str(sheet)])
                        drive.files().create(body={"name": "preview.jpg", "parents": [folder["id"]]},
                                             media_body=MediaFileUpload(str(sheet), mimetype="image/jpeg")).execute()
                    except Exception as e:
                        print(f"[{folder['name']}] could not copy the video to Drive: {e}")
                drive_write_text(drive, folder["id"], "published.txt",
                                 f"{url}\nScheduled for: {at or 'published immediately'}\n")
                drive.files().update(fileId=folder["id"], addParents=published,
                                     removeParents=pending, supportsAllDrives=True).execute()
                print(f"[{folder['name']}] uploaded: {url} (publish at: {at or 'now'})")
                done += 1
            except VoiceUnavailable as e:
                print(f"[{folder['name']}] {e}. Will retry on the next run.")
                continue
            except Exception as e:
                if any(k in str(e) for k in ("quotaExceeded", "uploadLimitExceeded",
                                             "rateLimitExceeded", "dailyLimitExceeded")):
                    print(f"[{folder['name']}] YouTube daily limit reached. "
                          "Stopping; it will retry automatically on a later run.")
                    break
                traceback.print_exc()
                try:
                    drive_write_text(drive, folder["id"], "ERROR.txt",
                                     f"{dt.datetime.now().isoformat()}\n{e}\n\n"
                                     "Fix the problem and delete this file to retry.")
                except Exception:
                    pass
    print(f"Done. Uploaded {done} short(s).")


def save_run_log(text):
    """Keeps the output of the last runs in Drive > last_run_log.txt (newest first)."""
    try:
        from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload
        drive, _ = google_services()
        root = os.environ["DRIVE_FOLDER_ID"]
        old = next((f for f in drive_list(drive, root) if f["name"] == "last_run_log.txt"), None)
        prev = ""
        if old:
            buf = io.BytesIO()
            dl = MediaIoBaseDownload(buf, drive.files().get_media(fileId=old["id"]))
            done_ = False
            while not done_:
                _, done_ = dl.next_chunk()
            prev = buf.getvalue().decode("utf-8", "ignore")
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        body = (f"===== run {stamp} =====\n{text}\n" + prev)[:60000]
        media = MediaIoBaseUpload(io.BytesIO(body.encode()), mimetype="text/plain")
        if old:
            drive.files().update(fileId=old["id"], media_body=media, supportsAllDrives=True).execute()
        else:
            drive.files().create(body={"name": "last_run_log.txt", "parents": [root]},
                                 media_body=media, fields="id", supportsAllDrives=True).execute()
    except Exception as e:
        print(f"Could not save the run log: {e}")


def process_local(folder, fake_voice):
    folder = Path(folder)
    short = load_short((folder / "short.json").read_text(encoding="utf-8"))
    clips = sorted(p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXT
                   and not p.name.startswith("final"))
    out = folder / "final.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        music = next((p for p in folder.iterdir() if p.suffix.lower() in AUDIO_EXT), None)
        secs = build_video(short, clips, tmp, out, fake_voice=fake_voice, music=music)
    print(f"Wrote {out} ({secs:.1f}s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", help="build final.mp4 from a local folder, no upload")
    ap.add_argument("--fake-voice", action="store_true", help="offline test without the voice service")
    a = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not installed")
    if a.local:
        process_local(a.local, a.fake_voice)
    else:
        log = io.StringIO()

        class _Tee:
            def __init__(self, *streams):
                self.streams = streams

            def write(self, data):
                for st in self.streams:
                    st.write(data)
                return len(data)

            def flush(self):
                for st in self.streams:
                    st.flush()

        sys.stdout = _Tee(sys.__stdout__, log)
        sys.stderr = _Tee(sys.__stderr__, log)
        try:
            process_drive()
        except Exception:
            traceback.print_exc()
            raise
        finally:
            sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
            save_run_log(log.getvalue())
