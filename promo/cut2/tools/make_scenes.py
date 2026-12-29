"""Writes the second cut's scenes and its root timeline as plain HyperFrames files:

    python3 tools/make_scenes.py .

It rewrites compositions/*.html (all but link.html, which is written by hand) and index.html, so run it only while
the film is still being laid out. Once a scene has been edited by hand or in the HyperFrames app, edit that file
and leave this script alone."""

import math
import sys
from pathlib import Path

PROJECT = Path(sys.argv[1])
OUT = PROJECT / "compositions"
PEOPLE = {
    "maya": ("Maya Okafor", "@mayaokafor", "M"),
    "dev": ("Dev Patel", "@devp", "D"),
    "lena": ("Lena Fischer", "@lenaf", "L"),
    "tomas": ("Tomás Rivera", "@tomasr", "T"),
    "ada": ("Ada Lin", "@adalin", "A"),
    "news": ("Bay Dispatch", "@baydispatch", "B"),
}
SITES = {"x": "X", "linkedin": "LinkedIn", "instagram": "Instagram", "youtube": "YouTube", "reddit": "Reddit", "facebook": "Facebook", "mail": "Mail", "tiktok": "TikTok"}
MAIL = '<svg class="mark" viewBox="0 0 66 66" fill="none" stroke="#232720" stroke-width="4" stroke-linejoin="round"><rect x="7" y="15" width="52" height="38" rx="6" /><path d="m9 19 24 19 24-19" /></svg>'
MARK = '<svg viewBox="-2 -2 44 44" fill="#b5401b"><circle cx="20" cy="20" r="12" /><ellipse cx="20" cy="20" rx="20" ry="7" transform="rotate(-33 20 20)" fill="none" stroke="#b5401b" stroke-width="1.8" /></svg>'
FACES = (
    '@font-face { font-family: "Fraunces"; font-style: normal; font-weight: 100 900; src: url("assets/fonts/Fraunces_normal.woff2") format("woff2"); }\n'
    '    @font-face { font-family: "Fraunces"; font-style: italic; font-weight: 100 900; src: url("assets/fonts/Fraunces_italic.woff2") format("woff2"); }\n'
    '    @font-face { font-family: "Inter"; font-style: normal; font-weight: 100 900; src: url("assets/fonts/Inter_normal.woff2") format("woff2"); }\n'
    '    @font-face { font-family: "JetBrains Mono"; font-style: normal; font-weight: 100 800; src: url("assets/fonts/JetBrainsMono_normal.woff2") format("woff2"); }'
)


def site_mark(source: str) -> str:
    return MAIL if source == "mail" else f'<img class="mark" src="assets/logos/{source}.svg" alt="" />'


def card(card_id: str, person: str, source: str, words: str, x: int, y: int, more: str = "") -> str:
    name, handle, initial = PEOPLE[person]
    return (
        f'      <div class="card" id="{card_id}" style="left: {x}px; top: {y}px;{more}">\n'
        f'        <div class="who"><div class="face {person}">{initial}</div><div><div class="name">{name}</div><div class="handle">{handle}</div></div>{site_mark(source)}</div>\n'
        f'        <div class="words">{words}</div>\n'
        f'      </div>'
    )


# How each scene arrives: through an opening circle (the window of the first act, at a point on screen), pushed up like
# a page, faded through the paper, or cut. A scene that is pushed away leaves upward in its last moments.
ENTER = {"link": "soft", "live": "iris 1325 540", "day": "cut", "forms": "push", "clusters": "iris 960 520", "rules": "push", "slow": "push", "end": "push", "file": "cut", "promises": "cut", "way": "iris 1400 490", "lockup": "fade", "opening": "cut"}
LEAVES_UP = {"day": 16, "clusters": 10, "rules": 12, "slow": 8}
OVERLAP = 0.9


def arrival(scene_id: str) -> str:
    how = ENTER[scene_id].split()
    lines = []
    if how[0] == "iris":
        lines.append(f'      tl.fromTo("#{scene_id}-stage", {{ clipPath: "circle(0px at {how[1]}px {how[2]}px)" }}, {{ clipPath: "circle(2300px at {how[1]}px {how[2]}px)", duration: {OVERLAP}, ease: "power3.inOut" }}, 0);')
        # A thin rust rim rides the edge of the opening, so paper opening over paper is still seen to open.
        lines.append(f'      tl.fromTo("#{scene_id}-rim", {{ scale: 0, transformOrigin: "50% 50%" }}, {{ scale: 1, duration: {OVERLAP}, ease: "power3.inOut" }}, 0);')
        lines.append(f'      tl.fromTo("#{scene_id}-rim", {{ opacity: 1 }}, {{ opacity: 0, duration: 0.2, ease: "power1.in" }}, {OVERLAP - 0.3});')
    if how[0] == "fade":
        lines.append(f'      tl.fromTo("#{scene_id}-stage", {{ opacity: 0 }}, {{ opacity: 1, duration: {OVERLAP}, ease: "power2.inOut" }}, 0);')
    if how[0] == "push":
        lines.append(f'      tl.fromTo("#{scene_id}-content", {{ y: 80, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, 0);')
    if scene_id in LEAVES_UP:
        lines.append(f'      tl.to("#{scene_id}-content", {{ y: -80, opacity: 0, duration: 0.38, ease: "power2.in" }}, {LEAVES_UP[scene_id] - 0.4});')
    return "\n".join(lines)


def rim(scene_id: str) -> str:
    how = ENTER[scene_id].split()
    if how[0] != "iris":
        return ""
    return (
        f'    <svg id="{scene_id}-rim" viewBox="-2300 -2300 4600 4600" style="position: absolute; left: {int(how[1]) - 2300}px; top: {int(how[2]) - 2300}px; width: 4600px; height: 4600px;" data-layout-ignore>'
        '<circle r="2298" fill="none" stroke="#b5401b" stroke-width="3" vector-effect="non-scaling-stroke" /></svg>\n'
    )


def scene(scene_id: str, style: str, body: str, script: str, ground: str = "paper") -> None:
    script = "\n".join(part for part in (arrival(scene_id), script.rstrip()) if part)
    text = (
        "<template>\n"
        '  <link rel="stylesheet" href="assets/css/kit.css" />\n'
        "  <style>\n"
        f"    {FACES}\n"
        "    #root { position: absolute; inset: 0; }\n"
        f"{style.rstrip()}\n"
        "  </style>\n"
        f'  <div id="root" data-composition-id="{scene_id}" data-width="1920" data-height="1080">\n'
        f'    <div class="{ground}" id="{scene_id}-stage">\n'
        f'    <div class="content" id="{scene_id}-content">\n'
        f"{body.rstrip()}\n"
        "    </div>\n"
        "    </div>\n"
        f"{rim(scene_id)}"
        "  </div>\n"
        "  <script>\n"
        "    (() => {\n"
        "      const tl = gsap.timeline({ paused: true });\n"
        f"{script.rstrip()}\n"
        f'      window.__timelines["{scene_id}"] = tl;\n'
        "    })();\n"
        "  </script>\n"
        "</template>\n"
    )
    (OUT / f"{scene_id}.html").write_text(text)


def typed(prefix: str, text: str) -> str:
    """A line that is typed: its letters are uncovered one by one and the caret rides its end."""
    return f'<span class="typed" id="{prefix}-typed" style="clip-path: inset(0 100% 0 0);">{text}</span>'


# ---------------------------------------------------------------- live: one view, as it is read
ARRIVE_X, ARRIVE_Y = [75, 520, 965, 1410], [300, 600]
ROW_Y = {"maya": 180, "dev": 450, "lena": 720}
ROW_X = [430, 900, 1370]
LIVE = [
    ("maya", "linkedin", "First week at the tide lab. My microscope is older than I am."),
    ("dev", "x", "The new chip does in 9 watts what took 40 last year."),
    ("lena", "facebook", "Marathon training, week 9. Twenty miles and still smiling."),
    ("maya", "x", "Low tide at 6:40 tomorrow. Bring boots."),
    ("dev", "youtube", "I ran the new chip for a week. The video is up."),
    ("lena", "mail", "Race day plan: who is driving on Sunday?"),
    ("maya", "instagram", "Anemones, wide awake at dawn."),
    ("dev", "reddit", "Benchmarks thread: post your numbers here."),
]


def live_rows(prefix: str, sorted_already: bool) -> tuple[str, list[tuple[str, int, int]]]:
    """The eight cards where they arrive (or already in their rows), and how far each travels to its person's row."""
    cards, moves, seen = [], [], {"maya": 0, "dev": 0, "lena": 0}
    for index, (person, source, words) in enumerate(LIVE):
        from_x, from_y = ARRIVE_X[index % 4], ARRIVE_Y[index // 4]
        to_x, to_y = ROW_X[seen[person]], ROW_Y[person]
        seen[person] += 1
        card_id = f"{prefix}-c{index + 1}"
        cards.append(card(card_id, person, source, words, to_x if sorted_already else from_x, to_y if sorted_already else from_y, " height: 236px;"))
        moves.append((card_id, to_x - from_x, to_y - from_y))
    return "\n".join(cards), moves


def row_labels(prefix: str) -> str:
    labels = []
    for person, top in ROW_Y.items():
        name, _, initial = PEOPLE[person]
        sites = sum(1 for who, _, _ in LIVE if who == person)
        labels.append(
            f'      <div class="rowlabel {prefix}-label" id="{prefix}-{person}" style="top: {top + 54}px;"><div class="face {person}">{initial}</div><div><div class="rowname">{name}</div><div class="rowsites">{sites} sites</div></div></div>'
        )
    return "\n".join(labels)


ROW_STYLE = """
    .rowlabel { position: absolute; left: 100px; display: flex; align-items: center; gap: 16px; }
    .rowlabel .face { width: 68px; height: 68px; border-radius: 50%; display: grid; place-items: center; font: 600 30px "Inter", sans-serif; color: #fffdf7; }
    .rowname { font: 600 28px/1.2 "Inter", sans-serif; width: 190px; }
    .rowsites { font: 400 24px/1.3 "Inter", sans-serif; color: var(--muted); }
    .topline { position: absolute; left: 100px; top: 62px; font-size: 56px; }
"""
HIDDEN_ROWS = "    #live-line, .live-label { opacity: 0; }\n"
live_cards, live_moves = live_rows("live", False)
reading = "\n".join(
    f'        <span class="reading" id="live-r{index + 1}">reading <b>{SITES[source]}</b></span>' for index, (_, source, _) in enumerate(LIVE)
)
scene(
    "live",
    ROW_STYLE
    + HIDDEN_ROWS
    + """
    #live-status { position: absolute; left: 100px; top: 66px; right: 100px; display: flex; align-items: center; gap: 18px; }
    #live-status svg { width: 52px; height: 52px; }
    #live-status .title { font-size: 48px; }
    #live-now { margin-left: auto; position: relative; width: 420px; height: 40px; }
    #live-dot { position: absolute; left: 0; top: 13px; width: 14px; height: 14px; border-radius: 50%; background: var(--rust); }
    .reading { position: absolute; left: 30px; top: 0; font: 400 30px/40px "Inter", sans-serif; color: var(--muted); opacity: 0; }
    .reading b { color: var(--ink); font-weight: 600; }
""",
    f"""      <div id="live-status"><span id="live-mark">{MARK}</span><span class="say title">Following</span>
        <div id="live-now"><div id="live-dot"></div>
{reading}
        </div>
      </div>
      <div class="say topline" id="live-line">Everyone you follow. <em>One place.</em> As it happens.</div>
{row_labels("live")}
{live_cards}
""",
    "\n".join(
        [
            '      tl.fromTo("#live-status", { opacity: 0 }, { opacity: 1, duration: 0.4, ease: "power2.out" }, 0.1);',
            *[
                line
                for index, (card_id, _, _) in enumerate(live_moves)
                for line in (
                    f'      tl.fromTo("#{card_id}", {{ opacity: 0, y: 34, scale: 0.95 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.42, ease: "power3.out" }}, {0.5 + index * 0.5:.2f});',
                    f'      tl.fromTo("#live-r{index + 1}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.12 }}, {0.42 + index * 0.5:.2f});',
                    f'      tl.to("#live-r{index + 1}", {{ opacity: 0, duration: 0.1 }}, {0.42 + (index + 1) * 0.5 - 0.1:.2f});' if index < 7 else "",
                )
                if line
            ],
            *[
                f'      tl.to("#{card_id}", {{ x: {dx}, y: {dy}, duration: 1.05, ease: "power3.inOut" }}, {5.0 + index * 0.04:.2f});'
                for index, (card_id, dx, dy) in enumerate(live_moves)
            ],
            '      tl.to(".live-label", { opacity: 1, duration: 0.5, ease: "power2.out", stagger: 0.12 }, 5.7);',
            '      tl.to("#live-status", { opacity: 0, duration: 0.35, ease: "power1.in" }, 7.2);',
            '      tl.fromTo("#live-line", { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 7.6);',
        ]
    ),
)

# ---------------------------------------------------------------- day: the same view, asked for as a video
day_cards, _ = live_rows("day", True)
fold, seen_in_row = [], {"maya": 0, "dev": 0, "lena": 0}
for index, (person, _, _) in enumerate(LIVE):
    left, top = ROW_X[seen_in_row[person]], ROW_Y[person]
    seen_in_row[person] += 1
    fold.append(f'      tl.to("#day-c{index + 1}", {{ x: {960 - left - 215}, y: {470 - top - 118}, scale: 0.2, opacity: 0, duration: 0.75, ease: "power3.in" }}, {2.7 + index * 0.025:.3f});')
for person, top in ROW_Y.items():
    fold.append(f'      tl.to("#day-{person}", {{ x: 700, y: {470 - top - 88}, scale: 0.2, opacity: 0, duration: 0.75, ease: "power3.in" }}, 2.7);')
day_fold = "\n".join(fold)
COMMAND = "/as my day, as a video"
sources_row = "".join(site_mark(source) for source in ("x", "linkedin", "instagram", "youtube", "mail"))
scene(
    "day",
    ROW_STYLE
    + """
    #day-cmd { left: 560px; top: 940px; width: 800px; z-index: 5; }
    #day-player, #day-under { opacity: 0; }
    .typed { display: inline-block; }
    #day-player { position: absolute; left: 320px; top: 110px; width: 1280px; height: 720px; border-radius: 22px; overflow: hidden; background: #232720; box-shadow: 0 30px 80px rgba(35, 39, 32, .28); }
    #day-video { position: absolute; left: 0; top: 0; width: 1280px; height: 720px; object-fit: cover; }
    #day-under { position: absolute; left: 320px; top: 858px; width: 1280px; display: flex; align-items: center; gap: 14px; }
    #day-under .title { font: 600 32px "Inter", sans-serif; }
    #day-under .long { font: 400 28px "Inter", sans-serif; color: var(--muted); }
    #day-made { margin-left: auto; display: flex; align-items: center; gap: 12px; font: 400 28px "Inter", sans-serif; color: var(--muted); }
    #day-made .mark { width: 36px; height: 36px; object-fit: contain; }
""",
    f"""      <div class="say topline" id="day-line">Everyone you follow. <em>One place.</em> As it happens.</div>
{row_labels("day")}
{day_cards}
      <div class="cmd" id="day-cmd">{typed("day", COMMAND)}<span class="caret" id="day-caret"></span></div>
      <div id="day-player">
        <video id="day-video" class="clip" data-start="3.6" data-duration="12" data-hf-media-start-basis="local" data-track-index="2" src="assets/video/day.mp4" playsinline data-has-audio="true"></video>
      </div>
      <div id="day-under"><span class="title">Your day</span><span class="long">two minutes</span>
        <div id="day-made">{sources_row}<span>Made from 5 sources</span></div>
      </div>
""",
    f"""      tl.to("#day-line", {{ opacity: 0, duration: 0.4, ease: "power1.in" }}, 0.2);
      tl.fromTo("#day-cmd", {{ opacity: 0, y: 40 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, 0.25);
      tl.to("#day-typed", {{ clipPath: "inset(0 0% 0 0)", duration: 1.5, ease: "steps({len(COMMAND)})" }}, 0.8);
      tl.fromTo("#day-caret", {{ x: {-18 * len(COMMAND) - 14} }}, {{ x: -14, duration: 1.5, ease: "steps({len(COMMAND)})" }}, 0.8);
      tl.fromTo("#day-cmd", {{ borderColor: "#ded9c9" }}, {{ borderColor: "#b5401b", duration: 0.2 }}, 2.5);
{day_fold}
      tl.to("#day-cmd", {{ opacity: 0, y: 30, duration: 0.35, ease: "power1.in" }}, 2.9);
      tl.fromTo("#day-player", {{ opacity: 0, scale: 0.86 }}, {{ opacity: 1, scale: 1, duration: 0.6, ease: "power3.out" }}, 3.05);
      tl.fromTo("#day-under", {{ opacity: 0, y: 16 }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power2.out" }}, 3.9);
""",
)

# ---------------------------------------------------------------- forms: audio that plays, the forms kept from the first cut, the line
AUDIO_COMMAND = "/as audio, for my run"
bars = "".join(f'<i style="height: {30 + int(150 * abs(((index * 37) % 23) / 23 - 0.5) * 2 * (0.55 + 0.45 * ((index * 13) % 7) / 7))}px"></i>' for index in range(72))
scene(
    "forms",
    """
    #forms-audio-card, #forms-any { position: absolute; inset: 0; }
    #forms-cmd { left: 560px; top: 150px; width: 800px; }
    .typed { display: inline-block; }
    #forms-player { position: absolute; left: 260px; top: 310px; width: 1400px; height: 470px; border-radius: 26px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 20px 60px rgba(35, 39, 32, .1); padding: 48px 56px; }
    #forms-player .title { font-size: 58px; }
    #forms-player .sub { margin-top: 10px; }
    .wave { position: absolute; left: 56px; right: 56px; bottom: 96px; height: 190px; display: flex; align-items: center; gap: 8px; }
    .wave i { flex: 1; border-radius: 6px; background: var(--line); }
    #forms-played i { background: var(--rust); }
    #forms-made { position: absolute; left: 56px; bottom: 38px; display: flex; align-items: center; gap: 12px; font: 400 28px "Inter", sans-serif; color: var(--muted); }
    #forms-made .mark { width: 36px; height: 36px; object-fit: contain; }
    #forms-kept { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; object-fit: cover; z-index: 3; }
    #forms-any { z-index: 4; background: var(--paper); }
    #forms-any-a, #forms-any-b { position: absolute; left: 200px; font-size: 118px; }
    #forms-any-a { top: 330px; }
    #forms-any-b { top: 500px; }
""",
    f"""      <div id="forms-audio-card" class="clip" data-start="0" data-duration="5" data-track-index="1">
        <div class="cmd" id="forms-cmd">{typed("forms", AUDIO_COMMAND)}<span class="caret" id="forms-caret"></span></div>
        <div id="forms-player">
          <div class="say title">Your morning, read to you</div>
          <div class="sub">Four minutes. Everything that passed your rules.</div>
          <div class="wave">{bars}</div>
          <div class="wave" id="forms-played" style="clip-path: inset(0 100% 0 0);">{bars}</div>
          <div id="forms-made">{sources_row}<span>Made from 5 sources</span></div>
        </div>
      </div>
      <audio id="forms-audio" class="clip" data-start="1" data-duration="4" data-hf-media-start-basis="local" data-track-index="5" data-volume="1" src="assets/audio/morning.m4a"></audio>
      <video id="forms-kept" class="clip" data-start="5" data-duration="14.5" data-hf-media-start-basis="local" data-track-index="2" src="assets/video/kept_forms.mp4" muted playsinline></video>
      <div id="forms-any" class="clip" data-start="19.5" data-duration="4.5" data-track-index="1">
        <div class="say" id="forms-any-a">Any content. Any form.</div>
        <div class="say" id="forms-any-b"><em>Anything as anything.</em></div>
      </div>
""",
    f"""      tl.fromTo("#forms-cmd", {{ opacity: 0, y: -24 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }}, 0.05);
      tl.to("#forms-typed", {{ clipPath: "inset(0 0% 0 0)", duration: 0.75, ease: "steps({len(AUDIO_COMMAND)})" }}, 0.2);
      tl.fromTo("#forms-caret", {{ x: {-18 * len(AUDIO_COMMAND) - 14} }}, {{ x: -14, duration: 0.75, ease: "steps({len(AUDIO_COMMAND)})" }}, 0.2);
      tl.fromTo("#forms-player", {{ opacity: 0, y: 40 }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }}, 0.55);
      tl.to("#forms-played", {{ clipPath: "inset(0 38% 0 0)", duration: 4, ease: "none" }}, 1);
      tl.fromTo("#forms-any-a", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, 19.7);
      tl.fromTo("#forms-any-b", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, 21.2);
""",
)

# ---------------------------------------------------------------- clusters: by what it is about, or by who said it
SCATTER_X, SCATTER_Y, PILE_X = [150, 760, 1370], [170, 430, 690], [240, 760, 1280]
CLUSTER = [
    ("c1", "dev", "x", "The new chip does in 9 watts what took 40.", "chip", (0, 0)),
    ("c2", "dev", "youtube", "I ran the new chip for a week.", "chip", (1, 1)),
    ("c3", "maya", "linkedin", "We are testing the new chip on tide sensors.", "chip", (2, 2)),
    ("c4", "maya", "x", "Low tide at 6:40. Bring boots.", "tide", (1, 0)),
    ("c5", "maya", "instagram", "Anemones, wide awake.", "tide", (1, 2)),
    ("c6", "lena", "facebook", "Took the kids to the tide pools.", "tide", (0, 1)),
    ("c7", "lena", "instagram", "Mile 20 and still smiling.", "run", (2, 0)),
    ("c8", "lena", "mail", "Race day plan: who is driving?", "run", (2, 1)),
    ("c9", "dev", "reddit", "Ran my first 10k because of Lena.", "run", (0, 2)),
]
TOPICS, WHO = ["chip", "tide", "run"], ["dev", "maya", "lena"]
cluster_cards, to_topic, to_person = [], [], []
topic_seen, person_seen = {name: 0 for name in TOPICS}, {name: 0 for name in WHO}
for card_id, person, source, words, topic, (column, row) in CLUSTER:
    x, y = SCATTER_X[column], SCATTER_Y[row]
    cluster_cards.append(card(f"clusters-{card_id}", person, source, words, x, y, " width: 400px;"))
    depth = topic_seen[topic]
    topic_seen[topic] += 1
    to_topic.append((card_id, PILE_X[TOPICS.index(topic)] + depth * 18 - x, 250 + depth * 62 - y, (depth - 1) * 2.4, depth))
    depth = person_seen[person]
    person_seen[person] += 1
    to_person.append((card_id, PILE_X[WHO.index(person)] + depth * 18 - x, 250 + depth * 62 - y, (1 - depth) * 2.4, depth))
topic_labels = "\n".join(
    f'      <div class="pilelabel topic" style="left: {PILE_X[index]}px;"><div class="pilename">{name}</div><div class="pilemeta">3 posts from 3 sites</div></div>'
    for index, name in enumerate(["The new chip", "Tide pools", "The marathon"])
)
person_labels = "\n".join(
    f'      <div class="pilelabel person" style="left: {PILE_X[index]}px;"><div class="pilename">{PEOPLE[person][0]}</div><div class="pilemeta">3 sites, one person</div></div>'
    for index, person in enumerate(WHO)
)
scene(
    "clusters",
    """
    .topline { position: absolute; left: 150px; top: 54px; font-size: 60px; }
    .pilelabel { position: absolute; top: 700px; width: 436px; }
    .pilename { font: 500 44px/1.15 "Fraunces", serif; letter-spacing: -0.02em; }
    .pilemeta { margin-top: 6px; font: 400 28px/1.3 "Inter", sans-serif; color: var(--muted); }
    #clusters-line-a, #clusters-line-b, .pilelabel { opacity: 0; }
""",
    f"""      <div class="say topline" id="clusters-line-a">Sorted by what it is about.</div>
      <div class="say topline" id="clusters-line-b">Or by <em>who said it.</em></div>
{topic_labels}
{person_labels}
{chr(10).join(cluster_cards)}
""",
    "\n".join(
        [
            '      tl.fromTo(".card", { opacity: 0, scale: 0.96 }, { opacity: 1, scale: 1, duration: 0.4, ease: "power2.out", stagger: 0.04 }, 0.05);',
            '      tl.to("#clusters-line-a", { opacity: 1, duration: 0.5, ease: "power2.out" }, 1.0);',
            *[
                f'      tl.to("#clusters-{card_id}", {{ x: {dx}, y: {dy}, rotation: {turn}, zIndex: {depth + 1}, duration: 1.1, ease: "power3.inOut" }}, {1.5 + index * 0.03:.2f});'
                for index, (card_id, dx, dy, turn, depth) in enumerate(to_topic)
            ],
            '      tl.to(".pilelabel.topic", { opacity: 1, duration: 0.45, ease: "power2.out", stagger: 0.1 }, 2.5);',
            '      tl.to(".pilelabel.topic, #clusters-line-a", { opacity: 0, duration: 0.3, ease: "power1.in" }, 5.5);',
            '      tl.to("#clusters-line-b", { opacity: 1, duration: 0.5, ease: "power2.out" }, 5.9);',
            *[
                f'      tl.to("#clusters-{card_id}", {{ x: {dx}, y: {dy}, rotation: {turn}, zIndex: {depth + 1}, duration: 1.1, ease: "power3.inOut" }}, {5.8 + index * 0.03:.2f});'
                for index, (card_id, dx, dy, turn, depth) in enumerate(to_person)
            ],
            '      tl.to(".pilelabel.person", { opacity: 1, duration: 0.45, ease: "power2.out", stagger: 0.1 }, 6.9);',
        ]
    ),
)

# ---------------------------------------------------------------- rules: say what you do not want, on every source at once
GRID_X, GRID_Y = [75, 520, 965, 1410], [200, 500]
RULES = [
    ("r1", "ada", "x", "They are LYING to you about the election. Wake up.", "No extreme politics."),
    ("r2", "dev", "x", "The new chip does in 9 watts what took 40 last year.", ""),
    ("r3", "news", "youtube", "Street fight caught on camera. Graphic.", "No violence."),
    ("r4", "maya", "linkedin", "First week at the tide lab. I love it here.", ""),
    ("r5", "tomas", "reddit", "Nothing matters and it never will.", "Nothing bleak tonight."),
    ("r6", "lena", "facebook", "Marathon training, week 9. Twenty miles.", ""),
    ("r7", "tomas", "tiktok", "Unboxing the phone everyone is fighting about.", "No unboxing."),
    ("r8", "ada", "instagram", "Tide pools at dawn, six photographs.", ""),
]
rule_cards = "\n".join(
    card(f"rules-{card_id}", person, source, words, GRID_X[index % 4], GRID_Y[index // 4], " height: 250px;").replace(
        '        <div class="words">', '        <div class="pen"></div>\n        <div class="words">'
    )
    for index, (card_id, person, source, words, _) in enumerate(RULES)
)
said = [(card_id, rule) for card_id, _, _, _, rule in RULES if rule]
rule_script = ['      tl.fromTo(".card", { opacity: 0 }, { opacity: 1, duration: 0.4, stagger: 0.03 }, 0.05);', '      tl.fromTo("#rules-cmd", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.4, ease: "power3.out" }, 0.2);']
for index, (card_id, rule) in enumerate(said):
    at = 0.7 + index * 2.5
    rule_script += [
        f'      tl.set("#rules-t{index + 1}", {{ opacity: 1 }}, {at:.2f});',
        f'      tl.to("#rules-t{index + 1}", {{ clipPath: "inset(0 0% 0 0)", duration: 0.9, ease: "steps({len(rule)})" }}, {at:.2f});',
        f'      tl.fromTo("#rules-caret", {{ x: 0 }}, {{ x: {18 * len(rule)}, duration: 0.9, ease: "steps({len(rule)})", immediateRender: {"true" if index == 0 else "false"} }}, {at:.2f});',
        f'      tl.to("#rules-{card_id} .pen", {{ scaleX: 1, duration: 0.32, ease: "power2.inOut" }}, {at + 1.1:.2f});',
        f'      tl.to("#rules-{card_id} .who, #rules-{card_id} .words", {{ opacity: 0.28, duration: 0.4, ease: "power1.out" }}, {at + 1.2:.2f});',
        f'      tl.to("#rules-{card_id}", {{ backgroundColor: "#f3eee2", duration: 0.4 }}, {at + 1.2:.2f});',
        f'      tl.to("#rules-l{index + 1}", {{ opacity: 1, duration: 0.35, ease: "power2.out" }}, {at + 1.15:.2f});',
        f'      tl.to("#rules-t{index + 1}", {{ opacity: 0, duration: 0.2 }}, {at + 2.1:.2f});',
        f'      tl.set("#rules-caret", {{ x: 0 }}, {at + 2.3:.2f});',
    ]
kept_cards = [(card_id, index) for index, (card_id, _, _, _, rule) in enumerate(RULES) if not rule]
rule_script += ['      tl.to("#rules-cmd", { opacity: 0, y: 30, duration: 0.3, ease: "power1.in" }, 10.6);']
rule_script += [f'      tl.to("#rules-{card_id}", {{ opacity: 0, scale: 0.94, duration: 0.4, ease: "power1.in" }}, 10.6);' for card_id, _ in said]
rule_script += [
    f'      tl.to("#rules-{card_id}", {{ x: {GRID_X[slot] - GRID_X[index % 4]}, y: {350 - GRID_Y[index // 4]}, duration: 0.8, ease: "power3.inOut" }}, 10.8);'
    for slot, (card_id, index) in enumerate(kept_cards)
]
scene(
    "rules",
    """
    .card .pen { position: absolute; left: 22px; right: 22px; top: 150px; height: 5px; border-radius: 3px; background: var(--rust); transform-origin: left center; }
    #rules-file { position: absolute; left: 75px; top: 70px; display: flex; align-items: baseline; gap: 34px; font: 400 28px "JetBrains Mono", monospace; }
    #rules-file .name { color: var(--rust); font-weight: 600; }
    #rules-cmd { left: 510px; top: 900px; width: 900px; }
    #rules-cmd .slot { position: relative; height: 40px; flex: 1; }
    .typedrule { position: absolute; left: 0; top: 0; line-height: 40px; opacity: 0; }
    .ruleline { opacity: 0; }
    #rules-cmd .caret { position: absolute; left: 0; top: 1px; }
""",
    f"""      <div id="rules-file"><span class="name">feed.md</span>{"".join(f'<span class="ruleline" id="rules-l{index + 1}">* {rule}</span>' for index, (_, rule) in enumerate(said))}</div>
{rule_cards}
      <div class="cmd" id="rules-cmd"><div class="slot">{"".join(f'<span class="typedrule" id="rules-t{index + 1}" style="clip-path: inset(0 100% 0 0);">{rule}</span>' for index, (_, rule) in enumerate(said))}<span class="caret" id="rules-caret"></span></div></div>
""",
    '      gsap.set("#rules .pen", { scaleX: 0 });\n' + "\n".join(rule_script),
)

# ---------------------------------------------------------------- slow truth: a day late, with its correction
scene(
    "slow",
    """
    .topline { position: absolute; left: 150px; top: 84px; font-size: 62px; }
    #slow-card { left: 300px; top: 330px; width: 760px; padding: 30px 34px 34px; }
    #slow-card .words { font-size: 40px; line-height: 1.24; }
    #slow-tag { font: 700 24px "Inter", sans-serif; letter-spacing: .08em; color: var(--rust); margin-bottom: 10px; }
    #slow-fix { position: absolute; left: 300px; top: 690px; width: 760px; padding: 22px 30px; border-left: 6px solid var(--rust); background: var(--soft); border-radius: 0 14px 14px 0; font: 400 30px/1.35 "Inter", sans-serif; }
    #slow-fix b { font-weight: 600; }
    #slow-dial { position: absolute; left: 1240px; top: 330px; width: 340px; height: 340px; }
    #slow-dial svg { position: absolute; inset: 0; }
    #slow-ring { stroke-dasharray: 100 120; stroke-dashoffset: 100; }
    #slow-hours, #slow-now { position: absolute; left: 0; right: 0; top: 112px; text-align: center; font: 400 84px/1 "Fraunces", serif; letter-spacing: -0.03em; }
    #slow-line, #slow-fix, #slow-now { opacity: 0; }
    #slow-held { position: absolute; left: 0; right: 0; top: 214px; text-align: center; font: 400 28px "Inter", sans-serif; color: var(--muted); }
""",
    f"""      <div class="say topline" id="slow-line">Yesterday's news, <em>with today's corrections.</em></div>
      <div class="card" id="slow-card">
        <div id="slow-tag">BREAKING</div>
        <div class="who"><div class="face news">B</div><div><div class="name">Bay Dispatch</div><div class="handle">@baydispatch</div></div>{site_mark("x")}</div>
        <div class="words">City to ban all cars downtown by Friday.</div>
      </div>
      <div id="slow-fix"><b>Corrected that evening:</b> one street, for one day, as a trial.</div>
      <div id="slow-dial">
        <svg viewBox="0 0 340 340" fill="none"><circle cx="170" cy="170" r="150" stroke="#ded9c9" stroke-width="12" /><circle id="slow-ring" cx="170" cy="170" r="150" stroke="#b5401b" stroke-width="12" stroke-linecap="round" pathLength="100" transform="rotate(-90 170 170)" /></svg>
        <div id="slow-hours">24 h</div><div id="slow-now">today</div><div id="slow-held">held for a day</div>
      </div>
""",
    """      tl.fromTo("#slow-card", { opacity: 0, y: 30 }, { opacity: 0.42, y: 0, duration: 0.5, ease: "power3.out" }, 0.15);
      tl.fromTo("#slow-dial", { opacity: 0, scale: 0.9 }, { opacity: 1, scale: 1, duration: 0.5, ease: "power3.out" }, 0.4);
      tl.to("#slow-ring", { strokeDashoffset: 0, autoRound: false, duration: 3.1, ease: "none" }, 1.0);
      tl.to("#slow-hours, #slow-held", { opacity: 0, duration: 0.2 }, 4.1);
      tl.to("#slow-now", { opacity: 1, duration: 0.3 }, 4.25);
      tl.to("#slow-card", { opacity: 1, duration: 0.45, ease: "power2.out" }, 4.3);
      tl.fromTo("#slow-fix", { opacity: 0, y: -26 }, { opacity: 1, y: 0, duration: 0.55, ease: "power3.out" }, 4.7);
      tl.fromTo("#slow-line", { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 5.4);
""",
)

# ---------------------------------------------------------------- end: the feed has a last card
scene(
    "end",
    """
    #end-list { position: absolute; left: 170px; top: 120px; width: 600px; height: 1300px; }
    #end-list .card { width: 600px; }
    #end-foot { position: absolute; left: 0; top: 860px; width: 600px; border-top: 2px solid var(--line); padding-top: 26px; font: 400 30px "Inter", sans-serif; color: var(--muted); }
    #end-caught { position: absolute; left: 900px; top: 250px; font-size: 104px; }
    #end-receipt { position: absolute; left: 904px; top: 470px; width: 800px; }
    #end-receipt .shown { display: flex; align-items: center; gap: 14px; font: 400 34px "Inter", sans-serif; color: var(--muted); }
    #end-receipt .shown img { width: 34px; height: 34px; }
    #end-bar { margin-top: 26px; height: 16px; border-radius: 8px; background: var(--line); overflow: hidden; }
    #end-fill { width: 100%; height: 100%; background: var(--rust); transform-origin: left center; }
    #end-passed { margin-top: 26px; font-size: 64px; }
    #end-caught, #end-receipt { opacity: 0; }
""",
    f"""      <div id="end-list">
{card("end-c1", "maya", "x", "Low tide at 6:40 tomorrow. Bring boots.", 0, 0)}
{card("end-c2", "dev", "youtube", "I ran the new chip for a week. The video is up.", 0, 280)}
{card("end-c3", "lena", "facebook", "Marathon training, week 9. Twenty miles and still smiling.", 0, 560)}
        <div id="end-foot">That was the last one.</div>
      </div>
      <div class="say" id="end-caught">You're caught up.</div>
      <div id="end-receipt">
        <div class="shown"><img src="assets/logos/x.svg" alt="" /><span>showed you 600 posts today.</span></div>
        <div id="end-bar"><div id="end-fill"></div></div>
        <div class="say" id="end-passed"><em>12 passed your rules.</em></div>
      </div>
""",
    """      tl.fromTo("#end-list", { y: 0 }, { y: -610, duration: 2.3, ease: "power2.inOut" }, 0.2);
      tl.fromTo("#end-caught", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 2.3);
      tl.fromTo("#end-receipt", { opacity: 0 }, { opacity: 1, duration: 0.5, ease: "power2.out" }, 3.1);
      tl.fromTo("#end-fill", { scaleX: 1 }, { scaleX: 0.02, duration: 1.0, ease: "power3.inOut" }, 3.5);
""",
)

# ---------------------------------------------------------------- file: the text file shot of the first cut, as it was
scene(
    "file",
    """
    #file-kept { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; object-fit: cover; }
""",
    """      <video id="file-kept" class="clip" data-start="0" data-duration="8" data-track-index="1" src="assets/video/kept_file.mp4" muted playsinline></video>
""",
    "",
)

# ---------------------------------------------------------------- promises: three lines, one at a time
PROMISES = ["Open source.", "No endless scroll.", "You see what <em>you</em> want to see."]
scene(
    "promises",
    """
    .promise { position: absolute; left: 190px; height: 150px; overflow: hidden; font-size: 116px; line-height: 150px; }
    .promise span { display: block; }
""",
    "\n".join(f'      <div class="say promise" style="top: {250 + index * 180}px;"><span id="promises-p{index + 1}">{text}</span></div>' for index, text in enumerate(PROMISES)) + "\n",
    "\n".join(
        [f'      tl.fromTo("#promises-p{index + 1}", {{ y: 160 }}, {{ y: 0, duration: 0.7, ease: "power4.out" }}, {0.3 + index * 3.0:.1f});' for index in range(3)]
        + [f'      tl.to("#promises-p{index + 1}", {{ opacity: 0.3, duration: 0.5 }}, {0.3 + (index + 1) * 3.0:.1f});' for index in range(2)]
        + ['      tl.to("#promises-p1, #promises-p2", { opacity: 1, duration: 0.6 }, 8.6);']
    ),
)

# ---------------------------------------------------------------- way: the card you liked, then the painting takes the frame
scene(
    "way",
    """
    #way-text { position: absolute; left: 160px; top: 320px; font-size: 92px; }
    #way-pic { position: absolute; left: 1040px; top: 250px; width: 720px; height: 480px; border-radius: 18px; overflow: hidden; box-shadow: 0 30px 80px rgba(35, 39, 32, .22); }
    #way-pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
    #way-scrim { position: absolute; inset: 0; background: linear-gradient(to top, rgba(22, 24, 20, .78), rgba(22, 24, 20, 0) 58%); }
    #way-tag { position: absolute; left: 160px; top: 700px; font-size: 96px; color: #fcf8ef; }
    #way-tag em { color: #ff9a72; }
    #way-scrim, #way-tag { opacity: 0; }
""",
    """      <div class="say" id="way-text">The web was meant<br />to be read<br /><em>your way.</em></div>
      <div id="way-pic"><img id="way-img" src="assets/img/morning.png" alt="" /></div>
      <div id="way-scrim"></div>
      <div class="say" id="way-tag">See the reality<br /><em>you want to see.</em></div>
""",
    """      tl.fromTo("#way-pic", { opacity: 0, scale: 0.96 }, { opacity: 1, scale: 1, duration: 0.7, ease: "power3.out" }, 0.1);
      tl.fromTo("#way-text", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, 0.3);
      tl.to("#way-text", { opacity: 0, duration: 0.4, ease: "power1.in" }, 5.3);
      tl.to("#way-pic", { x: -440, y: 50, scale: 2.68, borderRadius: 0, duration: 1.5, ease: "power3.inOut" }, 5.5);
      tl.to("#way-scrim", { opacity: 1, duration: 0.7 }, 6.5);
      tl.fromTo("#way-tag", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, 7.0);
""",
)

# ---------------------------------------------------------------- lockup: the mark, the name, where to get it
ADDRESS = "github.com/srikarappal/openmoi"
scene(
    "lockup",
    """
    #lockup-row { position: absolute; left: 0; right: 0; top: 370px; display: flex; justify-content: center; align-items: center; gap: 34px; }
    #lockup-mark { width: 170px; height: 170px; }
    #lockup-ring { stroke-dasharray: 100 120; stroke-dashoffset: 110; }
    #lockup-name { font-size: 190px; line-height: 1; }
    #lockup-sub { position: absolute; left: 0; right: 0; top: 610px; text-align: center; font: italic 400 46px "Fraunces", serif; color: var(--ink); }
    #lockup-url { position: absolute; left: 0; right: 0; top: 720px; display: flex; justify-content: center; align-items: center; font: 400 30px "JetBrains Mono", monospace; color: var(--muted); }
    #lockup-caret { width: 3px; height: 36px; margin-left: 8px; background: var(--rust); opacity: 0; }
    #lockup-sub { opacity: 0; }
""",
    f"""      <div id="lockup-row">
        <svg id="lockup-mark" viewBox="-2 -2 44 44"><circle id="lockup-body" cx="20" cy="20" r="12" fill="#b5401b" /><ellipse id="lockup-ring" cx="20" cy="20" rx="20" ry="7" transform="rotate(-33 20 20)" fill="none" stroke="#b5401b" stroke-width="1.8" pathLength="100" /></svg>
        <div class="say" id="lockup-name" style="clip-path: inset(0 100% 0 0);">openMoi</div>
      </div>
      <div id="lockup-sub">Open source. On your Mac.</div>
      <div id="lockup-url"><span id="lockup-address" style="clip-path: inset(0 100% 0 0);">{ADDRESS}</span><span id="lockup-caret"></span></div>
""",
    f"""      tl.fromTo("#lockup-body", {{ scale: 0, transformOrigin: "50% 50%" }}, {{ scale: 1, duration: 0.6, ease: "back.out(1.7)" }}, 0.25);
      tl.to("#lockup-ring", {{ strokeDashoffset: 0, autoRound: false, duration: 0.8, ease: "power2.inOut" }}, 0.55);
      tl.to("#lockup-name", {{ clipPath: "inset(0 0% 0 0)", duration: 0.8, ease: "power3.inOut" }}, 0.7);
      tl.to("#lockup-sub", {{ opacity: 1, duration: 0.6, ease: "power2.out" }}, 1.8);
      tl.set("#lockup-caret", {{ opacity: 1 }}, 2.3);
      tl.to("#lockup-address", {{ clipPath: "inset(0 0% 0 0)", duration: 1.0, ease: "steps({len(ADDRESS)})" }}, 2.4);
      tl.fromTo("#lockup-caret", {{ x: {-18 * len(ADDRESS) - 8} }}, {{ x: 0, duration: 1.0, ease: "steps({len(ADDRESS)})" }}, 2.4);
      tl.to("#lockup-caret", {{ opacity: 0, duration: 0.01, repeat: 5, repeatDelay: 0.45, yoyo: true }}, 3.6);
""",
)
# ---------------------------------------------------------------- opening: how the window got its shape
CX, CY, DISC = 960, 450, 600
BEATS = [
    ("mountain", 0, 3, "", "Nobody ranked the mountains."),
    ("flowers", 3, 3, "", "Nobody sorted the flowers."),
    ("1968", 6, 3, "1968", ""),
    ("1984", 9, 3, "1984", ""),
    ("1991", 12, 3, "1991", ""),
    ("1998", 15, 3, "1998", ""),
    ("2007", 18, 3, "2007", ""),
    ("2016", 21, 3, "2016", ""),
]
CAPTURED = [
    (24.4, 3.9, "A few closed platforms decide what you see."),
    (28.5, 3.5, "In what order."),
    (32.2, 3.8, "With whose ads in between."),
    (36.2, 3.8, "You never chose any of it."),
]
TAGS = [(25.4, "left", 300, "suggested for you"), (28.9, "right", 280, "ranked for time on site"), (32.5, "left", 560, "sponsored"), (34.6, "right", 590, "trending")]
RING = ["x", "facebook", "instagram", "youtube", "tiktok", "linkedin", "reddit"]


def arc_line(line_id: str, start: float, seconds: float, words: str) -> str:
    """Words set on the curve under the disc, the way the reference film sets them."""
    return (
        f'      <svg class="clip arcline" id="{line_id}" data-start="{start}" data-duration="{seconds}" data-track-index="3" viewBox="0 0 1920 1080">'
        f'<text><textPath href="#opening-arc" startOffset="50%" text-anchor="middle">{words}</textPath></text></svg>'
    )


def mini_post(index: int) -> str:
    """A post of no site in particular: a face, two lines, sometimes a picture, sometimes paid for."""
    paid = {2: "Sponsored", 5: "Suggested for you", 8: "Sponsored", 11: "Promoted"}.get(index, "")
    tint = ["#c9d6df", "#e2c9b0", "#b9cbb5", "#d8c3d6", "#e6d49a"][index % 5]
    picture = f'<div class="mp-pic" style="background: {tint};"></div>' if index % 3 != 1 else ""
    label = f'<div class="mp-paid">{paid}</div>' if paid else ""
    return f'<div class="mp"><div class="mp-who"><i style="background: {tint};"></i><b></b><s></s></div>{label}<div class="mp-line"></div><div class="mp-line short"></div>{picture}<div class="mp-acts"><u></u><u></u><u></u></div></div>'


opening_body = ['      <svg id="opening-defs" width="0" height="0"><defs><path id="opening-arc" d="M 593 548 A 380 380 0 0 0 1327 548" /></defs></svg>', '      <div id="opening-disc">']
opening_script = []
for name, start, seconds, year, words in BEATS:
    opening_body.append(f'        <div class="clip beat" id="opening-{name}" data-start="{start}" data-duration="{seconds}" data-track-index="1"><img id="opening-{name}-img" src="assets/img/opening/{name}.jpg" alt="" /></div>')
    opening_script.append(f'      tl.fromTo("#opening-{name}-img", {{ scale: 1.02 }}, {{ scale: 1.12, duration: {seconds}, ease: "none" }}, {start});')
    opening_script.append(f'      tl.fromTo("#opening-{name}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.35, ease: "power1.out" }}, {start});')
opening_body.append('        <div class="clip" id="opening-feed" data-start="24" data-duration="18.9" data-track-index="1"><div id="opening-column">' + "".join(mini_post(index) for index in range(16)) + "</div></div>")
opening_body.append('        <div id="opening-paper"></div>')
opening_body.append("      </div>")
for name, start, seconds, year, words in BEATS:
    if year:
        opening_body.append(f'      <div class="clip year" id="opening-y{year}" data-start="{start}" data-duration="{seconds}" data-track-index="2">{year}</div>')
        opening_script.append(f'      tl.fromTo("#opening-y{year}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3 }}, {start + 0.05});')
    if words:
        opening_body.append(arc_line(f"opening-n{start}", start + 0.3, seconds - 0.4, words))
        opening_script.append(f'      tl.fromTo("#opening-n{start}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.5 }}, {start + 0.3});')
for index, (start, seconds, words) in enumerate(CAPTURED):
    opening_body.append(arc_line(f"opening-l{index + 1}", start, seconds, words))
    opening_script.append(f'      tl.fromTo("#opening-l{index + 1}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.45 }}, {start});')
for index, (start, side, top, words) in enumerate(TAGS):
    place = "right: 1330px; text-align: right;" if side == "left" else "left: 1330px;"
    opening_body.append(f'      <div class="tag {side}" id="opening-t{index + 1}" style="top: {top}px; {place}">{words}</div>')
    opening_script.append(f'      tl.to("#opening-t{index + 1}", {{ opacity: 1, duration: 0.4, ease: "power2.out" }}, {start});')
for index, site in enumerate(RING):
    angle = math.radians(-180 + index * 30)
    left, top = CX + 410 * math.cos(angle) - 40, CY + 410 * math.sin(angle) - 40
    opening_body.append(f'      <div class="chip" id="opening-chip{index + 1}" style="left: {left:.0f}px; top: {top:.0f}px;"><img src="assets/logos/{site}.svg" alt="" /></div>')
    opening_script.append(f'      tl.to("#opening-chip{index + 1}", {{ opacity: 1, scale: 1, duration: 0.4, ease: "back.out(1.6)" }}, {24.6 + index * 0.4:.1f});')
    opening_script.append(f'      tl.to("#opening-chip{index + 1}", {{ x: {-58 * math.cos(angle):.0f}, y: {-58 * math.sin(angle):.0f}, duration: 11.5, ease: "none" }}, 28);')
opening_body += [
    '      <div class="fine" id="opening-fine">Marks belong to their owners. openMoi is not affiliated with them.</div>',
    '      <div class="say" id="opening-ask">What if the window were <em>yours?</em></div>',
    '      <div class="say" id="opening-any">See anything. <em>As anything.</em></div>',
]
opening_script += [
    '      gsap.set("#opening .chip", { scale: 0.6 });',
    '      tl.fromTo("#opening-column", { y: 0 }, { y: -2300, duration: 18.9, ease: "none" }, 24);',
    '      tl.to("#opening-fine", { opacity: 0.6, duration: 0.5 }, 25);',
    '      tl.to("#opening .chip, #opening .tag, #opening-fine", { opacity: 0, duration: 0.6, ease: "power1.in" }, 40.2);',
    '      tl.to("#opening-paper", { opacity: 1, duration: 0.9, ease: "power2.inOut" }, 40.4);',
    '      tl.to("#opening-disc", { scale: 4.3, duration: 1.7, ease: "power3.inOut" }, 41.2);',
    '      tl.fromTo("#opening-ask", { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, 43.0);',
    '      tl.fromTo("#opening-any", { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, 45.4);',
]
scene(
    "opening",
    f"""
    .night {{ position: absolute; inset: 0; background: #050505; color: #e9e1cf; font-family: "Inter", sans-serif; }}
    #opening-disc {{ position: absolute; left: {CX - DISC // 2}px; top: {CY - DISC // 2}px; width: {DISC}px; height: {DISC}px; border-radius: 50%; overflow: hidden; background: #0d0d0d; }}
    .beat {{ position: absolute; inset: 0; }}
    .beat img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    #opening-feed {{ position: absolute; inset: 0; background: #e9e6df; }}
    #opening-column {{ position: absolute; left: 90px; top: 30px; width: 420px; display: grid; gap: 16px; }}
    .mp {{ background: #fff; border-radius: 12px; padding: 14px 16px; display: grid; gap: 10px; }}
    .mp-who {{ display: flex; align-items: center; gap: 10px; }}
    .mp-who i {{ width: 36px; height: 36px; border-radius: 50%; }}
    .mp-who b {{ width: 130px; height: 12px; border-radius: 6px; background: #3a3a3a; }}
    .mp-who s {{ width: 60px; height: 10px; border-radius: 5px; background: #c8c8c8; }}
    .mp-paid {{ font: 600 17px "Inter", sans-serif; color: #7a7a7a; }}
    .mp-line {{ height: 11px; border-radius: 6px; background: #d5d5d5; }}
    .mp-line.short {{ width: 62%; }}
    .mp-pic {{ height: 150px; border-radius: 8px; }}
    .mp-acts {{ display: flex; gap: 22px; }}
    .mp-acts u {{ width: 44px; height: 10px; border-radius: 5px; background: #dedede; }}
    #opening-paper {{ position: absolute; inset: 0; background: #fcf8ef; opacity: 0; }}
    .year {{ position: absolute; left: 0; right: 0; top: 790px; text-align: center; font: italic 400 48px "Fraunces", serif; letter-spacing: 0.01em; color: #e9e1cf; }}
    .arcline {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; }}
    .arcline text {{ font: 400 40px "Fraunces", serif; fill: #e9e1cf; letter-spacing: 0.01em; }}
    .tag {{ position: absolute; font: 400 28px/1.2 "Inter", sans-serif; color: #e9e1cf; opacity: 0; }}
    .tag::after {{ content: ""; position: absolute; top: 17px; width: 46px; height: 1px; background: #8a8474; }}
    .tag.left::after {{ left: calc(100% + 12px); }}
    .tag.right::after {{ right: calc(100% + 12px); }}
    .chip {{ position: absolute; width: 80px; height: 80px; border-radius: 50%; background: #fcf8ef; display: grid; place-items: center; opacity: 0; }}
    .chip img {{ width: 44px; height: 44px; object-fit: contain; }}
    #opening-fine {{ position: absolute; left: 0; right: 0; top: 1010px; text-align: center; color: #8a8474; opacity: 0; }}
    #opening-ask, #opening-any {{ position: absolute; left: 0; right: 0; text-align: center; color: #232720; opacity: 0; }}
    #opening-ask {{ top: 400px; font-size: 84px; }}
    #opening-any {{ top: 540px; font-size: 60px; }}
    #opening-ask em, #opening-any em {{ color: #b5401b; }}
""",
    "\n".join(opening_body) + "\n",
    "\n".join(opening_script),
    ground="night",
)
# ---------------------------------------------------------------- the film: every scene in order, the music under it
FILM = [("opening", 48), ("link", 8), ("live", 12), ("day", 16), ("forms", 24), ("clusters", 10), ("rules", 12), ("slow", 8), ("end", 6), ("file", 8), ("promises", 10), ("way", 10), ("lockup", 6)]
MUSIC_FROM = 46
hosts, starts, clock = [], {}, 0
for index, (name, seconds) in enumerate(FILM):
    starts[name] = clock
    after = FILM[index + 1][0] if index + 1 < len(FILM) else ""
    held = seconds + (OVERLAP if ENTER.get(after, "cut").split()[0] in ("iris", "fade") else 0)
    hosts.append(
        f'      <div id="{name}" data-composition-id="{name}" data-composition-src="compositions/{name}.html" data-start="{clock}" data-duration="{held:g}" data-track-index="{1 + index % 2}" data-track-kind="graphics" data-width="1920" data-height="1080" style="z-index: {index + 1};"></div>'
    )
    clock += seconds
# The music steps out while openMoi's own video and audio are heard, and fades under the end card.
quiet_from, quiet_to = starts["day"] + 3.0 - MUSIC_FROM, starts["forms"] + 5.0 - MUSIC_FROM
envelope = [(0, 0), (1.5, 1), (quiet_from, 1), (quiet_from + 0.6, 0), (quiet_to - 0.2, 0), (quiet_to + 0.6, 1), (clock - MUSIC_FROM - 3.5, 1), (clock - MUSIC_FROM, 0)]
points = ",".join(f'{{"t":{at:g},"v":{level}}}' for at, level in envelope)
(PROJECT / "index.html").write_text(f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: #050505; }}
      #root {{ position: relative; width: 100%; height: 100%; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{clock}" data-width="1920" data-height="1080">
{chr(10).join(hosts)}
      <audio id="music" class="clip" data-start="{MUSIC_FROM}" data-duration="{clock - MUSIC_FROM}" data-track-index="6" data-volume="0.8" src="assets/audio/bed.m4a" data-automation='{{"version":1,"lanes":[{{"target":"volume","points":[{points}]}}]}}'></audio>
    </div>
    <script>
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
""")
print("film:", clock, "s")
print("scenes:", ", ".join(sorted(path.stem for path in OUT.glob("*.html"))))
