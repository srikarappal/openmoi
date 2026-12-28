// Parts 0 to 2: the cold open, the feed that is not yours and the turn to openMoi.

function section(name) {
  FILM.events.push({ time: FILM.cursor * BEAT, kind: "section", name })
}

// A statement in the serif, words coming up from behind their line.
function statement(root, texts, place = "mid", start = 0.05, stagger = 0.055) {
  const block = el("div", `say ${place}`)
  const parts = lines(block, texts)
  root.append(block)
  return { block, parts, draw: (time) => rise(parts, time, start, stagger, 0.55) }
}

function open_cold() {
  section("open")
  // Two cards, hard cut: what you did, then what you did not get to do.
  add_shot("void:open", 4, (root, length) => {
    const said = statement(root, ["You opened", "the internet today."], "mid", 0.12, 0.07)
    said.block.style.fontSize = "196px"
    note(0, "tick")
    note(2, "tick")
    return (time) => {
      said.draw(time)
      push(said.block, time, length, 1, 1.03, "0% 50%")
      said.block.style.transform += " translateY(-52%)"
    }
  }, null)
  add_shot("void:open chose", 4, (root, length) => {
    const said = statement(root, ["<i>You didn't choose</i>", "<i>a thing on it.</i>"], "mid", 0.02, 0.06)
    said.block.style.fontSize = "196px"
    const caret = el("span", "caret")
    said.block.lastChild.append(caret)
    note(0, "thud")
    note(2, "tick")
    note(3.5, "glitch", 0.7)
    return (time) => {
      said.draw(time)
      caret.style.opacity = time > 0.7 && caret_on(time, false) ? 1 : 0
      // The feed breaks in over the last quarter second.
      const shake = time > length - 0.25 ? prng(Math.floor(time * FPS))() * 30 - 15 : 0
      push(said.block, time, length, 1, 1.03, "0% 50%")
      said.block.style.transform += ` translate(${shake.toFixed(1)}px, -52%)`
    }
  }, null)
}

// The wall: columns of somebody else's cards sliding past, seen from an angle.
const WALL_SPEEDS = [210, -150, 290, -120, 250, -190]
function wall_card(random) {
  const card = el("div", "wc")
  const who = el("div", "who")
  const names = el("div")
  names.style.flex = "1"
  names.append(el("div", "bar"), el("div", "bar"))
  names.firstChild.style.width = `${40 + random() * 40}%`
  names.lastChild.style.width = `${25 + random() * 30}%`
  who.append(el("div", "av"), names)
  card.append(who)
  if (random() < 0.3) card.append(el("div", random() < 0.5 ? "tag" : "sugg", random() < 0.5 ? "SPONSORED" : "Suggested for you"))
  if (random() < 0.72) {
    const media = html("div", "media", glyph("play", 44))
    media.style.height = `${120 + Math.floor(random() * 150)}px`
    card.append(media)
  }
  for (let bar = 0; bar < 1 + Math.floor(random() * 3); bar++) {
    const line = el("div", "bar")
    line.style.width = `${45 + random() * 55}%`
    card.append(line)
  }
  if (random() < 0.34) card.append(el("div", "badge", String(1 + Math.floor(random() * 98))))
  return card
}

function build_wall(root) {
  const random = prng(41)
  const tilt = el("div", "wall_tilt")
  const columns = WALL_SPEEDS.map((speed, index) => {
    const column = el("div", "wall_col")
    column.style.left = `${index * 366}px`
    for (let card = 0; card < 16; card++) column.append(wall_card(random))
    tilt.append(column)
    return column
  })
  root.append(tilt)
  return { tilt, columns }
}

// Where the wall is and how it looks at each beat of part 1: sharp behind the shouting, soft behind the quiet lines,
// rushing at you at the end.
function wall_look(beat) {
  if (beat < 8) return { zoom: mix(1.18, 1.3, beat / 8), blur: 0, dim: 1, turn: -12 }
  if (beat < 12) return { zoom: 1.3, blur: 0, dim: 0, turn: -12 }
  if (beat < 20) return { zoom: mix(1.3, 1.42, (beat - 12) / 8), blur: 9, dim: 0.55, turn: -10 }
  if (beat < 32) return { zoom: 1.4, blur: 0, dim: 0, turn: -10 }
  const rush = EASE.in3((beat - 32) / 8)
  return { zoom: mix(1.25, 3.4, rush), blur: 0, dim: 1, turn: mix(-12, -30, rush) }
}

function their_feed() {
  section("feed")
  const start = FILM.cursor
  add_layer("void wall", start, 40, (root) => {
    const { tilt, columns } = build_wall(root)
    const tear_noise = document.getElementById("tear_noise")
    const tear_move = document.getElementById("tear_move")
    return (time) => {
      const beat = time / BEAT
      const look = wall_look(beat)
      const height = columns[0].scrollHeight
      columns.forEach((column, index) => {
        const travel = (((time + 3) * WALL_SPEEDS[index]) % (height / 2)) - height / 2
        column.style.transform = `translateY(${(WALL_SPEEDS[index] > 0 ? -travel - height / 2 : travel).toFixed(1)}px)`
      })
      tilt.style.transform = `translate(-50%, -50%) perspective(1700px) rotateX(27deg) rotateZ(${look.turn.toFixed(2)}deg) scale(${look.zoom.toFixed(4)}) translateY(-900px)`
      root.style.opacity = look.dim
      // Each beat tears the picture for a few frames.
      const since = (beat % 1) * BEAT
      const tear = look.dim && look.blur === 0 ? Math.max(0, 1 - since / 0.1) * (beat >= 32 ? 150 : 90) : 0
      tear_noise.setAttribute("seed", String(Math.floor(beat) + 2))
      tear_move.setAttribute("scale", tear.toFixed(1))
      root.style.filter = `${tear ? "url(#tear) " : ""}${look.blur ? `blur(${look.blur}px)` : ""}` || "none"
    }
  })

  // One shouted word a beat.
  for (const word of ["FOR YOU", "TRENDING", "SPONSORED", "SUGGESTED", "UP NEXT", "PROMOTED", "BREAKING", "99+"]) {
    add_shot(`clear:shout ${word}`, 1, (root) => {
      const mega = el("div", "mega loud", word)
      mega.style.fontSize = `${Math.min(620, fit_size(word, "Anton", 400, 1780)).toFixed(0)}px`
      root.append(mega)
      note(0, "slam")
      return (time) => {
        const hit = EASE.out5(ramp(time, 0, 0.14))
        const random = prng(Math.floor(time * FPS) + word.length * 977)
        const jolt = time < 0.07 ? random() * 30 - 15 : 0
        mega.style.transform = `translate(${jolt.toFixed(1)}px, -50%) scale(${mix(1.16, 1, hit).toFixed(4)})`
      }
    }, null)
  }

  // What the day came to.
  const stats = [
    ["4H 12M", "in feeds, today", 1, "#fff"],
    ["87", "ads you were served", 1, "#fff"],
    ["0", "things you asked for", 2, "var(--red)"],
  ]
  for (const [number, label, beats, color] of stats) {
    add_shot(`void:stat ${number}`, beats, (root, length) => {
      const big = el("div", "stat_number", number)
      big.style.color = color
      root.append(el("div", "stat_label", label), big)
      note(0, number === "0" ? "boom" : "slam")
      return (time) => {
        const hit = EASE.out5(ramp(time, 0, 0.16))
        big.style.transform = `translateY(${((1 - hit) * 60).toFixed(1)}px)`
        push(root, time, length, 1, 1.025, "0% 100%")
      }
    }, null)
  }

  // Quiet lines over the wall gone soft.
  const quiet = [
    [["Someone ranked it."], 2],
    [["Someone sold it."], 2],
    [["Someone decided you'd be", "<i>angry by 9:41.</i>"], 4],
  ]
  for (const [texts, beats] of quiet) {
    add_shot("clear:someone", beats, (root, length) => {
      root.append(el("div", "scrim"))
      const said = statement(root, texts, "mid", 0.03, 0.045)
      note(0, "thud")
      return (time) => {
        said.draw(time)
        push(said.block, time, length, 1, 1.025, "0% 50%")
        said.block.style.transform += " translateY(-52%)"
      }
    }, null)
  }

  // The furniture of the feed, one piece a beat, close enough to read the small print.
  const pieces = [
    (box) => box.append(html("div", "pill", `${glyph("play", 58)} Because you watched 1 video about knees`)),
    (box) => box.append(el("div", "sponsored loud", "Sponsored")),
    (box) => {
      const dial = el("div", "dial")
      const ring = el("div", "ring")
      const number = el("div", "dial_number loud", "3")
      dial.append(ring, number)
      box.append(dial, el("div", "small", "up next, whether you like it or not"))
      box.lastChild.style.color = "#8a8a8a"
      return (time) => {
        number.textContent = String(3 - Math.min(2, Math.floor(time / (BEAT / 3))))
        ring.style.background = `conic-gradient(#fff ${((time / BEAT) * 360).toFixed(1)}deg, #2a2a2a 0)`
      }
    },
    (box) => box.append(el("div", "big_badge loud", "99+")),
    (box) => {
      const spinner = el("div", "spinner")
      box.append(spinner, el("div", "small", "there is always more"))
      box.lastChild.style.color = "#8a8a8a"
      return (time) => (spinner.style.transform = `rotate(${(time * 720).toFixed(1)}deg)`)
    },
    (box) => box.append(html("div", "bait loud", "You won't <mark>believe</mark><br>what happened next")),
    (box) => {
      const row = el("div", "know")
      for (let person = 0; person < 5; person++) row.append(html("div", "", `<div class="av"></div><div class="follow">Follow</div>`))
      box.append(row, el("div", "small", "12 people you may know. you don't."))
      box.lastChild.style.color = "#8a8a8a"
    },
    (box) => box.append(html("div", "cookie", `<div class="fine">We and our 847 partners value your privacy.</div><div class="accept loud">Accept all</div><div class="manage">manage preferences</div>`)),
  ]
  pieces.forEach((fill, index) => {
    add_shot(`void:piece ${index}`, 1, (root) => {
      const frame = el("div", "frag")
      const box = el("div", "frag_in")
      frame.append(box)
      root.append(frame)
      const extra = fill(box)
      note(0, index === 3 ? "pop" : "slam", 0.8)
      return (time) => {
        const hit = index === 3 ? EASE.back(ramp(time, 0, 0.22)) : EASE.out5(ramp(time, 0, 0.14))
        box.style.transform = `scale(${mix(index === 3 ? 0.55 : 1.14, 1, hit).toFixed(4)})`
        if (extra) extra(time)
      }
    }, null)
  })
  add_shot("void:yours", 4, (root, length) => {
    const block = el("div", "say mid")
    const first = el("div", "line")
    const before = split_words(first, "They call it")
    first.append(" ")
    const struck = el("span", "struck")
    const your = split_words(struck, "your")
    const stroke = el("span", "stroke")
    struck.append(stroke)
    first.append(struck, " ")
    const after = split_words(first, "feed.")
    block.append(first)
    const second = lines(block, ["<i>It was never yours.</i>"])
    root.append(block)
    note(0, "thud")
    note(1.75, "strike")
    note(2, "boom", 0.8)
    return (time) => {
      rise([...before, ...your, ...after], time, 0.03, 0.045, 0.5)
      stroke.style.transform = `scaleX(${EASE.out5(ramp(time, 0.86, 0.16)).toFixed(4)})`
      rise(second, time, 1.0, 0.05, 0.5)
      push(block, time, length, 1, 1.03, "0% 50%")
      block.style.transform += " translateY(-52%)"
    }
  }, null)

  // More and more, until it stops.
  add_shot("clear:more", 8, (root, length) => {
    const mega = el("div", "mega loud", "MORE")
    root.append(mega)
    const black = el("div", "fill")
    black.style.background = "#000"
    root.append(black)
    for (let half = 0; half < 15; half++) note(half / 2, "slam", 0.5 + half / 30)
    note(7.5, "rise", 7.5)
    flash(7.5, "#fff", 0.1, 0.9)
    return (time) => {
      const half = Math.floor(time / (BEAT / 2))
      const random = prng(half * 131 + 5)
      const since = time - half * (BEAT / 2)
      const size = 240 + random() * 420 + half * 26
      mega.style.fontSize = `${size.toFixed(0)}px`
      mega.textContent = half % 4 === 3 ? "MORE MORE" : "MORE"
      const hit = EASE.out5(ramp(since, 0, 0.1))
      mega.style.transform = `translate(${((random() - 0.5) * 520).toFixed(0)}px, calc(-50% + ${((random() - 0.5) * 420).toFixed(0)}px)) rotate(${((random() - 0.5) * 16).toFixed(1)}deg) scale(${mix(1.25, 1, hit).toFixed(3)})`
      black.style.opacity = time > length - BEAT / 2 + 0.1 ? 1 : 0
    }
  }, null)
}

function the_turn() {
  section("turn")
  const first_line = "What if the page"
  const second_line = "obeyed "
  add_shot("void:what if", 6, (root, length) => {
    const block = el("div", "turn")
    const one = el("div", "line")
    const two = el("div", "line")
    const plain = el("span")
    const you = el("b")
    you.style.fontStyle = "italic"
    const caret = el("span", "caret")
    two.append(plain, you)
    block.append(one, two)
    root.append(block)
    note(0, "silence", 6)
    note_typing(0.9, first_line, 17)
    note_typing(3.0, `${second_line}you?`, 15)
    return (time) => {
      const typing_one = typed(one, first_line, time, 0.45, 17) < first_line.length && time > 0.45
      const count = clamp(Math.floor((time - 1.5) * 15), 0, second_line.length + 4)
      plain.textContent = second_line.slice(0, Math.min(count, second_line.length))
      you.textContent = "you?".slice(0, Math.max(0, count - second_line.length))
      const typing = typing_one || (time > 1.5 && count < second_line.length + 4)
      ;(time < 1.5 ? one : two).append(caret)
      caret.style.opacity = caret_on(time, typing) ? 1 : 0
      push(block, time, length, 1, 1.035)
      block.style.transform += " translateY(-55%)"
    }
  }, null)

  // The caret becomes a line, the line becomes the screen.
  add_shot("void:flood", 2, (root, length) => {
    const words = html("div", "turn", `<div class="line">What if the page</div><div class="line">obeyed <b style="font-style:italic">you?</b></div>`)
    words.style.transform = "translateY(-55%) scale(1.035)"
    const flood = el("div", "flood")
    root.append(words, flood)
    note(0, "whoosh")
    note(2, "rise", 2)
    let origin = 0
    return (time) => {
      // The line grows out of where the caret stood, after the last word.
      if (!origin) origin = words.querySelector("b").getBoundingClientRect().right + 14
      const tall = EASE.out5(ramp(time, 0, 0.3))
      const wide = EASE.in5(ramp(time, 0.28, length - 0.28))
      const half = mix(7, 1500, wide)
      flood.style.left = `${origin - half}px`
      flood.style.width = `${half * 2}px`
      flood.style.top = `${mix(552, 0, tall)}px`
      flood.style.bottom = `${mix(400, 0, tall)}px`
      words.style.opacity = 1 - ramp(time, 0.5, 0.3)
    }
  }, null)

  add_shot("paper:mark", 8, (root, length) => {
    const wash = el("div", "fill")
    wash.style.background = "var(--rust)"
    const lockup = el("div", "lockup")
    const row = el("div", "row")
    const planet = html("div", "", mark(300, RUST))
    const word = el("div", "word")
    const letters = split_words(word, "openMoi")
    row.append(planet, word)
    const under = el("div", "under")
    const under_words = split_words(under, "the internet, on your terms.")
    lockup.append(row, under)
    root.append(lockup, wash)
    const ring = planet.querySelector(".mark_ring")
    const body = planet.querySelector(".mark_body")
    body.style.transformOrigin = "20px 20px"
    note(0, "boom")
    note(0, "chord")
    section("groove")
    return (time) => {
      wash.style.transform = `translateY(${(-EASE.expo(ramp(time, 0, 0.55)) * 101).toFixed(2)}%)`
      body.style.transform = `scale(${EASE.back(ramp(time, 0.12, 0.5)).toFixed(4)})`
      ring.style.strokeDashoffset = String(100 * (1 - EASE.io3(ramp(time, 0.25, 0.8))))
      rise(letters, time, 0.2, 0, 0.7)
      rise(under_words, time, 1.0, 0.04, 0.5)
      push(lockup, time, length, 1, 1.03)
    }
  })
}
