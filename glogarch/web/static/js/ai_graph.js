// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 Jason Cheng (Jason Tools)
// Graphs drawn by jt-glogarch from Graylog data (glogarch/ai/graphs.py), shown under the answer that
// asked for them: network behaviour (who connected to whom) and process trees. Every node is a value
// Graylog returned; the model only asked for the graph. SVG with attributes and classes only (the
// page's CSP blocks style attributes); wheel to zoom, drag to move, click a node for its details.

const _aiGraphs = {};          // "msgIndex-callIndex" -> {graph, call}

function aiGraphsHtml(m, i) {
    const out = [];
    (m.calls || []).forEach((c, k) => {
        const g = c && c.graph;
        if (!g || !Array.isArray(g.nodes) || !g.nodes.length) return;
        const key = `${i}-${k}`;
        _aiGraphs[key] = {graph: g, call: c};
        const kind = g.kind === 'process_tree' ? 'process' : 'network';
        const n = g.nodes.length, e = (g.edges || []).length;
        const sum = t(kind === 'process' ? 'ai_graph_proc_sum' : 'ai_graph_net_sum').replace('{n}', formatNumber(n)).replace('{e}', formatNumber(e));
        out.push(`<section class="ai-graph" data-graph="${esc(key)}">
            <div class="ai-graph-head">${icon(kind === 'process' ? 'task' : 'server', 16)}
                <span class="ai-graph-title">${esc(t(kind === 'process' ? 'ai_graph_proc' : 'ai_graph_net'))}</span>
                <span class="ai-graph-sum">${esc(sum)}${g.truncated ? ` · ${esc(t('ai_graph_cut'))}` : ''}</span>
                <span class="ai-graph-tools">
                    <button type="button" class="btn-secondary btn-sm ai-graph-fit" title="${esc(t('ai_graph_fit'))}">${icon('refresh', 14)}</button>
                    ${c.graylog_url ? `<a class="btn-secondary btn-sm" href="${esc(c.graylog_url)}" target="_blank" rel="noopener">${icon('search', 14)} ${esc(t('ai_call_open'))}</a>` : ''}
                </span></div>
            <div class="ai-graph-body"><svg class="ai-graph-svg" role="img" aria-label="${esc(sum)}"></svg>
                <aside class="ai-graph-panel hidden"></aside></div>
            <div class="ai-graph-foot">${icon('info', 12)}<span>${esc(t(kind === 'process' ? 'ai_graph_proc_note' : 'ai_graph_net_note'))}</span></div>
        </section>`);
    });
    return out.join('');
}

const _SVGNS = 'http://www.w3.org/2000/svg';
function _svgEl(tag, attrs, text) {
    const el = document.createElementNS(_SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v !== undefined && v !== null) el.setAttribute(k, String(v));
    if (text !== undefined) el.textContent = text;
    return el;
}
const _cut = (s, n) => { s = String(s || ''); return s.length > n ? s.slice(0, n - 1) + '…' : s; };

// process tree: left to right, a leaf per row, a parent centred on its children
function _layoutTree(g) {
    const kids = {}, hasParent = new Set();
    (g.edges || []).forEach(([a, b]) => { (kids[a] = kids[a] || []).push(b); hasParent.add(b); });
    const byId = Object.fromEntries(g.nodes.map(n => [n.id, n]));
    const pos = {};
    let row = 0;
    const seen = new Set();
    const place = (id, depth) => {
        if (seen.has(id) || !byId[id]) return null;
        seen.add(id);
        const cs = (kids[id] || []).filter(c => byId[c]).sort((a, b) => String(byId[a].time).localeCompare(String(byId[b].time)));
        const ys = cs.map(c => place(c, depth + 1)).filter(y => y !== null);
        const y = ys.length ? (ys[0] + ys[ys.length - 1]) / 2 : row++;
        pos[id] = {x: depth, y};
        return y;
    };
    g.nodes.filter(n => !hasParent.has(n.id)).sort((a, b) => String(a.time).localeCompare(String(b.time))).forEach(n => place(n.id, 0));
    g.nodes.forEach(n => { if (!pos[n.id]) place(n.id, 0); });
    return {pos, colW: 250, rowH: 46};
}

const NET_MAX_COLS = 8;
// network: columns by how far a node is from where connections start; a cycle falls back to first seen
function _layoutNet(g) {
    const ins = {}, outs = {};
    g.nodes.forEach(n => { ins[n.id] = []; outs[n.id] = []; });
    (g.edges || []).forEach(e => { if (outs[e.from] && ins[e.to] && e.from !== e.to) { outs[e.from].push(e.to); ins[e.to].push(e.from); } });
    // columns by the longest path from where connections start (a node fed by a node of its own column moves
    // one column right); cycles stop after a few rounds, at most NET_MAX_COLS columns (a chain followed 6 hops = 7)
    const col = {};
    g.nodes.forEach(n => { col[n.id] = 0; });
    for (let round = 0; round < NET_MAX_COLS + 1; round++) {
        let moved = false;
        g.nodes.forEach(n => ins[n.id].forEach(u => {
            if (col[u] + 1 > col[n.id] && col[u] + 1 <= NET_MAX_COLS - 1) { col[n.id] = col[u] + 1; moved = true; }
        }));
        if (!moved) break;
    }
    // a pure source with no incoming edge stays left; a node only pointed at from the right keeps its column
    const cols = {};
    g.nodes.forEach(n => (cols[col[n.id]] = cols[col[n.id]] || []).push(n.id));
    const keys = Object.keys(cols).map(Number).sort((a, b) => a - b);
    // first order: busiest first; then sweeps that place each node at the average row of its neighbours
    const deg = id => ins[id].length + outs[id].length;
    keys.forEach(c => cols[c].sort((a, b) => deg(b) - deg(a)));
    const rowOf = {};
    const index = () => keys.forEach(c => cols[c].forEach((id, k) => { rowOf[id] = k - (cols[c].length - 1) / 2; }));
    index();
    const bary = (id, nb) => { const r = nb.map(x => rowOf[x]).filter(v => v !== undefined); return r.length ? r.reduce((s, v) => s + v, 0) / r.length : rowOf[id]; };
    for (let sweep = 0; sweep < 4; sweep++) {
        const order = sweep % 2 ? keys.slice().reverse() : keys;
        order.forEach(c => {
            cols[c].sort((a, b) => bary(a, sweep % 2 ? outs[a] : ins[a]) - bary(b, sweep % 2 ? outs[b] : ins[b]));
            cols[c].forEach((id, k) => { rowOf[id] = k - (cols[c].length - 1) / 2; });
        });
    }
    const tall = Math.max(...keys.map(c => cols[c].length));
    const pos = {};
    keys.forEach((c, ci) => cols[c].forEach((id, k) => { pos[id] = {x: ci, y: k + (tall - cols[c].length) / 2}; }));
    // the lanes: each source with edges to the next column gets its own vertical run
    const lanes = {};
    keys.forEach(c => {
        const srcs = cols[c].filter(id => outs[id].length);
        srcs.forEach((id, k) => { lanes[id] = {k, n: srcs.length}; });
    });
    // a long chain (six hops = seven columns) packs its columns closer, so the whole of it opens readable
    return {pos, colW: keys.length > 5 ? 240 : 320, rowH: 44, lanes};
}

// horizontal, then vertical, then horizontal, with rounded corners (no curves across the page)
function _elbow(x1, y1, x2, y2, mx) {
    const dy = y2 - y1;
    if (Math.abs(dy) < 0.5) return `M${x1},${y1} H${x2}`;
    const s = dy > 0 ? 1 : -1, h1 = mx >= x1 ? 1 : -1, h2 = x2 >= mx ? 1 : -1;
    const r = Math.max(0, Math.min(10, Math.abs(dy) / 2, Math.abs(mx - x1), Math.abs(x2 - mx)));
    return `M${x1},${y1} H${mx - h1 * r} Q${mx},${y1} ${mx},${y1 + s * r} V${y2 - s * r} Q${mx},${y2} ${mx + h2 * r},${y2} H${x2}`;
}

// several horizontal and vertical runs through the given corners, each corner rounded
function _ortho(pts) {
    const q = pts.filter((pt, k) => k === 0 || pt[0] !== pts[k - 1][0] || pt[1] !== pts[k - 1][1]);
    let d = `M${q[0][0]},${q[0][1]}`;
    for (let k = 1; k < q.length - 1; k++) {
        const [ax, ay] = q[k - 1], [bx, by] = q[k], [cx, cy] = q[k + 1];
        const r = Math.max(0, Math.min(10, (Math.abs(bx - ax) + Math.abs(by - ay)) / 2, (Math.abs(cx - bx) + Math.abs(cy - by)) / 2));
        const ux = Math.sign(bx - ax), uy = Math.sign(by - ay), vx = Math.sign(cx - bx), vy = Math.sign(cy - by);
        d += ` L${bx - ux * r},${by - uy * r} Q${bx},${by} ${bx + vx * r},${by + vy * r}`;
    }
    const z = q[q.length - 1];
    return d + ` L${z[0]},${z[1]}`;
}

// a free height for a line crossing the columns between its two ends: the one nearest `want` that no card of
// those columns covers (cards are 32 px high; 4 px kept clear), above or below them all when the gaps are full
function _freeY(cards, want) {
    const clear = y => cards.every(c => Math.abs(y - c) > 20);
    if (clear(want)) return want;
    for (let d = 2; d < 4000; d += 2) {
        if (clear(want - d)) return want - d;
        if (clear(want + d)) return want + d;
    }
    return want;
}

function aiGraphsDraw(root) {
    (root || document).querySelectorAll('section.ai-graph[data-graph]').forEach(sec => {
        const item = _aiGraphs[sec.dataset.graph];
        if (!item || sec.dataset.drawn) return;
        sec.dataset.drawn = '1';
        _drawGraph(sec, item.graph, item.call);
    });
}

function _drawGraph(sec, g, call) {
    const svg = sec.querySelector('svg.ai-graph-svg');
    const proc = g.kind === 'process_tree';
    const L = proc ? _layoutTree(g) : _layoutNet(g);
    const byId = Object.fromEntries(g.nodes.map(n => [n.id, n]));
    const P = id => ({x: 20 + L.pos[id].x * L.colW, y: 24 + L.pos[id].y * L.rowH});
    const nodeW = proc ? 200 : 170;
    const defs = _svgEl('defs');
    ['', '-bad'].forEach(s => {
        const mk = _svgEl('marker', {id: `ai-arrow${s}-${sec.dataset.graph}`, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, markerUnits: 'userSpaceOnUse', orient: 'auto-start-reverse'});
        mk.appendChild(_svgEl('path', {d: 'M0,0 L10,5 L0,10 z', class: 'ai-g-arrow' + (s ? ' ai-g-arrow-bad' : '')}));
        defs.appendChild(mk);
    });
    svg.appendChild(defs);
    const world = _svgEl('g', {class: 'ai-g-world'});
    svg.appendChild(world);
    const maxC = Math.max(1, ...(g.edges || []).map(e => e.count || 1));
    // several connections into one address arrive a few pixels apart (in order of their source's height) and
    // their numbers sit one after the other along the line: in one point the last drawn hid the others
    const arrive = new Map();
    if (!proc) {
        const into = {};
        (g.edges || []).forEach(e => { if (L.pos[e.from] && L.pos[e.to] && L.pos[e.to].x > L.pos[e.from].x) (into[e.to] = into[e.to] || []).push(e); });
        Object.values(into).forEach(list => {
            list.sort((u, v) => P(u.from).y - P(v.from).y);
            const n = list.length, step = n > 1 ? Math.min(8, 24 / (n - 1)) : 0;
            list.forEach((e, k) => arrive.set(e, {dy: (k - (n - 1) / 2) * step, k, n}));
        });
    }
    // edges first, nodes on top
    (g.edges || []).forEach(e => {
        const a = proc ? e[0] : e.from, b = proc ? e[1] : e.to;
        if (!L.pos[a] || !L.pos[b]) return;
        const p = P(a), q = P(b);
        const x1 = p.x + nodeW, y1 = p.y;
        // a connection back to an earlier column goes into the target's right side
        const back = q.x <= p.x;
        const at = arrive.get(e) || {dy: 0, k: 0, n: 1};
        const x2 = back ? q.x + nodeW + 4 : q.x - 4, y2 = q.y + at.dy;
        // the split sits near the children in a tree (one trunk, like a file tree), half way otherwise
        // network: each source's vertical run a few pixels apart, so lines from different sources do not merge
        const ln = (L.lanes || {})[a];
        const gap = Math.max(20, (q.x - p.x - nodeW) - 40);
        const lane = proc || !ln ? 0 : (ln.k - (ln.n - 1) / 2) * Math.min(7, gap / Math.max(1, ln.n));
        const mx = back ? Math.max(x1, x2) + 18 + Math.abs(lane) : (proc ? Math.max(x1 + 14, x2 - 24) : (x1 + x2) / 2 + lane);
        const bad = !proc && e.blocked && e.blocked >= (e.count || 0) / 2;
        const w = proc ? 1.4 : (1 + 3.5 * Math.log(1 + (e.count || 1)) / Math.log(1 + maxC)).toFixed(2);
        // a connection that skips a column: a turn at the middle would run behind that column's cards, so it
        // turns in the gap after its source, crosses the columns between at a height no card covers, and turns
        // again in the gap before its target
        const ca = L.pos[a].x, cb = L.pos[b].x;
        let d = _elbow(x1, y1, x2, y2, mx);
        if (!proc && !back && cb - ca >= 2) {
            const between = g.nodes.filter(n => L.pos[n.id] && L.pos[n.id].x > ca && L.pos[n.id].x < cb).map(n => P(n.id).y);
            const gapW = L.colW - nodeW;
            const m1 = x1 + gapW / 2 + lane, m2 = x2 - gapW / 2 + 4 + lane;
            const cy = _freeY(between, (y1 + y2) / 2 + lane);
            d = _ortho([[x1, y1], [m1, y1], [m1, cy], [m2, cy], [m2, y2], [x2, y2]]);
        }
        const path = _svgEl('path', {d, class: 'ai-g-edge' + (bad ? ' ai-g-edge-bad' : '') + (proc ? ' ai-g-edge-proc' : ''),
            'stroke-width': w, 'marker-end': `url(#ai-arrow${bad ? '-bad' : ''}-${sec.dataset.graph})`, 'data-a': a, 'data-b': b});
        if (!proc) {
            const ports = (e.ports || []).map(x => `${x[0]} (${formatNumber(x[1])})`).join(', ')
                + (e.ports_more ? ` ${t('ai_graph_more_ports').replace('{n}', formatNumber(e.ports_more))}` : '');
            path.appendChild(_svgEl('title', {}, `${e.from} → ${e.to}\n${t('ai_graph_count')}: ${formatNumber(e.count || 0)}${e.blocked ? `\n${t('ai_graph_blocked')}: ${formatNumber(e.blocked)}` : ''}${ports ? `\n${t('ai_graph_ports')}: ${ports}` : ''}${e.first ? `\n${formatDT(e.first)} – ${formatDT(e.last)}` : ''}`));
        }
        world.appendChild(path);
        if (!proc && (e.step || ((e.ports || []).length && (g.edges || []).length <= 30))) {
            // near the target end, where the fanned-out lines are apart
            const shift = at.n > 1 ? (at.k % 3) * 22 : 0;
            const lx = (e.step ? x2 - 16 : x2 - 24) - shift, ly = e.step ? y2 : y2 - 4;
            if (e.step) {
                world.appendChild(_svgEl('circle', {cx: lx, cy: ly, r: 9, class: 'ai-g-step'}));
                world.appendChild(_svgEl('text', {x: lx, y: ly + 3.5, 'text-anchor': 'middle', class: 'ai-g-step-t'}, String(e.step)));
            } else {
                world.appendChild(_svgEl('text', {x: lx, y: ly - 4, 'text-anchor': 'middle', class: 'ai-g-port'},
                    ':' + e.ports[0][0] + (e.ports_more || (e.ports || []).length > 1 ? ` +${formatNumber((e.ports_more || 0) + e.ports.length - 1)}` : '')));
            }
        }
    });
    g.nodes.forEach(n => {
        if (!L.pos[n.id]) return;
        const p = P(n.id);
        const cls = ['ai-g-node'];
        if (proc) { if ((n.flags || []).length) cls.push('ai-g-flag'); if (n.outside) cls.push('ai-g-outside'); }
        else { cls.push(n.zone === 'external' ? 'ai-g-ext' : (n.zone === 'internal' ? 'ai-g-int' : 'ai-g-unk')); if (n.focus) cls.push('ai-g-focus'); if (n.blocked) cls.push('ai-g-hasblock'); }
        const grp = _svgEl('g', {class: cls.join(' '), tabindex: 0, 'data-node': n.id, transform: `translate(${p.x},${p.y})`});
        grp.appendChild(_svgEl('rect', {x: 0, y: -16, width: nodeW, height: 32, rx: 8, class: 'ai-g-box'}));
        grp.appendChild(_svgEl('rect', {x: 0, y: -16, width: 5, height: 32, rx: 2.5, class: 'ai-g-bar'}));
        if (proc) {
            grp.appendChild(_svgEl('text', {x: 13, y: -2, class: 'ai-g-label'}, _cut(n.label, 24)));
            if (n.count > 1) grp.appendChild(_svgEl('text', {x: nodeW - 8, y: -2, 'text-anchor': 'end', class: 'ai-g-count'}, `×${formatNumber(n.count)}`));
            grp.appendChild(_svgEl('text', {x: 13, y: 10, class: 'ai-g-sub'}, _cut(n.cmd || n.image, 32)));
        } else {
            grp.appendChild(_svgEl('text', {x: 13, y: -2, class: 'ai-g-label'}, _cut(n.label, 22)));
            grp.appendChild(_svgEl('text', {x: 13, y: 10, class: 'ai-g-sub'},
                `↗ ${formatNumber(n.out || 0)}   ↘ ${formatNumber(n.in || 0)}` + (n.blocked ? `   ⊘ ${formatNumber(n.blocked)}` : '')));
        }
        grp.appendChild(_svgEl('title', {}, proc ? `${n.image || n.label}\n${n.cmd || ''}` : `${n.id}`));
        world.appendChild(grp);
    });
    // fit, zoom, drag
    const bb = () => { const b = world.getBBox(); return {x: b.x - 20, y: b.y - 20, w: Math.max(200, b.width + 40), h: Math.max(120, b.height + 40)}; };
    // start readable: a network graph that still reads at half size or more opens WHOLE (a chain of six hops
    // must be seen end to end) in a box as tall as the graph; otherwise its top-left part at 90 % and the
    // "fit to view" button. CSSOM height (allowed by the CSP, unlike a style attribute).
    const body = sec.querySelector('.ai-graph-body');
    const start = () => {
        const b = bb(), W = svg.getBoundingClientRect().width || 800;
        if (!proc && W / b.w >= 0.5) {
            const k = Math.min(1, W / b.w);
            body.style.height = `${Math.round(Math.max(200, Math.min(640, b.h * k)))}px`;
            const H = svg.getBoundingClientRect().height || 460;
            const v = {x: b.x, y: b.y, w: W / k, h: H / k};
            v.x = b.x - (v.w - b.w) / 2; v.y = b.y - (v.h - b.h) / 2;
            return v;
        }
        const r = svg.getBoundingClientRect();
        const H = r.height || 460;
        const k = Math.min(W / b.w, H / b.h);
        if (k >= 0.9) return b;
        const v = {x: b.x, y: b.y, w: W / 0.9, h: H / 0.9};
        if (!proc) {
            // open on the address asked about (or the busiest source), not on the top of the first column
            const anchor = g.focus && L.pos[g.focus] ? g.focus
                : g.nodes.slice().sort((x, y) => (y.out || 0) - (x.out || 0))[0].id;
            if (L.pos[anchor]) v.y = Math.max(b.y, Math.min(b.y + b.h - v.h, P(anchor).y - v.h / 2));
        }
        return v;
    };
    let vb = start();
    const apply = () => svg.setAttribute('viewBox', `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
    apply();
    sec.querySelector('.ai-graph-fit').addEventListener('click', () => { vb = bb(); apply(); });
    svg.addEventListener('wheel', ev => {
        ev.preventDefault();
        const r = svg.getBoundingClientRect(), k = ev.deltaY > 0 ? 1.15 : 1 / 1.15;
        const fx = vb.x + (ev.clientX - r.left) / r.width * vb.w, fy = vb.y + (ev.clientY - r.top) / r.height * vb.h;
        vb = {x: fx - (fx - vb.x) * k, y: fy - (fy - vb.y) * k, w: vb.w * k, h: vb.h * k};
        apply();
    }, {passive: false});
    let drag = null;
    svg.addEventListener('pointerdown', ev => { if (ev.target.closest('[data-node]')) return; drag = {x: ev.clientX, y: ev.clientY, vb: {...vb}}; svg.setPointerCapture(ev.pointerId); });
    svg.addEventListener('pointermove', ev => {
        if (!drag) return;
        const r = svg.getBoundingClientRect();
        vb = {...drag.vb, x: drag.vb.x - (ev.clientX - drag.x) / r.width * vb.w, y: drag.vb.y - (ev.clientY - drag.y) / r.height * vb.h};
        apply();
    });
    svg.addEventListener('pointerup', () => { drag = null; });
    const open = id => _graphPanel(sec, g, call, byId[id]);
    svg.querySelectorAll('[data-node]').forEach(el => {
        el.addEventListener('click', () => open(el.dataset.node));
        el.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); open(el.dataset.node); } });
    });
}

// a node's own Graylog search: the step's link with the node added to its query
function _nodeLink(call, q) {
    if (!call.graylog_url || !q) return '';
    try {
        const u = new URL(call.graylog_url);
        const base = u.searchParams.get('q') || '';
        u.searchParams.set('q', base ? `(${base}) AND ${q}` : q);
        return u.toString();
    } catch (e) { return ''; }
}
const _gq = v => '"' + String(v).replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"';

function _graphPanel(sec, g, call, n) {
    const panel = sec.querySelector('.ai-graph-panel');
    if (!n) { panel.classList.add('hidden'); return; }
    sec.querySelectorAll('[data-node].ai-g-sel').forEach(x => x.classList.remove('ai-g-sel'));
    // the selected node's own lines stand out, the rest fade
    sec.querySelectorAll('path.ai-g-edge').forEach(p => {
        const mine = p.getAttribute('data-a') === n.id || p.getAttribute('data-b') === n.id;
        p.classList.toggle('ai-g-hot', mine);
        p.classList.toggle('ai-g-dim', !mine);
    });
    const el = [...sec.querySelectorAll('[data-node]')].find(x => x.dataset.node === n.id);
    if (el) el.classList.add('ai-g-sel');
    const f = g.fields || {};
    const row = (k, v, code) => v || v === 0 ? `<dt>${esc(t(k))}</dt><dd>${code ? `<code>${esc(String(v))}</code>` : esc(String(v))}</dd>` : '';
    let body = '', q = '';
    if (g.kind === 'process_tree') {
        body = row('ai_graph_image', n.image, true) + row('ai_graph_cmd', n.cmd, true) + row('ai_graph_user', n.user) + row('ai_graph_host', n.host)
            + row('ai_graph_time', n.time ? formatDT(n.time) : '') + row('ai_graph_pid', n.pid) + row('ai_graph_hash', n.hash, true)
            + (n.count > 1 ? row('ai_graph_times', formatNumber(n.count)) : '')
            + (n.outside ? `<dt></dt><dd class="text-muted">${esc(t('ai_graph_outside'))}</dd>` : '')
            + ((n.flags || []).length ? `<dt>${esc(t('ai_graph_flags'))}</dt><dd class="ai-g-flags">${n.flags.map(x => `<span class="sec-sev sec-sev-medium">${esc(x)}</span>`).join(' ')}</dd>` : '');
        if (!n.outside && f.guid && /^\{?[0-9A-Fa-f-]{20,}\}?$/.test(n.id)) q = `${f.guid}:${_gq(n.id)}`;
        else if (f.image && n.image) q = `${f.image}:${_gq(n.image)}` + (n.host ? ` AND source:${_gq(n.host)}` : '');
    } else {
        const es = (g.edges || []).filter(e => e.from === n.id || e.to === n.id).sort((a, b) => (b.count || 0) - (a.count || 0)).slice(0, 12);
        body = row('ai_graph_addr', n.id, true) + row('ai_graph_zone', n.zone ? t('ai_graph_zone_' + n.zone) : '')
            + row('ai_graph_out', formatNumber(n.out || 0)) + row('ai_graph_in', formatNumber(n.in || 0))
            + (n.blocked ? row('ai_graph_blocked', formatNumber(n.blocked)) : '')
            + `<dt>${esc(t('ai_graph_peers'))}</dt><dd><ul class="ai-g-peers">${es.map(e => `<li>${e.step ? `<b>${e.step}.</b> ` : ''}${e.from === n.id ? '→' : '←'} <code>${esc(e.from === n.id ? e.to : e.from)}</code> ${esc(formatNumber(e.count || 0))}${(e.ports || []).length ? ` <span class="text-muted">:${esc(e.ports.map(p => p[0]).join(', :'))}${e.ports_more ? ' ' + esc(t('ai_graph_more_ports').replace('{n}', formatNumber(e.ports_more))) : ''}</span>` : ''}${e.blocked ? ` <span class="ai-g-blk">${esc(t('ai_graph_blocked'))} ${esc(formatNumber(e.blocked))}</span>` : ''}</li>`).join('')}</ul></dd>`;
        if (f.source && f.destination) q = `(${f.source}:${_gq(n.id)} OR ${f.destination}:${_gq(n.id)})`;
    }
    const link = _nodeLink(call, q);
    panel.innerHTML = `<div class="ai-graph-panel-h"><strong>${esc(_cut(n.label, 40))}</strong>
        <button type="button" class="ai-act ai-graph-close" aria-label="${esc(t('btn_close'))}">${icon('close', 14)}</button></div>
        <dl class="ai-graph-dl">${body}</dl>
        ${link ? `<a class="btn-secondary btn-sm" href="${esc(link)}" target="_blank" rel="noopener">${icon('search', 14)} ${esc(t('ai_call_open'))}</a>` : ''}`;
    panel.classList.remove('hidden');
    panel.querySelector('.ai-graph-close').addEventListener('click', () => {
        panel.classList.add('hidden');
        if (el) el.classList.remove('ai-g-sel');
        sec.querySelectorAll('path.ai-g-edge').forEach(p => p.classList.remove('ai-g-hot', 'ai-g-dim'));
    });
}
