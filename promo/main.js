// The film in order. Each part adds its shots to the line; the grain and the flashes lie over everything. It is
// built once the fonts are in, because words are sized by measuring them.
const PARTS = [open_cold, their_feed, the_turn, typeof plain_words === "function" ? plain_words : null, typeof every_site === "function" ? every_site : null, typeof any_form === "function" ? any_form : null, typeof yours === "function" ? yours : null, typeof finale === "function" ? finale : null]

function build_film() {
  for (const part of PARTS) if (part) part()
  stage.append(grain, flasher)
}

window.ready = Promise.all(Array.from(document.fonts, (face) => face.load())).then(build_film)
