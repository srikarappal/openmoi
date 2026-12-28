// Parts 6 and 7: why it is yours and the ending.

function trust_lines() {
  const said = [
    [["It runs", "on your Mac."], "chip", 3],
    [["Your logins", "never leave it."], "lock", 3],
    [["Your memory", "is plain text."], "file", 3],
    [["Your model. Local,", "or any you link."], "code", 3],
    [["Open source.", "<i>MIT.</i>"], "check", 4],
  ]
  said.forEach(([texts, drawing, beats], index) => {
    add_shot(`ink:trust ${index}`, beats, (root, length) => {
      const block = statement(root, texts, "mid", 0.04, 0.06)
      block.block.style.fontSize = "164px"
      const picture_of = html("div", "trust_glyph", glyph(drawing, 420))
      const path = picture_of.querySelector("path")
      path.setAttribute("pathLength", "1")
      path.style.strokeDasharray = "1"
      root.append(picture_of)
      note(0, index === 4 ? "boom" : "thud", 0.8)
      if (index === 4) note(0, "chord")
      return (time) => {
        block.draw(time)
        path.style.strokeDashoffset = String(1 - EASE.io3(ramp(time, 0.1, 1.0)))
        push(block.block, time, length, 1, 1.03, "0% 50%")
        block.block.style.transform += " translateY(-52%)"
      }
    }, null)
  })
}

// The week's feed as six hundred dots: how few passed, how many were anger.
const DOT_COLUMNS = 30
const DOT_ROWS = 20
function mirror() {
  add_shot("paper:mirror", 12, (root, length) => {
    const random = prng(88)
    const field = el("div", "dots")
    const kinds = Array.from({ length: DOT_COLUMNS * DOT_ROWS }, (_, index) => index)
    kinds.sort(() => random() - 0.5)
    const passed = new Set(kinds.slice(0, 42))
    const anger = new Set(kinds.slice(42, 242))
    const order = Array.from(passed).sort((first, second) => first - second)
    const dots = Array.from({ length: DOT_COLUMNS * DOT_ROWS }, (_, index) => {
      const dot = el("i")
      dot.style.left = `${(index % DOT_COLUMNS) * 34}px`
      dot.style.top = `${Math.floor(index / DOT_COLUMNS) * 34}px`
      field.append(dot)
      return { dot, column: index % DOT_COLUMNS, row: Math.floor(index / DOT_COLUMNS), fall: random(), spot: order.indexOf(index) }
    })
    const phases = [
      ["This week, X showed you", "600 posts."],
      ["Your rules let through", "<b>7 percent.</b>"],
      ["A third of the rest", "<i>were anger.</i>"],
      ["Now you can see", "the machine."],
    ].map((texts, index) => {
      const block = el("div", "say mid mirror_say")
      const small = el("div", "mirror_small")
      const small_parts = split_words(small, texts[0])
      block.append(small)
      const parts = lines(block, [texts[1]])
      root.append(block)
      note(index * 3, index === 3 ? "boom" : "slam", 0.8)
      return { block, parts: [...small_parts, ...parts] }
    })
    root.append(field)
    for (let tick = 0; tick < 12; tick++) note(0.2 + tick * 0.12, "tap", 0.35)
    note(6.4, "glitch", 0.5)
    note(9.2, "whoosh", 0.7)
    return (time) => {
      const beat = time / BEAT
      phases.forEach(({ block, parts }, index) => {
        block.style.display = beat >= index * 3 && beat < index * 3 + 3 ? "block" : "none"
        rise(parts, time - index * 1.5, 0.03, 0.05, 0.5)
      })
      const sorted = EASE.io3(ramp(time, 1.7, 0.6))
      const angry = ramp(time, 3.15, 0.3)
      const fallen = EASE.in3(ramp(time, 3.7, 0.7))
      const gather = EASE.expo(ramp(time, 4.6, 0.9))
      dots.forEach((one, index) => {
        const shown = clamp(time * 26 - (one.column + one.row) * 0.5)
        let color = "var(--text)"
        let opacity = shown
        let x = 0
        let y = 0
        let scale = shown
        if (passed.has(index)) {
          if (sorted > 0) color = "var(--rust)"
          x = (((one.spot % 7) * 68 + 280 - one.column * 34) * gather)
          y = ((Math.floor(one.spot / 7) * 68 + 136 - one.row * 34) * gather)
          scale = shown * mix(1, 2.2, gather)
        } else {
          opacity = shown * mix(1, 0.2, sorted)
          if (anger.has(index) && angry > 0) {
            color = "var(--red)"
            opacity = 1 - fallen
            y = fallen * (300 + one.fall * 500)
          } else opacity *= 1 - ramp(time, 4.5, 0.4)
        }
        one.dot.style.cssText += `;background:${color};opacity:${opacity.toFixed(3)};transform:translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) scale(${scale.toFixed(3)})`
      })
      push(field, time, length, 1, 1.03, "100% 50%")
    }
  })
}

function your_way() {
  add_shot("paper:your way", 8, (root, length) => {
    const frame = html("div", "morning", `<img src="../shell/src/ui/morning.png">`)
    const image = frame.querySelector("img")
    root.append(frame)
    const said = statement(root, ["The web was meant", "to be read", "<b>your way.</b>"], "mid", 0.3, 0.08)
    said.block.style.cssText = "font-size:116px;right:auto"
    note(0, "swell", 8)
    note(0, "thud", 0.6)
    return (time) => {
      said.draw(time)
      said.block.style.transform = "translateY(-52%)"
      const arrive = EASE.expo(ramp(time, 0, 1.1))
      frame.style.transform = `translateY(${((1 - arrive) * 70).toFixed(1)}px) scale(${mix(0.97, 1.02, time / length).toFixed(4)})`
      frame.style.opacity = arrive
      image.style.transform = `scale(${mix(1.14, 1.04, time / length).toFixed(4)})`
    }
  })
}

function yours() {
  section("yours")
  trust_lines()
  mirror()
  your_way()
}

// Everything once more, faster and faster, then the one line the film is for.
const RECAP = ["No politics.", "Less bragging.", "More deep science.", "Just tell me.", "One page.", "An end.", "as a film.", "as a poster.", "as a paper.", "as a table.", "as flashcards.", "as a comic."]
function recap() {
  add_shot("paper:recap", 8, (root, length) => {
    const word = el("div", "recap_word")
    root.append(word)
    const sizes = RECAP.map((text) => Math.min(330, fit_size(text, "Fraunces", 520, 1640, -0.035)))
    RECAP.forEach((_, index) => note(index / 2, "slam", 0.55 + index / 30))
    for (let step = 0; step < 8; step++) note(6 + step / 4, "slam", 0.7 + step / 20)
    note(8, "rise", 8)
    return (time) => {
      const beat = time / BEAT
      if (beat < 6) {
        const index = Math.min(RECAP.length - 1, Math.floor(beat * 2))
        const since = time - index * (BEAT / 2)
        word.textContent = RECAP[index]
        word.style.cssText = `font-size:${sizes[index].toFixed(0)}px;color:${index % 3 === 1 ? "var(--rust)" : "var(--text)"};${index % 2 ? "right:96px;top:84px;text-align:right" : "left:96px;bottom:84px"};font-style:${index >= 6 ? "italic" : "normal"};transform:scale(${mix(1.07, 1, EASE.out5(ramp(since, 0, 0.12))).toFixed(4)});transform-origin:${index % 2 ? "100% 0" : "0 100%"}`
      } else {
        const step = Math.min(7, Math.floor((beat - 6) * 4))
        const since = time - 3 - step * (BEAT / 4)
        word.textContent = "Yours."
        word.style.cssText = `left:0;right:0;top:50%;text-align:center;color:var(--rust);font-size:${(120 + step * 62).toFixed(0)}px;font-style:italic;transform:translateY(-54%) scale(${mix(1.08, 1, EASE.out5(ramp(since, 0, 0.08))).toFixed(4)})`
      }
    }
  }, null)
}

function finale() {
  section("finale")
  recap()
  add_shot("paper:tagline", 12, (root, length) => {
    const block = el("div", "tagline")
    const first = lines(block, ["See the reality"])
    const second = lines(block, ["<b>you want to see.</b>"])
    const caret = el("span", "caret")
    block.lastChild.append(caret)
    root.append(block)
    flash(0, RUST, 0.22, 1)
    note(0, "boom", 1.2)
    note(0, "chord")
    note(2, "thud", 0.9)
    section("resolve")
    return (time) => {
      rise(first, time, 0.05, 0.09, 0.75)
      rise(second, time, 1.0, 0.09, 0.75)
      caret.style.opacity = time > 2.0 && caret_on(time, false) ? 1 : 0
      push(block, time, length, 1, 1.05)
      block.style.transform += " translateY(-54%)"
    }
  }, null)
  add_shot("paper:lockup", 12, (root, length) => {
    const lockup = el("div", "lockup end")
    const row = el("div", "row")
    const planet = html("div", "", mark(250, RUST))
    const word = el("div", "word")
    const letters = split_words(word, "openMoi")
    row.append(planet, word)
    const promise = el("div", "promise")
    const promise_parts = split_words(promise, "Open source. On your Mac.")
    const where = el("div", "under")
    const where_parts = split_words(where, "github.com/srikarappal/openmoi")
    lockup.append(row, promise, where)
    const dark = el("div", "fill")
    dark.style.background = "#000"
    root.append(lockup, dark)
    const ring = planet.querySelector(".mark_ring")
    const body = planet.querySelector(".mark_body")
    body.style.transformOrigin = "20px 20px"
    note(0, "boom", 0.9)
    note(0, "chord")
    note(11, "end")
    return (time) => {
      body.style.transform = `scale(${EASE.back(ramp(time, 0.05, 0.5)).toFixed(4)})`
      ring.style.strokeDashoffset = String(100 * (1 - EASE.io3(ramp(time, 0.15, 0.8))))
      rise(letters, time, 0.1, 0, 0.7)
      rise(promise_parts, time, 1.0, 0.06, 0.6)
      rise(where_parts, time, 2.0, 0, 0.6)
      push(lockup, time, length, 1, 1.03)
      dark.style.opacity = EASE.io3(ramp(time, length - 0.9, 0.8))
    }
  })
}
