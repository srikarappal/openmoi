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


FEED = '<svg class="mark" viewBox="0 0 24 24" fill="none" stroke="#232720" stroke-width="2.4" stroke-linecap="round"><path d="M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14" /><circle cx="6" cy="18" r="1.7" fill="#232720" stroke="none" /></svg>'


def site_mark(source: str) -> str:
    """A source's own mark; Mail and a plain feed belong to no company, so theirs are drawn."""
    return {"mail": MAIL, "feed": FEED}.get(source) or f'<img class="mark" src="assets/logos/{source}.svg" alt="" />'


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
ENTER = {"link": "soft", "live": "iris 1325 540", "day": "cut", "forms": "push", "clusters": "push", "rules": "push", "slow": "push", "end": "push", "file": "push", "promises": "push", "way": "iris 1400 490", "lockup": "fade", "opening": "cut"}
SECONDS = {"link": 8, "live": 12, "day": 12, "forms": 31.5, "clusters": 10, "rules": 12, "slow": 8, "end": 6, "file": 12, "promises": 9, "way": 10, "lockup": 6}
LEAVES_UP = ("day", "forms", "clusters", "rules", "slow", "end", "file")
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
        lines.append(f'      tl.to("#{scene_id}-content", {{ y: -80, opacity: 0, duration: 0.38, ease: "power2.in" }}, {SECONDS[scene_id] - 0.4:g});')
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


def sound(sound_id: str, name: str, start: float, seconds: float, volume: float, lane: int = 8) -> str:
    """A sound for something that happens on screen, timed from the scene's own start. Few and exact. Two that
    overlap sit on two lanes."""
    basis = ' data-hf-media-start-basis="local"' if start else ""
    return f'      <audio id="{sound_id}" class="clip" data-start="{start:g}" data-duration="{seconds:g}"{basis} data-track-index="{lane}" data-volume="{volume:g}" src="assets/audio/sfx/{name}.mp3"></audio>'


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
{chr(10).join(sound(f"live-s{index + 1}", "pop", 0.55 + index * 0.5, 0.7, 0.16, 8 + index % 2) for index in range(len(LIVE)))}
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
sources_row = "".join(site_mark(source) for source in ("x", "linkedin", "instagram", "youtube", "feed"))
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
        <video id="day-video" class="clip" data-start="3.3" data-duration="8.6" data-hf-media-start-basis="local" data-track-index="2" src="assets/video/day.mp4" playsinline data-has-audio="true" data-volume="0.75"></video>
      </div>
{sound("day-s1", "typing", 0.8, 1.5, 1.4)}
{sound("day-s2", "click", 2.5, 0.36, 0.45)}
      <div id="day-under"><span class="title">Your day</span><span class="long">24 seconds, made by openMoi</span>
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
      tl.fromTo("#day-under", {{ opacity: 0, y: 16 }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power2.out" }}, 3.6);
""",
)

# ---------------------------------------------------------------- forms: the same day, in every form
# One stage. The day that was just a video is asked for again and again, and the same posts take each shape.
FORMS = [("audio", "audio", 0.0), ("paper", "a newspaper", 5.9), ("table", "a table", 9.6), ("cards", "flashcards", 13.0), ("comic", "a comic", 16.7), ("lang", "Spanish", 20.3), ("poster", "a poster", 23.8)]
ANY_FROM = 27.3
SWAP = 0.4
bars = "".join(f'<i style="height: {30 + int(150 * abs(((index * 37) % 23) / 23 - 0.5) * 2 * (0.55 + 0.45 * ((index * 13) % 7) / 7))}px"></i>' for index in range(72))


def grey(rows: int) -> str:
    """Lines of body text, as a paper's columns look from across a room."""
    return "".join(f'<i style="width: {[100, 96, 99, 91, 97, 62][index % 6]}%"></i>' for index in range(rows))


TABLE = [
    ("Maya Okafor", "First week at the tide lab", "linkedin", "LinkedIn", "9:12"),
    ("Maya Okafor", "Low tide at 6:40 tomorrow", "x", "X", "8:40"),
    ("Dev Patel", "The new chip: 9 watts where 40 stood", "x", "X", "8:05"),
    ("Dev Patel", "A week with the new chip", "youtube", "YouTube", "7:30"),
    ("Lena Fischer", "Marathon, week 9: twenty miles", "feed", "her own site", "Sunday"),
]
ARTS = {
    "audio": f"""        <div id="forms-audio-art" class="art">
          <div class="say title">Your day in brief</div>
          <div class="sub">35 seconds. Seven posts from five sources, read to you.</div>
          <div class="wave">{bars}</div>
          <div class="wave" id="forms-played" style="clip-path: inset(0 100% 0 0);">{bars}</div>
        </div>""",
    "paper": f"""        <div id="forms-paper-art" class="art">
          <div class="bs-rule"></div><div class="bs-name">The Daily Moi</div>
          <div class="bs-date"><span>made for one reader</span><span>your edition, 7:00</span><span>no ads, by construction</span></div><div class="bs-rule"></div>
          <div class="bs-cols">
            <div><div class="bs-lead">A first week at the tide lab</div><img class="bs-art" src="assets/img/morning.png" alt="" /><div class="bs-text">{grey(4)}</div></div>
            <div><div class="bs-head">Nine watts where forty stood</div><div class="bs-text">{grey(7)}</div><div class="bs-head">Low tide at 6:40. Bring boots.</div><div class="bs-text">{grey(5)}</div></div>
            <div><div class="bs-head">Twenty miles, three weeks to go</div><div class="bs-text">{grey(7)}</div><div class="bs-head">Who drives on Sunday?</div><div class="bs-text">{grey(5)}</div></div>
          </div>
        </div>""",
    "table": '        <div id="forms-table-art" class="art">\n          <div class="tr head"><span>Who</span><span>What</span><span>From</span><span>When</span></div>\n'
    + "\n".join(f'          <div class="tr row"><span class="who">{who}</span><span>{what}</span><span class="from">{site_mark(source)}{site}</span><span>{when}</span></div>' for who, what, source, site, when in TABLE)
    + "\n        </div>",
    "cards": """        <div id="forms-cards-art" class="art">
          <div class="flash back2"></div><div class="flash back1"></div>
          <div class="flash" id="forms-flip">
            <div class="side"><div class="from" data-layout-allow-overlap>1 of 5, from Maya on X</div><div class="q" data-layout-allow-overlap>When is low tide tomorrow?</div></div>
            <div class="side turned"><div class="from" data-layout-allow-overlap>answer</div><div class="q" data-layout-allow-overlap>6:40. Bring boots.</div></div>
          </div>
        </div>""",
    "comic": """        <div id="forms-comic-art" class="art">
          <div class="panel one" id="forms-p1"><div class="bubble">Low tide at 6:40.</div><div class="face maya">M</div></div>
          <div class="panel two" id="forms-p2"><div class="bubble">Nine watts!</div><div class="face dev">D</div></div>
          <div class="panel three" id="forms-p3"><div class="bubble">Twenty miles.</div><div class="face lena">L</div><div class="caption">Nobody shouted. A good day.</div></div>
        </div>""",
    "lang": f"""        <div id="forms-lang-art" class="art card">
          <div class="who"><div class="face maya">M</div><div><div class="name">Maya Okafor</div><div class="handle">@mayaokafor</div></div>{site_mark("x")}</div>
          <div class="langwords"><div class="w" id="forms-en">Low tide at 6:40 tomorrow. Bring boots.</div><div class="w" id="forms-es">Marea baja mañana a las 6:40. Trae botas.</div></div>
          <div id="forms-es-note">as she wrote it, now in Spanish</div>
        </div>""",
    "poster": """        <div id="forms-poster-art" class="art">
          <div class="poster dark" id="forms-po1"></div><div class="poster warm" id="forms-po2"></div>
          <div class="poster main" id="forms-po3"><div class="count">3</div><div class="head">things worth<br />your morning</div>
            <div class="list"><div><b>1</b>Maya's first week at the tide lab</div><div><b>2</b>Dev's nine watt chip</div><div><b>3</b>Lena's twenty miles</div></div>
            <img class="strip" src="assets/img/morning.png" alt="" /></div>
        </div>""",
}
forms_body, forms_script = [], []
forms_body.append(f'      <div id="forms-of"><span class="say day">My day</span><span class="count">7 posts from 5 sources</span>{sources_row}</div>')
for index, (name, asked, start) in enumerate(FORMS):
    shows = start + SWAP if index else 0
    until = (FORMS[index + 1][2] + SWAP) if index + 1 < len(FORMS) else ANY_FROM
    forms_body.append(f'      <div class="clip form" id="forms-{name}" data-start="{shows:g}" data-duration="{until - shows:g}" data-track-index="1">\n{ARTS[name]}\n      </div>')
    forms_script.append(f'      tl.fromTo("#forms-{name}-art", {{ opacity: 0, y: 44, scale: 0.975 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "power3.out" }}, {shows + 0.02:g});')
    forms_script.append(f'      tl.to("#forms-{name}-art", {{ opacity: 0, y: -30, duration: 0.26, ease: "power1.in" }}, {until - 0.28:g});')
    # The line that asks for it is typed just before the day takes that shape.
    forms_script.append(f'      tl.set("#forms-t{index + 1}", {{ opacity: 1 }}, {start + 0.02:g});')
    forms_script.append(f'      tl.to("#forms-t{index + 1}", {{ clipPath: "inset(0 0% 0 0)", duration: 0.4, ease: "steps({len(asked)})" }}, {start + 0.04:g});')
    forms_script.append(f'      tl.fromTo("#forms-caret", {{ x: 0 }}, {{ x: {18 * len(asked)}, duration: 0.4, ease: "steps({len(asked)})", immediateRender: {"true" if index == 0 else "false"} }}, {start + 0.04:g});')
    if index + 1 < len(FORMS):
        forms_script.append(f'      tl.set("#forms-t{index + 1}", {{ opacity: 0 }}, {FORMS[index + 1][2]:g});')
    forms_body.append(f'      <audio id="forms-k{index + 1}" class="clip" data-start="{start + 0.05:g}" data-duration="0.43" data-hf-media-start-basis="local" data-track-index="8" data-volume="0.3" src="assets/audio/sfx/key-press.mp3"></audio>')
typed_spans = "".join(f'<span class="typedrule" id="forms-t{index + 1}" style="clip-path: inset(0 100% 0 0);">{asked}</span>' for index, (_, asked, _) in enumerate(FORMS))
forms_body += [
    '      <audio id="forms-audio-clip" class="clip" data-start="1" data-duration="4.6" data-hf-media-start-basis="local" data-track-index="5" data-volume="0.75" src="assets/audio/morning.m4a"></audio>',
    f'      <div class="cmd" id="forms-cmd"><b>/as&nbsp;</b><div class="slot">{typed_spans}<span class="caret" id="forms-caret"></span></div></div>',
    f'      <div id="forms-any" class="clip" data-start="{ANY_FROM}" data-duration="{SECONDS["forms"] - ANY_FROM:g}" data-track-index="1">',
    '        <div class="say" id="forms-any-a">Any content. Any form.</div>',
    '        <div class="say" id="forms-any-b"><em>Anything as anything.</em></div>',
    "      </div>",
]
flip_at, spanish_at = FORMS[3][2] + SWAP + 1.5, FORMS[5][2] + SWAP + 1.3
forms_script += [
    '      tl.to("#forms-played", { clipPath: "inset(0 38% 0 0)", duration: 4.6, ease: "none" }, 1);',
    f'      tl.fromTo("#forms-table-art .row", {{ opacity: 0, y: 22 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: "power2.out", stagger: 0.09 }}, {FORMS[2][2] + SWAP + 0.15:g});',
    f'      tl.to("#forms-flip", {{ rotationY: 180, duration: 0.65, ease: "power2.inOut" }}, {flip_at:g});',
    *[f'      tl.fromTo("#forms-p{number}", {{ opacity: 0, scale: 0.7, rotation: {turn} }}, {{ opacity: 1, scale: 1, rotation: {turn}, duration: 0.45, ease: "back.out(1.5)" }}, {FORMS[4][2] + SWAP + 0.1 + (number - 1) * 0.32:g});' for number, turn in ((1, -2), (2, 1.5), (3, -1))],
    f'      tl.to("#forms-en", {{ opacity: 0, y: -46, duration: 0.45, ease: "power2.in" }}, {spanish_at:g});',
    f'      tl.fromTo("#forms-es", {{ opacity: 0, y: 46 }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }}, {spanish_at + 0.3:g});',
    f'      tl.to("#forms-es-note", {{ opacity: 1, duration: 0.4 }}, {spanish_at + 0.6:g});',
    *[f'      tl.fromTo("#forms-po{number}", {{ y: 900, rotation: {turn * 0.4} }}, {{ y: 0, rotation: {turn}, duration: 0.8, ease: "expo.out" }}, {FORMS[6][2] + SWAP + 0.02 + (number - 1) * 0.09:g});' for number, turn in ((1, -9), (2, 6), (3, -2))],
    f'      tl.to("#forms-cmd, #forms-of", {{ opacity: 0, duration: 0.3, ease: "power1.in" }}, {ANY_FROM - 0.3:g});',
    f'      tl.fromTo("#forms-any-a", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, {ANY_FROM + 0.2:g});',
    f'      tl.fromTo("#forms-any-b", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, {ANY_FROM + 1.5:g});',
]
scene(
    "forms",
    """
    #forms-of { position: absolute; left: 110px; top: 58px; display: flex; align-items: center; gap: 16px; }
    #forms-of .day { font-size: 50px; margin-right: 8px; }
    #forms-of .count { font: 400 28px "Inter", sans-serif; color: var(--muted); margin-right: 8px; }
    #forms-of .mark { width: 34px; height: 34px; object-fit: contain; }
    .form { position: absolute; inset: 0; }
    #forms-cmd { left: 560px; top: 958px; width: 800px; z-index: 5; }
    #forms-cmd b { color: var(--rust); font-weight: 500; }
    #forms-cmd .slot { position: relative; height: 40px; flex: 1; }
    .typedrule { position: absolute; left: 0; top: 0; line-height: 40px; opacity: 0; }
    #forms-cmd .caret { position: absolute; left: 0; top: 1px; }
    #forms-audio-art { position: absolute; left: 260px; top: 300px; width: 1400px; height: 430px; border-radius: 26px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 20px 60px rgba(35, 39, 32, .1); padding: 48px 56px; }
    #forms-audio-art .title { font-size: 58px; }
    #forms-audio-art .sub { margin-top: 10px; }
    .wave { position: absolute; left: 56px; right: 56px; bottom: 44px; height: 190px; display: flex; align-items: center; gap: 8px; }
    .wave i { flex: 1; border-radius: 6px; background: var(--line); }
    #forms-played i { background: var(--rust); }
    #forms-paper-art { position: absolute; left: 330px; top: 160px; width: 1260px; height: 760px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 24px 70px rgba(35, 39, 32, .14); padding: 30px 46px; }
    .bs-rule { height: 3px; background: var(--ink); }
    .bs-name { font: 600 84px/1.1 "Fraunces", serif; letter-spacing: -0.02em; text-align: center; padding: 8px 0 4px; }
    .bs-date { display: flex; justify-content: space-between; font: 400 22px "Inter", sans-serif; color: var(--muted); padding: 0 4px 10px; }
    .bs-cols { display: grid; grid-template-columns: 1.3fr 1fr 1fr; gap: 36px; margin-top: 22px; }
    .bs-lead { font: 500 44px/1.06 "Fraunces", serif; letter-spacing: -0.02em; margin-bottom: 14px; }
    .bs-head { font: 500 30px/1.12 "Fraunces", serif; letter-spacing: -0.01em; margin: 4px 0 10px; }
    .bs-art { width: 100%; height: 220px; object-fit: cover; display: block; }
    .bs-text { margin: 12px 0 18px; }
    .bs-text i { display: block; height: 9px; margin: 9px 0; border-radius: 5px; background: #dcd6c8; }
    #forms-table-art { position: absolute; left: 230px; top: 230px; width: 1460px; background: var(--panel); border: 1px solid var(--line); border-radius: 18px; box-shadow: 0 20px 60px rgba(35, 39, 32, .08); padding: 10px 0; }
    .tr { display: grid; grid-template-columns: 300px 1fr 280px 150px; align-items: center; padding: 22px 36px; font: 400 30px "Inter", sans-serif; }
    .tr.row { border-top: 1px solid var(--line); }
    .tr.head { font: 600 24px "Inter", sans-serif; color: var(--muted); padding-bottom: 16px; }
    .tr .who { font-weight: 600; }
    .tr .from { display: flex; align-items: center; gap: 12px; }
    .tr .from .mark { width: 30px; height: 30px; object-fit: contain; }
    #forms-cards-art { position: absolute; left: 460px; top: 240px; width: 1000px; height: 540px; perspective: 2200px; }
    .flash { position: absolute; inset: 0; border-radius: 28px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 16px 44px rgba(35, 39, 32, .1); }
    .flash.back2 { left: 44px; top: 44px; right: -44px; bottom: -44px; background: #efe9da; }
    .flash.back1 { left: 22px; top: 22px; right: -22px; bottom: -22px; background: #f6f1e4; }
    #forms-flip { transform-style: preserve-3d; }
    .side { position: absolute; inset: 0; padding: 60px 72px; border-radius: 28px; background: var(--panel); backface-visibility: hidden; display: grid; align-content: center; gap: 22px; }
    .side.turned { transform: rotateY(180deg); }
    .side .from { font: 400 26px "JetBrains Mono", monospace; color: var(--rust); }
    .side .q { font: 400 76px/1.08 "Fraunces", serif; letter-spacing: -0.028em; }
    #forms-comic-art { position: absolute; left: 170px; top: 230px; width: 1580px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 38px; }
    .panel { position: relative; height: 570px; border: 5px solid var(--ink); border-radius: 10px; overflow: hidden; }
    .panel.one { background: #f5e6d0; } .panel.two { background: #dfe9dc; } .panel.three { background: #dde0ee; }
    .bubble { position: absolute; left: 34px; right: 34px; top: 38px; padding: 24px 28px; border: 4px solid var(--ink); border-radius: 30px; background: #fffdf7; font: 700 40px/1.15 "Inter", sans-serif; }
    .bubble::after { content: ""; position: absolute; left: 50%; bottom: -26px; margin-left: -6px; width: 24px; height: 24px; background: #fffdf7; border-right: 4px solid var(--ink); border-bottom: 4px solid var(--ink); transform: rotate(45deg) skew(12deg, 12deg); }
    .panel .face { position: absolute; left: 50%; top: 250px; margin-left: -100px; width: 200px; height: 200px; border-radius: 50%; display: grid; place-items: center; font: 600 92px "Inter", sans-serif; color: #fffdf7; border: 5px solid var(--ink); }
    .caption { position: absolute; left: 0; right: 0; bottom: 0; padding: 14px 18px; background: var(--ink); color: #fcf8ef; font: 600 27px "Inter", sans-serif; text-align: center; }
    #forms-lang-art { left: 400px; top: 310px; width: 1120px; padding: 40px 50px 44px; }
    #forms-lang-art .face { width: 60px; height: 60px; font-size: 28px; }
    #forms-lang-art .name { font-size: 30px; } #forms-lang-art .handle { font-size: 24px; } #forms-lang-art .mark { width: 40px; height: 40px; }
    .langwords { position: relative; height: 150px; margin-top: 18px; }
    .langwords .w { position: absolute; left: 0; top: 0; font: 400 56px/1.22 "Fraunces", serif; letter-spacing: -0.02em; }
    #forms-es { opacity: 0; }
    #forms-es-note { margin-top: 18px; font: 400 26px "Inter", sans-serif; color: var(--rust); opacity: 0; }
    .poster { position: absolute; left: 650px; top: 130px; width: 620px; height: 790px; border-radius: 6px; box-shadow: 0 24px 60px rgba(35, 39, 32, .18); }
    .poster.dark { background: var(--ink); } .poster.warm { background: var(--rust); }
    .poster.main { background: var(--panel); padding: 40px 46px; }
    .poster .count { font: 400 250px/0.86 "Fraunces", serif; letter-spacing: -0.04em; color: var(--rust); }
    .poster .head { font: 400 56px/1.04 "Fraunces", serif; letter-spacing: -0.028em; margin-top: 10px; }
    .poster .list { margin-top: 26px; display: grid; gap: 12px; font: 400 27px/1.25 "Inter", sans-serif; }
    .poster .list b { color: var(--rust); margin-right: 14px; }
    .poster .strip { position: absolute; left: 46px; bottom: 44px; width: 528px; height: 150px; object-fit: cover; border-radius: 4px; }
    #forms-any { position: absolute; inset: 0; z-index: 6; background: var(--paper); }
    #forms-any-a, #forms-any-b { position: absolute; left: 200px; font-size: 118px; }
    #forms-any-a { top: 330px; }
    #forms-any-b { top: 500px; }
""",
    "\n".join(forms_body) + "\n",
    "\n".join(forms_script),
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
    cluster_cards.append(card(f"clusters-{card_id}", person, source, words, x, y, " width: 400px;").replace('<div class="card"', '<div class="card" data-layout-allow-occlusion').replace('<div class="words">', '<div class="words" data-layout-allow-overlap>'))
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
{chr(10).join(sound(f"rules-s{index * 2 + 1}", "typing", 0.7 + index * 2.5, 0.9, 1.4) + chr(10) + sound(f"rules-s{index * 2 + 2}", "click", 1.8 + index * 2.5, 0.36, 0.4) for index in range(len(said)))}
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
    """      tl.fromTo("#slow-card", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, 0.15);
      tl.fromTo("#slow-dial", { opacity: 0, scale: 0.9 }, { opacity: 1, scale: 1, duration: 0.5, ease: "power3.out" }, 0.4);
      tl.to("#slow-ring", { strokeDashoffset: 0, autoRound: false, duration: 3.1, ease: "none" }, 1.0);
      tl.to("#slow-hours, #slow-held", { opacity: 0, duration: 0.2 }, 4.1);
      tl.to("#slow-now", { opacity: 1, duration: 0.3 }, 4.25);
      tl.to("#slow-card", { y: -10, duration: 0.45, ease: "power2.out" }, 4.3);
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

# ---------------------------------------------------------------- file: what you said is a text file, and it is yours
FILE_ROWS = ["# Feed", "", "## Sources", "* X home timeline", "* LinkedIn feed", "* YouTube: @devp", "* Mail: inbox", "", "## Rules", "* No extreme politics.", "* No violence."]
FILE_LINES = [("file-l1", "Your algorithm<br />is a text file.", 2.6, 5.0), ("file-l2", "Read it.", 5.2, 6.5), ("file-l3", "Edit it.", 6.7, 8.2), ("file-l4", "Delete it.", 8.4, 9.8), ("file-l5", "<em>It's yours.</em>", 10.0, 99)]
rows = "\n".join(f'          <div class="row{" h" if text.startswith("#") else ""}">{text or "&nbsp;"}</div>' for text in FILE_ROWS)
scene(
    "file",
    """
    #file-say { position: absolute; left: 190px; top: 400px; font-size: 132px; }
    #file-sheet { position: absolute; left: 150px; top: 120px; width: 800px; height: 840px; border-radius: 18px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 24px 70px rgba(35, 39, 32, .12); overflow: hidden; opacity: 0; }
    #file-sheet .bar { padding: 18px 34px; border-bottom: 1px solid var(--line); font: 400 24px "JetBrains Mono", monospace; color: var(--muted); }
    #file-rows { padding: 22px 34px; font: 400 30px/52px "JetBrains Mono", monospace; }
    #file-rows .row { height: 52px; white-space: pre; }
    #file-rows .h { color: var(--rust); font-weight: 600; }
    #file-cut, #file-dot { display: inline-block; }
    #file-caret { display: inline-block; width: 3px; height: 34px; margin-bottom: -6px; background: var(--rust); opacity: 0; }
    .fline { position: absolute; left: 1050px; top: 420px; font-size: 92px; opacity: 0; }
""",
    f"""      <div class="say" id="file-say"><em>You just say it.</em></div>
      <div id="file-sheet">
        <div class="bar">views / feed.md</div>
        <div id="file-rows">
{rows}
          <div class="row" id="file-edit">* Nothing bleak<span id="file-caret"></span><span id="file-cut"> tonight</span><span id="file-dot">.</span></div>
          <div class="row" id="file-gone">* No unboxing.</div>
        </div>
      </div>
{chr(10).join(f'      <div class="say fline" id="{line_id}">{words}</div>' for line_id, words, _, _ in FILE_LINES)}
      <audio id="file-k1" class="clip" data-start="7.25" data-duration="0.43" data-hf-media-start-basis="local" data-track-index="8" data-volume="0.35" src="assets/audio/sfx/key-press.mp3"></audio>
      <audio id="file-k2" class="clip" data-start="9.0" data-duration="0.43" data-hf-media-start-basis="local" data-track-index="8" data-volume="0.35" src="assets/audio/sfx/key-press.mp3"></audio>
""",
    "\n".join(
        [
            '      tl.fromTo("#file-say", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 0.25);',
            '      tl.to("#file-say", { opacity: 0, x: -40, duration: 0.35, ease: "power1.in" }, 2.1);',
            '      tl.fromTo("#file-sheet", { opacity: 0, y: 50 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 2.3);',
            '      tl.fromTo("#file-rows .row", { opacity: 0 }, { opacity: 1, duration: 0.2, stagger: 0.045 }, 2.5);',
            *[
                line
                for line_id, _, shows, hides in FILE_LINES
                for line in (
                    f'      tl.fromTo("#{line_id}", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }}, {shows});',
                    f'      tl.to("#{line_id}", {{ opacity: 0, duration: 0.18 }}, {hides});' if hides < 90 else "",
                )
                if line
            ],
            # Edit it: " tonight" is picked and taken out; the full stop closes up.
            '      tl.to("#file-caret", { opacity: 1, duration: 0.1 }, 6.8);',
            '      tl.to("#file-cut", { backgroundColor: "rgba(181, 64, 27, .26)", duration: 0.2 }, 6.9);',
            '      tl.to("#file-cut", { opacity: 0, duration: 0.12 }, 7.3);',
            '      tl.to("#file-dot", { x: -144, duration: 0.14, ease: "power2.out" }, 7.32);',
            '      tl.to("#file-caret", { opacity: 0, duration: 0.1 }, 8.1);',
            # Delete it: a whole rule is picked, then gone.
            '      tl.to("#file-gone", { backgroundColor: "rgba(181, 64, 27, .26)", duration: 0.2 }, 8.6);',
            '      tl.to("#file-gone", { opacity: 0, duration: 0.2 }, 9.05);',
        ]
    ),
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
        [f'      tl.fromTo("#promises-p{index + 1}", {{ y: 160 }}, {{ y: 0, duration: 0.7, ease: "power4.out" }}, {0.3 + index * 2.6:.1f});' for index in range(3)]
        + [f'      tl.to("#promises-p{index + 1}", {{ opacity: 0.3, duration: 0.5 }}, {0.3 + (index + 1) * 2.6:.1f});' for index in range(2)]
        + ['      tl.to("#promises-p1, #promises-p2", { opacity: 1, duration: 0.6 }, 7.6);']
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
# ---------------------------------------------------------------- opening: who chose what you saw
# One round thing a beat, its year and then one line on a shallow curve. What is heard belongs to what is seen:
# each beat has the sound of its own thing and, where one exists, a real voice of its own time that starts and
# ends inside the beat. The argument is the lines: you chose, then it chose for you.
CX, CY, DISC = 960, 450, 680
NIGHT, TAUPE, STONE = "#050505", "#2b2724", "#cfc9bd"
YEAR_SHOWS = 0.8
# (year, ground, line, seconds, sounds [(file, offset, seconds, volume)], voice (file, offset, seconds) or None)
BEATS = [
    ("1958", NIGHT, "It showed what you asked.", 2.6, [("sfx/ping", 0.0, 1.3, 0.5), ("sfx/ping", 0.9, 1.3, 0.22)], None),
    ("1964", TAUPE, "You pointed.", 2.4, [("sfx/click", 0.1, 0.36, 0.6), ("sfx/click-soft", 0.55, 0.36, 0.45)], None),
    ("1984", STONE, "You opened windows.", 2.6, [("sfx/key-press", 0.1, 0.43, 0.5), ("sfx/key-press", 0.42, 0.43, 0.4), ("sfx/key-press", 0.7, 0.43, 0.45)], None),
    ("1991", NIGHT, "You went anywhere.", 2.8, [("opening/modem", 0.0, 2.3, 0.55)], None),
    ("1998", TAUPE, "You searched.", 2.6, [("sfx/typing", 0.05, 1.5, 2.6), ("sfx/click", 1.6, 0.36, 0.9)], None),
    # The sentence runs over the cut: "a distraction, a diversion," on the phone, "a form of entertainment" on the eye.
    ("2007", NIGHT, "Then it came with you.", 4.95, [("sfx/notification", 0.0, 2.4, 0.3)], ("obama_distraction", 0.2, 6.8)),
    ("2016", NIGHT, "Then it chose for you.", 4.8, [], ("harris_brainstem", 2.35, 2.2)),
]
NATURE = 5.6
FEED_SECONDS, SILENCE_SECONDS, TURN_SECONDS = 10.8, 2.6, 9.6
RING = ["x", "facebook", "instagram", "youtube", "tiktok", "linkedin", "reddit"]

clock, beat_starts = NATURE, []
for beat in BEATS:
    beat_starts.append(round(clock, 2))
    clock += beat[3]
FEED_FROM = round(clock, 2)
SWARM_FROM = beat_starts[-1]
SILENCE_FROM = round(FEED_FROM + FEED_SECONDS, 2)
TURN = round(SILENCE_FROM + SILENCE_SECONDS, 2)
OPENING_SECONDS = math.ceil(TURN + TURN_SECONDS)
# (start, seconds, words, how it is set: over a picture, on a pale ground, or plain)
ARCS = [
    (0.5, 2.2, "Nobody ranked the mountains.", "over"),
    (3.2, 2.0, "Nobody sorted the flowers.", "over"),
    *[(start + YEAR_SHOWS, beat[3] - YEAR_SHOWS, beat[2], "ink" if beat[1] == STONE else "") for start, beat in zip(beat_starts, BEATS)],
    (FEED_FROM + 0.4, 3.3, "A few closed platforms decide what you see.", ""),
    (FEED_FROM + 3.9, 2.6, "In what order.", ""),
    (FEED_FROM + 6.7, 3.2, "With whose ads in between.", ""),
    (SILENCE_FROM + 0.1, SILENCE_SECONDS - 0.1, "You never chose any of it.", ""),
    (TURN + 0.5, 3.2, "We choose.", ""),
]
SOUNDS = [("opening/birds", 0.0, 6.0, 0.9)]
VOICES = []
for start, beat in zip(beat_starts, BEATS):
    SOUNDS += [(name, round(start + offset, 2), seconds, volume) for name, offset, seconds, volume in beat[4]]
    if beat[5]:
        VOICES.append((beat[5][0], round(start + beat[5][1], 2), beat[5][2]))
VOICES += [
    ("harris_slot", round(FEED_FROM + 0.6, 2), 2.8),
    ("harris_scrolling", round(FEED_FROM + 6.4, 2), 4.0),
    # The film's own turn: after "You never chose any of it." a president says the word.
    ("kennedy_moon", round(TURN + 0.3, 2), 3.3),
    ("kennedy_hard", round(TURN + 3.9, 2), 4.4),
]
SOUNDS += [("opening/swarm", SWARM_FROM, round(SILENCE_FROM - SWARM_FROM, 2), 0.6), ("sfx/whoosh-cinematic", round(TURN + 3.0, 2), 5.5, 0.12)]
TAGS = [(1.2, "left", 280, "suggested for you"), (3.6, "right", 250, "ranked for time on site"), (6.4, "left", 600, "sponsored"), (8.0, "right", 630, "trending")]


def mini_post(index: int) -> str:
    """A post of no site in particular: a face, two lines, sometimes a picture, sometimes paid for."""
    paid = {2: "Sponsored", 5: "Suggested for you", 8: "Sponsored", 11: "Promoted", 14: "Sponsored"}.get(index, "")
    tint = ["#c9d6df", "#e2c9b0", "#b9cbb5", "#d8c3d6", "#e6d49a"][index % 5]
    picture = f'<div class="mp-pic" style="background: {tint};"></div>' if index % 3 != 1 else ""
    label = f'<div class="mp-paid">{paid}</div>' if paid else ""
    return f'<div class="mp"><div class="mp-who"><i style="background: {tint};"></i><b></b><s></s></div>{label}<div class="mp-line"></div><div class="mp-line short"></div>{picture}<div class="mp-acts"><u></u><u></u><u></u></div></div>'


opening_body = [
    '      <svg id="opening-defs" width="0" height="0"><defs><path id="opening-arc" d="M 240 676.7 A 1150 1150 0 0 0 1680 676.7" /></defs></svg>',
    *[f'      <div class="clip ground" id="opening-g{beat[0]}" data-start="{start}" data-duration="{beat[3]}" data-track-index="0" style="background: {beat[1]};"></div>' for start, beat in zip(beat_starts, BEATS) if beat[1] != NIGHT],
    *[f'      <div class="clip cast" id="opening-cast{beat[0]}" data-start="{start}" data-duration="{beat[3]}" data-track-index="0"></div>' for start, beat in zip(beat_starts, BEATS) if beat[1] == STONE],
    '      <div id="opening-world">',
    '        <video id="opening-mountain" class="clip" data-start="0" data-duration="2.8" data-track-index="1" src="assets/video/mountain.mp4" muted playsinline></video>',
    '        <video id="opening-flowers" class="clip" data-start="2.8" data-duration="2.8" data-hf-media-start-basis="local" data-track-index="1" src="assets/video/flowers.mp4" muted playsinline></video>',
    "      </div>",
    '      <div id="opening-disc">',
]
opening_script = [
    f'      gsap.set("#opening-world", {{ clipPath: "circle(1300px at {CX}px {CY}px)" }});',
    f'      tl.to("#opening-world", {{ clipPath: "circle({DISC // 2}px at {CX}px {CY}px)", duration: 0.55, ease: "power3.inOut" }}, {NATURE - 0.55});',
]
for index, (start, beat) in enumerate(zip(beat_starts, BEATS)):
    name, seconds = beat[0], beat[3]
    turn = 1.6 if index % 2 else -1.6
    opening_body.append(f'        <div class="clip beat" id="opening-{name}" data-start="{start}" data-duration="{seconds}" data-track-index="1"><img id="opening-{name}-img" src="assets/img/opening/{name}.jpg" alt="" /></div>')
    opening_script.append(f'      tl.fromTo("#opening-{name}-img", {{ scale: 1.04, rotation: {-turn} }}, {{ scale: 1.12, rotation: {turn}, duration: {seconds}, ease: "none" }}, {start});')
opening_body += [
    f'        <div class="clip" id="opening-feed" data-start="{FEED_FROM}" data-duration="{TURN + 1.3 - FEED_FROM:g}" data-track-index="1"><div id="opening-column">' + "".join(mini_post(index) for index in range(18)) + "</div></div>",
    f'        <div class="clip" id="opening-shade" data-start="{NATURE}" data-duration="{TURN + 0.6 - NATURE:g}" data-track-index="4"></div>',
    '        <div id="opening-paper"></div>',
    "      </div>",
]
for start, beat in zip(beat_starts, BEATS):
    tone = " ink" if beat[1] == STONE else ""
    opening_body.append(f'      <div class="clip year{tone}" id="opening-y{beat[0]}" data-start="{start}" data-duration="{YEAR_SHOWS}" data-track-index="2">{beat[0]}</div>')
for index, (start, seconds, words, setting) in enumerate(ARCS):
    spans = "".join(f'<tspan id="opening-a{index + 1}w{position + 1}" class="word" data-layout-allow-overlap>{word}{" " if position < len(words.split()) - 1 else ""}</tspan>' for position, word in enumerate(words.split()))
    opening_body.append(
        f'      <svg class="clip arcline{" " + setting if setting else ""}" id="opening-a{index + 1}" data-start="{start:g}" data-duration="{seconds:g}" data-track-index="3" viewBox="0 0 1920 1080">'
        f'<text xml:space="preserve"><textPath href="#opening-arc" startOffset="50%" text-anchor="middle">{spans}</textPath></text></svg>'
    )
    for position in range(len(words.split())):
        opening_script.append(f'      tl.to("#opening-a{index + 1}w{position + 1}", {{ opacity: 1, duration: 0.26, ease: "power1.out" }}, {start + 0.04 + position * 0.13:.2f});')
for index, (offset, side, top, words) in enumerate(TAGS):
    place = "right: 1420px; text-align: right;" if side == "left" else "left: 1420px;"
    opening_body.append(f'      <div class="tag {side}" id="opening-t{index + 1}" style="top: {top}px; {place}">{words}</div>')
    opening_script.append(f'      tl.to("#opening-t{index + 1}", {{ opacity: 1, duration: 0.4, ease: "power2.out" }}, {FEED_FROM + offset:.2f});')
for index, site in enumerate(RING):
    angle = math.radians(-165 + index * 25)
    left, top = CX + 400 * math.cos(angle) - 42, CY + 400 * math.sin(angle) - 42
    opening_body.append(f'      <div class="chip" id="opening-chip{index + 1}" style="left: {left:.0f}px; top: {top:.0f}px;"><img src="assets/logos/{site}.svg" alt="" /></div>')
    opening_script.append(f'      tl.to("#opening-chip{index + 1}", {{ opacity: 1, scale: 1, duration: 0.4, ease: "back.out(1.6)" }}, {FEED_FROM + 0.5 + index * 0.4:.2f});')
    opening_script.append(f'      tl.to("#opening-chip{index + 1}", {{ x: {-56 * math.cos(angle):.0f}, y: {-56 * math.sin(angle):.0f}, duration: {FEED_SECONDS + SILENCE_SECONDS - 3.5:g}, ease: "none" }}, {FEED_FROM + 3.5:.2f});')
for index, (name, start, seconds) in enumerate(VOICES):
    opening_body.append(f'      <audio id="opening-v{index + 1}" class="clip" data-start="{start}" data-duration="{seconds}" data-hf-media-start-basis="local" data-track-index="5" data-volume="1" src="assets/audio/opening/{name}.m4a"></audio>')
for index, (name, start, seconds, volume) in enumerate(SOUNDS):
    kind = "m4a" if name.startswith("opening/") else "mp3"
    basis = ' data-hf-media-start-basis="local"' if start else ""
    opening_body.append(f'      <audio id="opening-s{index + 1}" class="clip" data-start="{start}" data-duration="{seconds}"{basis} data-track-index="{7 + index % 2}" data-volume="{volume}" src="assets/audio/{name}.{kind}"></audio>')
opening_body += [
    '      <div class="fine" id="opening-fine">Marks belong to their owners. openMoi is not affiliated with them.</div>',
    '      <div class="say" id="opening-ask">What if the window were <em>yours?</em></div>',
    '      <div class="say" id="opening-any">See anything. <em>As anything.</em></div>',
    '      <div id="opening-vignette" data-layout-ignore></div>',
    '      <div id="opening-grain" data-layout-ignore><div class="grain-texture"></div></div>',
]
opening_script += [
    '      gsap.set("#opening .chip", { scale: 0.6 });',
    f'      tl.fromTo("#opening-column", {{ y: 0 }}, {{ y: -2300, duration: {TURN + 1.3 - FEED_FROM:g}, ease: "none" }}, {FEED_FROM});',
    f'      tl.to("#opening-disc", {{ scale: 0.84, duration: {FEED_SECONDS - 1:g}, ease: "none" }}, {FEED_FROM + 1});',
    f'      tl.to("#opening-fine", {{ opacity: 0.6, duration: 0.5 }}, {FEED_FROM + 1});',
    # The turn: the feed goes out of the disc and leaves it white, like a moon, while a president says "We choose".
    f'      tl.to("#opening .chip, #opening .tag, #opening-fine, #opening-shade", {{ opacity: 0, duration: 0.6, ease: "power1.in" }}, {TURN});',
    f'      tl.to("#opening-paper", {{ opacity: 1, duration: 1.0, ease: "power2.inOut" }}, {TURN + 0.2});',
    f'      tl.to("#opening-grain, #opening-vignette", {{ opacity: 0, duration: 1.2, ease: "power1.in" }}, {TURN + 3.6});',
    f'      tl.to("#opening-disc", {{ scale: 4.6, duration: 1.9, ease: "power3.inOut" }}, {TURN + 3.8});',
    f'      tl.fromTo("#opening-ask", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }}, {TURN + 5.8});',
    f'      tl.fromTo("#opening-any", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }}, {TURN + 7.9});',
]
scene(
    "opening",
    f"""
    .night {{ position: absolute; inset: 0; background: {NIGHT}; color: #ece4d0; font-family: "Inter", sans-serif; }}
    .ground {{ position: absolute; inset: 0; }}
    #opening-world {{ position: absolute; inset: 0; }}
    #opening-world video {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; object-fit: cover; }}
    #opening-disc {{ position: absolute; left: {CX - DISC // 2}px; top: {CY - DISC // 2}px; width: {DISC}px; height: {DISC}px; border-radius: 50%; overflow: hidden; }}
    .cast {{ position: absolute; left: {CX - DISC // 2 + 14}px; top: {CY - DISC // 2 + 30}px; width: {DISC - 28}px; height: {DISC - 28}px; border-radius: 50%; box-shadow: 0 40px 90px rgba(20, 16, 12, .5); }}
    .beat {{ position: absolute; inset: 0; background: #0b0b0b; }}
    .beat img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    #opening-shade {{ position: absolute; inset: 0; border-radius: 50%; background: radial-gradient(circle, rgba(0, 0, 0, 0) 60%, rgba(0, 0, 0, .34) 100%); box-shadow: inset 0 0 0 2px rgba(255, 255, 255, .09); }}
    #opening-feed {{ position: absolute; inset: 0; background: #e9e6df; }}
    #opening-column {{ position: absolute; left: 110px; top: 30px; width: 460px; display: grid; gap: 18px; }}
    .mp {{ background: #fff; border-radius: 14px; padding: 16px 18px; display: grid; gap: 11px; }}
    .mp-who {{ display: flex; align-items: center; gap: 11px; }}
    .mp-who i {{ width: 40px; height: 40px; border-radius: 50%; }}
    .mp-who b {{ width: 140px; height: 13px; border-radius: 7px; background: #3a3a3a; }}
    .mp-who s {{ width: 64px; height: 11px; border-radius: 6px; background: #c8c8c8; }}
    .mp-paid {{ font: 600 19px "Inter", sans-serif; color: #7a7a7a; }}
    .mp-line {{ height: 12px; border-radius: 6px; background: #d5d5d5; }}
    .mp-line.short {{ width: 62%; }}
    .mp-pic {{ height: 170px; border-radius: 9px; }}
    .mp-acts {{ display: flex; gap: 24px; }}
    .mp-acts u {{ width: 48px; height: 11px; border-radius: 6px; background: #dedede; }}
    #opening-paper {{ position: absolute; inset: 0; background: #fcf8ef; opacity: 0; }}
    .year {{ position: absolute; left: 0; right: 0; top: 806px; text-align: center; font: italic 500 116px/1 "Fraunces", serif; letter-spacing: -0.01em; color: #ece4d0; }}
    .year.ink {{ color: #2a2622; }}
    .arcline {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; }}
    .arcline text {{ font: 500 72px "Fraunces", serif; fill: #ece4d0; letter-spacing: 0.005em; }}
    .arcline.ink text {{ fill: #2a2622; }}
    .arcline.over text {{ paint-order: stroke; stroke: rgba(12, 10, 8, .42); stroke-width: 7px; stroke-linejoin: round; }}
    .arcline .word {{ opacity: 0; }}
    .tag {{ position: absolute; font: 400 30px/1.2 "Inter", sans-serif; color: #ece4d0; opacity: 0; }}
    .tag::after {{ content: ""; position: absolute; top: 18px; width: 54px; height: 1px; background: #8a8474; }}
    .tag.left::after {{ left: calc(100% + 14px); }}
    .tag.right::after {{ right: calc(100% + 14px); }}
    .chip {{ position: absolute; width: 84px; height: 84px; border-radius: 50%; background: #fcf8ef; display: grid; place-items: center; opacity: 0; }}
    .chip img {{ width: 46px; height: 46px; object-fit: contain; }}
    #opening-fine {{ position: absolute; left: 0; right: 0; top: 1022px; text-align: center; color: #8a8474; opacity: 0; }}
    #opening-ask, #opening-any {{ position: absolute; left: 0; right: 0; text-align: center; color: #232720; opacity: 0; }}
    #opening-ask {{ top: 390px; font-size: 100px; }}
    #opening-any {{ top: 546px; font-size: 66px; }}
    #opening-ask em, #opening-any em {{ color: #b5401b; }}
    #opening-vignette {{ position: absolute; inset: 0; z-index: 90; background: radial-gradient(ellipse at center, transparent 52%, rgba(0, 0, 0, .46) 100%); }}
    #opening-grain {{ position: absolute; inset: 0; z-index: 100; overflow: hidden; mix-blend-mode: overlay; }}
    @keyframes opening-grain-noise {{ 0%, 100% {{ transform: translate(0, 0); }} 10% {{ transform: translate(-5%, -5%); }} 20% {{ transform: translate(-10%, 5%); }} 30% {{ transform: translate(5%, -10%); }} 40% {{ transform: translate(-5%, 15%); }} 50% {{ transform: translate(-10%, 5%); }} 60% {{ transform: translate(15%, 0); }} 70% {{ transform: translate(0, 10%); }} 80% {{ transform: translate(-15%, 0); }} 90% {{ transform: translate(10%, 5%); }} }}
    #opening-grain .grain-texture {{ position: absolute; top: -50%; left: -50%; width: 200%; height: 200%; background: url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.65' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noise)'/%3E%3C/svg%3E"); background-size: 260px 260px; opacity: 0.55; animation: opening-grain-noise 0.5s steps(1) infinite; }}
""",
    "\n".join(opening_body) + "\n",
    "\n".join(opening_script),
    ground="night",
)

SECONDS["opening"] = OPENING_SECONDS

# ---------------------------------------------------------------- the film: every scene in order, the music under it
FILM = [(name, SECONDS[name]) for name in ("opening", "link", "live", "day", "forms", "clusters", "rules", "slow", "end", "file", "promises", "way", "lockup")]
MUSIC, MUSIC_FROM, MUSIC_ENDS = "music_drawing_the_sky.mp3", round(TURN + 4.4, 1), 190
hosts, starts, clock = [], {}, 0
for index, (name, seconds) in enumerate(FILM):
    starts[name] = clock
    after = FILM[index + 1][0] if index + 1 < len(FILM) else ""
    held = seconds + (OVERLAP if ENTER.get(after, "cut").split()[0] in ("iris", "fade") else 0)
    hosts.append(
        f'      <div id="{name}" data-composition-id="{name}" data-composition-src="compositions/{name}.html" data-start="{clock}" data-duration="{held:g}" data-track-index="{1 + index % 2}" data-track-kind="graphics" data-width="1920" data-height="1080" style="z-index: {index + 1};"></div>'
    )
    clock += seconds
# It plays from its start at the turn, steps out for openMoi's own video and audio, and comes back so that its own
# ending is the film's.
quiet_from, quiet_to = starts["day"] + 2.9, starts["forms"] + 5.6
back = round(MUSIC_ENDS - (clock - quiet_to), 1)
music = (
    f'      <audio id="music-a" class="clip" data-start="{MUSIC_FROM}" data-duration="{quiet_from - MUSIC_FROM:g}" data-media-start="4" data-track-index="6" data-volume="0.75" data-fade-in="3" data-fade-out="0.9" src="assets/audio/{MUSIC}"></audio>\n'
    f'      <audio id="music-b" class="clip" data-start="{quiet_to:g}" data-duration="{clock - quiet_to:g}" data-media-start="{back}" data-track-index="6" data-volume="0.6" data-fade-in="0.9" data-fade-out="0.4" src="assets/audio/{MUSIC}"></audio>'
)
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
{music}
    </div>
    <script>
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
""")
print("film:", clock, "s")
print("scenes:", ", ".join(sorted(path.stem for path in OUT.glob("*.html"))))
