"""One-off: turn an emoji long.json into the drawn version (props get "draw", tiny-Milo scenes get painted
ant's-eye backdrops) and mark the folder PREDRAW.txt so predraw.py fills the drawings over the next nights.
Usage: python tools/upgrade_long.py <drive folder id>"""
import io, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot
from googleapiclient.http import MediaIoBaseUpload

DRAW = {
    "🍪": "a round golden chocolate chip cookie with a bite taken out of it",
    "🐜": "side view of a shiny red-brown cartoon ant with six legs and two curved antennae, a single eye",
    "🧦": "a colorful striped knitted winter sock, cartoon object",
    "🐈": "side view of a big fluffy orange tabby cat walking, a single eye",
    "💪": "a strong cartoon arm flexing a big round bicep",
    "⚖️": "a golden balance scale with two hanging pans",
    "🍃": "a bright green leaf with a light vein down the middle",
    "⚽": "a classic black and white soccer ball",
    "🪨": "a big grey boulder with cracks and a few small pebbles",
    "🍂": "a curled orange autumn leaf",
    "🪂": "a colourful striped parachute with strings",
    "🐁": "side view of a small grey mouse with pink ears and a long tail, a single eye",
    "🌿": "a tall bright green blade of grass curving at the top",
    "🐦": "side view of a small blue songbird perched, a single eye",
    "🦌": "side view of a brown deer with antlers standing in a meadow pose, a single eye",
    "👃": "a big cartoon nose sniffing with little scent swirls",
    "💧": "a big shiny clear blue water droplet with a white highlight",
    "🦟": "side view of a thin grey mosquito with long legs and see-through wings",
    "🧍": "a simple standing cartoon person silhouette in grey",
    "🐭": "side view of a small grey mouse with pink ears and a long tail, a single eye",
    "🔥": "a bright cartoon flame in orange and yellow",
    "❄️": "a sparkling icy blue snowflake",
    "🧀": "a wedge of yellow cheese with round holes",
    "💤": "a soft white sleepy cloud puff",
    "🧠": "a pink cartoon brain with soft folds",
}
BACKDROP = {
    "room": "a giant bedroom seen from the floor at ant height, huge wooden table legs and a sofa towering like skyscrapers, warm daylight",
    "forest": "a giant grass jungle seen from ant height, enormous green grass blades like towering trees, dew drops and soft sunlight",
    "street": "a sidewalk seen from ant height, huge grains of sand and pebbles like boulders, a giant grey curb wall, blue sky",
    "desert": "a sidewalk seen from ant height, huge grains of sand and pebbles like boulders, a giant grey curb wall, blue sky",
    "underwater": "inside a rain puddle seen from ant height, clear water with a shiny wavy surface above and smooth pebbles below",
}
NIGHT = {"room": "a giant bedroom at night seen from the floor at ant height, huge furniture towering like skyscrapers, soft blue moonlight from a window"}

folder = sys.argv[1]
drive, _ = bot.google_services()
files = bot.drive_list(drive, folder)
if any(f["name"] == "old_long.json" for f in files):
    print("already upgraded"); sys.exit(0)
src = next(f for f in files if f["name"] == "long.json")
spec = json.loads(drive.files().get_media(fileId=src["id"]).execute().decode("utf-8"))
n_bd = 0
for sc in spec["scenes"]:
    for pr in sc.get("props", []):
        e = pr.get("emoji")
        if e in DRAW:
            pr["draw"] = DRAW[e]
    tiny = any(a.get("id") == "M" and a.get("scale", 1.35) <= 0.5 for a in sc.get("actors", [])) or \
        (sc.get("set") == "underwater")
    if tiny and sc.get("set") in BACKDROP:
        desc = (NIGHT.get(sc["set"]) if sc.get("time") == "night" else None) or BACKDROP[sc["set"]]
        sc["backdrop"] = {"draw": desc}
        sc["ground"] = 0.86
        n_bd += 1
        for a in sc.get("actors", []):
            if a.get("id") == "M" and a.get("scale", 1.35) <= 0.5:
                a["scale"] = 1.15     # the world is drawn giant now, so Milo can be normal-sized on screen
        for pr in sc.get("props", []):  # ant's-eye world: everything around him is huge
            if pr.get("size", 0.1) < 0.2 and pr.get("emoji") in ("🐜", "💧", "🍪", "⚽", "🍃", "🍂"):
                pr["size"] = round(min(0.45, pr["size"] * 2.6), 2)
th = spec.setdefault("thumbnail", {})
th["draw"] = DRAW["🐜"]
drive.files().update(fileId=src["id"], body={"name": "old_long.json"}).execute()
drive.files().create(body={"name": "long.json", "parents": [folder]},
                     media_body=MediaIoBaseUpload(io.BytesIO(json.dumps(spec, ensure_ascii=False).encode()),
                                                  mimetype="application/json")).execute()
bot.drive_write_text(drive, folder, "PREDRAW.txt", "draw every prop/backdrop over the next nights, then REDO")
uniq = {pr["draw"] for sc in spec["scenes"] for pr in sc.get("props", []) if pr.get("draw")}
uniq |= {sc["backdrop"]["draw"] for sc in spec["scenes"] if sc.get("backdrop")}
print(f"upgraded: {n_bd} backdrop scenes, {len(uniq)} distinct drawings needed")
