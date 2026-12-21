/* jt-glogarch — Cluster Ops (1.42): Graylog write failures and who most likely sent them, fields
   typed differently in different indices, field counts per index set. Reads only; the one change
   (pin a field as string) is made as the signed-in Graylog user after a confirmation. */
'use strict';

const _ops = {server: '', data: null, loginUser: '', pending: null, busy: false};

async function opsInit() {
    if (!document.getElementById('ops-body')) return;
    const d = await fetchJSON(`${API}/alerting/servers`);
    const servers = d.items || [];
    _ops.loginUser = d.login_user || '';
    const sel = document.getElementById('ops-server');
    sel.innerHTML = servers.map(s => `<option value="${esc(s.name)}">${esc(s.name)}</option>`).join('');
    _ops.server = d.default || (servers[0] || {}).name || '';
    sel.value = _ops.server;
    initCustomSelects();
    await opsReload();
}

function opsServerChange(v) {
    _ops.server = (v && v.target) ? v.target.value : (typeof v === 'string' ? v : document.getElementById('ops-server').value);
    opsReload();
}

async function opsReload() {
    const el = document.getElementById('ops-body');
    if (!el) return;
    const d = await fetchJSON(`${API}/ops?server=${encodeURIComponent(_ops.server)}`);
    if (!d || d.error) {
        el.innerHTML = `<div class="card"><span class="pk-err">${esc((d && d.error) || '')}</span></div>`;
        document.getElementById('ops-status').textContent = '';
        return;
    }
    _ops.data = d;
    _opsRender();
}

function _opsConf(c) {
    const k = c === 'certain' ? 'ops_conf_certain' : c === 'likely' ? 'ops_conf_likely' : 'ops_conf_unknown';
    const cls = c === 'certain' ? 'ops-chip ops-certain' : c === 'likely' ? 'ops-chip ops-likely' : 'ops-chip ops-unknown';
    return `<span class="${cls}">${esc(t(k))}</span>`;
}

function _opsWho(s) {
    const inp = s.input ? ` <span class="text-muted">/ ${esc(String(s.input))}</span>` : '';
    return `<code>${esc(String(s.source || ''))}</code>${inp}`;
}

function _opsSources(r) {
    const inf = r.inference;
    if (!inf) return `<span class="text-muted fs-085">${esc(t('ops_not_inferred'))}</span>`;
    const why = {same_value: t('ops_why_same_value'), same_shape: t('ops_why_same_shape'), only_sender: t('ops_why_only_sender')};
    let h = '';
    if ((inf.sources || []).length) {
        h = inf.sources.slice(0, 4).map(s => `<div class="ops-src"><span class="ops-src-head">${_opsConf(s.confidence)}<span class="ops-who">${_opsWho(s)}</span></span>
            <span class="ops-src-sample text-muted fs-085" title="${esc(why[s.why] || '')}">${esc(t('ops_sample'))} <code>${esc(String(s.sample ?? ''))}</code></span></div>`).join('');
    } else {
        h = `<div class="ops-src">${_opsConf('unknown')} <span class="text-muted fs-085">${esc(t('ops_unknown_help').replace('{n}', inf.senders || 0))}</span></div>`;
    }
    if ((inf.setters || []).length) {
        h += `<div class="text-muted fs-085">${esc(t('ops_setters').replace('{t}', r.ftype))} ${inf.setters.slice(0, 3).map(_opsWho).join(', ')}</div>`;
    }
    return h;
}

// a time on two short lines (date, then time with its offset muted) instead of one that wraps anywhere
function _opsWhen(at) {
    if (!at) return '';
    const s = String(formatDT(at));
    const m = s.match(/^(\S+)\s+(\S+)(?:\s+(\S+))?$/);
    if (!m) return `<span class="fs-085">${esc(s)}</span>`;
    return `<div class="ops-date">${esc(m[1])}</div><div class="ops-time">${esc(m[2])}${m[3] ? ` <span class="text-muted">${esc(m[3])}</span>` : ''}</div>`;
}

function _opsDays(r) {
    return r.per_day.map(([d, n]) => `${d.slice(5)}: ${n}`).join('\n');
}

function _opsRender() {
    const d = _ops.data, c = d.config || {};
    const last = d.last_run || {};
    let status = last.at ? t('ops_last_run').replace('{t}', formatDT(last.at)).replace('{n}', formatNumber(last.new || 0))
        : t('ops_never_run');
    status += ' · ' + (c.enabled ? t('ops_sched_on').replace('{m}', c.interval_minutes) : t('ops_sched_off'));
    document.getElementById('ops-status').textContent = status;
    const btn = document.getElementById('ops-check-btn');
    if (btn) btn.disabled = _ops.busy || d.running;

    const notes = [];
    if (!c.enabled) notes.push(t('ops_off_note'));
    if (d.unread && d.unread.count) notes.push(t('ops_unread').replace('{n}', formatNumber(d.unread.count)));
    (last.errors || []).forEach(e => notes.push(t('ops_error').replace('{e}', e)));

    const rows = d.fields.map((r, i) => `<tr title="${esc(_opsDays(r))}">
        <td><code>${esc(r.field)}</code><div class="text-muted fs-085" title="${esc(t('ops_col_type'))}"><code>${esc(r.ftype)}</code> · ${esc(r.index_set_title || '')}</div></td>
        <td>${(r.samples || []).slice(0, 2).map(v => `<code class="ops-val">${esc(v)}</code>`).join('<br>')}</td>
        <td class="num">${formatNumber(r.today)}</td>
        <td class="num">${formatNumber(r.total)}</td>
        <td class="ops-when">${_opsWhen(r.last_at)}</td>
        <td class="ops-sources">${_opsSources(r)}</td>
        <td class="ops-act">${r.can_pin ? `<button type="button" class="btn-sm btn-secondary" data-act="opsPin" data-args="${esc(JSON.stringify([i]))}">${icon('lock', 13)} ${esc(t('ops_pin_btn'))}</button>` : ''}</td>
      </tr>`).join('');
    const other = d.other.map(r => `<tr title="${esc(_opsDays(r))}">
        <td>${esc(t('ops_kind_' + r.kind))}</td><td>${esc(r.index_set_title || '')}</td>
        <td class="num">${formatNumber(r.today)}</td><td class="num">${formatNumber(r.total)}</td>
        <td class="ops-when">${_opsWhen(r.last_at)}</td></tr>`).join('');

    const fc = d.fields_check;
    const sets = fc ? (fc.index_sets || []) : [];
    const logSets = sets.filter(s => s.fields !== null);
    const conflicts = fc ? (fc.conflicts || []) : [];
    const conflictRows = conflicts.map(x => `<tr>
        <td><code>${esc(x.field)}</code></td><td>${x.types.map(tp => `<code>${esc(tp)}</code>`).join(' / ')}</td>
        <td>${x.failing ? `<span class="ops-chip ops-lv-over">${esc(t('ops_failing_now'))}</span>` : `<span class="text-muted fs-085">${esc(t('ops_not_failing'))}</span>`}</td>
        <td>${logSets.length === 1 && x.types.includes('string') ? `<button type="button" class="btn-sm btn-secondary" data-act="opsPinConflict" data-args="${esc(JSON.stringify([x.field]))}">${icon('lock', 13)} ${esc(t('ops_pin_btn'))}</button>` : ''}</td></tr>`).join('');
    const setRows = sets.map(s => `<tr>
        <td>${esc(s.title || s.index_prefix)} <span class="text-muted fs-085"><code>${esc(s.index_prefix || '')}</code></span></td>
        <td class="num ops-count">${s.fields === null ? '' : `${formatNumber(s.fields)} <span class="text-muted">/ ${formatNumber(d.limit)}</span>`}</td>
        <td class="ops-meter">${s.fields === null ? '' : `<meter min="0" max="${d.limit}" low="${Math.round(d.limit * 0.9)}" high="${d.limit - 1}" optimum="0" value="${Math.min(s.fields, d.limit)}" title="${esc(formatNumber(s.fields))} / ${esc(formatNumber(d.limit))}"></meter><span class="ops-pct">${Math.round(s.fields / d.limit * 100)}%</span>`}</td>
        <td>${s.level === 'error' ? `<span class="pk-err">${esc(s.error || '')}</span>` : `<span class="ops-chip ops-lv-${esc(s.level)}">${esc(t('ops_level_' + s.level))}</span>`}</td></tr>`).join('');

    document.getElementById('ops-body').innerHTML = `
      ${notes.length ? `<div class="card mb15">${notes.map(n => `<div class="override-note">${icon('info', 15)}<span>${esc(n)}</span></div>`).join('')}</div>` : ''}
      <div class="card mb15">
        <h3>${icon('warning', 18)} ${esc(t('ops_failures_title'))}</h3>
        <p class="text-muted fs-085">${esc(t('ops_failures_help'))}</p>
        ${d.fields.length ? `<div class="table-wrap"><table class="ops-table"><thead><tr>
            <th>${esc(t('ops_col_field_type'))}</th><th>${esc(t('ops_col_value'))}</th>
            <th class="num">${esc(t('ops_col_today'))}</th><th class="num">${esc(t('ops_col_7d'))}</th><th>${esc(t('ops_col_last'))}</th>
            <th>${esc(t('ops_col_sender'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
            : `<p class="text-muted">${esc(t('ops_no_failures'))}</p>`}
        ${d.other.length ? `<h4>${esc(t('ops_other_title'))}</h4><div class="table-wrap"><table class="ops-table"><thead><tr>
            <th>${esc(t('ops_col_kind'))}</th><th>${esc(t('ops_col_index_set'))}</th><th class="num">${esc(t('ops_col_today'))}</th>
            <th class="num">${esc(t('ops_col_7d'))}</th><th>${esc(t('ops_col_last'))}</th></tr></thead><tbody>${other}</tbody></table></div>` : ''}
      </div>
      <div class="card mb15">
        <h3>${icon('info', 18)} ${esc(t('ops_conflicts_title'))}</h3>
        <p class="text-muted fs-085">${esc(t('ops_conflicts_help').replace('{d}', c.infer_days))}</p>
        ${!fc ? `<p class="text-muted">${esc(t('ops_not_checked'))}</p>` : conflicts.length ? `<div class="table-wrap"><table class="ops-table"><thead><tr>
            <th>${esc(t('ops_col_field'))}</th><th>${esc(t('ops_col_types'))}</th><th>${esc(t('ops_col_state'))}</th><th></th></tr></thead>
            <tbody>${conflictRows}</tbody></table></div>` : `<p class="text-muted">${esc(t('ops_no_conflicts'))}</p>`}
      </div>
      <div class="card mb15">
        <h3>${icon('db', 18)} ${esc(t('ops_fields_title'))}</h3>
        <p class="text-muted fs-085">${esc(t('ops_fields_help').replace('{n}', formatNumber(d.limit)))} ${esc(t('ops_limit_src_' + (d.limit_source || 'unknown')).replace('{n}', formatNumber(d.limit)))}</p>
        ${!fc ? `<p class="text-muted">${esc(t('ops_not_checked'))}</p>` : `<div class="table-wrap"><table class="ops-table"><thead><tr>
            <th>${esc(t('ops_col_index_set'))}</th><th class="num">${esc(t('ops_col_fields_limit').replace('{n}', formatNumber(d.limit)))}</th><th></th><th>${esc(t('ops_col_state'))}</th></tr></thead>
            <tbody>${setRows}</tbody></table></div>
            <p class="text-muted fs-085">${esc(t('ops_checked_at').replace('{t}', d.fields_checked_at ? formatDT(d.fields_checked_at) : ''))}</p>`}
      </div>
      <div class="card mb15">
        <h3>${icon('settings', 18)} ${esc(t('ops_settings_title'))}</h3>
        <div class="ops-settings">
          <label class="sec-chk"><input type="checkbox" id="ops-enabled" ${c.enabled ? 'checked' : ''}> ${esc(t('ops_set_enabled'))}</label>
          <label>${esc(t('ops_set_interval'))} <input type="number" id="ops-interval" min="1" max="1440" value="${esc(String(c.interval_minutes))}"></label>
          <label class="sec-chk"><input type="checkbox" id="ops-notify" ${c.notify ? 'checked' : ''}> ${esc(t('ops_set_notify'))}</label>
          <label class="sec-chk"><input type="checkbox" id="ops-digest" ${c.digest ? 'checked' : ''}> ${esc(t('ops_set_digest'))}</label>
          <label>${esc(t('ops_set_digest_hour'))} <input type="number" id="ops-digest-hour" min="0" max="23" value="${esc(String(c.digest_hour))}"></label>
          <label>${esc(t('ops_set_days'))} <input type="number" id="ops-days" min="1" max="90" value="${esc(String(c.infer_days))}"></label>
        </div>
        <p class="text-muted fs-085">${esc(t('ops_settings_help'))}</p>
        <div class="u048"><button type="button" class="btn-primary btn-sm" data-act="opsSaveSettings">${icon('check', 14)} ${esc(t('btn_save'))}</button>
          <span id="ops-settings-result"></span></div>
      </div>`;
}

async function opsCheckNow() {
    if (_ops.busy) return;
    _ops.busy = true;
    const btn = document.getElementById('ops-check-btn');
    if (btn) btn.disabled = true;
    document.getElementById('ops-status').innerHTML = `<span class="spinner-text">${esc(t('ops_checking'))}</span>`;
    const r = await fetchJSON(`${API}/ops/check`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({server: _ops.server})});
    _ops.busy = false;
    if (r.error) showConfirm(t('ops_check_now'), esc(r.error));
    await opsReload();
}

async function opsSaveSettings() {
    const num = id => parseInt(document.getElementById(id).value, 10);
    const body = {enabled: document.getElementById('ops-enabled').checked, interval_minutes: num('ops-interval'),
        notify: document.getElementById('ops-notify').checked, digest: document.getElementById('ops-digest').checked,
        digest_hour: num('ops-digest-hour'), infer_days: num('ops-days')};
    const r = await fetchJSON(`${API}/ops/settings`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const out = document.getElementById('ops-settings-result');
    if (r.error) { out.innerHTML = `<span class="pk-err">${esc(r.error)}</span>`; return; }
    _ops.data.config = r.config;
    _opsRender();
    const o2 = document.getElementById('ops-settings-result');
    if (o2) o2.textContent = t('ops_saved');
}

function opsPin(i) {
    const r = _ops.data.fields[i];
    if (!r) return;
    _opsConfirmPin(r.field, r.index_set_id, r.index_set_title, r.ftype);
}

function opsPinConflict(field) {
    const s = ((_ops.data.fields_check || {}).index_sets || []).filter(x => x.fields !== null)[0];
    if (!s) return;
    _opsConfirmPin(field, s.id, s.title || s.index_prefix, '');
}

function _opsConfirmPin(field, setId, setTitle, ftype) {
    const msg = t('ops_pin_confirm').replace('{f}', field).replace('{s}', setTitle || '').replace('{t}', ftype || '?');
    showConfirm(esc(t('ops_pin_btn')), esc(msg).replace(/\n/g, '<br>'), () => _opsDoPin(field, setId));
}

async function _opsDoPin(field, setId) {
    const r = await fetchJSON(`${API}/ops/pin-string`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({server: _ops.server, field, index_set_id: setId})});
    if (r.need_signin) { _opsOpenSignin(r.error, () => _opsDoPin(field, setId)); return; }
    if (r.error) { showConfirm(esc(t('ops_pin_btn')), esc(r.error)); return; }
    showConfirm(esc(t('ops_pin_btn')), esc(t('ops_pin_done').replace('{f}', field).replace('{s}', r.index_set || '')));
}

function _opsOpenSignin(why, after) {
    const m = document.getElementById('ops-signin-modal');
    if (!m) return;
    document.querySelectorAll('.pk-modal-x').forEach(b => { if (!b.firstChild) b.innerHTML = icon('close', 16); });
    _ops.pending = typeof after === 'function' ? after : null;
    const u = document.getElementById('ops-signin-user');
    if (u && !u.value && _ops.loginUser && !['localadmin', 'token-user'].includes(_ops.loginUser)) u.value = _ops.loginUser;
    document.getElementById('ops-signin-why').textContent =
        (typeof why === 'string' && why ? why + ' — ' : '') + t('al_signin_why').replace('{server}', _ops.server);
    document.getElementById('ops-signin-result').textContent = '';
    m.classList.remove('hidden');
    m.style.display = 'flex';
}

function opsCloseSignin() {
    const m = document.getElementById('ops-signin-modal');
    if (m) { m.classList.add('hidden'); m.style.display = 'none'; }
    const p = document.getElementById('ops-signin-pass');
    if (p) p.value = '';
}

async function opsSignin() {
    const user = document.getElementById('ops-signin-user').value.trim();
    const pass = document.getElementById('ops-signin-pass').value;
    const r = await fetchJSON(`${API}/alerting/signin`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({server: _ops.server, username: user, password: pass})});
    if (r.error) { document.getElementById('ops-signin-result').innerHTML = `<span class="pk-err">${esc(r.error)}</span>`; return; }
    opsCloseSignin();
    const after = _ops.pending;
    _ops.pending = null;
    if (after) after();
}

document.addEventListener('DOMContentLoaded', opsInit);
document.addEventListener('langchange', () => { if (_ops.data && document.getElementById('ops-body')) _opsRender(); });
