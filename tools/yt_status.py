"""Print the status of the channel's latest uploads (privacy, publishAt, processing, views)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot

_, yt = bot.google_services()
ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
ids = [i["contentDetails"]["videoId"] for i in
       yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=40).execute()["items"]]
vs = yt.videos().list(part="snippet,status,statistics,contentDetails", id=",".join(ids)).execute()["items"]
for v in sorted(vs, key=lambda v: v["snippet"]["publishedAt"], reverse=True):
    s, st = v["status"], v.get("statistics", {})
    print(f'{v["id"]}  {v["snippet"]["publishedAt"][:16]}  {s["privacyStatus"]:8} pubAt={s.get("publishAt","-")[:16]:16} '
          f'up={s.get("uploadStatus")} rej={s.get("rejectionReason","-")} kids={s.get("madeForKids")} '
          f'ai={s.get("containsSyntheticMedia")} dur={v["contentDetails"]["duration"]:8} views={st.get("viewCount")} '
          f'| {v["snippet"]["title"][:60]}')
