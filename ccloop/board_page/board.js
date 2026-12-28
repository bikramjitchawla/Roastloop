'use strict'
// Draws what /api/run says. It only ever reads. Text from the agents goes in as text, never as HTML.
const KEY = location.hash.slice(1)
const $ = (id) => document.getElementById(id)
const calm = matchMedia('(prefers-reduced-motion: reduce)')
const make = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag)
  for (const [k, v] of Object.entries(attrs)) k === 'class' ? (el.className = v) : k.startsWith('on') ? el.addEventListener(k.slice(2), v) : el.setAttribute(k, v)
  el.append(...kids.filter((x) => x !== '' && x != null))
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
const AT = { baseline: 105, design: 285, design_review: 455, build: 650, verify: 835, review: 1010, you: 1185 }
const NAMES = { baseline: 'Tests today', design: 'Plan', design_review: 'Plan check', build: 'Build', verify: 'Tests', review: 'Review', you: 'You' }
const ORDER = Object.keys(AT)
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

const claude = () => svg('g', { class: 'worker' }, svg('g', {},
  rect(-11, -10, 8, 12, 'claude-dark'), rect(3, -10, 8, 12, 'claude-dark'), rect(-16, -42, 32, 34, 'claude', { rx: 8 }),
  rect(-13, -64, 26, 21, 'wall', { rx: 6 }), rect(-8, -57, 16, 7, 'ink', { rx: 3 }), svg('path', { d: 'M-17 -62 a17 14 0 0 1 34 0 z', fill: fill('claude') }), rect(-20, -63, 40, 4, 'claude-dark', { rx: 2 }),
  svg('g', { transform: 'translate(14 -34)' }, svg('g', { class: 'arm' }, rect(-2, -3, 20, 7, 'claude-dark', { rx: 3 }), rect(15, -17, 4, 24, 'rail'), rect(9, -23, 16, 9, 'rail', { rx: 2 })))))
const codex = () => svg('g', { class: 'worker' }, svg('g', {},
  svg('path', { d: 'M-14 2 L-10 -40 a10 10 0 0 1 20 0 L14 2 z', fill: fill('codex') }), rect(-14, -2, 28, 5, 'codex-dark', { rx: 2 }),
  circle(0, -58, 14, 'wall'), circle(0, -58, 8, 'ink'), circle(2, -60, 2.5, 'wall'), line('M0 -72 v-9', 'codex-dark', 3), circle(0, -83, 3.5, 'codex'),
  svg('g', { class: 'lens' }, line('M10 -32 L24 -38', 'codex-dark', 6, { 'stroke-linecap': 'round' }), svg('circle', { cx: 32, cy: -43, r: 9, fill: fill('glass'), stroke: fill('rail'), 'stroke-width': 3.5 }))))

const scene = $('scene'), parts = { lamps: {}, stations: {} }
function drawScene() {
  scene.append(rect(0, FLOOR - 12, 1300, 300, 'table-2'))
  for (const id of ORDER) {
    const label = svg('text', { x: AT[id], y: id === 'build' ? 116 : 132, 'text-anchor': 'middle' }, NAMES[id])
    if (id === 'build') label.setAttribute('x', AT[id] - 14)
    parts.stations[id] = svg('g', { class: 'station' }, ...BUILDINGS[id](AT[id]), label)
    scene.append(parts.stations[id])
  }
  const main = `M20 ${TRACK} H${AT.you + 70}`
  const lines = [back('design_review', 'design'), back('verify', 'build'), back('review', 'build'), main]
  for (const [c, w, more] of [['ballast', 26, {}], ['sleeper', 20, { 'stroke-dasharray': '4 9' }], ['rail', 11, {}], ['ballast', 6, {}], ['sleeper', 6, { 'stroke-dasharray': '4 9' }]]) {
    for (const d of lines) scene.append(line(d, c, w, more))
  }
  scene.append(rect(AT.you + 66, TRACK - 16, 9, 32, 'stop', { rx: 2 }))
  for (const id of ['baseline', 'design_review', 'verify', 'review']) {
    const x = AT[id] + { baseline: 88, design_review: 74, verify: 58, review: 88 }[id]
    const stop = circle(x, TRACK - 62, 5.5, 'lamp-off', { class: 'lamp' }), go = circle(x, TRACK - 47, 5.5, 'lamp-off', { class: 'lamp' })
    parts.lamps[id] = { stop, go }
    scene.append(rect(x - 2, TRACK - 42, 4, 30, 'rail'), rect(x - 9, TRACK - 71, 18, 33, 'ink', { rx: 5 }), stop, go)
  }
  parts.claude = claude(); parts.codex = codex()
  parts.crates = svg('g'); parts.flags = svg('g'); parts.tag = svg('text', { class: 'tag', x: 0, y: -8.5, 'text-anchor': 'middle' })
  parts.wagon = svg('g', {}, parts.crates, parts.flags, rect(-39, -21, 78, 16, 'ink', { rx: 3 }), circle(-22, -1, 7, 'rail'), circle(22, -1, 7, 'rail'), circle(-22, -1, 2.5, 'wall'), circle(22, -1, 2.5, 'wall'), parts.tag)
  parts.boom = svg('g', { id: 'boom' }, rect(-4, -4, 74, 8, 'wall'), ...[0, 1, 2].map((i) => rect(4 + i * 24, -4, 12, 8, 'stop')))
  scene.append(parts.claude, parts.codex, parts.wagon, rect(AT.you + 44, TRACK - 46, 7, 58, 'rail'), svg('g', { transform: `translate(${AT.you + 47} ${TRACK - 40}) scale(-1 1)` }, parts.boom))
}

let place = null, moving = 0
function moveWagon(to) {
  const put = (x, y) => parts.wagon.setAttribute('transform', `translate(${x} ${y})`)
  const x = (id) => AT[id] - (id === 'you' ? 58 : 0)
  const from = place
  place = to
  cancelAnimationFrame(moving)
  if (!from || from === to || calm.matches || document.hidden) return put(x(to), TRACK)
  const forward = ORDER.indexOf(to) > ORDER.indexOf(from)
  const path = svg('path', { d: forward || from === 'you' ? `M${x(from)} ${TRACK} H${x(to)}` : back(from, to) })
  const length = path.getTotalLength(), time = Math.min(2400, 500 + length * 3), start = performance.now()
  const tick = (now) => {
    const t = Math.min(1, (now - start) / time), p = path.getPointAtLength(length * (t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2))
    put(p.x, p.y)
    if (t < 1) moving = requestAnimationFrame(tick)
  }
  moving = requestAnimationFrame(tick)
}

function showScene(f, working) {
  moveWagon(f.station)
  for (const id of ORDER) {
    parts.stations[id].classList.toggle('dim', id !== f.station)
    parts.stations[id].classList.toggle('running', working && id === f.station)
  }
  const bad = f.mood === 'bad'
  for (const [id, lamp] of Object.entries(parts.lamps)) {
    lamp.go.setAttribute('fill', fill(f.passed[id] ? 'go' : 'lamp-off'))
    lamp.stop.setAttribute('fill', fill(!f.passed[id] && bad && id === f.station ? 'stop' : 'lamp-off'))
  }
  const desk = { claude: f.station === 'design' || f.who === 'claude' ? f.station : 'build', codex: f.who === 'codex' ? f.station : 'review' }
  for (const [who, side] of [['claude', -92], ['codex', -82]]) {
    const at = desk[who]
    parts[who].style.transform = `translate(${AT[at] + side}px, ${TRACK - 24}px)`
    parts[who].classList.toggle('busy', working && f.who === who)
  }
  parts.boom.style.transform = f.mood === 'done' ? 'rotate(-72deg)' : 'none'
  parts.crates.replaceChildren(...(f.commit ? [rect(-28, -51, 30, 30, 'claude', { rx: 3 }), line('M-28 -36 h30 M-13 -51 v30', 'claude-dark', 2.5), rect(6, -41, 20, 20, 'claude-dark', { rx: 2 })]
    : f.station === 'baseline' ? [] : [rect(-22, -29, 44, 8, 'codex-dark', { rx: 4 }), rect(-16, -37, 38, 8, 'wall', { rx: 4 })]))
  parts.flags.replaceChildren(...Array.from({ length: Math.min(f.open, 5) }, (_, i) => svg('g', { transform: `translate(${-24 + i * 12} -${f.commit ? 51 : 37})` }, rect(-1, -26, 2.5, 26, 'rail'), poly('1,-26 15,-20 1,-14', 'stop'))))
  parts.tag.textContent = f.commit
  const wide = $('scene-box')
  if (wide.scrollWidth > wide.clientWidth) wide.scrollTo({ left: (AT[f.station] / 1300) * wide.scrollWidth - wide.clientWidth / 2, behavior: calm.matches ? 'auto' : 'smooth' })
}

// ---- the page round it ----------------------------------------------------------------------------------------
let runs = [], run = null, chosen = '', moment = -1, tab = 'findings', change = null, playing = 0
const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const ago = (s) => (s < 60 ? 'less than a minute' : s < 7200 ? `${Math.floor(s / 60)} minute${s < 120 ? '' : 's'}` : `${Math.floor(s / 3600)} hours`)
const WORDS = { running: ['Working', ''], ready: ['Ready for you', 'you'], needs_you: ['Needs you', 'you'], approved: ['Approved', 'done'], rejected: ['Turned down', ''], stopped: ['Stopped', ''], failed: ['Failed', 'bad'] }

function showRuns() {
  $('run-list').replaceChildren(...runs.map((r) => {
    const [word, mood] = WORDS[r.status] || [r.status, ''], at = 6 + ORDER.indexOf(r.station) * 38
    const mini = svg('svg', { class: 'mini', viewBox: '0 0 240 12', 'aria-hidden': 'true' }, line('M6 6 H234', 'line', 2), ...ORDER.map((_, i) => circle(6 + i * 38, 6, 2.5, 'lamp-off')),
      circle(at, 6, 6, mood === 'you' ? 'you' : mood === 'bad' ? 'stop' : mood === 'done' ? 'go' : 'rail'))
    return make('button', { class: 'run', type: 'button', 'aria-current': String(r.id === chosen), onclick: () => choose(r.id) },
      make('b', {}, r.title), make('span', { class: mood }, word), make('span', {}, ` in ${r.project}`), mini)
  }))
}

function show() {
  const live = moment < 0, f = live ? run.live : run.frames[moment], working = live && run.status === 'running' && f.mood === 'work'
  document.body.classList.toggle('past', !live)
  $('title').textContent = `${run.title} (${run.project})`
  if ($('headline').textContent !== f.text) $('headline').textContent = f.text
  $('headline').setAttribute('aria-live', live ? 'polite' : 'off')
  showDetail()
  document.title = `${live && ['ready', 'needs_you'].includes(run.status) ? 'Needs you: ' : ''}${run.title}`
  showScene(f, working || playing)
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
  $('story').querySelector('ol').replaceChildren(...run.frames.map((f, i) => make('li', {},
    make('button', { class: 'moment', type: 'button', onclick: () => { stopPlaying(); moment = i; show() } },
      make('time', { datetime: f.at }, clock(f.at)), make('span', {}, make('b', { class: f.mood }, f.text), f.detail && make('small', {}, f.detail))))))
  const list = $('next').querySelector('ul')
  $('next').hidden = !run.next.length
  list.replaceChildren(...run.next.map((text) => {
    const [before, command, after] = text.split('`')
    return make('li', {}, before, command && make('code', {}, command), after, command && make('button', { class: 'copy', type: 'button', 'aria-label': `Copy ${command}`,
      onclick: async (e) => { const b = e.currentTarget; await navigator.clipboard.writeText(command); b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy' }, 1500) } }, 'Copy'))
  }))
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
    return [make('pre', {}, ...lines), change.cut && make('p', { class: 'quiet' }, 'This is only the first part. Use ccloop diff for all of it.')].filter(Boolean)
  },
  plan: () => {
    const rows = Object.entries(run.plan).filter(([, v]) => v.length)
    if (!rows.length) return [make('p', { class: 'quiet' }, 'Claude has not written a plan yet.')]
    return [make('dl', {}, ...rows.flatMap(([k, v]) => [make('dt', {}, (k[0].toUpperCase() + k.slice(1)).replaceAll('_', ' ')), ...[v].flat().map((x) => make('dd', {}, x))]))]
  },
  limits: () => run.limits.map(([name, used, most, unit]) => make('div', { class: 'limit' }, make('span', {}, name),
    make('meter', { min: 0, max: most || 1, value: used, high: most * 0.8 || 1, optimum: 0, 'aria-label': name }), make('span', {}, unit ? `$${used.toFixed(2)} of $${most}` : `${used} of ${most}`))),
}
const TABS = Object.keys(PANELS)
function showPanel() {
  for (const t of TABS) { $(`tab-${t}`).setAttribute('aria-selected', String(t === tab)); $(`tab-${t}`).tabIndex = t === tab ? 0 : -1 }
  $('panel').setAttribute('aria-labelledby', `tab-${tab}`)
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

function stopPlaying() { clearInterval(playing); playing = 0 }
$('play').onclick = () => {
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

const message = (title, ...lines) => { $('main').hidden = true; $('empty').hidden = false; $('empty').replaceChildren(make('h1', {}, title), ...lines.map((l) => make('p', {}, l))) }
function choose(id) { if (id === chosen) return; stopPlaying(); chosen = id; moment = -1; place = null; run = null; change = null; seen = ''; update() }

let seen = '', seenRuns = '', busy = false
async function update() {
  if (busy) return
  busy = true
  try {
    runs = await get('/api/runs')
    if (!runs.length) message('No runs yet', 'Start one in a terminal and it appears here:', make('code', {}, 'ccloop start <project> --ask "..." --done "..."'))
    else {
      if (!runs.some((r) => r.id === chosen)) { chosen = runs[0].id; moment = -1; place = null; change = null }
      const wanted = chosen, got = await get(`/api/run?id=${encodeURIComponent(wanted)}`)
      if (wanted === chosen) {
        run = got
        $('main').hidden = false; $('empty').hidden = true
        const now = JSON.stringify(got), list = JSON.stringify([runs, chosen])
        if (list !== seenRuns) { seenRuns = list; showRuns() }
        if (now !== seen) { seen = now; showStory(); showPanel(); show() }
      }
    }
  } catch (e) {
    seen = seenRuns = ''
    message('The board has lost its connection', e instanceof TypeError ? 'Start it again with ccloop board, then open the address it prints.' : e.message)
  } finally { busy = false }
}
drawScene()
update()
setInterval(() => { if (!document.hidden) update() }, 1500)
setInterval(() => { if (run && moment < 0) showDetail() }, 1000)
document.addEventListener('visibilitychange', () => { if (!document.hidden) update() })
