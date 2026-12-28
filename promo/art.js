// Pictures drawn from a few flat shapes, in the manner of the print that heads the app: a sun, hills, a planet, a
// city. Every card's picture comes from here, so the film needs no photograph of anyone or anything.
const PALETTES = {
  dawn: ["#f3dfc1", "#e9b872", "#b5401b", "#7a4a34", "#2d2a26"],
  sea: ["#e3ece8", "#9fc2c0", "#3e6b63", "#254441", "#172a2a"],
  dusk: ["#efe2d0", "#d98c6a", "#7a4b6a", "#3a3459", "#1d1b33"],
  space: ["#171a30", "#2c3260", "#e9b872", "#f3dfc1", "#b5401b"],
  field: ["#f1ead6", "#c9c06a", "#7d8c5a", "#44552f", "#2a3320"],
  ash: ["#ecebe6", "#c9c7bf", "#8d8b84", "#55534e", "#2b2a27"],
  alarm: ["#2a0a0a", "#6e0f0f", "#ff2a2a", "#ffb000", "#fff3d6"],
}
const ART_W = 400
const ART_H = 250

function ridge(base, height, waves, phase, random) {
  const points = [`M0 ${ART_H}`, `L0 ${base}`]
  for (let x = 0; x <= ART_W; x += 20) {
    const y = base - height * (0.5 + 0.5 * Math.sin((x / ART_W) * Math.PI * waves + phase)) - random() * 6
    points.push(`L${x} ${y.toFixed(1)}`)
  }
  return `${points.join(" ")} L${ART_W} ${ART_H} Z`
}

function art_hills(colors, random) {
  const sun_x = 250 + random() * 90
  const parts = [`<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`, `<circle cx="${sun_x}" cy="${78 + random() * 30}" r="44" fill="${colors[2]}"/>`]
  ;[1, 3, 4].forEach((shade, index) => parts.push(`<path d="${ridge(150 + index * 34, 46 - index * 8, 1.6 + index * 0.7, random() * 6, random)}" fill="${colors[shade]}"/>`))
  return parts.join("")
}

function art_planet(colors, random) {
  const parts = [`<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`]
  for (let star = 0; star < 46; star++) parts.push(`<circle cx="${(random() * ART_W).toFixed(0)}" cy="${(random() * ART_H).toFixed(0)}" r="${(0.6 + random() * 1.5).toFixed(1)}" fill="${colors[3]}" opacity="${(0.35 + random() * 0.6).toFixed(2)}"/>`)
  const x = 150 + random() * 100
  parts.push(`<circle cx="${x}" cy="128" r="58" fill="${colors[2]}"/>`, `<ellipse cx="${x}" cy="128" rx="104" ry="24" fill="none" stroke="${colors[4]}" stroke-width="7" transform="rotate(-18 ${x} 128)"/>`)
  parts.push(`<path d="M${x - 58} 128 A58 58 0 0 1 ${x + 58} 128 Z" fill="${colors[2]}" transform="rotate(-18 ${x} 128)"/>`)
  return parts.join("")
}

function art_waves(colors, random) {
  const parts = [`<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`, `<circle cx="${90 + random() * 60}" cy="70" r="34" fill="${colors[1]}"/>`]
  for (let row = 0; row < 5; row++) parts.push(`<path d="${ridge(112 + row * 30, 16, 5 + row, random() * 6, random)}" fill="${colors[Math.min(4, 1 + row)]}" opacity="${row === 0 ? 0.7 : 1}"/>`)
  return parts.join("")
}

function art_city(colors, random) {
  const parts = [`<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`, `<circle cx="${300 + random() * 40}" cy="74" r="38" fill="${colors[1]}"/>`]
  for (let layer = 0; layer < 2; layer++) {
    for (let x = -10; x < ART_W; ) {
      const width = 26 + random() * 38
      const height = 50 + random() * (layer ? 80 : 120)
      parts.push(`<rect x="${x.toFixed(0)}" y="${(ART_H - height).toFixed(0)}" width="${width.toFixed(0)}" height="${height.toFixed(0)}" fill="${colors[layer ? 4 : 3]}"/>`)
      x += width + 4
    }
  }
  return parts.join("")
}

function art_cells(colors, random) {
  const parts = [`<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`]
  for (let cell = 0; cell < 9; cell++) {
    const [x, y, r] = [random() * ART_W, random() * ART_H, 24 + random() * 46]
    parts.push(`<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${r.toFixed(0)}" fill="${colors[1 + (cell % 3)]}" opacity=".9"/>`, `<circle cx="${(x + r * 0.2).toFixed(0)}" cy="${(y - r * 0.15).toFixed(0)}" r="${(r * 0.34).toFixed(0)}" fill="${colors[4]}"/>`)
  }
  return parts.join("")
}

function art_court(colors, random) {
  const parts = [`<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`, `<path d="M70 96 L200 30 L330 96 Z" fill="${colors[3]}"/>`, `<rect x="62" y="96" width="276" height="16" fill="${colors[4]}"/>`]
  for (let column = 0; column < 6; column++) parts.push(`<rect x="${84 + column * 43}" y="112" width="20" height="104" fill="${colors[column % 2 ? 2 : 3]}"/>`)
  parts.push(`<rect x="50" y="216" width="300" height="34" fill="${colors[4]}"/>`, `<circle cx="${40 + random() * 30}" cy="50" r="18" fill="${colors[1]}"/>`)
  return parts.join("")
}

function art_flame(colors, random) {
  const parts = [`<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`]
  for (let layer = 0; layer < 3; layer++) {
    const points = [`M0 ${ART_H}`]
    for (let x = 0; x <= ART_W; x += 25) points.push(`L${x} ${(ART_H - 40 - layer * 6 - random() * (150 - layer * 40)).toFixed(0)}`)
    parts.push(`<path d="${points.join(" ")} L${ART_W} ${ART_H} Z" fill="${colors[1 + layer]}"/>`)
  }
  return parts.join("")
}

function art_garden(colors, random) {
  const parts = [`<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`, `<rect y="190" width="${ART_W}" height="60" fill="${colors[3]}"/>`]
  for (let plant = 0; plant < 7; plant++) {
    const x = 30 + plant * 56 + random() * 16
    const top = 70 + random() * 70
    parts.push(`<rect x="${x.toFixed(0)}" y="${top.toFixed(0)}" width="5" height="${(196 - top).toFixed(0)}" fill="${colors[4]}"/>`, `<circle cx="${(x + 2).toFixed(0)}" cy="${top.toFixed(0)}" r="${(15 + random() * 12).toFixed(0)}" fill="${colors[plant % 2 ? 2 : 1]}"/>`)
  }
  return parts.join("")
}

function art_object(colors, random) {
  const tilt = -14 + random() * 10
  return [
    `<rect width="${ART_W}" height="${ART_H}" fill="${colors[0]}"/>`,
    `<ellipse cx="200" cy="206" rx="130" ry="13" fill="${colors[1]}" opacity=".7"/>`,
    `<g transform="rotate(${tilt.toFixed(1)} 200 140)"><path d="M80 170 Q90 110 160 104 L230 70 Q262 64 266 96 L300 150 Q326 160 322 180 L86 186 Q76 184 80 170 Z" fill="${colors[2]}"/><path d="M84 178 L322 172 L322 186 Q204 198 86 190 Z" fill="${colors[4]}"/><path d="M176 104 L236 76" stroke="${colors[0]}" stroke-width="6" stroke-linecap="round"/><path d="M196 112 L250 88" stroke="${colors[0]}" stroke-width="6" stroke-linecap="round"/></g>`,
  ].join("")
}

const ART = { hills: art_hills, planet: art_planet, waves: art_waves, city: art_city, cells: art_cells, court: art_court, flame: art_flame, garden: art_garden, object: art_object }

// One picture as SVG markup that fills its box.
function picture(kind, palette, seed) {
  return `<svg viewBox="0 0 ${ART_W} ${ART_H}" preserveAspectRatio="xMidYMid slice" width="100%" height="100%">${ART[kind](PALETTES[palette], prng(seed))}</svg>`
}

// The mark: a planet with its ring, as the app draws it.
function mark(size, color = "currentColor") {
  return `<svg class="mark" viewBox="-2 -2 44 44" width="${size}" height="${size}" fill="${color}"><circle class="mark_body" cx="20" cy="20" r="12"/><ellipse class="mark_ring" cx="20" cy="20" rx="20" ry="7" transform="rotate(-33 20 20)" fill="none" stroke="${color}" stroke-width="1.8" pathLength="100"/></svg>`
}

// Small drawings for buttons and labels, one path each.
const GLYPHS = {
  save: "M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z",
  heart: "M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z",
  reply: "M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z",
  less: "M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zM17 2h2.67A2.31 2.31 0 0 1 22 4v7a2.31 2.31 0 0 1-2.33 2H17",
  play: "M6 3l14 9-14 9V3z",
  check: "M4 12l5 5L20 6",
  pin: "M12 2l3 7h7l-5.5 4.5L18.5 21 12 16.5 5.5 21l2-7.5L2 9h7z",
  lock: "M6 11V8a6 6 0 0 1 12 0v3M5 11h14v10H5z",
  file: "M6 2h8l5 5v15H6zM14 2v5h5",
  chip: "M7 7h10v10H7zM4 9h3M4 15h3M17 9h3M17 15h3M9 4v3M15 4v3M9 17v3M15 17v3",
  code: "M8 6l-6 6 6 6M16 6l6 6-6 6",
}

function glyph(name, size = 20) {
  return `<svg class="glyph" viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${GLYPHS[name]}"/></svg>`
}
