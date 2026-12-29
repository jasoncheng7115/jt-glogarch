/* jt-glogarch — Cluster Ops (1.42): Graylog write failures and who most likely sent them, fields
   typed differently in different indices, field counts per index set. Reads only; the one change
   (pin fields to a type every value fits in) is made as the signed-in Graylog user after a confirmation. */
'use strict';

const _ops = {server: '', data: null, loginUser: '', pending: null, busy: false, sel: new Set()};
const OPS_TABS = ['overview', 'perf', 'arrival', 'refused', 'fields', 'setup'];

// one task per tab; the address keeps the tab, so a notification can link straight to it
function opsTab(name) {
    if (!OPS_TABS.includes(name)) name = 'overview';
    document.querySelectorAll('#ops-tabs .arch-tab').forEach(b => b.classList.toggle('active', b.dataset.arg === name));
    tabIntoView('#ops-tabs');
    OPS_TABS.forEach(k => document.getElementById('ops-pane-' + k).classList.toggle('is-hidden', k !== name));
    history.replaceState(null, '', name === 'overview' ? location.pathname : '#' + name);
    if (name === 'perf') perfShown();
}

function _opsMore(...texts) {
    return `<details class="ops-more"><summary>${esc(t('ops_more'))}</summary>${texts.map(x => `<p>${esc(x)}</p>`).join('')}</details>`;
}


async function opsInit() {
    if (!document.getElementById('ops-tabs')) return;
    const first = location.hash.slice(1);
    window.addEventListener('hashchange', () => opsTab(location.hash.slice(1)));
    const d = await fetchJSON(`${API}/alerting/servers`);
    const servers = d.items || [];
    _ops.loginUser = d.login_user || '';
    const sel = document.getElementById('ops-server');
    sel.innerHTML = servers.map(s => `<option value="${esc(s.name)}">${esc(s.name)}</option>`).join('');
    _ops.server = d.default || (servers[0] || {}).name || '';
    sel.value = _ops.server;
    initCustomSelects();
    opsTab(first);          // after the server is known: the performance tab loads its data
    arrServerChanged();
    capServerChanged();
    await opsReload();
}

function opsServerChange(v) {
    _ops.server = (v && v.target) ? v.target.value : (typeof v === 'string' ? v : document.getElementById('ops-server').value);
    perfServerChanged();
    arrServerChanged();
    capServerChanged();
    opsReload();
}

async function opsReload() {
    const el = document.getElementById('ops-pane-overview');
    if (!el) return;
    const d = await fetchJSON(`${API}/ops?server=${encodeURIComponent(_ops.server)}`);
    if (!d || d.error) {
        el.innerHTML = `<div class="card"><span class="pk-err">${esc((d && d.error) || '')}</span></div>`;
        ['ops-failures', 'ops-fields', 'ops-settings'].forEach(id => { document.getElementById(id).innerHTML = ''; });
        _ops.data = null;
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
    if (r.kind === 'type_change') return `<span class="text-muted fs-085">${esc(t('ops_tc_help'))}</span>`;
    const inf = r.inference;
    if (!inf) return `<span class="text-muted fs-085">${esc(t('ops_not_inferred'))}</span>`;
    const why = {same_value: t('ops_why_same_value'), same_shape: t('ops_why_same_shape'), only_sender: t('ops_why_only_sender'), one_of_few: t('ops_why_one_of_few')};
    let h = '';
    if ((inf.sources || []).length) {
        h = inf.sources.slice(0, 4).map(s => `<div class="ops-src"><span class="ops-src-head">${_opsConf(s.confidence)}<span class="ops-who">${_opsWho(s)}</span></span>
            <span class="ops-src-sample text-muted fs-085" title="${esc(why[s.why] || '')}">${esc(t('ops_sample'))} <code>${esc(String(s.sample ?? ''))}</code></span></div>`).join('');
        if (inf.sources[0].why === 'one_of_few') h += `<div class="text-muted fs-085">${esc(t('ops_why_one_of_few'))}</div>`;
    } else {
        h = `<div class="ops-src">${_opsConf('unknown')} <span class="text-muted fs-085">${esc(inf.senders ? t('ops_unknown_help').replace('{n}', formatNumber(inf.senders)) : t('ops_unknown_none'))}</span></div>`;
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

    const rows = d.fields.map((r, i) => `<tr title="${esc(_opsDays(r))}">
        <td class="ops-sel">${r.pinned || !r.can_pin ? '' : _opsPick('r', r.index_set_id, r.field, r.pin_type)}</td>
        <td><code>${esc(r.field)}</code><div class="text-muted fs-085" title="${esc(t('ops_col_type'))}"><code>${esc(r.ftype)}</code> · ${esc(r.index_set_title || '')}</div></td>
        <td>${(r.samples || []).slice(0, 2).map(v => `<code class="ops-val">${esc(v)}</code>`).join('')}</td>
        <td class="num">${formatNumber(r.today)}</td>
        <td class="num">${formatNumber(r.total)}</td>
        <td class="ops-when">${_opsWhen(r.last_at)}</td>
        <td class="ops-sources">${_opsSources(r)}</td>
        <td class="ops-act">${r.pinned ? _opsPinned(r.pinned) : r.can_pin ? `<button type="button" class="btn-sm btn-secondary" data-act="opsPin" data-args="${esc(JSON.stringify([i]))}">${icon('lock', 13)} ${esc(_opsPinLabel(r.pin_type))}</button>` : ''}</td>
      </tr>`).join('');
    const other = d.other.map(r => `<tr title="${esc(_opsDays(r))}">
        <td class="ops-kind">${esc(t('ops_kind_' + r.kind))}${r.field ? `<div><code>${esc(r.field)}</code></div>` : ''}<div class="text-muted fs-085">${esc(r.index_set_title || '')}</div></td>
        <td>${_opsReasons(r)}</td>
        <td class="num">${formatNumber(r.today)}</td><td class="num">${formatNumber(r.total)}</td>
        <td class="ops-when">${_opsWhen(r.last_at)}</td></tr>`).join('');

    const fc = d.fields_check;
    const sets = fc ? (fc.index_sets || []) : [];
    const logSets = sets.filter(s => s.fields !== null);
    const conflicts = fc ? (fc.conflicts || []) : [];
    const one = logSets.length === 1 ? logSets[0] : null;
    const isPinned = x => { const p = one && (one.pinned || {})[x.field]; return p === 'string' || (p === 'double' && x.pin_type === 'double') ? p : ''; };
    const conflictRows = conflicts.map(x => `<tr>
        <td class="ops-sel">${one && x.can_pin && !isPinned(x) ? _opsPick('c', one.id, x.field, x.pin_type) : ''}</td>
        <td><code>${esc(x.field)}</code></td><td>${x.types.map(tp => `<code>${esc(tp)}</code>`).join(' / ')}</td>
        <td>${x.failing ? `<span class="ops-chip ops-lv-over">${esc(t('ops_failing_now'))}</span>` : `<span class="text-muted fs-085">${esc(t('ops_not_failing'))}</span>`}</td>
        <td class="ops-act">${isPinned(x) ? _opsPinned(isPinned(x)) : one && x.can_pin ? `<button type="button" class="btn-sm btn-secondary" data-act="opsPinConflict" data-args="${esc(JSON.stringify([x.field]))}">${icon('lock', 13)} ${esc(_opsPinLabel(x.pin_type))}</button>` : ''}</td></tr>`).join('');
    const setRows = sets.map(s => `<tr>
        <td>${esc(s.title || s.index_prefix)} <span class="text-muted fs-085"><code>${esc(s.index_prefix || '')}</code></span></td>
        <td class="num">${s.fields === null ? '' : formatNumber(s.fields)}</td>
        <td class="num">${s.index_limit ? formatNumber(s.index_limit) : `<span class="text-muted fs-085">${esc(t('ops_index_limit_unread'))}</span>`}</td>
        <td class="ops-meter">${s.fields === null || !s.index_limit ? '' : `<meter min="0" max="${s.index_limit}" low="${Math.round(s.index_limit * 0.9)}" high="${s.index_limit - 1}" optimum="0" value="${Math.min(s.fields, s.index_limit)}" title="${esc(formatNumber(s.fields))} / ${esc(formatNumber(s.index_limit))}"></meter><span class="ops-pct">${Math.round(s.fields / s.index_limit * 100)}%</span>`}</td>
        <td>${s.level === 'error' ? `<span class="pk-err">${esc(s.error || '')}</span>` : s.index_level ? `<span class="ops-chip ops-lv-${esc(s.index_level)}">${esc(t('ops_level_' + s.index_level))}</span>` : ''}</td>
        <td>${s.level === 'error' ? '' : `<span class="ops-chip ops-lv-${esc(s.level)}">${esc(t('ops_bare_' + s.level).replace('{n}', formatNumber(d.limit)))}</span>`}</td></tr>`).join('');

    document.getElementById('ops-failures').innerHTML = `
      <div class="card mb15">
        <h3>${icon('warning', 18)} ${esc(t('ops_failures_title'))}</h3>
        ${d.fields.length ? `${_opsPickBar('r')}<div class="table-wrap"><table class="ops-table"><thead><tr>
            <th class="ops-sel">${_opsPickAll('r', rows)}</th><th>${esc(t('ops_col_field_type'))}</th><th>${esc(t('ops_col_value'))}</th>
            <th class="num">${esc(t('ops_col_today'))}</th><th class="num">${esc(t('ops_col_7d'))}</th><th>${esc(t('ops_col_last'))}</th>
            <th>${esc(t('ops_col_sender'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
            : `<p class="text-muted">${esc(t('ops_no_failures'))}</p>`}
        ${d.other.length ? `<h4>${esc(t('ops_other_title'))}</h4><div class="table-wrap"><table class="ops-table"><thead><tr>
            <th>${esc(t('ops_col_kind_set'))}</th><th>${esc(t('ops_col_reason'))}</th><th class="num">${esc(t('ops_col_today'))}</th>
            <th class="num">${esc(t('ops_col_7d'))}</th><th>${esc(t('ops_col_last'))}</th></tr></thead><tbody>${other}</tbody></table></div>` : ''}
        ${_opsMore(t('ops_failures_help'))}
      </div>`;
    document.getElementById('ops-fields').innerHTML = `
      <div class="card mb15">
        <h3>${icon('info', 18)} ${esc(t('ops_conflicts_title'))}</h3>
        ${!fc ? `<p class="text-muted">${esc(t('ops_not_checked'))}</p>` : conflicts.length ? `${_opsPickBar('c')}<div class="table-wrap"><table class="ops-table"><thead><tr>
            <th class="ops-sel">${_opsPickAll('c', conflictRows)}</th><th>${esc(t('ops_col_field'))}</th><th>${esc(t('ops_col_types'))}</th><th>${esc(t('ops_col_state'))}</th><th></th></tr></thead>
            <tbody>${conflictRows}</tbody></table></div>` : `<p class="text-muted">${esc(t('ops_no_conflicts'))}</p>`}
        ${_opsMore(t('ops_conflicts_help').replace('{d}', c.infer_days))}
      </div>
      <div class="card mb15">
        <h3>${icon('db', 18)} ${esc(t('ops_fields_title'))}</h3>
        ${!fc ? `<p class="text-muted">${esc(t('ops_not_checked'))}</p>` : `<div class="table-wrap"><table class="ops-table"><thead><tr>
            <th>${esc(t('ops_col_index_set'))}</th><th class="num">${esc(t('ops_col_fields'))}</th><th class="num">${esc(t('ops_col_index_limit'))}</th><th>${esc(t('ops_col_used'))}</th><th>${esc(t('ops_col_state'))}</th><th>${esc(t('ops_col_bare'))}</th></tr></thead>
            <tbody>${setRows}</tbody></table></div>
            <p class="text-muted fs-085">${esc(t('ops_checked_at').replace('{t}', d.fields_checked_at ? formatDT(d.fields_checked_at) : ''))}</p>`}
        ${_opsMore(t('ops_fields_help'), t('ops_bare_help').replace('{n}', formatNumber(d.limit)) + (getLang() === 'en' ? ' ' : '')
            + t('ops_limit_src_' + (d.limit_source || 'unknown')).replace('{n}', formatNumber(d.limit)))}
      </div>`;
    document.getElementById('ops-settings').innerHTML = `
      <div class="card mb15">
        <h3>${icon('settings', 18)} ${esc(t('ops_check_settings_title'))}</h3>
        <div class="ops-set-grid">
          <label class="sec-chk"><input type="checkbox" id="ops-enabled" ${c.enabled ? 'checked' : ''}> ${esc(t('ops_set_enabled'))}</label>
          <label>${esc(t('ops_set_interval'))} <input type="number" id="ops-interval" min="1" max="1440" value="${esc(String(c.interval_minutes))}"></label>
          <label>${esc(t('ops_set_days'))} <input type="number" id="ops-days" min="1" max="90" value="${esc(String(c.infer_days))}"></label>
          <label class="sec-chk"><input type="checkbox" id="ops-notify" ${c.notify ? 'checked' : ''}> ${esc(t('ops_set_notify'))}</label>
          <label class="sec-chk"><input type="checkbox" id="ops-digest" ${c.digest ? 'checked' : ''}> ${esc(t('ops_set_digest'))}</label>
          <label>${esc(t('ops_set_digest_hour'))} <input type="number" id="ops-digest-hour" min="0" max="23" value="${esc(String(c.digest_hour))}"></label>
          ${perfSettings(c)}
        </div>
        <div class="u048"><button type="button" class="btn-primary btn-sm" data-act="opsSaveSettings">${icon('check', 14)} ${esc(t('btn_save'))}</button>
          <span id="ops-settings-result"></span></div>
        ${_opsMore(t('ops_settings_help'))}
      </div>`;
    _opsPickShow();
    _opsOverview();
}

// What needs a look, worst first: [level, sentence, tab it is handled on]
function _opsTodo(d, cap) {
    const c = d.config || {}, all = d.fields.concat(d.other), out = [];
    const sum = k => all.reduce((a, r) => a + (r[k] || 0), 0);
    const today = sum('today'), week = sum('total');
    (((d.last_run || {}).errors) || []).forEach(e => out.push(['over', t('ops_error').replace('{e}', e), '']));
    out.push(..._perfTodo(d.perf));
    if (today) out.push(['over', t('ops_td_today').replace('{n}', formatNumber(today)).replace('{k}', formatNumber(all.filter(r => r.today).length)), 'refused']);
    const fc = d.fields_check || {}, sets = fc.index_sets || [];
    sets.filter(s => s.index_level === 'over' || s.index_level === 'near').forEach(s => out.push([s.index_level,
        t('ops_td_index').replace('{s}', s.title || s.index_prefix).replace('{p}', Math.round(s.fields / s.index_limit * 100)), 'fields']));
    const failing = (fc.conflicts || []).filter(x => x.failing);
    if (failing.length) out.push(['near', t('ops_td_conflicts').replace('{n}', formatNumber(failing.length)), 'fields']);
    if (cap) cap.agents.filter(a => !a.online && a.seen_at).forEach(a => out.push(['near', t('ops_td_agent').replace('{h}', a.host), 'setup']));
    if (d.unread && d.unread.count) out.push(['info', t('ops_unread').replace('{n}', formatNumber(d.unread.count)), '']);
    if (!today && week) out.push(['info', t('ops_td_week').replace('{n}', formatNumber(week)), 'refused']);
    if (week && cap && !cap.agents.length) out.push(['info', t('ops_td_noagent'), 'setup']);
    if (!c.enabled) out.push(['info', t('ops_off_note'), 'setup']);
    return out;
}

function _opsBadge(id, n) {
    const b = document.getElementById(id);
    if (!b) return;
    b.textContent = n ? formatNumber(n) : '';
    b.classList.toggle('is-hidden', !n);
}

function _opsOverview() {
    const el = document.getElementById('ops-pane-overview'), d = _ops.data;
    if (!el || !d) return;
    const todo = _opsTodo(d, _cap.data);
    const urgent = todo.filter(x => x[0] !== 'info').length;
    const go = (tab, key) => `<button type="button" class="btn-sm btn-secondary" data-act="opsTab" data-args="${esc(JSON.stringify([tab]))}">${icon('arrow_right', 13)} ${esc(t(key))}</button>`;
    el.innerHTML = `<div class="card mb15"><h3>${icon(urgent ? 'warning' : 'check', 18)} ${esc(t(urgent ? 'ops_todo_title' : 'ops_todo_none'))}</h3>
        <ul class="ops-todo">${todo.map(([lv, text, tab]) => `<li class="ops-td-${lv}"><span class="ops-td-dot">${icon(lv === 'info' ? 'info' : 'warning', 16)}</span>
          <span class="ops-td-text">${esc(text)}</span>${tab ? go(tab, 'ops_td_go') : ''}</li>`).join('')}
          <li class="ops-td-info"><span class="ops-td-dot">${icon('search', 16)}</span><span class="ops-td-text">${esc(t('ops_td_arrival'))}</span>${go('arrival', 'ops_td_find')}</li></ul></div>`;
    const fc = d.fields_check || {};
    _opsBadge('ops-badge-refused', d.fields.concat(d.other).filter(r => r.today).length);
    _opsBadge('ops-badge-fields', (fc.index_sets || []).filter(s => s.index_level === 'over' || s.index_level === 'near').length + (fc.conflicts || []).filter(x => x.failing).length);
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
        digest_hour: num('ops-digest-hour'), infer_days: num('ops-days'), ...perfSettingsBody(num)};
    const r = await fetchJSON(`${API}/ops/settings`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const out = document.getElementById('ops-settings-result');
    if (r.error) { out.innerHTML = `<span class="pk-err">${esc(r.error)}</span>`; return; }
    _ops.data.config = r.config;
    _opsRender();
    const o2 = document.getElementById('ops-settings-result');
    if (o2) o2.textContent = t('ops_saved');
}

// One line per reason: OpenSearch's own words, because the page has no name for this kind
function _opsReasons(r) {
    if ((r.samples || []).length) return r.samples.slice(0, 3).map(v => `<code class="ops-val">${esc(v)}</code>`).join('');
    const known = {field_limit: 'ops_reason_field_limit', node_unavailable: 'ops_reason_node', too_long: 'ops_reason_too_long'}[r.kind];
    return `<span class="text-muted fs-085">${esc(t(known || 'ops_reason_none'))}</span>`;
}

const _opsPinLabel = tp => t(tp === 'double' ? 'ops_pin_btn_num' : 'ops_pin_btn');

function opsPin(i) {
    const r = _ops.data.fields[i];
    if (r) _opsConfirmPin(r.index_set_id, [{field: r.field, type: r.pin_type}], r.ftype);
}

function _opsPinned(tp) {
    return `<span class="ops-pinned" title="${esc(t('ops_pinned_tip'))}">${icon('lock', 13)} ${esc(t(tp === 'double' ? 'ops_pinned_num' : 'ops_pinned'))}</span>`;
}

function opsPinConflict(field) {
    const s = ((_ops.data.fields_check || {}).index_sets || []).filter(x => x.fields !== null)[0];
    const x = ((_ops.data.fields_check || {}).conflicts || []).find(c => c.field === field);
    if (s && x) _opsConfirmPin(s.id, [{field, type: x.pin_type}], x.types.join(' / '));
}

// ---- several fields at once. `where`: 'r' = refused table, 'c' = conflicts table; the ticks survive a redraw
function _opsPick(where, setId, field, tp) {
    const key = JSON.stringify([where, setId, field, tp]);
    return `<input type="checkbox" class="ops-pick" data-key="${esc(key)}" data-act-change="opsPickChange" data-act-self aria-label="${esc(field)}" ${_ops.sel.has(key) ? 'checked' : ''}>`;
}

function _opsPickAll(where, rows) {
    return rows.includes('ops-pick') ? `<input type="checkbox" data-where="${where}" data-act-change="opsPickAll" data-act-self aria-label="${esc(t('ops_pick_all'))}" title="${esc(t('ops_pick_all'))}">` : '';
}

function _opsPickBar(where) {
    return `<div class="ops-pickbar is-hidden" data-where="${where}"><button type="button" class="btn-sm btn-primary" data-act="opsPinPicked" data-args="${esc(JSON.stringify([where]))}">${icon('lock', 13)} <span></span></button></div>`;
}

const _opsPicks = where => [...document.querySelectorAll('.ops-pick')].filter(e => JSON.parse(e.dataset.key)[0] === where);

function opsPickChange(el) {
    _ops.sel[el.checked ? 'add' : 'delete'](el.dataset.key);
    _opsPickShow();
}

function opsPickAll(el) {
    _opsPicks(el.dataset.where).forEach(e => { e.checked = el.checked; _ops.sel[el.checked ? 'add' : 'delete'](e.dataset.key); });
    _opsPickShow();
}

function _opsPickShow() {
    document.querySelectorAll('.ops-pickbar').forEach(bar => {
        const all = _opsPicks(bar.dataset.where), n = all.filter(e => e.checked).length;
        bar.classList.toggle('is-hidden', !n);
        bar.querySelector('span').textContent = t('ops_pin_picked').replace('{n}', formatNumber(n));
        const head = document.querySelector(`input[data-act-change=opsPickAll][data-where=${bar.dataset.where}]`);
        if (head) { head.checked = !!n && n === all.length; head.indeterminate = !!n && n < all.length; }
    });
}

function opsPinPicked(where) {
    const bySet = new Map();
    _opsPicks(where).filter(e => e.checked).forEach(e => {
        const [, setId, field, type] = JSON.parse(e.dataset.key);
        const list = bySet.get(setId) || bySet.set(setId, []).get(setId);
        if (!list.some(x => x.field === field)) list.push({field, type});
    });
    // one index set per confirmation: the next one is asked after the first is done
    const jobs = [...bySet];
    const next = () => { const j = jobs.shift(); if (j) _opsConfirmPin(j[0], j[1], '', jobs.length ? next : null); };
    next();
}

function _opsSetTitle(setId) {
    const s = ((_ops.data.fields_check || {}).index_sets || []).find(x => x.id === setId)
        || _ops.data.fields.map(r => ({id: r.index_set_id, title: r.index_set_title})).find(x => x.id === setId);
    return (s && (s.title || s.index_prefix)) || '';
}

function _opsConfirmPin(setId, fields, ftype, then) {
    const s = _opsSetTitle(setId), num = fields.some(x => x.type === 'double'), str = fields.some(x => x.type !== 'double');
    const what = tp => t(tp === 'double' ? 'ops_pin_as_num' : 'ops_pin_as_str');
    const list = fields.slice(0, 12).map(x => `<li><code>${esc(x.field)}</code> ${icon('arrow_right', 12)} ${esc(what(x.type))}</li>`).join('')
        + (fields.length > 12 ? `<li>${esc(t('ops_pin_more').replace('{n}', formatNumber(fields.length - 12)))}</li>` : '');
    const notes = [ftype && t('ops_pin_now').replace('{t}', ftype), t('ops_pin_when'), str && t('ops_pin_str_note'), num && t('ops_pin_num_note')];
    const html = `<span class="ops-pin-ask">${esc(t('ops_pin_confirm').replace('{s}', s))}<ul class="ops-pin-list">${list}</ul>`
        + notes.filter(Boolean).map(x => `<span class="ops-pin-note">${esc(x)}</span>`).join('') + '</span>';
    showConfirm(esc(t('ops_pin_title')), html, () => _opsDoPin(setId, fields, then));
}

async function _opsDoPin(setId, fields, then) {
    const r = await fetchJSON(`${API}/ops/pin-string`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({server: _ops.server, fields, index_set_id: setId})});
    if (r.need_signin) { _opsOpenSignin(r.error, () => _opsDoPin(setId, fields, then)); return; }
    if (r.error) { showConfirm(esc(t('ops_pin_title')), esc(r.error)); opsReload(); return; }
    _ops.sel.clear();
    await opsReload();
    if (then) then();
    else showConfirm(esc(t('ops_pin_title')), esc(t('ops_pin_done').replace('{n}', formatNumber(fields.length)).replace('{s}', r.index_set || '')));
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
document.addEventListener('langchange', () => { if (_ops.data && document.getElementById('ops-tabs')) _opsRender(); });
