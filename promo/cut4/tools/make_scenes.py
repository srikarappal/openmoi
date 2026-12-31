"""Writes the fourth cut's scenes and its root timeline as plain HyperFrames files:

    python3 tools/make_scenes.py .

It rewrites compositions/*.html (all but link.html, which is written by hand), index.html and timeline.json, the
marks tools/music_beds.py cuts the music to. Run it only while the film is still being laid out. Once a scene has
been edited by hand or in the HyperFrames app, edit that file and leave this script alone."""

import array
import json
import math
import subprocess
import sys
from pathlib import Path

PROJECT = Path(sys.argv[1])
OUT = PROJECT / "compositions"
PEOPLE = {
    "maya": ("Maya Okafor", "@mayaokafor", "M"),
    "john": ("John Doe", "@johndoe", "J"),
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


def card(card_id: str, person: str, source: str, words: str, x: int, y: int, more: str = "", pic: str = "") -> str:
    """A post as openMoi shows it: who said it, where it came from, the words and its picture if it has one."""
    name, handle, initial = PEOPLE[person]
    picture = f'\n        <img class="pic" src="assets/img/day/{pic}.jpg" alt="" />' if pic else ""
    return (
        f'      <div class="card" id="{card_id}" style="left: {x}px; top: {y}px;{more}">\n'
        f'        <div class="who"><div class="face {person}">{initial}</div><div><div class="name">{name}</div><div class="handle">{handle}</div></div>{site_mark(source)}</div>\n'
        f'        <div class="words">{words}</div>{picture}\n'
        f'      </div>'
    )


# Scenes meet on a cut: each is whole on its first frame, so no frame is empty and no two scenes are seen at once.
# One scene opens through a circle, the window of the first act: the glass the machine reads behind.
ENTER = {"live": "iris 290 520"}
SECONDS = {"link": 5.5, "live": 7.6}
ADDRESS = "github.com/srikarappal/openmoi"
# A scene stays this long under the one that opens over it.
OVERLAP = 0.9
# The line you type is set in a fixed width face: how far the caret moves a letter, and how long a letter takes.
CHAR, KEYS = 21.6, 0.035


def arrival(scene_id: str) -> str:
    how = ENTER.get(scene_id, "cut").split()
    lines = []
    if how[0] == "iris":
        lines.append(f'      tl.fromTo("#{scene_id}-stage", {{ clipPath: "circle(0px at {how[1]}px {how[2]}px)" }}, {{ clipPath: "circle(2300px at {how[1]}px {how[2]}px)", duration: {OVERLAP}, ease: "power3.inOut" }}, 0);')
        # A thin rust rim rides the edge of the opening, so paper opening over paper is still seen to open.
        lines.append(f'      tl.fromTo("#{scene_id}-rim", {{ scale: 0, transformOrigin: "50% 50%" }}, {{ scale: 1, duration: {OVERLAP}, ease: "power3.inOut" }}, 0);')
        lines.append(f'      tl.fromTo("#{scene_id}-rim", {{ opacity: 1 }}, {{ opacity: 0, duration: 0.2, ease: "power1.in" }}, {OVERLAP - 0.3});')
    return "\n".join(lines)


def rim(scene_id: str) -> str:
    how = ENTER.get(scene_id, "cut").split()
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


def typed_bar(scene_id: str, asks: list[tuple[str, float]]) -> tuple[str, list[str]]:
    """The line you type to openMoi, in the same place in every scene: each ask is typed at its time and takes the
    place of the one before. Gives the bar's markup, with the sound of its keys, and its tweens."""
    spans = "".join(f'<span class="ask" id="{scene_id}-ask{index + 1}" style="clip-path: inset(0 100% 0 0);">{text}</span>' for index, (text, _) in enumerate(asks))
    keys = "\n".join(sound(f"{scene_id}-key{index + 1}", "typing", at, round(min(1.5, KEYS * len(text) + 0.1), 2), 1.2) for index, (text, at) in enumerate(asks))
    html = f'      <div class="cmd bar" id="{scene_id}-bar"><div class="slot">{spans}<span class="caret" id="{scene_id}-caret"></span></div></div>\n{keys}'
    lines = []
    for index, (text, at) in enumerate(asks):
        seconds = round(KEYS * len(text), 2)
        if index:
            lines.append(f'      tl.set("#{scene_id}-ask{index}", {{ opacity: 0 }}, {at - 0.04:g});')
        lines += [
            f'      tl.set("#{scene_id}-ask{index + 1}", {{ opacity: 1 }}, {at:g});',
            f'      tl.to("#{scene_id}-ask{index + 1}", {{ clipPath: "inset(0 0% 0 0)", duration: {seconds}, ease: "steps({len(text)})" }}, {at:g});',
            f'      tl.fromTo("#{scene_id}-caret", {{ x: 0 }}, {{ x: {CHAR * len(text):.1f}, duration: {seconds}, ease: "steps({len(text)})", immediateRender: {"true" if index == 0 else "false"} }}, {at:g});',
        ]
    return html, lines


# ---------------------------------------------------------------- opening: who chose what you saw
# One round thing a beat, on black, with its year. Only one thing is said at a time: a beat carries either a real
# voice of its own time (then what is read is only that voice's words and its name) or one written line (then nobody
# speaks). The lines carry the argument: you asked, then it chose for you, and now we choose.
CX, CY, DISC = 960, 450, 680
NIGHT, TAUPE, STONE = "#050505", "#2b2724", "#cfc9bd"
PAPER, RUST = "#fcf8ef", "#b5401b"
YEAR_SHOWS = 0.8
NATURE = 5.2
# A voice: (file, starts, seconds, volume, who is speaking, [(words, from, to) counted from the voice's start]).
# The words are shown as they are said, for whoever watches without sound.
# A beat: (year, ground, seconds, its sound (file, seconds, volume), its voice or None, its written line or "").
BEATS = [
    ("1958", NIGHT, 5.6, ("opening/era_1958", 1.4, 1), ("sage_display", 0.4, 5.3, 0.72, "From the film On Guard!, 1956", [("A computer generated visual display,", 0.1, 2.55), ("on call as needed.", 2.6, 5.2)]), ""),
    ("1964", TAUPE, 1.6, ("opening/era_1964", 1.3, 1), None, ""),
    ("1984", NIGHT, 1.6, ("opening/era_1984", 1.3, 1), None, ""),
    ("1991", TAUPE, 4.6, ("opening/era_1991", 1.1, 1), ("clinton_cat", 0.7, 3.9, 0.85, "Bill Clinton, 1996", [("Now even my cat has its own web page.", 0.05, 3.8)]), ""),
    ("1998", STONE, 2.9, ("opening/era_1998", 2.2, 1), None, "You asked. It answered."),
    # The sentence runs over the cut: "a distraction" on the phone, "a form of entertainment" on the feed.
    ("2009", NIGHT, 5.4, ("opening/era_alert", 0.5, 0.6), ("obama_distraction", 0.6, 6.5, 1.15, "Barack Obama, 2010", [("Information becomes a distraction,", 0.2, 4.0), ("a diversion, a form of entertainment.", 4.05, 6.4)]), ""),
]
# The feed, counted from its first frame: your people are there to be read, then the feed puts its own on top,
# spins like the slot machine the voice names and runs away; then the silence, then the turn.
DROPS, TAG_AT, YEAR_2016, FEED_LINE = [3.2, 4.4, 5.6], [3.6, 4.8], 1.5, 2.4
SLOT, REEL, SCROLLING, FRENZY, FEED_SECONDS, SILENCE_SECONDS = 6.5, 8.0, 9.6, 13.6, 16.0, 2.6
MOON, HARD, LIFT, TURN_SECONDS = 0.3, 3.65, 7.3, 14.7
FRIENDS = [("maya", "First week at the tide lab."), ("john", "Nine watts where forty stood."), ("lena", "Twenty miles and still smiling.")]
INSERTED = [
    ("Suggested for you", "You won't believe what she said next"),
    ("Sponsored", "Last chance: 70% off ends tonight"),
    ("Trending", "Everyone is furious about this"),
    ("Promoted", "One weird trick the experts hate"),
    ("Suggested for you", "148 people you may know"),
    ("Sponsored", "Only 2 left. Buy now"),
    ("Trending", "The fight that is tearing the internet apart"),
    ("Suggested for you", "Because you paused on a video once"),
]
BLOCKS, REEL_BLOCKS = 24, 8
TAGS = [("left", 330, "ranked for time on site"), ("right", 520, "ads in between")]
PITCH, HEAD, FIRST_POST = 208, 90, 160
# The mark the disc becomes: its body is the disc itself, grown small.
MARK, NAME_SIZE, NAME_WIDE = 140, 160, 510
MARK_LEFT = (1920 - MARK - 28 - NAME_WIDE) // 2
MARK_X, BODY = MARK_LEFT + MARK // 2, 24 * MARK / 44

clock, beat_starts = NATURE, []
for beat in BEATS:
    beat_starts.append(round(clock, 2))
    clock += beat[2]
FEED_FROM = round(clock, 2)
SILENCE_FROM = round(FEED_FROM + FEED_SECONDS, 2)
TURN = round(SILENCE_FROM + SILENCE_SECONDS, 2)
NAME_WHOLE = round(TURN + LIFT + 2.2, 2)
SECONDS["opening"] = round(TURN + TURN_SECONDS, 2)
VOICES = [(beat[4][0], round(start + beat[4][1], 2), *beat[4][2:]) for start, beat in zip(beat_starts, BEATS) if beat[4]]
VOICES += [
    ("harris_slot", round(FEED_FROM + SLOT, 2), 2.8, 1, "Tristan Harris, to the U.S. Senate, 2019", [("Pull to refresh your newsfeed,", 0.1, 1.38), ("that operates like a slot machine.", 1.4, 3.0)]),
    ("harris_scrolling", round(FEED_FROM + SCROLLING, 2), 4.0, 1, "Tristan Harris, to the U.S. Senate, 2019", [("We naturally remove the stopping cues,", 0.0, 2.3), ("and this is what keeps people scrolling.", 2.35, 4.0)]),
    # The film's own turn: after "You never chose any of it." a president says the word.
    ("kennedy_moon", round(TURN + MOON, 2), 3.3, 1, "John F. Kennedy, 1962", [("We choose to go to the moon.", 0.0, 3.3)]),
    ("kennedy_hard", round(TURN + HARD, 2), 4.4, 1, "John F. Kennedy, 1962", [("Not because they are easy,", 0.0, 2.3), ("but because they are hard.", 2.35, 4.3)]),
]
# (start, seconds, words, how it is set: over a picture, on a pale ground, a voice's own words, or plain)
ARCS = [
    (0.3, 2.2, "Nobody ranked the mountains.", "over"),
    (2.9, 2.2, "Nobody sorted the flowers.", "over"),
    *[(start + YEAR_SHOWS, beat[2] - YEAR_SHOWS, beat[5], "ink" if beat[1] == STONE else "") for start, beat in zip(beat_starts, BEATS) if beat[5]],
    (FEED_FROM + FEED_LINE, 3.9, "Then a few closed platforms chose for you.", ""),
    (SILENCE_FROM + 0.1, SILENCE_SECONDS - 0.1, "You never chose any of it.", ""),
    *[(round(start + shows, 2), round(until - shows, 2), words, "said") for _, start, _, _, _, captions in VOICES for words, shows, until in captions],
]
# A year stays under its picture for the whole beat, unless words take its place.
YEARS = [(beat[0], start, YEAR_SHOWS if beat[4] or beat[5] else beat[2], beat[1] == STONE) for start, beat in zip(beat_starts, BEATS)] + [("2016", round(FEED_FROM + YEAR_2016, 2), 0.8, False)]
SOUNDS = [("opening/birds", 0.0, NATURE + 0.2, 0.8)] + [(beat[3][0], start, beat[3][1], beat[3][2]) for start, beat in zip(beat_starts, BEATS)] + [("opening/swarm", FEED_FROM, FEED_SECONDS, 0.3)]
# The hiss of old film runs under the archive, from the closing of the disc to the silence: the grain's own sound.
HISS_FROM = round(NATURE - 0.55, 2)


def feed_block(index: int) -> str:
    """What the feed puts in by itself: a label nobody asked for, words built to pull, a picture."""
    label, words = INSERTED[index % len(INSERTED)]
    tint = ["#c9d6df", "#e2c9b0", "#b9cbb5", "#d8c3d6", "#e6d49a"][index % 5]
    return f'<div class="fp ins{" first" if index == 0 else ""}" id="opening-in{index + 1}"><div class="fp-label">{label}</div><div class="fp-bait">{words}</div><div class="fp-pic" style="background: {tint};"></div></div>'


def feed_friend(person: str, words: str) -> str:
    """A post from someone you follow, as the film's later scenes show them."""
    name, _, initial = PEOPLE[person]
    return f'<div class="fp"><div class="fp-who"><div class="face {person}">{initial}</div><div class="fp-name">{name}</div></div><div class="fp-words">{words}</div></div>'


column = "".join(feed_block(index) for index in reversed(range(BLOCKS))) + '<div class="fp-head">Following</div>' + "".join(feed_friend(person, words) for person, words in FRIENDS)
opening_body = [
    '      <svg id="opening-defs" width="0" height="0"><defs><path id="opening-arc" d="M 240 676.7 A 1150 1150 0 0 0 1680 676.7" /></defs></svg>',
    *[f'      <div class="clip ground" id="opening-g{beat[0]}" data-start="{start}" data-duration="{beat[2]}" data-track-index="0" style="background: {beat[1]};"></div>' for start, beat in zip(beat_starts, BEATS) if beat[1] != NIGHT],
    *[f'      <div class="clip cast" id="opening-cast{beat[0]}" data-start="{start}" data-duration="{beat[2]}" data-track-index="0"></div>' for start, beat in zip(beat_starts, BEATS) if beat[1] == STONE],
    '      <div id="opening-world">',
    f'        <video id="opening-mountain" class="clip" data-start="0" data-duration="{NATURE / 2:g}" data-track-index="1" src="assets/video/mountain.mp4" muted playsinline></video>',
    f'        <video id="opening-flowers" class="clip" data-start="{NATURE / 2:g}" data-duration="{NATURE / 2:g}" data-hf-media-start-basis="local" data-track-index="1" src="assets/video/flowers.mp4" muted playsinline></video>',
    "      </div>",
    '      <div id="opening-disc">',
]
opening_script = [
    f'      gsap.set("#opening-world", {{ clipPath: "circle(1300px at {CX}px {CY}px)" }});',
    f'      tl.to("#opening-world", {{ clipPath: "circle({DISC // 2}px at {CX}px {CY}px)", duration: 0.55, ease: "power3.inOut" }}, {NATURE - 0.55:g});',
]
for index, (start, beat) in enumerate(zip(beat_starts, BEATS)):
    name, seconds = beat[0], beat[2]
    turn = 1.6 if index % 2 else -1.6
    opening_body.append(f'        <div class="clip beat" id="opening-{name}" data-start="{start}" data-duration="{seconds}" data-track-index="1"><img id="opening-{name}-img" src="assets/img/opening/{name}.jpg" alt="" /></div>')
    opening_script.append(f'      tl.fromTo("#opening-{name}-img", {{ scale: 1.04, rotation: {-turn} }}, {{ scale: 1.12, rotation: {turn}, duration: {seconds}, ease: "none" }}, {start});')
opening_body += [
    f'        <div class="clip" id="opening-feed" data-start="{FEED_FROM}" data-duration="{TURN + 1.3 - FEED_FROM:g}" data-track-index="1"><div id="opening-column" data-layout-allow-overflow>{column}</div></div>',
    f'        <div class="clip" id="opening-shade" data-start="{NATURE}" data-duration="{TURN + 0.6 - NATURE:g}" data-track-index="4"></div>',
    '        <div id="opening-paper"></div>',
    "      </div>",
]
for year, start, seconds, pale in YEARS:
    opening_body.append(f'      <div class="clip year{" ink" if pale else ""}" id="opening-y{year}" data-start="{start}" data-duration="{seconds:g}" data-track-index="2">{year}</div>')
for index, (start, seconds, words, setting) in enumerate(ARCS):
    spans = "".join(f'<tspan id="opening-a{index + 1}w{position + 1}" class="word" data-layout-allow-overlap>{word}{" " if position < len(words.split()) - 1 else ""}</tspan>' for position, word in enumerate(words.split()))
    opening_body.append(
        f'      <svg class="clip arcline{" " + setting if setting else ""}" id="opening-a{index + 1}" data-start="{start:g}" data-duration="{seconds:g}" data-track-index="3" viewBox="0 0 1920 1080" data-layout-allow-overlap>'
        f'<text xml:space="preserve"><textPath href="#opening-arc" startOffset="50%" text-anchor="middle">{spans}</textPath></text></svg>'
    )
    every = 0.1 if setting == "said" else 0.13
    for position in range(len(words.split())):
        opening_script.append(f'      tl.to("#opening-a{index + 1}w{position + 1}", {{ opacity: 1, duration: 0.22, ease: "power1.out" }}, {start + 0.04 + position * every:.2f});')
for index, (name, start, seconds, volume, who, _) in enumerate(VOICES):
    opening_body.append(f'      <audio id="opening-v{index + 1}" class="clip" data-start="{start}" data-duration="{seconds}" data-hf-media-start-basis="local" data-track-index="5" data-volume="{volume}" src="assets/audio/opening/{name}.m4a"></audio>')
    opening_body.append(f'      <div class="clip who" id="opening-who{index + 1}" data-start="{start}" data-duration="{seconds}" data-track-index="6">{who}</div>')
for index, (side, top, words) in enumerate(TAGS):
    place = "right: 1420px; text-align: right;" if side == "left" else "left: 1420px;"
    opening_body.append(f'      <div class="tag {side}" id="opening-t{index + 1}" style="top: {top}px; {place}">{words}</div>')
    opening_script.append(f'      tl.to("#opening-t{index + 1}", {{ opacity: 1, duration: 0.4, ease: "power2.out" }}, {FEED_FROM + TAG_AT[index]:.2f});')
# What the feed chose lands on top and the people you follow sink out of the window.
opening_script.append(f'      tl.set("#opening-in1", {{ opacity: 1 }}, {FEED_FROM + DROPS[0]:.2f});')
for index, at in enumerate(DROPS):
    opening_script.append(f'      tl.to("#opening-column", {{ y: {PITCH * (index + 1)}, duration: 0.5, ease: "back.out(1.3)" }}, {FEED_FROM + at:.2f});')
# On "slot machine" the column spins like a reel; then it runs faster and faster until everything stops.
opening_script.append(f'      tl.to("#opening-column", {{ y: {PITCH * (len(DROPS) + REEL_BLOCKS)}, duration: 1.4, ease: "power3.inOut" }}, {FEED_FROM + REEL:.2f});')
opening_script.append(f'      tl.to("#opening-column", {{ y: {PITCH * (BLOCKS - 2)}, duration: {FEED_SECONDS - SCROLLING:g}, ease: "power2.in" }}, {FEED_FROM + SCROLLING:.2f});')
for index, (name, start, seconds, volume) in enumerate(SOUNDS):
    kind = "m4a" if name.startswith("opening/") else "mp3"
    basis = ' data-hf-media-start-basis="local"' if start else ""
    opening_body.append(f'      <audio id="opening-s{index + 1}" class="clip" data-start="{start}" data-duration="{seconds:g}"{basis} data-track-index="{7 + index % 2}" data-volume="{volume}" src="assets/audio/{name}.{kind}"></audio>')
opening_body += [
    f'      <audio id="opening-hiss" class="clip" data-start="{HISS_FROM}" data-duration="{SILENCE_FROM - HISS_FROM:g}" data-hf-media-start-basis="local" data-track-index="9" data-volume="1" src="assets/audio/opening/hiss.m4a"></audio>',
    f'      <svg id="opening-mark" viewBox="-2 -2 44 44" style="left: {MARK_LEFT}px; top: {CY - MARK // 2}px; width: {MARK}px; height: {MARK}px;"><ellipse id="opening-ring" cx="20" cy="20" rx="20" ry="7" transform="rotate(-33 20 20)" fill="none" stroke="{RUST}" stroke-width="1.8" pathLength="100" /></svg>',
    f'      <div class="say" id="opening-name" style="left: {MARK_LEFT + MARK + 28}px; top: {CY - NAME_SIZE // 2}px; font-size: {NAME_SIZE}px; clip-path: inset(0 100% 0 0);">openMoi</div>',
    '      <div class="say" id="opening-what">Your app that reads the web for you,<br />by rules you write.</div>',
    '      <div id="opening-vignette" data-layout-ignore></div>',
    '      <div id="opening-grain" data-layout-ignore><div class="grain-texture"></div></div>',
]
lift = TURN + LIFT
opening_script += [
    # The turn: the feed goes out of the disc and leaves it white, like a moon, while a president says "We choose".
    f'      tl.to("#opening .tag, #opening-shade", {{ opacity: 0, duration: 0.6, ease: "power1.in" }}, {TURN});',
    f'      tl.to("#opening-paper", {{ opacity: 1, duration: 1.0, ease: "power2.inOut" }}, {TURN + 0.2:g});',
    f'      tl.to("#opening-disc", {{ scale: 1.05, duration: {LIFT - 0.2:g}, ease: "none" }}, {TURN + 0.2:g});',
    # On "hard" the night lifts to paper and the window becomes the mark: it was the product's all along.
    f'      tl.to("#opening-paper", {{ backgroundColor: "{RUST}", duration: 0.9, ease: "power2.inOut" }}, {lift:g});',
    f'      tl.to("#opening-grain, #opening-vignette", {{ opacity: 0, duration: 1.2, ease: "power1.in" }}, {lift:g});',
    f'      tl.to("#opening-stage", {{ backgroundColor: "{PAPER}", duration: 1.5, ease: "power2.inOut" }}, {lift + 0.2:g});',
    f'      tl.to("#opening-disc", {{ x: {MARK_X - CX}, scale: {BODY / DISC:.4f}, duration: 1.6, ease: "power3.inOut" }}, {lift + 0.3:g});',
    f'      tl.to("#opening-ring", {{ strokeDashoffset: 0, autoRound: false, duration: 0.7, ease: "power2.inOut" }}, {lift + 1.6:g});',
    f'      tl.to("#opening-name", {{ clipPath: "inset(0 0% 0 0)", duration: 0.7, ease: "power3.inOut" }}, {lift + 1.5:g});',
    f'      tl.fromTo("#opening-what", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, {NAME_WHOLE + 0.4:g});',
]
scene(
    "opening",
    f"""
    .night {{ position: absolute; inset: 0; --ink: #232720; --rust: {RUST}; background: {NIGHT}; color: #ece4d0; font-family: "Inter", sans-serif; }}
    .ground {{ position: absolute; inset: 0; }}
    #opening-world {{ position: absolute; inset: 0; }}
    #opening-world video {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; object-fit: cover; }}
    #opening-disc {{ position: absolute; left: {CX - DISC // 2}px; top: {CY - DISC // 2}px; width: {DISC}px; height: {DISC}px; border-radius: 50%; overflow: hidden; }}
    .cast {{ position: absolute; left: {CX - DISC // 2 + 14}px; top: {CY - DISC // 2 + 30}px; width: {DISC - 28}px; height: {DISC - 28}px; border-radius: 50%; box-shadow: 0 40px 90px rgba(20, 16, 12, .5); }}
    .beat {{ position: absolute; inset: 0; background: #0b0b0b; }}
    .beat img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    #opening-shade {{ position: absolute; inset: 0; border-radius: 50%; background: radial-gradient(circle, rgba(0, 0, 0, 0) 60%, rgba(0, 0, 0, .34) 100%); box-shadow: inset 0 0 0 2px rgba(255, 255, 255, .09); }}
    #opening-feed {{ position: absolute; inset: 0; background: #e9e6df; }}
    #opening-column {{ position: absolute; left: 110px; top: {FIRST_POST - HEAD - PITCH * BLOCKS}px; width: 460px; }}
    .fp {{ box-sizing: border-box; height: {PITCH - 18}px; margin-bottom: 18px; border-radius: 16px; background: #fff; padding: 20px 22px; color: #232720; }}
    .fp.first {{ opacity: 0; }}
    .fp-head {{ box-sizing: border-box; height: {HEAD - 18}px; margin-bottom: 18px; padding: 16px 6px 0; font: 600 34px/1.2 "Inter", sans-serif; color: #232720; }}
    .fp-who {{ display: flex; align-items: center; gap: 14px; }}
    .fp-who .face {{ width: 50px; height: 50px; border-radius: 50%; display: grid; place-items: center; font: 600 24px "Inter", sans-serif; color: #fffdf7; }}
    .fp-name {{ font: 600 28px/1.2 "Inter", sans-serif; }}
    .fp-words {{ margin-top: 16px; font: 400 30px/1.3 "Inter", sans-serif; }}
    .fp-label {{ font: 600 22px/1.2 "Inter", sans-serif; color: #8b877c; }}
    .fp-bait {{ margin-top: 8px; height: 68px; font: 600 27px/1.25 "Inter", sans-serif; }}
    .fp-pic {{ margin-top: 8px; height: 40px; border-radius: 8px; }}
    #opening-paper {{ position: absolute; inset: 0; background: {PAPER}; opacity: 0; }}
    .year {{ position: absolute; left: 0; right: 0; top: 806px; text-align: center; font: italic 500 116px/1 "Fraunces", serif; letter-spacing: -0.01em; color: #ece4d0; }}
    .year.ink {{ color: #2a2622; }}
    .arcline {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; }}
    .arcline text {{ font: 500 72px "Fraunces", serif; fill: #ece4d0; letter-spacing: 0.005em; }}
    .arcline.ink text {{ fill: #2a2622; }}
    .arcline.said text {{ font: italic 400 58px "Fraunces", serif; }}
    .arcline.over text {{ paint-order: stroke; stroke: rgba(12, 10, 8, .42); stroke-width: 7px; stroke-linejoin: round; }}
    .arcline .word {{ opacity: 0; }}
    .who {{ position: absolute; left: 0; right: 0; top: 992px; text-align: center; font: 400 26px/1.2 "Inter", sans-serif; color: #a39c8a; }}
    .tag {{ position: absolute; font: 400 34px/1.2 "Inter", sans-serif; color: #ece4d0; opacity: 0; }}
    .tag::after {{ content: ""; position: absolute; top: 20px; width: 54px; height: 1px; background: #8a8474; }}
    .tag.left::after {{ left: calc(100% + 14px); }}
    .tag.right::after {{ right: calc(100% + 14px); }}
    #opening-mark {{ position: absolute; }}
    #opening-ring {{ stroke-dasharray: 100 120; stroke-dashoffset: 110; }}
    #opening-name {{ position: absolute; line-height: 1; }}
    #opening-what {{ position: absolute; left: 0; right: 0; top: 596px; text-align: center; font-size: 54px; line-height: 1.2; opacity: 0; }}
    #opening-vignette {{ position: absolute; inset: 0; z-index: 90; background: radial-gradient(ellipse at center, transparent 52%, rgba(0, 0, 0, .46) 100%); }}
    #opening-grain {{ position: absolute; inset: 0; z-index: 100; overflow: hidden; mix-blend-mode: overlay; }}
    @keyframes opening-grain-noise {{ 0%, 100% {{ transform: translate(0, 0); }} 10% {{ transform: translate(-5%, -5%); }} 20% {{ transform: translate(-10%, 5%); }} 30% {{ transform: translate(5%, -10%); }} 40% {{ transform: translate(-5%, 15%); }} 50% {{ transform: translate(-10%, 5%); }} 60% {{ transform: translate(15%, 0); }} 70% {{ transform: translate(0, 10%); }} 80% {{ transform: translate(-15%, 0); }} 90% {{ transform: translate(10%, 5%); }} }}
    #opening-grain .grain-texture {{ position: absolute; top: -50%; left: -50%; width: 200%; height: 200%; background: url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.65' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noise)'/%3E%3C/svg%3E"); background-size: 260px 260px; opacity: 0.55; animation: opening-grain-noise 0.5s steps(1) infinite; }}
""",
    "\n".join(opening_body) + "\n",
    "\n".join(opening_script),
    ground="night",
)


# ---------------------------------------------------------------- live: the machine does the scrolling
# The feed of the opening is still spinning, but behind glass: openMoi reads it and only your people come out.
ROW_Y, ROW_X = {"maya": 150, "john": 420, "lena": 690}, [560, 990, 1420]
EYE_X, EYE_Y, EYE = 290, 520, 380
LIVE = [
    ("maya", "linkedin", "First week at the tide lab. My microscope is older than I am.", "shore"),
    ("john", "x", "The new chip does in 9 watts what took 40 last year.", "chip"),
    ("lena", "facebook", "Marathon training, week 9. Twenty miles and still smiling.", "runner"),
    ("maya", "x", "Low tide at 6:40 tomorrow. Bring boots.", ""),
    ("john", "youtube", "I ran the new chip for a week. The video is up.", ""),
    ("lena", "mail", "Race day plan: who is driving on Sunday?", ""),
    ("maya", "instagram", "Anemones, wide awake at dawn.", "anemone"),
    ("john", "reddit", "Benchmarks thread: post your numbers here.", ""),
]
ROW_STYLE = """
    .topline { position: absolute; left: 100px; top: 56px; font-size: 56px; }
    .rows .card { width: 400px; height: 250px; padding: 16px 18px; }
    .rows .card .words { font-size: 24px; line-height: 1.3; }
    .rows .card .pic { display: block; width: 100%; height: 86px; margin-top: 10px; object-fit: cover; border-radius: 8px; }
"""


def live_rows(prefix: str) -> tuple[str, list[tuple[str, int, int]]]:
    """The eight posts in a row a person, and where each stands."""
    cards, places, seen = [], [], {person: 0 for person in ROW_Y}
    for index, (person, source, words, picture) in enumerate(LIVE):
        x, y = ROW_X[seen[person]], ROW_Y[person]
        seen[person] += 1
        cards.append(card(f"{prefix}-c{index + 1}", person, source, words, x, y, pic=picture))
        places.append((f"{prefix}-c{index + 1}", x, y))
    return "\n".join(cards), places


def reel(prefix: str) -> str:
    """The feed as the opening left it, small: what it puts in by itself, running past."""
    blocks = "".join(f'<div class="rl"><div class="rl-label">{label}</div><div class="rl-bait">{words}</div></div>' for label, words in INSERTED * 5)
    return f'<div class="eye" id="{prefix}-eye"><div class="eye-in"><div class="eye-col" id="{prefix}-reel">{blocks}</div></div></div>'


EYE_STYLE = f"""
    .eye {{ position: absolute; left: {EYE_X - EYE // 2}px; top: {EYE_Y - EYE // 2}px; width: {EYE}px; height: {EYE}px; border-radius: 50%; overflow: hidden; background: #e9e6df; box-shadow: 0 0 0 3px var(--rust), 0 18px 50px rgba(35, 39, 32, .16); }}
    .eye-in {{ position: absolute; left: 50%; top: 0; width: 460px; margin-left: -230px; transform: scale(.58); transform-origin: 50% 0; }}
    .eye-col {{ position: absolute; left: 0; top: -5200px; width: 460px; }}
    .rl {{ box-sizing: border-box; height: 150px; margin-bottom: 16px; border-radius: 16px; background: #fff; padding: 18px 20px; color: #232720; }}
    .rl-label {{ font: 600 22px/1.2 "Inter", sans-serif; color: #8b877c; }}
    .rl-bait {{ margin-top: 8px; font: 600 27px/1.25 "Inter", sans-serif; }}
    .eye-note {{ position: absolute; left: {EYE_X - 230}px; top: {EYE_Y + EYE // 2 + 26}px; width: 460px; height: 40px; text-align: center; }}
    .reading {{ position: absolute; left: 0; right: 0; top: 0; font: 400 28px/40px "Inter", sans-serif; color: var(--muted); opacity: 0; }}
    .reading b {{ color: var(--ink); font-weight: 600; }}
"""
live_cards, live_places = live_rows("live")
reading = "\n".join(f'        <span class="reading" id="live-r{index + 1}">openMoi is reading <b>{SITES[source]}</b></span>' for index, (_, source, _, _) in enumerate(LIVE))
LIVE_EVERY = 0.4
scene(
    "live",
    ROW_STYLE + EYE_STYLE + "    #live-line-b { opacity: 0; }\n",
    f"""      <div class="say topline" id="live-line-a">The machine does the scrolling.</div>
      <div class="say topline" id="live-line-b">Everyone you follow. One place. As it happens.</div>
      {reel("live")}
      <div class="eye-note">
{reading}
      </div>
      <div class="rows">
{live_cards}
      </div>
{chr(10).join(sound(f"live-s{index + 1}", "pop", 0.45 + index * LIVE_EVERY, 0.7, 0.16, 8 + index % 2) for index in range(len(LIVE)))}
""",
    "\n".join(
        [
            '      tl.fromTo("#live-reel", { y: 0 }, { y: 5000, duration: 7.6, ease: "none" }, 0);',
            *[
                line
                for index, (card_id, x, y) in enumerate(live_places)
                for line in (
                    # Each post comes out of the glass and takes its place in its person's row.
                    f'      tl.fromTo("#{card_id}", {{ x: {EYE_X - x - 200}, y: {EYE_Y - y - 125}, scale: 0.2, opacity: 0 }}, {{ x: 0, y: 0, scale: 1, opacity: 1, duration: 0.55, ease: "power3.out" }}, {0.4 + index * LIVE_EVERY:.2f});',
                    f'      tl.fromTo("#live-r{index + 1}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.1 }}, {0.3 + index * LIVE_EVERY:.2f});',
                    f'      tl.to("#live-r{index + 1}", {{ opacity: 0, duration: 0.1 }}, {0.3 + (index + 1) * LIVE_EVERY - 0.1:.2f});' if index < len(LIVE) - 1 else "",
                )
                if line
            ],
            '      tl.to("#live-line-a", { opacity: 0, duration: 0.25, ease: "power1.in" }, 3.7);',
            '      tl.fromTo("#live-line-b", { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, 3.95);',
        ]
    ),
)

# ---------------------------------------------------------------- day: asked for as a film, and it is one
# openMoi's own film of the day: real footage for each post, the posts' own people and sources named, a voice
# that tells it. The film's music is out; what is heard is the film inside the film.
FILM_FROM, FILM_SECONDS, VOICE_SKIPS, FILM_OPENS = 2.4, 15.0, 0.45, 0.65
# (clip, where in the clip it starts, from, to, the line on the picture, who, their sources)
SHOTS = [
    ("shore", 1.0, 0.0, 2.3, "Low tide, 6:40.", "maya", ("x",)),
    ("anemone", 3.0, 2.3, 6.3, "Maya's first week at the tide lab.", "maya", ("linkedin", "instagram")),
    ("runner", 6.0, 6.3, 10.2, "Twenty miles before sunrise.", "lena", ("feed", "mail")),
    ("chip", 1.5, 10.2, 13.0, "Nine watts.", "john", ("x", "youtube")),
    ("shore", 5.0, 13.0, 15.0, "That was your day.", "", ()),
]
BAND_TOP, BAND = 138, 804
day_cards, day_places = live_rows("day")
ASK_DAY = "/as a film of my day"
day_bar, day_bar_script = typed_bar("day", [(ASK_DAY, 0.35)])
shots_html, shots_script = [], []
for index, (clip, skip, start, end, words, person, sources) in enumerate(SHOTS):
    early = FILM_OPENS if index == 0 else 0
    at, seconds, skip = FILM_FROM + start - early, end - start + early, skip - early
    last = index == len(SHOTS) - 1
    lower = ""
    if person:
        name, _, initial = PEOPLE[person]
        lower = f'<div class="lower"><div class="face {person}">{initial}</div><span>{name}</span>{"".join(site_mark(source) for source in sources)}</div>'
    shots_html.append(
        f'        <div class="shot" id="day-shot{index + 1}"><video id="day-v{index + 1}" class="clip" data-start="{at:g}" data-duration="{seconds:g}" data-media-start="{skip:g}" data-hf-media-start-basis="local" data-track-index="2" src="assets/video/day/{clip}.mp4" muted playsinline></video></div>\n'
        f'        <div class="clip over{" last" if last else ""}" id="day-w{index + 1}" data-start="{at:g}" data-duration="{seconds:g}" data-track-index="3"><div class="line" id="day-l{index + 1}">{words}</div>{lower}</div>'
    )
    shots_script.append(f'      tl.fromTo("#day-shot{index + 1}", {{ scale: 1.0 }}, {{ scale: 1.08, duration: {seconds:g}, ease: "none" }}, {at:g});')
    shots_script.append(f'      tl.fromTo("#day-l{index + 1}", {{ opacity: 0, y: 18 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, {at + 0.15:g});')
fold = "\n".join(f'      tl.to("#{card_id}", {{ x: {960 - x - 200}, y: {540 - y - 125}, scale: 0.2, opacity: 0, duration: 0.5, ease: "power3.in" }}, {1.45 + index * 0.02:.2f});' for index, (card_id, x, y) in enumerate(day_places))
SECONDS["day"] = FILM_FROM + FILM_SECONDS
scene(
    "day",
    ROW_STYLE
    + EYE_STYLE
    + f"""
    #day-film {{ position: absolute; inset: 0; background: #050505; opacity: 0; z-index: 30; overflow: hidden; }}
    #day-band {{ position: absolute; left: 0; top: {BAND_TOP}px; width: 1920px; height: {BAND}px; overflow: hidden; }}
    .shot {{ position: absolute; inset: 0; }}
    .shot video {{ position: absolute; left: 0; top: 0; width: 1920px; height: {BAND}px; object-fit: cover; }}
    .over {{ position: absolute; left: 0; top: {BAND_TOP}px; width: 1920px; height: {BAND}px; background: linear-gradient(to top, rgba(5, 5, 5, .62), rgba(5, 5, 5, 0) 46%); }}
    .over .line {{ position: absolute; left: 120px; bottom: 132px; font: 400 92px/1.05 "Fraunces", serif; letter-spacing: -0.02em; color: #fcf8ef; }}
    .over.last {{ background: rgba(5, 5, 5, .38); }}
    .over.last .line {{ left: 0; right: 0; bottom: 350px; text-align: center; font-size: 112px; }}
    .lower {{ position: absolute; left: 124px; bottom: 60px; display: flex; align-items: center; gap: 14px; font: 600 30px "Inter", sans-serif; color: #fcf8ef; }}
    .lower .face {{ width: 46px; height: 46px; border-radius: 50%; display: grid; place-items: center; font: 600 22px "Inter", sans-serif; color: #fffdf7; }}
    .lower .mark {{ width: 34px; height: 34px; padding: 5px; border-radius: 9px; background: #fcf8ef; object-fit: contain; box-sizing: border-box; }}
    #day-from {{ position: absolute; right: 70px; bottom: 44px; display: flex; align-items: center; gap: 12px; padding: 10px 18px; border-radius: 26px; background: #fcf8ef; font: 400 24px "Inter", sans-serif; color: #232720; }}
    #day-from .mark {{ width: 28px; height: 28px; object-fit: contain; }}
    #day-title {{ position: absolute; left: 70px; bottom: 54px; font: 400 24px "Inter", sans-serif; color: #a39c8a; }}
    #day-played {{ position: absolute; left: 0; bottom: 0; width: 1920px; height: 5px; background: {RUST}; transform-origin: left center; }}
""",
    f"""      <div class="say topline" id="day-line">Everyone you follow. One place. As it happens.</div>
      {reel("day")}
      <div class="rows">
{day_cards}
      </div>
{day_bar}
{sound("day-enter", "click", 1.2, 0.36, 0.45)}
      <div id="day-film">
        <div id="day-band">
{chr(10).join(shots_html)}
        </div>
        <div id="day-title">My day, a film by openMoi</div>
        <div id="day-from"><span>Made from 5 sources</span>{"".join(site_mark(source) for source in ("x", "linkedin", "instagram", "youtube", "feed"))}</div>
        <div id="day-played"></div>
      </div>
      <audio id="day-voice" class="clip" data-start="{FILM_FROM}" data-duration="{FILM_SECONDS - 0.4:g}" data-media-start="{VOICE_SKIPS}" data-hf-media-start-basis="local" data-track-index="5" data-volume="0.8" src="assets/audio/day_voice.m4a"></audio>
      <audio id="day-surf" class="clip" data-start="{FILM_FROM}" data-duration="{FILM_SECONDS:g}" data-hf-media-start-basis="local" data-track-index="7" data-volume="0.35" data-fade-out="0.8" src="assets/audio/surf.m4a"></audio>
""",
    "\n".join(
        [
            '      tl.fromTo("#day-reel", { y: 0 }, { y: 1400, duration: 2.4, ease: "none" }, 0);',
            *day_bar_script,
            '      tl.fromTo("#day-bar", { borderColor: "#ded9c9" }, { borderColor: "#b5401b", duration: 0.15 }, 1.2);',
            fold,
            '      tl.to("#day-eye, #day-line, #day-bar", { opacity: 0, duration: 0.35, ease: "power1.in" }, 1.5);',
            # The film opens from the middle of the page until it is the whole frame.
            f'      tl.fromTo("#day-film", {{ opacity: 0, scale: 0.34 }}, {{ opacity: 1, scale: 1, duration: 0.6, ease: "power3.inOut" }}, {FILM_FROM - FILM_OPENS:g});',
            f'      tl.fromTo("#day-played", {{ scaleX: 0 }}, {{ scaleX: 1, duration: {FILM_SECONDS:g}, ease: "none" }}, {FILM_FROM});',
            *shots_script,
        ]
    ),
)


# ---------------------------------------------------------------- brief: the same day, to listen to
# A dark room for listening. The wave is the real shape of the voice, and its words come up as they are said.
BRIEF_FROM, BRIEF_SKIPS, BRIEF_SECONDS = 0.8, 0.5, 8.2
# What is said in the stretch that plays, with when each sentence starts in the recording.
BRIEF_SAID = [("Good morning.", 0.74), ("Three things from your people.", 2.09), ("Maya wants you at the shore by six forty.", 4.18), ("Low tide, so bring boots.", 6.73)]
BARS = 120


def heard(path: Path, start: float, seconds: float, count: int) -> list[float]:
    """How loud a recording is in each of count slices, from 0 to 1: the shape its wave is drawn with."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(start), "-t", str(seconds), "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    samples = array.array("h", raw)
    size = max(1, len(samples) // count)
    peaks = [max((abs(value) for value in samples[index * size : (index + 1) * size]), default=0) for index in range(count)]
    top = max(peaks) or 1
    return [peak / top for peak in peaks]


wave = "".join(f'<i style="height: {12 + round(240 * level)}px"></i>' for level in heard(PROJECT / "assets/audio/brief_voice.m4a", BRIEF_SKIPS, BRIEF_SECONDS, BARS))
brief_bar, brief_bar_script = typed_bar("brief", [("/as audio", 0.15)])
brief_lines = "\n".join(f'      <div class="say heardline" id="brief-h{index + 1}">{words}</div>' for index, (words, _) in enumerate(BRIEF_SAID))
brief_script = []
for index, (_, at) in enumerate(BRIEF_SAID):
    shows = BRIEF_FROM + at - BRIEF_SKIPS
    brief_script.append(f'      tl.fromTo("#brief-h{index + 1}", {{ opacity: 0, y: 16 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }}, {shows:.2f});')
    if index + 1 < len(BRIEF_SAID):
        brief_script.append(f'      tl.to("#brief-h{index + 1}", {{ opacity: 0, duration: 0.2 }}, {BRIEF_FROM + BRIEF_SAID[index + 1][1] - BRIEF_SKIPS - 0.2:.2f});')
SECONDS["brief"] = round(BRIEF_FROM + BRIEF_SECONDS + 0.3, 2)
scene(
    "brief",
    """
    .dark { position: absolute; inset: 0; --paper: #161814; --panel: #23261f; --ink: #ece4d0; --muted: #a39c8a; --line: #3b3e35; --rust: #ff9a72; background: #161814; color: #ece4d0; font-family: "Inter", sans-serif; }
    #brief-title { position: absolute; left: 120px; top: 80px; font-size: 56px; }
    #brief-sub { position: absolute; left: 124px; top: 156px; display: flex; align-items: center; gap: 12px; font: 400 28px "Inter", sans-serif; color: var(--muted); }
    #brief-sub .mark { width: 30px; height: 30px; padding: 4px; border-radius: 8px; background: #fcf8ef; object-fit: contain; box-sizing: border-box; }
    .wave { position: absolute; left: 120px; right: 120px; top: 300px; height: 260px; display: flex; align-items: center; gap: 5px; }
    .wave i { flex: 1; border-radius: 4px; background: #3b3e35; }
    #brief-played i { background: #ff9a72; }
    .heardline { position: absolute; left: 120px; right: 120px; top: 650px; text-align: center; font-size: 76px; opacity: 0; }
""",
    f"""      <div class="say" id="brief-title">Your morning, read to you</div>
      <div id="brief-sub"><span>17 seconds, from 5 sources</span>{"".join(site_mark(source) for source in ("x", "linkedin", "instagram", "youtube", "feed"))}</div>
      <div class="wave">{wave}</div>
      <div class="wave" id="brief-played" style="clip-path: inset(0 100% 0 0);">{wave}</div>
{brief_lines}
{brief_bar}
      <audio id="brief-voice" class="clip" data-start="{BRIEF_FROM}" data-duration="{BRIEF_SECONDS}" data-media-start="{BRIEF_SKIPS}" data-hf-media-start-basis="local" data-track-index="5" data-volume="0.85" data-fade-out="0.2" src="assets/audio/brief_voice.m4a"></audio>
""",
    "\n".join(
        [
            *brief_bar_script,
            f'      tl.to("#brief-played", {{ clipPath: "inset(0 0% 0 0)", duration: {BRIEF_SECONDS}, ease: "none" }}, {BRIEF_FROM});',
            *brief_script,
        ]
    ),
    ground="dark",
)

# ---------------------------------------------------------------- forms: each form is a world of its own
# The day takes the whole frame as a newspaper, a comic and a poster, then runs through four more forms faster and
# lands on the film's one big picture: every content against every form.
TABLE = [
    ("Maya Okafor", "First week at the tide lab", "linkedin", "LinkedIn", "9:12"),
    ("Maya Okafor", "Low tide at 6:40 tomorrow", "x", "X", "8:40"),
    ("John Doe", "The new chip: 9 watts where 40 stood", "x", "X", "8:05"),
    ("John Doe", "A week with the new chip", "youtube", "YouTube", "7:30"),
    ("Lena Fischer", "Marathon, week 9: twenty miles", "feed", "her own site", "Sunday"),
]
# (name, what is typed, from, to)
WORLDS = [("paper", "/as a newspaper", 0.0, 3.4), ("comic", "/as a comic", 3.4, 6.4), ("poster", "/as a poster", 6.4, 9.0), ("table", "/as a table", 9.0, 10.1), ("cards", "/as flashcards", 10.1, 11.2), ("lang", "/as Spanish", 11.2, 12.3), ("large", "/as large type", 12.3, 13.4)]
GRID_FROM, GRID_LINE = 13.4, 14.5
SECONDS["forms"] = 18.2
CONTENTS, SHAPES = ["a feed", "your mail", "a video", "an article", "a shop page"], ["text", "a table", "audio", "a film", "a paper", "a poster", "a comic", "Spanish"]
GRID_X, GRID_Y, CELL_X, CELL_Y, DOT = 500, 226, 150, 104, 78


def grey(rows: int) -> str:
    """Lines of body text, as a paper's columns look from across a room."""
    return "".join(f'<i style="width: {[100, 96, 99, 91, 97, 62][index % 6]}%"></i>' for index in range(rows))


WORLD_HTML = {
    "paper": f"""        <div class="sheet" id="forms-paper-in">
          <div class="bs-rule"></div><div class="bs-name">The Daily Moi</div>
          <div class="bs-date"><span>made for one reader</span><span>your edition, 7:00</span><span>no ads, by construction</span></div><div class="bs-rule"></div>
          <div class="bs-cols">
            <div><div class="bs-lead">A first week at the tide lab</div><img class="bs-art" src="assets/img/day/anemone.jpg" alt="" /><div class="bs-text">{grey(5)}</div></div>
            <div><div class="bs-head">Nine watts where forty stood</div><img class="bs-art small" src="assets/img/day/chip.jpg" alt="" /><div class="bs-text">{grey(6)}</div><div class="bs-head">Low tide at 6:40. Bring boots.</div><div class="bs-text">{grey(5)}</div></div>
            <div><div class="bs-head">Twenty miles, three weeks to go</div><img class="bs-art small" src="assets/img/day/runner.jpg" alt="" /><div class="bs-text">{grey(6)}</div><div class="bs-head">Who drives on Sunday?</div><div class="bs-text">{grey(5)}</div></div>
          </div>
        </div>""",
    "comic": """        <div class="strip" id="forms-comic-in">
          <div class="panel" id="forms-p1" style="transform: rotate(-1.5deg);"><img src="assets/img/day/shore.jpg" alt="" /><div class="bubble">Low tide at 6:40!</div><div class="box">Meanwhile, at the tide lab</div></div>
          <div class="panel" id="forms-p2" style="transform: rotate(1deg);"><img src="assets/img/day/runner.jpg" alt="" /><div class="bubble">Twenty miles. Still smiling.</div></div>
          <div class="panel" id="forms-p3" style="transform: rotate(-0.8deg);"><img src="assets/img/day/chip.jpg" alt="" /><div class="bubble">Nine watts!</div><div class="box">Nobody shouted. A good day.</div></div>
        </div>""",
    "poster": """        <div class="poster" id="forms-poster-in"><div class="count">3</div><div class="head">things worth<br />your morning</div>
          <div class="list"><div><b>1</b>Maya's first week at the tide lab</div><div><b>2</b>John's nine watt chip</div><div><b>3</b>Lena's twenty miles</div></div>
          <img class="strip-pic" src="assets/img/day/anemone.jpg" alt="" /></div>""",
    "table": '        <div class="tablebox">\n          <div class="tr head"><span>Who</span><span>What</span><span>From</span><span>When</span></div>\n'
    + "\n".join(f'          <div class="tr row"><span class="who">{who}</span><span>{what}</span><span class="from">{site_mark(source)}{site}</span><span>{when}</span></div>' for who, what, source, site, when in TABLE)
    + "\n        </div>",
    "cards": """        <div class="flash back2"></div><div class="flash back1"></div>
        <div class="flash"><div class="from">1 of 5, from Maya on X</div><div class="q">When is low tide tomorrow?</div></div>""",
    "lang": f"""        <div class="langcard"><div class="who"><div class="face maya">M</div><div><div class="name">Maya Okafor</div><div class="handle">@mayaokafor</div></div>{site_mark("x")}</div>
          <div class="es">Marea baja mañana a las 6:40. Trae botas.</div><div class="note">as she wrote it, now in Spanish</div></div>""",
    "large": """        <div class="largetype">Low tide at 6:40 tomorrow. Bring boots.</div><div class="largewho">Maya Okafor, on X</div>""",
}
forms_bar, forms_bar_script = typed_bar("forms", [(asked, start + 0.05) for _, asked, start, _ in WORLDS])
forms_body = [f'      <div class="clip world w-{name}" id="forms-{name}" data-start="{start:g}" data-duration="{end - start:g}" data-track-index="1">\n{WORLD_HTML[name]}\n      </div>' for name, _, start, end in WORLDS]
dots = []
for row in range(len(CONTENTS)):
    for column in range(len(SHAPES)):
        dots.append(f'<div class="dot" id="forms-d{row}{column}" style="left: {GRID_X + column * CELL_X}px; top: {GRID_Y + row * CELL_Y}px;"></div>')
forms_body.append(
    f'      <div class="clip world w-grid" id="forms-grid" data-start="{GRID_FROM}" data-duration="{SECONDS["forms"] - GRID_FROM:g}" data-track-index="1">\n'
    + "".join(f'        <div class="collabel" style="left: {GRID_X + column * CELL_X - 36}px;">{name}</div>\n' for column, name in enumerate(SHAPES))
    + "".join(f'        <div class="rowlabel" style="top: {GRID_Y + row * CELL_Y + 20}px;">{name}</div>\n' for row, name in enumerate(CONTENTS))
    + "        " + "".join(dots) + "\n"
    + '        <div class="say" id="forms-any">Anything as anything.</div>\n      </div>'
)
forms_script = [
    *forms_bar_script,
    f'      tl.to("#forms-bar", {{ opacity: 0, duration: 0.2 }}, {GRID_FROM - 0.1:g});',
    '      tl.fromTo("#forms-paper-in", { scale: 1.0 }, { scale: 1.035, duration: 3.4, ease: "none" }, 0);',
    *[f'      tl.fromTo("#forms-p{number}", {{ opacity: 0, y: 60 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: "back.out(1.4)" }}, {3.4 + 0.05 + (number - 1) * 0.22:g});' for number in (1, 2, 3)],
    '      tl.fromTo("#forms-poster-in", { y: 70, rotation: -4 }, { y: 0, rotation: -2, duration: 0.6, ease: "expo.out" }, 6.42);',
]
# The grid fills like a tide: every content, in every form.
for row in range(len(CONTENTS)):
    for column in range(len(SHAPES)):
        at = GRID_FROM + 0.15 + (row + column) * 0.07
        forms_script.append(f'      tl.fromTo("#forms-d{row}{column}", {{ scale: 0 }}, {{ scale: 1, duration: 0.4, ease: "back.out(1.6)" }}, {at:.2f});')
        forms_script.append(f'      tl.to("#forms-d{row}{column}", {{ backgroundColor: "{RUST}", duration: 0.3 }}, {at + 0.75:.2f});')
forms_script.append(f'      tl.fromTo("#forms-any", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, {GRID_LINE});')
scene(
    "forms",
    f"""
    .world {{ position: absolute; inset: 0; }}
    .world.w-paper {{ background: #efe9db; }}
    .sheet {{ position: absolute; left: 150px; top: 46px; width: 1620px; height: 1100px; background: #fbf7ec; box-shadow: 0 30px 80px rgba(35, 39, 32, .18); padding: 34px 60px; box-sizing: border-box; }}
    .bs-rule {{ height: 4px; background: var(--ink); }}
    .bs-name {{ font: 600 132px/1.05 "Fraunces", serif; letter-spacing: -0.02em; text-align: center; padding: 10px 0 6px; }}
    .bs-date {{ display: flex; justify-content: space-between; font: 400 26px "Inter", sans-serif; color: var(--muted); padding: 0 4px 12px; }}
    .bs-cols {{ display: grid; grid-template-columns: 1.35fr 1fr 1fr; gap: 44px; margin-top: 26px; }}
    .bs-lead {{ font: 500 62px/1.04 "Fraunces", serif; letter-spacing: -0.02em; margin-bottom: 16px; }}
    .bs-head {{ font: 500 38px/1.1 "Fraunces", serif; letter-spacing: -0.01em; margin: 4px 0 12px; }}
    .bs-art {{ width: 100%; height: 300px; object-fit: cover; display: block; }}
    .bs-art.small {{ height: 150px; }}
    .bs-text {{ margin: 14px 0 20px; }}
    .bs-text i {{ display: block; height: 10px; margin: 10px 0; border-radius: 5px; background: #d9d3c4; }}
    .world.w-comic {{ background-color: #f2c94c; background-image: radial-gradient(rgba(35, 39, 32, .16) 2.4px, transparent 2.6px); background-size: 18px 18px; }}
    .strip {{ position: absolute; left: 110px; top: 130px; width: 1700px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 40px; }}
    .panel {{ position: relative; height: 700px; border: 7px solid var(--ink); border-radius: 8px; overflow: hidden; background: #fffdf7; box-shadow: 10px 10px 0 var(--ink); }}
    .panel img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .bubble {{ position: absolute; left: 26px; right: 26px; top: 26px; padding: 20px 24px; border: 5px solid var(--ink); border-radius: 34px; background: #fffdf7; font: 800 40px/1.12 "Inter", sans-serif; text-align: center; }}
    .box {{ position: absolute; left: 0; right: 0; bottom: 0; padding: 14px 18px; background: var(--ink); color: #fcf8ef; font: 600 27px "Inter", sans-serif; text-align: center; }}
    .world.w-poster {{ background: #1d201b; }}
    .poster {{ position: absolute; left: 610px; top: 36px; width: 700px; height: 880px; background: #fbf7ec; padding: 44px 52px; box-sizing: border-box; box-shadow: 0 40px 90px rgba(0, 0, 0, .5); }}
    .poster .count {{ font: 400 270px/0.86 "Fraunces", serif; letter-spacing: -0.04em; color: var(--rust); }}
    .poster .head {{ font: 400 62px/1.04 "Fraunces", serif; letter-spacing: -0.028em; margin-top: 10px; }}
    .poster .list {{ margin-top: 26px; display: grid; gap: 12px; font: 400 29px/1.25 "Inter", sans-serif; }}
    .poster .list b {{ color: var(--rust); margin-right: 14px; }}
    .poster .strip-pic {{ position: absolute; left: 52px; bottom: 48px; width: 596px; height: 170px; object-fit: cover; }}
    .tablebox {{ position: absolute; left: 160px; top: 190px; width: 1600px; background: var(--panel); border: 1px solid var(--line); border-radius: 18px; padding: 10px 0; }}
    .tr {{ display: grid; grid-template-columns: 330px 1fr 310px 170px; align-items: center; padding: 26px 40px; font: 400 34px "Inter", sans-serif; }}
    .tr.row {{ border-top: 1px solid var(--line); }}
    .tr.head {{ font: 600 26px "Inter", sans-serif; color: var(--muted); padding-bottom: 16px; }}
    .tr .who {{ font-weight: 600; }}
    .tr .from {{ display: flex; align-items: center; gap: 12px; }}
    .tr .from .mark {{ width: 34px; height: 34px; object-fit: contain; }}
    .flash {{ position: absolute; left: 410px; top: 210px; width: 1100px; height: 560px; border-radius: 30px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 16px 44px rgba(35, 39, 32, .1); padding: 70px 80px; box-sizing: border-box; display: grid; align-content: center; gap: 24px; }}
    .flash.back2 {{ left: 454px; top: 254px; background: #efe9da; }}
    .flash.back1 {{ left: 432px; top: 232px; background: #f6f1e4; }}
    .flash .from {{ font: 400 28px "JetBrains Mono", monospace; color: var(--rust); }}
    .flash .q {{ font: 400 92px/1.06 "Fraunces", serif; letter-spacing: -0.028em; }}
    .langcard {{ position: absolute; left: 310px; top: 250px; width: 1300px; padding: 50px 60px 54px; border-radius: 22px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 16px 44px rgba(35, 39, 32, .1); box-sizing: border-box; }}
    .langcard .who {{ display: flex; align-items: center; gap: 16px; margin-bottom: 22px; }}
    .langcard .face {{ width: 64px; height: 64px; border-radius: 50%; display: grid; place-items: center; font: 600 30px "Inter", sans-serif; color: #fffdf7; }}
    .langcard .name {{ font: 600 32px/1.2 "Inter", sans-serif; }} .langcard .handle {{ font: 400 26px/1.2 "Inter", sans-serif; color: var(--muted); }}
    .langcard .mark {{ margin-left: auto; width: 44px; height: 44px; object-fit: contain; }}
    .langcard .es {{ font: 400 76px/1.14 "Fraunces", serif; letter-spacing: -0.02em; }}
    .langcard .note {{ margin-top: 22px; font: 400 28px "Inter", sans-serif; color: var(--rust); }}
    .largetype {{ position: absolute; left: 140px; right: 140px; top: 190px; font: 600 168px/1.04 "Inter", sans-serif; letter-spacing: -0.03em; }}
    .largewho {{ position: absolute; left: 148px; top: 800px; font: 400 44px "Inter", sans-serif; color: var(--muted); }}
    .collabel {{ position: absolute; top: {GRID_Y - 62}px; width: {CELL_X}px; text-align: center; font: 400 26px "Inter", sans-serif; color: var(--muted); }}
    .rowlabel {{ position: absolute; left: 150px; width: {GRID_X - 190}px; text-align: right; font: 400 28px "Inter", sans-serif; color: var(--ink); }}
    .dot {{ position: absolute; width: {DOT}px; height: {DOT}px; border-radius: 50%; background: #e4decd; }}
    #forms-any {{ position: absolute; left: 0; right: 0; top: 800px; text-align: center; font-size: 118px; opacity: 0; }}
""",
    "\n".join(forms_body) + "\n" + forms_bar + "\n",
    "\n".join(forms_script),
)


# ---------------------------------------------------------------- pages: not just feeds, any page
# Three pages as they came, each changed by one sentence: a headline that answers, an honest checkout, your own column.
CHECK = '<svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="#232720" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2" width="20" height="20" rx="4" /><path d="m7 12 4 4 6-8" id="pages-tick" /></svg>'
PAGES = [("news", "Headlines that say what happened.", 0.0, 4.2), ("shop", "Real total first. No fake urgency.", 4.2, 8.6), ("flats", "Add the commute to my desk.", 8.6, 12.4)]
FLATS = [("2 bed, Maple Street", "$2,850", "18 min"), ("1 bed, Harbor Road", "$2,400", "34 min"), ("Studio, Pine Avenue", "$2,100", "52 min")]
SECONDS["pages"] = 12.4
pages_bar, pages_bar_script = typed_bar("pages", [(asked, start + 0.3) for _, asked, start, _ in PAGES])
PAGE_HTML = {
    "news": """        <div class="page" id="pages-news-in">
          <div class="site">thedailybite.example</div>
          <div class="headline" id="pages-bait">The one food doctors say you should never eat<div class="pen" id="pages-pen1"></div></div>
          <div class="headline answer" id="pages-answer">Doctors advise against processed meat.</div>
          <div class="by" id="pages-by">rewritten from the article itself</div>
        </div>""",
    "shop": f"""        <div class="page" id="pages-shop-in">
          <div class="site">checkout</div>
          <div class="item"><div class="thumb"></div><div><div class="what">Trail shoes, size 9</div><div class="pills"><span class="pill" id="pages-pill1">Only 2 left!</span><span class="pill" id="pages-pill2">Offer ends in 04:59</span></div></div><div class="price" id="pages-price-a">$49</div></div>
          <div class="addon" id="pages-addon">{CHECK}<span>Protection plan, $9, added for you</span></div>
          <div class="total" id="pages-total"><b>$61.40</b> with shipping and tax. In stock.</div>
        </div>""",
    "flats": '        <div class="page" id="pages-flats-in">\n          <div class="site">flats under $3,000</div>\n          <div class="frow fhead"><span>Place</span><span>Rent</span><span class="mine" id="pages-colhead">To your desk</span></div>\n'
    + "\n".join(f'          <div class="frow"><span>{place}</span><span>{rent}</span><span class="mine" id="pages-col{index + 1}">{commute}</span></div>' for index, (place, rent, commute) in enumerate(FLATS))
    + "\n        </div>",
}
pages_body = [f'      <div class="clip pagebox" id="pages-{name}" data-start="{start:g}" data-duration="{end - start:g}" data-track-index="1">\n{PAGE_HTML[name]}\n      </div>' for name, _, start, end in PAGES]
done = {name: start + 0.3 + KEYS * len(asked) + 0.35 for name, asked, start, _ in PAGES}
pages_script = [
    *pages_bar_script,
    *[f'      tl.fromTo("#pages-{name}-in", {{ opacity: 0, x: 50 }}, {{ opacity: 1, x: 0, duration: 0.35, ease: "power3.out" }}, {start + 0.02:g});' for name, _, start, _ in PAGES],
    # The bait headline is struck and the fact it was holding back takes its place.
    f'      tl.to("#pages-pen1", {{ scaleX: 1, duration: 0.35, ease: "power2.inOut" }}, {done["news"]:.2f});',
    f'      tl.to("#pages-bait", {{ opacity: 0.32, duration: 0.3 }}, {done["news"] + 0.1:.2f});',
    f'      tl.fromTo("#pages-answer, #pages-by", {{ opacity: 0, y: 18 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, {done["news"] + 0.3:.2f});',
    # The pushing parts go; the real total comes first.
    f'      tl.to("#pages-pill1, #pages-pill2, #pages-addon", {{ opacity: 0, duration: 0.4, ease: "power2.inOut" }}, {done["shop"]:.2f});',
    f'      tl.to("#pages-price-a", {{ opacity: 0.3, duration: 0.3 }}, {done["shop"]:.2f});',
    f'      tl.fromTo("#pages-total", {{ opacity: 0, y: 18 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, {done["shop"] + 0.3:.2f});',
    # A column of your own on somebody else's listing.
    f'      tl.fromTo("#pages-colhead, #pages-col1, #pages-col2, #pages-col3", {{ opacity: 0, x: 40 }}, {{ opacity: 1, x: 0, duration: 0.4, ease: "power3.out", stagger: 0.08 }}, {done["flats"]:.2f});',
]
scene(
    "pages",
    """
    .topline { position: absolute; left: 100px; top: 56px; font-size: 56px; }
    .pagebox { position: absolute; inset: 0; }
    .page { position: absolute; left: 360px; top: 200px; width: 1200px; min-height: 520px; padding: 44px 56px 50px; border-radius: 22px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 20px 60px rgba(35, 39, 32, .1); box-sizing: border-box; }
    .site { font: 400 26px "JetBrains Mono", monospace; color: var(--muted); margin-bottom: 26px; }
    .headline { position: relative; display: inline-block; font: 500 66px/1.1 "Fraunces", serif; letter-spacing: -0.02em; }
    .headline .pen { position: absolute; left: 0; right: 0; top: 52%; height: 6px; border-radius: 3px; background: var(--rust); transform-origin: left center; }
    .headline.answer { display: block; margin-top: 30px; opacity: 0; }
    .by { margin-top: 18px; font: 400 28px "Inter", sans-serif; color: var(--rust); opacity: 0; }
    .item { display: flex; align-items: center; gap: 30px; }
    .thumb { width: 150px; height: 150px; border-radius: 16px; background: #e2c9b0; }
    .what { font: 600 44px "Inter", sans-serif; }
    .pills { display: flex; gap: 14px; margin-top: 16px; }
    .pill { padding: 8px 18px; border-radius: 22px; background: #c62f1d; color: #fff; font: 700 28px "Inter", sans-serif; overflow: hidden; white-space: nowrap; }
    .price { margin-left: auto; font: 600 76px "Inter", sans-serif; }
    .addon { display: flex; align-items: center; gap: 16px; margin-top: 34px; height: 44px; font: 400 32px "Inter", sans-serif; color: var(--muted); overflow: hidden; }
    .total { margin-top: 34px; font: 400 44px "Inter", sans-serif; opacity: 0; }
    .total b { font: 600 76px "Inter", sans-serif; margin-right: 14px; }
    .frow { display: grid; grid-template-columns: 1fr 240px 300px; align-items: center; padding: 26px 0; border-top: 1px solid var(--line); font: 400 42px "Inter", sans-serif; }
    .frow.fhead { border-top: 0; padding: 0 0 16px; font: 600 28px "Inter", sans-serif; color: var(--muted); }
    .frow .mine { color: var(--rust); font-weight: 600; opacity: 0; }
""",
    '      <div class="say topline">Not just feeds. Any page.</div>\n' + "\n".join(pages_body) + "\n" + pages_bar + "\n",
    '      gsap.set("#pages-pen1", { scaleX: 0 });\n' + "\n".join(pages_script),
)

# ---------------------------------------------------------------- clusters: by what it is about, or by who said it
SCATTER_X, SCATTER_Y, PILE_X = [150, 760, 1370], [170, 430, 690], [240, 760, 1280]
CLUSTER = [
    ("c1", "john", "x", "The new chip does in 9 watts what took 40.", "chip", (0, 0)),
    ("c2", "john", "youtube", "I ran the new chip for a week.", "chip", (1, 1)),
    ("c3", "maya", "linkedin", "We are testing the new chip on tide sensors.", "chip", (2, 2)),
    ("c4", "maya", "x", "Low tide at 6:40. Bring boots.", "tide", (1, 0)),
    ("c5", "maya", "instagram", "Anemones, wide awake.", "tide", (1, 2)),
    ("c6", "lena", "facebook", "Took the kids to the tide pools.", "tide", (0, 1)),
    ("c7", "lena", "instagram", "Mile 20 and still smiling.", "run", (2, 0)),
    ("c8", "lena", "mail", "Race day plan: who is driving?", "run", (2, 1)),
    ("c9", "john", "reddit", "Ran my first 10k because of Lena.", "run", (0, 2)),
]
TOPICS, WHO = ["chip", "tide", "run"], ["john", "maya", "lena"]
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
SECONDS["clusters"] = 6.8
scene(
    "clusters",
    """
    .topline { position: absolute; left: 150px; top: 54px; font-size: 60px; }
    .pilelabel { position: absolute; top: 606px; width: 436px; }
    .pilename { font: 500 44px/1.15 "Fraunces", serif; letter-spacing: -0.02em; }
    .pilemeta { margin-top: 6px; font: 400 28px/1.3 "Inter", sans-serif; color: var(--muted); }
    #clusters-line-b, .pilelabel { opacity: 0; }
""",
    f"""      <div class="say topline" id="clusters-line-a">Sorted by what it is about.</div>
      <div class="say topline" id="clusters-line-b">Or by who said it.</div>
{topic_labels}
{person_labels}
{chr(10).join(cluster_cards)}
""",
    "\n".join(
        [
            *[
                f'      tl.to("#clusters-{card_id}", {{ x: {dx}, y: {dy}, rotation: {turn}, zIndex: {depth + 1}, duration: 1.0, ease: "power3.inOut" }}, {0.5 + index * 0.03:.2f});'
                for index, (card_id, dx, dy, turn, depth) in enumerate(to_topic)
            ],
            '      tl.to(".pilelabel.topic", { opacity: 1, duration: 0.4, ease: "power2.out", stagger: 0.08 }, 1.3);',
            '      tl.to(".pilelabel.topic, #clusters-line-a", { opacity: 0, duration: 0.25, ease: "power1.in" }, 3.3);',
            '      tl.to("#clusters-line-b", { opacity: 1, duration: 0.4, ease: "power2.out" }, 3.6);',
            *[
                f'      tl.to("#clusters-{card_id}", {{ x: {dx}, y: {dy}, rotation: {turn}, zIndex: {depth + 1}, duration: 1.0, ease: "power3.inOut" }}, {3.5 + index * 0.03:.2f});'
                for index, (card_id, dx, dy, turn, depth) in enumerate(to_person)
            ],
            '      tl.to(".pilelabel.person", { opacity: 1, duration: 0.4, ease: "power2.out", stagger: 0.08 }, 4.4);',
        ]
    ),
)

# ---------------------------------------------------------------- rules: say what you do not want, on every source at once
GRID_X, GRID_Y, KEPT_X = [75, 520, 965, 1410], [170, 450], [300, 745, 1190]
SAID = ["No extreme politics.", "No violence.", "Nothing bleak tonight.", "No unboxing."]
# (card, who, where, words, the rule that takes it out or None). The first rule strikes posts on two sites at once.
RULES = [
    ("r1", "ada", "x", "They are lying to you about the election.", 0),
    ("r2", "john", "x", "The new chip does in 9 watts what took 40 last year.", None),
    ("r3", "news", "youtube", "Street fight caught on camera.", 1),
    ("r4", "maya", "linkedin", "First week at the tide lab. I love it here.", None),
    ("r5", "tomas", "reddit", "Nothing matters and it never will.", 2),
    ("r6", "lena", "facebook", "Marathon training, week 9. Twenty miles.", None),
    ("r7", "tomas", "tiktok", "Unboxing the phone everyone is fighting about.", 3),
    ("r8", "news", "facebook", "The other side wants to ruin this country. Share now.", 0),
]
# The cards stand whole long enough to be read before the first sentence is typed.
RULE_FIRST, RULE_EVERY = 1.6, 2.3
RULES_DONE = round(RULE_FIRST + len(SAID) * RULE_EVERY - 0.4, 2)
SECONDS["rules"] = round(RULES_DONE + 2.5, 2)
rule_cards = "\n".join(
    card(f"rules-{card_id}", person, source, words, GRID_X[index % 4], GRID_Y[index // 4], " height: 250px;").replace(
        '        <div class="words">', '        <div class="pen"></div>\n        <div class="words">'
    )
    for index, (card_id, person, source, words, _) in enumerate(RULES)
)
rules_bar, rule_script = typed_bar("rules", [(rule, RULE_FIRST + index * RULE_EVERY) for index, rule in enumerate(SAID)])
rule_clicks = []
for index, rule in enumerate(SAID):
    struck_at = RULE_FIRST + index * RULE_EVERY + KEYS * len(rule) + 0.3
    taken = [card_id for card_id, _, _, _, by in RULES if by == index]
    struck = ", ".join(f"#rules-{card_id}" for card_id in taken)
    inside = ", ".join(f"#rules-{card_id} .who, #rules-{card_id} .words" for card_id in taken)
    pens = ", ".join(f"#rules-{card_id} .pen" for card_id in taken)
    rule_script += [
        # The cards a sentence takes out come forward for a moment, so it is seen which sites it reached.
        f'      tl.to("{struck}", {{ scale: 1.06, zIndex: 5, duration: 0.2, ease: "power2.out" }}, {struck_at - 0.2:.2f});',
        f'      tl.to("{pens}", {{ scaleX: 1, duration: 0.3, ease: "power2.inOut" }}, {struck_at:.2f});',
        f'      tl.to("{inside}", {{ opacity: 0.28, duration: 0.35, ease: "power1.out" }}, {struck_at + 0.15:.2f});',
        f'      tl.to("{struck}", {{ backgroundColor: "#f3eee2", scale: 1, duration: 0.35 }}, {struck_at + 0.25:.2f});',
        f'      tl.to("#rules-l{index + 1}", {{ opacity: 1, duration: 0.3, ease: "power2.out" }}, {struck_at + 0.1:.2f});',
    ]
    rule_clicks.append(sound(f"rules-c{index + 1}", "click", round(struck_at, 2), 0.36, 0.4))
rule_sounds = "\n".join(rule_clicks)
gone = ", ".join(f"#rules-{card_id}" for card_id, _, _, _, by in RULES if by is not None)
kept_cards = [(card_id, index) for index, (card_id, _, _, _, by) in enumerate(RULES) if by is None]
rule_script += [f'      tl.to("#rules-bar", {{ opacity: 0, duration: 0.25, ease: "power1.in" }}, {RULES_DONE});', f'      tl.to("{gone}", {{ opacity: 0, scale: 0.94, duration: 0.35, ease: "power1.in" }}, {RULES_DONE});']
# What is left is the three people you follow, in one row.
rule_script += [
    f'      tl.to("#rules-{card_id}", {{ x: {KEPT_X[slot] - GRID_X[index % 4]}, y: {330 - GRID_Y[index // 4]}, duration: 0.7, ease: "power3.inOut" }}, {RULES_DONE + 0.2:g});'
    for slot, (card_id, index) in enumerate(kept_cards)
]
scene(
    "rules",
    """
    .card .pen { position: absolute; left: 22px; right: 22px; top: 150px; height: 5px; border-radius: 3px; background: var(--rust); transform-origin: left center; }
    #rules-file { position: absolute; left: 75px; top: 64px; display: flex; align-items: baseline; gap: 34px; font: 400 28px "JetBrains Mono", monospace; }
    #rules-file .name { color: var(--rust); font-weight: 600; }
    .ruleline { opacity: 0; }
""",
    f"""      <div id="rules-file"><span class="name">feed.md</span>{"".join(f'<span class="ruleline" id="rules-l{index + 1}">* {rule}</span>' for index, rule in enumerate(SAID))}</div>
{rule_cards}
{rule_sounds}
{rules_bar}
""",
    '      gsap.set("#rules .pen", { scaleX: 0 });\n' + "\n".join(rule_script),
)

# ---------------------------------------------------------------- slow truth: one more sentence, and the news waits a day
SLOW_ASK = "Nothing until it is a day old."
slow_bar, slow_bar_script = typed_bar("slow", [(SLOW_ASK, 0.3)])
SECONDS["slow"] = 8.0
scene(
    "slow",
    f"""
    .topline {{ position: absolute; left: 150px; top: 70px; font-size: 60px; }}
    #slow-card {{ left: 300px; top: 300px; width: 760px; padding: 30px 34px 34px; }}
    #slow-card .words {{ font-size: 40px; line-height: 1.24; }}
    #slow-tag {{ font: 700 24px "Inter", sans-serif; letter-spacing: .08em; color: var(--rust); margin-bottom: 10px; }}
    #slow-fix {{ position: absolute; left: 300px; top: 650px; width: 760px; padding: 22px 30px; border-left: 6px solid var(--rust); background: var(--soft); border-radius: 0 14px 14px 0; font: 400 32px/1.35 "Inter", sans-serif; opacity: 0; box-sizing: border-box; }}
    #slow-fix b {{ font-weight: 600; }}
    #slow-dial {{ position: absolute; left: 1240px; top: 300px; width: 340px; height: 340px; }}
    #slow-dial svg {{ position: absolute; inset: 0; }}
    #slow-ring {{ stroke-dasharray: 100 120; stroke-dashoffset: 100; }}
    #slow-hours, #slow-now {{ position: absolute; left: 0; right: 0; top: 112px; text-align: center; font: 400 84px/1 "Fraunces", serif; letter-spacing: -0.03em; }}
    #slow-now {{ opacity: 0; }}
    #slow-held {{ position: absolute; left: 0; right: 0; top: 214px; text-align: center; font: 400 28px "Inter", sans-serif; color: var(--muted); }}
""",
    f"""      <div class="say topline">Slow truth.</div>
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
{slow_bar}
""",
    "\n".join(
        [
            *slow_bar_script,
            '      tl.to("#slow-ring", { strokeDashoffset: 0, autoRound: false, duration: 1.9, ease: "none" }, 1.5);',
            '      tl.to("#slow-hours, #slow-held", { opacity: 0, duration: 0.2 }, 3.4);',
            '      tl.to("#slow-now", { opacity: 1, duration: 0.3 }, 3.5);',
            '      tl.fromTo("#slow-fix", { opacity: 0, y: -22 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, 3.7);',
        ]
    ),
)

# ---------------------------------------------------------------- end: the feed has a last card, and a receipt
SECONDS["end"] = 6.6
scene(
    "end",
    """
    #end-list { position: absolute; left: 170px; top: 120px; width: 600px; height: 1300px; }
    #end-list .card { width: 600px; }
    #end-foot { position: absolute; left: 0; top: 860px; width: 600px; border-top: 2px solid var(--line); padding-top: 26px; font: 400 30px "Inter", sans-serif; color: var(--muted); }
    #end-caught { position: absolute; left: 900px; top: 190px; font-size: 104px; opacity: 0; }
    #end-receipt { position: absolute; left: 904px; top: 390px; width: 860px; opacity: 0; }
    .num { display: flex; align-items: baseline; gap: 22px; font: 400 34px "Inter", sans-serif; white-space: nowrap; }
    .num b { font: 400 150px/1 "Fraunces", serif; letter-spacing: -0.03em; color: var(--ink); }
    .num.kept b { color: var(--rust); }
    #end-bar { margin: 18px 0 14px; height: 14px; border-radius: 7px; background: var(--line); overflow: hidden; }
    #end-fill { width: 100%; height: 100%; background: var(--rust); transform-origin: left center; }
    #end-kept { opacity: 0; }
""",
    f"""      <div id="end-list">
{card("end-c1", "maya", "x", "Low tide at 6:40 tomorrow. Bring boots.", 0, 0)}
{card("end-c2", "john", "youtube", "I ran the new chip for a week. The video is up.", 0, 280)}
{card("end-c3", "lena", "facebook", "Marathon training, week 9. Twenty miles and still smiling.", 0, 560)}
        <div id="end-foot">That was the last one.</div>
      </div>
      <div class="say" id="end-caught">You're caught up.</div>
      <div id="end-receipt">
        <div class="num"><b>600</b><span>posts your feeds showed you today</span></div>
        <div id="end-bar"><div id="end-fill"></div></div>
        <div class="num kept" id="end-kept"><b>12</b><span>passed your rules</span></div>
      </div>
""",
    """      tl.fromTo("#end-list", { y: 0 }, { y: -610, duration: 1.8, ease: "power2.inOut" }, 0.1);
      tl.fromTo("#end-caught", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, 1.6);
      tl.fromTo("#end-receipt", { opacity: 0 }, { opacity: 1, duration: 0.4, ease: "power2.out" }, 2.3);
      tl.fromTo("#end-fill", { scaleX: 1 }, { scaleX: 0.02, duration: 0.9, ease: "power3.inOut" }, 2.9);
      tl.fromTo("#end-kept", { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }, 3.6);
""",
)

# ---------------------------------------------------------------- ask: it remembers what you read
ASKED = "/ask what was that lithium piece?"
ask_bar, ask_bar_script = typed_bar("ask", [(ASKED, 0.3)])
ANSWERED = round(0.3 + KEYS * len(ASKED) + 0.4, 2)
REMEMBERED = [("mail", "The Battery Letter, in your mail", "14 March"), ("x", "John Doe's thread on X", "2 April"), ("youtube", "A twelve minute talk you watched", "9 May")]
SECONDS["ask"] = 7.2
scene(
    "ask",
    """
    .topline { position: absolute; left: 100px; top: 56px; font-size: 56px; }
    #ask-card { position: absolute; left: 310px; top: 210px; width: 1300px; padding: 46px 60px 44px; border-radius: 22px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 20px 60px rgba(35, 39, 32, .1); box-sizing: border-box; opacity: 0; }
    #ask-from { font: 400 28px "Inter", sans-serif; color: var(--rust); }
    #ask-answer { margin-top: 14px; font-size: 68px; }
    .mem { display: grid; grid-template-columns: 52px 1fr 200px; align-items: center; padding: 18px 0; border-top: 1px solid var(--line); font: 400 32px "Inter", sans-serif; opacity: 0; }
    .mem .mark { width: 36px; height: 36px; object-fit: contain; }
    .mem .when { text-align: right; color: var(--muted); }
    #ask-mems { margin-top: 34px; }
    #ask-kept { margin-top: 22px; font: 400 26px "JetBrains Mono", monospace; color: var(--muted); opacity: 0; }
""",
    f"""      <div class="say topline">It remembers what you read.</div>
      <div id="ask-card">
        <div id="ask-from">from everything you have read</div>
        <div class="say" id="ask-answer">Sodium may beat lithium on cost by 2030.</div>
        <div id="ask-mems">
{chr(10).join(f'          <div class="mem">{site_mark(source)}<span>{where}</span><span class="when">{when}</span></div>' for source, where, when in REMEMBERED)}
        </div>
        <div id="ask-kept">41,208 things you have read, kept on your Mac</div>
      </div>
{ask_bar}
{sound("ask-enter", "click", ANSWERED - 0.25, 0.36, 0.4)}
""",
    "\n".join(
        [
            *ask_bar_script,
            f'      tl.fromTo("#ask-card", {{ opacity: 0, y: 40 }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }}, {ANSWERED});',
            f'      tl.fromTo(".mem", {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: "power2.out", stagger: 0.18 }}, {ANSWERED + 0.5:g});',
            f'      tl.to("#ask-kept", {{ opacity: 1, duration: 0.4 }}, {ANSWERED + 1.3:g});',
        ]
    ),
)


# ---------------------------------------------------------------- file: what you said is a text file, yours to share
FILE_ROWS = ["# Feed", "", "## Sources", "* X home timeline", "* LinkedIn feed", "* YouTube: @johndoe", "* Mail: inbox", "", "## Rules", "* No extreme politics.", "* No violence."]
FILE_LINES = [("file-l1", "Your algorithm<br />is a text file.", 0.4, 3.1), ("file-l2", "Read it.", 3.2, 4.2), ("file-l3", "Edit it.", 4.3, 5.8), ("file-l4", "Delete it.", 5.9, 7.3), ("file-l5", "Share it.", 7.4, 10.2), ("file-l6", "It's yours.", 10.3, 99)]
SHARED = [("health_news.md", "from a doctor", "* No miracle cures. Trials before headlines."), ("kids_youtube.md", "from a parent", "* Only science and building. 30 minutes.")]
SECONDS["file"] = 12.8
rows = "\n".join(f'          <div class="row{" h" if text.startswith("#") else ""}">{text or "&nbsp;"}</div>' for text in FILE_ROWS)
shared = "\n".join(f'      <div class="given" id="file-g{index + 1}" style="top: {600 + index * 176}px;"><div class="gname">{name}</div><div class="gwho">{who}</div><div class="grule">{rule}</div></div>' for index, (name, who, rule) in enumerate(SHARED))
scene(
    "file",
    """
    #file-sheet { position: absolute; left: 150px; top: 100px; width: 800px; height: 880px; border-radius: 18px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 24px 70px rgba(35, 39, 32, .12); overflow: hidden; }
    #file-sheet .bar { padding: 18px 34px; border-bottom: 1px solid var(--line); font: 400 24px "JetBrains Mono", monospace; color: var(--muted); }
    #file-rows { padding: 22px 34px; font: 400 30px/52px "JetBrains Mono", monospace; }
    #file-rows .row { height: 52px; white-space: pre; }
    #file-rows .h { color: var(--rust); font-weight: 600; }
    #file-cut, #file-dot { display: inline-block; }
    #file-caret { display: inline-block; width: 3px; height: 34px; margin-bottom: -6px; background: var(--rust); opacity: 0; }
    #file-got { color: var(--rust); opacity: 0; }
    .fline { position: absolute; left: 1050px; top: 300px; font-size: 92px; opacity: 0; }
    .given { position: absolute; left: 1050px; width: 720px; padding: 20px 28px 22px; border-radius: 16px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 12px 32px rgba(35, 39, 32, .08); box-sizing: border-box; opacity: 0; }
    .gname { font: 600 28px "JetBrains Mono", monospace; color: var(--rust); }
    .gwho { position: absolute; right: 28px; top: 22px; font: 400 26px "Inter", sans-serif; color: var(--muted); }
    .grule { margin-top: 10px; font: 400 26px "JetBrains Mono", monospace; }
""",
    f"""      <div id="file-sheet">
        <div class="bar">views / feed.md</div>
        <div id="file-rows">
{rows}
          <div class="row" id="file-edit">* Nothing bleak<span id="file-caret"></span><span id="file-cut"> tonight</span><span id="file-dot">.</span></div>
          <div class="row" id="file-gone">* No unboxing.</div>
          <div class="row" id="file-got">* No miracle cures.</div>
        </div>
      </div>
{chr(10).join(f'      <div class="say fline" id="{line_id}">{words}</div>' for line_id, words, _, _ in FILE_LINES)}
{shared}
{sound("file-k1", "key-press", 4.95, 0.43, 0.35)}
{sound("file-k2", "key-press", 6.6, 0.43, 0.35)}
{sound("file-k3", "pop", 8.9, 0.7, 0.2)}
""",
    "\n".join(
        [
            *[
                line
                for line_id, _, shows, hides in FILE_LINES
                for line in (
                    f'      tl.fromTo("#{line_id}", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: "power3.out" }}, {shows});',
                    f'      tl.to("#{line_id}", {{ opacity: 0, duration: 0.15 }}, {hides});' if hides < 90 else "",
                )
                if line
            ],
            # Edit it: " tonight" is picked and taken out; the full stop closes up.
            '      tl.to("#file-caret", { opacity: 1, duration: 0.1 }, 4.5);',
            '      tl.to("#file-cut", { backgroundColor: "rgba(181, 64, 27, .26)", duration: 0.2 }, 4.6);',
            '      tl.to("#file-cut", { opacity: 0, duration: 0.12 }, 5.0);',
            '      tl.to("#file-dot", { x: -144, duration: 0.14, ease: "power2.out" }, 5.02);',
            '      tl.to("#file-caret", { opacity: 0, duration: 0.1 }, 5.6);',
            # Delete it: a whole rule is picked, then gone.
            '      tl.to("#file-gone", { backgroundColor: "rgba(181, 64, 27, .26)", duration: 0.2 }, 6.1);',
            '      tl.to("#file-gone", { opacity: 0, duration: 0.2 }, 6.6);',
            # Share it: other people's files arrive, and one of a doctor's rules becomes yours.
            '      tl.fromTo(".given", { opacity: 0, x: 40 }, { opacity: 1, x: 0, duration: 0.4, ease: "power3.out", stagger: 0.15 }, 7.6);',
            '      tl.to("#file-g1", { borderColor: "#b5401b", duration: 0.2 }, 8.8);',
            '      tl.to("#file-got", { opacity: 1, duration: 0.3 }, 8.95);',
        ]
    ),
)

# ---------------------------------------------------------------- asks: what will you ask for?
# Five sentences from five lives, each with a glimpse of what came back. Then the question is the viewer's.
ASKS = [
    ("a renter", "Flats under $3,000, my commute first.", "flats"),
    ("a parent", "Only science and building videos. Thirty minutes.", "kids"),
    ("a researcher", "This week's battery papers, as a podcast for Friday's drive.", "pod"),
    ("a daughter", "My mother's posts, read to me in Portuguese.", "lang"),
    ("anyone with bills", "Every bill and deadline, from every portal, on one page.", "bills"),
]
ask_times, clock = [], 0.0
for _, words, _ in ASKS:
    seconds = round(0.3 * len(words.split()) + 0.9, 1)
    ask_times.append((clock, seconds))
    clock = round(clock + seconds, 1)
ASK_END = clock
SECONDS["asks"] = round(ASK_END + 2.6, 1)
pod = "".join(f'<i style="height: {24 + (index * 37) % 96}px"></i>' for index in range(34))
GLIMPSE = {
    "flats": "".join(f'<div class="grow"><span>{place}</span><b>{commute}</b></div>' for place, _, commute in FLATS),
    "kids": '<div class="tiles"><div style="background: #b9cbb5;">volcanoes</div><div style="background: #c9d6df;">bridges</div><div style="background: #e6d49a;">gears</div></div><div class="left">30 minutes, then it ends</div>',
    "pod": f'<div class="podwave">{pod}</div><div class="left">38 minutes, ready Friday at 8</div>',
    "lang": '<div class="pt">A maré baixa é às 6:40. Leva botas.</div><div class="left">read aloud</div>',
    "bills": '<div class="grow"><span>School fee</span><b>Friday</b></div><div class="grow"><span>Power bill, $84</span><b>the 3rd</b></div><div class="grow"><span>Car insurance renews</span><b>in 12 days</b></div>',
}
asks_body = [
    f'      <div class="clip askbox" id="asks-{index + 1}" data-start="{ask_times[index][0]:g}" data-duration="{ask_times[index][1]:g}" data-track-index="1">\n'
    f'        <div class="whose" id="asks-w{index + 1}">{who}</div><div class="say wish" id="asks-s{index + 1}">{words}</div><div class="glimpse {kind}" id="asks-g{index + 1}">{GLIMPSE[kind]}</div>\n      </div>'
    for index, (who, words, kind) in enumerate(ASKS)
]
asks_script = []
for index in range(len(ASKS)):
    at = ask_times[index][0]
    asks_script.append(f'      tl.fromTo("#asks-s{index + 1}", {{ opacity: 0, y: 26 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: "power3.out" }}, {at + 0.05:g});')
    asks_script.append(f'      tl.fromTo("#asks-g{index + 1}", {{ opacity: 0, x: 50 }}, {{ opacity: 1, x: 0, duration: 0.45, ease: "power3.out" }}, {at + 0.7:g});')
asks_script.append(f'      tl.fromTo("#asks-you", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, {ASK_END + 0.1:g});')
scene(
    "asks",
    """
    .askbox { position: absolute; inset: 0; }
    .whose { position: absolute; left: 150px; top: 380px; font: 400 30px "Inter", sans-serif; color: var(--rust); }
    .wish { position: absolute; left: 146px; top: 436px; width: 900px; font-size: 80px; }
    .glimpse { position: absolute; left: 1150px; top: 380px; width: 620px; padding: 30px 36px; border-radius: 20px; background: var(--panel); border: 1px solid var(--line); box-shadow: 0 16px 44px rgba(35, 39, 32, .1); box-sizing: border-box; font: 400 30px "Inter", sans-serif; }
    .grow { display: flex; justify-content: space-between; gap: 20px; padding: 16px 0; border-top: 1px solid var(--line); }
    .grow:first-child { border-top: 0; }
    .grow b { color: var(--rust); font-weight: 600; white-space: nowrap; }
    .tiles { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
    .tiles div { height: 130px; border-radius: 14px; display: grid; place-items: end start; padding: 12px; box-sizing: border-box; font: 600 24px "Inter", sans-serif; }
    .left { margin-top: 18px; color: var(--muted); }
    .podwave { display: flex; align-items: center; gap: 5px; height: 130px; }
    .podwave i { flex: 1; border-radius: 4px; background: var(--rust); }
    .pt { font: 400 46px/1.15 "Fraunces", serif; letter-spacing: -0.02em; }
    #asks-you { position: absolute; left: 0; right: 0; top: 440px; text-align: center; font-size: 132px; }
""",
    "\n".join(asks_body) + f'\n      <div class="clip askbox" id="asks-last" data-start="{ASK_END:g}" data-duration="{SECONDS["asks"] - ASK_END:g}" data-track-index="1"><div class="say" id="asks-you">What will you ask for?</div></div>\n',
    "\n".join(asks_script),
)

# ---------------------------------------------------------------- ending: your way, the real mountains, the year
# The line the owner liked, on the painted card. The painting becomes the opening's real sunrise, the window closes
# on it once more and gets the timeline's next year. Then the mark and where to get it.
WAY_UNTIL, REAL_FROM, TAG_FROM, CLOSE, YEAR_NOW, CHOOSE, RISE, END_SECONDS = 4.0, 4.0, 5.2, 8.8, 9.5, 10.4, 12.6, 20.2
SECONDS["ending"] = END_SECONDS
CREDITS = "Photographs: Joi Ito, Michael Hicks, Marcus Quigmire (CC BY 2.0). Music: Grieg, Peer Gynt, played by the Musopen Symphony (public domain).<br />The archive voices are public records. None of them endorses openMoi."
scene(
    "ending",
    f"""
    #ending-text {{ position: absolute; left: 160px; top: 320px; font-size: 92px; }}
    #ending-world {{ position: absolute; inset: 0; opacity: 0; }}
    #ending-world video {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; object-fit: cover; }}
    #ending-pic {{ position: absolute; left: 1040px; top: 250px; width: 720px; height: 480px; border-radius: 18px; overflow: hidden; box-shadow: 0 30px 80px rgba(35, 39, 32, .22); }}
    #ending-pic img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    #ending-scrim {{ position: absolute; inset: 0; background: linear-gradient(to top, rgba(12, 12, 10, .7), rgba(12, 12, 10, 0) 56%); opacity: 0; }}
    #ending-tag {{ position: absolute; left: 150px; top: 720px; font-size: 104px; color: #fcf8ef; opacity: 0; }}
    #ending-tag em {{ color: #ff9a72; }}
    #ending-year {{ position: absolute; left: 0; right: 0; top: 806px; text-align: center; font: italic 500 116px/1 "Fraunces", serif; color: #ece4d0; }}
    #ending-arc {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; }}
    #ending-arc text {{ font: 500 72px "Fraunces", serif; fill: #ece4d0; }}
    #ending-dot {{ position: absolute; left: {CX - DISC // 2}px; top: {CY - DISC // 2}px; width: {DISC}px; height: {DISC}px; border-radius: 50%; background: {RUST}; opacity: 0; }}
    #ending-mark {{ position: absolute; left: {MARK_LEFT}px; top: {CY - MARK // 2}px; width: {MARK}px; height: {MARK}px; }}
    #ending-ring {{ stroke-dasharray: 100 120; stroke-dashoffset: 110; }}
    #ending-name {{ position: absolute; left: {MARK_LEFT + MARK + 28}px; top: {CY - NAME_SIZE // 2}px; font-size: {NAME_SIZE}px; line-height: 1; }}
    #ending-sub {{ position: absolute; left: 0; right: 0; top: 590px; text-align: center; font: italic 400 46px "Fraunces", serif; opacity: 0; }}
    #ending-url {{ position: absolute; left: 0; right: 0; top: 690px; text-align: center; font: 400 38px "JetBrains Mono", monospace; opacity: 0; }}
    #ending-credits {{ position: absolute; left: 0; right: 0; top: 960px; text-align: center; font: 400 20px/1.5 "Inter", sans-serif; color: var(--muted); opacity: 0; }}
""",
    f"""      <svg id="ending-defs" width="0" height="0"><defs><path id="ending-path" d="M 240 676.7 A 1150 1150 0 0 0 1680 676.7" /></defs></svg>
      <div class="say" id="ending-text">The web was meant<br />to be read<br />your way.</div>
      <div id="ending-world">
        <video id="ending-mountain" class="clip" data-start="{REAL_FROM}" data-duration="{RISE + 0.6 - REAL_FROM:g}" data-hf-media-start-basis="local" data-track-index="1" src="assets/video/mountain_long.mp4" muted playsinline></video>
        <div id="ending-scrim"></div>
      </div>
      <div id="ending-pic"><img src="assets/img/morning.png" alt="" /></div>
      <div class="say" id="ending-tag">See the reality<br /><em>you want to see.</em></div>
      <div class="clip" id="ending-year" data-start="{YEAR_NOW}" data-duration="{CHOOSE - YEAR_NOW:g}" data-track-index="2">2027</div>
      <svg class="clip" id="ending-arc" data-start="{CHOOSE}" data-duration="{RISE - CHOOSE:g}" data-track-index="3" viewBox="0 0 1920 1080"><text><textPath href="#ending-path" startOffset="50%" text-anchor="middle">You choose.</textPath></text></svg>
      <div id="ending-dot"></div>
      <svg id="ending-mark" viewBox="-2 -2 44 44"><ellipse id="ending-ring" cx="20" cy="20" rx="20" ry="7" transform="rotate(-33 20 20)" fill="none" stroke="{RUST}" stroke-width="1.8" pathLength="100" /></svg>
      <div class="say" id="ending-name" style="clip-path: inset(0 100% 0 0);">openMoi</div>
      <div id="ending-sub">Open source. On your Mac.</div>
      <div id="ending-url">{ADDRESS}</div>
      <div id="ending-credits">{CREDITS}</div>
      <audio id="ending-birds" class="clip" data-start="{REAL_FROM + 0.2:g}" data-duration="5.6" data-hf-media-start-basis="local" data-track-index="7" data-volume="0.7" data-fade-out="0.8" src="assets/audio/opening/birds.m4a"></audio>
""",
    f"""      tl.fromTo("#ending-text", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }}, 0.1);
      tl.fromTo("#ending-pic", {{ scale: 0.97 }}, {{ scale: 1, duration: {WAY_UNTIL - 0.2:g}, ease: "none" }}, 0);
      tl.to("#ending-text", {{ opacity: 0, duration: 0.3, ease: "power1.in" }}, {WAY_UNTIL - 0.3:g});
      tl.to("#ending-pic", {{ x: -440, y: 50, scale: 2.68, borderRadius: 0, duration: 1.0, ease: "power3.inOut" }}, {WAY_UNTIL - 0.1:g});
      tl.set("#ending-world", {{ opacity: 1 }}, {REAL_FROM + 0.95:g});
      tl.set("#ending-stage", {{ backgroundColor: "#050505" }}, {REAL_FROM + 0.95:g});
      tl.to("#ending-pic", {{ opacity: 0, duration: 0.8, ease: "power1.inOut" }}, {REAL_FROM + 1.0:g});
      tl.to("#ending-scrim", {{ opacity: 1, duration: 0.6 }}, {TAG_FROM - 0.3:g});
      tl.fromTo("#ending-tag", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, {TAG_FROM});
      tl.to("#ending-tag, #ending-scrim", {{ opacity: 0, duration: 0.35, ease: "power1.in" }}, {CLOSE - 0.4:g});
      tl.fromTo("#ending-world", {{ clipPath: "circle(1300px at {CX}px {CY}px)" }}, {{ clipPath: "circle({DISC // 2}px at {CX}px {CY}px)", duration: 0.6, ease: "power3.inOut", immediateRender: false }}, {CLOSE});
      tl.to("#ending-dot", {{ opacity: 1, duration: 0.7, ease: "power2.inOut" }}, {RISE});
      tl.to("#ending-stage", {{ backgroundColor: "{PAPER}", duration: 1.4, ease: "power2.inOut" }}, {RISE + 0.2:g});
      tl.set("#ending-world", {{ opacity: 0 }}, {RISE + 0.7:g});
      tl.to("#ending-dot", {{ x: {MARK_X - CX}, scale: {BODY / DISC:.4f}, duration: 1.5, ease: "power3.inOut" }}, {RISE + 0.3:g});
      tl.to("#ending-ring", {{ strokeDashoffset: 0, autoRound: false, duration: 0.7, ease: "power2.inOut" }}, {RISE + 1.5:g});
      tl.to("#ending-name", {{ clipPath: "inset(0 0% 0 0)", duration: 0.7, ease: "power3.inOut" }}, {RISE + 1.4:g});
      tl.to("#ending-sub", {{ opacity: 1, duration: 0.5 }}, {RISE + 2.2:g});
      tl.to("#ending-url", {{ opacity: 1, duration: 0.5 }}, {RISE + 2.6:g});
      tl.to("#ending-credits", {{ opacity: 0.85, duration: 0.6 }}, {RISE + 3.2:g});
""",
)

# ---------------------------------------------------------------- the film: every scene in order, the music under it
ORDER = ("opening", "link", "live", "day", "brief", "forms", "pages", "clusters", "rules", "slow", "end", "ask", "file", "asks", "ending")
hosts, starts, clock = [], {}, 0
for index, name in enumerate(ORDER):
    starts[name] = clock
    after = ORDER[index + 1] if index + 1 < len(ORDER) else ""
    held = SECONDS[name] + (OVERLAP if ENTER.get(after, "cut").split()[0] == "iris" else 0)
    hosts.append(
        f'      <div id="{name}" data-composition-id="{name}" data-composition-src="compositions/{name}.html" data-start="{clock:g}" data-duration="{held:g}" data-track-index="{1 + index % 2}" data-track-kind="graphics" data-width="1920" data-height="1080" style="z-index: {index + 1};"></div>'
    )
    clock = round(clock + SECONDS[name], 2)
# The music is Grieg's Peer Gynt, cut by tools/music_beds.py to these marks. Morning Mood opens the film on the real
# sunrise; In the Hall of the Mountain King creeps in under the history and breaks loose as the feed takes over, then
# stops dead; Morning Mood's sunrise lands on the name and steps out for openMoi's own film and voice; Anitra's Dance
# runs under the tour; Morning Mood rises once more on the real mountains at the end.
said = [(start, start + seconds) for _, start, seconds, _, _, _ in VOICES if start < SILENCE_FROM]
BEDS = {
    "mm_nature": {"start": 0, "seconds": round(NATURE + 0.4, 2)},
    "mk_takeover": {"start": beat_starts[1], "seconds": round(SILENCE_FROM - beat_starts[1], 2), "explodes": round(FEED_FROM + FRENZY, 2), "voices": said},
    "mm_reveal": {"start": round(NAME_WHOLE - 4.2, 2), "seconds": round(starts["day"] + 1.9 - (NAME_WHOLE - 4.2), 2), "name_whole": NAME_WHOLE, "voice_ends": round(TURN + HARD + 4.4, 2)},
    "anitra_tour": {"start": starts["forms"], "seconds": round(starts["asks"] + ASK_END + 0.8 - starts["forms"], 2)},
    "mm_ending": {"start": starts["ending"], "seconds": END_SECONDS, "sunrise_at": TAG_FROM},
}
(PROJECT / "timeline.json").write_text(json.dumps({"seconds": clock, "starts": starts, "beds": BEDS}, indent=2) + "\n")
music = "\n".join(
    f'      <audio id="{name.replace("_", "-")}" class="clip" data-start="{bed["start"]:g}" data-duration="{bed["seconds"]:g}" data-track-index="6" data-volume="1" src="assets/audio/music/{name}.m4a"></audio>' for name, bed in BEDS.items()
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
    <div id="root" data-composition-id="main" data-start="0" data-duration="{clock:g}" data-width="1920" data-height="1080">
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
print("scenes:", ", ".join(f"{name} {starts[name]:g}" for name in ORDER))
