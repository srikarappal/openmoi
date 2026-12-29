# The spec: openMoi launch film, second cut

Storyline with every line and beat: `../storyline.md`.

    GOAL:    the viewer sees that what they are shown was chosen for them, then wants the window to be theirs:
             anything, as anything
    OUTPUT:  HyperFrames, 1920 x 1080 design, rendered 3840 x 2160 at 60 fps
    TIME:    178 s. Music at 120 beats a minute from 46 s: a bar is 2 s and every scene starts on a bar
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
             source's mark; the music is silent from 71 s to 89 s while openMoi's own video and audio play

## Sources of what is not ours

* Platform marks: the owners' own files, fetched by `hyperframes media-use resolve --type logo`. Used small and
  unaltered, only to name a source. Faint line on screen: "Marks belong to their owners. openMoi is not
  affiliated with them."
* Music: Mixkit "Better Times are Coming" (Mixkit free license, not to be redistributed: `assets/audio/bed.m4a`
  is not in git).
* Archive voices and photographs: listed in `SOURCES.md` with where each came from and its rights.
