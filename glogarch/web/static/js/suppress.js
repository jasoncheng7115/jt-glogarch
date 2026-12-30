/* jt-glogarch — Suppressions (added 1.31): "this detection on this entity is known".
 * The detection keeps running; a matching finding is dropped before it becomes an
 * incident and counted on the suppression (hits, last hit). Reason required, expiry
 * by default. Every value from logs or users goes through esc().
 * 1.41: an optional condition (a Graylog query) limits a suppression to the events it
 * matches; the rest of the finding is still detected. Suggestions come from the
 * incident's own context (top values), named as this site's fields. */

const _sup = {incident: null, days: [0, 1, 7, 30, 90, 365]};

function supDaysLabel(d) {
    return d ? t('sup_days_n').replace('{n}', d) : t('sup_days_never');
}

function secSuppress(incidentId) {
    const i = (_sec.rows || {})[incidentId];
    if (i) supDialog(i);
}

// 1.57: a suppression made before anything was detected (a scanner about to start, a monitoring host).
function supNew() { supDialog(null); }

function supDialog(i) {
    _sup.incident = i;
    const days = _sup.days.map(d => `<option value="${d}" ${d === 30 ? 'selected' : ''}>${esc(supDaysLabel(d))}</option>`).join('');
    const det = i ? secDetTitle(i.detector, i.detector_title) : '';
    const opt = (v, label) => `<option value="${esc(v)}">${esc(label)}</option>`;
    const servers = (_sec.data && _sec.data.servers) || [];
    const scope = i ? opt('this', t('sup_scope_this').replace('{d}', () => det)) + opt('*', t('sup_scope_all'))
        : opt('', t('sup_pick')) + opt('*', t('sup_scope_all'))
            + ((_sec.data && _sec.data.detectors) || []).map(x => opt(x.id, secDetTitle(x.id))).join('')
            + (_sup.rules || []).map(x => opt(x.detector, x.title)).join('');
    const title = document.getElementById('sec-suppress-title');
    title.innerHTML = `${icon('eye_closed')} ${esc(t(i ? 'sup_dialog_title' : 'sup_new_title'))}`;
    document.getElementById('sec-suppress-content').innerHTML = `
        ${i ? `<div class="sec-ai-inc">${secSevBadge(i.severity)} <strong>${esc(det)}</strong> <code>${esc(i.entity)}</code></div>` : ''}
        <p class="text-muted fs-085">${esc(t('sup_help'))}</p>
        <div class="sec-form case-form">
            <div class="sec-wide"><label>${esc(t('sup_scope'))}</label><select id="sup-scope">${scope}</select></div>
            <div class="sec-wide"><label for="sup-entity">${esc(t('sec_th_entity'))}</label><input type="text" id="sup-entity" maxlength="512" spellcheck="false" value="${esc(i ? i.entity : '')}">
                <div class="text-muted fs-08" id="sup-entity-of"></div>
                <div class="text-muted fs-08">${esc(t('sup_entity_hint'))}</div></div>
            <div class="sec-wide"><label for="sup-cond">${esc(t('sup_condition'))}</label><textarea id="sup-cond" rows="2" maxlength="1000" spellcheck="false" placeholder="source_ip:203.0.113.10 AND source_port:51820"></textarea>
                <div class="text-muted fs-08">${esc(t('sup_condition_hint'))}</div>${i ? supSuggestions(i) : ''}</div>
            <div class="sec-wide"><label for="sup-reason">${esc(t('sup_reason'))}</label><textarea id="sup-reason" rows="3" maxlength="500" placeholder="${esc(t('sup_reason_ph'))}"></textarea></div>
            <div><label>${esc(t('sup_expires'))}</label><select id="sup-days">${days}</select></div>
            ${i ? `<div><label class="sec-chk"><input type="checkbox" id="sup-close" ${i.status !== 'closed' ? 'checked' : ''}> ${esc(t('sup_close_incident'))}</label></div>`
        : servers.length > 1 ? `<div><label>${esc(t('al_server'))}</label><select id="sup-server">${opt('', t('sup_server_all'))}${servers.map(n => opt(n, n)).join('')}</select></div>` : ''}
        </div>
        <p class="pk-err hidden" id="sup-err"></p>
        <div class="sec-ai-btns"><button class="btn-secondary sec-ai-close" data-act="secSuppressClose">${icon('close', 16)} ${esc(t('btn_close'))}</button>
            <button class="btn-primary" id="sup-go" data-act="secSuppressSave">${icon(i ? 'eye_closed' : 'plus', 16)} ${esc(t(i ? 'sup_btn_save' : 'btn_add'))}</button></div>`;
    document.getElementById('sec-suppress-modal').style.display = 'flex';
    document.getElementById('sup-cond').addEventListener('input', supCondChanged);
    if (!i) document.getElementById('sup-scope').addEventListener('change', supScopeChanged);
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

// What this detection groups by: an address or an account name.
function supScopeChanged() {
    const id = document.getElementById('sup-scope').value;
    const x = ((_sec.data && _sec.data.detectors) || []).find(r => r.id === id);
    document.getElementById('sup-entity-of').textContent = x && x.fields.length ? t('sup_entity_of').replace('{f}', () => x.fields.join(' / ')) : '';
}

function supErr(text) {
    const e = document.getElementById('sup-err');
    e.textContent = text || '';
    e.classList.toggle('hidden', !text);
}

function supQuote(v) {
    return /^[A-Za-z0-9_.:\-]+$/.test(v) && !/^[*?]/.test(v) ? v : '"' + String(v).replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"';
}

// Clickable `field:value` terms from the incident's own context (top values), in this site's field names.
function supSuggestions(i) {
    const ctx = (i.metrics || {}).context || {}, names = i.context_fields || {};
    const terms = [];
    Object.keys(ctx).forEach(k => {
        if (i.context_fields && !names[k]) return;      // found in other records: no field of the alert to match
        const fld = names[k] || k;
        (ctx[k] || []).slice(0, 3).forEach(r => {
            const v = Array.isArray(r) ? r[0] : r;
            if (v !== null && v !== undefined && String(v) !== '' && String(v) !== '(Empty Value)') terms.push(`${fld}:${supQuote(String(v))}`);
        });
    });
    if (!terms.length) return '';
    _sup.terms = terms;
    return `<div class="sup-sugg"><span class="text-muted fs-08">${esc(t('sup_condition_add'))}</span> ${terms.map((x, n) =>
        `<button type="button" class="btn-sm btn-secondary" data-act="supAddTerm" data-args="${esc(JSON.stringify([n]))}"><code>${esc(x)}</code></button>`).join(' ')}</div>`;
}

function supAddTerm(n) {
    const term = (_sup.terms || [])[n], box = document.getElementById('sup-cond');
    if (!term || !box) return;
    const cur = box.value.trim();
    if (!cur.includes(term)) box.value = cur ? `${cur} AND ${term}` : term;
    supCondChanged();
}

// A condition covers only part of an incident: closing it now would hide what is left.
function supCondChanged() {
    const has = !!document.getElementById('sup-cond').value.trim(), close = document.getElementById('sup-close');
    if (!close) return;
    close.disabled = has;
    if (has) close.checked = false;
}

function secSuppressClose() { document.getElementById('sec-suppress-modal').style.display = 'none'; }

async function secSuppressSave() {
    const i = _sup.incident, v = id => document.getElementById(id);
    const scope = v('sup-scope').value, reason = v('sup-reason').value.trim(), entity = v('sup-entity').value.trim();
    if (!scope) { supErr(t('sup_pick_required')); return; }
    if (!entity) { supErr(t('srv_sup_empty')); return; }
    if (!reason) { supErr(t('sup_reason_required')); return; }
    const body = {server: i ? i.server || '' : v('sup-server') ? v('sup-server').value : '',
                  detector: i && scope === 'this' ? i.detector : scope, entity, reason,
                  condition: v('sup-cond').value.trim(), days: Number(v('sup-days').value)};
    if (i) Object.assign(body, {close_incident: v('sup-close').checked, incident_id: i.id});
    supErr('');
    v('sup-go').disabled = true;
    const d = await fetchJSON(`${API}/security/suppressions`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body)});
    if (!d || d.error) { v('sup-go').disabled = false; supErr(d && d.error || t('error')); return; }
    secSuppressClose();
    secMsg(t(d.created ? 'sup_saved' : 'sup_updated').replace('{e}', () => d.entity), 'ok');
    if (i) await secLoad(Math.floor(_sec.offset / _sec.limit));
    await supLoad();
}

async function supLoad() {
    const box = document.getElementById('sec-supp-list');
    if (!box) return;
    const d = await fetchJSON(`${API}/security/suppressions`);
    if (!d || d.error) { box.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}</p>`; return; }
    if (Array.isArray(d.days)) _sup.days = d.days;
    _sup.rules = d.rules || [];
    _sup.rows = {};
    d.suppressions.forEach(s => { _sup.rows[s.id] = s; });
    const active = d.suppressions.filter(s => s.active).length;
    document.getElementById('sec-supp-count').textContent = t('sup_count').replace('{a}', formatNumber(active)).replace('{n}', formatNumber(d.suppressions.length));
    if (!d.suppressions.length) { box.innerHTML = `<p class="text-muted fs-085">${esc(t('sup_none'))}</p>`; return; }
    const rows = d.suppressions.map(s => {
        const det = s.detector === '*' ? t('sup_scope_all') : secDetTitle(s.detector, s.detector_title);
        const exp = s.expires_at ? secUtc(s.expires_at) : t('sup_days_never');
        const state = s.active ? '' : ` <span class="sec-tag">${esc(t('sup_expired'))}</span>`;
        return `<tr${s.active ? '' : ' class="sup-expired"'}>
            <td>${esc(det)}</td>
            <td class="sec-entity"><code>${esc(s.entity === '*' ? t('sup_any_entity') : s.entity)}</code>${s.server ? `<div class="text-muted fs-08">${esc(s.server)}</div>` : ''}${s.condition ? `<div class="sup-cond fs-08"><span class="text-muted">${esc(t('sup_condition_short'))}</span> <code>${esc(s.condition)}</code></div>` : ''}</td>
            <td class="sup-reason">${esc(s.reason)}<div class="text-muted fs-08">${esc(s.created_by || '')} · ${esc(secUtc(s.created_at))}</div></td>
            <td>${esc(exp)}${state}</td>
            <td>${formatNumber(s.hits)}<div class="text-muted fs-08">${esc(s.last_hit_at ? secUtc(s.last_hit_at) : '—')}</div></td>
            <td class="sec-actions"><button class="btn-sm btn-danger" data-act="supDelete" data-args="${esc(JSON.stringify([s.id]))}" title="${esc(t('sup_btn_delete'))}" aria-label="${esc(t('sup_btn_delete'))}">${icon('trash', 14)}</button></td>
        </tr>`;
    }).join('');
    box.innerHTML = `<div class="table-wrap"><table class="sec-table"><thead><tr>
        <th>${esc(t('sec_th_detector'))}</th><th>${esc(t('sec_th_entity'))}</th><th>${esc(t('sup_reason'))}</th>
        <th>${esc(t('sup_expires'))}</th><th>${esc(t('sup_hits'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function supDelete(id) {
    const s = (_sup.rows || {})[id];
    if (!s) return;
    showConfirm(t('sup_btn_delete'), t('sup_delete_confirm').replace('{e}', esc(s.entity)), async () => {
        const d = await fetchJSON(`${API}/security/suppressions/${id}`, {method: 'DELETE'});
        if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
        await supLoad();
    });
}

document.addEventListener('DOMContentLoaded', () => { if (document.getElementById('sec-supp-list')) supLoad(); });
