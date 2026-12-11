'use strict'

const ALGO = {
  chinese_postman: {
    label: 'Chinese postman',
    inText: 'Chinese postman',
    note: 'One closed tour drives every street at least once with the shortest possible repeats, then is cut into equal stretches, one per plow.',
  },
  kmeans_euler: {
    label: 'Districts (k-means)',
    inText: 'district (k-means)',
    note: 'The borough is split into one geographic district per plow, and each district is toured on its own.',
  },
  greedy_uniform: {
    label: 'Greedy',
    inText: 'greedy',
    note: 'At every corner, each plow takes the most urgent unplowed street within reach.',
  },
  greedy_distributed: {
    label: 'Greedy by tier',
    inText: 'greedy-by-tier',
    note: 'Plows are split between priority tiers and go greedy within their tier.',
  },
}
const PRIORITY = {
  p1: 'streets near fire stations and police posts first',
  p2: 'major roads first',
  p3: 'streets near metro stations first',
}
const DEADLINES = [4, 6, 8, 12, 24]
const PLOW_COLORS = ['#d52b1e', '#0f1f3a', '#2f6db5', '#e08a00', '#2a9d8f', '#8e44ad', '#c2185b', '#5d6d7e', '#7a5c00', '#00838f', '#9e9d24', '#6d4c41']
const GAP_M = 400 // a route jumps between two parts of the borough: do not draw a line across
const REPLAY_SECONDS = 14

const $ = (id) => document.getElementById(id)
const money = (x) => '$' + Math.round(x).toLocaleString('en-US')
const clock = (h) => {
  const m = Math.round(h * 60)
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')}`
}
const span = (h) => (h < 1 ? `${Math.round(h * 60)} minutes` : clock(h))
const pct = (x) => x.toFixed(0) + ' %'

const state = {
  index: null,
  mode: 'city', // 'city': the 19 boroughs summed up; 'borough': one borough's routes
  city: null, // the whole-city summary of the current scenario
  cityAlgo: 'best', // in the city view: each borough's cheapest method, or one method everywhere
  data: null,
  cache: new Map(),
  deadline: 8,
  algo: null,
  k: null,
  manual: false, // the visitor picked a fleet or a method: keep it until the question changes
  model: null,
  t: 1, // replay position, as a share of the selected fleet's night
  playing: false,
}

/* ---------- data ---------- */

async function getData(path) {
  if (!state.cache.has(path)) {
    state.cache.set(
      path,
      fetch(path).then(async (r) => {
        if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`)
        const bytes = new Uint8Array(await r.arrayBuffer())
        // Some hosts decompress .gz on the way; others serve the raw gzip bytes.
        if (bytes[0] === 0x1f && bytes[1] === 0x8b) {
          const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
          return JSON.parse(await new Response(stream).text())
        }
        return JSON.parse(new TextDecoder().decode(bytes))
      }),
    )
  }
  return state.cache.get(path)
}

/* ---------- the cost model, recomputed from each plow's kilometres ---------- */

function defaultModel() {
  const c = state.index.cost_model
  return { day: c.daily_fixed, km: c.cost_per_km, speed: c.speed_kmh }
}

function timeCost(hours, m) {
  const { hourly_first_8h: h1, hourly_after_8h: h2 } = state.index.cost_model
  const days = Math.floor(hours / 24)
  const rest = hours % 24
  let c = days * (m.day + 8 * h1 + 16 * h2)
  if (rest > 0 && rest <= 8) c += m.day + rest * h1
  else if (rest > 8) c += m.day + 8 * h1 + (rest - 8) * h2
  return c
}

/** What a run costs and how long it takes under the current cost model. */
function measure(run) {
  const m = state.model
  const scale = state.index.cost_model.speed_kmh / m.speed // every duration is distance over speed
  let cost = 0
  let longest = 0
  for (const km of run.plow_km) {
    const h = km / m.speed
    cost += km * m.km + timeCost(h, m)
    longest = Math.max(longest, h)
  }
  return {
    cost,
    hours: longest,
    p1: run.clearance_p1_hours * scale,
    km: run.fleet_total_distance_km,
    deadhead: run.deadhead_ratio_pct,
    coverage: run.coverage_pct,
  }
}

const feasible = (run) => run.coverage_pct >= 99.9

/** The cheapest method and fleet that clear every street by the deadline, else the fastest. */
function answerFor(runs, only = null) {
  let best = null
  let fastest = null
  for (const [algo, byK] of Object.entries(runs)) {
    if (only && algo !== only) continue
    for (const [k, run] of Object.entries(byK)) {
      if (!feasible(run)) continue
      const item = { algo, k: Number(k), m: measure(run) }
      if (!fastest || item.m.hours < fastest.m.hours) fastest = item
      if (item.m.hours <= state.deadline && (!best || item.m.cost < best.m.cost)) best = item
    }
  }
  return { best, fastest }
}

const answer = () => answerFor(state.data.runs)

/* ---------- rendering ---------- */

function render() {
  const { best, fastest } = answer()
  if (!state.manual) {
    const pick = best || fastest
    state.algo = pick.algo
    state.k = pick.k
  }
  const run = state.data.runs[state.algo][String(state.k)]
  const m = measure(run)
  const name = state.data.name
  const fleets = state.index.fleet.length

  $('headline').textContent = `${state.k} plow${state.k > 1 ? 's' : ''}, ${clock(m.hours)}, ${money(m.cost)}`
  const isBest = best && best.algo === state.algo && best.k === state.k
  let text
  if (isBest) {
    text = `The cheapest fleet that clears every street of ${name} within ${state.deadline} hours, ${PRIORITY[state.data.scenario]}, on ${ALGO[state.algo].inText} routes.`
    const next = state.data.runs[state.algo][String(state.k + 1)]
    if (next && feasible(next)) {
      const n = measure(next)
      text += ` One more plow would finish ${span(m.hours - n.hours)} sooner for ${money(n.cost - m.cost)} more.`
    }
  } else if (best) {
    text = `Your pick. The cheapest fleet that meets the ${state.deadline}-hour target is ${best.k} plow${best.k > 1 ? 's' : ''} on ${ALGO[best.algo].inText} routes, for ${money(best.m.cost)}.`
  } else {
    text = `No fleet of up to ${fleets} plows clears ${name} within ${state.deadline} hours. The fastest is ${fastest.k} plows on ${ALGO[fastest.algo].inText} routes, done in ${clock(fastest.m.hours)}.`
  }
  $('verdict').textContent = text

  for (const b of $('deadline-pills').querySelectorAll('button')) b.setAttribute('aria-pressed', String(Number(b.dataset.h) === state.deadline))
  $('algorithm').value = state.algo
  renderFleet()
  renderCompare()
  renderCostSummary()
  drawRoutes(run)
  saveURL()
}

function renderFleet() {
  const rows = state.index.fleet.map((k) => {
    const run = state.data.runs[state.algo][String(k)]
    return { k, run, m: measure(run) }
  })
  const max = Math.max(state.deadline, ...rows.map((r) => r.m.hours)) * 1.04
  const html = rows
    .map(({ k, run, m }) => {
      const cls = [k === state.k ? 'pick' : '', m.hours > state.deadline || !feasible(run) ? 'late' : ''].join(' ')
      return `<button type="button" class="row ${cls}" data-k="${k}" aria-pressed="${k === state.k}">
        <span>${k}</span><span class="track"><span class="fill" style="width:${((m.hours / max) * 100).toFixed(1)}%"></span></span>
        <span class="t">${clock(m.hours)}</span><span class="c">${money(m.cost)}</span></button>`
    })
    .join('')
  $('fleet').innerHTML =
    `<div class="cap"><span>Plows</span><span>Time to clear every street</span><span></span><span>Cost</span></div>` +
    html +
    `<i class="deadline" aria-hidden="true"></i>`
  placeDeadline($('fleet'), max)
}

function placeDeadline(box, max) {
  const track = box.querySelector('.track')
  if (!track) return
  box.querySelector('.deadline').style.left = track.offsetLeft + (state.deadline / max) * track.offsetWidth + 'px'
}

function renderCompare() {
  $('compare-title').textContent = 'The same fleet, routed four ways'
  $('compare-sub').textContent =
    `${state.k} plow${state.k > 1 ? 's' : ''} in ${state.data.name}, ${PRIORITY[state.data.scenario]}. ` +
    `Same ${Math.round(state.data.network_km)} km of streets, same fleet: only the routes change.` +
    (state.data.joined_km > 0.05
      ? ` ${state.data.joined_km.toFixed(1)} km of streets just outside the boundary are included to join parts of the borough that touch only through them.`
      : '') +
    (state.data.dropped_km > 0.05 ? ` ${state.data.dropped_km.toFixed(1)} km of stubs cut off by the boundary are left out.` : '')
  const label = { p1: 'Priority streets clear', p2: 'Major roads clear', p3: 'Priority streets clear' }[state.data.scenario]
  let html = `<thead><tr><th>Method</th><th>Cost</th><th>Every street clear</th><th>${label}</th><th>Driven</th><th>Blade up</th></tr></thead><tbody>`
  for (const [algo, a] of Object.entries(ALGO)) {
    const run = state.data.runs[algo][String(state.k)]
    const m = measure(run)
    html += `<tr class="${algo === state.algo ? 'pick' : ''}"><td>${a.label}<span class="note">${a.note}</span></td>
      <td>${feasible(run) ? money(m.cost) : '–'}</td>
      <td>${feasible(run) ? clock(m.hours) : `${pct(m.coverage)} of streets`}</td>
      <td>${m.p1 > 0 ? clock(m.p1) : 'none here'}</td>
      <td>${Math.round(m.km)} km</td><td>${pct(m.deadhead)}</td></tr>`
  }
  $('compare').innerHTML = html + '</tbody>'
}

function renderCostSummary() {
  const m = state.model
  const d = defaultModel()
  const changed = m.day !== d.day || m.km !== d.km || m.speed !== d.speed
  const el = $('cost-summary')
  el.textContent = `${money(m.day)} a plow-day, $${m.km.toFixed(2)} a km, ${m.speed} km/h${changed ? ', changed' : ''}`
  el.className = changed ? 'changed' : ''
  $('c-day').value = m.day
  $('c-km').value = m.km
  $('c-speed').value = m.speed
}

/* ---------- the whole city ---------- */

const methodName = (algo) => (algo === 'best' ? 'each on its cheapest method' : `on ${ALGO[algo].inText} routes`)

/** Each borough's answer under the current deadline, method choice and cost model. */
function cityRows(only = state.cityAlgo === 'best' ? null : state.cityAlgo) {
  return Object.entries(state.city.boroughs)
    .map(([slug, b]) => {
      const { best, fastest } = answerFor(b.runs, only)
      return { slug, name: state.index.boroughs[slug].name, short: state.index.boroughs[slug].short, km: b.network_km, pick: best || fastest, meets: Boolean(best) }
    })
    .filter((r) => r.pick)
}

function cityTotals(rows) {
  let driven = 0
  let blade = 0
  for (const r of rows) {
    driven += r.pick.m.km
    blade += (r.pick.m.km * r.pick.m.deadhead) / 100
  }
  return {
    plows: rows.reduce((a, r) => a + r.pick.k, 0),
    cost: rows.reduce((a, r) => a + r.pick.m.cost, 0),
    last: Math.max(...rows.map((r) => r.pick.m.hours)),
    onTime: rows.filter((r) => r.meets).length,
    driven,
    deadhead: (blade / driven) * 100,
  }
}

const list = (names) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`)

function renderCity() {
  const rows = cityRows().sort((a, b) => b.pick.m.hours - a.pick.m.hours)
  const t = cityTotals(rows)
  const n = rows.length
  const km = rows.reduce((a, r) => a + r.km, 0)
  $('headline').textContent = `${t.plows} plows, ${money(t.cost)}`
  let text = `The cheapest fleet in each of Montreal's ${n} boroughs that clears every street within ${state.deadline} hours, ${PRIORITY[state.city.scenario]}, ${methodName(state.cityAlgo)}: ${Math.round(km).toLocaleString('en-US')} km of streets.`
  const late = rows.filter((r) => !r.meets)
  if (!late.length) text += ` The last borough is clear after ${clock(t.last)}.`
  else
    text += ` ${list(late.map((r) => r.name))} cannot be cleared in time with up to ${state.index.fleet.length} plows: ${late.length > 1 ? 'their' : 'its'} fastest fleet is counted, done in ${list(late.map((r) => clock(r.pick.m.hours)))}.`
  $('verdict').textContent = text

  for (const b of $('deadline-pills').querySelectorAll('button')) b.setAttribute('aria-pressed', String(Number(b.dataset.h) === state.deadline))
  $('algorithm').value = state.cityAlgo
  const max = Math.max(state.deadline, ...rows.map((r) => r.pick.m.hours)) * 1.04
  $('city').innerHTML =
    `<div class="cap"><span>Borough</span><span>Time to clear</span><span></span><span>Plows</span><span>Cost</span></div>` +
    rows
      .map(
        (r) => `<button type="button" class="row ${r.meets ? '' : 'late'}" data-b="${r.slug}" title="${r.name}: ${r.pick.k} plow${r.pick.k > 1 ? 's' : ''} on ${ALGO[r.pick.algo].inText} routes. Open its routes.">
      <span class="name">${r.short}</span><span class="track"><span class="fill" style="width:${((r.pick.m.hours / max) * 100).toFixed(1)}%"></span></span>
      <span class="t">${clock(r.pick.m.hours)}</span><span class="k">${r.pick.k}</span><span class="c">${money(r.pick.m.cost)}</span></button>`,
      )
      .join('') +
    `<i class="deadline" aria-hidden="true"></i>`
  placeDeadline($('city'), max)
  renderCityCompare(km)
  renderCostSummary()
  drawCity(rows)
  saveURL()
}

function renderCityCompare(km) {
  $('compare-title').textContent = 'The whole city, routed four ways'
  $('compare-sub').textContent =
    `For each method, the cheapest fleet in each borough that clears it within ${state.deadline} hours, ${PRIORITY[state.city.scenario]}, ` +
    `or its fastest fleet where none does, summed over ${Math.round(km).toLocaleString('en-US')} km of streets.`
  let html = `<thead><tr><th>Method</th><th>Plows</th><th>Cost</th><th>Boroughs in time</th><th>Last borough clear</th><th>Driven</th><th>Blade up</th></tr></thead><tbody>`
  const methods = [['best', { label: 'Cheapest in each borough', note: 'Each borough on whichever method clears it in time for the least.' }], ...Object.entries(ALGO)]
  for (const [algo, a] of methods) {
    const rows = cityRows(algo === 'best' ? null : algo)
    const t = cityTotals(rows)
    html += `<tr class="${algo === state.cityAlgo ? 'pick' : ''}"><td>${a.label}<span class="note">${a.note}</span></td>
      <td>${t.plows}</td><td>${money(t.cost)}</td><td>${t.onTime} of ${rows.length}</td><td>${clock(t.last)}</td>
      <td>${Math.round(t.driven).toLocaleString('en-US')} km</td><td>${pct(t.deadhead)}</td></tr>`
  }
  $('compare').innerHTML = html + '</tbody>'
}

/* ---------- map and replay ---------- */

let map, base, outline, cityLayer
const plows = [] // per plow: { parts: [[latlng...]], cum: [[km...]], line, dot }

function initMap() {
  map = L.map('map', { zoomControl: false, scrollWheelZoom: false, preferCanvas: true, zoomSnap: 0.25, minZoom: 10, maxZoom: 18, attributionControl: true })
  L.control.zoom({ position: 'topright' }).addTo(map)
  map.setView([45.55, -73.65], 11) // a view first: Leaflet's canvas cannot draw on a map without one
  // No tile layer: the street network draws the borough, and nothing depends on a tile service.
  map.attributionControl.addAttribution(
    'Streets &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · boundaries: Ville de Montréal (CC BY 4.0)',
  )
}

function metres(a, b) {
  const dx = (a[0] - b[0]) * 111320 * Math.cos((a[1] * Math.PI) / 180)
  const dy = (a[1] - b[1]) * 110540
  return Math.hypot(dx, dy)
}

function clearMap() {
  for (const layer of [base, outline, cityLayer]) if (layer) layer.remove()
  base = outline = cityLayer = null
  for (const p of plows) {
    p.line.remove()
    p.dot.remove()
  }
  plows.length = 0
}

/** Every borough, shaded by whether it clears in time, labelled with the plows it needs. */
function drawCity(rows) {
  clearMap()
  cityLayer = L.featureGroup().addTo(map)
  for (const r of rows) {
    const ring = state.index.boroughs[r.slug].outline[0].map(([x, y]) => [y, x])
    const shape = L.polygon(ring, {
      color: '#0f1f3a',
      weight: 1,
      fillColor: r.meets ? '#9fb6d4' : '#c9b5ab',
      fillOpacity: 0.55,
    })
      .bindTooltip(`${r.pick.k}`, { permanent: true, direction: 'center', className: 'count', interactive: false })
      .on('mouseover', () => highlight(r.slug, true))
      .on('mouseout', () => highlight(r.slug, false))
      .on('click', () => openBorough(r.slug))
    shape.slug = r.slug
    shape.addTo(cityLayer)
  }
  map.invalidateSize()
  map.fitBounds(cityLayer.getBounds(), { padding: [20, 20], animate: false })
  $('map').setAttribute('aria-label', "Map of Montreal's 19 boroughs with the plows each needs")
}

function highlight(slug, on) {
  if (cityLayer)
    cityLayer.eachLayer((l) => {
      if (l.slug === slug) l.setStyle(on ? { color: '#d52b1e', weight: 2.5 } : { color: '#0f1f3a', weight: 1 })
    })
  const row = $('city').querySelector(`[data-b="${slug}"]`)
  if (row) row.classList.toggle('hover', on)
}

function openBorough(slug) {
  $('borough').value = slug
  state.manual = false
  state.t = 1
  loadArea()
  scrollTo({ top: 0, behavior: 'smooth' })
}

function drawNetwork() {
  clearMap()
  $('map').setAttribute('aria-label', "Map of the borough's streets and each plow's route")
  const nodes = state.data.nodes
  const rest = []
  const urgent = []
  for (const [u, v, p] of state.data.segments) {
    const seg = [[nodes[u][1], nodes[u][0]], [nodes[v][1], nodes[v][0]]]
    ;(p === 1 ? urgent : rest).push(seg)
  }
  base = L.layerGroup(
    [
      [rest, { color: '#b9c6d6', weight: 1.4 }],
      [urgent, { color: '#7d93b2', weight: 3 }],
    ]
      .filter(([lines]) => lines.length)
      .map(([lines, style]) => L.polyline(lines, { ...style, interactive: false })),
  ).addTo(map)
  const ring = state.index.boroughs[state.data.borough].outline
  outline = L.polygon(ring.map((r) => r.map(([x, y]) => [y, x])), {
    color: '#0f1f3a',
    weight: 1,
    dashArray: '4 5',
    fill: false,
    interactive: false,
  }).addTo(map)
  map.invalidateSize()
  map.fitBounds(outline.getBounds(), { padding: [24, 24], animate: false })
}

function drawRoutes(run) {
  for (const p of plows) {
    p.line.remove()
    p.dot.remove()
  }
  plows.length = 0
  const nodes = state.data.nodes
  run.paths.forEach((path, i) => {
    const parts = []
    const cum = []
    let part = []
    let c = []
    let km = 0
    for (let j = 0; j < path.length; j++) {
      const pt = nodes[path[j]]
      if (j > 0) {
        const d = metres(nodes[path[j - 1]], pt)
        km += d / 1000
        if (d > GAP_M && part.length) {
          parts.push(part)
          cum.push(c)
          part = []
          c = []
        }
      }
      part.push([pt[1], pt[0]])
      c.push(km)
    }
    if (part.length) {
      parts.push(part)
      cum.push(c)
    }
    const color = PLOW_COLORS[i % PLOW_COLORS.length]
    // Leaflet's canvas cannot draw an empty line: every line starts as the depot, twice.
    const start = parts.length ? parts[0][0] : [nodes[0][1], nodes[0][0]]
    plows.push({
      parts,
      cum,
      start,
      line: L.polyline([start, start], { color, weight: 3, opacity: 0.92, interactive: false }).addTo(map),
      dot: L.circleMarker(start, { radius: 6, color: '#fff', weight: 2, fillColor: color, fillOpacity: 1, interactive: false }).addTo(map),
    })
  })
  const m = measure(run)
  $('end').textContent = clock(m.hours)
  $('key').innerHTML =
    plows
      .slice(0, 6)
      .map((p, i) => `<span><i style="background:${PLOW_COLORS[i]}"></i>Plow ${i + 1}, ${Math.round(run.plow_km[i])} km</span>`)
      .join('') +
    (plows.length > 6 ? `<span>and ${plows.length - 6} more</span>` : '') +
    `<span><i style="background:#b9c6d6"></i>Still under snow</span>`
  drawAt(state.t)
}

/** Draw every plow where it is `share` of the way through the night. */
function drawAt(share) {
  state.t = share
  const run = state.data.runs[state.algo][String(state.k)]
  const hours = measure(run).hours * share
  const km = hours * state.model.speed
  for (const p of plows) {
    const done = []
    let here = null
    for (let a = 0; a < p.parts.length; a++) {
      const pts = p.parts[a]
      const c = p.cum[a]
      if (c[0] > km) break
      if (c[c.length - 1] <= km) {
        done.push(pts)
        here = pts[pts.length - 1]
        continue
      }
      let lo = 0
      let hi = c.length - 1
      while (hi - lo > 1) {
        const mid = (lo + hi) >> 1
        if (c[mid] <= km) lo = mid
        else hi = mid
      }
      const f = (km - c[lo]) / (c[hi] - c[lo] || 1)
      here = [pts[lo][0] + f * (pts[hi][0] - pts[lo][0]), pts[lo][1] + f * (pts[hi][1] - pts[lo][1])]
      done.push(pts.slice(0, lo + 1).concat([here]))
      break
    }
    p.line.setLatLngs(done.length ? done : [p.start, p.start])
    if (here) {
      p.dot.setLatLng(here)
      p.dot.setStyle({ opacity: 1, fillOpacity: 1 })
    } else {
      p.dot.setStyle({ opacity: 0, fillOpacity: 0 })
    }
  }
  $('clock').textContent = clock(hours)
  $('time').value = Math.round(share * 1000)
}

function play() {
  if (state.playing) {
    state.playing = false
    $('play').textContent = '▶'
    $('play').setAttribute('aria-label', 'Replay the night')
    return
  }
  state.playing = true
  $('play').textContent = '❚❚'
  $('play').setAttribute('aria-label', 'Pause')
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
  let share = state.t >= 1 ? 0 : state.t
  let last = performance.now()
  const step = (now) => {
    if (!state.playing) return
    share = Math.min(1, share + (now - last) / 1000 / (reduced ? 4 : REPLAY_SECONDS))
    last = now
    drawAt(share)
    if (share < 1) requestAnimationFrame(step)
    else play()
  }
  requestAnimationFrame(step)
}

/* ---------- state in the address bar ---------- */

function saveURL() {
  const d = defaultModel()
  const city = state.mode === 'city'
  const q = new URLSearchParams({ b: city ? 'all' : state.data.borough, s: city ? state.city.scenario : state.data.scenario, d: state.deadline })
  if (city && state.cityAlgo !== 'best') q.set('a', state.cityAlgo)
  if (!city && state.manual) {
    q.set('a', state.algo)
    q.set('k', state.k)
  }
  if (state.model.day !== d.day) q.set('cd', state.model.day)
  if (state.model.km !== d.km) q.set('ck', state.model.km)
  if (state.model.speed !== d.speed) q.set('cv', state.model.speed)
  history.replaceState(null, '', '?' + q)
}

async function loadArea() {
  const b = $('borough').value
  const s = $('scenario').value
  const city = b === 'all'
  $('headline').textContent = city ? 'Loading the 19 boroughs…' : 'Loading the street network…'
  try {
    if (city) state.city = await getData(`data/city_${s}.json`)
    else state.data = await getData(`data/${b}_${s}.json.gz`)
  } catch (e) {
    $('headline').textContent = 'The data could not be loaded'
    $('verdict').textContent = e.message
    return
  }
  setMode(city ? 'city' : 'borough')
  if (city) renderCity()
  else {
    drawNetwork()
    render()
  }
}

/** Show the controls of the whole-city view or of one borough's view. */
function setMode(mode) {
  if (state.playing) play()
  state.mode = mode
  document.body.dataset.mode = mode
  const select = $('algorithm')
  const wanted = mode === 'city' ? 'best' : null
  const has = select.querySelector('option[value="best"]')
  if (wanted && !has) {
    const o = document.createElement('option')
    o.value = 'best'
    o.textContent = 'Cheapest in each borough'
    select.prepend(o)
  } else if (!wanted && has) has.remove()
}

const refresh = () => (state.mode === 'city' ? renderCity() : render())

/* ---------- wiring ---------- */

function option(select, value, text) {
  const o = document.createElement('option')
  o.value = value
  o.textContent = text
  select.append(o)
}

function number(id, fallback, min) {
  const v = Number($(id).value)
  return Number.isFinite(v) && v >= min ? v : fallback
}

async function main() {
  state.index = await getData('data/index.json')
  state.model = defaultModel()
  const boroughs = Object.entries(state.index.boroughs).sort((a, b) => a[1].name.localeCompare(b[1].name, 'fr'))
  option($('borough'), 'all', 'All of Montreal, 19 boroughs')
  for (const [k, v] of boroughs) option($('borough'), k, v.name)
  for (const [k, v] of Object.entries(state.index.scenarios)) option($('scenario'), k, v)
  for (const [k, v] of Object.entries(ALGO)) option($('algorithm'), k, v.label)
  for (const h of DEADLINES) {
    const b = document.createElement('button')
    b.type = 'button'
    b.dataset.h = h
    b.textContent = `${h} h`
    $('deadline-pills').append(b)
  }

  const q = new URLSearchParams(location.search)
  $('borough').value = state.index.boroughs[q.get('b')] ? q.get('b') : 'all'
  $('scenario').value = state.index.scenarios[q.get('s')] ? q.get('s') : 'p1'
  if (DEADLINES.includes(Number(q.get('d')))) state.deadline = Number(q.get('d'))
  if ($('borough').value === 'all' && ALGO[q.get('a')]) state.cityAlgo = q.get('a')
  else if (ALGO[q.get('a')] && state.index.fleet.includes(Number(q.get('k')))) {
    state.algo = q.get('a')
    state.k = Number(q.get('k'))
    state.manual = true
  }
  for (const [key, field, min] of [['cd', 'day', 0], ['ck', 'km', 0], ['cv', 'speed', 1]]) {
    const v = Number(q.get(key))
    if (q.has(key) && Number.isFinite(v) && v >= min) state.model[field] = v
  }

  initMap()
  const reset = () => {
    state.manual = false
    state.t = 1
  }
  $('borough').addEventListener('change', () => { reset(); loadArea() })
  $('scenario').addEventListener('change', () => { reset(); loadArea() })
  $('deadline-pills').addEventListener('click', (e) => {
    const b = e.target.closest('button')
    if (!b) return
    state.deadline = Number(b.dataset.h)
    reset()
    refresh()
  })
  const city = $('city')
  city.addEventListener('click', (e) => {
    const b = e.target.closest('button.row')
    if (b) openBorough(b.dataset.b)
  })
  city.addEventListener('mouseover', (e) => {
    const b = e.target.closest('button.row')
    if (b) highlight(b.dataset.b, true)
  })
  city.addEventListener('mouseout', (e) => {
    const b = e.target.closest('button.row')
    if (b) highlight(b.dataset.b, false)
  })
  $('fleet').addEventListener('click', (e) => {
    const b = e.target.closest('button.row')
    if (!b) return
    state.k = Number(b.dataset.k)
    state.manual = true
    state.t = 1
    render()
  })
  $('algorithm').addEventListener('change', () => {
    if (state.mode === 'city') {
      state.cityAlgo = $('algorithm').value
      renderCity()
      return
    }
    state.algo = $('algorithm').value
    state.manual = true
    state.t = 1
    render()
  })
  for (const id of ['c-day', 'c-km', 'c-speed']) {
    $(id).addEventListener('change', () => {
      state.model = { day: number('c-day', state.model.day, 0), km: number('c-km', state.model.km, 0), speed: number('c-speed', state.model.speed, 1) }
      reset()
      refresh()
    })
  }
  $('c-reset').addEventListener('click', () => {
    state.model = defaultModel()
    reset()
    refresh()
  })
  if (q.has('cd') || q.has('ck') || q.has('cv')) $('costs').open = true
  $('play').addEventListener('click', play)
  $('time').addEventListener('input', () => {
    if (state.playing) play()
    drawAt(Number($('time').value) / 1000)
  })
  addEventListener('resize', () => {
    if (state.mode === 'city' && cityLayer) {
      renderCity()
      return
    }
    if (!state.data || !outline) return
    renderFleet()
    map.invalidateSize()
    map.fitBounds(outline.getBounds(), { padding: [24, 24], animate: false })
  })
  await loadArea()
}

main().catch((e) => {
  $('headline').textContent = 'The page could not start'
  $('verdict').textContent = e.message
})
