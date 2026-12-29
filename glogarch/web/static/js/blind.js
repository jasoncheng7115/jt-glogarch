/* jt-glogarch — Blind spots panel on the Security Incidents page (added 1.52): what the
 * detections cannot see. Source names, assets and rule titles come from logs and people: esc(). */

const _blind = {data: null, timer: null, only: ''};

function secToggleBlind() {
    const el = document.getElementById('sec-blind');
    if (el.classList.contains('hidden')) secOnlyPanel('sec-blind');
    el.classList.toggle('hidden');
    secSyncToggles();
    if (!el.classList.contains('hidden')) blindLoad();
}

function blindOpen() {
    const el = document.getElementById('sec-blind');
    return !!el && !el.classList.contains('hidden');
}

async function blindLoad() {
    clearTimeout(_blind.timer);
    const d = await fetchJSON(`${API}/security/blindspots`);
    if (!blindOpen()) return;
    _blind.data = d || {error: ''};
    blindRender();
    if (d && d.current && d.current.status === 'running') _blind.timer = setTimeout(blindLoad, 1500);
}

async function blindCheck() {
    const d = await fetchJSON(`${API}/security/blindspots/check`, {method: 'POST'});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    blindLoad();
}

function blindOnly(v) {
    _blind.only = _blind.only === v ? '' : v;
    blindRender();
}

function blindBadge(v) {
    return `<span class="blind-st blind-st-${esc(v)}">${esc(t('blind_v_' + v))}</span>`;
}

// the detections behind the queries a source's events match
function blindReads(s, feeds) {
    const ids = [];
    Object.keys(s.reads || {}).forEach(q => {
        const f = feeds[q] || {on: [], off: []};
        (s.verdict === 'off' ? f.off : f.on).forEach(x => { if (!ids.includes(x)) ids.push(x); });
    });
    if (!ids.length) return '—';
    const names = ids.map(x => secDetTitle(x));
    const sep = getLang() === 'en' ? ', ' : '、';
    return `<span title="${esc(names.join('\n'))}">${esc(names.slice(0, 2).join(sep))}${names.length > 2 ? ` <span class="text-muted">+${names.length - 2}</span>` : ''}</span>`;
}

function blindSection(title, n, help, body) {
    return `<div class="blind-sec"><h4>${esc(title)} <span class="blind-n${n ? ' blind-n-on' : ''}">${formatNumber(n)}</span></h4>
        <p class="text-muted fs-085">${esc(help)}</p>${body}</div>`;
}

function blindSrc(v) {      // an ordinary host name stays on one line; only a very long one may break
    return `<td class="blind-src${String(v).length <= 32 ? ' u-nowrap' : ''}">${esc(v)}</td>`;
}

function blindTable(heads, rows) {
    return rows ? `<div class="table-wrap"><table class="blind-table"><thead><tr>${heads.map(h => `<th${/_events$|_ahead$/.test(h) ? ' class="num"' : ''}>${esc(t(h))}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>` : '';
}

function blindDevs(x) {     // a few are written out; more fold under the first three
    if (!x.names.length) return '—';
    const lines = x.names.map(y => `<div class="blind-dev">${esc(y.name)}${y.ip ? ` <code>${esc(y.ip)}</code>` : ''}</div>`).join('');
    if (x.silent <= 3) return lines;
    const rest = x.silent - x.names.length, first = x.names.slice(0, 3).map(y => y.name).join(getLang() === 'en' ? ', ' : '、');
    return `<details><summary>${esc(first)} <span class="text-muted">+${formatNumber(x.silent - 3)}</span></summary>${lines}${rest > 0 ? `<div class="text-muted blind-dev">+${formatNumber(rest)}</div>` : ''}</details>`;
}

function blindRender() {
    const el = document.getElementById('sec-blind');
    const d = _blind.data;
    if (!el || !d) return;
    const cur = d.current || {}, running = cur.status === 'running';
    const btn = `<button class="btn-primary btn-sm" data-act="blindCheck" ${running ? 'disabled' : ''}>${icon('search', 14)} ${esc(t(running ? 'blind_running' : 'blind_check'))}</button>`;
    const state = running ? `<span class="spinner-text">${esc(t('blind_progress').replace('{a}', (cur.done || 0) + 1).replace('{b}', cur.total || '?'))}</span>`
        : cur.status === 'error' ? `<span class="pk-err">${esc(t('blind_failed'))} ${esc(jobNote(cur.error || ''))}</span>`
            : d.last ? `<span class="text-muted fs-085">${esc(t('blind_at').replace('{t}', secUtc(d.last.ran_at)))}</span>` : '';
    let html = `${secPanelHead(t('blind_title'), 'secToggleBlind')}
        <p class="text-muted fs-085">${esc(t('blind_help'))}</p>
        <div class="blind-bar">${btn}${state}</div>`;
    if (d.error) html += `<p class="pk-err">${esc(d.error)}</p>`;
    const r = d.last && d.last.result;
    if (!r) { el.innerHTML = html + (running ? '' : `<p class="text-muted">${esc(t('blind_none'))}</p>`); return; }
    if ((r.errors || []).length)
        html += `<p class="sec-cov-bad fs-085">${esc(t('blind_partial'))} ${esc(jobNote(r.errors.join(' | ')))}</p>`;

    const tiles = ['unparsed', 'off', 'basic', 'detected'].map(v =>
        `<button type="button" class="blind-tile blind-tile-${v}${_blind.only === v ? ' is-on' : ''}" data-act="blindOnly" data-arg="${v}" aria-pressed="${_blind.only === v}">
            <span class="blind-tile-n">${formatNumber(r.counts[v] || 0)}</span><span class="blind-tile-l">${esc(t('blind_v_' + v))}</span><span class="blind-tile-h">${esc(t('blind_vh_' + v))}</span></button>`).join('');
    const list = r.sources.filter(s => !_blind.only || s.verdict === _blind.only);
    const rows = list.slice(0, 100).map(s => `<tr>${blindSrc(s.source)}<td class="num">${formatNumber(s.events)}</td>
        <td>${blindBadge(s.verdict)}</td><td>${blindReads(s, r.feeds)}</td>
        <td class="fs-085">${s.cats.length ? esc(s.cats.join(', ')) : '—'}</td></tr>`).join('');
    const more = list.length > 100 || r.source_count > r.sources.length
        ? `<p class="text-muted fs-085">${esc(t('blind_more').replace('{a}', formatNumber(Math.min(100, list.length))).replace('{b}', formatNumber(r.source_count)))}</p>` : '';
    html += `<div class="blind-sec"><h4>${esc(t('blind_h_sources'))} <span class="blind-n">${formatNumber(r.source_count)}${r.truncated ? '+' : ''}</span></h4>
        <p class="text-muted fs-085">${esc(t('blind_h_sources_help'))}${r.uses_category ? '' : ` ${esc(t('blind_no_category'))}`}</p>
        <div class="blind-tiles">${tiles}</div>
        ${rows ? blindTable(['blind_th_source', 'blind_th_events', 'th_status', 'blind_th_reads', 'blind_th_cats'], rows) : `<p class="text-muted">${esc(t('blind_empty'))}</p>`}${more}</div>`;

    html += blindSection(t('blind_h_assets'), r.assets_silent.length,
        r.assets_total ? t('blind_h_assets_help').replace('{n}', formatNumber(r.assets_total)) : t('blind_h_assets_none'),
        blindTable(['asset_th_value', 'asset_th_name', 'asset_th_crit', 'asset_th_owner'], r.assets_silent.map(a =>
            `<tr><td><code>${esc(a.value)}</code></td><td>${esc(a.name || '—')}</td><td>${assetCritChip(a.criticality)}</td><td>${esc(a.owner || '—')}</td></tr>`).join('')));
    const devs = r.devices || [];       // a result stored before 1.59 has neither list
    if (devs.length) {
        html += blindSection(t('blind_h_devices'), devs.reduce((n, x) => n + x.silent, 0), t('blind_h_devices_help'),
            blindTable(['blind_th_type', 'blind_th_silent', 'blind_th_devices'], devs.map(x =>
                `<tr><td class="u-nowrap">${esc(devType(x.type))}</td><td class="u-nowrap">${formatNumber(x.silent)} / ${formatNumber(x.total)}</td><td>${blindDevs(x)}</td></tr>`).join('')));
    }
    if (r.agents_known) {
        html += blindSection(t('blind_h_agent'), r.no_agent.length, t('blind_h_agent_help'),
            blindTable(['asset_th_value', 'asset_th_name', 'asset_th_crit', 'asset_th_owner', 'th_status'], r.no_agent.map(a =>
                `<tr><td><code>${esc(a.value)}</code></td><td>${esc(a.name || '—')}</td><td>${assetCritChip(a.criticality)}</td><td>${esc(a.owner || '—')}</td><td>${agentChip(a)}</td></tr>`).join('')));
    }
    html += blindSection(t('blind_h_rules'), r.rules.length, t('blind_h_rules_help').replace('{n}', formatNumber(r.rules_total)),
        blindTable(['blind_th_rule', 'blind_th_why'], r.rules.map(x =>
            `<tr><td>${esc(x.title)} <span class="text-muted fs-08">${esc(x.detector)}</span></td><td>${x.why === 'error'
                ? `<span class="sec-cov-bad">${esc(t('blind_rule_error'))}</span> <span class="text-muted fs-08">${esc(jobNote(x.note))}</span>`
                : esc(x.last ? t('blind_rule_quiet').replace('{t}', secUtc(x.last)) : t('blind_rule_never'))}</td></tr>`).join('')));
    html += blindSection(t('blind_h_ahead'), r.ahead.length, t('blind_h_ahead_help'),
        blindTable(['blind_th_source', 'blind_th_ahead'], r.ahead.map(x =>
            `<tr>${blindSrc(x.source)}<td class="num">${formatNumber(x.events)}</td></tr>`).join('')));
    html += `<div class="blind-sec"><h4>${esc(t('sec_attack_title'))}</h4><p class="text-muted fs-085">${esc(t('blind_h_attack_help'))}</p>
        <button class="btn-secondary btn-sm" data-act="secToggleAttack">${icon('shield', 14)} ${esc(t('blind_open_attack'))}</button></div>`;
    el.innerHTML = html;
}
