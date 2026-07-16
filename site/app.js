'use strict'

const ALGO = {
  chinese_postman: {
    label: 'Chinese postman',
    color: '#15233b',
    note: 'One closed tour drives every street at least once, adding the shortest possible repeats; it is then cut into equal stretches, one per plow.',
  },
  kmeans_euler: {
    label: 'Districts (k-means)',
    color: '#2563eb',
    note: 'The borough is split into one geographic district per plow, and each district is toured on its own.',
  },
  greedy_uniform: {
    label: 'Greedy',
    color: '#0f766e',
    note: 'At every corner, each plow takes the most urgent unplowed street within reach.',
  },
  greedy_distributed: {
    label: 'Greedy by tier',
    color: '#9333ea',
    note: 'Plows are split between priority tiers (a fifth on the most urgent streets, two fifths on the next) and go greedy within their tier.',
  },
}
const PLOW_COLORS = ['#2563eb', '#c2410c', '#0f766e', '#9333ea', '#b45309', '#be123c', '#0891b2', '#4d7c0f']
const GAP_M = 400 // a route jumps outside the borough rectangle: do not draw a line across

const $ = (id) => document.getElementById(id)
const money = (x) => '$' + Math.round(x).toLocaleString('en-US')
const hours = (x) => (x < 10 ? x.toFixed(1) : Math.round(x)) + ' h'
const pct = (x) => x.toFixed(0) + ' %'

const state = { index: null, data: null, cache: new Map(), map: null, layers: [] }

async function getJSON(path) {
  if (!state.cache.has(path)) state.cache.set(path, fetch(path).then((r) => r.json()))
  return state.cache.get(path)
}

function option(select, value, text) {
  const o = document.createElement('option')
  o.value = value
  o.textContent = text
  select.append(o)
}

function feasible(run) {
  return run.coverage_pct >= 99.9
}

/** The cheapest run, over every method and fleet size, that clears every street by the deadline. */
function answer(data, deadline) {
  let best = null
  let fastest = null
  for (const [algo, byK] of Object.entries(data.runs)) {
    for (const [k, run] of Object.entries(byK)) {
      if (!feasible(run)) continue
      const item = { algo, k: Number(k), run }
      if (!fastest || run.fleet_makespan_hours < fastest.run.fleet_makespan_hours) fastest = item
      if (run.fleet_makespan_hours <= deadline && (!best || run.fleet_total_cost < best.run.fleet_total_cost)) best = item
    }
  }
  return { best, fastest }
}

function renderVerdict() {
  const deadline = Number($('deadline').value)
  const { best, fastest } = answer(state.data, deadline)
  const name = state.data.name
  if (best) {
    const runnerUp = Object.entries(state.data.runs)
      .filter(([a]) => a !== best.algo)
      .map(([a, byK]) => ({ a, r: byK[String(best.k)] }))
      .sort((x, y) => x.r.fleet_total_cost - y.r.fleet_total_cost)[0]
    $('verdict').innerHTML =
      `To clear every street of ${name} within ${deadline} hours, the cheapest plan is ` +
      `<b>${best.k} plow${best.k > 1 ? 's' : ''} on ${ALGO[best.algo].label} routes</b>: ` +
      `${money(best.run.fleet_total_cost)}, done in ${hours(best.run.fleet_makespan_hours)}. ` +
      (runnerUp ? `The same fleet on ${ALGO[runnerUp.a].label} routes would cost ${money(runnerUp.r.fleet_total_cost)} and take ${hours(runnerUp.r.fleet_makespan_hours)}.` : '')
    setSelection(best.algo, best.k)
  } else {
    $('verdict').innerHTML =
      `No fleet of up to 8 plows clears ${name} within ${deadline} hours. ` +
      `The fastest is <b>${fastest.k} plows on ${ALGO[fastest.algo].label} routes</b>, done in ${hours(fastest.run.fleet_makespan_hours)} for ${money(fastest.run.fleet_total_cost)}.`
    setSelection(fastest.algo, fastest.k)
  }
}

function setSelection(algo, k) {
  $('algorithm').value = algo
  $('plows').value = k
  renderRun()
}

function renderRun() {
  const algo = $('algorithm').value
  const k = Number($('plows').value)
  $('plows-out').textContent = k
  const run = state.data.runs[algo][String(k)]
  const p1Label = { p1: 'Emergency streets clear', p2: 'Major roads clear', p3: 'Transit streets clear' }[state.data.scenario]
  const rows = [
    ['Cost', money(run.fleet_total_cost)],
    ['All streets clear', hours(run.fleet_makespan_hours)],
    [p1Label, run.clearance_p1_hours > 0 ? hours(run.clearance_p1_hours) : 'none in area'],
    ['Distance driven', Math.round(run.fleet_total_distance_km) + ' km'],
    ['Driven without plowing', pct(run.deadhead_ratio_pct)],
    ['Streets covered', pct(run.coverage_pct)],
  ]
  $('figures').innerHTML = rows.map(([t, v]) => `<dt>${t}</dt><dd>${v}</dd>`).join('')
  $('method-note').textContent = ALGO[algo].note
  drawRoutes(run)
  drawChart()
}

function initMap() {
  state.map = L.map('map', { zoomControl: true, scrollWheelZoom: false, preferCanvas: true })
  // No tile layer: the street network itself draws the borough, and nothing depends on a tile service.
  state.map.attributionControl.addAttribution('Streets &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors')
}

function metres(a, b) {
  const dx = (a[0] - b[0]) * 111320 * Math.cos((a[1] * Math.PI) / 180)
  const dy = (a[1] - b[1]) * 110540
  return Math.hypot(dx, dy)
}

function drawNetwork() {
  for (const l of state.layers) l.remove()
  state.layers = []
  const nodes = state.data.nodes
  const base = []
  const urgent = []
  for (const [u, v, p] of state.data.segments) {
    const seg = [[nodes[u][1], nodes[u][0]], [nodes[v][1], nodes[v][0]]]
    ;(p === 1 ? urgent : base).push(seg)
  }
  const net = L.layerGroup([
    L.polyline(base, { color: '#9aa6b5', weight: 1, opacity: 0.7, interactive: false }),
    L.polyline(urgent, { color: '#15233b', weight: 3, opacity: 0.85, interactive: false }),
  ]).addTo(state.map)
  state.layers.push(net)
  const lat = nodes.map((n) => n[1])
  const lon = nodes.map((n) => n[0])
  state.map.fitBounds([[Math.min(...lat), Math.min(...lon)], [Math.max(...lat), Math.max(...lon)]], { padding: [10, 10] })
}

function drawRoutes(run) {
  if (state.routes) state.routes.remove()
  const nodes = state.data.nodes
  const lines = run.paths.map((path, i) => {
    const parts = []
    let current = []
    for (let j = 0; j < path.length; j++) {
      const pt = nodes[path[j]]
      if (current.length && metres(nodes[path[j - 1]], pt) > GAP_M) {
        parts.push(current)
        current = []
      }
      current.push([pt[1], pt[0]])
    }
    if (current.length > 1) parts.push(current)
    return L.polyline(parts, { color: PLOW_COLORS[i % PLOW_COLORS.length], weight: 2.5, opacity: 0.8, interactive: false })
  })
  state.routes = L.layerGroup(lines).addTo(state.map)
  const urgent = { p1: 'streets near fire stations and police posts', p2: 'major roads', p3: 'streets near metro stations' }[state.data.scenario]
  $('map-note').textContent =
    `Thick dark lines: ${urgent}, cleared first. One colour per plow. ` +
    `${state.data.network_km.toFixed(0)} km of streets` +
    (state.data.dropped_km > 0.05 ? ` (${state.data.dropped_km.toFixed(1)} km of stubs cut off by the borough rectangle left out).` : '.')
}

function drawChart() {
  const W = 1100, H = 420, M = { l: 70, r: 24, t: 20, b: 46 }
  const runs = []
  for (const [algo, byK] of Object.entries(state.data.runs))
    for (const [k, r] of Object.entries(byK)) if (feasible(r)) runs.push({ algo, k: Number(k), r })
  const xMax = Math.max(...runs.map((d) => d.r.fleet_makespan_hours)) * 1.05
  const yMin = 0
  const yMax = Math.max(...runs.map((d) => d.r.fleet_total_cost)) * 1.08
  const x = (v) => M.l + (v / xMax) * (W - M.l - M.r)
  const y = (v) => H - M.b - ((v - yMin) / (yMax - yMin)) * (H - M.t - M.b)
  const deadline = Number($('deadline').value)
  const selAlgo = $('algorithm').value
  const selK = Number($('plows').value)
  const nice = (max, n) => {
    const step = Math.pow(10, Math.floor(Math.log10(max / n)))
    const m = [1, 2, 5, 10].find((s) => max / (s * step) <= n) * step
    return Array.from({ length: Math.floor(max / m) + 1 }, (_, i) => i * m)
  }
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Cost against time to clear every street, by routing method and fleet size">`
  if (deadline < xMax) svg += `<rect x="${x(deadline)}" y="${M.t}" width="${x(xMax) - x(deadline)}" height="${H - M.t - M.b}" fill="var(--past)"/>`
  for (const t of nice(xMax, 8)) svg += `<line x1="${x(t)}" x2="${x(t)}" y1="${M.t}" y2="${H - M.b}" stroke="#e5e9ee"/><text class="chart-axis" x="${x(t)}" y="${H - M.b + 18}" text-anchor="middle">${t} h</text>`
  for (const c of nice(yMax, 6)) svg += `<line x1="${M.l}" x2="${W - M.r}" y1="${y(c)}" y2="${y(c)}" stroke="#e5e9ee"/><text class="chart-axis" x="${M.l - 10}" y="${y(c) + 4}" text-anchor="end">${money(c)}</text>`
  svg += `<text class="chart-axis" x="${(M.l + W - M.r) / 2}" y="${H - 8}" text-anchor="middle">Hours until every street is clear</text>`
  if (deadline < xMax) svg += `<text class="chart-label" x="${x(deadline) + 6}" y="${M.t + 16}" fill="#8592a3">past ${deadline} h</text>`
  for (const algo of Object.keys(ALGO)) {
    const pts = runs.filter((d) => d.algo === algo).sort((a, b) => a.k - b.k)
    if (!pts.length) continue
    svg += `<polyline fill="none" stroke="${ALGO[algo].color}" stroke-width="${algo === selAlgo ? 2.5 : 1.5}" opacity="${algo === selAlgo ? 1 : 0.55}" points="${pts.map((d) => `${x(d.r.fleet_makespan_hours)},${y(d.r.fleet_total_cost)}`).join(' ')}"/>`
    for (const d of pts) {
      const sel = algo === selAlgo && d.k === selK
      svg += `<circle cx="${x(d.r.fleet_makespan_hours)}" cy="${y(d.r.fleet_total_cost)}" r="${sel ? 7 : 3.5}" fill="${sel ? '#fff' : ALGO[algo].color}" stroke="${ALGO[algo].color}" stroke-width="${sel ? 3 : 0}"><title>${ALGO[algo].label}, ${d.k} plow${d.k > 1 ? 's' : ''}: ${money(d.r.fleet_total_cost)}, ${hours(d.r.fleet_makespan_hours)}</title></circle>`
      if (algo === 'chinese_postman') svg += `<text class="chart-axis" x="${x(d.r.fleet_makespan_hours) + 6}" y="${y(d.r.fleet_total_cost) - 7}">${d.k}</text>`
    }
  }
  svg += '</svg>'
  const legend = Object.entries(ALGO).map(([, a]) => `<span style="--c:${a.color}">${a.label}</span>`).join('')
  $('chart').innerHTML = svg + `<div class="legend">${legend}<span style="--c:transparent">numbers: plows, on the Chinese postman line</span></div>`
}

async function loadArea() {
  const b = $('borough').value
  const s = $('scenario').value
  $('verdict').textContent = 'Loading the street network…'
  state.data = await getJSON(`data/${b}_${s}.json`)
  drawNetwork()
  renderVerdict()
  const params = new URLSearchParams({ b, s, d: $('deadline').value })
  history.replaceState(null, '', '?' + params)
}

async function main() {
  state.index = await getJSON('data/index.json')
  for (const [k, v] of Object.entries(state.index.boroughs)) option($('borough'), k, v.name)
  for (const [k, v] of Object.entries(state.index.scenarios)) option($('scenario'), k, v)
  for (const [k, v] of Object.entries(ALGO)) option($('algorithm'), k, v.label)
  const q = new URLSearchParams(location.search)
  $('borough').value = q.get('b') || 'verdun'
  $('scenario').value = q.get('s') || 'p2'
  if (q.get('d')) $('deadline').value = q.get('d')
  initMap()
  $('borough').addEventListener('change', loadArea)
  $('scenario').addEventListener('change', loadArea)
  $('deadline').addEventListener('change', () => { renderVerdict(); history.replaceState(null, '', '?' + new URLSearchParams({ b: $('borough').value, s: $('scenario').value, d: $('deadline').value })) })
  $('algorithm').addEventListener('change', renderRun)
  $('plows').addEventListener('input', renderRun)
  await loadArea()
}

main().catch((e) => {
  $('verdict').textContent = 'The data could not be loaded: ' + e.message
})
