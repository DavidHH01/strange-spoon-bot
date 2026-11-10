"""Draw a few test props and save them (plus a contact sheet on a dark and a light background) to Drive."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
import illustrate, bot

DESCS = ["side view of a giant blue whale swimming with its huge mouth wide open, the upper jaw lined with a dense curtain of thin white comb-like baleen bristles, a single small eye",
         "side view of a friendly giant blue whale gulping water, mouth open very wide like a cave, white baleen bristles like a broom hanging from its upper jaw, one eye",
         "giant cartoon blue whale in profile with an enormous open mouth full of fine white hair-like baleen plates packed tightly together, one eye, long grooved throat",
         "a small yellow cartoon submarine with round portholes and a propeller",
         "a pale pink ghostly snailfish, a soft tadpole-shaped deep-sea fish with a big head and see-through skin",
         "a big round brass pressure gauge with its needle pushed far into the red zone"]
paths = [illustrate.illustration_png(d) for d in DESCS]
tiles = []
for bg in ((40, 60, 120), (235, 225, 200)):
    row = Image.new("RGB", (300 * len(DESCS), 300), bg)
    for i, p in enumerate(paths):
        if p:
            im = Image.open(p).convert("RGBA"); im.thumbnail((280, 280))
            row.paste(im, (i * 300 + (300 - im.width) // 2, (300 - im.height) // 2), im)
    tiles.append(row)
sheet = Image.new("RGB", (300 * len(DESCS), 600)); sheet.paste(tiles[0], (0, 0)); sheet.paste(tiles[1], (0, 300))
sheet.save("ill_test.jpg", quality=88)
drive, _ = bot.google_services()
from googleapiclient.http import MediaFileUpload
drive.files().create(body={"name": "ill_test.jpg", "parents": [os.environ["DRIVE_FOLDER_ID"]]},
                     media_body=MediaFileUpload("ill_test.jpg", mimetype="image/jpeg")).execute()
for d, p in zip(DESCS, paths):
    if p:
        drive.files().create(body={"name": "ill_" + d.replace(" ", "_")[:40] + ".png", "parents": [os.environ["DRIVE_FOLDER_ID"]]},
                             media_body=MediaFileUpload(p, mimetype="image/png")).execute()
print("ok", [bool(p) for p in paths])
# run Tue Nov 10 08:28:42 UTC 2026
