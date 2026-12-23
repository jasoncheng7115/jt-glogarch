/* jt-glogarch — Graylog Ops: the text and the sender of refused messages (1.44).
   A capture agent on each Graylog host finds the packets; this panel installs and lists the agents, shows
   what they found and sends it into the jt_failures index set. */
'use strict';

const _cap = {server: null, data: null, err: '', msg: '', open: '', url: '', cmd: '', busy: false, all: false, timer: 0,
    text: {}, inputs: null, host: '', target: ''};
const CAP_POLL_MS = 10000, CAP_SHOWN = 5;

function _capPost(path, body) {
    return fetchJSON(`${API}${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({server: _cap.server, ...body})});
}

function capServerChanged() {
    if (_cap.server === _ops.server) return;
    Object.assign(_cap, {server: _ops.server, data: null, err: '', msg: '', open: '', cmd: '', all: false, text: {}, inputs: null, target: '', host: ''});
    capLoad();
}

async function capLoad() {
    clearTimeout(_cap.timer);
    const server = _cap.server;
    if (!server || !document.getElementById('ops-capture')) return;
    const d = await fetchJSON(`${API}/ops/capture?server=${encodeURIComponent(server)}`);
    if (server !== _cap.server) return;
    const was = JSON.stringify(_cap.data);
    if (d.error && !d.agents) _cap.err = d.error;
    else {
        if (_cap.data && d.agents.length > _cap.data.agents.length) { _cap.open = ''; _cap.cmd = ''; }
        _cap.data = d;
        _cap.err = '';
    }
    if (JSON.stringify(_cap.data) !== was || _cap.err) _capRender();
    // an agent that is being installed, or one that is here, can change the lists at any time
    if (_cap.cmd || (_cap.data && _cap.data.agents.length)) {
        clearTimeout(_cap.timer);
        _cap.timer = setTimeout(_capTick, CAP_POLL_MS);
    }
}

function _capTick() {
    const el = document.getElementById('ops-capture-setup');
    // drawing the card again would close a list the user has open
    if (document.hidden || !el || el.querySelector('.custom-select.open')) { _cap.timer = setTimeout(_capTick, CAP_POLL_MS); return; }
    capLoad();
}

function _capKeep() {
    const g = id => { const e = document.getElementById(id); return e ? e.value.trim() : null; };
    const u = g('cap-url'), h = g('cap-host'), i = g('cap-input');
    if (u !== null) _cap.url = u;
    if (h !== null) _cap.host = h;
    if (i !== null) _cap.target = i;
}

function capToggle(name) {
    _capKeep();
    _cap.open = _cap.open === name ? '' : name;
    _cap.msg = '';
    if (name === 'install') { _cap.cmd = ''; if (!_cap.url) _cap.url = location.origin; }
    _capRender();
    if (_cap.open === 'resend' && !_cap.inputs) _capInputs();
}

async function _capInputs() {
    const server = _cap.server;
    const d = await fetchJSON(`${API}/ops/resend/inputs?server=${encodeURIComponent(server)}`);
    if (server !== _cap.server) return;
    _capKeep();
    _cap.inputs = d.inputs || [];
    if (d.error) _cap.msg = d.error;
    if (!_cap.host) _cap.host = ((_cap.data || {}).resend || {}).host || d.host || '';
    if (!_cap.target && _cap.inputs[0]) _cap.target = _cap.inputs[0].id;
    _capRender();
}

async function _capDo(fn) {
    if (_cap.busy) return;
    _capKeep();
    _cap.busy = true;
    _cap.msg = '';
    _capRender();
    try { await fn(); } finally { _cap.busy = false; }
    _capRender();
}

function capCommand() {
    _capDo(async () => {
        const d = await _capPost('/ops/agent/command', {url: _cap.url});
        _cap.cmd = d.command || '';
        _cap.msg = d.error || '';
        clearTimeout(_cap.timer);
        _cap.timer = setTimeout(_capTick, CAP_POLL_MS);
    });
}

function capCopy() { copyText(_cap.cmd); }

function capRemove(id) {
    const a = _cap.data.agents.find(x => x.id === id);
    if (!a) return;
    showConfirm(esc(t('cap_remove')), esc(t('cap_remove_confirm').replace('{h}', a.host)), () => _capDo(async () => {
        const d = await _capPost('/ops/agent/remove', {id});
        _cap.msg = d.error || '';
        await capLoad();
    }));
}

async function capView(id) {
    if (_cap.text[id]) { delete _cap.text[id]; _capRender(); return; }
    const d = await fetchJSON(`${API}/ops/capture/message?server=${encodeURIComponent(_cap.server)}&id=${id}`);
    _capKeep();
    if (d.error) _cap.msg = d.error; else _cap.text[id] = d;
    _capRender();
}

function capSetUp() {
    _capKeep();
    showConfirm(esc(t('cap_rs_setup')), esc(t('cap_rs_confirm')), () => _capDo(_capSetUp));
}

async function _capSetUp() {
    const i = (_cap.inputs || []).find(x => x.id === _cap.target);
    if (!i) return;
    const d = await _capPost('/ops/resend/setup', {host: _cap.host, port: i.port, null_end: i.null_end});
    if (d.need_signin) { _opsOpenSignin(d.error, () => _capDo(_capSetUp)); return; }
    _cap.msg = d.error || '';
    if (!d.error) { _cap.open = ''; await capLoad(); }
}

function capSend(id) { _capSendIds([id]); }

function capSendAll() {
    const ids = _cap.data.rows.filter(r => r.named && (r.state === '' || r.state === 'missing')).map(r => r.id);
    showConfirm(esc(t('cap_send_all')), esc(t('cap_send_confirm').replace('{n}', formatNumber(ids.length))), () => _capSendIds(ids));
}

function _capSendIds(ids) {
    _capDo(async () => {
        const d = await _capPost('/ops/resend/send', {ids});
        _cap.msg = d.error || '';
        await capLoad();
    });
}

function capSaveSettings() {
    const ports = document.getElementById('cap-ports').value.split(/[\s,，、]+/).filter(Boolean).map(Number);
    if (ports.some(p => !Number.isInteger(p) || p < 1 || p > 65535)) { _cap.msg = t('cap_ports_bad'); _capRender(); return; }
    const body = {capture_days: parseInt(document.getElementById('cap-days').value, 10) || 14, capture_ports: ports,
        resend_auto: document.getElementById('cap-auto').checked};
    _capDo(async () => {
        const d = await _capPost('/ops/settings', body);
        if (d.error) { _cap.msg = d.error; return; }
        await capLoad();
        _cap.msg = t('ops_saved');
    });
}

function capShowAll() { _cap.all = !_cap.all; _capRender(); }

function _capBtn(act, ic, key, args, primary) {
    return `<button type="button" class="btn-sm ${primary ? 'btn-primary' : 'btn-secondary'}" data-act="${act}"${args ? ` data-args="${esc(JSON.stringify(args))}"` : ''}${_cap.busy ? ' disabled' : ''}>${icon(ic, 13)} ${esc(t(key))}</button>`;
}

function _capInstallHtml() {
    if (_cap.open !== 'install') return '';
    return `<div class="cap-box"><ol class="cap-steps"><li>${esc(t('cap_in_1'))}
          <div class="arr-form"><label>${esc(t('cap_in_url'))}<input type="text" id="cap-url" value="${esc(_cap.url)}" maxlength="260"></label>${_capBtn('capCommand', 'edit', 'cap_in_make', null, !_cap.cmd)}</div></li>
        <li>${esc(t('cap_in_2'))}${_cap.cmd ? `<pre class="arr-raw cap-cmd">${esc(_cap.cmd)}</pre>${_capBtn('capCopy', 'copy', 'cap_copy', null, true)}
          <p class="text-muted fs-085"><span class="spinner-text">${esc(t('cap_in_wait'))}</span></p>` : ''}</li></ol>
        <p class="text-muted fs-085">${esc(t('cap_in_what'))}</p></div>`;
}

function _capAgentsHtml(d) {
    if (!d.agents.length) return '';
    return `<div class="table-wrap"><table class="ops-table"><thead><tr><th>${esc(t('cap_col_host'))}</th><th>${esc(t('ops_col_state'))}</th>
        <th>${esc(t('cap_col_ports'))}</th><th class="num">${esc(t('cap_col_span'))}</th><th class="num">${esc(t('cap_col_mem'))}</th><th class="num">${esc(t('cap_col_lost'))}</th><th></th></tr></thead><tbody>${d.agents.map(a => {
        const chip = a.online ? ['ops-lv-ok', 'cap_online'] : a.seen_at ? ['ops-lv-over', 'cap_offline'] : ['ops-unknown', 'cap_waiting'];
        return `<tr><td>${esc(a.host)}</td><td><span class="ops-chip ${chip[0]}">${esc(t(chip[1]))}</span>
            ${a.error ? `<div class="pk-err fs-085">${esc(a.error)}</div>` : ''}${a.old ? `<div class="text-muted fs-085">${esc(t('cap_old'))}</div>` : ''}
            ${!a.online && a.seen_at ? `<div class="text-muted fs-085">${esc(t('cap_last').replace('{t}', formatDT(new Date(a.seen_at * 1000).toISOString())))}</div>` : ''}</td>
          <td class="cap-ports">${esc((a.ports || []).join(', '))}</td><td class="num">${a.span ? esc(t('arr_dur_m').replace('{n}', formatNumber(Math.round(a.span / 6) / 10))) : ''}</td>
          <td class="num">${a.span ? formatNumber(Math.round((a.bytes || 0) / 104857.6) / 10) + ' MB' : ''}</td><td class="num">${a.span ? `${formatNumber(a.lost || 0)} <span class="text-muted">/ ${formatNumber(a.seen || 0)}</span>` : ''}</td>
          <td class="ops-act">${_capBtn('capRemove', 'trash', 'cap_remove', [a.id])}</td></tr>`;
    }).join('')}</tbody></table></div>
        ${d.blind.length ? `<div class="arr-note">${icon('warning', 13)}<span>${esc(t('cap_blind'))} ${d.blind.map(b => `${esc(b.title)} (${b.port}, ${esc(t('cap_why_' + b.why))})`).join(t('cap_sep'))}</span></div>` : ''}
        ${d.error ? `<p class="pk-err">${esc(t('cap_read_err').replace('{e}', d.error))}</p>` : ''}`;
}

function _capState(r, d) {
    if (r.state === 'arrived') return `<span class="ops-chip ops-lv-ok">${esc(t('cap_st_arrived'))}</span>`;
    if (r.state === 'sent') return `<span class="ops-chip ops-unknown">${esc(t('cap_st_sent'))}</span>`;
    return (r.state === 'missing' ? `<span class="ops-chip ops-lv-near">${esc(t('cap_st_missing'))}</span> ` : '')
        + (d.resend ? _capBtn('capSend', 'send', 'cap_send', [r.id]) : '');
}

function _capRowsHtml(d) {
    if (!d.rows.length) return d.agents.length ? `<p class="text-muted">${esc(t('cap_none'))}</p>` : '';
    const rows = _cap.all ? d.rows : d.rows.slice(0, CAP_SHOWN);
    const left = d.rows.filter(r => r.named && (r.state === '' || r.state === 'missing')).length;
    return `<div class="table-wrap"><table class="ops-table"><thead><tr><th>${esc(t('cap_col_time'))}</th><th>${esc(t('cap_col_sender'))}</th>
        <th>${esc(t('ops_col_field_type'))}</th><th>${esc(t('ops_col_value'))}</th><th>${esc(t('cap_col_sure'))}</th><th></th></tr></thead><tbody>${rows.map(r => {
        const x = _cap.text[r.id];
        return `<tr><td class="ops-when">${_opsWhen(new Date(r.ts * 1000).toISOString())}</td>
            <td><code>${esc(r.src)}</code><div class="text-muted fs-085">${esc(r.proto.toUpperCase())} ${r.port} · ${esc(r.host)}</div></td>
            <td><code>${esc(r.field)}</code><div class="text-muted fs-085">${esc(r.ftype)}</div></td><td class="arr-msg"><code>${esc(r.value)}</code></td>
            <td><span class="ops-chip ${r.named ? 'ops-lv-ok' : 'ops-lv-near'}" title="${esc(t(r.named ? 'cap_sure_help' : 'cap_unsure_help'))}">${esc(t(r.named ? 'cap_sure' : 'cap_unsure'))}</span>
              ${r.total > r.refused ? `<div class="text-muted fs-085">${esc(t('cap_many').replace('{n}', formatNumber(r.total)))}</div>` : ''}</td>
            <td class="ops-act">${_capBtn('capView', x ? 'eye_closed' : 'eye', x ? 'cap_hide' : 'cap_view', [r.id])} ${_capState(r, d)}</td></tr>
            ${x ? `<tr class="cap-text"><td colspan="6"><pre class="arr-raw">${esc(x.text)}</pre>${x.cut ? `<p class="text-muted fs-085">${esc(t('cap_cut').replace('{n}', formatNumber(x.bytes)))}</p>` : ''}</td></tr>` : ''}`;
    }).join('')}</tbody></table></div>
        <div class="u048 cap-under">${d.rows.length > CAP_SHOWN ? _capBtn('capShowAll', _cap.all ? 'collapse' : 'expand', _cap.all ? 'cap_less' : 'cap_more') : ''}
        ${d.resend && left > 1 ? _capBtn('capSendAll', 'send', 'cap_send_all') : ''}
        ${d.search_url ? `<a class="btn-sm btn-secondary arr-link" href="${esc(d.search_url)}" target="_blank" rel="noopener">${icon('search', 13)} ${esc(t('cap_open'))}</a>` : ''}</div>
        ${d.full ? `<p class="text-muted fs-085">${esc(t('cap_full'))}</p>` : ''}`;
}

function _capMissingHtml(d) {
    if (!d.not_found.length) return '';
    return `<h4>${esc(t('cap_missing'))}</h4><p class="text-muted fs-085">${esc(t('cap_missing_help'))}</p>
        <div class="table-wrap"><table class="ops-table"><tbody>${d.not_found.map(r => `<tr><td class="ops-when">${_opsWhen(new Date(r.at * 1000).toISOString())}</td><td><code>${esc(r.field)}</code></td>
        <td class="arr-msg"><code>${esc(r.value)}</code></td><td>${esc(t(r.covered ? 'cap_miss_covered' : 'cap_miss_old'))}</td></tr>`).join('')}</tbody></table></div>`;
}

function _capResendHtml(d) {
    if (!d.agents.length && !d.rows.length) return '';
    const c = d.config;
    let form = '';
    if (_cap.open === 'resend') {
        const list = _cap.inputs;
        form = `<div class="cap-box"><p class="fs-085">${esc(t('cap_rs_what'))}</p>` + (!list ? `<p><span class="spinner-text">${esc(t('ops_checking'))}</span></p>`
            : !list.length ? `<p class="pk-err">${esc(t('cap_rs_noinput'))}</p>`
            : `<div class="arr-form"><label>${esc(t('cap_rs_input'))}<select id="cap-input">${list.map(i => `<option value="${esc(i.id)}"${i.id === _cap.target ? ' selected' : ''}>${esc(i.title)} (TCP ${i.port})</option>`).join('')}</select></label>
              <label>${esc(t('cap_rs_host'))}<input type="text" id="cap-host" value="${esc(_cap.host)}" maxlength="253"></label>${_capBtn('capSetUp', 'check', 'cap_rs_setup', null, true)}</div>`) + '</div>';
    }
    return `<h4>${esc(t('cap_rs_title'))}</h4>
        <p class="fs-085">${esc(d.resend ? t('cap_rs_on').replace('{to}', `${d.resend.host}:${d.resend.port}`) : t('cap_rs_off'))}</p>
        ${_capBtn('capToggle', 'settings', d.resend ? 'cap_rs_change' : 'cap_rs_open', ['resend'])}${form}
        ${d.resend_error ? `<p class="pk-err">${esc(d.resend_error)}</p>` : ''}
        <h4>${esc(t('cap_other_settings'))}</h4>
        <div class="ops-settings"><label>${esc(t('cap_days'))} <input type="number" id="cap-days" min="1" max="365" value="${c.capture_days}"></label>
          <label>${esc(t('cap_ports'))} <input type="text" id="cap-ports" value="${esc(c.capture_ports.join(', '))}" placeholder="1514, 5140"></label>
          <label class="sec-chk"><input type="checkbox" id="cap-auto" ${c.resend_auto ? 'checked' : ''}> ${esc(t('cap_auto'))}</label></div>
        <p class="text-muted fs-085">${esc(t('cap_settings_help'))}</p>
        ${_capBtn('capSaveSettings', 'check', 'btn_save', null, true)}`;
}

function _capRender() {
    const found = document.getElementById('ops-capture'), el = document.getElementById('ops-capture-setup');
    if (!el) return;
    _capKeep();
    const f = document.activeElement, focus = f && el.contains(f) ? f.id : '';
    // settings being typed survive a refresh of the lists
    const typed = {};
    const limitsOpen = !!el.querySelector('.ops-more[open]');
    ['cap-days', 'cap-ports', 'cap-auto'].forEach(id => { const e = document.getElementById(id); if (e && (e.type === 'checkbox' ? e.checked !== e.defaultChecked : e.value !== e.defaultValue)) typed[id] = e; });
    const d = _cap.data;
    const known = d && _cap.msg === t('ops_saved');
    const msg = _cap.msg ? `<p class="${known ? 'cap-ok' : 'pk-err'}">${esc(_cap.msg)}</p>` : '';
    found.innerHTML = `<div class="card mb15"><h3>${icon('eye', 18)} ${esc(t('cap_title'))}</h3>
        ${_cap.err ? `<p class="pk-err">${esc(_cap.err)}</p>` : ''}
        ${d && !known ? msg : ''}
        ${!d ? '' : !d.agents.length ? `<p class="text-muted">${esc(t('cap_need'))}</p><button type="button" class="btn-sm btn-secondary" data-act="opsTab" data-args="${esc(JSON.stringify(['setup']))}">${icon('settings', 13)} ${esc(t('cap_go_setup'))}</button>` : ''}
        ${d ? _capRowsHtml(d) + _capMissingHtml(d) : ''}</div>`;
    el.innerHTML = `<div class="card mb15"><h3>${icon('eye', 18)} ${esc(t('cap_agents'))}</h3>
        ${d && !d.agents.length ? `<p class="text-muted fs-085">${esc(t('cap_help'))}</p>` : ''}
        ${_cap.err ? `<p class="pk-err">${esc(_cap.err)}</p>` : ''}
        ${d ? `${_capAgentsHtml(d)}<div class="cap-under">${_capBtn('capToggle', 'plus', d.agents.length ? 'cap_install_more' : 'cap_install', ['install'], !d.agents.length && _cap.open !== 'install')}</div>${_capInstallHtml()}
        ${msg}${_capResendHtml(d)}
        <details class="ops-more"${limitsOpen ? ' open' : ''}><summary>${esc(t('cap_limits'))}</summary>${d.agents.length ? `<p>${esc(t('cap_help'))}</p>` : ''}<ul>${[1, 2, 3, 4, 5, 6].map(i => `<li>${esc(t('cap_limit_' + i))}</li>`).join('')}</ul></details>` : ''}</div>`;
    if (!known) Object.entries(typed).forEach(([id, o]) => { const e = document.getElementById(id); if (e) { if (e.type === 'checkbox') e.checked = o.checked; else e.value = o.value; } });
    initCustomSelects();
    const again = focus && document.getElementById(focus);
    if (again) again.focus();
    _opsOverview();
}

document.addEventListener('langchange', () => { if (_cap.data) _capRender(); });
