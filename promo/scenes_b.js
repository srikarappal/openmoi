// Part 3: plain words. You say a sentence and the page obeys it.

const WIDE = FEED.slice(0, 12)
const WIDE_PLACES = masonry(WIDE, 4)

// The window with its feed poured in.
function window_with_feed(root, items = WIDE) {
  const cam = el("div", "cam")
  const app = app_window()
  const cards = {}
  const places = masonry(items, 4)
  for (const item of items) {
    cards[item.id] = feed_card(item)
    place(cards[item.id], places[item.id].x, places[item.id].y)
    app.body.append(cards[item.id])
  }
  cam.append(app.win)
  root.append(cam)
  return { cam, app, cards, places }
}

// The line you speak into, as far as it has been typed.
function speak(app, text, time, start, per_second = 16) {
  const count = typed(app.say, text, time, start, per_second)
  app.hint.style.display = count ? "none" : ""
  app.caret.style.opacity = caret_on(time, time > start && count < text.length) ? 1 : 0
  return count === text.length
}

function rule_no_politics() {
  const rule = "No politics."
  const gone = WIDE.filter((item) => item.tags.includes("politics"))
  const after = masonry(WIDE.filter((item) => !item.tags.includes("politics")), 4)
  // Three looks, hard cut: the line as it is typed, one headline as the pen crosses it, the page closing up.
  add_shot("paper:no politics", 8, (root, length) => {
    const { cam, app, cards } = window_with_feed(root)
    const strokes = gone.map((item) => strike_through(cards[item.id].querySelector(".fc_text")))
    const target = WIDE_PLACES.senate
    const headline = { x: 100 + 40 + target.x + CARD_WIDTH / 2, y: 60 + 190 + target.y + 236 }
    const line = { x: 730, y: 185 }
    note_typing(0.25, rule, 14)
    note(2.5, "enter")
    note(2.5, "cut")
    note(2.9, "strike")
    note(4.5, "cut")
    note(4.9, "whoosh", 0.7)
    note(5.8, "chime", 0.7)
    return (time) => {
      speak(app, rule, time, 0.12, 14)
      if (time < 1.25) {
        const scale = mix(2.25, 2.45, time / 1.25)
        cam.style.transform = `translate(${(960 - line.x * scale).toFixed(1)}px, ${(470 - line.y * scale).toFixed(1)}px) scale(${scale.toFixed(4)})`
      } else if (time < 2.25) {
        const scale = mix(2.7, 2.95, time - 1.25)
        cam.style.transform = `translate(${(960 - headline.x * scale).toFixed(1)}px, ${(560 - headline.y * scale).toFixed(1)}px) scale(${scale.toFixed(4)})`
      } else {
        const scale = mix(1.035, 1.0, EASE.out3((time - 2.25) / 1.75))
        cam.style.transform = `translate(${(960 * (1 - scale)).toFixed(1)}px, ${(430 * (1 - scale)).toFixed(1)}px) scale(${scale.toFixed(4)})`
      }
      strokes.forEach((stroke) => stroke(EASE.out5(ramp(time, 1.42, 0.36))))
      const leave = EASE.io3(ramp(time, 2.4, 0.35))
      const settle = EASE.expo(ramp(time, 2.5, 0.9))
      for (const item of WIDE) {
        const card = cards[item.id]
        if (item.tags.includes("politics")) {
          card.style.opacity = 1 - leave
          place(card, WIDE_PLACES[item.id].x, WIDE_PLACES[item.id].y, 1 - leave * 0.12)
        } else place(card, mix(WIDE_PLACES[item.id].x, after[item.id].x, settle), mix(WIDE_PLACES[item.id].y, after[item.id].y, settle))
      }
      app.cmd_note.textContent = time > 2.75 ? `${Math.round(mix(0, 14, EASE.out3(ramp(time, 2.75, 0.5))))} hidden today` : ""
      app.cmd.style.borderColor = time >= 1.25 && time < 1.5 ? "var(--rust)" : ""
    }
  })
}

// Faces. The ones you know stay.
const KNOWN = [["Maya", 1], ["Sam", 3], ["Noor", 2], ["Iris", 4]]
const STRANGERS = ["dealz4u", "trendhub", "crypt0king", "viralnow", "promo_bot", "hotgoss", "winbig", "user88417"]
function rule_people() {
  const rule = ["Only people", "I know."]
  add_shot("paper:people", 4, (root, length) => {
    const block = el("div", "say mid")
    const one = el("div", "line")
    const two = el("div", "line")
    const caret = el("span", "caret")
    block.append(one, two)
    root.append(block)
    const crowd = el("div", "crowd")
    const order = [8, 0, 9, 10, 1, 11, 4, 2, 5, 6, 3, 7]
    const people = order.map((who, slot) => {
      const known = who < 4
      const person = html("div", `person${known ? " known" : ""}`, `<span class="face" style="--tint:${known ? KNOWN[who][1] : 0}">${known ? KNOWN[who][0][0] : ""}</span><span class="person_name">${known ? KNOWN[who][0] : `@${STRANGERS[who - 4]}`}</span>`)
      crowd.append(person)
      return { person, known, who, slot }
    })
    root.append(crowd)
    note_typing(0.1, rule.join(""), 26)
    note(1.6, "enter")
    for (let gone = 0; gone < 8; gone++) note(1.8 + gone * 0.12, "pop", 0.45)
    note(3, "chime", 0.7)
    return (time) => {
      typed(one, rule[0], time, 0.05, 26)
      const done = typed(two, rule[1], time, 0.05 + rule[0].length / 26, 26) === rule[1].length
      ;(two.textContent ? two : one).append(caret)
      caret.style.opacity = caret_on(time, !done) ? 1 : 0
      let stranger = 0
      people.forEach(({ person, known, who, slot }) => {
        const [column, row] = [slot % 4, Math.floor(slot / 4)]
        if (known) {
          const gather = EASE.expo(ramp(time, 1.05, 0.7))
          const [to_x, to_y] = [(who % 2) * 330 + 60, Math.floor(who / 2) * 390 + 20]
          person.style.transform = `translate(${mix(column * 205, to_x, gather).toFixed(1)}px, ${mix(row * 262, to_y, gather).toFixed(1)}px) scale(${mix(1, 1.85, gather).toFixed(4)})`
        } else {
          const leave = EASE.in3(ramp(time, 0.85 + stranger * 0.05, 0.3))
          stranger += 1
          person.style.transform = `translate(${column * 205}px, ${row * 262}px) scale(${(1 - leave).toFixed(4)})`
          person.style.opacity = 1 - leave
        }
      })
      push(block, time, length, 1, 1.02, "0% 50%")
      block.style.transform += " translateY(-52%)"
    }
  })
}

// A rule set in big letters beside the few cards it changes.
function side_rule(name, rule, beats, side, ids, tone, change) {
  add_shot(`${tone}:${name}`, beats, (root, length) => {
    const typing = typed_rule(root, side === "left" ? "mid" : "mid right_half")
    const stack = el("div", "stack")
    stack.style.cssText = `left:${side === "left" ? 1090 : 110}px;top:70px;transform:scale(1.62)`
    const cards = ids.map((id) => feed_card(BY_ID[id], 440))
    cards.forEach((card) => stack.append(card))
    root.append(stack)
    note_typing(0.4, rule, 15)
    note(3, "enter")
    const drawn = change(cards, stack, root)
    return (time) => {
      const done = typed(typing.text, rule, time, 0.2, 15) === rule.length
      typing.caret.style.opacity = caret_on(time, time > 0.2 && !done) ? 1 : 0
      drawn(time)
      push(stack, time, length, 1.62, 1.66, side === "left" ? "100% 50%" : "0% 50%")
    }
  })
}

function stacked(cards, order, gap = 16) {
  let top = 0
  const tops = {}
  for (const index of order) {
    tops[index] = top
    top += parseFloat(cards[index].style.height) + gap
  }
  return tops
}

function rule_less_bragging() {
  side_rule("less bragging", "Less bragging.", 8, "left", ["deven", "maya", "grind"], "paper", (cards) => {
    const before = stacked(cards, [0, 1, 2])
    const after = stacked(cards, [1, 0, 2])
    for (const index of [0, 2]) cards[index].querySelector(".fc_chip").textContent = "less: bragging"
    note(3.4, "soft")
    note(4.6, "whoosh", 0.6)
    return (time) => {
      const fade = EASE.io3(ramp(time, 1.6, 0.5))
      const move = EASE.expo(ramp(time, 2.25, 0.8))
      cards.forEach((card, index) => {
        place(card, 0, mix(before[index], after[index], move))
        if (index !== 1) {
          card.style.opacity = mix(1, 0.42, fade)
          card.style.filter = `grayscale(${fade.toFixed(3)})`
          card.querySelector(".fc_chip").style.opacity = fade
          card.querySelector(".fc_foot").style.opacity = 1 - fade
        }
      })
    }
  })
}

function rule_more_science() {
  side_rule("more science", "More deep science.", 8, "right", ["maya", "tides", "earth"], "paper", (cards) => {
    const before = stacked(cards, [0, 1, 2])
    const after = stacked(cards, [1, 2, 0])
    for (const index of [1, 2]) cards[index].querySelector(".fc_chip").textContent = "more: deep science"
    note(3.4, "chime")
    note(4.4, "whoosh", 0.6)
    return (time) => {
      const glow = EASE.out3(ramp(time, 1.6, 0.4))
      const move = EASE.expo(ramp(time, 2.2, 0.8))
      cards.forEach((card, index) => {
        place(card, 0, mix(before[index], after[index], move))
        if (index === 0) card.style.opacity = mix(1, 0.6, move)
        else {
          card.style.boxShadow = `0 0 0 ${(3 * glow).toFixed(2)}px var(--rust), 0 ${(18 * glow).toFixed(1)}px ${(50 * glow).toFixed(1)}px rgba(181, 64, 27, ${(0.22 * glow).toFixed(3)})`
          card.querySelector(".fc_chip").style.cssText = `opacity:${glow};color:var(--rust);left:auto;right:18px;bottom:14px`
          card.querySelector(".fc_foot").style.opacity = 1 - glow
        }
      })
    }
  })
}

// The post written to make you angry shakes, is told to stop and comes apart.
function rule_no_anger() {
  const rule_top = "Nothing built"
  const rule_bottom = "to make me angry."
  add_shot("ink:no anger", 6, (root, length) => {
    const block = el("div", "say top")
    block.style.fontSize = "124px"
    const one = el("div", "line")
    const two = el("div", "line")
    const caret = el("span", "caret")
    block.append(one, two)
    root.append(block)
    const stack = el("div", "stack")
    stack.style.cssText = "left:560px;top:520px;transform:scale(2.3)"
    const bands = 6
    const slices = Array.from({ length: bands }, (_, index) => {
      const slice = el("div", "slice")
      slice.style.width = "520px"
      slice.style.height = `${BY_ID.idiot.h}px`
      const card = feed_card(BY_ID.idiot, 520)
      const height = BY_ID.idiot.h / bands
      slice.style.clipPath = `inset(${(index * height).toFixed(1)}px 0 ${(BY_ID.idiot.h - (index + 1) * height).toFixed(1)}px 0)`
      slice.append(card)
      stack.append(slice)
      return slice
    })
    const count = el("div", "rule_note")
    count.style.cssText = "right:96px;bottom:84px;font-size:38px"
    root.append(stack, count)
    note_typing(0.2, rule_top + rule_bottom, 22)
    note(3, "enter")
    note(3.3, "glitch", 0.6)
    note(3.6, "whoosh")
    return (time) => {
      typed(one, rule_top, time, 0.1, 22)
      const done = typed(two, rule_bottom, time, 0.1 + rule_top.length / 22, 22) === rule_bottom.length
      ;(two.textContent ? two : one).append(caret)
      caret.style.opacity = caret_on(time, !done) ? 1 : 0
      const random = prng(Math.floor(time * FPS) + 99)
      const anger = time < 1.5 ? 1 : 0
      const apart = EASE.in3(ramp(time, 1.75, 0.7))
      // While it rages the whole card shakes as one; told to stop, it comes apart in bands.
      const [shake_x, shake_y] = [(random() - 0.5) * 10 * anger, (random() - 0.5) * 6 * anger]
      slices.forEach((slice, index) => {
        const way = index % 2 ? 1 : -1
        slice.style.transform = `translate(${(shake_x + way * apart * 900).toFixed(1)}px, ${shake_y.toFixed(1)}px)`
        slice.style.opacity = 1 - apart
        slice.style.filter = `grayscale(${ramp(time, 1.5, 0.2).toFixed(2)})`
      })
      count.textContent = time > 1.9 ? `${Math.round(mix(0, 31, EASE.out3(ramp(time, 1.9, 0.6))))} like it, gone today` : ""
      push(block, time, length, 1, 1.02, "0% 0%")
    }
  })
}

// The headline that will not say what it knows is read for you and rewritten.
function rule_tell_me() {
  const rule = "Just tell me."
  const bait = BY_ID.food.title
  const answer = "Processed meat."
  add_shot("paper:tell me", 6, (root, length) => {
    const typing = typed_rule(root, "top")
    const stack = el("div", "stack")
    stack.style.cssText = "left:1010px;top:150px;transform:scale(2.0)"
    const card = feed_card(BY_ID.food, 400)
    stack.append(card)
    const text = card.querySelector(".fc_text")
    const aside = el("div", "rule_note", "read for you, in the background")
    aside.style.cssText = "left:100px;bottom:96px;font-size:36px"
    root.append(stack, aside)
    note_typing(0.2, rule, 18)
    note(2, "enter")
    note_typing(2.1, "xxxxxxxxxxxx", 24)
    note_typing(3.2, answer, 16)
    note(5, "chime")
    return (time) => {
      const done = typed(typing.text, rule, time, 0.1, 18) === rule.length
      typing.caret.style.opacity = caret_on(time, !done) ? 1 : 0
      const erased = clamp(Math.floor((time - 1.05) * 60), 0, bait.length)
      const written = clamp(Math.floor((time - 1.6) * 16), 0, answer.length)
      text.textContent = written ? answer.slice(0, written) : bait.slice(0, bait.length - erased)
      text.style.color = written ? "var(--rust)" : ""
      aside.style.opacity = ramp(time, 2.3, 0.3)
      push(stack, time, length, 2.0, 2.06, "100% 50%")
    }
  })
}

// Three refusals and what is left.
function refusals() {
  const said = [
    ["paper", ["No settings."], 1],
    ["ink", ["No sliders."], 1],
    ["rust", ["No training", "an algorithm."], 2],
  ]
  for (const [tone, texts, beats] of said) {
    add_shot(`${tone}:refuse ${texts[0]}`, beats, (root, length) => {
      const block = el("div", "say low")
      block.style.cssText = "font-size:212px;font-weight:540;line-height:.98"
      for (const text of texts) block.append(el("div", "line", text))
      root.append(block)
      note(0, "slam", 0.9)
      return (time) => {
        const hit = EASE.out5(ramp(time, 0, 0.16))
        block.style.transform = `translateY(${((1 - hit) * 46).toFixed(1)}px)`
        push(root, time, length, 1, 1.02, "0% 100%")
      }
    }, null)
  }
  add_shot("paper:just say", 4, (root, length) => {
    const block = el("div", "say mid center")
    block.style.cssText = "font-size:250px;font-style:italic;color:var(--rust)"
    const parts = lines(block, ["You just say it."])
    root.append(block)
    note(0, "boom", 0.7)
    note(0, "chord")
    return (time) => {
      rise(parts, time, 0.02, 0.07, 0.6)
      push(block, time, length, 1, 1.04)
      block.style.transform += " translateY(-52%)"
    }
  }, null)
}

// Your algorithm is a file you can read.
const SHEET = ["# Feed", "", "## Sources", "* X home timeline", "* YouTube: @tidepool", "* Mail: inbox", "", "## Rules", "* No politics.", "* Less bragging.", "* More deep science.", "* Just tell me."]
function the_file() {
  const captions = [
    [0, ["Your algorithm", "is a text file."]],
    [4, ["Read it."]],
    [6, ["Edit it."]],
    [8, ["Delete it."]],
    [10, ["<i>It's yours.</i>"]],
  ]
  add_shot("ink:file", 12, (root, length) => {
    const sheet = el("div", "sheet")
    sheet.innerHTML = `<div class="sheet_tab">views / <b>feed.md</b></div>`
    const body = el("div", "sheet_lines")
    const rows = SHEET.map((text) => {
      const row = el("div", `sheet_line${text.startsWith("#") ? " head" : ""}`, text)
      body.append(row)
      return row
    })
    sheet.append(body)
    root.append(sheet)
    const blocks = captions.map(([beat, texts]) => {
      const block = el("div", "say mid")
      block.style.cssText = "left:1040px;right:60px;font-size:118px"
      const parts = lines(block, texts)
      root.append(block)
      note(beat, beat ? "slam" : "thud", 0.7)
      return { beat, block, parts }
    })
    note_typing(6.4, "No", 8)
    note(8.6, "whoosh", 0.8)
    note(10, "chord")
    const edited = rows[9]
    return (time) => {
      const beat = time / BEAT
      rows.forEach((row, index) => (row.style.opacity = time > 0.1 + index * 0.05 ? 1 : 0))
      sheet.style.transform = `perspective(1800px) rotateY(${mix(17, 12, time / length).toFixed(2)}deg) rotateX(4deg) translateY(${((1 - EASE.expo(ramp(time, 0, 0.7))) * 80).toFixed(1)}px)`
      blocks.forEach((one, index) => {
        const until = index + 1 < blocks.length ? blocks[index + 1].beat : 99
        one.block.style.display = beat >= one.beat && beat < until ? "block" : "none"
        rise(one.parts, time - one.beat * BEAT, 0.02, 0.05, 0.5)
      })
      // Edit it: "Less" is picked and becomes "No".
      if (beat >= 6 && beat < 8) {
        const local = time - 3
        edited.innerHTML = local < 0.3 ? `* <span class="pick">Less</span> bragging.` : `* ${"No".slice(0, clamp(Math.floor((local - 0.3) * 8), 0, 2))}<span class="caret"></span> bragging.`
      } else if (beat >= 8) edited.textContent = "* No bragging."
      else edited.textContent = SHEET[9]
      // Delete it: the rules are picked, then gone.
      const picked = beat >= 8 && time < 4.45
      const deleted = time >= 4.45
      rows.slice(8).forEach((row) => {
        row.style.background = picked ? "color-mix(in srgb, var(--rust) 24%, transparent)" : ""
        row.style.visibility = deleted ? "hidden" : ""
      })
    }
  })
}

function plain_words() {
  section("words")
  add_shot("paper:say what", 4, (root, length) => {
    const said = statement(root, ["Say what you want", "<b>to see.</b>"], "mid", 0.04, 0.06)
    said.block.style.fontSize = "196px"
    note(0, "thud")
    return (time) => {
      said.draw(time)
      push(said.block, time, length, 1, 1.03, "0% 50%")
      said.block.style.transform += " translateY(-52%)"
    }
  })
  rule_no_politics()
  rule_less_bragging()
  rule_more_science()
  rule_people()
  rule_no_anger()
  rule_tell_me()
  refusals()
  the_file()
}
