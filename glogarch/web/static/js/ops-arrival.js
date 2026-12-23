/* jt-glogarch — Graylog Ops: a log that was sent does not show in Search (1.43).
   Tab 1 watches the counters of Graylog's inputs while the device sends and says where the log stopped.
   Tab 2 opens a temporary port on the jt-glogarch host and shows what the device really sends. */
'use strict';

const _arr = {tab: 'watch', inputs: null, inputsErr: '', input: '', sender: '', watch: null, err: '', running: false, timer: 0,
    port: null, portErr: '', portForm: {port: '5514', minutes: '10', sender: ''}, portTimer: 0, server: null, run: 0};
const ARR_POLL_MS = 2500, ARR_MAX_SEC = 180;
const ARR_STEPS = ['run', 'recv', 'read', 'keep', 'store'];
// the step a verdict stops at (5 = it went all the way)
const ARR_AT = {failed: 0, stopped: 0, starting: 0, nothing: 1, empty: 1, tcp_incomplete: 1, tcp_silent: 1, undecodable: 2,
    dropped: 3, dropped_unknown: 3, paused: 3, processing: 3, backlog: 3, refused: 4, not_found: 4, other_senders: 4, receiving: 5,
    stored_ok: 5, future_zone: 5, future_clock: 5, past_zone: 5, past_clock: 5};
const ARR_WAIT = {nothing: 1, processing: 1, starting: 1, receiving: 1};

function _arrDur(sec, kind) {
    if (kind === 'zone') sec = Math.round(sec / 900) * 900;
    if (sec >= 172800) return t('arr_dur_d').replace('{n}', formatNumber(Math.round(sec / 86400)));
    if (sec >= 3600) return t('arr_dur_h').replace('{n}', String(Math.round(sec / 360) / 10));
    if (sec >= 120) return t('arr_dur_m').replace('{n}', String(Math.round(sec / 60)));
    return t('arr_dur_s').replace('{n}', String(sec));
}

function _arrText(key, v, row) {
    const p = v.params || {};
    const kind = /_zone$/.test(v.code) ? 'zone' : 'clock';
    const vals = {n: p.n === undefined ? '' : formatNumber(p.n), detail: p.detail || '', node: p.node || '', rules: p.rules || '',
        ip: p.ip || '', d: p.sec === undefined ? '' : _arrDur(p.sec, kind),
        to: _arrWhere(row), family: _arrFamily(row)};
    return t(key).replace(/\{(\w+)\}/g, (m, k) => k in vals ? vals[k] : m);
}

function _arrFamily(row) {
    const f = t('arr_i_' + (row.family || 'other'));
    return row.protocol && row.family !== 'beats' ? `${f} ${row.protocol.toUpperCase()}` : f;
}

function _arrWhere(row) {
    const hosts = (row.nodes || []).filter(n => n.state === 'RUNNING').map(n => n.node).join(' / ');
    return row.port ? `${hosts || '?'} · ${(row.protocol || '').toUpperCase()} ${row.port}` : hosts;
}

function _arrLoopback(row) { return /^(127\.|::1$|localhost$)/.test(row.bind || ''); }

async function arrLoadInputs() {
    const server = _ops.server;
    _arr.server = server;
    const d = await fetchJSON(`${API}/ops/arrival/inputs?server=${encodeURIComponent(server)}`);
    if (server !== _ops.server) return;
    _arr.inputs = d.inputs || [];
    _arr.inputsErr = d.error || '';
    if (!_arr.inputs.some(i => i.id === _arr.input)) _arr.input = '';
    _arrRender();
}

function arrTab(name) {
    _arrKeep();
    _arr.tab = name === 'port' ? 'port' : 'watch';
    _arrRender();
    if (_arr.tab === 'port') arrPortRefresh();
}

function _arrKeep() {
    const g = id => { const e = document.getElementById(id); return e ? e.value : null; };
    const s = g('arr-sender'), i = g('arr-input');
    if (s !== null) _arr.sender = s.trim();
    if (i !== null) _arr.input = i;
    const p = g('arr-port'), m = g('arr-minutes'), ps = g('arr-port-sender');
    if (p !== null) _arr.portForm = {port: p.trim(), minutes: m, sender: ps.trim()};
}

function arrInputChange() { _arrKeep(); }

function arrPick(id) {
    _arrKeep();
    _arr.input = id;
    arrStart();
}

async function arrStart() {
    if (_arr.starting) return;
    _arrKeep();
    clearTimeout(_arr.timer);
    const run = ++_arr.run;
    Object.assign(_arr, {watch: null, err: '', running: true, starting: true});
    _arrRender();
    const d = await fetchJSON(`${API}/ops/arrival/start`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({server: _ops.server, input_id: _arr.input, sender: _arr.sender})});
    _arr.starting = false;
    if (run !== _arr.run) { _arrRender(); return; }
    if (d.error) { _arr.err = d.error; _arr.running = false; } else { _arr.watch = d; _arrNext(run); }
    _arrRender();
}

function _arrNext(run) {
    // an input that does not run is known at once; everything else needs the device to send
    if (_arr.watch.done || _arr.watch.elapsed > ARR_MAX_SEC) { _arr.running = false; return; }
    _arr.timer = setTimeout(async () => {
        const d = await fetchJSON(`${API}/ops/arrival/poll?server=${encodeURIComponent(_arr.watch.server)}&id=${encodeURIComponent(_arr.watch.id)}`);
        if (run !== _arr.run) return;
        if (d.error) { _arr.err = d.error; _arr.running = false; } else { _arr.watch = d; _arrNext(run); }
        _arrKeep();
        _arrRender();
    }, ARR_POLL_MS);
}

function arrStop() {
    _arr.run++;
    clearTimeout(_arr.timer);
    _arr.running = false;
    _arrKeep();
    _arrRender();
}

function _arrStepsHtml(row) {
    const v = row.verdict, at = ARR_AT[v.code] ?? 5, c = row.counts;
    const num = {recv: c.incoming || c.bytes ? (c.incoming || 0) : null, read: c.undecodable || null, store: c.refused || null};
    return `<ol class="arr-steps">${ARR_STEPS.map((s, i) => {
        let cls = i < at ? 'ok' : i > at ? 'idle' : ARR_WAIT[v.code] ? 'wait' : 'bad';
        if (at === 5 && s === 'store' && /^(future|past)_/.test(v.code)) cls = 'warn';
        const n = num[s] !== null && num[s] !== undefined && i <= at ? ` <b>${formatNumber(num[s])}</b>` : '';
        const mark = cls === 'ok' ? icon('check', 13) : cls === 'bad' ? icon('close', 13) : cls === 'warn' ? icon('warning', 13) : '';
        return `<li class="arr-step arr-${cls}">${mark}<span>${esc(cls === 'bad' ? t('arr_s_' + v.code) : t('arr_step_' + (cls === 'warn' ? 'offtime' : s)))}${n}</span></li>`;
    }).join('')}</ol>`;
}

function _arrMessages(w) {
    if (!w.messages.length) return '';
    const rows = w.messages.map(m => `<tr><td class="ops-when">${_opsWhen(m.timestamp)}</td>
        <td>${m.offset_kind === 'ok' ? `<span class="ops-chip ops-lv-ok">${esc(t('arr_time_ok'))}</span>`
            : `<span class="ops-chip ops-lv-near">${esc(t(m.offset > 0 ? 'arr_time_ahead' : 'arr_time_behind').replace('{d}', _arrDur(Math.abs(m.offset), m.offset_kind)))}</span>`}</td>
        <td><code>${esc(m.source)}</code><div class="text-muted fs-085">${esc(m.remote_ip)}${w.input_id ? '' : ' · ' + esc(m.input)}</div></td>
        <td class="arr-msg">${esc(m.message)}</td></tr>`).join('');
    return `<h4>${esc(t(w.is_new ? 'arr_new_msgs' : 'arr_recent_msgs'))}</h4>
        <div class="table-wrap"><table class="ops-table"><thead><tr><th>${esc(t('arr_col_time'))}</th><th>${esc(t('arr_col_offset'))}</th>
        <th>${esc(t('arr_col_source'))}</th><th>${esc(t('arr_col_message'))}</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${w.link ? `<a class="btn-sm btn-secondary arr-link" href="${esc(w.link)}" target="_blank" rel="noopener">${icon('search', 13)} ${esc(t('arr_open_graylog'))}</a>` : ''}`;
}

function _arrOne(w) {
    const r = w.rows[0], v = r.verdict;
    const bad = (r.nodes || []).filter(n => n.state !== 'RUNNING');
    const partial = r.running && bad.length ? `<p class="fs-085">${esc(t('arr_partial').replace('{nodes}', bad.map(n => n.node).join(', ')))}</p>` : '';
    const waiting = _arr.running && v.code === 'nothing';
    const cls = /^stored_ok$/.test(v.code) ? 'good' : ARR_WAIT[v.code] ? 'info' : 'warn';
    const over = v.code === 'nothing' && !_arr.running;
    return `${_arrStepsHtml(r)}
        <div class="arr-verdict arr-v-${over ? 'warn' : cls}"><strong>${esc(waiting ? t('arr_send_now').replace('{to}', _arrWhere(r)) : _arrText('arr_v_' + v.code, v, r))}</strong>
        ${waiting ? '' : `<p>${esc(_arrText('arr_a_' + v.code, v, r))}</p>`}${partial}
        ${(r.notes || []).map(n => `<div class="arr-note">${icon('warning', 13)}<span>${esc(_arrText('arr_also_' + n.code, n, r))}</span></div>`).join('')}
        ${_arrLoopback(r) ? `<p>${esc(t('arr_loopback'))}</p>` : ''}
        ${over || v.code === 'undecodable' || v.code === 'tcp_incomplete' ? `<button type="button" class="btn-sm btn-secondary" data-act="arrTab" data-args="${esc(JSON.stringify(['port']))}">${icon('eye', 13)} ${esc(t('arr_go_port'))}</button>` : ''}</div>`;
}

function _arrAll(w) {
    const rank = r => ({failed: 0, undecodable: 1, refused: 1, tcp_incomplete: 2, receiving: 3, stopped: 5, nothing: 6})[r.verdict.code] ?? 3;
    const rows = [...w.rows].sort((a, b) => rank(a) - rank(b));
    return `<div class="table-wrap"><table class="ops-table"><thead><tr><th>${esc(t('arr_input'))}</th><th>${esc(t('arr_col_listens'))}</th>
        <th class="num">${esc(t('arr_col_got'))}</th><th>${esc(t('arr_col_result'))}</th><th></th></tr></thead><tbody>${rows.map(r => {
        const c = r.verdict.code;
        const chip = c === 'nothing' ? 'ops-unknown' : c === 'receiving' || c === 'stored_ok' ? 'ops-lv-ok' : c === 'failed' ? 'ops-lv-over' : 'ops-lv-near';
        return `<tr><td>${esc(r.title)}</td><td class="fs-085">${esc(_arrFamily(r))} ${r.port || ''}</td>
            <td class="num">${formatNumber(r.counts.incoming)}</td>
            <td><span class="ops-chip ${chip}">${esc(t('arr_s_' + c) || c)}</span></td>
            <td class="ops-act"><button type="button" class="btn-sm btn-secondary" data-act="arrPick" data-args="${esc(JSON.stringify([r.id]))}">${icon('search', 13)} ${esc(t('arr_watch_this'))}</button></td></tr>`;
    }).join('')}</tbody></table></div>${w.left_out ? `<p class="text-muted fs-085">${esc(t('arr_left_out').replace('{n}', w.left_out))}</p>` : ''}`;
}

function _arrWatchHtml() {
    const opts = [`<option value="">${esc(t('arr_all_inputs'))}</option>`].concat((_arr.inputs || []).map(i =>
        `<option value="${esc(i.id)}"${i.id === _arr.input ? ' selected' : ''}>${esc(i.title)}${i.port ? ` (${esc((i.protocol || '').toUpperCase())} ${i.port})` : ''}${i.running ? '' : ' · ' + esc(t('arr_not_running'))}</option>`));
    const w = _arr.watch;
    let body = '';
    if (_arr.starting) body = `<p><span class="spinner-text">${esc(t('arr_starting'))}</span></p>`;
    else if (w) {
        body = (_arr.running ? `<p class="arr-live"><span class="spinner-text">${esc(t(w.input_id ? 'arr_watching' : 'arr_watching_all').replace('{n}', w.elapsed))}</span></p>` : '')
            + (w.input_id ? _arrOne(w) : _arrAll(w)) + _arrMessages(w);
    }
    return `<p class="text-muted fs-085">${esc(t('arr_watch_help'))}</p>
      <div class="arr-form">
        <label>${esc(t('arr_input'))}<select id="arr-input" data-act-change="arrInputChange"${_arr.running ? ' disabled' : ''}>${opts.join('')}</select></label>
        <label>${esc(t('arr_sender'))}<input type="text" id="arr-sender" value="${esc(_arr.sender)}" placeholder="192.0.2.10" maxlength="45"${_arr.running ? ' disabled' : ''}></label>
        ${_arr.running && !_arr.starting ? `<button type="button" class="btn-sm btn-secondary" data-act="arrStop">${icon('close', 14)} ${esc(t('arr_stop'))}</button>`
            : `<button type="button" class="btn-sm btn-primary" data-act="arrStart"${_arr.starting ? ' disabled' : ''}>${icon('play', 14)} ${esc(t(w ? 'arr_again' : 'arr_start'))}</button>`}
      </div>
      ${_arr.inputsErr || _arr.err ? `<p class="pk-err">${esc(_arr.err || _arr.inputsErr)}</p>` : ''}<div class="arr-result">${body}</div>`;
}

async function arrPortRefresh() {
    clearTimeout(_arr.portTimer);
    const d = await fetchJSON(`${API}/ops/testport`);
    if (d.error) _arr.portErr = d.error;
    else {
        const changed = !_arr.port || _arr.port.open !== d.open || _arr.port.total !== d.total || _arr.port.ignored !== d.ignored;
        _arr.port = d;
        if (_arr.tab === 'port' && changed) { _arrKeep(); _arrRender(); }
        else { const s = document.getElementById('arr-port-left'); if (s) s.textContent = _arrLeft(d); }
    }
    if (_arr.tab === 'port' && d.open) _arr.portTimer = setTimeout(arrPortRefresh, 2000);
}

function _arrLeft(p) { return t('arr_port_left').replace('{m}', `${Math.floor(p.seconds_left / 60)}:${String(p.seconds_left % 60).padStart(2, '0')}`); }

async function arrPortOpen() {
    _arrKeep();
    _arr.portErr = '';
    const f = _arr.portForm;
    const d = await fetchJSON(`${API}/ops/testport/open`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({port: f.port, minutes: f.minutes, sender: f.sender})});
    if (d.error) _arr.portErr = d.error; else _arr.port = d;
    _arrRender();
    arrPortRefresh();
}

async function arrPortClose() {
    const d = await fetchJSON(`${API}/ops/testport/close`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'});
    if (d.error) _arr.portErr = d.error; else _arr.port = d;
    clearTimeout(_arr.portTimer);
    _arrRender();
}

function _arrPacket(p) {
    const notes = (p.notes || []).map(n => t('arr_n_' + n));
    if (p.offset && p.offset.kind !== 'ok') {
        notes.unshift(t((p.offset.sec > 0 ? 'arr_p_ahead_' : 'arr_p_behind_') + p.offset.kind).replace('{d}', _arrDur(Math.abs(p.offset.sec), p.offset.kind)));
    }
    const use = p.input ? t('arr_use_input').replace('{i}', t('arr_i_' + p.input) + (['beats', 'gelf_http', 'netflow', 'ipfix'].includes(p.input) ? '' : ' ' + p.transport.toUpperCase())) : t('arr_no_input_' + p.format);
    return `<div class="arr-pkt"><div class="arr-pkt-head"><span class="ops-chip ops-unknown">${esc(p.transport.toUpperCase())}</span> <code>${esc(p.ip)}</code>
        <span class="text-muted fs-085">${esc(formatDT(p.at))} · ${esc(t('arr_bytes').replace('{n}', formatNumber(p.size)))}${p.cut ? ' · ' + esc(t('arr_cut')) : ''}</span></div>
        <div><strong>${esc(t('arr_f_' + p.format))}</strong> <span>${esc(use)}</span></div>
        ${notes.map(n => `<div class="arr-note">${icon('warning', 13)}<span>${esc(n)}</span></div>`).join('')}
        ${p.text ? `<pre class="arr-raw">${esc(p.text)}</pre>` : ''}</div>`;
}

function _arrPortHtml() {
    const p = _arr.port || {open: false, packets: []}, f = _arr.portForm;
    const form = p.open ? `<div class="arr-verdict arr-v-info"><strong>${esc(t('arr_port_open').replace('{to}', `${location.hostname} · UDP / TCP ${p.port}`))}</strong>
          <p>${esc(t('arr_port_open_help'))} <span id="arr-port-left">${esc(_arrLeft(p))}</span></p>
          ${p.sender ? `<p class="fs-085">${esc(t('arr_port_only').replace('{ip}', p.sender).replace('{n}', formatNumber(p.ignored)))}</p>` : ''}
          <button type="button" class="btn-sm btn-secondary" data-act="arrPortClose">${icon('close', 14)} ${esc(t('arr_port_close'))}</button></div>`
        : `<div class="arr-form"><label>${esc(t('arr_port'))}<input type="number" id="arr-port" min="1024" max="65535" value="${esc(f.port)}"></label>
          <label>${esc(t('arr_minutes'))}<input type="number" id="arr-minutes" min="1" max="30" value="${esc(f.minutes)}"></label>
          <label>${esc(t('arr_sender'))}<input type="text" id="arr-port-sender" value="${esc(f.sender)}" placeholder="192.0.2.10" maxlength="45"></label>
          <button type="button" class="btn-sm btn-primary" data-act="arrPortOpen">${icon('play', 14)} ${esc(t('arr_port_start'))}</button></div>`;
    return `<p class="text-muted fs-085">${esc(t('arr_port_help'))}</p>${form}
      ${_arr.portErr ? `<p class="pk-err">${esc(_arr.portErr)}</p>` : ''}
      ${p.packets.length ? `<h4>${esc(t('arr_packets').replace('{n}', formatNumber(p.total)).replace('{k}', p.packets.length))}</h4>${p.packets.map(_arrPacket).join('')}`
        : p.open ? `<p class="text-muted">${esc(t('arr_port_empty'))}</p>` : p.port ? `<p class="text-muted">${esc(t('arr_port_none'))}</p>` : ''}`;
}

function _arrRender() {
    const el = document.getElementById('ops-arrival');
    if (!el) return;
    const focus = document.activeElement && el.contains(document.activeElement) ? document.activeElement.id : '';
    const tab = (k, ic) => `<button type="button" class="arch-tab${_arr.tab === k ? ' active' : ''}" data-act="arrTab" data-args="${esc(JSON.stringify([k]))}">${icon(ic, 15)} ${esc(t('arr_tab_' + k))}</button>`;
    el.innerHTML = `<div class="card mb15"><h3>${icon('search', 18)} ${esc(t('arr_title'))}</h3>
        <div class="arch-tabs">${tab('watch', 'server')}${tab('port', 'eye')}</div>
        ${_arr.tab === 'port' ? _arrPortHtml() : _arrWatchHtml()}</div>`;
    initCustomSelects();
    const again = focus && document.getElementById(focus);
    if (again) again.focus();
}

function arrServerChanged() {
    if (_arr.server === _ops.server) return;
    _arr.run++;
    clearTimeout(_arr.timer);
    Object.assign(_arr, {watch: null, err: '', running: false, starting: false, input: '', inputs: null, server: _ops.server});
    _arrRender();
    arrLoadInputs();
}

document.addEventListener('langchange', () => { if (_arr.server !== null) { _arrKeep(); _arrRender(); } });
