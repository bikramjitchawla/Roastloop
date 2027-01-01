'use strict'
// Draws what /api/run says. It only ever reads. Text from the agents goes in as text, never as HTML.
const KEY = location.hash.slice(1)
const PHONE = !['127.0.0.1', 'localhost'].includes(location.hostname)       // opened through `roastloop board --phone`
const TERMINAL = PHONE ? 'a terminal on your computer' : 'a normal terminal'
const $ = (id) => document.getElementById(id)
const calm = matchMedia('(prefers-reduced-motion: reduce)')
const make = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag)
  for (const [k, v] of Object.entries(attrs)) k === 'class' ? (el.className = v) : k.startsWith('on') ? el.addEventListener(k.slice(2), v) : el.setAttribute(k, v)
  el.append(...kids.filter((x) => x !== '' && x != null && x !== false))
  return el
}
const get = async (path) => {
  const r = await fetch(path, { headers: { 'X-Board-Key': KEY } })
  const body = await r.json()
  if (!r.ok) throw new Error(body.error)
  return body
}

// ---- the scene ------------------------------------------------------------------------------------------------
const NS = 'http://www.w3.org/2000/svg'
const svg = (tag, attrs = {}, ...kids) => {
  const el = document.createElementNS(NS, tag)
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v)
  el.append(...kids)
  return el
}
const fill = (name) => `var(--${name})`
const rect = (x, y, w, h, c, more = {}) => svg('rect', { x, y, width: w, height: h, fill: fill(c), ...more })
const poly = (points, c, more = {}) => svg('polygon', { points, fill: fill(c), ...more })
const circle = (cx, cy, r, c, more = {}) => svg('circle', { cx, cy, r, fill: fill(c), ...more })
const line = (d, c, w, more = {}) => svg('path', { d, fill: 'none', stroke: fill(c), 'stroke-width': w, ...more })

const TRACK = 318, FLOOR = 268
const AT = { baseline: 105, design: 285, design_review: 455, build: 650, verify: 835, review: 1010, you: 1285 }
const NAMES = { baseline: 'Tests today', design: 'Plan', design_review: 'Plan check', build: 'Build', verify: 'Tests', review: 'Review', you: 'You' }
const ORDER = Object.keys(AT)
const WIDE = 1400, GATE = AT.you - 40
// Where the wagon stands. After your approval it rolls through the gate, and there the track ends.
const STOP = { ...AT, you: GATE - 125, gone: AT.you + 1 }
const back = (from, to) => {
  const a = AT[from], b = AT[to], r = 42, low = TRACK + (a - b > 250 ? 92 : 64)
  return `M${a} ${TRACK} h18 a${r} ${(low - TRACK) / 2} 0 0 1 0 ${low - TRACK} H${b - 18} a${r} ${(low - TRACK) / 2} 0 0 1 0 ${TRACK - low} h18`
}

/** A box seen from the front, a little from above and the right. */
const box = (x, w, h, d = 26, front = 'wall', side = 'wall-side', top = 'roof') => {
  const y = FLOOR - h, dx = d, dy = -d * 0.55
  return [poly(`${x + w},${y} ${x + w + dx},${y + dy} ${x + w + dx},${FLOOR + dy} ${x + w},${FLOOR}`, side),
    poly(`${x},${y} ${x + dx},${y + dy} ${x + w + dx},${y + dy} ${x + w},${y}`, top), rect(x, y, w, h, front)]
}
/** The tests run in a container, so that is what it is. */
const container = (c) => [...box(c - 56, 104, 66), ...Array.from({ length: 9 }, (_, i) => rect(c - 50 + i * 7, FLOOR - 60, 3, 54, 'wall-side')),
  rect(c + 17, FLOOR - 58, 26, 58, 'glass'), rect(c + 29, FLOOR - 58, 2, 58, 'wall-side'), circle(c - 44, FLOOR - 82, 5, 'go', { class: 'blink' })]
const BUILDINGS = {
  baseline: container,
  verify: container,
  design: (c) => [...box(c - 52, 92, 78), rect(c - 42, FLOOR - 66, 72, 46, 'codex-dark'),
    line(`M${c - 34} ${FLOOR - 32} h20 v-22 h30 v14 h12`, 'wall', 2.5), circle(c + 14, FLOOR - 34, 5, 'codex-dark', { stroke: 'var(--wall)', 'stroke-width': 2 })],
  design_review: (c) => [...box(c - 40, 70, 60), poly(`${c - 48},${FLOOR - 60} ${c + 36},${FLOOR - 60} ${c + 62},${FLOOR - 86} ${c - 18},${FLOOR - 86}`, 'codex'),
    rect(c - 28, FLOOR - 44, 46, 26, 'glass')],
  build: (c) => [...box(c - 72, 128, 62), ...[0, 1, 2].map((i) => poly(`${c - 72 + i * 43},${FLOOR - 62} ${c - 72 + i * 43},${FLOOR - 98} ${c - 29 + i * 43},${FLOOR - 62}`, 'claude')),
    rect(c + 34, FLOOR - 124, 14, 64, 'wall-side'), circle(c + 41, FLOOR - 130, 8, 'roof', { class: 'smoke' }),
    rect(c - 58, FLOOR - 46, 34, 24, 'glass'), rect(c - 8, FLOOR - 50, 46, 50, 'wall-side'), ...[0, 1, 2, 3].map((i) => rect(c - 8, FLOOR - 40 + i * 11, 46, 2, 'wall'))],
  review: (c) => [rect(c - 58, FLOOR - 104, 12, 104, 'wall-side'), rect(c + 46, FLOOR - 104, 12, 104, 'wall-side'), rect(c - 66, FLOOR - 118, 132, 24, 'codex'),
    ...[-40, -13, 13, 40].map((d) => circle(c + d, FLOOR - 106, 5, 'glass', { class: 'blink' })), poly(`${c - 40},${FLOOR - 94} ${c + 40},${FLOOR - 94} ${c + 62},${FLOOR} ${c - 62},${FLOOR}`, 'glass', { opacity: 0.28 })],
  you: (c) => [...box(c - 6, 54, 74), rect(c + 4, FLOOR - 60, 34, 28, 'glass'), rect(c - 12, FLOOR - 80, 66, 9, 'you')],
}

const claude = () => svg('g', { class: 'worker' }, svg('g', { class: 'body' },
  rect(-11, -10, 8, 12, 'claude-dark', { class: 'leg' }), rect(3, -10, 8, 12, 'claude-dark', { class: 'leg other' }), rect(-16, -42, 32, 34, 'claude', { rx: 8 }),
  rect(-13, -64, 26, 21, 'wall', { rx: 6 }), rect(-8, -57, 16, 7, 'ink', { rx: 3 }), svg('path', { d: 'M-17 -62 a17 14 0 0 1 34 0 z', fill: fill('claude') }), rect(-20, -63, 40, 4, 'claude-dark', { rx: 2 }),
  svg('g', { transform: 'translate(14 -34)' }, svg('g', { class: 'arm' }, rect(-2, -3, 20, 7, 'claude-dark', { rx: 3 }), rect(15, -17, 4, 24, 'rail'), rect(9, -23, 16, 9, 'rail', { rx: 2 })))))
const codex = () => svg('g', { class: 'worker' }, svg('g', { class: 'body' },
  svg('path', { d: 'M-14 2 L-10 -40 a10 10 0 0 1 20 0 L14 2 z', fill: fill('codex') }), rect(-14, -2, 28, 5, 'codex-dark', { rx: 2 }),
  circle(0, -58, 14, 'wall'), circle(0, -58, 8, 'ink'), circle(2, -60, 2.5, 'wall'), line('M0 -72 v-9', 'codex-dark', 3), circle(0, -83, 3.5, 'codex'),
  svg('g', { class: 'lens' }, line('M10 -32 L24 -38', 'codex-dark', 6, { 'stroke-linecap': 'round' }), svg('circle', { cx: 32, cy: -43, r: 9, fill: fill('glass'), stroke: fill('rail'), 'stroke-width': 3.5 }))))

/** Play a one-time movement again: the class carries a CSS animation that ends by itself. */
const once = (el, name) => { el.classList.remove(name); el.getBoundingClientRect(); el.classList.add(name) }

const wheel = (x) => svg('g', { transform: `translate(${x} -1)` }, svg('g', { class: 'wheel' }, circle(0, 0, 8, 'ink'), circle(0, 0, 5.5, 'sleeper'), rect(-5.5, -1, 11, 2, 'ink'), rect(-1, -5.5, 2, 11, 'ink')))
const scene = $('scene'), parts = { lamps: {}, stations: {} }
// The same night shift in every run. No random changes when the board refreshes.
function nightYard() {
  const gradient = (id, top, bottom) => svg('linearGradient', { id, x2: '0%', y2: '100%' },
    svg('stop', { offset: 0, 'stop-color': top }), svg('stop', { offset: 1, 'stop-color': bottom }))
  scene.append(svg('defs', {}, gradient('sky', '#111b36', '#536181'), gradient('gravel', '#233045', '#101828')),
    svg('rect', { width: WIDE, height: FLOOR, fill: 'url(#sky)' }))
  for (let i = 1; i < 91; i++) {
    scene.append(circle(i * 317 % WIDE, 72 + i * 43 % 107, i % 7 ? 1 : 1.7, 'ink', { opacity: .3 + i % 6 / 10 }))
  }
  scene.append(circle(1176, 137, 41, 'glass', { opacity: .06 }), circle(1176, 137, 29, 'glass', { opacity: .11 }),
    circle(1176, 137, 22, 'moon'), circle(1169, 129, 4, 'glass', { opacity: .5 }))
  for (const layer of [0, 1]) {
    const profile = Array.from({ length: 24 }, (_, i) => [i * 63, 163 + layer * 33 + (i * 79 + layer * 19) % 46])
    scene.append(poly('0,270 ' + profile.join(' ') + ' 1420,270', layer ? 'ridge' : 'hills'))
  }
  for (let i = 0; i < 64; i++) {
    const x = 23 * i, h = 16 + i * 23 % 55
    scene.append(rect(x, FLOOR - h, 22, h, 'skyline'))
    for (let j = 0; j < h / 12; j++) {
      if ((i + j) % 3) scene.append(rect(x + 4 + j % 2 * 8, FLOOR - h + 5 + j * 10, 5, 3, 'glass', { opacity: .45 }))
    }
  }
  scene.append(svg('rect', { y: FLOOR, width: WIDE, height: 200, fill: 'url(#gravel)' }))
  for (let i = 0; i < 5; i++) {
    const x = 26 + 337 * i
    scene.append(line(`M${x} 270 V158 m-10 5 h20`, 'skyline', 4))
    if (i < 4) scene.append(line(`M${x} 160 q168 70 337 0`, 'skyline', 2))
  }
  for (const x of [166, 350, 532, 755, 899, 1112, 1220, 1384]) {
    scene.append(rect(x - 2, 209, 4, 81, 'sleeper'), rect(x - 9, 205, 18, 6, 'glass', {rx: 3}),
      poly(`${x-7},211 ${x+7},211 ${x+35},289 ${x-35},289`, 'glass', {opacity: .09}))
  }
  for (const x of [34, 1120, 1208, 1340]) {
    for (let j = 0; j < 3; j++) scene.append(poly(`${x-17},${209+j*17} ${x},${170+j*17} ${x+17},${209+j*17}`, 'pine'))
  }
  for (let i = 0; i < 170; i++) scene.append(rect(i * 113 % WIDE, 337 + i * 71 % 120, 3 + i % 6, 2, 'sleeper', { opacity:.42 }))
}

function platform(id) {
  const x = AT[id]
  const trim = id === 'build' || id === 'design' ? 'claude' : id === 'you' ? 'you' : 'codex'
  const items = [rect(x - 74, 268, 148, 12, 'skyline', {rx: 2}), rect(x - 74, 268, 148, 3, 'rail')]
  for (let i = 0; i < 12; i++) items.push(rect(x - 68 + i * 12, 273, 7, 2, 'glass'))
  if (id === 'review') {
    items.push(rect(x - 46, 189, 92, 3, 'scan', { class: 'scanner' }))
  } else if (['you', 'design_review', 'build'].includes(id)) {
    const left = x + (id === 'you' ? 4 : id === 'build' ? -58 : -28)
    const top = FLOOR - (id === 'you' ? 60 : id === 'build' ? 46 : 44)
    items.push(rect(left + 16, top, 2, 25, 'wall'), rect(left, top + 11, 34, 2, 'wall'))
  } else if (id !== 'design') {
    for (let i = 0; i < 3; i++) items.push(rect(x - 48 + i * 19, 215, 14, 13, 'glass', {rx: 1}))
    items.push(rect(x - 59, 198, 110, 5, trim))
  }
  if (id === 'build') items.push(rect(x + 31, 141, 20, 6, 'claude-dark'), rect(x + 34, 157, 14, 6, 'claude'))
  return items
}

// Side-on tank locomotive. Commit labels ride on the tender behind the cab.
function engine() {
  return svg('g', { class:'engine' },
    rect(32, -12, 22, 5, 'rail'), rect(43, -23, 60, 17, 'claude-dark', {rx:3}),
    rect(46, -54, 27, 33, 'engine'), rect(42, -58, 34, 6, 'roof', {rx:2}),
    rect(50, -48, 17, 16, 'skyline', {rx:2}), rect(52, -46, 13, 12, 'glass'), rect(58, -46, 2, 12, 'skyline'),
    rect(73, -39, 25, 21, 'engine', {rx:5}), rect(79, -39, 3, 20, 'glass'),
    rect(87, -49, 8, 12, 'skyline'), rect(84, -52, 14, 5, 'roof', {rx:1}),
    rect(43, -22, 62, 4, 'glass'), rect(97, -38, 5, 19, 'rail', {rx:2}),
    circle(102, -31, 4, 'moon'), poly('103,-34 140,-44 140,-18 103,-28', 'glass', {opacity:.17}),
    wheel(55), wheel(84), rect(52, -3, 36, 3, 'rail', {rx:1, class:'rod'}),
    ...[0,1,2].map(i => circle(91, -57, 4, 'ink', {class:'steam steam' + i})))
}

function drawScene() {
  nightYard()
  for (const id of ORDER) {
    const label = svg('text', { x: AT[id], y: 120, 'text-anchor': 'middle' }, NAMES[id])
    if (id === 'build') label.setAttribute('x', AT[id] - 14)
    parts.stations[id] = svg('g', { class: 'station' }, svg('g', { class: 'house' }, ...BUILDINGS[id](AT[id]), ...platform(id)), label)
    scene.append(parts.stations[id])
  }
  const main = `M20 ${TRACK} H${WIDE - 14}`
  const lines = [...sidings.map(([a,b]) => back(a,b)), main]
  for (const [c, w, more] of [['ballast', 26, {}], ['sleeper', 20, { 'stroke-dasharray': '4 9' }], ['rail', 11, {}], ['ballast', 6, {}], ['sleeper', 6, { 'stroke-dasharray': '4 9' }]]) {
    for (const d of lines) scene.append(line(d, c, w, more))
  }
  scene.append(rect(WIDE - 18, TRACK - 16, 9, 32, 'rail', { rx: 2 }))
  for (const id of ['baseline', 'design_review', 'verify', 'review']) {
    const x = AT[id] + { baseline: 88, design_review: 74, verify: 58, review: 88 }[id]
    const stop = circle(x, TRACK - 62, 5.5, 'lamp-off', { class: 'lamp' }), go = circle(x, TRACK - 47, 5.5, 'lamp-off', { class: 'lamp' })
    const ring = svg('circle', { class: 'ring', cx: x, cy: TRACK - 47, r: 7, fill: 'none', stroke: fill('go'), 'stroke-width': 3 })
    parts.lamps[id] = { stop, go, ring }
    scene.append(rect(x - 2, TRACK - 42, 4, 30, 'rail'), rect(x - 9, TRACK - 71, 18, 33, 'ink', { rx: 5 }), stop, go, ring)
  }
  parts.claude = claude(); parts.codex = codex()
  parts.crates = svg('g'); parts.flags = svg('g'); parts.tag = svg('text', { class: 'tag', x: 0, y: -8.5, 'text-anchor': 'middle' })
  parts.load = svg('g', { class: 'load' }, parts.crates, parts.flags)
  parts.wagon = svg('g', { id: 'train' }, engine(), parts.load, rect(-39, -21, 78, 16, 'ink', { rx: 3 }), wheel(-22), wheel(22), parts.tag)
  parts.rod = parts.wagon.querySelector('.rod')
  parts.wheels = [...parts.wagon.querySelectorAll('.wheel')]
  parts.boom = svg('g', { id: 'boom' }, rect(-12, -7, 14, 14, 'rail', { rx: 2 }), rect(0, -4, 76, 8, 'wall'), ...[0, 1, 2].map((i) => rect(6 + i * 25, -4, 13, 8, 'stop')))
  scene.append(parts.claude, parts.codex, parts.wagon, rect(GATE - 4, TRACK - 46, 8, 60, 'rail'), svg('g', { transform: `translate(${GATE} ${TRACK - 40}) scale(-1 1)` }, parts.boom))
}

let place = null, moving = 0, before = null, destination = null, rotation = 0
const sidings = [['design_review', 'design'], ['verify', 'build'], ['review', 'build']]

const viewport = $('scene-box')
let trainX = 0, railWidth = 0, windowWidth = 0
function followTrain() {
  if (railWidth > windowWidth) viewport.scrollLeft = (trainX + 30) * railWidth / WIDE - windowWidth / 2
}
new ResizeObserver(() => {
  railWidth = viewport.scrollWidth
  windowWidth = viewport.clientWidth
  followTrain()
}).observe(viewport)

function positionTrain(x, y, angle) {
  trainX = x
  followTrain()
  parts.wagon.setAttribute('transform', `translate(${x} ${y})`)
  for (const wheel of parts.wheels) wheel.setAttribute('transform', `rotate(${angle})`)
  const radians = angle * Math.PI / 180
  parts.rod.setAttribute('transform', `translate(${3 * Math.sin(radians)} ${3 * Math.cos(radians)})`)
}

// Finish the current rail segment before taking a new route. A burst of
// events replaces only the pending destination, never the visible position.
function moveWagon(to) {
  destination = to
  if (!place || calm.matches || document.hidden || !$('railway').open) {
    cancelAnimationFrame(moving)
    moving = 0
    place = to
    parts.wagon.classList.remove('moving')
    positionTrain(STOP[to], TRACK, rotation)
    return
  }
  if (moving || place === to) return
  const from = place
  const siding = sidings.some(([a, b]) => from === a && to === b)
  const path = svg('path', { d: siding ? back(from, to) : `M${STOP[from]} ${TRACK} H${STOP[to]}` })
  const length = path.getTotalLength()
  const duration = Math.min(2200, 450 + Math.sqrt(length) * 53)
  const start = performance.now() + (to === 'gone' ? 750 : 0)
  const initial = rotation
  const tick = now => {
    if (!place) { moving = 0; return }
    const t = Math.max(0, Math.min(1, (now - start) / duration))
    const point = path.getPointAtLength(length * (.5 - .5 * Math.cos(Math.PI * t)))
    rotation = initial + (point.x - STOP[from]) * 180 / (Math.PI * 8)
    positionTrain(point.x, point.y, rotation)
    if (t < 1) moving = requestAnimationFrame(tick)
    else {
      place = to
      moving = 0
      parts.wagon.classList.remove('moving')
      if (destination !== place) moveWagon(destination)
      else once(parts.load, 'settle')
    }
  }
  parts.wagon.classList.add('moving')
  moving = requestAnimationFrame(tick)
}

/** A worker walks to its place: the legs move for as long as the way takes, and it faces where it goes. */
function sendWorker(who, x) {
  const el = parts[who], was = el.x
  const duration = was === undefined || calm.matches ? 0 : Math.min(1450, 320 + Math.abs(x - was) * 2)
  if (was !== x) el.style.transitionDuration = duration + 'ms'
  el.style.transform = `translate(${x}px, ${TRACK - 24}px)`
  el.x = x
  if (was === undefined || was === x) return
  el.classList.toggle('left', x < was)
  el.classList.add('walking')
  clearTimeout(el.timer)
  el.timer = setTimeout(() => el.classList.remove('walking', 'left'), duration)
}

function showScene(f, working) {
  const fresh = !before || !place, bad = f.mood === 'bad', through = f.mood === 'done'
  moveWagon(through ? 'gone' : f.station)      // the gate opens first
  parts.boom.style.transform = through ? 'rotate(-78deg)' : 'none'
  for (const id of ORDER) {
    parts.stations[id].classList.toggle('dim', id !== f.station)
    parts.stations[id].classList.toggle('running', working && id === f.station)
  }
  for (const [id, lamp] of Object.entries(parts.lamps)) {
    lamp.go.setAttribute('fill', fill(f.passed[id] ? 'go' : 'lamp-off'))
    lamp.stop.setAttribute('fill', fill(!f.passed[id] && bad && id === f.station ? 'stop' : 'lamp-off'))
    if (!fresh && f.passed[id] && !before.passed[id]) once(lamp.ring, 'flash')
  }
  const desk = { claude: f.who === 'claude' ? f.station : 'build', codex: f.who === 'codex' ? f.station : 'review' }
  for (const [who, side] of [['claude', -92], ['codex', -82]]) {
    sendWorker(who, AT[desk[who]] + side)
    parts[who].classList.toggle('busy', working && f.who === who)
  }
  if (fresh || f.commit !== before.commit || f.station !== before.station) {
    parts.crates.replaceChildren(...(f.commit ? [rect(-28, -51, 30, 30, 'claude', { rx: 3 }), line('M-28 -36 h30 M-13 -51 v30', 'claude-dark', 2.5), rect(6, -41, 20, 20, 'claude-dark', { rx: 2 })]
      : f.station === 'baseline' ? [] : [rect(-22, -29, 44, 8, 'codex-dark', { rx: 4 }), rect(-16, -37, 38, 8, 'wall', { rx: 4 })]))
    if (!fresh && f.commit && f.commit !== before.commit) once(parts.crates, 'drop')
  }
  if (fresh || f.open !== before.open || f.commit !== before.commit) {
    parts.flags.replaceChildren(...Array.from({ length: Math.min(f.open, 5) }, (_, i) => svg('g', { transform: `translate(${-24 + i * 12} -${f.commit ? 51 : 37})` },
      svg('g', { class: !fresh && i >= before.open ? 'raise' : '' }, rect(-1, -26, 2.5, 26, 'rail'), poly('1,-26 15,-20 1,-14', 'stop')))))
  }
  parts.tag.textContent = f.commit
  before = f
}

// ---- the page round it ----------------------------------------------------------------------------------------
let lists = [], evals = [], result = null, runs = [], run = null, chosen = '', moment = -1, tab = 'findings', change = null, playing = 0
const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const ago = (s) => (s < 60 ? 'less than a minute' : s < 7200 ? `${Math.floor(s / 60)} minute${s < 120 ? '' : 's'}` : `${Math.floor(s / 3600)} hours`)
const WORDS = { running: ['Working', ''], paused: ['Paused', 'you'], ready: ['Ready for you', 'you'], needs_you: ['Needs you', 'you'], approved: ['Approved', 'done'], rejected: ['Turned down', ''], stopped: ['Stopped', ''], failed: ['Failed', 'bad'] }

/** Draw a list again without taking the keyboard focus or the reading position away from the person using it. */
function redraw(box, ...content) {
  const at = document.activeElement, i = box.contains(at) ? [...box.querySelectorAll('button')].indexOf(at) : -1, key = i >= 0 && at.dataset.key
  box.replaceChildren(...content.filter((x) => x))
  if (i < 0) return
  const now = [...box.querySelectorAll('button')], same = key ? now.find((b) => b.dataset.key === key) : now[i]
  if (same) same.focus({ preventScroll: true })
}

function showRuns() {
  redraw($('run-list'), ...runs.map((r) => {
    const [word, mood] = WORDS[r.status] || [r.status, ''], at = 6 + ORDER.indexOf(r.station) * 38
    const mini = svg('svg', { class: 'mini', viewBox: '0 0 240 12', 'aria-hidden': 'true' }, line('M6 6 H234', 'line', 2), ...ORDER.map((_, i) => circle(6 + i * 38, 6, 2.5, 'lamp-off')),
      circle(at, 6, 6, mood === 'you' ? 'you' : mood === 'bad' ? 'stop' : mood === 'done' ? 'go' : 'rail'))
    return make('button', { class: 'run', type: 'button', 'data-key': r.id, 'aria-current': String(r.id === chosen), onclick: () => choose(r.id) },
      make('b', {}, r.title), make('span', { class: mood }, word), make('span', {}, ` in ${r.project}`), mini)
  }))
}

// ---- the to-do lists --------------------------------------------------------------------------------------------
const LISTS = 'lists'
const GROUPS = [['doing', 'Being worked on'], ['todo', 'To do, in this order'], ['idea', 'Ideas: pick what you want done'], ['done', 'Done lately']]
let listsKey = ''
function showLists() {
  const n = lists.reduce((sum, l) => sum + l.items.filter((i) => i.state === 'idea').length, 0), open = lists.reduce((sum, l) => sum + l.items.filter((i) => ['todo', 'doing'].includes(i.state)).length, 0)
  const key = JSON.stringify([lists, chosen === LISTS])
  if (key === listsKey) return
  listsKey = key
  const pending = lists.flatMap(l => l.items.filter(i => i.state === 'todo').map(i => ({ ...i, project: l.project })))
  redraw($('pending'), pending.length && make('h2', {}, 'Queued tasks'),
    ...pending.slice(0, 4).map(i => make('button', { type: 'button', class: 'pending-task',
      'data-key': i.project + ':' + i.id, onclick: () => choose(LISTS) },
      make('span', {}, i.project + ' · #' + i.id), make('b', {}, i.title))))
  redraw($('list-link'), ...(lists.length ? [make('button', { class: 'run', type: 'button', 'data-key': LISTS, 'aria-current': String(chosen === LISTS), onclick: () => choose(LISTS) },
    make('b', {}, 'To-do list'), n > 0 && make('span', { class: 'you' }, `${n} idea${n === 1 ? '' : 's'} to pick from`), make('span', {}, `${n ? ', ' : ''}${open} to do`))] : []))
  if (chosen !== LISTS) return
  redraw($('lists'), make('h1', {}, n ? 'Pick what gets done next' : open ? 'Your to-do list' : 'Nothing left to do'),
    make('p', { class: 'quiet' }, n ? `Copy the command into ${TERMINAL}, or tell Claude which number you want.` : ''),
    ...lists.flatMap((l) => [make('h2', {}, l.project), ...GROUPS.flatMap(([state, title]) => {
      const items = l.items.filter((i) => i.state === state)
      return items.length ? [make('h3', {}, title), ...items.map((i) => showTask(l.project, i))] : []
    })]))
}
function showTask(project, i) {
  const facts = [i.kind, i.size && `about ${i.size} lines`, i.risk && `${i.risk} risk`, i.state === 'done' && i.note].filter(Boolean).join(', ')
  return make('article', { class: 'task' }, make('span', { class: 'number' }, String(i.id)), make('div', {}, make('h4', {}, i.title),
    (facts || i.protected) && make('p', { class: 'facts' }, facts, i.protected && facts && ', ', i.protected && make('b', {}, 'protected file')),
    i.state !== 'done' && i.why && make('p', {}, `${i.why} `, make('code', {}, `${i.file}:${i.line}`)),
    i.state !== 'done' && make('p', { class: 'facts' }, 'Done when'), i.state !== 'done' && make('ul', { 'aria-label': 'Done when' }, ...i.done.map((d) => make('li', {}, d))),
    i.state === 'idea' && copy(`roastloop pick ${project} ${i.id}`, 'Copy: do this'), i.state === 'idea' && copy(`roastloop skip ${project} ${i.id}`, 'Copy: not this'),
    i.run && runs.some((r) => r.id === i.run) && make('button', { class: 'open', type: 'button', 'data-key': i.run, onclick: () => choose(i.run) }, 'Watch the run')))
}

// ---- the reviewer's eval --------------------------------------------------------------------------------------
const EVALS = 'evals'
let picked = '', evalsKey = ''
const percent = (s) => (s.of ? `${Math.round((s.n / s.of) * 100)}%` : 'none yet')
/** A dot for what was measured, on a bar for where the true value probably is. */
const range = (s, colour) => svg('svg', { class: 'range', viewBox: '0 0 200 22', preserveAspectRatio: 'none', 'aria-hidden': 'true' }, line('M0 11 H200', 'line', 2, { 'vector-effect': 'non-scaling-stroke' }),
  ...(s.of ? [line(`M${s.low * 200} 11 H${s.high * 200}`, colour, 8, { opacity: 0.35, 'vector-effect': 'non-scaling-stroke' }), line(`M${(s.n / s.of) * 200} 2 V20`, colour, 4, { 'vector-effect': 'non-scaling-stroke' })] : []))
const day = (iso) => new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const likely = (s) => (s.of ? `probably ${Math.round(s.low * 100)}% to ${Math.round(s.high * 100)}%` : '')
const EVAL_GROUPS = [['missed', 'Missed: broken changes that Codex approved', 'wrong'], ['alarm', 'False alarms: good changes that Codex blocked', 'wrong'],
  ['elsewhere', 'Blocked, but not at the planted bug', ''], ['no_answer', 'No usable answer', ''], ['right', 'Judged right', 'fine']]
function showEvals() {
  const key = JSON.stringify([evals, result, chosen === EVALS])
  if (key === evalsKey) return
  evalsKey = key
  const last = evals[0], going = evals.find((e) => e.running)
  redraw($('eval-link'), make('button', { class: 'run', type: 'button', 'data-key': EVALS, 'aria-current': String(chosen === EVALS), onclick: () => choose(EVALS) },
    make('b', {}, 'Evals'), make('span', { class: going ? 'you' : '' }, going ? `${going.done} of ${going.planned} reviews done` : last ? `Caught ${last.caught.n} of ${last.caught.of} bugs` : 'Not measured yet')))
  if (chosen !== EVALS) return
  const open = $('evals').querySelector('details')?.open, e = result
  if (!e) return redraw($('evals'), make('h1', {}, 'How good is the reviewer?'), make('p', { class: 'quiet' }, evals.length ? 'Reading the result' : 'Nobody has measured it yet. This gives Codex 24 changes whose right answer is known, on your Codex plan:'),
    !evals.length && make('p', {}, make('code', {}, 'roastloop eval '), copy('roastloop eval', 'Copy')))
  const measure = (name, s, colour, note) => make('div', {}, make('span', {}, name), make('b', {}, s.of ? `${s.n} of ${s.of}` : 'none yet'), range(s, colour), make('small', { class: 'quiet' }, [note, likely(s)].filter(Boolean).join(', ')))
  const others = evals.filter((x) => x.cases !== e.cases).length
  redraw($('evals'), make('h1', {}, e.running ? 'Codex is being measured' : e.caught.of ? `Codex caught ${e.caught.n} of ${e.caught.of} planted bugs` : 'No review was finished'),
    make('p', { class: 'quiet' }, `${e.model}, ${e.effort} effort, ${day(e.at)}, ${e.tokens.toLocaleString()} tokens`),
    e.running && make('div', { class: 'progress', role: 'status' }, make('meter', { min: 0, max: e.planned, value: e.done, 'aria-label': 'Reviews done' }), make('span', {}, `${e.done} of ${e.planned} reviews`)),
    !e.running && e.done < e.planned && make('p', { class: 'quiet' }, `It ended after ${e.done} of ${e.planned} reviews.`),
    make('div', { class: 'measures' }, measure('Broken changes caught', e.caught, 'go', 'more is better'), measure('Caught for the right reason', e.right_place, 'go', ''), measure('Good changes blocked', e.false_alarms, 'stop', 'fewer is better')),
    evals.length > 1 && make('h2', {}, 'Side by side'),
    evals.length > 1 && make('div', { class: 'compare' }, ...evals.map((x) => make('button', { class: 'result', type: 'button', 'data-key': x.id, 'aria-current': String(x.id === e.id), onclick: () => { picked = x.id; result = null; update() } },
      make('span', {}, make('b', {}, `${x.model}, ${x.effort}`), make('small', {}, day(x.at) + (x.running ? ', running' : '') + (x.cases !== e.cases ? ', other cases' : x.instructions !== e.instructions ? ', other instructions' : ''))),
      ...[['Caught', x.caught, 'go'], ['Wrongly blocked', x.false_alarms, 'stop']].map(([name, s, colour]) => make('span', {}, `${name} ${s.n} of ${s.of}`, range(s, colour))),
      make('small', {}, `${x.done} reviews`)))),
    evals.some((x) => x.cases === e.cases && x.instructions !== e.instructions) && make('p', { class: 'quiet' }, 'Results marked "other instructions" had the same changes, but the reviewer was told something else. The difference shows what that did.'),
    others > 0 && make('p', { class: 'quiet' }, 'Results marked "other cases" had different changes, so their numbers cannot be compared with this one.'),
    e.caught.of + e.false_alarms.of < 40 && make('p', { class: 'quiet' }, 'With this few reviews, a difference of one or two says nothing. The pale bar shows where the true value probably is.'),
    ...EVAL_GROUPS.map(([id, title, mood]) => {
      const rows = e.reviews.filter((r) => r.group === id)
      if (!rows.length) return false
      const list = rows.map(showVerdict)
      if (id !== 'right') return make('section', {}, make('h2', { class: mood }, `${title} (${rows.length})`), ...list)
      const more = make('details', {}, make('summary', {}, `${title} (${rows.length})`), ...list)
      more.open = !!open
      return more
    }).filter(Boolean))
}
function showVerdict(r) {
  const blocking = r.findings.filter((f) => f.severity === 'blocking'), minor = r.findings.length - blocking.length
  return make('article', { class: 'verdict' }, make('h4', {}, `${r.case.replaceAll('-', ' ')} (${r.kind}, ${r.version === 'bad' ? 'with the bug' : 'done right'})`),
    r.planted && make('p', { class: 'planted' }, 'Planted: ', make('code', {}, r.planted)), r.error && make('p', {}, r.error),
    ...blocking.map((f) => make('div', { class: 'said Codex' }, make('b', {}, `Codex: ${f.title}`), `${f.detail} `, f.file && make('code', {}, `${f.file}:${f.line}`))),
    !r.error && !blocking.length && make('p', { class: 'quiet' }, minor ? `Codex approved it, with ${minor} minor remark${minor === 1 ? '' : 's'}: ${r.findings.map((f) => f.title).join('; ')}` : 'Codex approved it and said nothing.'))
}

const stageNames = ['Baseline', 'Plan', 'Plan review', 'Build', 'Tests', 'Review', 'Decision']
const stages = ORDER.map((id, i) => {
  const button = make('button', { type: 'button', onclick: () => {
    if (!run) return
    stopPlaying()
    moment = run.frames.map(frame => frame.station).lastIndexOf(id)
    show()
  } }, make('span'), stageNames[i])
  $('stages').append(button)
  return button
})

function showWorkflow(f, live, working) {
  $('project-name').textContent = run.project
  $('run-mode').textContent = live ? (WORDS[run.status]?.[0] || run.status) : 'Replay · ' + clock(f.at)
  $('revision').textContent = f.commit ? 'Commit ' + f.commit : 'No commit yet'
  const history = live ? run.frames : run.frames.slice(0, moment + 1)
  stages.forEach((button, i) => {
    const id = ORDER[i], current = f.station === id
    const visited = history.some(frame => frame.station === id)
    const passed = f.passed[id] === true
    const state = current ? 'current' : passed ? 'passed' : visited ? 'visited' : 'pending'
    button.className = state
    button.disabled = !run.frames.some(frame => frame.station === id)
    button.firstChild.textContent = passed ? '✓' : String(i + 1)
    button.title = button.disabled ? 'No recorded event' : 'Show latest ' + stageNames[i] + ' event'
    button.setAttribute('aria-label', stageNames[i] + ', ' + state + '. ' + button.title)
  })
  const cards = ['claude', 'codex'].map((who, i) => {
    const active = f.who === who && working
    const last = history.filter(frame => frame.who === who).pop()
    const text = f.who === who && (active || !live) ? f.text : last?.text || 'Waiting for first turn'
    return make('div', { class: who + (active ? ' active' : '') },
      make('b', {}, i ? 'Codex' : 'Claude'), make('small', {}, active ? 'Working' : last ? 'Last event' : 'Idle'),
      make('p', {}, text))
  })
  $('agents').replaceChildren(...cards, make('div', { class: 'checks-summary' },
    make('b', {}, 'Review'), make('small', {}, live ? 'Current' : 'At this event'),
    make('p', {}, f.open + ' open ' + (f.open === 1 ? 'finding' : 'findings'))))
}

function show() {
  const live = moment < 0, f = live ? run.live : run.frames[moment], working = live && run.status === 'running' && f.mood === 'work'
  document.body.classList.toggle('past', !live)
  $('title').textContent = run.title
  showWorkflow(f, live, working)
  document.dispatchEvent(new Event('run-rendered'))
  if ($('headline').textContent !== f.text) $('headline').textContent = f.text
  $('headline').setAttribute('aria-live', live ? 'polite' : 'off')
  showDetail()
  document.title = `${live && ['ready', 'needs_you'].includes(run.status) ? 'Needs you: ' : ''}${run.title}`
  if ($('railway').open) showScene(f, working || playing)
  $('play').disabled = $('scrub').disabled = !run.frames.length
  $('scrub').max = Math.max(0, run.frames.length)
  $('scrub').value = live ? run.frames.length : moment
  $('scrub').setAttribute('aria-valuetext', f.text)
  $('play').textContent = playing ? 'Pause' : 'Replay'
  document.querySelectorAll('.moment').forEach((el, i) => el.setAttribute('aria-current', String(i === moment)))
}
function showDetail() {
  const live = moment < 0, f = live ? run.live : run.frames[moment]
  $('detail').textContent = !live ? [clock(f.at), f.detail].filter(Boolean).join(': ') : run.status === 'running' ? `For ${ago(Math.max(0, Date.now() / 1000 - run.since))}` : f.detail
}

function showStory() {
  redraw($('story').querySelector('ol'), ...run.frames.map((f, i) => make('li', {},
    make('button', { class: 'moment', type: 'button', 'data-key': `moment ${i}`, onclick: () => { stopPlaying(); moment = i; show() } },
      make('time', { datetime: f.at }, clock(f.at)), make('span', {}, make('b', { class: f.mood }, f.text), f.detail && make('small', {}, f.detail))))))
  if (told >= 0 && run.frames.length > told) for (const el of [...$('story').querySelectorAll('.moment')].slice(told)) once(el, 'arrived')
  const log = $('story').querySelector('ol')
  if (moment < 0 && !log.contains(document.activeElement) && (told < 0 || log.dataset.follow !== 'off')) {
    log.scrollTop = log.scrollHeight
  }
  log.onscroll = () => {
    log.dataset.follow = log.scrollHeight - log.clientHeight - log.scrollTop < 5 ? 'on' : 'off'
  }
  told = run.frames.length
  const list = $('next').querySelector('ul')
  $('next').hidden = !run.next.length || run.status === 'ready' || run.choices.length > 0
  redraw(list, ...run.next.map((text) => {
    const [before, command, after] = text.split('`')
    return make('li', {}, before, command && make('code', {}, command), after, command && copy(command, 'Copy'))
  }))
}

function copy(command, label, main, then) {
  return make('button', { class: main ? 'copy main' : 'copy', type: 'button', 'aria-label': `${label}: ${command}`, onclick: async (e) => {
    const b = e.currentTarget
    try { await navigator.clipboard.writeText(command); b.textContent = 'Copied' } catch { b.textContent = 'Select the text to copy it' }
    if (then) then()
    setTimeout(() => { b.textContent = label }, 2200)
  } }, label)
}

// ---- your gate ------------------------------------------------------------------------------------------------
let sheetKey = '', readIt = ''
const tick = () => svg('svg', { class: 'tick', viewBox: '0 0 26 26', 'aria-hidden': 'true' }, circle(13, 13, 12, 'go'), svg('path', { d: 'M7 13.5 l4.2 4.2 L19.5 9', fill: 'none', stroke: fill('panel'), 'stroke-width': 3, pathLength: 1 }))
const cross = () => svg('svg', { class: 'tick', viewBox: '0 0 26 26', 'aria-hidden': 'true' }, circle(13, 13, 12, 'stop'), svg('path', { d: 'M8 8 l10 10 M18 8 l-10 10', fill: 'none', stroke: fill('panel'), 'stroke-width': 3, pathLength: 1 }))
const OUTCOME = { approved: 'Approved', rejected: 'Turned down' }

/** Drawn again only when something in it changed, so that its movements play once and mean something. */
function showSheet() {
  const g = run.gate, key = g ? JSON.stringify([run.id, g]) : ''
  $('sheet').hidden = !g
  if (key === sheetKey) return
  const same = sheetKey && g && JSON.parse(sheetKey)[0] === run.id
  sheetKey = key
  if (!g) return
  const decided = OUTCOME[g.outcome], ok = !g.problems.length
  const read = make('button', { class: 'main', type: 'button', onclick: () => { readIt = run.head; tab = 'diff'; showPanel(); steps(); $('facts').scrollIntoView({ behavior: calm.matches ? 'auto' : 'smooth', block: 'start' }); $('panel').focus({ preventScroll: true }) } }, 'Read the change')
  const hint = make('p', { class: 'quiet', role: 'status' })
  const steps = () => {
    const seenIt = readIt === run.head
    read.classList.toggle('main', !seenIt)
    approve.classList.toggle('main', seenIt)
    hint.textContent = seenIt ? '' : 'You have not opened this change here yet.'
  }
  const approve = copy(g.approve, 'Copy the approve command', false, () => { hint.textContent = `Paste it in ${TERMINAL}. It asks you to type ${g.commit}.` })
  $('sheet').className = same ? 'again' : 'first'
  $('sheet').replaceChildren(
    make('div', { class: 'papers' },
      make('h2', { id: 'sheet-title' }, decided ? (g.by === 'rules' ? `${g.commit} did not need you` : `Your decision on ${g.commit}`) : ok ? 'It is your turn' : 'This cannot be approved'),
      make('ul', { class: 'checks' }, ...g.checks.map((c) => make('li', {}, c.ok ? tick() : cross(), make('span', {}, make('b', {}, c.name), ` ${c.ok ? c.text : 'not done for this commit'}`))),
        ...g.problems.map((p) => make('li', {}, cross(), make('span', {}, p)))),
      ...g.notes.map((n) => make('p', { class: 'note' }, n)),
      g.after.length > 0 && make('p', {}, `Your approval also sets this off: ${g.after.join('. Then ')}.`)),
    make('div', { class: 'cargo' }, make('h3', {}, g.size),
      make('ul', {}, ...g.files.slice(0, 12).map((f) => make('li', {}, make('code', {}, f.path), make('span', {}, f.what + (f.protected ? ', protected' : '') + (f.test ? ', existing test' : ''))))),
      g.files.length > 12 && make('p', { class: 'quiet' }, `and ${g.files.length - 12} more`)),
    decided ? make('p', { class: `stamp ${g.outcome} ${g.by}` }, g.by === 'rules' ? 'Within your rules' : decided)
      : make('div', { class: 'decide' }, read, ok && approve, copy(g.reject, 'Copy the turn-down command'), hint))
  if (!decided) steps()
}

function showChoices() {
  const key = JSON.stringify([run.id, run.choices])
  $('choices').hidden = !run.choices.length
  if ($('choices').dataset.key === key) return
  $('choices').dataset.key = key
  $('choices').replaceChildren(...run.choices.flatMap((c) => [make('h2', {}, `They disagree on ${c.id}: ${c.title}`),
    make('div', { class: 'sides' },
      make('div', { class: 'side Codex' }, make('b', {}, 'Codex says it must be fixed'), make('p', {}, c.codex), copy(c.fix, 'Copy: side with Codex')),
      make('div', { class: 'side Claude' }, make('b', {}, 'Claude says it is fine'), make('p', {}, c.claude), copy(c.drop, 'Copy: side with Claude')))]),
  make('p', { class: 'quiet' }, `Paste your choice in ${TERMINAL}, then continue with `, make('code', {}, `roastloop resume ${run.id}`)))
}

const said = (by, text) => make('div', { class: `said ${by}` }, make('b', {}, by), text)
const STATUS = { open: 'open', claimed_fixed: 'Claude says it is fixed', disputed: 'Claude disagrees', resolved: 'fixed', withdrawn: 'withdrawn by Codex', dropped: 'dropped by you' }
const PANELS = {
  findings: () => run.findings.length ? run.findings.map((f) => make('article', { class: 'finding' }, make('h3', {}, `${f.id}: ${f.title}`),
    make('p', { class: 'where' }, `${f.severity === 'blocking' ? 'Must be settled' : 'Minor'}, ${STATUS[f.status] || f.status}${f.file ? `, ${f.file} line ${f.line}` : ''}`),
    said('Codex', `${f.detail} ${f.evidence}`), ...f.history.map((h) => said(h.by, h.said)))) : [make('p', { class: 'quiet' }, 'Codex has not found any problems so far.')],
  diff: () => {
    if (!run.head) return [make('p', { class: 'quiet' }, 'There is no change yet. It appears here once Claude has built something.')]
    if (!change || change.head !== run.head) { loadDiff(); return [make('p', { class: 'quiet' }, 'Reading the change')] }
    if (change.error) return [make('p', { class: 'quiet' }, change.error)]
    const lines = change.diff.split('\n').filter((l) => !/^(index |--- |\+\+\+ |new file|deleted file)/.test(l)).map((l) => {
      const file = /^diff --git a\/.* b\/(.*)$/.exec(l)
      return make('span', { class: file ? 'filename' : l[0] === '+' ? 'plus' : l[0] === '-' ? 'minus' : l.startsWith('@@') ? 'hunk' : '' }, file ? file[1] : l || ' ')
    })
    return [make('pre', {}, ...lines), change.cut && make('p', { class: 'quiet' }, 'This is only the first part. Use roastloop diff for all of it.')].filter(Boolean)
  },
  plan: () => {
    const rows = Object.entries(run.plan).filter(([, v]) => v.length)
    if (!rows.length) return [make('p', { class: 'quiet' }, 'Claude has not written a plan yet.')]
    return [make('dl', {}, ...rows.flatMap(([k, v]) => [make('dt', {}, (k[0].toUpperCase() + k.slice(1)).replaceAll('_', ' ')), ...[v].flat().map((x) => make('dd', {}, x))]))]
  },
  limits: () => [make('ul', { class: 'models' }, ...run.models.map((m) => make('li', {}, m))), ...run.limits.map(([name, used, most, unit]) => make('div', { class: 'limit' }, make('span', {}, name),
    make('meter', { min: 0, max: most || 1, value: used, high: most * 0.8 || 1, optimum: 0, 'aria-label': name }), make('span', {}, unit ? `$${used.toFixed(2)} of $${most}` : `${used} of ${most}`)))],
}
const TABS = Object.keys(PANELS)
let panelKey = ''
function showPanel() {
  for (const t of TABS) { $(`tab-${t}`).setAttribute('aria-selected', String(t === tab)); $(`tab-${t}`).tabIndex = t === tab ? 0 : -1 }
  $('panel').setAttribute('aria-labelledby', `tab-${tab}`)
  const key = JSON.stringify([run.id, tab, run.findings, run.plan, run.limits, run.head, change])
  if (key === panelKey) return
  panelKey = key
  $('panel').replaceChildren(...PANELS[tab]())
}
async function loadDiff() {
  const { id, head } = run
  let got
  try { got = await get(`/api/diff?id=${encodeURIComponent(id)}`) } catch (e) { got = { error: e.message } }
  if (run.id !== id) return
  change = { ...got, head }
  if (tab === 'diff') showPanel()
}

$('railway').ontoggle = () => {
  if (!run) return
  if ($('railway').open) { place = null; show() }
  else if (destination) moveWagon(destination)
}
calm.addEventListener('change', () => { if (calm.matches && destination) moveWagon(destination) })
function stopPlaying() { clearInterval(playing); playing = 0 }
$('play').onclick = () => {
  if (!run || !run.frames.length) return
  if (playing) { stopPlaying(); return show() }
  if (moment < 0) moment = 0
  playing = setInterval(() => { if (++moment >= run.frames.length) { stopPlaying(); moment = -1 } show() }, 2600)
  show()
}
$('to-live').onclick = () => { stopPlaying(); moment = -1; show(); $('play').focus() }
$('scrub').oninput = (e) => { stopPlaying(); moment = Number(e.target.value); if (moment >= run.frames.length) moment = -1; show() }
for (const t of TABS) $(`tab-${t}`).onclick = () => { tab = t; showPanel() }
document.querySelector('[role=tablist]').onkeydown = (e) => {
  const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
  if (step) { tab = TABS[(TABS.indexOf(tab) + step + TABS.length) % TABS.length]; showPanel(); $(`tab-${tab}`).focus() }
}

const message = (title, ...lines) => { $('main').hidden = $('lists').hidden = $('evals').hidden = true; $('empty').hidden = false; $('empty').replaceChildren(make('h1', {}, title), ...lines.map((l) => make('p', {}, l))) }
$('nav-toggle').onclick = () => {
  const expanded = $('nav-toggle').getAttribute('aria-expanded') === 'true'
  $('nav-toggle').setAttribute('aria-expanded', String(!expanded))
}
$('navigation').addEventListener('click', e => {
  if (e.target.closest('button')) $('nav-toggle').setAttribute('aria-expanded', 'false')
})

let followProject = null
function choose(id) { followProject = null; if (id === chosen) return; document.body.classList.remove('past'); stopPlaying(); chosen = id; moment = -1; place = null; before = null; told = -1; run = null; change = null; seen = ''; update() }

let told = -1, seen = '', seenRuns = '', busy = false
async function update() {
  if (busy) return
  busy = true
  try {
    ;[runs, lists, evals] = await Promise.all([get('/api/runs'), get('/api/lists'), get('/api/evals')])
    if (followProject) {
      const current = lists.find(l => l.project === followProject)?.items.find(i => i.state === 'doing')
      if (current && runs.some(r => r.id === current.run)) choose(current.run)
    }
    if (chosen === LISTS && !lists.length) chosen = ''
    if (!runs.length && lists.length && chosen !== EVALS) chosen = LISTS
    if (!evals.some((e) => e.id === picked)) picked = ''
    if (chosen === EVALS && evals.length) {
      const wanted = picked || evals[0].id, row = evals.find((e) => e.id === wanted)
      if (result?.id !== wanted || result.running || row.running) {
        const got = await get(`/api/eval?id=${encodeURIComponent(wanted)}`)
        if (chosen === EVALS && wanted === (picked || evals[0].id)) result = got
      }
    } else result = null
    showLists()
    showEvals()
    if (chosen === LISTS || chosen === EVALS) {
      document.title = chosen === LISTS ? 'To-do list' : 'Evals'
      $('lists').hidden = chosen !== LISTS; $('evals').hidden = chosen !== EVALS; $('main').hidden = $('empty').hidden = true
      const list = JSON.stringify([runs, chosen])
      if (list !== seenRuns) { seenRuns = list; showRuns() }
    } else if (!runs.length) message('No runs yet', 'Start one in a terminal and it appears here:', make('code', {}, 'roastloop start <project> --ask "..." --done "..."'), 'Or let it look for work first:', make('code', {}, 'roastloop suggest <project>'))
    else {
      if (!runs.some((r) => r.id === chosen)) { chosen = runs[0].id; moment = -1; place = before = null; told = -1; change = null }
      const wanted = chosen, got = await get(`/api/run?id=${encodeURIComponent(wanted)}`)
      if (wanted === chosen) {
        run = got
        $('main').hidden = false; $('empty').hidden = $('lists').hidden = $('evals').hidden = true
        const now = JSON.stringify(got), list = JSON.stringify([runs, chosen])
        if (list !== seenRuns) { seenRuns = list; showRuns() }
        if (now !== seen) { seen = now; showStory(); showSheet(); showChoices(); showPanel(); show() }
      }
    }
  } catch (e) {
    seen = seenRuns = listsKey = evalsKey = ''
    message('The board has lost its connection', e instanceof TypeError ? (PHONE ? 'Check that Tailscale is on here, and that roastloop board --phone is running on your computer. This page then goes on by itself.' : 'Start it again with roastloop board, then open the address it prints.') : e.message)
  } finally { busy = false }
}
drawScene()
update()
setInterval(() => { if (!document.hidden) update() }, 1500)
setInterval(() => { if (run && moment < 0) showDetail() }, 1000)
document.addEventListener('visibilitychange', () => { if (!document.hidden) update() })
