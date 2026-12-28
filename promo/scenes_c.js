// Parts 4 and 5: every site in one place, then the same content in any shape.

function fit_serif(word, width, most) {
  return Math.min(most, fit_size(word, "Fraunces", 560, width, -0.055))
}

function source_names() {
  const names = [
    ["X", "your timeline", "paper", ""],
    ["YouTube", "your subscriptions", "paper", "rust"],
    ["Reddit", "your threads", "ink", ""],
    ["Mail", "your inbox", "ink", "rust"],
    ["The news", "every front page", "rust", ""],
    ["Amazon", "every listing", "rust", ""],
    ["Calendar", "your week", "paper", ""],
    ["All of it.", "", "paper", "rust"],
  ]
  names.forEach(([word, about, tone, color], index) => {
    add_shot(`${tone}:source ${word}`, 1, (root, length) => {
      const big = el("div", `source_word${index % 2 ? " right" : ""}`)
      big.style.fontSize = `${fit_serif(word, 1700, 470).toFixed(0)}px`
      if (color) big.style.color = "var(--rust)"
      if (tone === "ink" && color) big.style.color = "#ff9a72"
      const parts = split_words(big, word)
      const side = el("div", "source_note", about)
      side.style[index % 2 ? "left" : "right"] = "100px"
      root.append(big, side)
      note(0, "slam", index === 7 ? 1 : 0.75)
      return (time) => {
        rise(parts, time, 0, 0.03, 0.34)
        push(root, time, length, 1, 1.03, index % 2 ? "100% 100%" : "0% 100%")
      }
    }, null)
  })
}

function one_page() {
  add_shot("paper:one page", 8, (root, length) => {
    const { cam, cards, places } = window_with_feed(root)
    const said = statement(root, ["One page.", "<b>Yours.</b>"], "mid", 2.15, 0.08)
    said.block.style.cssText = "font-size:190px;right:auto"
    const random = prng(77)
    const from = WIDE.map(() => ({ angle: random() * Math.PI * 2, far: 1500 + random() * 700, turn: (random() - 0.5) * 50 }))
    note(0, "whoosh")
    WIDE.forEach((_, index) => note(0.3 + index * 0.12, "tap", 0.5))
    note(4, "boom", 0.7)
    note(4, "chord")
    return (time) => {
      WIDE.forEach((item, index) => {
        const arrive = EASE.expo(ramp(time, 0.05 + index * 0.06, 0.9))
        const x = places[item.id].x + Math.cos(from[index].angle) * from[index].far * (1 - arrive)
        const y = places[item.id].y + Math.sin(from[index].angle) * from[index].far * (1 - arrive)
        cards[item.id].style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) rotate(${(from[index].turn * (1 - arrive)).toFixed(2)}deg)`
      })
      const aside = EASE.expo(ramp(time, 2.0, 0.9))
      const scale = mix(mix(1, 1.02, time / 2), 0.6, aside)
      cam.style.transform = `translate(${mix(960 * (1 - scale), 800, aside).toFixed(1)}px, ${mix(430 * (1 - scale), 190, aside).toFixed(1)}px) scale(${scale.toFixed(4)})`
      said.draw(time)
      said.block.style.transform = "translateY(-52%)"
    }
  })
}

// Their page, then a rust line crosses it and leaves yours.
function lens_pair(name, beats, their_tag, your_tag, build_theirs, build_yours) {
  add_shot(`void:lens ${name}`, beats, (root, length) => {
    const theirs = el("div", "theirs")
    const yours = el("div", "yours")
    const line = el("div", "sweep_line")
    const their_draw = build_theirs(theirs)
    const your_draw = build_yours(yours)
    theirs.append(el("div", "side_tag", their_tag))
    yours.append(el("div", "side_tag", your_tag))
    root.append(theirs, yours, line)
    note(0, "slam", 0.7)
    note(1.1, "whoosh")
    note(2.6, "chime")
    return (time) => {
      const sweep = EASE.io3(ramp(time, 0.55, 0.8))
      const x = mix(-30, 1950, sweep)
      yours.style.clipPath = `inset(0 ${Math.max(0, 1920 - x).toFixed(1)}px 0 0)`
      line.style.left = `${x.toFixed(1)}px`
      line.style.opacity = sweep > 0 && sweep < 1 ? 1 : 0
      const random = prng(Math.floor(time * FPS) + 3)
      theirs.style.transform = time < 0.55 ? `translate(${((random() - 0.5) * 8).toFixed(1)}px, ${((random() - 0.5) * 6).toFixed(1)}px) scale(${mix(1.04, 1.07, time / 0.55).toFixed(4)})` : "scale(1.07)"
      if (their_draw) their_draw(time)
      if (your_draw) your_draw(Math.max(0, time - 0.95))
      push(yours, time, length, 1, 1.025)
    }
  }, null)
}

function bars(count) {
  return `<div class="bars">${Array.from({ length: count }, (_, index) => `<i style="width:${[78, 52, 64, 40][index % 4]}%"></i>`).join("")}</div>`
}

function rows_rising(rows, time, start = 0, gap = 0.06) {
  rows.forEach((row, index) => {
    const amount = EASE.expo(ramp(time, start + index * gap, 0.55))
    row.style.transform = `translateY(${((1 - amount) * 40).toFixed(1)}px)`
    row.style.opacity = amount
  })
}

function lens_shop() {
  lens_pair("shop", 5, "their page", "your page. 9 sponsored results never drew.",
    (page) => {
      const tags = [`<span class="t_tag">SPONSORED</span>`, `<span class="t_tag red">ONLY 2 LEFT</span>`, `<span class="t_tag">SPONSORED</span>`, `<span class="t_tag red">DEAL ENDS IN 04:59</span>`, `<span class="t_tag">SPONSORED</span>`]
      page.innerHTML = `<div class="t_bar"><span>megamart</span><div class="t_search">laptop</div><span>Cart (3)</span></div>
        <div class="t_rows">${tags.map((tag) => `<div class="t_row"><div class="box"></div>${bars(3)}${tag}</div>`).join("")}</div>
        <div class="t_side"><div class="t_ad">Buy<br>now</div><div class="t_ad blue">Flash<br>sale</div><div class="t_ad">You may<br>also like</div></div>
        <div class="t_pop">Wait! 10% off<small>enter your email to keep shopping</small></div>`
    },
    (page) => {
      const rows = [
        ["Aero 13", "2.4 lb", "17 h", "$1,299"],
        ["Slate Air", "2.6 lb", "14 h", "$1,149"],
        ["Kite 14", "2.7 lb", "15 h", "$1,399"],
        ["Northbook", "2.9 lb", "12 h", "$999"],
      ]
      page.innerHTML = `<div class="y_title">Laptops under $1,500, lightest first.</div><div class="y_table"><div class="y_tr head"><span>model</span><span>weight</span><span>battery, tested</span><span>price</span></div>${rows.map((row, index) => `<div class="y_tr${index ? "" : " best"}">${row.map((cell) => `<span>${cell}</span>`).join("")}</div>`).join("")}</div>`
      const drawn = Array.from(page.querySelectorAll(".y_tr"))
      return (time) => rows_rising(drawn, time)
    })
}

function lens_video() {
  lens_pair("video", 5, "their page. 40 minutes.", "your page. the 6 minutes worth watching.",
    (page) => {
      page.innerHTML = `<div class="t_bar"><span>viewtube</span><div class="t_search">how do tides work</div><span>Sign in</span></div>
        <div class="t_player">${glyph("play", 150)}</div><div class="t_next">Up next in 3 &nbsp; <span class="t_tag red">AUTOPLAY IS ON</span></div>
        <div class="t_thumbs">${Array.from({ length: 6 }, (_, index) => `<div class="t_thumb"><div class="box">${index % 2 ? "" : `<span class="live">LIVE</span>`}</div>${bars(3)}</div>`).join("")}</div>`
    },
    (page) => {
      const parts = [[11, 7], [41, 5], [79, 4]]
      const points = [["04:50", "Why the sea bulges on both sides"], ["16:20", "The experiment in a bathtub"], ["32:10", "How to read a tide table"]]
      page.innerHTML = `<div class="y_title">How tides actually work. <span style="color:var(--muted)">40 min</span></div>
        <div class="y_track">${parts.map(([left, width]) => `<div class="y_part" style="left:${left}%;width:${width}%"></div>`).join("")}</div>
        <div class="y_ticks"><span>0:00</span><span>10:00</span><span>20:00</span><span>30:00</span><span>40:00</span></div>
        <div class="y_points">${points.map(([at, what]) => `<div><b>${at}</b><span>${what}</span></div>`).join("")}</div>`
      const segments = Array.from(page.querySelectorAll(".y_part"))
      const drawn = Array.from(page.querySelectorAll(".y_points div"))
      return (time) => {
        segments.forEach((segment, index) => {
          segment.style.transformOrigin = "0 50%"
          segment.style.transform = `scaleX(${EASE.expo(ramp(time, 0.1 + index * 0.12, 0.5)).toFixed(4)})`
        })
        rows_rising(drawn, time, 0.25, 0.1)
      }
    })
}

function lens_social() {
  lens_pair("social", 6, "their page. no end.", "your page. an end.",
    (page) => {
      const random = prng(9)
      const feed = el("div", "t_feed")
      for (let card = 0; card < 12; card++) feed.append(wall_card(random))
      page.append(feed, el("div", "t_load", "loading more"))
      return (time) => (feed.style.transform = `translateY(${(-time * 900).toFixed(1)}px)`)
    },
    (page) => {
      page.innerHTML = `<div class="y_done"><div class="sun">${picture("hills", "dawn", 21)}</div><div class="big">You're caught up.</div><div class="why">Nothing else from your 40 people since yesterday.</div></div>`
      const drawn = Array.from(page.querySelector(".y_done").children)
      return (time) => rows_rising(drawn, time, 0.05, 0.12)
    })
}

function every_site() {
  section("sites")
  source_names()
  one_page()
  lens_shop()
  lens_video()
  lens_social()
}

// ---------------------------------------------------------------------------------------------------------------
// Part 5: any form. The same five stories, told to take another shape.
const STORIES = [
  { title: "A spacecraft looked back at Earth", short: "Earth, seen as a stranger", art: ["planet", "space", 9], points: ["To find oceans elsewhere, look at ours", "The glint of sunlight gives water away"] },
  { title: "How tides actually work", short: "Two bulges, one moon", art: ["waves", "sea", 5], points: ["The moon lifts the near sea", "The far sea is left behind"] },
  { title: "The math inside a sunflower", short: "Why seeds spiral", art: ["garden", "field", 6], points: ["Each seed turns 137.5 degrees", "No two ever line up"] },
  { title: "The city will plant 10,000 trees", short: "10,000 trees, by spring", art: ["city", "dusk", 14], points: ["Every street without shade first", "Residents choose the species"] },
  { title: "First tomatoes of the year", short: "Noor's tomatoes are in", art: ["garden", "dawn", 8], points: ["Come take some", "Bring a bag"] },
]

// A shot of one form, with what was asked for written in its corner.
function form_shot(name, tone, beats, asked, build) {
  add_shot(`${tone}:form ${name}`, beats, (root, length) => {
    const drawn = build(root, length)
    const tag = el("div", "form_tag")
    const slash = el("b", "", "/as ")
    const text = el("span")
    tag.append(slash, text)
    root.append(tag)
    note(0, "slam", 0.8)
    note_typing(0.1, asked, 40)
    return (time) => {
      typed(text, asked, time, 0.04, 40)
      if (drawn) drawn(time)
    }
  }, null)
}

function form_film() {
  form_shot("film", "ink", 6, "a two minute film", (root, length) => {
    const player = el("div", "player")
    const scenes = STORIES.slice(0, 3).map((story, index) => {
      const scene = html("div", "scene", `<div class="scene_text"><div class="scene_eyebrow">today, in two minutes</div><div class="scene_title">${story.title}</div>${story.points.map((point) => `<div class="scene_point">${point}</div>`).join("")}</div><div class="scene_art">${picture(...story.art)}</div><div class="scene_count">${index + 1} / 5</div>`)
      player.append(scene)
      return scene
    })
    const track = html("div", "player_track", `<i></i><span class="player_time"></span>`)
    player.append(track)
    root.append(player)
    const fill = track.querySelector("i")
    const clock = track.querySelector(".player_time")
    note(2, "cut")
    note(4, "cut")
    return (time) => {
      const enter = EASE.expo(ramp(time, 0, 0.6))
      player.style.transform = `perspective(2200px) rotateX(${((1 - enter) * 16).toFixed(2)}deg) translateY(${((1 - enter) * 120).toFixed(1)}px) scale(${mix(1.04, 1.12, time / length).toFixed(4)})`
      scenes.forEach((scene, index) => {
        const into = EASE.expo(ramp(time, index, 0.45))
        const out = index < 2 ? EASE.expo(ramp(time, index + 1, 0.45)) : 0
        scene.style.opacity = index === 0 ? 1 - out : into - out
        scene.style.transform = `translateX(${((1 - into) * 90 - out * 90).toFixed(1)}px)`
      })
      fill.style.width = `${(6 + (time / length) * 52).toFixed(2)}%`
      clock.textContent = `0:${String(8 + Math.floor(time * 12)).padStart(2, "0")} / 2:00`
    }
  })
}

function form_audio() {
  const spoken = "To find oceans on other worlds, a spacecraft turned around and studied the one it came from."
  form_shot("audio", "rust", 5, "audio for my run", (root, length) => {
    const title = el("div", "audio_title", "Your morning. Six minutes.")
    const wave = el("div", "wave")
    const random = prng(5)
    const sticks = Array.from({ length: 72 }, () => {
      const stick = el("i")
      stick.dataset.base = String(0.25 + random() * 0.75)
      wave.append(stick)
      return stick
    })
    const line = el("div", "audio_line")
    const said = spoken.split(" ").map((word) => {
      const span = el("span", "", `${word} `)
      line.append(span)
      return span
    })
    root.append(title, wave, line)
    return (time) => {
      sticks.forEach((stick, index) => {
        const swell = 0.5 + 0.5 * Math.sin(time * 9 + index * 0.55) * Math.sin(time * 3.1 + index * 0.21)
        const reach = clamp((time * 90 - index) / 6)
        stick.style.height = `${(20 + Number(stick.dataset.base) * 300 * (0.35 + 0.65 * swell) * reach).toFixed(1)}px`
      })
      said.forEach((word, index) => (word.style.opacity = index < time * 7 ? 1 : 0.38))
      push(wave, time, length, 1, 1.03)
    }
  })
}

function form_poster() {
  form_shot("poster", "paper", 5, "a poster", (root, length) => {
    const sheets = [-9, 6, -2].map((turn, index) => {
      const sheet = el("div", "poster")
      if (index === 2) sheet.innerHTML = `<div class="poster_five">5</div><div class="poster_head">things worth<br>your morning</div><div class="poster_list">${STORIES.map((story, row) => `<div><b>${row + 1}</b>${story.short}</div>`).join("")}</div><div class="poster_art">${picture("hills", "dawn", 30)}</div>`
      else sheet.style.background = index ? "var(--rust)" : "var(--ink)"
      root.append(sheet)
      return { sheet, turn }
    })
    return (time) => {
      sheets.forEach(({ sheet, turn }, index) => {
        const up = EASE.expo(ramp(time, index * 0.09, 0.75))
        sheet.style.transform = `translate(-50%, ${((1 - up) * 1200).toFixed(1)}px) rotate(${(turn * (0.4 + 0.6 * up) + (time / length) * (index === 2 ? 1 : -2)).toFixed(2)}deg)`
      })
    }
  })
}

function form_paper() {
  form_shot("paper", "ink", 5, "a morning paper", (root, length) => {
    const grey = (rows) => Array.from({ length: rows }, (_, index) => `<i style="width:${[100, 96, 99, 91, 97, 62][index % 6]}%"></i>`).join("")
    const page = html("div", "broadsheet", `<div class="bs_rule"></div><div class="bs_name">The Daily Moi</div><div class="bs_date"><span>made for one reader</span><span>your edition, 7:00</span><span>no ads, by construction</span></div><div class="bs_rule"></div>
      <div class="bs_cols"><div><div class="bs_lead">${STORIES[0].title} to learn how to spot an ocean</div><div class="bs_art"><img src="../shell/src/ui/morning.png"></div><div class="bs_text">${grey(5)}</div></div>
      <div><div class="bs_head">${STORIES[1].title}</div><div class="bs_text">${grey(7)}</div><div class="bs_head">${STORIES[3].title}</div><div class="bs_text">${grey(6)}</div></div>
      <div><div class="bs_head">${STORIES[2].title}</div><div class="bs_text">${grey(6)}</div><div class="bs_head">${STORIES[4].title}</div><div class="bs_text">${grey(7)}</div></div></div>`)
    root.append(page)
    return (time) => {
      const arrive = EASE.expo(ramp(time, 0, 0.7))
      page.style.transform = `translateX(-50%) perspective(2400px) rotateX(${mix(26, 9, arrive).toFixed(2)}deg) translateY(${(mix(260, 0, arrive) - (time / length) * 120).toFixed(1)}px) scale(${mix(1, 1.05, time / length).toFixed(4)})`
    }
  })
}

function form_cards() {
  form_shot("flashcards", "ink", 5, "flashcards", (root, length) => {
    const deck = el("div", "deck")
    deck.innerHTML = `<div class="flash back2"></div><div class="flash back1"></div><div class="flash top"><div class="flash_face"><div class="flash_from">1 of 12, from: How tides actually work</div><div class="flash_words">Why are there two high tides a day?</div></div><div class="flash_face turned"><div class="flash_from">answer</div><div class="flash_words">The moon lifts the near sea and leaves the far sea behind. Two bulges. Earth turns under both.</div></div></div>`
    root.append(deck)
    const top = deck.querySelector(".top")
    note(2, "whoosh", 0.7)
    return (time) => {
      const flip = EASE.io3(ramp(time, 1.0, 0.55))
      top.style.transform = `rotateY(${(flip * 180).toFixed(2)}deg)`
      const arrive = EASE.expo(ramp(time, 0, 0.6))
      deck.style.transform = `translate(-50%, -50%) scale(${(mix(0.8, 1, arrive) * mix(1, 1.04, time / length)).toFixed(4)})`
      deck.style.opacity = arrive
    }
  })
}

function form_table() {
  form_shot("table", "paper", 4, "one honest table", (root, length) => {
    const rows = [
      ["Alder St, 2 bed", "$2,750", "18 min", "yes"],
      ["Canal Row, 1 bed", "$2,400", "24 min", "yes"],
      ["Mill Lane, 2 bed", "$2,950", "31 min", "no"],
      ["Harbor View, 1 bed", "$2,600", "44 min", "yes"],
    ]
    const page = html("div", "fill", `<div class="y_title">Flats under $3,000. <b>Your commute first.</b></div><div class="y_table"><div class="y_tr head"><span>place</span><span>rent</span><span>door to your desk</span><span>pets</span></div>${rows.map((row, index) => `<div class="y_tr${index ? "" : " best"}">${row.map((cell) => `<span>${cell}</span>`).join("")}</div>`).join("")}</div>`)
    root.append(page)
    const drawn = Array.from(page.querySelectorAll(".y_tr"))
    return (time) => {
      rows_rising(drawn, time, 0.05, 0.07)
      push(page, time, length, 1, 1.03, "0% 50%")
    }
  })
}

function form_comic() {
  form_shot("comic", "paper", 5, "a four panel comic", (root, length) => {
    const panels = [
      `<div class="panel_art">${picture("city", "dusk", 14)}</div><div class="panel_box">The city will plant 10,000 trees.</div>`,
      `<div class="panel_face"></div><div class="bubble">Where?</div>`,
      `<div class="panel_art">${picture("garden", "field", 6)}</div><div class="bubble low">Everywhere.</div>`,
      `<div class="panel_birds">${"<i></i>".repeat(5)}</div><div class="panel_box low">Pigeons could not be reached for comment.</div>`,
    ]
    const strip = el("div", "comic")
    const drawn = panels.map((markup, index) => {
      const panel = html("div", "panel", markup)
      panel.style.setProperty("--turn", `${[-2.5, 1.5, -1, 2.5][index]}deg`)
      strip.append(panel)
      note(index * 0.75 + 0.2, "tap", 0.8)
      return panel
    })
    root.append(strip)
    return (time) => {
      drawn.forEach((panel, index) => {
        const pop = EASE.back(ramp(time, 0.1 + index * 0.375, 0.4))
        panel.style.transform = `rotate(var(--turn)) scale(${pop.toFixed(4)})`
        panel.style.opacity = pop > 0.02 ? 1 : 0
      })
      push(strip, time, length, 1, 1.035)
    }
  })
}

function form_language() {
  form_shot("language", "ink", 5, "the language I'm learning", (root, length) => {
    const card = html("div", "lang_card", `<div class="fc_by">${face("Noor Haddad")}<span class="fc_name">Noor Haddad</span><span class="fc_handle">@noor</span></div><div class="lang_words"><div class="lang_from">First tomatoes of the year. Come take some.</div><div class="lang_to">Los primeros tomates del año. Ven a llevarte algunos.</div></div><div class="lang_chip">Spanish, at your level: B1</div>`)
    root.append(card)
    const from = card.querySelector(".lang_from")
    const to = card.querySelector(".lang_to")
    const chip = card.querySelector(".lang_chip")
    note(2, "chime")
    return (time) => {
      const turn = EASE.io3(ramp(time, 1.0, 0.5))
      from.style.transform = `translateY(${(-turn * 60).toFixed(1)}px)`
      from.style.opacity = 1 - turn
      to.style.transform = `translateY(${((1 - turn) * 60).toFixed(1)}px)`
      to.style.opacity = turn
      chip.style.opacity = ramp(time, 1.3, 0.3)
      const arrive = EASE.expo(ramp(time, 0, 0.6))
      card.style.transform = `translate(-50%, -50%) scale(${(mix(0.9, 1, arrive) * mix(1, 1.04, time / length)).toFixed(4)})`
    }
  })
}

// What goes in on the left, what comes out on the right and a line for every pair.
const INTO = ["X", "YouTube", "Reddit", "Mail", "News", "Shops", "Portals", "Lectures"]
const OUT_AS = ["cards", "a film", "audio", "a poster", "a paper", "a table", "flashcards", "a comic"]
const PAIRS = [[3, 1, "Mail, as a film."], [7, 6, "Lectures, as flashcards."], [2, 5, "Threads, as one table."], [0, 2, "Feeds, as a podcast."], [4, 3, "The news, as a poster."], [5, 5, "Listings, as your table."], [1, 0, "Forty minutes, as six."], [6, 4, "Portals, as one paper."]]
function matrix() {
  add_shot("paper:matrix", 16, (root, length) => {
    const row_y = (index) => 150 + index * 112
    const left = INTO.map((word, index) => `<div class="mx_word" style="left:110px;top:${row_y(index) - 36}px">${word}</div>`).join("")
    const right = OUT_AS.map((word, index) => `<div class="mx_word out" style="right:110px;top:${row_y(index) - 36}px">${word}</div>`).join("")
    const curve = (from, to) => `M440 ${row_y(from)} C 860 ${row_y(from)}, 1060 ${row_y(to)}, 1480 ${row_y(to)}`
    const every = []
    for (let from = 0; from < 8; from++) for (let to = 0; to < 8; to++) every.push([from, to])
    const random = prng(31)
    every.sort(() => random() - 0.5)
    const svg = html("div", "fill", `<svg width="1920" height="1080" viewBox="0 0 1920 1080" fill="none">${every.map(([from, to]) => `<path class="mx_line" d="${curve(from, to)}" pathLength="1"/>`).join("")}${PAIRS.map(([from, to]) => `<path class="mx_line bold" d="${curve(from, to)}" pathLength="1"/>`).join("")}</svg>`)
    root.append(svg, html("div", "", left + right))
    const thin = Array.from(svg.querySelectorAll(".mx_line:not(.bold)"))
    const bold = Array.from(svg.querySelectorAll(".mx_line.bold"))
    const calls = PAIRS.map(([, , text], index) => {
      const call = el("div", "mx_call")
      const parts = lines(call, [text])
      root.append(call)
      note(index, "slam", 0.7)
      return { call, parts }
    })
    const last = el("div", "mx_call all")
    const last_parts = lines(last, ["Anything,", "<b>as anything.</b>"])
    root.append(last)
    note(12, "rise", 4)
    note(12, "boom")
    note(12, "chord")
    for (let tick = 0; tick < 16; tick++) note(8 + tick / 4, "tap", 0.4 + tick / 40)
    return (time) => {
      const beat = time / BEAT
      bold.forEach((path, index) => {
        const draw = EASE.out5(ramp(time, index * BEAT, 0.3))
        path.style.strokeDashoffset = String(1 - draw)
        path.style.opacity = beat >= 8 ? 0.35 : beat >= index + 1 ? 0.3 : draw ? 1 : 0
      })
      thin.forEach((path, index) => {
        const draw = EASE.out3(ramp(time, 4 + (index / thin.length) * 1.9, 0.35))
        path.style.strokeDashoffset = String(1 - draw)
      })
      calls.forEach(({ call, parts }, index) => {
        call.style.display = beat >= index && beat < index + 1 ? "block" : "none"
        rise(parts, time - index * BEAT, 0, 0.03, 0.3)
      })
      last.style.display = beat >= 12 ? "block" : "none"
      rise(last_parts, time - 6, 0.02, 0.07, 0.55)
      push(svg, time, length, 1, 1.03)
    }
  })
}

function any_form() {
  section("forms")
  add_shot("ink:change shape", 4, (root, length) => {
    const said = statement(root, ["Now change", "<i>its shape.</i>"], "mid", 0.04, 0.07)
    said.block.style.fontSize = "212px"
    said.block.querySelector("i").style.color = "#ff9a72"
    note(0, "boom", 0.8)
    return (time) => {
      said.draw(time)
      push(said.block, time, length, 1, 1.035, "0% 50%")
      said.block.style.transform += " translateY(-52%)"
    }
  })
  const asks = ["a two minute film", "audio for my run", "a poster", "a morning paper", "flashcards", "one honest table", "a four panel comic", "the language I'm learning", "a map", "a timeline", "a debate", "one sentence"]
  add_shot("paper:ask as", 4, (root, length) => {
    const bar = html("div", "bigcmd", `<b>/as</b>&nbsp;<span class="bigcmd_ask"></span><span class="caret"></span>`)
    const list = el("div", "bigcmd_list")
    const options = asks.map((ask) => {
      const option = el("div", "", ask)
      list.append(option)
      return option
    })
    root.append(list, bar)
    const ask = bar.querySelector(".bigcmd_ask")
    note_typing(0.1, "/as", 14)
    for (let turn = 0; turn < 11; turn++) note(0.9 + turn * 0.26, "tap", 0.6)
    return (time) => {
      const turn = clamp(Math.floor((time - 0.45) / 0.13), 0, asks.length)
      ask.textContent = time < 0.45 ? "" : asks[turn % asks.length]
      options.forEach((option, index) => (option.style.opacity = index === turn % asks.length ? 1 : 0.22))
      list.style.transform = `translateY(${(-(turn % asks.length) * 86).toFixed(1)}px)`
      push(root, time, length, 1, 1.03)
    }
  })
  form_film()
  form_audio()
  form_poster()
  form_paper()
  form_cards()
  form_table()
  form_comic()
  form_language()
  matrix()
  const closing = [
    ["paper", ["Any content."], 2, ""],
    ["ink", ["Any form."], 2, ""],
    ["rust", ["Anything you can", "<i>imagine.</i>"], 4, ""],
  ]
  for (const [tone, texts, beats] of closing) {
    add_shot(`${tone}:any ${texts[0]}`, beats, (root, length) => {
      const said = statement(root, texts, "mid", 0.02, 0.06)
      said.block.style.cssText = "font-size:236px;font-weight:480"
      note(0, beats === 4 ? "boom" : "slam")
      return (time) => {
        said.draw(time)
        push(said.block, time, length, 1, 1.035, "0% 50%")
        said.block.style.transform += " translateY(-52%)"
      }
    }, null)
  }
}
