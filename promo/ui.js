// The interface as it should be one day: one window, a line to say what you want and cards. Everyone and
// everything in the feed is invented.
const FEED = [
  { id: "maya", kind: "post", who: "Maya Okafor", handle: "@mayabuilds", via: "X", when: "2h", words: "Shipped the thing I was scared to ship. It is small. It works.", h: 204, tags: ["friend"] },
  { id: "senate", kind: "article", who: "The Ledger", via: "News", when: "1h", title: "Senate fight erupts over midnight budget vote", art: ["court", "ash", 3], h: 348, tags: ["politics"] },
  { id: "deven", kind: "post", who: "Deven Rao", handle: "@devenrao", via: "X", when: "3h", words: "Humbled to announce I have been named to the 30 under 30. Again.", h: 204, tags: ["brag"] },
  { id: "tides", kind: "video", who: "Tidepool Lab", via: "YouTube", when: "5h", title: "How tides actually work", meta: "14 min", art: ["waves", "sea", 5], h: 318, tags: ["science"] },
  { id: "ceo", kind: "article", who: "Buzzline", via: "News", when: "40m", title: "You won't BELIEVE what this CEO said about your generation", art: ["flame", "alarm", 2], h: 382, tags: ["rage", "bait"] },
  { id: "sam", kind: "mail", who: "Sam Rivera", via: "Mail", when: "9:12", title: "Dinner Thursday?", words: "Found a place near the station. Seven works if you can make it.", h: 222, tags: ["friend"] },
  { id: "party", kind: "post", who: "Patriot Signal", handle: "@realsignal", via: "X", when: "12m", words: "THEY are destroying everything you love. Wake up. Thread.", h: 204, tags: ["politics", "rage"] },
  { id: "earth", kind: "article", who: "Orbit Review", via: "News", when: "4h", title: "A spacecraft looked back at Earth to learn how to spot oceans", art: ["planet", "space", 9], h: 382, tags: ["science"] },
  { id: "grind", kind: "post", who: "Chad Mercer", handle: "@grindset", via: "LinkedIn", when: "6h", words: "Up at 4. Ran ten miles. Closed a seven figure deal before breakfast.", h: 204, tags: ["brag"] },
  { id: "shoe", kind: "product", who: "Amazon", via: "Amazon", when: "", title: "Trail shoe, 240 g", meta: "$129", art: ["object", "dawn", 4], h: 318, tags: [] },
  { id: "poll", kind: "article", who: "The Ledger", via: "News", when: "2h", title: "Poll shock: what the numbers are hiding", art: ["city", "ash", 11], h: 348, tags: ["politics"] },
  { id: "spiral", kind: "video", who: "Numberwork", via: "YouTube", when: "1d", title: "The math inside a sunflower", meta: "9 min", art: ["garden", "field", 6], h: 318, tags: ["science"] },
  { id: "noor", kind: "post", who: "Noor Haddad", handle: "@noor", via: "Instagram", when: "1h", words: "First tomatoes of the year. Come take some.", art: ["garden", "dawn", 8], h: 392, tags: ["friend"] },
  { id: "idiot", kind: "post", who: "Hot Takes Daily", handle: "@hottakes", via: "X", when: "8m", words: "Anyone who disagrees with me on this is an idiot.", h: 174, tags: ["rage"] },
  { id: "food", kind: "article", who: "Buzzline", via: "News", when: "3h", title: "The one food doctors avoid", art: ["cells", "dusk", 7], h: 318, tags: ["bait"] },
  { id: "lake", kind: "post", who: "Iris Chen", handle: "@iris", via: "X", when: "5h", words: "Cold lake. Warm coffee. No signal. Back Monday.", art: ["hills", "sea", 12], h: 392, tags: ["friend"] },
]
const BY_ID = Object.fromEntries(FEED.map((item) => [item.id, item]))
const CARD_WIDTH = 395
const FOOT = `<div class="fc_foot">${glyph("heart", 19)}${glyph("reply", 19)}${glyph("save", 19)}<span class="fc_less">${glyph("less", 19)}</span></div>`

function face(name) {
  const tint = 1 + (Array.from(name).reduce((sum, letter) => sum + letter.codePointAt(0), 0) % 4)
  return `<span class="face" style="--tint:${tint}">${name[0]}</span>`
}

// One card, drawn for what it is: someone speaking, a letter, a story, a film or a thing with a price.
function feed_card(item, width = CARD_WIDTH) {
  const card = el("article", `fc ${item.kind}`)
  card.style.width = `${width}px`
  card.style.height = `${item.h}px`
  const art = item.art ? `<div class="fc_pic">${picture(...item.art)}${item.kind === "video" ? `<span class="fc_play">${glyph("play", 22)}</span><span class="fc_len">${item.meta}</span>` : ""}</div>` : ""
  const by = `<div class="fc_by">${["post", "mail"].includes(item.kind) ? face(item.who) : ""}<span class="fc_name">${item.who}</span>${item.handle ? `<span class="fc_handle">${item.handle}</span>` : ""}<span class="fc_when">${item.via === item.who ? "" : item.via} ${item.when}</span></div>`
  const title = item.title ? `<div class="fc_title"><span class="fc_text">${item.title}</span></div>` : ""
  const words = item.words ? `<div class="fc_words"><span class="fc_text">${item.words}</span></div>` : ""
  const price = item.kind === "product" ? `<div class="fc_price">${item.meta}</div>` : ""
  const speaking = ["post", "mail"].includes(item.kind)
  card.innerHTML = `${speaking ? "" : art}<div class="fc_body">${by}${title}${words}${price}${speaking ? art : ""}${FOOT}</div><span class="fc_chip"></span>`
  return card
}

// Cards poured into columns, shortest column first: where each one lands.
function masonry(items, columns, width = CARD_WIDTH, gap = 20) {
  const tops = Array(columns).fill(0)
  const places = {}
  for (const item of items) {
    const column = tops.indexOf(Math.min(...tops))
    places[item.id] = { x: column * (width + gap), y: tops[column] }
    tops[column] += item.h + gap
  }
  return places
}

function place(node, x, y, scale = 1) {
  node.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) scale(${scale.toFixed(4)})`
}

// The window: the mark, your views by name and the one line where you say what you want.
function app_window(views = ["Today", "Deep work", "Family", "Markets"]) {
  const win = el("div", "win")
  const tabs = views.map((view, index) => `<span class="${index ? "" : "on"}">${view}</span>`).join("")
  win.innerHTML = `<div class="win_bar"><span class="win_brand">${mark(30, RUST)}openMoi</span><nav class="win_tabs">${tabs}</nav><span class="win_me">${face("You")}</span></div>
    <div class="cmd"><span class="cmd_say"></span><span class="caret"></span><span class="cmd_hint">Say what you want to see</span><span class="cmd_note"></span></div><div class="win_body"></div>`
  return { win, say: win.querySelector(".cmd_say"), caret: win.querySelector(".caret"), hint: win.querySelector(".cmd_hint"), cmd_note: win.querySelector(".cmd_note"), cmd: win.querySelector(".cmd"), body: win.querySelector(".win_body") }
}

// A rule typed in big letters with its caret, for the shots that are about one sentence.
function typed_rule(root, class_name) {
  const block = el("div", `say ${class_name}`)
  const text = el("span")
  const caret = el("span", "caret")
  block.append(text, caret)
  root.append(block)
  return { block, text, caret }
}

// The rust line of a pen through some words, every line of them: drawn(amount) takes it from nothing to all the way.
function strike_through(target) {
  target.classList.add("pen")
  return (amount) => target.style.setProperty("--pen", `${(amount * 100).toFixed(2)}%`)
}
