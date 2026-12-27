/* jt-glogarch — AI verdicts tab, the investigation's steps, and the site's notes for the AI (added 1.51).
 * Steps, notes and corrections hold log-derived, model-written or typed text: always esc(). */

const _sai = {days: 90, q: null, notes: [], edit: null, max: 500};
const SAI_VERDICTS = ['malicious', 'suspicious', 'benign', 'unclear'];

function saiLoad() {
    huntLoad();
    saiQuality();
    knLoad();
}

function saiPct(a, b) { return a + b ? `${Math.round(100 * a / (a + b))}%` : '—'; }

async function saiQuality() {
    const el = document.getElementById('sai-quality');
    if (!el) return;
    const d = await fetchJSON(`${API}/security/ai-quality?days=${_sai.days}`);
    if (!d || d.error) { el.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}</p>`; return; }
    _sai.q = d;
    const done = d.total - d.failed;
    const kpi = (label, val, note) => `<div class="sai-kpi"><div class="sai-kpi-l">${esc(label)}</div><div class="sai-kpi-v">${esc(val)}</div><div class="text-muted fs-08">${esc(note || '')}</div></div>`;
    const kpis = `<div class="sai-kpis">
        ${kpi(t('sai_k_done'), formatNumber(done), t('sai_k_done_n').replace('{a}', formatNumber(d.auto_runs)).replace('{f}', formatNumber(d.failed)))}
        ${kpi(t('sai_k_right'), saiPct(d.right, d.wrong), t('sai_k_right_n').replace('{a}', formatNumber(d.right)).replace('{b}', formatNumber(d.right + d.wrong)))}
        ${kpi(t('sai_k_time'), done ? t('sai_secs').replace('{n}', Math.round(d.avg_ms / 1000)) : '—', t('sai_k_time_n').replace('{n}', formatNumber(d.tokens)))}
        ${kpi(t('sai_k_unverified'), formatNumber(d.unverified), t('sai_k_unverified_n'))}</div>`;
    const vrows = SAI_VERDICTS.filter(v => d.verdicts[v]).map(v => {
        const x = d.verdicts[v];
        return `<tr><td>${secVerdictChip(v)}</td><td class="num">${formatNumber(x.n)}</td><td class="num">${formatNumber(x.right)}</td><td class="num">${formatNumber(x.wrong)}</td><td class="num">${saiPct(x.right, x.wrong)}</td></tr>`;
    }).join('');
    const mrows = d.models.map(m => `<tr><td class="sai-model"><code>${esc(m.model || '—')}</code></td><td class="num">${formatNumber(m.n)}</td><td class="num">${formatNumber(m.failed || 0)}</td>
        <td class="num">${saiPct(m.n_right || 0, m.n_wrong || 0)}</td><td class="num">${m.ms ? esc(t('sai_secs').replace('{n}', Math.round(m.ms / 1000))) : '—'}</td><td class="num">${formatNumber(m.tokens || 0)}</td></tr>`).join('');
    const th = (...k) => k.map((x, i) => `<th${i ? ' class="num"' : ''}>${esc(t(x))}</th>`).join('');
    const tables = d.total ? `<div class="sai-two">
        <div class="table-wrap"><table class="sec-table"><thead><tr>${th('sai_th_verdict', 'sai_th_n', 'sai_th_right', 'sai_th_wrong', 'sai_th_rate')}</tr></thead><tbody>${vrows}</tbody></table></div>
        <div class="table-wrap"><table class="sec-table"><thead><tr>${th('sai_th_model', 'sai_th_n', 'sai_th_failed', 'sai_th_rate', 'sai_th_time', 'sai_th_tokens')}</tr></thead><tbody>${mrows}</tbody></table></div></div>`
        : `<p class="text-muted">${esc(t('sai_none'))}</p>`;
    const corr = d.corrections.length ? `<h4 class="sai-h4">${esc(t('sai_corrections'))}</h4><div class="table-wrap"><table class="sec-table"><thead><tr>
        <th>${esc(t('sai_th_incident'))}</th><th>${esc(t('sai_th_said'))}</th><th>${esc(t('sai_th_should'))}</th><th>${esc(t('sai_th_note'))}</th></tr></thead><tbody>${d.corrections.map(c =>
        `<tr><td><button type="button" class="link-btn" data-act="saiOpen" data-args="[${Number(c.incident_id)}]">#${Number(c.incident_id)}</button> ${esc(c.detector ? secDetTitle(c.detector, c.detector_title) : '')}<div class="fs-08"><code>${esc(c.entity || '')}</code></div></td>
        <td>${secVerdictChip(c.verdict)}</td><td>${c.feedback_verdict ? secVerdictChip(c.feedback_verdict) : '—'}</td>
        <td class="sup-reason">${esc(c.feedback_note || '')}<div class="text-muted fs-08">${esc(c.feedback_by || '')} · ${esc(secUtc(c.feedback_at))}</div></td></tr>`).join('')}</tbody></table></div>` : '';
    const state = !d.analysis_enabled ? t('sec_s_ai_off')
        : `${t(d.auto ? 'sai_auto_on' : 'sai_auto_off')}${getLang() === 'en' ? ' ' : ''}${t(d.investigate ? 'sai_inv_on' : 'sai_inv_off')}`;
    el.innerHTML = `<p class="text-muted fs-085">${esc(state)}</p>${kpis}${tables}${corr}`;
}

function saiDays() {
    _sai.days = Number(document.getElementById('sai-days').value) || 90;
    saiQuality();
}

// an incident named in the corrections: its analysis, over whichever list is loaded
async function saiOpen(id) {
    if (!_sec.rows[id]) {
        const d = await fetchJSON(`${API}/security/incidents/${id}`);
        if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
        _sec.rows[id] = d.incident || d;
    }
    secOpenAi(id);
}

// ---- steps of an investigation -------------------------------------------------------

function invKey(k) {
    const by = k.startsWith('by_');
    const s = t('inv_k_' + k);
    if (s !== 'inv_k_' + k) return s;
    return by ? t('inv_by').replace('{f}', k.slice(3)) : k.replace(/_/g, ' ');
}

function invVal(v) {
    if (Array.isArray(v)) {
        if (!v.length) return esc(t('inv_nothing'));
        return v.map(x => {
            if (x && typeof x === 'object' && 'value' in x) return `<code>${esc(String(x.value))}</code> ×${formatNumber(x.count)}`;
            if (x && typeof x === 'object' && x.id && x.detector) return `<span class="u-nowrap">#${Number(x.id)}</span> ${esc(secDetTitle(x.detector, x.detection))} <code>${esc(x.entity || '')}</code>`;
            return esc(typeof x === 'object' ? JSON.stringify(x) : String(x));
        }).join(getLang() === 'en' ? '; ' : '；');
    }
    if (v && typeof v === 'object') return Object.keys(v).map(k => `${esc(invKey(k))}${esc(t('sec_colon'))}${invVal(v[k])}`).join(getLang() === 'en' ? '; ' : '；');
    if (typeof v === 'number') return formatNumber(v);
    return esc(String(v == null ? '—' : v));
}

function invResult(s) {
    if (s.error) return `<div class="pk-err fs-085">${esc(t('inv_step_failed'))} ${esc(jobNote(s.error))}</div>`;
    const r = s.result;
    if (!r || typeof r !== 'object') return `<div class="fs-085 inv-raw">${esc(String(r == null ? '' : r))}</div>`;
    return `<div class="inv-res">${Object.keys(r).map(k =>
        `<div><span class="text-muted">${esc(invKey(k))}</span><span>${k === 'note' ? esc(jobNote(String(r[k]))) : invVal(r[k])}</span></div>`).join('')}</div>`;
}

function invSteps(inv) {
    if (!inv) return '';
    const ended = inv.ended ? t('inv_end_' + inv.ended) : '';
    const head = t('inv_head').replace('{n}', inv.steps.length).replace('{r}', inv.rounds).replace('{q}', inv.searches);
    const steps = inv.steps.map(s => `<li class="inv-step"><div class="inv-step-h"><span class="sec-tag">${esc(s.id)}</span> <strong>${esc(t('inv_a_' + s.action))}</strong> <code>${esc(s.value)}</code>
            ${s.url ? `<a class="btn-sm btn-secondary inv-open" href="${esc(s.url)}" target="_blank" rel="noopener">${icon('open_window', 14)} ${esc(t('inv_open'))}</a>` : ''}</div>
        ${s.reason ? `<div class="text-muted fs-085">${esc(s.reason)}</div>` : ''}${invResult(s)}</li>`).join('');
    return `<details class="sec-ai-evidence inv-box" ${inv.steps.length ? 'open' : ''}><summary>${esc(t('inv_title'))} · ${esc(head)}</summary>
        ${steps ? `<ol class="inv-steps">${steps}</ol>` : ''}${ended ? `<p class="text-muted fs-08">${esc(ended)}${inv.error ? ' ' + esc(jobNote(inv.error)) : ''}</p>` : ''}</details>`;
}

function invProgress(id, p) {
    if (!p) return `<p class="spinner-text">${esc(t('sec_ai_running'))}</p>`;
    const doing = p.phase === 'collecting' ? `${t('inv_a_' + p.action)} ${p.value}` : t('inv_p_' + p.phase);
    const where = p.rounds ? t('inv_p_round').replace('{n}', p.round).replace('{m}', p.rounds).replace('{s}', p.steps) : '';
    const stop = p.phase === 'verdict' || !p.rounds ? '' : `<button class="btn-secondary btn-sm" data-act="invStop" ${p.stopping ? 'disabled' : ''}>${icon('pause', 14)} ${esc(t(p.stopping ? 'inv_stopping' : 'inv_stop'))}</button>`;
    return `<div class="inv-prog"><p class="spinner-text">${esc(doing)}</p><span class="text-muted fs-08">${esc(where)}</span>${stop}</div>`;
}

async function invStop() {
    const id = _sec.aiId;
    if (id == null) return;
    const d = await fetchJSON(`${API}/security/incidents/${encodeURIComponent(id)}/analyze/stop`, {method: 'POST'});
    if (d && d.error) secMsg(d.error, 'err');
    secLoadAi();
}

// ---- was the verdict right? ----------------------------------------------------------

function saiFeedback(a) {
    if (a.error || !a.verdict) return '';
    if (a.feedback) {
        const should = a.feedback === 'wrong' && a.feedback_verdict ? ` ${esc(t('fb_should'))} ${secVerdictChip(a.feedback_verdict)}` : '';
        return `<div class="fb-row"><span>${icon(a.feedback === 'right' ? 'check' : 'warning', 14)} ${esc(t('fb_is_' + a.feedback))}${should}</span>
            <span class="text-muted fs-08">${esc(a.feedback_by || '')} · ${esc(secUtc(a.feedback_at))}${a.feedback_note ? ' · ' + esc(a.feedback_note) : ''}</span>
            <button class="btn-sm btn-secondary" data-act="fbSend" data-args="${esc(JSON.stringify([a.id, '']))}">${icon('refresh', 14)} ${esc(t('fb_undo'))}</button></div>`;
    }
    return `<div class="fb-row" id="fb-${Number(a.id)}"><span>${esc(t('fb_ask'))}</span>
        <button class="btn-sm btn-secondary" data-act="fbSend" data-args="${esc(JSON.stringify([a.id, 'right']))}">${icon('check', 14)} ${esc(t('fb_right'))}</button>
        <button class="btn-sm btn-secondary" data-act="fbWrong" data-args="${esc(JSON.stringify([a.id, a.verdict]))}">${icon('close', 14)} ${esc(t('fb_wrong'))}</button></div>`;
}

function fbWrong(id, said) {
    const row = document.getElementById('fb-' + id);
    if (!row) return;
    row.classList.add('fb-edit');
    row.innerHTML = `<div class="fb-f"><label>${esc(t('fb_should_l'))}</label><select id="fb-v-${id}"><option value="">${esc(t('fb_dont_know'))}</option>${SAI_VERDICTS.filter(v => v !== said).map(v =>
        `<option value="${v}">${esc(t('sec_ai_v_' + v))}</option>`).join('')}</select></div>
        <div class="fb-f fb-note"><label>${esc(t('fb_note_l'))}</label><input type="text" id="fb-n-${id}" maxlength="500" placeholder="${esc(t('fb_note_ph'))}"></div>
        <button class="btn-primary" data-act="fbSend" data-args="${esc(JSON.stringify([id, 'wrong']))}">${icon('check', 16)} ${esc(t('btn_save'))}</button>`;
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

async function fbSend(id, feedback) {
    const v = document.getElementById('fb-v-' + id), n = document.getElementById('fb-n-' + id);
    const d = await fetchJSON(`${API}/security/analyses/${id}/feedback`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({feedback, verdict: feedback === 'wrong' && v ? v.value : '', note: feedback === 'wrong' && n ? n.value : ''})});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    await secLoadAi();
    if (_sai.q) saiQuality();
}

// ---- the site's notes ----------------------------------------------------------------

async function knLoad() {
    const box = document.getElementById('kn-list');
    if (!box) return;
    const d = await fetchJSON(`${API}/security/knowledge`);
    if (!d || d.error) { box.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}</p>`; return; }
    _sai.notes = d.notes;
    const waiting = d.notes.filter(n => n.state === 'proposed').length, active = d.notes.filter(n => n.state === 'active').length;
    document.getElementById('kn-count').textContent = t('kn_count').replace('{a}', formatNumber(active)).replace('{p}', formatNumber(waiting));
    if (!d.notes.length) { box.innerHTML = `<p class="text-muted fs-085">${esc(t('kn_none'))}</p>`; return; }
    const btn = (act, id, ic, label, cls) => `<button class="btn-sm ${cls || 'btn-secondary'}" data-act="${act}" data-args="[${Number(id)}]" title="${esc(t(label))}" aria-label="${esc(t(label))}">${icon(ic, 14)}</button>`;
    const rows = d.notes.map(n => {
        const src = n.source === 'ai' ? `${t('kn_by_ai')}${n.incident_id ? ` · ${t('kn_from').replace('{n}', n.incident_id)}` : ''}` : n.created_by || '';
        const when = n.starts_at ? `${secUtc(n.starts_at)} – ${n.expires_at ? secUtc(n.expires_at) : t('kn_no_end')}` : n.expires_at ? secUtc(n.expires_at) : t('kn_no_end');
        const acts = n.state === 'proposed' ? btn('knApprove', n.id, 'check', 'kn_approve') + ' ' + btn('knReject', n.id, 'close', 'kn_reject') : btn('knEdit', n.id, 'edit', 'kn_edit');
        return `<tr class="kn-${esc(n.state)}"><td><span class="kn-st kn-st-${esc(n.state)}">${esc(t('kn_st_' + n.state))}</span></td>
            <td class="sec-entity">${n.subject ? `<code>${esc(n.subject)}</code>` : esc(t('kn_whole_site'))}</td>
            <td class="kn-text">${esc(n.text)}<div class="text-muted fs-08">${esc(src)} · ${esc(secUtc(n.created_at))}${n.decided_by && n.decided_by !== n.created_by ? ' · ' + esc(t('kn_decided').replace('{u}', n.decided_by)) : ''}</div></td>
            <td>${n.state === 'proposed' || n.state === 'rejected' ? '—' : esc(when)}</td>
            <td class="sec-actions">${acts} ${btn('knDelete', n.id, 'trash', 'kn_delete', 'btn-danger')}</td></tr>`;
    }).join('');
    box.innerHTML = `<div class="table-wrap"><table class="sec-table"><thead><tr><th>${esc(t('sec_th_status'))}</th><th>${esc(t('kn_subject'))}</th>
        <th>${esc(t('kn_text'))}</th><th>${esc(t('kn_until'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function _knLocal(s) {          // a stored UTC time as datetime-local text
    if (!s) return '';
    const d = new Date(s.endsWith('Z') ? s : s.replace(' ', 'T') + 'Z');
    const p = x => String(x).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

function knForm(n, approve) {
    _sai.edit = n ? {id: n.id, approve} : null;
    const end = n && n.expires_at ? n.expires_at : approve ? new Date(Date.now() + 90 * 86400e3).toISOString().slice(0, 19) : '';
    document.getElementById('kn-modal-title').textContent = t(approve ? 'kn_approve_title' : n ? 'kn_edit' : 'kn_add');
    document.getElementById('kn-content').innerHTML = `
        <p class="text-muted fs-085">${esc(t(approve ? 'kn_approve_help' : 'kn_form_help'))}</p>
        <div class="sec-form case-form">
            <div class="sec-wide"><label>${esc(t('kn_subject'))}</label><input type="text" id="kn-subject" maxlength="512" value="${esc(n ? n.subject : '')}" placeholder="192.0.2.10 / 192.0.2.0/24 / backup*">
                <div class="text-muted fs-08">${esc(t('kn_subject_hint'))}</div></div>
            <div class="sec-wide"><label>${esc(t('kn_text'))}</label><textarea id="kn-text" rows="3" maxlength="500" placeholder="${esc(t('kn_text_ph'))}">${esc(n ? n.text : '')}</textarea></div>
            <div><label>${esc(t('kn_start'))}</label><input type="datetime-local" id="kn-start" value="${esc(_knLocal(n && n.starts_at))}"></div>
            <div><label>${esc(t('kn_end'))}</label><input type="datetime-local" id="kn-end" value="${esc(_knLocal(end))}"></div>
        </div>
        <div id="kn-err" class="pk-err fs-085" role="alert"></div>
        <div class="sec-ai-btns"><button class="btn-secondary sec-ai-close" data-act="knClose">${icon('close', 16)} ${esc(t('btn_close'))}</button>
            <button class="btn-primary" data-act="knSave">${icon('check', 16)} ${esc(t(approve ? 'kn_approve' : 'btn_save'))}</button></div>`;
    document.getElementById('kn-modal').style.display = 'flex';
    if (typeof initDatePickers === 'function') initDatePickers();
}

const _knRow = id => _sai.notes.find(n => n.id === id);
function knAdd() { knForm(null, false); }
function knEdit(id) { const n = _knRow(id); if (n) knForm(n, n.state === 'rejected'); }
function knApprove(id) { const n = _knRow(id); if (n) knForm(n, true); }
function knClose() { document.getElementById('kn-modal').style.display = 'none'; }

async function _knPost(path, body) {
    return fetchJSON(`${API}/security/knowledge${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
}

async function knSave() {
    const v = id => document.getElementById(id).value, e = _sai.edit;
    const utc = s => s ? new Date(s).toISOString() : '';
    const d = await _knPost(e ? '/' + e.id : '', {subject: v('kn-subject'), text: v('kn-text'), starts_at: utc(v('kn-start')),
        expires_at: utc(v('kn-end')), ...(e && e.approve ? {decision: 'approve'} : {})});
    if (!d || d.error) { document.getElementById('kn-err').textContent = d && d.error || ''; return; }
    knClose();
    secMsg(t('kn_saved'), 'ok');
    knLoad();
}

async function knReject(id) {
    const d = await _knPost('/' + id, {decision: 'reject'});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    knLoad();
}

function knDelete(id) {
    const n = _knRow(id);
    if (!n) return;
    showConfirm(t('kn_delete'), t('kn_delete_confirm').replace('{e}', () => esc(n.text.slice(0, 120))), async () => {
        const d = await fetchJSON(`${API}/security/knowledge/${id}`, {method: 'DELETE'});
        if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
        knLoad();
    });
}
