# Anime story format (active channel style since 2026-12-30)

One `story.json` per video in Drive `Blocky/Pending/<YYYY-MM-DD slug>/`. Full working example: `anime/stories/lies.json`
("My spoon made every lie come true"), the video David approved. Match its rhythm, never its plot.

**Always run** `pip install pillow numpy` then `python anime/validate.py story.json sheet.jpg`, LOOK at sheet.jpg
(3 frames per line, left to right) and fix faces cut off, characters overlapping, empty shots, action that does not show what the line says.

## Top level
`style`: "anime" (required) · `title` (max 70) · `publish_at` ("2026-12-31T18:00:00+01:00") · `description` · `tags` ·
`mood`: funny | sad | eerie | epic (chooses the music) · `thumbnail`: {"line": N, "at": 0.7, "top": "2-3 WORDS", "bottom": "2-3 WORDS"} (most spectacular shot; at = moment 0-1) ·
`cast` (optional new characters): {"bully": {"base": "kid", "hc": "1f1a1a", "tc": "6a994e", "top": "shirt", "hat": "cap", "bw": 1.2}}
 - base: kid lily mom dad teacher grandma · hc hair colour · tc clothes colour · pants colour · top hoodie|shirt|dress|suit · hair spiky|pigtails|long|short|bun|granny · hat cap|chef|police|crown (hatc = cap colour) · bw width · leg extra height (kids 0, adults 120-150) · glasses colour

`lines`: 12-18 lines, 110-170 words, ids 1..N. Each: {"id", "text", "pause" (silence after it, 0.05-0.4; 0.3+ after a punchline), "sfx": [{"word", "type"}], "shot"}.
sfx types: pop popbig rise sting ding whoosh thud; `word` = the word of the line (lowercase) where it sounds.

## Shot
{"set", "time": "night" (optional), "items": [...], "cam": [...], "fx": [...]}

**set**: street park kitchen classroom bedroom living_room shop. Canvas is 1080 wide x 1920 tall. Floor starts at y=1330; feet go at y 1690-1800.

**items** are drawn in order (last = in front).
Character: {"who", "x", "y" (feet), "size", "expr", "arm", "arm2", "tilt", "spoon": true, "talk": true, "look": [dx, dy], "run": true, "fly": true, "to": {"x","y","size","tilt"}, "dur"}
 - size: .82 for two people in a shot (x 270-300 and 780-800), .95 alone (x 540), .5 background. A person at size 1 is ~1290 px tall.
 - expr: happy excited shock laugh scared angry sad smug. CHANGE IT EVERY LINE; exaggerate.
 - arm (screen left) / arm2 (screen right): down up hip cheek fist belly point limp. `spoon: true` puts the glowing spoon in the right hand (`dead`: 0-1 = moment it loses its magic).
 - talk: only when somebody other than the kid is speaking; otherwise the kid's mouth moves with the narration.
 - to + dur: movement. dur 1 = the whole line; dur under .5 = seconds, snappy with a bounce (use for sudden growth or arrivals). run needs a `to` x; fly = floating, feet dangling.
Cat: {"prop": "cat", "x", "y", "size" (.34 kitten, 1.3 giant), "mouth": eat|shock|meow, "paper": true | "house": true (what it eats), "to", "dur"} (~900 px at size 1)
Prop: {"prop", "x", "y" (bottom), "size", "color" (hex), "tilt", "spin" (deg/s), "float": true, "bounce": true, "to", "dur"}; ~200 px at size 1, so a giant one is size 4-6
 - ball apple cookie cake donut pizza icecream egg coin money gift book phone balloon star heart rock box house paper table plant car rocket ghost snowman bird fish dog (dog ~420 px)

**cam**: list of [start 0-1, zoom, x, y, zoom at end, x, y]. Zoom 1 = whole canvas, .5 = close-up. Two entries = a cut inside the line (use it in lines over 1.8 s).
 - Two people: [0,.95,540,1080,.9,540,1090]. Alone, medium: [0,.72,540,1100,.66,540,1060]. Close-up of someone at size .82: zoom .5 and y = feet - 660. At .95: zoom .46, y = feet - 780.
 - Captions sit at 77 % of the height: keep faces and the key action above 70 %.

**fx**: lines (manga speed lines) shake dust debris (ceiling breaks; dad-size character through it) wind zap (ray from the spoon; `"zap": [x0,y0,x1,y1]` in the shot) poof (`"poof_at": [x,y]`) confetti hearts rain:<prop> (any prop falling from the sky)

## Story rules
- THE STRANGE SPOON: the kid's magic spoon changes ONE rule of the world. Line 1 says it in under 12 words, kid + spoon on screen, strong face.
- 3 escalating examples with different characters and sets, each a VISUAL gag you can draw with the list above. Then it gets out of hand, a clever fix, a twist, and a last line that asks viewers for something concrete ("What lie would fix this?").
- Show, do not tell: if the line says it, the shot must show it. At least 5 sets or framings, and something big (giant, raining, flying, growing) every 2-3 lines.
- Never "In this town...", never a mayor / rich villain / factory, never repeat a rule, gag or ending from the last 14 days.
- Kid-safe, no real people, no brands.
- Need a prop or effect that does not exist? Rewrite the gag with what exists; note the wish in notes.
