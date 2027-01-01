/* jt-glogarch — Block list for firewalls (added 1.56): proposals waiting for a decision, the addresses on
 * the list, its secret address and which firewall read it. jt-glogarch only offers the list: a rule on
 * the firewall does the blocking. Reasons, names and addresses come from logs or people: always esc(). */

const _blk = {d: null, dlg: null, seq: 0, timer: null, path: ''};
const BLK_REASON_MAX = 500;

function blkHours(h) { return h % 24 === 0 && h > 24 ? t('blk_days').replace('{n}', formatNumber(h / 24)) : t('blk_hours').replace('{n}', formatNumber(h)); }

function blkHoursSelect(id, picked) {
    const all = ((_blk.d && _blk.d.hours_choices) || [1, 24, 72, 168, 720, 2160]).slice();
    if (!all.includes(picked)) { all.push(picked); all.sort((a, b) => a - b); }
    return `<select id="${id}">${all.map(h => `<option value="${h}" ${h === picked ? 'selected' : ''}>${esc(blkHours(h))}</option>`).join('')}</select>`;
}

// Whether the block button is offered here. The server decides again: own, internal and protected addresses are refused.
function blkCan(entity, external) {
    const s = _sec.data && _sec.data.settings;
    return !!(s && s.block_enabled) && !!external && /^[0-9a-f.:]+$/i.test(String(entity || '')) && /[.:]/.test(entity);
}

function blkButton(entity, external, incident) {
    return blkCan(entity, external) ? `<button type="button" class="btn-secondary" data-act="blkOpen" data-args="${esc(JSON.stringify([entity, incident || null]))}">${icon('block', 16)} ${esc(t('blk_btn_block'))}</button>` : '';
}

// The number of proposals waiting, on the tab.
function blkBadge(n) {
    const b = document.querySelector('#sec-tabs [data-arg="blocks"]');
    if (!b) return;
    let s = b.querySelector('.blk-n');
    if (!n) { if (s) s.remove(); return; }
    if (!s) { s = document.createElement('span'); s.className = 'blk-n'; b.appendChild(s); }
    s.textContent = n;
    s.title = t('blk_waiting_n').replace('{n}', n);
}

async function blkLoad() {
    const el = document.getElementById('blk-body');
    if (!el) return;
    const d = await fetchJSON(`${API}/security/blocks`);
    if (!d || d.error) { el.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}</p>`; return; }
    _blk.d = d;
    blkBadge(d.enabled ? d.proposed.length : 0);
    document.getElementById('blk-state').textContent = d.enabled ? t('blk_on').replace('{n}', formatNumber(d.active.filter(r => !r.held_back).length)) : t('blk_off');
    document.getElementById('blk-new').disabled = !d.enabled;
    const act = (fn, id, ic, label, cls) => `<button class="btn-sm ${cls || 'btn-secondary'}" data-act="${fn}" data-args="[${Number(id)}]">${icon(ic, 14)} ${esc(t(label))}</button>`;
    const who = r => `<div class="text-muted fs-08">${r.origin === 'ai' || r.origin === 'auto' ? esc(t('blk_by_' + (r.state === 'observed' ? r.state : r.origin))) : esc(r.created_by || '—')}${r.incident_id ? ` · <button type="button" class="link-btn" data-act="blkIncident" data-args="[${Number(r.incident_id)}]">#${Number(r.incident_id)}</button>` : ''}</div>`;
    const addr = r => `<td class="sec-entity">${entName(r.value)}`;
    const table = (heads, rows) => `<div class="table-wrap blk-table"><table class="sec-table"><thead><tr>${heads.map(h => `<th>${h ? esc(t(h)) : ''}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`;
    let h = '';
    if (!d.enabled) h += `<p class="blk-note">${icon('info', 14)} ${esc(t(d.active.length ? 'blk_off_kept' : 'blk_off_help'))}</p>`;
    else if (!d.has_url) h += `<p class="blk-note blk-warn">${icon('warning', 14)} ${esc(t('blk_no_url'))}</p>`;
    else if (!d.reads.length) h += `<p class="blk-note">${icon('info', 14)} ${esc(t('blk_no_reads'))}</p>`;
    if (d.enabled && d.auto !== 'off') h += `<p class="blk-note" id="blk-auto-note">${icon('info', 14)} ${esc(t('blk_auto_note_' + d.auto).replace('{h}', formatNumber(d.auto_hours)).replace('{n}', formatNumber(d.auto_max_per_hour)))}${d.ai_auto ? '' : (getLang() === 'en' ? ' ' : '') + esc(t('blk_auto_needs_ai'))}</p>`;
    if (d.proposed.length) h += `<h4 class="sai-h4">${esc(t('blk_h_waiting'))} <span class="text-muted">${formatNumber(d.proposed.length)}</span></h4>
        ${table(['blk_th_addr', 'blk_th_reason', 'blk_th_when', ''], d.proposed.map(r => `<tr>${addr(r)}${who(r)}</td><td class="sup-reason">${esc(r.reason || '—')}</td>
            <td class="u-nowrap">${esc(secUtc(r.created_at))}</td><td class="sec-actions">${d.enabled ? act('blkApprove', r.id, 'block', 'blk_btn_approve', 'btn-primary') : ''}${act('blkReject', r.id, 'close', 'blk_btn_reject')}</td></tr>`).join(''))}`;
    h += `<h4 class="sai-h4">${esc(t('blk_h_active'))} <span class="text-muted">${formatNumber(d.active.length)}</span></h4>`;
    h += d.active.length ? table(['blk_th_addr', 'blk_th_reason', 'blk_th_by', 'blk_th_end', ''], d.active.map(r => `<tr>${addr(r)}${who(r)}
            ${r.held_back ? `<div class="blk-warn fs-08">${icon('warning', 12)} ${esc(t('blk_held'))} ${esc(jobNote(r.held_back))}</div>` : ''}</td><td class="sup-reason">${esc(r.reason || '—')}</td>
            <td>${esc(r.origin === 'auto' ? t('blk_auto_short') : r.approved_by || '—')}<div class="text-muted fs-08">${esc(secUtc(r.approved_at || r.created_at))}</div></td><td class="u-nowrap">${esc(secUtc(r.expires_at))}</td>
            <td class="sec-actions">${act('blkExtend', r.id, 'clock', 'blk_btn_end')}${act('blkRelease', r.id, 'close', 'blk_btn_release', 'btn-danger')}</td></tr>`).join(''))
        : `<p class="text-muted fs-085">${esc(t('blk_none'))}</p>`;
    if (d.reads.length) h += `<h4 class="sai-h4">${esc(t('blk_h_reads'))}</h4>${table(['blk_th_reader', 'blk_th_last', 'blk_th_entries', 'blk_th_reads', 'blk_th_first'], d.reads.map(r => `<tr><td><code>${esc(r.ip)}</code></td>
        <td class="u-nowrap">${esc(secUtc(r.last_at))}</td><td>${formatNumber(r.entries)}</td><td>${formatNumber(r.reads)}</td><td class="u-nowrap">${esc(secUtc(r.first_at))}</td></tr>`).join(''))}`;
    if (d.observed.length) h += `<details class="sec-ai-evidence inv-box" id="blk-observed"><summary>${esc(t('blk_h_observed').replace('{n}', formatNumber(d.observed_total)))}</summary><p class="text-muted fs-085">${esc(t('blk_observed_help'))}</p><div class="hunt-hist">
        ${table(['blk_th_addr', 'blk_th_reason', 'blk_th_when'], d.observed.map(r => `<tr>${addr(r)}${who(r)}</td><td class="sup-reason">${esc(r.reason || '—')}</td><td class="u-nowrap">${esc(secUtc(r.created_at))}</td></tr>`).join(''))}</div></details>`;
    if (d.ended.length) h += `<details class="sec-ai-evidence inv-box"><summary>${esc(t('blk_h_ended').replace('{n}', formatNumber(d.ended_total)))}</summary><div class="hunt-hist">
        ${table(['blk_th_addr', 'blk_th_reason', 'blk_th_result', 'blk_th_when'], d.ended.map(r => `<tr>${addr(r)}${who(r)}</td><td class="sup-reason">${esc(r.reason || '—')}</td>
            <td>${esc(t('blk_st_' + r.state))}<div class="text-muted fs-08">${esc(r.closed_by || r.approved_by || '')}</div></td>
            <td class="u-nowrap">${esc(secUtc(r.closed_at || r.expires_at || r.created_at))}</td></tr>`).join(''))}</div></details>`;
    el.innerHTML = h;
}

function blkIncident(id) { entIncident(id); }

// ---- the dialog: block an address, approve a proposal, change the end ----------------------------

function blkOpen(value, incident) {
    const i = incident && (_sec.rows || {})[incident];
    blkDialog({mode: 'add', value: value || '', incident: incident || null,
        reason: i ? `${secDetTitle(i.detector, i.detector_title)} (#${incident})` : ''});
}

function blkApprove(id) {
    const r = _blk.d.proposed.find(x => x.id === id);
    if (r) blkDialog({mode: 'approve', id, value: r.value, reason: r.reason});
}

function blkExtend(id) {
    const r = _blk.d.active.find(x => x.id === id);
    if (r) blkDialog({mode: 'end', id, value: r.value, until: r.expires_at});
}

function blkDialog(g) {
    _blk.dlg = g;
    const add = g.mode === 'add', hours = (_blk.d && _blk.d.hours) || (_sec.data && _sec.data.settings.block_hours) || 24;
    document.getElementById('sec-block-title').textContent = t({add: 'blk_dlg_add', approve: 'blk_dlg_approve', end: 'blk_dlg_end'}[g.mode]);
    document.getElementById('sec-block-content').innerHTML = `
        <div class="sec-form case-form">
            <div class="sec-wide"><label for="blk-value">${esc(t('blk_th_addr'))}</label><input type="text" id="blk-value" maxlength="60" value="${esc(g.value)}" ${add ? '' : 'readonly'} placeholder="1.2.3.4, 1.2.3.0/24" spellcheck="false"></div>
            ${g.mode === 'end' ? `<div class="sec-wide text-muted fs-085">${esc(t('blk_end_now').replace('{t}', secUtc(g.until)))}</div>` : '<div class="sec-wide" id="blk-facts"></div>'}
            ${add ? `<div class="sec-wide"><label for="blk-reason">${esc(t('blk_th_reason'))}</label><textarea id="blk-reason" rows="2" maxlength="${BLK_REASON_MAX}">${esc(g.reason)}</textarea></div>`
        : g.reason ? `<div class="sec-wide"><label>${esc(t('blk_ai_reason'))}</label><div class="blk-reason">${esc(g.reason)}</div></div>` : ''}
            <div><label>${esc(t(g.mode === 'end' ? 'blk_from_now' : 'blk_for'))}</label>${blkHoursSelect('blk-hours', hours)}</div>
        </div>
        <p class="pk-err hidden" id="blk-err"></p>
        <div class="sec-ai-btns"><button class="btn-secondary sec-ai-close" data-act="blkClose">${icon('close', 16)} ${esc(t('btn_close'))}</button>
            <button class="btn-primary" id="blk-go" data-act="blkSend" ${g.mode === 'end' ? '' : 'disabled'}>${icon(g.mode === 'end' ? 'clock' : 'block', 16)} ${esc(t(g.mode === 'end' ? 'btn_save' : 'blk_btn_block'))}</button></div>`;
    document.getElementById('sec-block-modal').style.display = 'flex';
    if (typeof initCustomSelects === 'function') initCustomSelects();
    if (add) document.getElementById('blk-value').addEventListener('input', () => {
        document.getElementById('blk-go').disabled = true;
        clearTimeout(_blk.timer);
        _blk.timer = setTimeout(blkCheck, 350);
    });
    if (g.mode !== 'end' && g.value) blkCheck();
}

async function blkCheck() {
    const box = document.getElementById('blk-facts'), go = document.getElementById('blk-go');
    if (!box) return;
    const v = document.getElementById('blk-value').value.trim(), seq = ++_blk.seq;
    if (!v) { box.innerHTML = ''; return; }
    const d = await fetchJSON(`${API}/security/blocks/check?value=${encodeURIComponent(v)}`);
    if (seq !== _blk.seq || !document.getElementById('blk-facts')) return;        // a later input is being checked
    if (!d || d.error || d.refused) { box.innerHTML = `<p class="pk-err fs-085">${esc(d && (d.error || jobNote(d.refused)) || '')}</p>`; return; }
    if (!d.ok) { box.innerHTML = `<p class="pk-err fs-085">${esc(t('blk_already').replace('{t}', secUtc(d.until)))}</p>`; return; }
    const f = d.facts, out = [];
    const li = (warn, text) => `<li class="${warn ? 'blk-warn' : ''}">${icon(warn ? 'warning' : 'info', 14)} <span>${esc(text)}</span></li>`;
    if (d.addresses > 1) out.push(li(true, t('blk_f_net').replace('{n}', formatNumber(d.addresses))));
    if (f.logins_total) out.push(li(true, t('blk_f_logins').replace('{n}', formatNumber(f.logins_total)).replace('{a}', () => f.logins.map(x => x.account).join(', '))));
    if (f.accepted.length) out.push(li(true, t('blk_f_accepted').replace('{a}', () => f.accepted.join(', '))));
    out.push(li(false, t('blk_f_incidents').replace('{n}', formatNumber(f.incidents)).replace('{o}', formatNumber(f.open))));
    if (f.verdicts.length) out.push(li(false, t('blk_f_ai').replace('{v}', () => f.verdicts.map(x => t('sec_ai_v_' + x)).join(', '))));
    if (f.threat_intel.length) out.push(li(false, t('blk_f_ti').replace('{a}', () => f.threat_intel.join(', '))));
    box.innerHTML = `<ul class="blk-facts">${out.join('')}</ul>`;
    go.disabled = false;
}

function blkClose() { document.getElementById('sec-block-modal').style.display = 'none'; _blk.dlg = null; }

async function blkSend() {
    const g = _blk.dlg, go = document.getElementById('blk-go'), hours = Number(document.getElementById('blk-hours').value);
    if (!g) return;
    let url = `${API}/security/blocks`, body = {hours};
    if (g.mode === 'add') Object.assign(body, {value: document.getElementById('blk-value').value.trim(), reason: document.getElementById('blk-reason').value.trim(), incident_id: g.incident});
    else url += `/${g.id}/${g.mode === 'approve' ? 'approve' : 'hours'}`;
    go.disabled = true;
    const d = await blkPost(url, body);
    if (!d || d.error) {
        const e = document.getElementById('blk-err');
        e.textContent = d && d.error || '';
        e.classList.remove('hidden');
        go.disabled = false;
        return;
    }
    blkClose();
    secMsg(t(g.mode === 'end' ? 'blk_end_saved' : 'blk_added').replace('{a}', () => d.value), 'ok');
    await blkLoad();
}

function blkPost(url, body) {
    return fetchJSON(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
}

function blkEnd(id, list, title, text, done) {
    const r = _blk.d[list].find(x => x.id === id);
    if (!r) return;
    showConfirm(t(title), t(text).replace('{a}', () => esc(r.value)), async () => {
        const d = await blkPost(`${API}/security/blocks/${id}/close`);
        if (!d || d.error) secMsg(d && d.error, 'err');
        else secMsg(t(done).replace('{a}', () => r.value));
        await blkLoad();
    });
}

function blkReject(id) { blkEnd(id, 'proposed', 'blk_btn_reject', 'blk_reject_ask', 'blk_rejected'); }
function blkRelease(id) { blkEnd(id, 'active', 'blk_btn_release', 'blk_release_ask', 'blk_released'); }

// ---- settings and the list's address -------------------------------------------------------------

// `keep` = the address just made, still shown after saving
async function blkSettings(keep) {
    const el = document.getElementById('blk-settings');
    if (!el.classList.contains('hidden')) { el.classList.add('hidden'); return; }
    const d = await fetchJSON(`${API}/security/blocks`);
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    if (typeof revUse === 'function') revUse('block');
    _blk.path = keep || '';
    const area = (id, label, vals, hint) => `<div class="sec-wide"><label for="${id}">${esc(t(label))}</label><textarea id="${id}" rows="2" spellcheck="false">${esc(vals.join(', '))}</textarea><div class="text-muted fs-08">${esc(t(hint))}</div></div>`;
    el.innerHTML = `<div class="sec-form case-form">
            <label class="sec-enable"><input type="checkbox" id="blk-s-on" ${d.enabled ? 'checked' : ''}> ${esc(t('blk_s_on'))}</label>
            <label class="sec-enable"><input type="checkbox" id="blk-s-ai" ${d.ai_propose ? 'checked' : ''}> ${esc(t('blk_s_ai'))}</label>
            <div class="sec-wide text-muted fs-08">${esc(t('blk_s_ai_hint'))}</div>
            <div><label>${esc(t('blk_s_hours'))}</label>${blkHoursSelect('blk-s-hours', d.hours)}</div>
            <div class="sec-wide blk-auto"><div><label for="blk-s-auto">${esc(t('blk_s_auto'))}</label><select id="blk-s-auto">${['off', 'observe', 'on'].map(m => `<option value="${m}" ${d.auto === m ? 'selected' : ''}>${esc(t('blk_auto_' + m))}</option>`).join('')}</select></div>
                <div><label for="blk-s-auto-h">${esc(t('blk_s_auto_h'))}</label><input type="number" id="blk-s-auto-h" min="1" max="24" value="${Number(d.auto_hours)}"></div>
                <div><label for="blk-s-auto-n">${esc(t('blk_s_auto_n'))}</label><input type="number" id="blk-s-auto-n" min="1" max="50" value="${Number(d.auto_max_per_hour)}"></div></div>
            <div class="sec-wide text-muted fs-08">${esc(t('blk_s_auto_hint'))}</div>
            ${area('blk-s-prot', 'blk_s_protected', d.protected, 'blk_s_protected_hint')}
            ${area('blk-s-read', 'blk_s_readers', d.readers, 'blk_s_readers_hint')}
        </div>
        <div class="sec-ai-btns"><button class="btn-primary" data-act="blkSave">${icon('check', 16)} ${esc(t('btn_save'))}</button></div>
        <h4 class="sai-h4">${esc(t('blk_h_url'))}</h4><div id="blk-url"></div>
        <details class="sec-ai-evidence inv-box"><summary>${esc(t('blk_guide'))}</summary>
            <ul class="blk-guide">${['forti', 'palo', 'sense', 'other', 'cert'].map(k => `<li><strong>${esc(t('blk_g_' + k + '_t'))}</strong> ${esc(t('blk_g_' + k))}</li>`).join('')}</ul></details>`;
    blkUrl(d);
    el.classList.remove('hidden');
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

function blkUrl(d) {
    const box = document.getElementById('blk-url');
    if (_blk.path) {
        const u = location.origin + _blk.path;
        box.innerHTML = `<p class="blk-warn fs-085">${icon('warning', 14)} ${esc(t('blk_url_once'))}</p>
            <div class="blk-url"><code>${esc(u)}</code><button class="btn-sm btn-secondary" data-act="copyText" data-args="${esc(JSON.stringify([u]))}">${icon('copy', 14)} ${esc(t('blk_copy'))}</button></div>
            <p class="text-muted fs-08">${esc(t('blk_url_v'))}</p>`;
        return;
    }
    box.innerHTML = `<p class="text-muted fs-085">${esc(t(d.has_url ? 'blk_url_have' : 'blk_url_none'))}</p>
        <button class="btn-secondary" data-act="blkNewUrl" data-args="[${!!d.has_url}]" ${d.enabled ? '' : 'disabled'}>${icon('link', 16)} ${esc(t(d.has_url ? 'blk_url_renew' : 'blk_url_make'))}</button>`;
}

function blkNewUrl(have) {
    const make = async () => {
        const d = await blkPost(`${API}/security/blocks/url`);
        if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
        _blk.path = d.path;
        blkUrl({});
        await blkLoad();
    };
    if (have) showConfirm(t('blk_url_renew'), t('blk_url_renew_ask'), make); else make();
}

async function blkSave() {
    const list = id => document.getElementById(id).value.split(/[,;\s]+/).filter(Boolean);
    const d = await blkPost(`${API}/security/blocks/settings`, {
        enabled: document.getElementById('blk-s-on').checked, ai_propose: document.getElementById('blk-s-ai').checked,
        auto: document.getElementById('blk-s-auto').value, auto_hours: Number(document.getElementById('blk-s-auto-h').value), auto_max_per_hour: Number(document.getElementById('blk-s-auto-n').value),
        hours: Number(document.getElementById('blk-s-hours').value), protected: list('blk-s-prot'), readers: list('blk-s-read')});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    secMsg(t('blk_saved'), 'ok');
    document.getElementById('blk-settings').classList.add('hidden');
    await secLoadOverview();
    await blkLoad();
    await blkSettings(_blk.path);
}
