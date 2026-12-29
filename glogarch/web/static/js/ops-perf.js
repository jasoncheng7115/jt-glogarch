/* jt-glogarch — Cluster Ops, "Performance" tab (1.46): the way of a message through Graylog with live
   figures, what limits it, what to do about it, and the trend. Reads only. The sentences (findings,
   stage names) come from the server in the page's language; labels of the page itself are here. */
'use strict';

const PERF_HOURS = [1, 6, 24, 72, 168];
const _perf = {data: null, node: '', stage: '', hours: 24, busy: false, timer: null, job: null, seq: 0};

function _perfOpen() {
    const b = document.getElementById('ops-pane-perf');
    return !!b && !b.classList.contains('is-hidden');
}

function perfShown() {
    if (!_perf.data) document.getElementById('ops-pane-perf').innerHTML = `<div class="card mb15"><span class="spinner-text">${esc(t('loading'))}</span></div>`;
    perfLoad();
}

function perfServerChanged() {
    _perf.data = null;
    _perf.node = _perf.stage = '';
    if (_perfOpen()) perfShown();
}

async function perfLoad() {
    clearTimeout(_perf.timer);
    const seq = ++_perf.seq;
    const d = await fetchJSON(`${API}/ops/perf?${new URLSearchParams({server: _ops.server, lang: getLang(), hours: String(_perf.hours)})}`);
    if (seq !== _perf.seq) return;          // another server, language or period was chosen meanwhile
    if (!d || d.error && !d.nodes) {
        document.getElementById('ops-pane-perf').innerHTML = `<div class="card mb15"><span class="pk-err">${esc((d && d.error) || t('perf_no_answer'))}</span></div>`;
    } else {
        _perf.data = d;
        perfRender();
    }
    _perf.timer = setTimeout(_perfTick, d && d.running ? 3000 : Math.max(15, (d && d.interval) || 60) * 1000);   // running: its button waits for the end
}

function _perfTick() {
    if (_perfOpen() && !document.hidden) perfLoad();
    else _perf.timer = setTimeout(_perfTick, 15000);
}

// ---------------------------------------------------------------- overview and settings (used by ops.js)

function _perfTodo(p) {
    const f = (p || {}).findings || [];
    const bad = f.filter(x => x.level === 'bad'), warn = f.filter(x => x.level === 'warn');
    _opsBadge('ops-badge-perf', bad.length);
    const out = [];
    if (p && p.error) out.push(['near', t('perf_td_error').replace('{e}', p.error.error || ''), 'perf']);
    // one line per machine: several findings of one machine are read together on the tab
    new Map(bad.map(x => [x.host, x])).forEach((x, h) => out.push(['over', t('perf_td_bad').replace('{h}', h || 'OpenSearch')
        .replace('{s}', t('perf_stage_' + (bad.find(y => y.host === h).stage || 'os'))), 'perf']));
    if (!bad.length && warn.length) out.push(['info', t('perf_td_warn').replace('{n}', formatNumber(warn.length)), 'perf']);
    return out;
}

function perfSettings(c) {
    const num = (id, key, v, lo, hi) => `<label>${esc(t(key))} <input type="number" id="${id}" min="${lo}" max="${hi}" value="${esc(String(v))}"></label>`;
    return `<h4 class="perf-set-h">${esc(t('perf_set_title'))}</h4>
          <label class="sec-chk"><input type="checkbox" id="perf-enabled" ${c.perf_enabled ? 'checked' : ''}> ${esc(t('perf_set_enabled'))}</label>
          ${num('perf-interval', 'perf_set_interval', c.perf_interval_seconds, 15, 3600)}
          ${num('perf-days', 'perf_set_days', c.perf_days, 1, 90)}
          <label class="sec-chk"><input type="checkbox" id="perf-notify" ${c.perf_notify ? 'checked' : ''}> ${esc(t('perf_set_notify'))}</label>
          ${num('perf-minutes', 'perf_set_minutes', c.perf_minutes, 1, 1440)}`;
}

function perfSettingsBody(num) {
    const on = id => document.getElementById(id).checked;
    return {perf_enabled: on('perf-enabled'), perf_interval_seconds: num('perf-interval'), perf_notify: on('perf-notify'),
        perf_minutes: num('perf-minutes'), perf_days: num('perf-days')};
}

// ---------------------------------------------------------------- the page

const _perfVal = (v, unit) => v === null || v === undefined ? '—' : `${formatNumber(Math.round(v * 10) / 10)}${unit || ''}`;

function _perfNode() {
    const ns = _perf.data.nodes;
    return ns.find(n => n.id === _perf.node) || ns.find(n => n.bottleneck) || ns[0];
}

function perfPickNode(id) { _perf.node = id; perfRender(); }
function perfPickStage(id) { _perf.stage = _perf.stage === id ? '' : id; perfRender(); }
function perfHours(v) { _perf.hours = parseInt((v && v.target) ? v.target.value : v, 10) || 24; perfLoad(); }

function perfRender() {
    const el = document.getElementById('ops-pane-perf'), d = _perf.data;
    if (!el || !d) return;
    const y = window.scrollY;
    if (!d.nodes.length) {
        el.innerHTML = `<div class="card mb15"><h3>${icon('dashboard', 18)} ${esc(t('perf_title'))}</h3>
            <p class="text-muted">${esc(t(d.enabled ? 'perf_none_yet' : 'perf_off'))}</p>
            ${d.error ? `<p class="pk-err">${esc(trSrv(d.error.error || ''))}</p>` : ''}
            <div class="u048"><button type="button" class="btn-primary btn-sm" id="perf-check" data-act="perfCheck" ${_perf.busy ? 'disabled' : ''}>${icon('play', 14)} ${esc(t('perf_check'))}</button>
            <span id="perf-msg">${_perf.busy ? `<span class="spinner-text">${esc(t('perf_checking'))}</span>` : ''}</span></div></div>`;
        return;
    }
    const n = _perfNode();
    el.innerHTML = _perfHead(d, n) + _perfFindings(d) + _perfState(d, n) + _perfTrend(d) + _perfPast(d);
    _perfCharts(n);
    initCustomSelects();
    window.scrollTo(0, y);
}

function _perfHead(d, n) {
    const bad = d.findings.filter(f => f.level === 'bad'), warn = d.findings.filter(f => f.level === 'warn');
    const top = bad[0] || warn[0], lv = bad.length ? 'bad' : warn.length ? 'warn' : 'ok';
    const verdict = top ? `${esc(top.title)}${top.host ? ` <span class="text-muted">${esc(top.host)}</span>` : ''}` : esc(t('perf_all_ok'));
    const nodes = d.nodes.length < 2 ? '' : `<div class="perf-nodes" role="group" aria-label="${esc(t('perf_node'))}">${d.nodes.map(x =>
        `<button type="button" class="perf-pill ${x.id === n.id ? 'active' : ''}" data-act="perfPickNode" data-args="${esc(JSON.stringify([x.id]))}">
          <span class="perf-dot perf-${_perfWorst(x)}"></span>${esc(x.host)}</button>`).join('')}</div>`;
    return `<div class="card mb15">
        <div class="perf-top"><div class="perf-verdict perf-${lv}">${icon(lv === 'ok' ? 'check' : 'warning', 20)} <span>${verdict}</span></div>
          <div class="perf-btns">
            <button type="button" class="btn-primary btn-sm" id="perf-check" data-act="perfCheck" ${_perf.busy || d.running ? 'disabled' : ''}>${icon('play', 14)} ${esc(t('perf_check'))}</button>
            ${d.ai ? `<button type="button" class="btn-secondary btn-sm" id="perf-ai" data-act="perfExplain" ${_perf.job ? 'disabled' : ''}>${icon('chat', 14)} ${esc(t('perf_ai'))}</button>` : ''}
            <button type="button" class="btn-secondary btn-sm" id="perf-pdf" data-act="perfPdf">${icon('download', 14)} ${esc(t('perf_pdf'))}</button></div></div>
        <div class="text-muted fs-085 perf-sampled">${esc(t('perf_sampled').replace('{t}', formatDT(new Date(d.at * 1000).toISOString())))}${d.enabled
            ? esc(t('perf_every').replace('{n}', formatNumber(d.interval))) : ' ' + esc(t('perf_off'))} <span id="perf-msg"></span></div>
        ${d.error ? `<p class="pk-err fs-085">${esc(t('perf_td_error').replace('{e}', trSrv(d.error.error || '')))}</p>` : ''}
        ${nodes}${_perfFlow(n)}</div>`;
}

function _perfWorst(n) {
    const v = Object.values(n.stages || {});
    return v.includes('bad') ? 'bad' : v.includes('warn') ? 'warn' : v.every(x => x === 'none') ? 'none' : 'ok';
}

const PERF_ICON = {input: 'server', ib: 'dashboard', journal: 'disk', pb: 'settings', ob: 'dashboard', os: 'db'};

function _perfFlow(n) {
    const box = (s, k) => `<button type="button" class="perf-box perf-${s.level} ${s.bottleneck ? 'perf-neck' : ''} ${_perf.stage === s.id ? 'perf-picked' : ''}"
          data-act="perfPickStage" data-args="${esc(JSON.stringify([s.id]))}" aria-expanded="${_perf.stage === s.id}">
        <span class="perf-box-h"><span class="perf-no">${k + 1}</span>${icon(PERF_ICON[s.id], 15)} <b>${esc(s.name)}</b></span>
        <span class="perf-what">${esc(s.what)}</span>
        <span class="perf-num">${esc(s.value)}</span>
        <span class="perf-sub">${esc(s.sub)}</span>
        <span class="perf-lv">${esc(t(s.bottleneck ? 'perf_lv_neck' : 'perf_lv_' + s.level))}</span></button>`;
    const arrow = `<span class="perf-arrow" aria-hidden="true"></span>`;
    const f = n.flow, picked = f.find(s => s.id === _perf.stage);
    return `<div class="perf-flow">
        <span class="perf-dev">${icon('server', 18)}<span>${esc(t('perf_devices'))}</span></span>${arrow}${box(f[0], 0)}${arrow}${box(f[1], 1)}${arrow}${box(f[2], 2)}
        <span class="perf-elbow" aria-hidden="true"><i></i><i></i><i></i></span>
        ${box(f[3], 3)}${arrow}${box(f[4], 4)}${arrow}${box(f[5], 5)}
        <span class="perf-branch"><span class="perf-branch-line" aria-hidden="true"></span><span class="perf-branch-box">${esc(t('perf_outputs'))}</span></span>
      </div>
      ${picked ? `<div class="perf-detail"><b>${esc(picked.name)}</b> ${esc(t('perf_about_' + picked.id))}</div>` : `<p class="text-muted fs-085 perf-hint">${esc(t('perf_flow_hint'))}</p>`}`;
}

// `name` in a sentence from the server is shown as code
function _perfCode(s) {
    return esc(s).split('`').map((p, i) => i % 2 ? `<code>${p}</code>` : p).join('');
}

function _perfFindings(d) {
    if (!d.findings.length) return '';
    return `<div class="card mb15"><h3>${icon('light_bulb', 18)} ${esc(t('perf_findings'))}</h3><div class="perf-finds">${d.findings.map(f => `
        <div class="perf-find perf-${f.level}"><div class="perf-find-h"><span class="perf-chip perf-${f.level}">${esc(t('perf_lv_' + f.level))}</span><b>${esc(f.title)}</b>
            <span class="text-muted fs-085">${esc(f.host || '')}${f.since ? ' · ' + esc(t('perf_since').replace('{t}', formatDT(new Date(f.since * 1000).toISOString()))) : ''}</span></div>
          ${f.evidence.length ? `<div class="perf-evs">${f.evidence.map(x => `<span class="perf-ev">${esc(x)}</span>`).join('')}</div>` : ''}
          <ul>${f.advice.map(x => `<li>${_perfCode(x)}</li>`).join('')}</ul></div>`).join('')}</div>
        <p class="text-muted fs-085">${esc(t('perf_scope'))}</p></div>`;
}

function _perfState(d, n) {
    const gb = v => v === null || v === undefined ? '—' : formatBytes(v);
    const tile = (k, v, sub, lv) => `<div class="perf-tile ${lv ? 'perf-' + lv : ''}"><span class="text-muted fs-085">${esc(k)}</span><b>${esc(v)}</b><span class="text-muted fs-085">${esc(sub || '')}</span></div>`;
    const why = n.unread ? `<p class="text-muted fs-085">${esc(t(n.from_os ? 'perf_from_os' : 'perf_unread'))}</p>` : '';
    const hi = (v, w, b) => v === null || v === undefined ? '' : v >= b ? 'bad' : v >= w ? 'warn' : '';
    const tiles = [tile('CPU', _perfVal(n.cpu, '%'), n.cores ? t('perf_cores').replace('{n}', n.cores) : '', hi(n.cpu, 80, 90)),
        tile(t('perf_t_steal'), _perfVal(n.steal, '%'), t('perf_t_steal_sub'), hi(n.steal, 10, 101)),
        tile(t('perf_t_mem'), _perfVal(n.mem, '%'), gb(n.mem_total), ''),
        tile('swap', gb(n.swap_used), n.swap_total ? '/ ' + gb(n.swap_total) : '', ''),
        tile('JVM heap', _perfVal(n.heap, '%'), gb(n.heap_max), hi(n.heap, 85, 95)),
        tile(t('perf_t_gc'), _perfVal(n.gc, '%'), t('perf_t_gc_sub'), hi(n.gc, 5, 10)),
        tile(t('perf_t_disk'), _perfVal(n.disk, '%'), n.disk_free ? t('perf_t_free').replace('{v}', gb(n.disk_free)) : '', hi(n.disk, 85, 90))].join('');
    const steps = n.steps || [], tops = n.tops || [], max = Math.max(1e-9, ...steps.map(x => x.ms)), top = Math.max(1e-9, ...tops.map(x => x.share));
    const cell = p => `<td class="perf-barcell"><span class="perf-bar"><i data-w="${(p * 100).toFixed(1)}"></i></span></td>`;
    const bar = x => `<tr><td>${esc(x.name)}</td><td class="num">${esc(x.text)}</td>${cell(x.ms / max)}</tr>`;
    // single ones run at very different rates: what counts is the time they take per second, not per call
    const one = x => `<tr><td>${esc(x.name)}</td><td class="num">${esc(x.text)}</td><td class="num">${esc(x.rate)}</td><td class="num">${esc(x.busy)}</td>${cell(x.share / top)}</tr>`;
    const os = !d.os || !d.os.length ? `<p class="text-muted">${esc(t('perf_os_unread'))}</p>` : `<div class="table-wrap"><table class="ops-table"><thead><tr>
          <th>${esc(t('perf_node'))}</th><th class="num">CPU</th><th class="num">heap</th><th class="num">${esc(t('perf_os_io'))}</th><th class="num">${esc(t('perf_os_queue'))}</th><th class="num">${esc(t('perf_t_disk'))}</th><th class="num">${esc(t('perf_os_docs'))}</th><th>${esc(t('ops_col_state'))}</th></tr></thead>
          <tbody>${d.os.map(o => `<tr><td>${esc(o.name)}</td><td class="num">${_perfVal(o.cpu, '%')}</td><td class="num">${_perfVal(o.heap, '%')}</td><td class="num">${_perfVal(o.io, '%')}</td>
            <td class="num">${_perfVal(o.w_queue)}</td><td class="num">${_perfVal(o.disk, '%')}</td><td class="num">${_perfVal(o.docs)}</td>
            <td>${o.reason_text && o.reason_text.length ? `<span class="perf-chip perf-warn">${esc(Array.isArray(o.reason_text) ? o.reason_text.join(' · ') : o.reason_text)}</span>` : esc(t('perf_lv_ok'))}</td></tr>`).join('')}</tbody></table></div>`;
    return `<div class="card mb15"><h3>${icon('server', 18)} ${esc(t('perf_state').replace('{h}', n.host))}</h3><div class="perf-tiles">${tiles}</div>${why}
        ${steps.length ? `<h4>${esc(t('perf_steps'))}</h4><div class="table-wrap"><table class="ops-table perf-steps"><tbody>${steps.map(bar).join('')}</tbody></table></div>
` : ''}
        <h4>${esc(t('perf_tops'))}</h4>${tops.length ? `<div class="table-wrap"><table class="ops-table perf-steps"><thead><tr><th>${esc(t('perf_tops_name'))}</th><th class="num">${esc(t('perf_tops_call'))}</th><th class="num">${esc(t('perf_tops_rate'))}</th><th class="num">${esc(t('perf_tops_busy'))}</th><th class="perf-barcell"></th></tr></thead><tbody>${tops.map(one).join('')}</tbody></table></div>
          <p class="text-muted fs-085">${esc(t('perf_tops_help').replace('{t}', d.tops_at ? formatDT(new Date(d.tops_at * 1000).toISOString()) : '—'))}</p>` : `<p class="text-muted fs-085">${esc(t('perf_steps_help'))}</p>`}
        <h4>${esc(t('perf_os_nodes'))}</h4>${os}</div>`;
}

function _perfPast(d) {
    if (!d.past.length) return '';
    const when = s => esc(formatDT(new Date(s * 1000).toISOString()));
    return `<div class="card mb15"><h3>${icon('clock', 18)} ${esc(t('perf_past'))}</h3><div class="table-wrap"><table class="ops-table"><thead><tr>
        <th>${esc(t('perf_past_what'))}</th><th>${esc(t('perf_node'))}</th><th>${esc(t('perf_past_from'))}</th><th>${esc(t('perf_past_to'))}</th></tr></thead>
        <tbody>${d.past.map(x => `<tr><td>${esc(x.title)}</td><td>${esc(x.host || '')}</td><td>${when(x.since)}</td><td>${when(x.until)}</td></tr>`).join('')}</tbody></table></div></div>`;
}

// ---------------------------------------------------------------- trend charts

function _perfTrend(d) {
    return `<div class="card mb15"><div class="perf-top"><h3>${icon('dashboard', 18)} ${esc(t('perf_trend'))}</h3>
        <div class="perf-hours"><select id="perf-hours" data-act-change="perfHours">${PERF_HOURS.map(h => `<option value="${h}" ${h === _perf.hours ? 'selected' : ''}>${esc(t('perf_h_' + h))}</option>`).join('')}</select></div></div>
        <div class="perf-charts" id="perf-charts"></div></div>`;
}

const PERF_CHART_H = 190;

/* Lines over time at the box's real width (one SVG unit = one pixel). null = no sample: the line has a
 * gap there, and a value alone between two gaps is a dot. */
function perfChart(series, from, step, opt) {
    const W = Math.max(220, Math.round(opt.width || 480)), H = PERF_CHART_H, padL = 46, padR = 8, padT = 8, padB = 22;
    let top = opt.max || 0;
    if (!top) {
        for (const s of series) for (const v of s.data) if (v > top) top = v;
        const mag = Math.pow(10, Math.floor(Math.log10(top || 1)));
        top = ([1, 2, 4, 6, 8, 10].find(m => m * mag >= top) || 10) * mag;
    }
    const n = Math.max(1, ...series.map(s => s.data.length));
    const x = i => padL + (n === 1 ? 0.5 : i / (n - 1)) * (W - padL - padR), y = v => padT + (1 - Math.min(v, top) / top) * (H - padT - padB);
    let out = '';
    for (let k = 0; k <= 4; k++) {
        const v = top * k / 4;
        out += `<line class="ov-grid" x1="${padL}" x2="${W - padR}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"></line>`
            + `<text class="ov-axis" x="${padL - 6}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${esc(perfShort(v))}</text>`;
    }
    const ticks = Math.max(2, Math.min(6, Math.floor(W / 90), n));
    for (let k = 0; k < ticks && n > 1; k++) {
        const i = Math.round(k * (n - 1) / (ticks - 1));
        out += `<text class="ov-axis" x="${x(i).toFixed(1)}" y="${H - 5}" text-anchor="${k === 0 ? 'start' : k === ticks - 1 ? 'end' : 'middle'}">${esc(perfClock(from + (i + 0.5) * step, step * n))}</text>`;
    }
    const skip = new Set(opt.skip || []);          // no sample due yet at that step: the line goes on
    series.forEach((s, c) => {
        let run = [];
        const flush = () => {
            if (run.length === 1) out += `<circle class="perf-s${c + 1}" cx="${run[0][0]}" cy="${run[0][1]}" r="2.5"></circle>`;
            else if (run.length) out += `<polyline class="perf-s${c + 1}" points="${run.map(p => p.join(',')).join(' ')}"></polyline>`;
            run = [];
        };
        s.data.forEach((v, i) => { if (v === null || v === undefined) { if (!skip.has(i)) flush(); } else run.push([x(i).toFixed(1), y(v).toFixed(1)]); });
        flush();
    });
    return `<svg class="perf-svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opt.title || '')}">${out}<line class="perf-cross" x1="0" x2="0" y1="${padT}" y2="${H - padB}" visibility="hidden"></line></svg>`;
}

// 1,250,000 -> 1.3M: an axis label has room for about six characters
function perfShort(v) {
    for (const [d, u] of [[1e12, 'T'], [1e9, 'G'], [1e6, 'M'], [1e3, 'k']]) if (v >= d) return `${Math.round(v / d * 10) / 10}${u}`;
    return String(Math.round(v * 100) / 100);
}

function perfClock(sec, span) {
    const d = new Date(sec * 1000), p = v => String(v).padStart(2, '0');
    const hm = `${p(d.getHours())}:${p(d.getMinutes())}`;
    return span > 86400 * 1.05 ? `${p(d.getMonth() + 1)}-${p(d.getDate())} ${hm}` : hm;
}

function _perfCharts(n) {
    const box = document.getElementById('perf-charts'), tr = _perf.data.trend;
    if (!box) return;
    const s = ((tr.nodes.find(x => x.id === n.id) || {}).s) || {};
    const list = [
        {title: t('perf_c_msgs'), series: [[t('perf_c_in'), s.in], [t('perf_c_out'), s.out]]},
        {title: t('perf_c_buffers'), max: 100, series: [['Input Buffer', s.ib], ['Process Buffer', s.pb], ['Output Buffer', s.ob]]},
        {title: t('perf_c_journal'), series: [[t('perf_c_journal'), s.j_n]]},
        {title: t('perf_c_load'), max: 100, series: [['CPU', s.cpu], ['JVM heap', s.heap], [t('perf_t_mem'), s.mem], [t('perf_t_steal'), s.steal]]},
        ...tr.os.map(o => ({title: `OpenSearch ${o.name} (%)`, max: 100, series: [['CPU', o.s.cpu], ['heap', o.s.heap], [t('perf_os_io'), o.s.io]]})),
    ].map(c => ({...c, series: c.series.filter(x => x[1] && x[1].some(v => v !== null)).map(x => ({label: x[0], data: x[1]}))})).filter(c => c.series.length);
    if (!list.length) { box.innerHTML = `<p class="text-muted">${esc(t('perf_no_trend'))}</p>`; return; }
    box.innerHTML = list.map(c => `<div class="perf-chart"><div class="perf-chart-h"><b>${esc(c.title)}</b>${c.series.length > 1
        ? `<span class="perf-legend">${c.series.map((x, i) => `<span><i class="perf-k${i + 1}"></i>${esc(x.label)}</span>`).join('')}</span>` : ''}</div><div class="perf-plot"></div><div class="perf-tip is-hidden"></div></div>`).join('');
    box.querySelectorAll('.perf-chart').forEach((el, k) => {
        const c = list[k], plot = el.querySelector('.perf-plot'), tip = el.querySelector('.perf-tip');
        plot.innerHTML = perfChart(c.series, tr.from, tr.step, {width: plot.clientWidth, max: c.max, title: c.title, skip: tr.skip});
        const cross = plot.querySelector('.perf-cross');
        plot.onmousemove = ev => {
            const r = plot.getBoundingClientRect(), N = c.series[0].data.length, w = r.width - 54;
            const at = Math.max(0, Math.min(N - 1, Math.round((ev.clientX - r.left - 46) / w * (N - 1))));
            const has = k => c.series.some(x => x.data[k] !== null && x.data[k] !== undefined);
            let i = at;                                         // between two samples: the nearer one
            for (let d = 1; !has(i) && (tr.skip || []).includes(at) && d < N; d++) i = has(at - d) ? at - d : has(at + d) ? at + d : at;
            const px = 46 + (N === 1 ? 0.5 : i / (N - 1)) * w;
            cross.setAttribute('x1', px); cross.setAttribute('x2', px); cross.setAttribute('visibility', 'visible');
            tip.innerHTML = `<div>${esc(perfClock(tr.from + (i + 0.5) * tr.step, 1e9))}</div>` + c.series.map((x, j) =>
                `<div><i class="perf-k${j + 1}"></i>${esc(x.label)} <b>${_perfVal(x.data[i], c.max ? '%' : '')}</b></div>`).join('');
            tip.classList.remove('is-hidden');
            tip.style.left = `${Math.max(0, Math.min(r.width - tip.offsetWidth, px + (px > r.width / 2 ? -tip.offsetWidth - 10 : 10)))}px`;
        };
        plot.onmouseleave = () => { cross.setAttribute('visibility', 'hidden'); tip.classList.add('is-hidden'); };
    });
    document.querySelectorAll('.perf-bar i').forEach(i => { i.style.width = i.dataset.w + '%'; });
}

// ---------------------------------------------------------------- buttons

function _perfMsg(html) { const m = document.getElementById('perf-msg'); if (m) m.innerHTML = html; }

async function perfCheck() {
    if (_perf.busy) return;
    _perf.busy = true;
    document.getElementById('perf-check').disabled = true;
    _perfMsg(`<span class="spinner-text">${esc(t('perf_checking'))}</span>`);
    const r = await fetchJSON(`${API}/ops/perf/check`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({server: _ops.server})});
    _perf.busy = false;
    await perfLoad();
    if (r.error) _perfMsg(`<span class="pk-err">${esc(r.error)}</span>`);
}

async function perfPdf() {
    const b = document.getElementById('perf-pdf');
    b.disabled = true;
    _perfMsg(`<span class="spinner-text">${esc(t('perf_pdf_making'))}</span>`);
    let msg = '';
    try {
        const r = await fetch(`${API}/ops/perf/pdf?${new URLSearchParams({server: _ops.server, lang: getLang(), hours: String(_perf.hours)})}`);
        if (!r.ok) throw new Error(trSrv((await r.json()).error || String(r.status)));
        const name = ((r.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/) || [])[1] || 'graylog-performance.pdf';
        const a = document.createElement('a');
        a.href = URL.createObjectURL(await r.blob());
        a.download = name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } catch (e) {
        msg = `<span class="pk-err">${esc(e.message)}</span>`;
    }
    const b2 = document.getElementById('perf-pdf');       // the page may have been drawn again meanwhile
    if (b2) b2.disabled = false;
    _perfMsg(msg);
}

async function perfExplain() {
    if (_perf.job) return;
    const r = await fetchJSON(`${API}/ops/perf/explain`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({server: _ops.server, lang: getLang()})});
    if (r.error) { _perfMsg(`<span class="pk-err">${esc(r.error)}</span>`); return; }
    _perf.job = r.id;
    document.getElementById('perf-ai').disabled = true;
    _perfExplainPoll();
}

async function _perfExplainPoll() {
    const d = await fetchJSON(`${API}/ops/perf/explain/${encodeURIComponent(_perf.job)}`);
    if (d && !d.error && !d.done) {
        _perfMsg(`<span class="spinner-text">${esc(t('perf_ai_writing').replace('{n}', formatNumber(d.seconds)))}</span>`);
        setTimeout(_perfExplainPoll, 2000);
        return;
    }
    _perf.job = null;
    const b = document.getElementById('perf-ai');
    if (b) b.disabled = false;
    if (d && d.conversation_id) { window.location.href = `/ai-chat?c=${d.conversation_id}`; return; }
    _perfMsg(`<span class="pk-err">${esc((d && d.error) || t('perf_no_answer'))}</span>`);
}

document.addEventListener('langchange', () => { if (_perfOpen()) perfLoad(); });
window.addEventListener('resize', () => { if (_perf.data && _perf.data.nodes.length && _perfOpen()) _perfCharts(_perfNode()); });
