# The spec: openMoi launch film, second cut

Storyline with every line and beat: `../storyline.md`.

    GOAL:    the viewer sees that what they are shown was chosen for them, then wants the window to be theirs:
             anything, as anything
    OUTPUT:  HyperFrames, 1920 x 1080 design, rendered 3840 x 2160 at 60 fps
    TIME:    178 s. Every scene starts on an even second. Music from 42 s: a warm film score that plays from its
             start at the turn and ends with the film
    LOOK:    two grounds. Night (#050505) for the opening only, as the reference film uses it: one disc of
             600 px at (960, 450), a year in Fraunces italic 48 px or one line on a curve in Fraunces 40 px,
             ink #e9e1cf. Paper (#fcf8ef) for everything openMoi: ink #232720, one accent, rust #b5401b,
             on one phrase a scene. Display Fraunces 400 at 56 to 116 px, tracking -0.028em; interface Inter
             24 to 30 px; typed lines JetBrains Mono 30 px. Cards: #fffdf7, 1 px #ded9c9, radius 16,
             shadow 0 12 32 at 8%. No grain on paper. Photographs in the disc are treated before use
             (one tone, raised contrast, grain), never with filters in the page
    OBJECTS: the disc (a window); a post (face, name, handle, the source's own mark, words); the line you type
             to openMoi (a rounded bar with a rust caret); the rust pen stroke; the player; the dial of a day;
             the painted landscape; the mark (a planet with a ring)
    MOTION:  enter power3.out 0.4 to 0.7 s; move power3.inOut 1.0 to 1.1 s; exit power1.in 0.3 s; typing in
             steps, 18 px a letter; nothing moves while its words are read
    SHOTS:   one line a scene in `../storyline.md`; times in `index.html`
    BANNED:  shouted capitals, the red alarm act and flashing one word cards of the first cut; more than one
             line of display type on screen at once (the three promises excepted); text under 24 px;
             glow, particles, gradients as decoration; three cards in a row as a feature list;
             synthetic narration; real screenshots of platforms; drawn inventions
    QA:      a still at the middle of every scene; each line readable at 50% zoom; every card shows its
             source's mark; the music is silent from 71 s to 89 s while openMoi's own video and audio play;
             the swarm of alerts stops dead when "You never chose any of it." arrives

## Sources of what is not ours

* Platform marks: the owners' own files, fetched by `hyperframes media-use resolve --type logo`. Used small and
  unaltered, only to name a source. Faint line on screen: "Marks belong to their owners. openMoi is not
  affiliated with them."
* Music: Mixkit "A New Life" (Mixkit free license, not to be redistributed, so not in git). Chosen by measuring
  the reference film's music (about 123 beats a minute, mostly sustained, warm) and taking the closest hopeful
  film score. "Drawing the Sky" is kept beside it as an alternate.
* Sounds of each age: a radar ping, clicks, keys, typing and alerts from the effects bundled with HyperFrames; a
  modem handshake and birdsong from public domain recordings.
* "My day" as a video and as audio: made by openMoi itself (`shell/tests/real/promo_day.spec.ts`) from the film's
  invented posts, with the linked model and the Ava (Premium) voice.
* Archive voices and photographs: listed in `SOURCES.md` with where each came from and its rights.
