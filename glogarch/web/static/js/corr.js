/* jt-glogarch — correlation rules, and the backtest / observe panel they share with Sigma rules (added 1.49).
 * Titles, step names, queries and entities are user- or log-supplied: esc() everything. */

const _corr = {rules: [], max: 20, maxSteps: 8, ed: null, templates: null};
const _bt = {timer: null, det: '', view: ''};

function corrDur(min) {
    const n = Number(min) || 0;
    return n && n % 1440 === 0 ? t('corr_d').replace('{n}', n / 1440)
        : n && n % 60 === 0 ? t('corr_h').replace('{n}', n / 60) : t('corr_m').replace('{n}', n);
}

// "A ×30 → B ×1": the steps of a finding, or of a rule (count = what it asks for)
function corrChain(steps, order, finding) {
    return (steps || []).map(s => `<span class="corr-st${s.absent ? ' corr-st-no' : ''}">${s.absent ? `<span class="corr-no">${esc(t('corr_absent_tag'))}</span>` : ''}${esc(s.name)}${
        s.absent ? '' : finding ? ` <b>×${esc(formatNumber(s.count || 0))}</b>` : s.count > 1 ? ` <b>≥${esc(formatNumber(s.count))}</b>` : ''}</span>`)
        .join(`<span class="corr-arrow" aria-hidden="true">${order === 'any' ? '+' : '→'}</span>`);
}

async function corrLoad() {
    const tb = document.getElementById('sec-k-tbody');
    const d = await fetchJSON(`${API}/security/corr`);
    if (!d || d.error) { tb.innerHTML = `<tr><td colspan="6">${esc(d && d.error || '')}</td></tr>`; return; }
    _corr.rules = d.rules || [];
    _corr.max = d.max_rules;
    _corr.maxSteps = d.max_steps;
    document.getElementById('sec-k-total').textContent = t('sigma_total').replace('{n}', formatNumber(_corr.rules.length))
        .replace('{e}', formatNumber(d.enabled)).replace('{m}', formatNumber(d.max_rules));
    btRedraw(() => {
        tb.innerHTML = _corr.rules.length ? _corr.rules.map(_corrRow).join('')
            : `<tr><td colspan="6" class="text-muted">${esc(t('corr_empty'))}</td></tr>`;
    });
}

function _corrRow(r) {
    const det = `corr:${r.id}`;
    const last = r.last_run_at
        ? (r.last_error ? `<span class="pk-err fs-08">${esc(jobNote(r.last_error))}</span>`
            : `${esc(t('corr_last').replace('{n}', formatNumber(r.last_count || 0)))}<div class="text-muted fs-08">${esc(secUtc(r.last_run_at))}</div>${secTook(r.last_ms, r.last_queries)}${r.last_note ? sigmaNote(r.last_note) : ''}`)
        : '<span class="text-muted">—</span>';
    const btn = (act, args, ic, tip) => `<button type="button" class="btn-sm btn-secondary sec-ic" data-act="${act}" data-args="${esc(JSON.stringify(args))}" title="${esc(tip)}" aria-label="${esc(tip)}">${icon(ic, 15)}</button>`;
    return `<tr>
        <td><button type="button" class="corr-name" data-act="corrEdit" data-args="${esc(JSON.stringify([r.id]))}">${esc(r.title)}</button>${secAttackChips(r.attack)}
            <div class="text-muted fs-08">${esc(t('corr_by'))}${esc(t('sec_colon'))}<code>${esc(r.by)}</code> · ${esc(t('corr_window'))}${esc(t('sec_colon'))}${esc(corrDur(r.window))}</div></td>
        <td class="sec-sev-cell">${secSevBadge(r.severity)}</td>
        <td class="corr-steps-cell"><div class="corr-chain">${corrChain(r.steps, r.order)}</div></td>
        <td>${last}</td>
        <td class="sigma-en"><label class="tgl-switch"><input type="checkbox" role="switch" data-act-change="corrToggle" data-act-self data-id="${esc(String(r.id))}" ${r.enabled ? 'checked' : ''} aria-label="${esc(r.title)}"><span class="tgl-track" aria-hidden="true"></span><span class="tgl-label">${esc(t(r.enabled ? 'sigma_on' : 'sigma_off'))}</span></label>${btModeChip(det, r.mode, r.observed)}</td>
        <td class="sec-actions"><div class="sec-acts"><span class="sec-ics">${btn('corrEdit', [r.id], 'edit', t('corr_btn_edit'))}${btn('btOpen', [det, 'bt'], 'clock', t('bt_btn'))}${btn('corrDelete', [r.id], 'trash', t('asset_btn_delete'))}</span></div></td>
    </tr><tr class="sigma-test-row hidden" id="bt-row-corr-${esc(String(r.id))}"><td colspan="6"></td></tr>`;
}

async function corrToggle(el) {
    const d = await fetchJSON(`${API}/security/corr/${encodeURIComponent(el.dataset.id)}`, {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({enabled: el.checked})});
    if (d && d.error) secMsg(d.error, 'err');
    corrLoad();
}

function corrDelete(id) {
    const r = _corr.rules.find(x => x.id === id);
    if (!r) return;
    showConfirm(t('asset_btn_delete'), t('corr_delete_confirm').replace('{t}', esc(r.title)), async () => {
        const d = await fetchJSON(`${API}/security/corr/${encodeURIComponent(id)}`, {method: 'DELETE'});
        if (d && d.error) secMsg(d.error, 'err');
        if (_corr.ed && _corr.ed.id === id) corrClose();
        corrLoad();
    });
}

// --- examples -------------------------------------------------------------------

function _corrExample(x) {
    const tr = (k, own) => { const s = t(k); return s === k ? own : s; };
    return {...x, title: tr(`corr_tp_${x.id}`, x.title), description: tr(`corr_tp_${x.id}_d`, x.description),
            steps: x.steps.map((s, i) => ({...s, name: tr(`corr_tp_${x.id}_${i + 1}`, s.name)}))};
}

async function corrExamples() {
    const d = await fetchJSON(`${API}/security/corr/templates`);
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    _corr.ed = null;
    _corr.templates = d.templates.map(_corrExample);
    const el = document.getElementById('corr-form');
    el.innerHTML = `<p class="text-muted fs-085">${esc(t('corr_examples_help'))}</p><div class="corr-tps">${_corr.templates.map((x, i) => `<div class="corr-tp">
            <div class="corr-tp-h"><strong>${esc(x.title)}</strong>${secSevBadge(x.severity)}</div>
            <p class="text-muted fs-085">${esc(x.description)}</p>
            <div class="corr-chain">${corrChain(x.steps, x.order)}</div>
            <div class="corr-tp-f">${secAttackChips(x.attack)}<button type="button" class="btn-sm btn-secondary" data-act="corrUseExample" data-args="[${i}]">${icon('check', 14)} ${esc(t('corr_btn_use'))}</button></div>
        </div>`).join('')}</div>
        <div class="sec-ai-btns"><button type="button" class="btn-secondary" data-act="corrClose">${icon('close', 16)} ${esc(t('btn_close'))}</button></div>`;
    el.classList.remove('hidden');
}

function corrUseExample(i) {
    const {id, attack, ...rule} = _corr.templates[i];
    _corrOpen({id: 0, version: null, rule, mode: 'observe', view: 'form', versions: []});
}

// --- drafted by the LLM from a description (1.54) -----------------------------------

const _cd = {timer: null, text: ''};
const CD_STEPS = ['fields', 'ask', 'look', 'check', 'fix'];

async function corrDescribe() {
    _corr.ed = null;
    document.getElementById('corr-form').classList.remove('hidden');
    await _cdRefresh();
}

function _cdOpen() { return !!document.getElementById('cd-panel'); }

async function _cdRefresh() {
    clearTimeout(_cd.timer);
    const d = await fetchJSON(`${API}/security/corr/draft`);
    if (_corr.ed) return;                       // another rule was opened meanwhile
    _cdDraw(d || {});
    if (d && d.state === 'running') _cd.timer = setTimeout(() => { if (_cdOpen()) _cdRefresh(); }, 2000);
    else if (d && d.state === 'done' && d.result.rule) _cdUse(d);
}

function _cdDraw(d) {
    const run = d.state === 'running', r = d.result, old = document.getElementById('cd-text');
    if (old) _cd.text = old.value;
    if (run || (r && !_cd.text)) _cd.text = d.text;
    const state = run ? `<div class="cd-run"><span class="spinner-text">${esc(t('cd_step_' + (CD_STEPS.includes(d.step) ? d.step : 'ask')))}</span><span class="text-muted fs-085">${esc(t('cd_seconds').replace('{n}', formatNumber(d.seconds || 0)))}</span></div>`
        : d.state === 'failed' || d.error ? `<p class="pk-err">${esc(jobNote(d.error))}</p>`
        : r && !r.rule ? `<div class="cd-box"><strong>${esc(t('cd_cannot'))}</strong><p>${esc(_cdNames(r.cannot))}</p></div>` : '';
    const ex = run ? '' : `<div class="cd-ex"><span class="text-muted fs-085">${esc(t('cd_ex'))}</span>${[1, 2, 3].map(i => `<button type="button" class="al-chip" data-act="corrDescribeEx" data-args="[${i}]">${esc(t('cd_ex' + i))}</button>`).join('')}</div>`;
    document.getElementById('corr-form').innerHTML = `<div id="cd-panel"><div class="corr-ed-h"><h4>${esc(t('cd_title'))}</h4></div>
        <p class="text-muted fs-085">${esc(t('cd_help'))}</p>
        ${d.unavailable ? `<p class="pk-err fs-085">${esc(jobNote(d.unavailable))}</p>` : ''}
        <textarea id="cd-text" rows="3" maxlength="${Number(d.max_text) || 2000}" aria-label="${esc(t('cd_title'))}" placeholder="${esc(t('cd_ph'))}" ${run ? 'disabled' : ''}>${esc(_cd.text)}</textarea>
        ${ex}<div aria-live="polite">${state}</div>
        <div class="sec-ai-btns"><button type="button" class="btn-secondary sec-ai-close" data-act="corrClose">${icon('close', 16)} ${esc(t('btn_close'))}</button>
            ${run ? `<button type="button" class="btn-secondary" data-act="corrDescribeStop">${icon('pause', 16)} ${esc(t('cd_stop'))}</button>`
                  : `<button type="button" class="btn-primary" id="cd-go" data-act="corrDescribeGo" ${d.unavailable ? 'disabled' : ''}>${icon('chat', 16)} ${esc(t('cd_go'))}</button>`}</div></div>`;
}

// the model knows the built-in detections by id; people know them by name
function _cdNames(s) {
    return String(s || '').replace(/\b[a-z]+(?:_[a-z0-9]+)+\b/g, m => secDetTitle(m));
}

function corrDescribeEx(i) {
    const el = document.getElementById('cd-text');
    el.value = t('cd_ex' + i);
    el.focus();
}

async function corrDescribeGo() {
    const el = document.getElementById('cd-text'), btn = document.getElementById('cd-go');
    _cd.text = el.value.trim();
    btn.disabled = true;
    const d = await _corrPost('/draft', {text: _cd.text, lang: getLang()});
    if (!d || d.error) { _cdDraw({error: d && d.error || '', max_text: el.maxLength}); return; }
    _cdRefresh();
}

async function corrDescribeStop() {
    clearTimeout(_cd.timer);
    await _corrPost('/draft/cancel', {});
    _cdRefresh();
}

// the draft opens in the editor in observe mode, tested at once over the last 24 hours; saving is the reader's step
async function _cdUse(d) {
    const {rule, attack, ...ai} = d.result;
    _cd.text = '';
    _corrOpen({id: 0, version: null, rule, mode: 'observe', view: 'form', versions: [], ai: {...ai, text: d.text}});
    await _corrPost('/draft/cancel', {});       // it is on the screen now: not offered a second time
    if (!ai.problems.length) corrTest();
}

function _cdNote(ai) {
    const list = (key, rows, cls) => rows.length ? `<div class="${cls}"><strong>${esc(t(key))}</strong><ul>${rows.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : '';
    return `<div class="cd-box"><p><strong>${esc(t('cd_from'))}</strong>${esc(ai.text)}</p>
        ${list('cd_problems', ai.problems.map(jobNote), 'cd-bad')}${list('cd_assumed', ai.assumptions, '')}
        <p class="text-muted fs-08">${esc(t('cd_check').replace('{m}', ai.model))}</p></div>`;
}

// --- editor ---------------------------------------------------------------------

const _corrStep = () => ({name: '', query: '', count: 1, distinct: null, absent: false, within: null, by: ''});

function corrNew() {
    _corrOpen({id: 0, version: null, mode: 'observe', view: 'form', versions: [],
        rule: {title: '', description: '', severity: 'medium', by: 'user_name', window: 60, order: 'sequence', tags: [],
               steps: [_corrStep(), _corrStep()]}});
}

function corrImport() {
    _corrOpen({id: 0, version: null, mode: 'observe', view: 'yaml', yaml: '', versions: [], rule: null});
}

async function corrEdit(id) {
    const d = await fetchJSON(`${API}/security/corr/${encodeURIComponent(id)}`);
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    _corrOpen({id: d.id, version: d.version, rule: d.rule, mode: d.mode, view: 'form', yaml: d.yaml, versions: d.versions});
}

function _corrOpen(ed) {
    _corr.ed = ed;
    _corrDraw();
    const el = document.getElementById('corr-form');
    el.classList.remove('hidden');
    el.scrollIntoView({block: 'nearest'});
}

function corrClose() {
    _corr.ed = null;
    clearTimeout(_cd.timer);
    const el = document.getElementById('corr-form');
    el.classList.add('hidden');
    el.innerHTML = '';
}

function _corrStepCard(s, i, n, order) {
    const seq = order === 'sequence', v = x => esc(String(x == null ? '' : x));
    const ib = (act, args, ic, key, off) => `<button type="button" class="btn-sm btn-secondary sec-ic" data-act="${act}" data-args="${esc(JSON.stringify(args))}" ${off ? 'disabled' : ''} title="${esc(t(key))}" aria-label="${esc(t(key))}">${icon(ic, 14)}</button>`;
    const showWithin = seq && i > 0 && !(s.absent && i < n - 1);
    return `<div class="corr-card" data-step="${i}">
        <div class="corr-card-h"><span class="corr-no-n">${i + 1}</span>
            <input type="text" data-k="name" maxlength="80" value="${v(s.name)}" placeholder="${esc(t('corr_f_step_name'))}" aria-label="${esc(t('corr_f_step_name'))}">
            <label class="tgl-switch"><input type="checkbox" role="switch" data-k="absent" data-act-change="corrRedraw" data-act-self ${s.absent ? 'checked' : ''} ${seq && i === 0 ? 'disabled' : ''}><span class="tgl-track" aria-hidden="true"></span><span class="tgl-label">${esc(t('corr_f_absent'))}</span></label>
            <span class="sec-ics">${ib('corrStepMove', [i, -1], 'chevron_up', 'corr_up', i === 0)}${ib('corrStepMove', [i, 1], 'chevron_down', 'corr_down', i === n - 1)}${ib('corrStepDel', [i], 'trash', 'corr_step_del', n === 1)}</span></div>
        <div class="sec-form">
            <div class="sec-wide"><label>${esc(t('sigma_th_query'))}</label><textarea data-k="query" rows="2" spellcheck="false" placeholder="event_category:authentication AND event_outcome:failure">${v(s.query)}</textarea></div>
            <div><label>${esc(t(s.absent ? 'corr_f_count_absent' : 'corr_f_count'))}</label><input type="number" data-k="count" min="1" value="${v(s.count || 1)}"></div>
            ${s.absent ? '' : `<div><label>${esc(t('corr_f_dfield'))}</label><input type="text" data-k="dfield" maxlength="100" value="${v(s.distinct && s.distinct.field)}" placeholder="source_ip"></div>
            <div><label>${esc(t('corr_f_dcount'))}</label><input type="number" data-k="dcount" min="2" value="${v(s.distinct && s.distinct.count)}"></div>`}
            ${showWithin ? `<div><label>${esc(t(s.absent ? 'corr_f_wait' : 'corr_f_within'))}</label><input type="number" data-k="within" min="1" value="${v(s.within)}" placeholder="${esc(t('corr_f_within_ph'))}"></div>` : ''}
            <div><label>${esc(t('corr_f_step_by'))}</label><input type="text" data-k="by" maxlength="100" value="${v(s.by)}" placeholder="${esc(t('corr_f_step_by_ph'))}"></div>
        </div></div>`;
}

function _corrDraw() {
    const ed = _corr.ed, el = document.getElementById('corr-form');
    if (!ed) return;
    const opt = (list, cur) => list.map(([k, l]) => `<option value="${k}" ${k === cur ? 'selected' : ''}>${esc(l)}</option>`).join('');
    const tab = (k, ic, key) => `<button type="button" class="sub-tab${ed.view === k ? ' active' : ''}" role="tab" aria-selected="${ed.view === k}" data-act="corrView" data-arg="${k}"><span>${icon(ic, 15)} ${esc(t(key))}</span></button>`;
    const r = ed.rule;
    const body = ed.view === 'yaml'
        ? `<div class="sec-form"><div class="sec-wide"><label>${esc(t('corr_f_yaml'))}</label><textarea id="corr-yaml" class="asset-import sigma-yaml" rows="18" spellcheck="false" placeholder="title: ...&#10;by: user_name&#10;window: 60m&#10;order: sequence&#10;steps:&#10;  - name: ...&#10;    query: event_outcome:failure&#10;    count: 10">${esc(ed.yaml || '')}</textarea></div></div>`
        : `<div class="sec-form corr-top">
            <div class="corr-top-t"><label>${esc(t('case_th_title'))}</label><input type="text" id="corr-title" maxlength="200" value="${esc(r.title)}"></div>
            <div class="corr-top-g"><label>${esc(t('corr_f_tags'))}</label><input type="text" id="corr-tags" maxlength="400" value="${esc((r.tags || []).join(', '))}" placeholder="attack.t1110"></div>
            <div><label>${esc(t('sec_th_severity'))}</label><select id="corr-sev">${opt(['high', 'medium', 'low'].map(k => [k, t('sec_sev_' + k)]), r.severity)}</select></div>
            <div><label>${esc(t('corr_f_by'))}</label><input type="text" id="corr-by" maxlength="100" value="${esc(r.by)}"></div>
            <div><label>${esc(t('corr_f_window'))}</label><input type="number" id="corr-window" min="1" value="${esc(String(r.window))}"></div>
            <div><label>${esc(t('corr_f_order'))}</label><select id="corr-order" data-act-change="corrRedraw">${opt([['sequence', t('corr_o_sequence')], ['any', t('corr_o_any')]], r.order)}</select></div>
            <div><label>${esc(t('corr_f_mode'))}</label><select id="corr-mode">${opt([['observe', t('rule_m_observe')], ['active', t('rule_m_active')]], ed.mode)}</select></div>
            <div class="sec-wide"><label>${esc(t('corr_f_desc'))}</label><textarea id="corr-desc" rows="2" maxlength="2000">${esc(r.description || '')}</textarea></div>
        </div>
        <p class="text-muted fs-085">${esc(t('corr_by_help'))}</p>
        <div id="corr-steps">${r.steps.map((s, i) => _corrStepCard(s, i, r.steps.length, r.order)).join(`<div class="corr-then">${esc(t(r.order === 'any' ? 'corr_and' : 'corr_then'))}</div>`)}</div>
        <button type="button" class="btn-sm btn-secondary corr-add" data-act="corrStepAdd" ${r.steps.length >= _corr.maxSteps ? 'disabled' : ''}>${icon('plus', 14)} ${esc(t('corr_step_add'))}</button>`;
    el.innerHTML = `<div class="corr-ed-h"><h4>${esc(ed.id ? t('corr_ed_edit').replace('{v}', ed.version) : t('corr_ed_new'))}</h4>
            <div class="sub-tabs" role="tablist">${tab('form', 'edit', 'corr_v_form')}${tab('yaml', 'log', 'corr_v_yaml')}</div>
            ${ed.id ? `<a class="btn-secondary btn-sm sec-c-new corr-dl" href="${API}/security/corr/${encodeURIComponent(ed.id)}/export" download>${icon('download', 14)} ${esc(t('corr_btn_export'))}</a>` : ''}</div>
        ${ed.ai ? _cdNote(ed.ai) : ''}${body}
        <div id="corr-result" class="sigma-preview hidden" aria-live="polite"></div>
        <div class="sec-ai-btns"><button type="button" class="btn-secondary sec-ai-close" data-act="corrClose">${icon('close', 16)} ${esc(t('btn_cancel'))}</button>
            <button type="button" class="btn-secondary" id="corr-test-btn" data-act="corrTest">${icon('play', 16)} ${esc(t('sigma_btn_test'))}</button>
            <button type="button" class="btn-primary" data-act="corrSave">${icon('check', 16)} ${esc(t(ed.id ? 'btn_save' : 'sigma_btn_save'))}</button></div>
        ${ed.versions.length > 1 ? `<div class="corr-vers"><h4>${esc(t('corr_versions'))}</h4>${ed.versions.map((v, i) => `<div class="corr-ver">
            <b>v${esc(String(v.version))}</b><span class="text-muted fs-085">${esc(secUtc(v.saved_at))} · ${esc(v.saved_by || '—')}${v.note ? ` · ${esc(t('corr_ver_from').replace('{v}', v.note))}` : ''}</span>
            ${i ? `<span class="corr-ver-b"><button type="button" class="btn-sm btn-secondary" data-act="corrDiff" data-args="[${i}]">${icon('eye', 14)} ${esc(t('corr_btn_diff'))}</button><button type="button" class="btn-sm btn-secondary" data-act="corrBack" data-args="[${Number(v.version)}]">${icon('refresh', 14)} ${esc(t('corr_btn_back'))}</button></span>` : `<span class="corr-ver-b text-muted fs-085">${esc(t('corr_ver_now'))}</span>`}
            <div class="corr-diff hidden" id="corr-diff-${i}"></div></div>`).join('')}</div>` : ''}`;
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

// what the form shows now, into _corr.ed
function _corrRead() {
    const ed = _corr.ed, g = id => document.getElementById(id).value;
    if (ed.view === 'yaml') { ed.yaml = g('corr-yaml'); return; }
    const num = x => x === '' ? null : Number(x);
    ed.mode = g('corr-mode');
    ed.rule = {title: g('corr-title'), severity: g('corr-sev'), by: g('corr-by').trim(), window: g('corr-window'), order: g('corr-order'),
        description: g('corr-desc'), tags: g('corr-tags').split(/[,\s]+/).filter(Boolean),
        steps: [...document.querySelectorAll('#corr-steps .corr-card')].map((c, i) => {
            const k = n => c.querySelector(`[data-k="${n}"]`), old = ed.rule.steps[i] || {}, val = n => k(n) ? k(n).value.trim() : null;
            const df = val('dfield'), dc = val('dcount');
            return {name: val('name'), query: val('query'), absent: k('absent').checked && !k('absent').disabled, count: num(val('count')) || 1,
                distinct: df === null ? null : (df || dc) ? {field: df, count: num(dc)} : null,
                within: k('within') ? num(val('within')) : old.within, by: val('by')};
        })};
}

function _corrChange(fn) { _corrRead(); fn(_corr.ed.rule); _corrDraw(); }
function corrRedraw() { _corrChange(() => {}); }
function corrStepAdd() { _corrChange(r => r.steps.push(_corrStep())); }
function corrStepDel(i) { _corrChange(r => r.steps.splice(i, 1)); }
function corrStepMove(i, d) { _corrChange(r => { const [s] = r.steps.splice(i, 1); r.steps.splice(i + d, 0, s); }); }

function _corrPost(path, body) {
    return fetchJSON(`${API}/security/corr${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
}

function _corrBody() {
    _corrRead();
    const ed = _corr.ed;
    return ed.view === 'yaml' ? {yaml: ed.yaml} : {rule: ed.rule, mode: ed.mode};
}

function _corrSay(html) {
    const box = document.getElementById('corr-result');
    if (!box) return;
    box.innerHTML = html;
    box.classList.remove('hidden');
}
function _corrFail(d) { _corrSay(`<span class="pk-err">${esc(jobNote(d && d.error || ''))}</span>`); }

// form and YAML follow each other through the server, so both always show the same checked rule
async function corrView(which) {
    const ed = _corr.ed;
    if (!ed || ed.view === which) return;
    const body = _corrBody();
    if (which === 'form' && !String(ed.yaml || '').trim() && !ed.rule) { corrNew(); return; }
    const d = await _corrPost('/preview', body);
    if (_corr.ed !== ed) return;
    if (!d || d.error) { _corrFail(d); return; }
    Object.assign(ed, {rule: d.rule, mode: d.mode, yaml: d.yaml, view: which});
    _corrDraw();
}

async function corrTest() {
    const ed = _corr.ed, btn = document.getElementById('corr-test-btn');
    const body = _corrBody();
    btn.disabled = true;
    _corrSay(`<span class="spinner-text">${esc(t('corr_testing'))}</span>`);
    const d = await _corrPost('/test', body);
    btn.disabled = false;
    if (_corr.ed !== ed) return;
    if (!d || d.error) { _corrFail(d); return; }
    const steps = d.steps.map((s, i) => `<div class="corr-tr"><span class="corr-no-n">${i + 1}</span><span>${esc(s.name)}</span><span class="text-muted">${
        esc(s.absent ? t('corr_t_absent') : s.entities == null ? '—' : t('corr_t_reached').replace('{n}', formatNumber(s.entities)))}</span></div>`).join('');
    const hits = d.hits.map(h => `<div class="corr-hit"><code>${esc(h.entity)}</code><span class="corr-chain">${corrChain(h.corr_steps, 'sequence', true)}</span><span class="text-muted fs-08">${esc(secUtc(h.corr_from))} → ${esc(secUtc(h.corr_to))}</span></div>`).join('');
    _corrSay(`<div class="corr-res-h ${d.total ? '' : 'text-muted'}">${esc(t(d.total ? 'corr_t_total' : 'corr_t_none').replace('{n}', formatNumber(d.total)))}</div>${steps}${hits}${(d.notes || []).map(sigmaNote).join('')}`);
}

async function corrSave() {
    const ed = _corr.ed, body = _corrBody();
    if (ed.id) body.version = ed.version;
    const d = await _corrPost(ed.id ? `/${encodeURIComponent(ed.id)}` : '', body);
    if (!d || d.error) { _corrFail(d); return; }
    secMsg(t(ed.id ? 'corr_saved' : 'corr_added'), 'ok');
    corrClose();
    corrLoad();
}

function corrBack(v) {
    const id = _corr.ed.id;
    showConfirm(t('corr_btn_back'), t('corr_back_confirm').replace('{v}', v), async () => {
        const d = await _corrPost(`/${encodeURIComponent(id)}/rollback`, {version: v});
        if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
        secMsg(t('corr_saved'), 'ok');
        corrLoad();
        corrEdit(id);
    });
}

// line diff (longest common subsequence): '-' = only in a, '+' = only in b
function lineDiff(a, b) {
    const x = a.split('\n'), y = b.split('\n'), L = Array.from({length: x.length + 1}, () => new Array(y.length + 1).fill(0));
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--)
        L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    const out = [];
    let i = 0, j = 0;
    while (i < x.length || j < y.length) {
        if (i < x.length && j < y.length && x[i] === y[j]) { out.push([' ', x[i]]); i++; j++; }
        else if (i < x.length && (j >= y.length || L[i + 1][j] >= L[i][j + 1])) out.push(['-', x[i++]]);
        else out.push(['+', y[j++]]);
    }
    return out;
}

function corrDiff(i) {
    const box = document.getElementById(`corr-diff-${i}`), vs = _corr.ed.versions;
    if (!box.classList.toggle('hidden')) {
        box.innerHTML = `<div class="text-muted fs-08">${esc(t('corr_diff_help').replace('{a}', vs[i].version).replace('{b}', vs[0].version))}</div><pre>${
            lineDiff(vs[i].yaml.trimEnd(), vs[0].yaml.trimEnd()).map(([m, l]) => `<span class="${m === '-' ? 'df-del' : m === '+' ? 'df-add' : ''}">${m} ${esc(l)}</span>`).join('\n')}</pre>`;
    }
}

// --- backtest and observe mode, for a correlation or a Sigma rule ---------------

function btModeChip(det, mode, seen) {
    const obs = mode === 'observe';
    return `<button type="button" class="rule-mode${obs ? ' rule-mode-obs' : ''}" data-act="btOpen" data-args="${esc(JSON.stringify([det, 'obs']))}" title="${esc(t(obs ? 'rule_m_observe_d' : 'rule_m_active_d'))}">${icon(obs ? 'eye' : 'bell', 12)} ${esc(t(obs ? 'rule_m_observe' : 'rule_m_active'))}${obs && seen ? ` · ${esc(formatNumber(seen))}` : ''}</button>`;
}

function _btRow(det) {
    const [kind, id] = det.split(':');
    return document.getElementById(`${kind === 'corr' ? 'bt-row-corr' : 'sigma-test'}-${id}`);
}

function btStop() { clearTimeout(_bt.timer); _bt.timer = null; _bt.det = ''; _bt.view = ''; }

// draw a rule list again and open the same panel in it, if one was open
function btRedraw(draw) {
    const {det, view} = _bt;
    btStop();
    draw();
    if (det) btOpen(det, view);
}

function btClose() {
    const row = _bt.det && _btRow(_bt.det);
    if (row) { row.classList.add('hidden'); row.firstElementChild.innerHTML = ''; }
    btStop();
}

function btOpen(det, view) {
    const same = _bt.det === det && _bt.view === view;
    btClose();
    const row = _btRow(det);
    if (same || !row) return;
    _bt.det = det;
    _bt.view = view;
    row.classList.remove('hidden');
    row.firstElementChild.innerHTML = `<span class="spinner-text">${esc(t('loading'))}</span>`;
    (view === 'obs' ? _btObserved : btRefresh)(det);
}

// put it in the open panel, unless the reader has opened another one meanwhile
function _btPut(det, view, html) {
    const row = _btRow(det);
    if (_bt.det !== det || _bt.view !== view || !row) return false;
    row.firstElementChild.innerHTML = `<div class="bt-box">${html}</div>`;
    return true;
}

async function _btObserved(det) {
    const d = await fetchJSON(`${API}/security/rule-observed?detector=${encodeURIComponent(det)}`);
    if (!d || d.error) { _btPut(det, 'obs', `<span class="pk-err">${esc(d && d.error || '')}</span>`); return; }
    const obs = d.mode === 'observe';
    const rows = d.rows.map(r => `<tr><td><code>${esc(r.entity)}</code></td><td>${secStats(r.metrics, true, det)}</td><td>${secDT(r.first_seen)}</td><td>${secDT(r.last_seen)}</td>
        <td>${/^https?:\/\//.test(r.graylog_url || '') ? `<a class="btn-sm btn-secondary sec-ic" href="${esc(r.graylog_url)}" target="_blank" rel="noopener noreferrer" title="${esc(t('sec_open_graylog'))}" aria-label="${esc(t('sec_open_graylog'))}">${icon('search', 15)}</a>` : ''}</td></tr>`).join('');
    _btPut(det, 'obs', `<div class="bt-h"><strong>${esc(t(obs ? 'rule_m_observe' : 'rule_m_active'))}</strong><span class="text-muted">${esc(t(obs ? 'rule_m_observe_d' : 'rule_m_active_d'))}</span>
            <button type="button" class="btn-sm ${obs ? 'btn-primary' : 'btn-secondary'} sec-c-new" data-act="ruleSetMode" data-args="${esc(JSON.stringify([det, obs ? 'active' : 'observe']))}">${icon(obs ? 'bell' : 'eye', 14)} ${esc(t(obs ? 'rule_btn_live' : 'rule_btn_observe'))}</button></div>
        ${rows ? `<div class="table-wrap"><table class="sec-table bt-table"><thead><tr><th>${esc(t('sec_th_entity'))}</th><th>${esc(t('bt_th_what'))}</th><th>${esc(t('sec_th_first'))}</th><th>${esc(t('sec_th_last'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
            : `<p class="text-muted">${esc(t(obs ? 'rule_obs_none' : 'rule_obs_none_live'))}</p>`}`);
}

function ruleSetMode(det, mode) {
    const go = async () => {
        const [kind, id] = det.split(':');
        const d = await fetchJSON(`${API}/security/${kind}/${encodeURIComponent(id)}`, {method: 'POST',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify({mode})});
        if (d && d.error) { secMsg(d.error, 'err'); return; }
        secMsg(t(mode === 'active' ? 'rule_now_live' : 'rule_now_observe'), 'ok');
        if (kind === 'corr') corrLoad(); else sigmaLoad();
    };
    if (mode === 'active') showConfirm(t('rule_btn_live'), t('rule_live_confirm'), go); else go();
}

// one bar per day: incidents that would have been opened; a day not read is drawn apart from a day with none
function btBars(days) {
    if (!days.length) return '';
    const W = 720, H = 96, n = days.length, gap = n > 60 ? 1 : 2, bw = (W - gap * (n - 1)) / n;
    const max = Math.max(1, ...days.map(d => d.incidents || 0));
    return `<svg class="bt-chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(t('bt_chart'))}">` + days.map((d, i) => {
        const x = (i * (bw + gap)).toFixed(2), w = bw.toFixed(2), v = d.incidents || 0;
        const h = v ? Math.max(3, v / max * (H - 6)) : d.read ? 1 : H - 6;
        const tip = `${d.day}\n${d.read ? t('bt_day').replace('{i}', formatNumber(v)).replace('{h}', formatNumber(d.hits || 0)) : t('bt_day_unread')}`;
        return `<g><title>${esc(tip)}</title><rect class="bt-bar${d.read ? v ? '' : ' bt-zero' : ' bt-unread'}" x="${x}" y="${(H - h).toFixed(1)}" width="${w}" height="${h.toFixed(1)}"/><rect x="${x}" y="0" width="${w}" height="${H}" fill="transparent"/></g>`;
    }).join('') + '</svg>';
}

function btResult(last) {
    const r = last.result, tile = (k, v, sub) => `<div class="bt-tile"><span>${esc(t(k))}</span><b>${esc(v)}</b>${sub ? `<small>${esc(sub)}</small>` : ''}</div>`;
    const days = r.per_day, max = Math.max(0, ...days.map(d => d.incidents || 0));
    const ents = r.top.slice(0, 10).map(e => `<tr><td><code>${esc(e.entity)}</code></td><td>${formatNumber(e.incidents)}</td><td>${formatNumber(e.hits)}</td><td>${secDT(e.first)}</td><td>${secDT(e.last)}</td></tr>`).join('');
    const samples = r.samples.slice(0, 5).map(s => `<div class="corr-hit"><code>${esc(s.entity)}</code><span class="corr-chain">${corrChain(s.steps, 'sequence', true)}</span><span class="text-muted fs-08">${esc(secUtc(s.at))}</span></div>`).join('');
    return `<div class="text-muted fs-085">${esc(t('bt_ran').replace('{n}', last.days).replace('{t}', secUtc(last.ran_at)).replace('{u}', last.ran_by || '—').replace('{q}', formatNumber(r.queries)).replace('{s}', formatNumber(Math.round(r.seconds))))}</div>
        ${last.outdated ? sigmaNote(t('bt_outdated')) : ''}${r.stopped ? sigmaNote(r.stopped) : ''}
        <div class="bt-tiles">${tile('bt_t_inc', formatNumber(r.incidents), t('bt_t_inc_d'))}${tile('bt_t_avg', String(r.per_day_avg), t('bt_t_avg_d').replace('{n}', formatNumber(r.days_read)))}${tile('bt_t_hits', formatNumber(r.hits), t('bt_t_hits_d'))}${tile('bt_t_ent', formatNumber(r.entities), t('bt_t_ent_d'))}</div>
        <div class="bt-chart-h"><span>${esc(t('bt_chart'))}</span><span class="text-muted">${esc(t('bt_max').replace('{n}', formatNumber(max)))}</span></div>
        ${btBars(days)}<div class="bt-axis"><span>${esc(days.length ? days[0].day : '')}</span><span>${esc(days.length ? days[days.length - 1].day : '')}</span></div>
        ${ents ? `<div class="table-wrap"><table class="sec-table bt-table"><thead><tr><th>${esc(t('sec_th_entity'))}</th><th>${esc(t('bt_t_inc'))}</th><th>${esc(t('bt_t_hits'))}</th><th>${esc(t('sec_th_first'))}</th><th>${esc(t('sec_th_last'))}</th></tr></thead><tbody>${ents}</tbody></table></div>` : `<p class="text-muted">${esc(t('bt_none'))}</p>`}
        ${samples ? `<div class="bt-chart-h"><span>${esc(t('bt_samples'))}</span></div>${samples}` : ''}
        ${(r.notes || []).map(sigmaNote).join('')}`;
}

async function btRefresh(det) {
    const d = await fetchJSON(`${API}/security/backtest?detector=${encodeURIComponent(det)}`);
    if (!d || d.error) { _btPut(det, 'bt', `<span class="pk-err">${esc(d && d.error || '')}</span>`); return; }
    const c = d.current, run = c && c.status === 'running';
    const btns = d.days.map(n => `<button type="button" class="btn-sm btn-secondary" data-act="btStart" data-args="${esc(JSON.stringify([det, n]))}" ${run || d.busy ? 'disabled' : ''}>${esc(t('bt_days').replace('{n}', n))}</button>`).join('');
    const pct = run ? Math.round(c.done_days / c.days * 100) : 0;
    const state = run ? `<div class="bt-run"><div class="progress-bar"><div class="progress-fill" id="bt-fill"></div></div>
            <span>${esc(t(c.waiting ? 'bt_waiting' : 'bt_running').replace('{a}', c.done_days).replace('{b}', c.days))}</span>
            <button type="button" class="btn-sm btn-secondary" data-act="btCancel">${icon('close', 14)} ${esc(t('bt_stop'))}</button></div>`
        : c && c.status === 'error' ? `<p class="pk-err">${esc(jobNote(c.error))}</p>`
        : c && c.status === 'cancelled' ? `<p class="text-muted">${esc(t('bt_cancelled'))}</p>`
        : d.busy ? `<p class="text-muted">${esc(t('bt_busy'))}</p>` : '';
    if (!_btPut(det, 'bt', `<div class="bt-h"><strong>${esc(t('bt_btn'))}</strong><span class="text-muted">${esc(t('bt_help'))}</span><span class="bt-days sec-c-new">${btns}</span></div>${state}${d.last && !run ? btResult(d.last) : ''}`)) return;
    const fill = document.getElementById('bt-fill');
    if (fill) fill.style.width = `${pct}%`;
    if (run || d.busy) _bt.timer = setTimeout(() => btRefresh(det), run ? 1500 : 5000);
}

async function btStart(det, days) {
    const d = await fetchJSON(`${API}/security/backtest`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({detector: det, days})});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    clearTimeout(_bt.timer);
    btRefresh(det);
}

async function btCancel() {
    await fetchJSON(`${API}/security/backtest`, {method: 'DELETE'});
}
