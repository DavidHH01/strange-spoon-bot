# story.json — format of the daily blocky story

One file per video, in Drive `Blocky/Pending/<YYYY-MM-DD slug>/story.json`. The bot narrates it (Kokoro, voice
`am_puck`), renders every line as one 3D shot of blocky characters, adds word-by-word captions, music and sound
effects, and uploads it to YouTube scheduled at `publish_at`. Full example: `blocky/examples/laugh_dollar.json`.

```json
{
 "title": "max 70 chars, no emoji, curiosity hook",
 "description": "2-3 lines + 4-6 hashtags incl. #shorts",
 "tags": ["story", "animation", "..."],
 "publish_at": "2026-12-01T18:00:00+01:00",
 "voice": "am_puck",
 "cast": {"kid": {"preset": "kid"}, "max": {"preset": "bully"}, "lily": {"shirt": "ff4fa3", "pants": "ffffff",
          "hair": "c68642", "hair_style": "long", "skin": "f6c99b", "bow": "ff006e"}},
 "thumbnail": {"line": 11, "at": 0.85, "top": "EVERY LAUGH", "bottom": "= $1?!"},
 "lines": [ {"id": 1, "text": "narration of this shot", "shot": { ... }}, ... ]
}
```

* **Opening (what the viral story Shorts do)**: line 1 states the impossible rule in UNDER 12 words, in our
  own words (do NOT copy the "In this town..." opener other channels use), and shot 1 is a MEDIUM
  shot of the kid on screen from the first frame, reacting with a strong expression. No intro, no context first.
* **Structure** (5 beats): the rule → life under the rule (2-3 quick examples) → "...except me" (why the kid is
  different) → the problem it causes → a twist that ECHOES OR FLIPS the opening line, so the end loops into the start.
  Last line: a twist or cliffhanger that makes people comment ("...and tomorrow is MY turn.").
* **THE STRANGE SPOON (channel signature, every video)**: the kid owns a magic spoon (prop type `spoon`: silver,
  glowing purple, sparkles). Each story starts because the spoon changes ONE rule of the world (the kid stirs
  something with it, drops it, licks it, points it...). Line 1 states the new rule. The spoon must appear in
  shot 1 and in the payoff. Last line ends with the kid asking viewers for the next rule, varied wording, e.g.
  "Tell the spoon what to change next." When a rule comes from a viewer comment, say so in the description
  ("Rule suggested by @name").
* **Cold open** is OFF by default (it lowered retention). `"cold_open": true` starts the video on `hook_line`.
* **Fast editing**: shots of 1.9 s or more are cut automatically into 2-4 framings (~1.8 s each). Put
  `"cuts": false` in a shot's camera to keep one framing.
* `lines`: 12-16 lines, 120-160 words in total (~40-50 s; the voice now runs at speed 1.2, ~3.5 words/s).
  One line = one shot (1.5-4 s), short punchy sentences, no filler. ids 1..N in order.
* Vary the TONE, not only the topic: funny, heartfelt/sad-sweet, eerie/mystery, epic. Never reuse a rule,
  villain or ending from the last 2 weeks (YouTube does not monetize templated, repetitive stories).
* The narrator is the kid protagonist ("kid", orange hoodie with a spoon = the channel mascot) talking in first person.

## cast
Presets: `kid` (protagonist), `girl`, `dad`, `mom`, `grandma`, `grandpa`, `mayor` (suit, top hat, moustache), `rich`
(gold suit, top hat), `teacher`, `cop`, `chef`, `bully`, `friend`. Custom: `shirt`, `pants`, `hair`, `skin`, `shoes`,
`tie` (hex colours), `hair_style` (spiky|short|long|bald), `hat` (top|cap|chef), `bow`, `glasses`, `height` (1.0 kid,
1.2-1.35 adults), `scale`. Any unknown name gets random clothes.

## shot
```json
{"set": "street", "time": "day", "set_opts": {"banner": "NEW PARK!", "crowd": 16},
 "speaker": "kid",
 "actors": [{"who": "kid", "x": -0.2, "d": 0.3, "expr": "happy", "face": "cam", "zone": "", "scale": 1.0}],
 "props": [{"id": "coin", "type": "coin", "x": 0.3, "d": 0.2, "z": 5, "size": 0.8, "color": "ffd60a", "text": ""}],
 "do": [{"who": "kid", "act": "cheer", "word": "dollar"}],
 "crowd": {"expr": "shock", "word": "shrank", "act": "cheer"},
 "fx": [{"type": "shake", "word": "boom"}],
 "camera": {"frame": "medium", "on": "kid", "from": "front", "move": "push_in",
            "cut": {"word": "plan", "on": "kid", "frame": "close"}}}
```
* **set** (`time`: day|sunset|night; outdoor sets only; `set_opts.snow: true` turns an outdoor set wintry): `street` (houses, sidewalk), `square` (stage with podium +
  `zone: "stage"` / `"plaza"`; `set_opts.banner` text, `set_opts.crowd` 0-32 people facing the stage), `park`,
  `kitchen` (`zone: "counter"` = on the counter top, for tiny characters/props), `factory_out`, `factory_in`
  (big glowing machine; `zone: "machine"` = on its platform), `bedroom` (`zone: "bed"`), `classroom`,
  `living_room` (`zone: "sofa"`), `shop` (`zone: "behind_counter"`), `office` (`zone: "desk"`).
* **position**: `x` -1 (screen left) .. 1 (right), `d` 0 (front) .. 1 (back), `z` extra height. Max 6 actors, 8 props.
* **face**: `cam` (default), `left`, `right`, `back`, another actor's name, or degrees.
* **speaker**: actor whose mouth moves with the narration (usually "kid" when on screen).
* **expr / expressions**: neutral, smile, happy, happy_closed, laugh, grin, smug, shock, amazed, scared, sad, angry,
  worried, talk (aliases: surprised, excited, proud, mad, nervous...).
* **do** (each at `"word": "first letters of a narrated word"` or `"at": 0..1`):
  - an expression name → changes the face
  - poses: idle, arms_out, cheer, point (right arm), point_left, point_up, shrug, facepalm, think, hands_hips,
    scared, hold, present, sad, look_up, look_down
  - animated: wave, clap, dance, jump, cheer_jump, shake (tremble/laugh), spin, fall, cry, talk (`dur` seconds)
  - `walk_to` / `run_to` with `x`, `d` (+`then_face`), `turn` with `face`
  - `shrink` / `grow` with `to` (relative size; 0.05 = ant, 3 = giant; `"slow": true` + `dur` for gradual),
    `vanish`, `appear`
  - on props (by `id`): `move_to` (x, d, z, dur), `grow`/`shrink` (to), `vanish`, `appear`, `spin`
* **props** `type`: can, cookie, cake, gift, coin, money, trophy, phone, book, ball, balloon, car, mic, tvcamera,
  machine, crate, table, chair, tree, xmas_tree, snowman, present_pile, rocket, spoon (the magic Strange Spoon), dog, cat, sign (`text`, max 24 chars), sphere (`glow`), cylinder, box (`color`, `glow`).
  `size` scales it (1 = about a hand/bag; car 1 = real car).
* **camera** `frame`: close (face), medium (waist up), full (whole body), wide (whole set); `on`: one actor or a list
  (2-3 actors in frame); `from`: front|left|right|high|low|over or degrees; `move`: push_in|pull_out|pan_left|
  pan_right|tilt_up|orbit|zoom_in|static; optional `cut` = second framing from a word on.
* **crowd** (square only): reaction of the crowd at a word (`expr`, optional `act: cheer`).
* **fx**: shake / flash at a word. Line-level `"sfx": [{"word": "...", "type": "pop|popbig|rise|sting|ding|whoosh|thud"}]`
  adds sounds (shrink/grow/fall/appear already make one).

Tips: vary frames (close-ups on reactions, full shots for action, wide to show places), keep the protagonist visible
in most shots, change set every 2-4 lines, use props to show the story's rule (coins, sizes, signs).
