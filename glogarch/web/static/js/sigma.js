/* jt-glogarch — Sigma rules on the Security Incidents page (added 1.27).
 * Rule titles, YAML and queries are user-supplied: esc() everything. */

const _sigma = {rules: [], fieldMap: {}, max: 50, sel: new Set(), offset: 0, limit: 100};

function sigmaLevelChip(level) {
    const sev = {informational: 'low', low: 'low', medium: 'medium', high: 'high', critical: 'high'}[level] || 'medium';
    // the badge with Sigma's own level under it, the same shape in every row (high and critical were not aligned)
    return `<span class="sigma-lv">${secSevBadge(sev)}<span>${esc(level)}</span></span>`;
}

// rules and library behind one switch, so the page does not scroll through both
const SIGMA_TABS = {rules: 'sigma-rules-card', library: 'sl-card'};

function sigmaSubTab(which, focus) {
    if (!SIGMA_TABS[which]) which = 'rules';
    Object.entries(SIGMA_TABS).forEach(([k, panel]) => {
        const on = k === which;
        const b = document.getElementById(`sigma-tab-${k}`);
        if (b) {
            b.classList.toggle('active', on);
            b.setAttribute('aria-selected', on ? 'true' : 'false');
            b.tabIndex = on ? 0 : -1;
            if (on && focus) b.focus();
        }
        const el = document.getElementById(panel);
        if (el) el.classList.toggle('hidden', !on);
    });
    try { localStorage.setItem('jt-sigma-tab', which); } catch (e) { /* not remembered */ }
}

function sigmaSubTabInit() {
    const bar = document.getElementById('sigma-subtabs');
    if (!bar) return;
    let k = 'rules';
    try { k = localStorage.getItem('jt-sigma-tab') || 'rules'; } catch (e) { /* default */ }
    sigmaSubTab(k);
    bar.addEventListener('keydown', e => {
        const keys = Object.keys(SIGMA_TABS);
        const cur = keys.findIndex(k2 => document.getElementById(`sigma-tab-${k2}`) === document.activeElement);
        if (cur < 0) return;
        let nxt = null;
        if (e.key === 'ArrowRight') nxt = (cur + 1) % keys.length;
        else if (e.key === 'ArrowLeft') nxt = (cur + keys.length - 1) % keys.length;
        else if (e.key === 'Home') nxt = 0;
        else if (e.key === 'End') nxt = keys.length - 1;
        if (nxt === null) return;
        e.preventDefault();
        sigmaSubTab(keys[nxt], true);
    });
}

async function sigmaLoad() {
    const d = await fetchJSON(`${API}/security/sigma`);
    const tb = document.getElementById('sec-s-tbody');
    if (!d || d.error) { tb.innerHTML = `<tr><td colspan="7">${esc(d && d.error || '')}</td></tr>`; return; }
    _sigma.rules = d.rules || [];
    _sigma.fieldMap = d.field_map || {};
    _sigma.max = d.max_rules;
    const tn = document.getElementById('sigma-tab-n-rules');
    if (tn) tn.textContent = formatNumber(_sigma.rules.length);
    document.getElementById('sec-s-total').textContent = t('sigma_total').replace('{n}', formatNumber(_sigma.rules.length)).replace('{e}', formatNumber(d.enabled)).replace('{m}', formatNumber(d.max_rules));
    _sigmaFilterOpts();
    const ids = new Set(_sigma.rules.map(r => r.id));
    [..._sigma.sel].forEach(i => { if (!ids.has(i)) _sigma.sel.delete(i); });
    sigmaRender();
}

// filters for the installed rules, like the library's
const SIGMA_STATES = ['all', 'enabled', 'disabled', 'matched', 'fields_missing', 'not_convertible', 'library', 'pasted'];

function _sigmaFilterOpts() {
    const prod = document.getElementById('sigma-f-product');
    if (!prod) return;
    const keep = id => (document.getElementById(id) || {}).value || '';
    const counts = {};
    _sigma.rules.forEach(r => { const k = r.product || '-'; counts[k] = (counts[k] || 0) + 1; });
    const opts = (el, list, val) => { el.innerHTML = list.map(([v, l]) => `<option value="${esc(v)}" ${v === val ? 'selected' : ''}>${esc(l)}</option>`).join(''); };
    const pv = keep('sigma-f-product'), lv = keep('sigma-f-level'), sv = keep('sigma-f-state') || 'all';
    opts(prod, [['', t('sl_all_sources')], ...Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
        .map(([k, n]) => [k, `${k === '-' ? t('sigma_src_none') : k} (${formatNumber(n)})`])], pv);
    opts(document.getElementById('sigma-f-level'), [['', t('sl_all_levels')], ...['critical', 'high', 'medium', 'low', 'informational'].map(l => [l, l])], lv);
    opts(document.getElementById('sigma-f-state'), SIGMA_STATES.map(k => [k, t('sigma_st_' + k)]), sv);
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

function _sigmaMatches(r) {
    const g = id => (document.getElementById(id) || {}).value || '';
    const q = g('sigma-q').trim().toLowerCase(), prod = g('sigma-f-product'), lv = g('sigma-f-level'), st = g('sigma-f-state') || 'all';
    if (prod && (r.product || '-') !== prod) return false;
    if (lv && r.level !== lv) return false;
    if (q && !(r.title || '').toLowerCase().includes(q) && !(r.sigma_id || '').toLowerCase().includes(q)
        && !(r.query || '').toLowerCase().includes(q) && !(r.tags || []).some(x => String(x).toLowerCase().includes(q))) return false;
    if (st === 'enabled' && !r.enabled) return false;
    if (st === 'disabled' && r.enabled) return false;
    if (st === 'matched' && !(r.last_count > 0)) return false;
    if (st === 'fields_missing' && !(r.missing_fields || []).length) return false;
    if (st === 'not_convertible' && r.query) return false;
    if (st === 'library' && r.origin !== 'library') return false;
    if (st === 'pasted' && r.origin === 'library') return false;
    return true;
}

function _sigmaShown() { return _sigma.rules.filter(_sigmaMatches); }

// why the converted query matches more than its rule ('' = it does not)
function sigmaNote(note) {
    return note ? `<div class="sigma-note fs-08">${icon('warning', 13)} <span>${esc(jobNote(note))}</span></div>` : '';
}

function sigmaFilter() { _sigma.offset = 0; sigmaRender(); }

function sigmaPage(dir) {
    _sigma.offset = Math.max(0, _sigma.offset + Number(dir) * _sigma.limit);
    sigmaRender();
}

function sigmaRender() {
    const tb = document.getElementById('sec-s-tbody');
    const shown = _sigmaShown();
    if (_sigma.offset >= shown.length) _sigma.offset = Math.max(0, Math.floor((shown.length - 1) / _sigma.limit) * _sigma.limit);
    const page = shown.slice(_sigma.offset, _sigma.offset + _sigma.limit);
    btRedraw(() => { tb.innerHTML = page.length ? page.map(r => {
        const last = r.last_run_at
            ? (r.last_error ? `<span class="pk-err fs-08">${esc(jobNote(r.last_error))}</span>`
                : `${esc(t('sigma_last_count').replace('{n}', formatNumber(r.last_count || 0)))}<div class="text-muted fs-08">${esc(secUtc(r.last_run_at))}</div>${secTook(r.last_ms)}`)
            : `<span class="text-muted">—</span>`;
        const q = r.query ? `<code class="sigma-q" title="${esc(r.query)}">${esc(r.query)}</code>${sigmaNote(r.note)}` : `<span class="pk-err fs-08">${esc(jobNote(r.error))}</span>`;
        return `<tr>
            <td class="sl-chk"><input type="checkbox" data-act-change="sigmaSelect" data-act-self data-id="${esc(String(r.id))}" ${_sigma.sel.has(r.id) ? 'checked' : ''} aria-label="${esc(r.title)}"></td>
            <td><strong>${esc(r.title)}</strong>${secAttackChips(r.attack)}<div class="text-muted fs-08">${r.source_url ? `<a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">SigmaHQ</a> · ` : ''}${esc(t('sigma_group'))}${esc(t('sec_colon'))}<code>${esc(r.group_by)}</code> · ${esc(t('sigma_threshold'))}${esc(t('sec_colon'))}${esc(String(r.threshold))}</div>${(r.missing_fields || []).length
                ? `<div class="sigma-miss fs-08">${icon('warning', 13)} ${esc(t('sigma_missing_fields'))}${esc(t('sec_colon'))}${r.missing_fields.map(f => `<code class="sl-field sl-field-miss">${esc(f)}</code>`).join(' ')}</div>` : ''}</td>
            <td>${sigmaLevelChip(r.level)}</td>
            <td class="sigma-q-cell">${q}</td>
            <td>${last}</td>
            <td class="sigma-en"><label class="tgl-switch"><input type="checkbox" role="switch" data-act-change="sigmaToggle" data-act-self data-id="${esc(String(r.id))}" ${r.enabled ? 'checked' : ''} ${r.query ? '' : 'disabled'} aria-label="${esc(r.title)}"><span class="tgl-track" aria-hidden="true"></span><span class="tgl-label">${esc(t(r.enabled ? 'sigma_on' : 'sigma_off'))}</span></label>${r.query ? btModeChip(`sigma:${r.id}`, r.mode, r.observed) : ''}</td>
            <td class="sec-actions"><button class="btn-sm btn-secondary" data-act="sigmaTest" data-args="${esc(JSON.stringify([r.id]))}" ${r.query ? '' : 'disabled'}>${icon('play', 14)} ${esc(t('sigma_btn_test'))}</button><button class="btn-sm btn-secondary" data-act="btOpen" data-args="${esc(JSON.stringify([`sigma:${r.id}`, 'bt']))}" ${r.query ? '' : 'disabled'} title="${esc(t('bt_btn'))}" aria-label="${esc(t('bt_btn'))}">${icon('clock', 14)}</button><button class="btn-sm btn-secondary" data-act="sigmaDelete" data-args="${esc(JSON.stringify([r.id]))}" title="${esc(t('asset_btn_delete'))}" aria-label="${esc(t('asset_btn_delete'))}">${icon('trash', 14)}</button></td>
        </tr><tr class="sigma-test-row hidden" id="sigma-test-${esc(String(r.id))}"><td colspan="7"></td></tr>`;
    }).join('') : `<tr><td colspan="7" class="text-muted">${esc(t(_sigma.rules.length ? 'sigma_none_match' : 'sigma_empty'))}</td></tr>`; });
    const pager = document.getElementById('sigma-pager');
    if (pager) {
        const a = shown.length ? _sigma.offset + 1 : 0, b = Math.min(_sigma.offset + _sigma.limit, shown.length);
        pager.innerHTML = `<span class="text-muted fs-085">${esc(t('sl_page').replace('{a}', formatNumber(a)).replace('{b}', formatNumber(b)).replace('{n}', formatNumber(shown.length)))}</span>
            <button class="btn-sm btn-secondary" data-act="sigmaPage" data-arg="-1" ${_sigma.offset > 0 ? '' : 'disabled'} aria-label="prev">${icon('arrow_left', 14)}</button>
            <button class="btn-sm btn-secondary" data-act="sigmaPage" data-arg="1" ${b < shown.length ? '' : 'disabled'} aria-label="next">${icon('arrow_right', 14)}</button>`;
    }
    _sigmaBulkBar();
}

// select-all + enable / disable the selection; at most max_rules run per analysis
function _sigmaBulkBar() {
    const bar = document.getElementById('sigma-bulk');
    const all = document.getElementById('sigma-chk-all');
    const n = _sigma.sel.size;
    if (all) {
        const shown = _sigmaShown();
        const picked = shown.filter(r => _sigma.sel.has(r.id)).length;
        all.checked = shown.length > 0 && picked === shown.length;
        all.indeterminate = picked > 0 && picked < shown.length;
        all.disabled = !shown.length;
    }
    if (!bar) return;
    bar.classList[n ? 'remove' : 'add']('hidden');
    bar.innerHTML = n ? `<span>${esc(t('sigma_sel_n').replace('{n}', formatNumber(n)))}</span>
        <button type="button" class="btn-sm btn-secondary" data-act="sigmaBulk" data-arg="on">${icon('check', 14)} ${esc(t('sigma_bulk_on'))}</button>
        <button type="button" class="btn-sm btn-secondary" data-act="sigmaBulk" data-arg="off">${icon('close', 14)} ${esc(t('sigma_bulk_off'))}</button>
        <span class="text-muted fs-08">${esc(t('sigma_bulk_cap').replace('{m}', formatNumber(_sigma.max || 0)))}</span>` : '';
}

function sigmaSelect(el) {
    const id = Number(el.dataset.id);
    if (el.checked) _sigma.sel.add(id); else _sigma.sel.delete(id);
    _sigmaBulkBar();
}

function sigmaSelectAll(el) {
    // every rule the filters show (all pages), not rules hidden by a filter
    const shown = _sigmaShown();
    if (el.checked) shown.forEach(r => _sigma.sel.add(r.id)); else shown.forEach(r => _sigma.sel.delete(r.id));
    sigmaRender();
}

async function sigmaBulk(which) {
    const ids = [..._sigma.sel];
    if (!ids.length) return;
    const d = await fetchJSON(`${API}/security/sigma-bulk`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ids, enabled: which === 'on'})});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    const cap = d.skipped.filter(x => x.reason === 'cap').length;
    const bad = d.skipped.filter(x => x.reason === 'not_convertible').length;
    let msg = t('sigma_bulk_done').replace('{n}', formatNumber(d.changed.length));
    if (cap) msg += ' ' + t('sigma_bulk_capped').replace('{n}', formatNumber(cap)).replace('{m}', formatNumber(d.max_rules));
    if (bad) msg += ' ' + t('sigma_bulk_bad').replace('{n}', formatNumber(bad));
    secMsg(msg, cap || bad ? 'err' : 'ok');
    _sigma.sel.clear();
    sigmaLoad();
}

function sigmaFormClose() {
    const el = document.getElementById('sec-s-form');
    el.classList.add('hidden');
    el.innerHTML = '';
}

function sigmaAddForm() {
    const el = document.getElementById('sec-s-form');
    el.innerHTML = `<div class="sec-form">
            <div class="sec-wide"><label>${esc(t('sigma_f_yaml'))}</label><textarea id="sigma-f-yaml" class="asset-import sigma-yaml" rows="12" spellcheck="false" placeholder="title: ...&#10;logsource: ...&#10;detection:&#10;  selection:&#10;    event_category: authentication&#10;  condition: selection"></textarea></div>
            <div><label>${esc(t('sigma_group'))}</label><input type="text" id="sigma-f-group" value="source" maxlength="100"></div>
            <div><label>${esc(t('sigma_threshold'))}</label><input type="number" id="sigma-f-threshold" value="1" min="1"></div>
        </div>
        <div id="sigma-preview" class="sigma-preview hidden"></div>
        <div class="sec-ai-btns"><button class="btn-secondary sec-ai-close" data-act="sigmaFormClose">${icon('close', 16)} ${esc(t('btn_cancel'))}</button>
            <button class="btn-secondary" data-act="sigmaPreview">${icon('eye', 16)} ${esc(t('sigma_btn_preview'))}</button>
            <button class="btn-primary" data-act="sigmaAdd">${icon('check', 16)} ${esc(t('sigma_btn_save'))}</button></div>`;
    el.classList.remove('hidden');
}

async function sigmaPreview() {
    const box = document.getElementById('sigma-preview');
    const d = await fetchJSON(`${API}/security/sigma/preview`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({yaml: document.getElementById('sigma-f-yaml').value})});
    box.classList.remove('hidden');
    if (!d || d.error) { box.innerHTML = `<p class="pk-err">${esc(t('sigma_refused'))} ${esc(jobNote(d && d.error || ''))}</p>`; return; }
    box.innerHTML = `<div><strong>${esc(d.title)}</strong> ${sigmaLevelChip(d.level)}${secAttackChips(d.attack)}</div>
        <div class="text-muted fs-08">${esc(t('sigma_th_query'))}</div><code class="sigma-q">${esc(d.query)}</code>${sigmaNote(d.note)}`;
}

async function sigmaAdd() {
    const d = await fetchJSON(`${API}/security/sigma`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({yaml: document.getElementById('sigma-f-yaml').value,
                              group_by: document.getElementById('sigma-f-group').value,
                              threshold: Number(document.getElementById('sigma-f-threshold').value)})});
    if (!d || d.error) {
        const box = document.getElementById('sigma-preview');
        box.classList.remove('hidden');
        box.innerHTML = `<p class="pk-err">${esc(t('sigma_refused'))} ${esc(jobNote(d && d.error || ''))}</p>`;
        return;
    }
    secMsg(t('sigma_saved'), 'ok');
    sigmaFormClose();
    sigmaLoad();
}

async function sigmaToggle(el) {
    const id = Number(el.dataset.id);
    // the state the box now shows is the one asked for (not a flip of a possibly stale list)
    const d = await fetchJSON(`${API}/security/sigma/${encodeURIComponent(id)}`, {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({enabled: el.checked})});
    if (d && d.error) secMsg(d.error, 'err');
    sigmaLoad();
}

async function sigmaTest(id) {
    btClose();
    const row = document.getElementById(`sigma-test-${id}`);
    row.classList.remove('hidden');
    row.firstElementChild.innerHTML = `<span class="spinner-text">${esc(t('sigma_testing'))}</span>`;
    const d = await fetchJSON(`${API}/security/sigma/${encodeURIComponent(id)}/test`, {method: 'POST'});
    if (!d || d.error) { row.firstElementChild.innerHTML = `<span class="pk-err">${esc(jobNote(d && d.error || ''))}</span>`; return; }
    const groups = d.rows.filter(x => x.entity !== '(Empty Value)').map(x => `<code>${esc(String(x.entity))}</code> ${formatNumber(x.count)}`).join(' · ');
    row.firstElementChild.innerHTML = `${esc(t('sigma_test_result').replace('{n}', formatNumber(d.total)))} ${groups}`;
}

function sigmaDelete(id) {
    const r = _sigma.rules.find(x => x.id === id);
    if (!r) return;
    showConfirm(t('asset_btn_delete'), t('sigma_delete_confirm').replace('{t}', esc(r.title)), async () => {
        const d = await fetchJSON(`${API}/security/sigma/${encodeURIComponent(id)}`, {method: 'DELETE'});
        if (d && d.error) secMsg(d.error, 'err');
        sigmaLoad();
    });
}

function sigmaFieldMapForm() {
    revUse('sigmamap');
    const text = Object.entries(_sigma.fieldMap).map(([a, b]) => `${a}=${b}`).join('\n');
    const el = document.getElementById('sec-s-form');
    el.innerHTML = `<p class="text-muted fs-085">${esc(t('sigma_fieldmap_help'))}</p>
        <textarea id="sigma-f-map" class="asset-import" rows="8" spellcheck="false" placeholder="EventID=event_code&#10;CommandLine=process_command_line&#10;Image=process_path&#10;TargetUserName=user_name&#10;IpAddress=source_ip">${esc(text)}</textarea>
        <div class="sec-ai-btns"><button class="btn-secondary sec-ai-close" data-act="sigmaFormClose">${icon('close', 16)} ${esc(t('btn_cancel'))}</button>
            <button class="btn-primary" data-act="sigmaFieldMapSave">${icon('check', 16)} ${esc(t('btn_save'))}</button></div>`;
    el.classList.remove('hidden');
}

async function sigmaFieldMapSave() {
    const d = await fetchJSON(`${API}/security/sigma-fieldmap`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({text: document.getElementById('sigma-f-map').value})});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    secMsg(t('sigma_fieldmap_saved').replace('{n}', d.fields).replace('{r}', d.reconverted), 'ok');
    sigmaFormClose();
    sigmaLoad();
}
