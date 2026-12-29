/* jt-glogarch — Rule upkeep panel on the Security Incidents page (added 1.60): every rule with what it
 * found, what people said about it and what it costs. Rule titles come from people: esc(). */

const _upk = {data: null, only: 'advice', kind: ''};
const UPK_ADVICE = ['error', 'harmless', 'many', 'slow', 'decide', 'quiet'];

function secToggleUpkeep() {
    const el = document.getElementById('sec-upkeep');
    if (el.classList.contains('hidden')) secOnlyPanel('sec-upkeep');
    el.classList.toggle('hidden');
    secSyncToggles();
    if (!el.classList.contains('hidden')) upkLoad();
}

function upkIsOpen() {
    const el = document.getElementById('sec-upkeep');
    return !!el && !el.classList.contains('hidden');
}

async function upkLoad() {
    const d = await fetchJSON(`${API}/security/upkeep`);
    if (!upkIsOpen()) return;
    _upk.data = d || {error: ''};
    if (d && d.rows && _upk.only === 'advice' && !d.rows.some(r => r.advice.length)) _upk.only = '';
    upkRender();
}

function upkOnly(v) {
    _upk.only = _upk.only === v ? '' : v;
    upkRender();
}

// where a rule is changed: its own list, or the settings for a built-in detection
function upkOpen(kind) {
    if (kind === 'builtin') { secToggleSettings(); return; }
    secTab(kind);
    const tabs = document.getElementById('sec-tabs');
    if (tabs) tabs.scrollIntoView({block: 'start', behavior: 'smooth'});
}

function upkIncidents(det) {
    secTab('incidents');
    const st = document.getElementById('sec-f-status'), days = document.getElementById('sec-f-days');
    if (st) st.value = '';
    if (days) days.value = '30';
    secFilterBy('detector', det);
}

function upkChips(r) {
    const lim = _upk.data.limits;
    return r.advice.map(a => {
        const tip = t('upk_ah_' + a).replace('{n}', formatNumber(lim[a] ?? lim[{decide: 'observe'}[a]] ?? 0)).replace('{m}', formatNumber(lim.judged));
        return `<span class="upk-a upk-a-${a}" title="${esc(tip)}">${esc(t('upk_a_' + a))}</span>`;
    }).join('') + (r.error ? `<div class="text-muted fs-08">${esc(jobNote(r.error))}</div>` : '');
}

function upkRow(r) {
    const name = r.kind === 'builtin' ? secDetTitle(r.detector) : r.title;
    const state = r.enabled ? (r.mode === 'observe' ? t('rule_m_observe') : t('sigma_on')) : t('sigma_off');
    const inc = r.incidents ? `<button type="button" class="link-btn" data-act="upkIncidents" data-arg="${esc(r.detector)}" title="${esc(t('upk_see'))}">${formatNumber(r.incidents)}</button>` : (r.mode === 'observe' && r.observed ? `<span title="${esc(t('upk_observed'))}">${icon('eye', 12)} ${formatNumber(r.observed)}</span>` : '0');
    const cost = r.ms === null ? '—' : `${secMs(r.ms)}${r.shared ? `<div class="text-muted fs-08">${esc(t('upk_shared').replace('{n}', formatNumber(r.shared)))}</div>` : ''}`;
    return `<tr><td><button type="button" class="link-btn" data-act="upkOpen" data-arg="${r.kind}" title="${esc(t(r.kind === 'builtin' ? 'upk_open_set' : 'upk_open_list'))}">${esc(name)}</button>
            <div class="text-muted fs-08">${esc(t('upk_k_' + r.kind))}</div></td>
        <td class="u-nowrap"><span class="upk-st${r.enabled ? (r.mode === 'observe' ? ' upk-st-obs' : ' upk-st-on') : ''}">${esc(state)}</span></td>
        <td class="num">${inc}</td>
        <td class="num u-nowrap">${r.judged ? `${formatNumber(r.harmless)} / ${formatNumber(r.judged)}` : '—'}</td>
        <td class="u-nowrap">${r.last_hit ? esc(secUtc(r.last_hit)) : '—'}</td>
        <td class="num u-nowrap">${cost}</td>
        <td>${upkChips(r) || '—'}</td></tr>`;
}

function upkRender() {
    const el = document.getElementById('sec-upkeep');
    const d = _upk.data;
    if (!el || !d) return;
    let html = `${secPanelHead(t('upk_title'), 'secToggleUpkeep')}<p class="text-muted fs-085">${esc(t('upk_help').replace('{n}', d.days || 30))}</p>`;
    if (d.error || !d.rows) { el.innerHTML = html + `<p class="pk-err">${esc(d.error || '')}</p>`; return; }
    const need = d.rows.filter(r => r.advice.length).length;
    const chip = (v, n) => `<button type="button" class="upk-f${_upk.only === v ? ' is-on' : ''}" data-act="upkOnly" data-arg="${v}" aria-pressed="${_upk.only === v}">${esc(t(v === 'advice' ? 'upk_f_advice' : 'upk_a_' + v))} <b>${formatNumber(n)}</b></button>`;
    html += `<div class="upk-sum fs-085">${esc(t('upk_sum').replace('{a}', formatNumber(d.enabled)).replace('{b}', formatNumber(d.total)))}${d.ms ? ` ${esc(t('upk_sum_ms').replace('{t}', secMs(d.ms)))}` : ''}</div>
        <div class="upk-fs">${chip('advice', need)}${UPK_ADVICE.filter(a => d.counts[a]).map(a => chip(a, d.counts[a])).join('')}</div>`;
    const list = d.rows.filter(r => !_upk.only || (_upk.only === 'advice' ? r.advice.length : r.advice.includes(_upk.only)));
    const heads = [['blind_th_rule'], ['th_status'], ['upk_th_inc', 1], ['upk_th_harmless', 1], ['upk_th_last'], ['sec_cov_ms', 1], ['upk_th_advice']];
    html += list.length ? `<div class="table-wrap"><table class="blind-table upk-table"><thead><tr>${heads.map(([h, n]) => `<th${n ? ' class="num"' : ''}>${esc(t(h))}</th>`).join('')}</tr></thead><tbody>${list.slice(0, 200).map(upkRow).join('')}</tbody></table></div>`
        : `<p class="text-muted">${esc(t(need ? 'upk_none_here' : 'upk_none'))}</p>`;
    if (list.length > 200) html += `<p class="text-muted fs-085">${esc(t('blind_more').replace('{a}', '200').replace('{b}', formatNumber(list.length)))}</p>`;
    if (_upk.only) html += `<div class="blind-bar"><button type="button" class="btn-secondary btn-sm" data-act="upkOnly" data-arg="${esc(_upk.only)}">${icon('eye', 14)} ${esc(t('upk_show_all').replace('{n}', formatNumber(d.total)))}</button></div>`;
    el.innerHTML = html;
}
