"""Builds examples/moon_long.json - the first long-form script (reference for the weekly task)."""
import json
from pathlib import Path

S = []
GONE = False  # after the Moon vanishes, night skies have no Moon unless a scene says otherwise


def sc(say, set_, time="night", **kw):
    d = {"say": say, "set": set_, "time": time}
    d.update(kw)
    if GONE and "moon" not in kw:
        d["moon"] = False
    if set_ == "space":
        d.setdefault("space", {})
        if GONE:
            d["space"].setdefault("moon", False)
    S.append(d)


A = lambda id_, x, act="idle", **kw: dict(id=id_, x=x, act=act, **kw)  # noqa: E731
E = lambda emoji, x, y, size=0.14, at=0.1, **kw: dict(emoji=emoji, x=x, y=y, size=size, at=at, **kw)  # noqa: E731
SPARKS = [E("✨", 0.3, 0.16, 0.07, 0.3), E("✨", 0.55, 0.1, 0.09, 0.45), E("✨", 0.76, 0.2, 0.06, 0.6)]

# ------------------------------------------------------------------ intro
sc("This is the Moon. It has circled our planet for about four and a half billion years.", "space",
   camera="push_in", focus=[0.6, 0.45], overlays=[{"type": "tag", "text": "4.5 billion years in orbit", "at": 0.5}])
sc("It lights up our nights, it moves our oceans, and most days we barely think about it.", "space", camera="drift")
sc("Now imagine that tonight, without any warning, it simply... vanished.", "space", camera="push_in",
   focus=[0.7, 0.45], pause=1.2, space={"moon": True, "moon_vanish_at": 0.92}, effects=[{"type": "shake", "at": 0.92}])
GONE = True
sc("No explosion. No debris. Just gone. So what would actually happen to us?", "space", camera="pull_out")
sc("Let's find out, from the very first night to millions of years later.", "space", camera="drift",
   overlays=[{"type": "title", "text": "What if the Moon disappeared?", "sub": "a Strange Spoon deep dive", "at": 0.05}],
   pause=0.8)

# ------------------------------------------------------- the first night
sc("Night one. Somewhere in a quiet street, people are walking home.", "street", "night", camera="pan_right", moon=True,
   actors=[A("A", 0.32, "idle", from_x=-0.1), A("B", 0.55, "talk"), A("C", 0.66, "talk", facing=-1)],
   overlays=[{"type": "tag", "text": "Night 1", "at": 0.1}])
sc("Then someone looks up, and the Moon just isn't there anymore.", "street", "night", camera="tilt_up", pause=2.0,
   actors=[A("A", 0.32, do=[{"at": 0.3, "act": "look_up"}, {"at": 0.8, "act": "point_up"}]),
           A("B", 0.55, "talk", do=[{"at": 0.5, "act": "look_up"}, {"at": 0.9, "act": "shock"}]),
           A("C", 0.66, "talk", facing=-1, do=[{"at": 0.6, "act": "look_up"}, {"at": 1.0, "act": "gasp"}]),
           A("D", 0.8, facing=-1, scale=1.05, do=[{"at": 0.4, "act": "point_up"}])],
   reactions=[{"voice": "en-US-AnaNeural", "text": "Huh?"}, {"voice": "en-GB-RyanNeural", "text": "Where did it go?"},
              {"voice": "en-US-JennyNeural", "text": "No way!"}])
sc("The first thing everyone would notice is the dark.", "street", "night", camera="drift",
   actors=[A("A", 0.32, "look_left"), A("B", 0.55, "shrug"), A("C", 0.66, "scared", facing=-1), A("D", 0.8, "sad", facing=-1, scale=1.05)],
   effects=[{"type": "darken", "to": 0.7, "at": 0.3}])
sc("Moonlight is really sunlight bouncing off the Moon's surface, and a full moon is roughly a hundred times brighter than starlight alone.",
   "street", "night", camera="static", start_dark=0.7,
   actors=[A("A", 0.32, "look_up"), A("B", 0.55, "scared"), A("C", 0.66, "scared", facing=-1)],
   overlays=[{"type": "pill", "title": "Moonless nights are about", "value": "100x darker", "at": 0.45}])
sc("So every night would feel like the darkest night of the month. Forever.", "street", "night", camera="pull_out",
   start_dark=0.75, actors=[A("A", 0.32, "sad"), A("B", 0.55, "sad"), A("C", 0.66, "facepalm", facing=-1)])
sc("Street lights would suddenly matter a lot more, and anyone living far from a city would need a good torch.",
   "forest", "night", camera="drift", actors=[A("F", 0.4, "scared")], props=[E("🔦", 0.52, 0.66, 0.1, 0.3)])
sc("But not everyone would be upset. Astronomers would be thrilled.", "forest", "night", camera="push_in",
   focus=[0.5, 0.55], actors=[A("E", 0.45, "cheer"), A("F", 0.62, "point_up", facing=-1)],
   props=[E("🔭", 0.33, 0.68, 0.16, 0.2)], reactions=[{"voice": "en-US-AnaNeural", "text": "Yes!"}])
sc("With no moonlight washing out the sky, faint galaxies and the Milky Way would shine every single night.", "forest",
   "night", camera="tilt_up", actors=[A("E", 0.45, "look_up"), A("F", 0.62, "look_up", facing=-1)], props=SPARKS)

# ---------------------------------------------------------- animals
sc("Animals would notice too. Many of them live by the rhythm of the Moon.", "forest", "night", camera="drift",
   props=[E("🦉", 0.3, 0.42, 0.14, 0.2), E("🐺", 0.7, 0.62, 0.14, 0.4)])
sc("Dung beetles, for example, can use moonlight to roll their dung balls in a perfectly straight line.", "desert",
   "night", camera="push_in", focus=[0.45, 0.75],
   props=[E("🪲", 0.42, 0.8, 0.12, 0.2, move_to=[0.6, 0.8], move_at=0.35, move_dur=2.5)],
   overlays=[{"type": "tag", "text": "A moonlight compass", "at": 0.4}])
sc("Without it, they'd have to steer by the much fainter glow of the Milky Way.", "desert", "night", camera="drift",
   props=SPARKS + [E("🪲", 0.6, 0.8, 0.12, 0.0, move_to=[0.48, 0.82], move_at=0.3, move_dur=2.0)])
sc("Baby sea turtles hatch at night and crawl toward the brightest horizon, which is usually the moonlit sea.",
   "beach", "night", camera="push_in", focus=[0.5, 0.8],
   props=[E("🐢", 0.3, 0.88, 0.08, 0.1, move_to=[0.45, 0.8], move_at=0.3, move_dur=3.0),
          E("🐢", 0.42, 0.9, 0.07, 0.25, move_to=[0.55, 0.82], move_at=0.4, move_dur=3.0)])
sc("On darker nights, more of them could get confused by lights on land.", "beach", "night", camera="drift",
   props=[E("🐢", 0.5, 0.88, 0.08, 0.1, move_to=[0.3, 0.92], move_at=0.3, move_dur=2.5), E("💡", 0.15, 0.55, 0.1, 0.3)])
sc("And predators and prey that time their hunting to moonlight would have to change their habits.", "forest", "night",
   camera="pan_left", props=[E("🦉", 0.62, 0.36, 0.14, 0.1), E("🐭", 0.42, 0.8, 0.08, 0.3, move_to=[0.2, 0.82], move_at=0.6)])

# ------------------------------------------------------- the next morning
sc("Now, morning. And this is where things get serious, because the Moon moves the oceans.", "beach", "day",
   camera="pull_out", actors=[A("F", 0.36, "idle")], overlays=[{"type": "tag", "text": "The next morning", "at": 0.05}])
sc("Its gravity pulls on Earth's water, raising a bulge of ocean on the side facing it, and another on the far side.",
   "space", camera="drift", space={"moon": True}, moon=True)
sc("As Earth spins through those two bulges every day, most coasts get two high tides and two low tides.", "space",
   camera="push_in", space={"moon": True}, moon=True, focus=[0.45, 0.5],
   overlays=[{"type": "tag", "text": "Two high tides a day", "at": 0.4}])
sc("The Sun makes tides too, but its pull on the oceans is less than half as strong as the Moon's.", "board", "day",
   camera="static", actors=[A("A", 0.82, "explain", facing=-1)],
   overlays=[{"type": "bars", "title": "Tide-raising force", "items": [{"label": "Moon", "value": 100, "text": "100%"},
                                                                     {"label": "Sun", "value": 46, "text": "46%"}], "at": 0.25}])
sc("So without the Moon, our tides would shrink to about a third of their size.", "beach", "day", camera="static",
   tide={"from": 1.0, "to": 0.32, "at": 0.3, "dur": 3.0},
   actors=[A("F", 0.36, do=[{"at": 0.3, "act": "gasp"}, {"at": 0.75, "act": "walk_to", "x": 0.45}])],
   overlays=[{"type": "counter", "title": "High tide without the Moon", "from": 100, "to": 32, "suffix": "%", "at": 0.25, "dur": 3.0}])
sc("We'd also lose spring tides, the extra high tides that come when the Sun and Moon line up.", "beach", "sunset",
   camera="drift", tide={"from": 0.32, "to": 0.32}, actors=[A("F", 0.45, "shrug")])
sc("Tide pools full of crabs, starfish and mussels would dry out and shrink.", "beach", "day", camera="push_in",
   focus=[0.45, 0.8], tide={"from": 0.32, "to": 0.32},
   props=[E("🦀", 0.3, 0.85, 0.1, 0.1), E("⭐", 0.5, 0.88, 0.08, 0.3), E("🐚", 0.66, 0.86, 0.08, 0.5)])
sc("Some scientists even think tide pools may have helped early life get started, by washing chemicals in and out.",
   "lab", "day", camera="static", actors=[A("E", 0.3, "explain"), A("C", 0.7, "think", facing=-1)],
   props=[E("🧪", 0.5, 0.3, 0.12, 0.3), E("🦠", 0.6, 0.22, 0.08, 0.5)])
sc("Tides also help stir the deep ocean, mixing heat and nutrients around the planet.", "underwater", "day",
   camera="pan_right", props=[E("🌀", 0.5, 0.4, 0.14, 0.2)])
sc("Even some corals release their eggs all at once, timed by the light of the Moon.", "underwater", "day",
   camera="push_in", focus=[0.5, 0.65], props=[E("🪸", 0.35, 0.82, 0.16, 0.1), E("🪸", 0.65, 0.84, 0.13, 0.2),
                                               E("🐠", 0.2, 0.4, 0.09, 0.3, move_to=[0.8, 0.45], move_at=0.3, move_dur=4.0)])
sc("Without that monthly signal, those mass spawnings could fall out of sync.", "underwater", "day", camera="drift",
   props=[E("🪸", 0.5, 0.82, 0.18, 0.1), E("❓", 0.5, 0.45, 0.12, 0.5)])

# ----------------------------------------------------------- months later
sc("A few months later, other things start to feel strange.", "room", "night", camera="pan_right",
   actors=[A("B", 0.42, "think")], overlays=[{"type": "tag", "text": "Months later", "at": 0.05}])
sc("The word month comes from the Moon. Its cycle of phases, about twenty nine and a half days, shaped our calendars.",
   "board", "day", camera="static", actors=[A("A", 0.82, "explain", facing=-1)],
   props=[E("🌑", 0.3, 0.3, 0.1, 0.2), E("🌓", 0.42, 0.3, 0.1, 0.35), E("🌕", 0.54, 0.3, 0.1, 0.5), E("🌗", 0.66, 0.3, 0.1, 0.65)],
   overlays=[{"type": "pill", "title": "One lunar cycle", "value": "29.5 days", "y": 0.5, "at": 0.55}])
sc("Many festivals around the world are still timed by the Moon's phases, and they would all need new rules.",
   "street", "sunset", camera="drift", actors=[A("C", 0.4, "think"), A("D", 0.58, "shrug", facing=-1)],
   props=[E("🏮", 0.3, 0.3, 0.1, 0.2), E("🎆", 0.7, 0.25, 0.12, 0.4)])
sc("And there would never be another eclipse. Not a solar one, not a lunar one. Ever.", "space", camera="drift",
   space={"sun": True}, overlays=[{"type": "tag", "text": "No more eclipses", "at": 0.4}])
sc("Total solar eclipses happen thanks to a cosmic coincidence. The Sun is about four hundred times wider than the Moon, but also about four hundred times farther away.",
   "board", "day", camera="static", actors=[A("A", 0.82, "explain", facing=-1)],
   props=[E("☀️", 0.32, 0.4, 0.22, 0.2), E("🌑", 0.62, 0.4, 0.07, 0.45)],
   overlays=[{"type": "pill", "title": "Sun vs Moon", "value": "400x wider, 400x farther", "y": 0.62, "at": 0.55}])
sc("That's why, from Earth, they look almost exactly the same size. Without the Moon, that show is over.",
   "street", "day", camera="tilt_up", actors=[A("B", 0.45, "look_up"), A("C", 0.6, "sad", facing=-1)],
   props=[E("🕶️", 0.45, 0.6, 0.06, 0.2)])

# ------------------------------------------------------ millions of years
sc("Now let's jump far ahead. Millions of years.", "space", camera="push_in",
   overlays=[{"type": "title", "text": "Millions of years later", "at": 0.05}])
sc("Right now, the Moon is slowly drifting away from us, about three point eight centimetres every year.", "space",
   camera="drift", moon=True, space={"moon": True},
   overlays=[{"type": "pill", "title": "The Moon drifts away", "value": "3.8 cm / year", "at": 0.45}])
sc("We know that because Apollo astronauts left mirrors on the Moon, and scientists still bounce lasers off them.",
   "lab", "night", camera="push_in", focus=[0.5, 0.45], actors=[A("E", 0.3, "point"), A("F", 0.7, "cheer", facing=-1)],
   props=[E("🔦", 0.4, 0.45, 0.1, 0.2), E("🪞", 0.62, 0.3, 0.1, 0.45)])
sc("At the same time, the Moon's pull has been braking Earth's spin. Our days get longer by roughly two milliseconds every century.",
   "board", "day", camera="static", actors=[A("A", 0.82, "explain", facing=-1)], props=[E("🕰️", 0.45, 0.42, 0.18, 0.2)],
   overlays=[{"type": "pill", "title": "Days get longer by", "value": "~2 ms / century", "y": 0.62, "at": 0.5}])
sc("Around six hundred million years ago, a day lasted only about twenty two hours.", "board", "day", camera="static",
   actors=[A("A", 0.82, "point", facing=-1)],
   overlays=[{"type": "bars", "title": "Length of a day", "items": [{"label": "620 million yrs ago", "value": 22, "text": "~22 h"},
                                                                  {"label": "Today", "value": 24, "text": "24 h"}], "at": 0.2}])
sc("Without the Moon, most of that braking would stop, so our days would stay roughly as long as they are now.", "space",
   camera="drift")
sc("The bigger question is Earth's tilt. Right now our planet leans about twenty three and a half degrees, and that tilt gives us our seasons.",
   "space", camera="push_in", space={"sun": True}, focus=[0.45, 0.5],
   overlays=[{"type": "pill", "title": "Earth's tilt today", "value": "23.4°", "at": 0.35}])
sc("The Moon helps keep that tilt steady. Without it, the tilt could drift a lot more over millions of years.", "space",
   camera="drift", space={"sun": True})
sc("Scientists still debate how much. Some models show wild swings, others only modest ones.", "lab", "day",
   camera="static", actors=[A("E", 0.3, "think"), A("C", 0.7, "explain", facing=-1)])
sc("But bigger swings in tilt would mean harsher seasons: scorching summers and brutal winters.", "desert", "day",
   camera="pan_right", props=[E("🔥", 0.35, 0.35, 0.14, 0.2), E("❄️", 0.68, 0.35, 0.14, 0.5)])
sc("Over very long times, that could reshape climates, ice ages, and maybe the path of life itself.", "forest", "day",
   camera="pull_out", props=[E("🧊", 0.35, 0.5, 0.12, 0.2), E("🌿", 0.62, 0.55, 0.12, 0.4)])

# ------------------------------------------------------------------ outro
sc("So the Moon isn't just a night light. It shapes our tides, our nights, our calendars, and maybe even our climate.",
   "street", "night", camera="tilt_up", moon=True,
   actors=[A("A", 0.32, "look_up"), A("B", 0.55, "smile"), A("C", 0.66, "look_up", facing=-1)])
sc("Next time you see it up there, maybe give it a little wave.", "street", "night", camera="pull_out", moon=True,
   actors=[A("A", 0.32, "wave"), A("B", 0.55, "wave"), A("C", 0.66, "cheer", facing=-1), A("D", 0.8, "wave", facing=-1, scale=1.05)])
sc("Which change do you think we'd notice first? Tell me in the comments.", "space", camera="pull_out",
   moon=True, space={"moon": True}, pause=1.5)

spec = {
    "format": "longform",
    "title": "What If the Moon Disappeared Tonight?",
    "description": (
        "What would really happen if the Moon vanished tonight? From pitch-black nights to shrinking tides, "
        "confused animals, no more eclipses and a wobbling planet, here's what science says, from the first night "
        "to millions of years later.\n\n"
        "Key facts:\n"
        "- The Moon formed about 4.5 billion years ago.\n"
        "- Full moonlight is roughly 100x brighter than starlight alone.\n"
        "- The Sun's tide-raising force is about 46% of the Moon's, so moon-less tides would be about a third as big.\n"
        "- A lunar (synodic) month lasts about 29.5 days.\n"
        "- The Sun is ~400x wider than the Moon and ~400x farther away.\n"
        "- The Moon recedes ~3.8 cm per year (Apollo laser-ranging retroreflectors).\n"
        "- Tidal braking lengthens Earth's day by roughly 2 ms per century; ~620 million years ago a day lasted "
        "about 22 hours (Williams, 2000).\n"
        "- Earth's tilt is about 23.4°. How much a moon-less Earth's tilt would vary is still debated "
        "(Laskar et al. 1993; Lissauer et al. 2012).\n\n"
        "Sources: NASA Science (Moon, eclipses, laser ranging), NOAA (tides), Lund University (dung beetle "
        "navigation), Sea Turtle Conservancy (hatchling orientation), AIMS (coral spawning).\n\n"
        "#space #moon #science #whatif #astronomy"),
    "tags": ["what if the moon disappeared", "moon", "space", "science", "tides", "astronomy", "earth", "what if",
             "animated explainer", "documentary"],
    "publish_at": "2026-11-07T17:00:00+01:00",
    "thumbnail": {"line1": "The Moon", "line2": "Vanished?!", "set": "space", "missing": True,
                  "space": {"moon": False}, "expression": "gasp", "actor": "A"},
    "scenes": S,
}
out = Path(__file__).with_suffix(".json")
out.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
words = sum(len(s["say"].split()) for s in S)
print(f"{len(S)} scenes, {words} words, ~{words / 2.75 / 60:.1f} min of speech")
