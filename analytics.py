"""Weekly channel report from the YouTube Analytics API -> Drive > analytics_report.txt + analytics.json.

Covers the last 28 days: channel totals, views per day, every video with views, average view
duration, % watched, likes and subscribers gained, split Shorts / long-form, plus traffic sources.
Needs the refresh token to include https://www.googleapis.com/auth/yt-analytics.readonly."""
import datetime as dt
import io
import json
import os
import re

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload


def creds():
    return Credentials(None, refresh_token=os.environ["GOOGLE_REFRESH_TOKEN"],
                       token_uri="https://oauth2.googleapis.com/token",
                       client_id=os.environ["GOOGLE_CLIENT_ID"],
                       client_secret=os.environ["GOOGLE_CLIENT_SECRET"])


def secs(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def rows(resp):
    cols = [h["name"] for h in resp.get("columnHeaders", [])]
    return [dict(zip(cols, r)) for r in resp.get("rows", [])]


def main():
    cr = creds()
    yt = build("youtube", "v3", credentials=cr, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=cr, cache_discovery=False)
    drive = build("drive", "v3", credentials=cr, cache_discovery=False)

    ch = yt.channels().list(part="snippet,statistics,contentDetails", mine=True).execute(num_retries=5)["items"][0]
    end = dt.date.today()
    start = end - dt.timedelta(days=28)
    q = dict(ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat())
    mets = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,subscribersGained,subscribersLost"

    total = rows(ya.reports().query(metrics=mets, **q).execute(num_retries=5))
    daily = rows(ya.reports().query(metrics="views,subscribersGained", dimensions="day", sort="day", **q).execute(num_retries=5))
    per = rows(ya.reports().query(metrics=mets, dimensions="video", sort="-views", maxResults=200, **q).execute(num_retries=5))
    try:
        traffic = rows(ya.reports().query(metrics="views", dimensions="insightTrafficSourceType",
                                          sort="-views", **q).execute(num_retries=5))
    except Exception as e:  # not available for every channel
        traffic = [{"error": str(e)[:200]}]

    # titles, publish dates and durations
    info = {}
    ids = [r["video"] for r in per]
    for i in range(0, len(ids), 50):
        for v in yt.videos().list(part="snippet,contentDetails", id=",".join(ids[i:i + 50])).execute(num_retries=5)["items"]:
            d = secs(v["contentDetails"]["duration"])
            info[v["id"]] = dict(title=v["snippet"]["title"], published=v["snippet"]["publishedAt"][:16],
                                 seconds=d, kind="short" if d <= 180 else "long")
    for r in per:
        r.update(info.get(r["video"], {}))

    lines = [f"Strange Spoon analytics {start} -> {end}",
             f"Channel: {ch['snippet']['title']}  subs={ch['statistics'].get('subscriberCount')}  "
             f"total views={ch['statistics'].get('viewCount')}  videos={ch['statistics'].get('videoCount')}", ""]
    if total:
        t = total[0]
        lines.append("28-day totals: " + ", ".join(f"{k}={v}" for k, v in t.items()))
    for kind in ("short", "long"):
        vs = [r for r in per if r.get("kind") == kind]
        if vs:
            n = len(vs); views = sum(r["views"] for r in vs)
            pct = sum(r["averageViewPercentage"] * r["views"] for r in vs) / max(1, views)
            lines.append(f"{kind}s: {n} videos with views, {views} views, avg {views / n:.0f}/video, "
                         f"weighted % watched {pct:.0f}%")
    lines += ["", "Views per day:"] + [f"  {r['day']}  {r['views']:>6}  +{r['subscribersGained']} subs" for r in daily]
    lines += ["", "Traffic sources:"] + [f"  {r}" for r in traffic]
    lines += ["", "Videos (by views):",
              "  views  avgSec  %watched likes +subs  len  published         title"]
    for r in per:
        lines.append(f"  {r['views']:>5}  {r['averageViewDuration']:>6}  {r['averageViewPercentage']:>7.0f}% "
                     f"{r['likes']:>5} {r['subscribersGained']:>5} {r.get('seconds', 0):>4}s {r.get('published', '?'):>16}  "
                     f"{r.get('title', r['video'])}")
    # Viewer rule ideas: top-liked comments on the 15 most recent videos ("Comment the next rule for the spoon")
    lines += ["", "Viewer comments (rule ideas for the spoon; most liked first):"]
    try:
        recent = sorted(per, key=lambda r: r.get("published", ""), reverse=True)[:15]
        got = []
        for r in recent:
            try:
                res = yt.commentThreads().list(part="snippet", videoId=r["video"], order="relevance",
                                               maxResults=20, textFormat="plainText").execute(num_retries=5)
            except Exception as e:
                if "insufficient" in str(e).lower() or "403" in str(e):
                    raise
                continue
            for it in res.get("items", []):
                c = it["snippet"]["topLevelComment"]["snippet"]
                got.append((c.get("likeCount", 0), c.get("authorDisplayName", "?"),
                            " ".join(c.get("textDisplay", "").split())[:200], r.get("title", r["video"])[:40]))
        got.sort(key=lambda x: -x[0])
        if not got:
            lines.append("  (no comments yet)")
        for likes, who, text, title in got[:30]:
            lines.append(f"  [{likes} likes] {who}: {text}   (on: {title})")
    except Exception as e:
        lines.append(f"  comments not available: {str(e)[:200]}")
    report = "\n".join(lines)
    print(report)

    root = os.environ["DRIVE_FOLDER_ID"]
    data = dict(start=str(start), end=str(end), channel=ch["statistics"], totals=total, daily=daily,
                videos=per, traffic=traffic)
    for name, body, mime in (("analytics_report.txt", report, "text/plain"),
                             ("analytics.json", json.dumps(data, indent=1), "application/json")):
        old = drive.files().list(q=f"'{root}' in parents and name='{name}' and trashed=false",
                                 fields="files(id)").execute(num_retries=5).get("files", [])
        media = MediaIoBaseUpload(io.BytesIO(body.encode()), mimetype=mime)
        if old:
            drive.files().update(fileId=old[0]["id"], media_body=media).execute(num_retries=5)
        else:
            drive.files().create(body={"name": name, "parents": [root]}, media_body=media, fields="id").execute(num_retries=5)


if __name__ == "__main__":
    main()
