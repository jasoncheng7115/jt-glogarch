/* jt-glogarch — Attackers (added 1.66): the open incidents put together by the outside address they come
 * from, how far each one got, and closing the ones without success. Addresses, paths, account and
 * host names come from logs: always esc(). */

const _atkr = {d: null, open: new Set(), shown: 50, timer: null, search: null};
const ATKR_STEP = 50;

// "Refused · the WAF blocked every request" (metrics.outcome, security/outcome.py)
function outWhy(o) {
    const why = (o.basis || []).map(b => t('sec_ob_' + b)).join(' · ');
    return why || (o.result === 'unknown' ? t('sec_ob_none') : '');
}

function outChip(o) {
    const r = o && o.result;
    return r ? `<span class="sec-tag out-${esc(r)}">${icon({stopped: 'shield', no_sign: 'check', look: 'warning', unknown: 'info'}[r] || 'info', 12)} ${esc(t('sec_out_' + r))}</span>`
        : `<span class="text-muted fs-085">${esc(t('camp_unchecked'))}</span>`;
}

// the records of the rest of its time could not be read: nothing is concluded from it
function outPart() { return `<span class="sec-tag">${esc(t('camp_part'))}</span>`; }

function outDetails(o) {
    if (!o) return '';
    const list = (k, v) => Array.isArray(v) && v.length ? `<div class="sec-ctx"><span class="text-muted">${esc(t('sec_od_' + k))}${esc(t('sec_colon'))}</span>${v.slice(0, 5).map(x => {
        const [name, n] = Array.isArray(x) ? x : [x, 0];
        return `<span class="sec-ctx-v"><code>${esc(String(name))}</code>${n > 1 ? ` ×${esc(formatNumber(n))}` : ''}</span>`;
    }).join('<span class="sep">·</span>')}</div>` : '';
    return list('logins', o.logins) + list('ok_paths', o.ok_paths) + list('inside', o.inside)
        + (o.shared === 'cdn' || o.shared === 'dns' ? `<div class="sec-ctx text-muted">${esc(t('sec_od_shared_' + o.shared))}</div>` : '');
}

// the line under an incident's figures
function outLine(m) {
    const o = m && m.outcome;
    if (!o || !o.result) return '';
    const why = outWhy(o);
    return `<div class="sec-ctx">${outChip(o)}${o.tried === 'part' ? outPart() : ''}${why ? ` <span>${esc(why)}</span>` : ''}</div>${outDetails(o)}`;
}

function outKinds(list) { return (list || []).map(k => `<span class="sec-tag">${esc(t('sec_k_' + k))}</span>`).join(''); }

async function atkrLoad() {
    const el = document.getElementById('atkr-body');
    if (!el) return;
    if (!_atkr.d) el.innerHTML = `<span class="spinner-text">${esc(t('loading'))}</span>`;
    const d = await fetchJSON(`${API}/security/attacks`);
    if (!d || d.error) { el.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}</p>`; return; }
    _atkr.d = d;
    atkrRender();
    atkrPoll();
}

function atkrPoll() {
    clearTimeout(_atkr.timer);
    if (_atkr.d && _atkr.d.checking) _atkr.timer = setTimeout(() => {
        const p = document.getElementById('sec-attacks-panel');
        if (p && !p.classList.contains('hidden')) atkrLoad();
    }, 3000);
}

function atkrFilter() { _atkr.shown = ATKR_STEP; if (_atkr.d) atkrRender(); }
function atkrSearch() { clearTimeout(_atkr.search); _atkr.search = setTimeout(atkrFilter, 200); }
function atkrMore() { _atkr.shown += ATKR_STEP; atkrRender(); }

function _atkrRows() {
    const f = document.getElementById('atkr-f').value, q = document.getElementById('atkr-q').value.trim().toLowerCase();
    return _atkr.d.attackers.filter(g => {
        if (f === 'multi' ? new Set(g.kinds.map(k => k === 'ai' ? 'web' : k)).size < 2 : f === 'none' ? g.result : f && g.result !== f) return false;
        return !q || [g.address, ...g.targets, ...g.incidents.map(i => i.entity + ' ' + secDetTitle(i.detector, i.title))].some(s => String(s).toLowerCase().includes(q));
    });
}

function atkrRender() {
    const d = _atkr.d, el = document.getElementById('atkr-body');
    document.getElementById('atkr-state').textContent = t('camp_state').replace('{a}', formatNumber(d.total)).replace('{n}', formatNumber(d.open));
    const chk = document.getElementById('atkr-check'), cls = document.getElementById('atkr-close');
    chk.classList.toggle('hidden', !d.unchecked);
    chk.disabled = d.checking;
    chk.innerHTML = `${icon('search', 16)} ${esc(t('camp_btn_check').replace('{n}', formatNumber(d.unchecked)))}`;
    cls.classList.toggle('hidden', !d.closable.length);
    cls.disabled = d.checking;
    cls.innerHTML = `${icon('check', 16)} ${esc(t('camp_btn_close').replace('{n}', formatNumber(d.closable.length)))}`;
    const p = d.progress || {}, note = (cl, ic, s) => `<p class="blk-note ${cl}">${icon(ic, 14)} <span>${esc(s)}</span></p>`;
    let h = '';
    if (d.checking) h += note('', 'clock', t('camp_checking').replace('{d}', formatNumber(p.done || 0)).replace('{n}', formatNumber(p.total || 0)));
    (p.errors || []).forEach(e => { h += note('blk-warn', 'warning', jobNote(e)); });
    const rows = _atkrRows(), part = rows.slice(0, _atkr.shown);
    h += !d.attackers.length ? `<p class="text-muted">${esc(t('camp_none'))}</p>`
        : !rows.length ? `<p class="text-muted">${esc(t('camp_none_match'))}</p>`
        : `<div class="table-wrap"><table class="sec-table atkr-table"><thead><tr>${['camp_th_addr', 'camp_th_result', 'camp_th_kinds', 'camp_th_targets', 'camp_th_incidents', 'camp_th_time', ''].map(k => `<th>${k ? esc(t(k)) : ''}</th>`).join('')}</tr></thead>
            <tbody>${part.map(atkrRow).join('')}</tbody></table></div>`;
    if (rows.length > part.length) h += `<button class="btn-secondary atkr-more" data-act="atkrMore">${icon('plus', 14)} ${esc(t('camp_more').replace('{n}', formatNumber(Math.min(ATKR_STEP, rows.length - part.length))))}</button>`;
    const foot = [];
    if (d.total > d.attackers.length) foot.push(t('camp_cut').replace('{n}', formatNumber(d.attackers.length)).replace('{m}', formatNumber(d.total)));
    if (d.other) foot.push(t('camp_other').replace('{n}', formatNumber(d.other)));
    if (d.open > d.read) foot.push(t('camp_unread').replace('{n}', formatNumber(d.read)).replace('{m}', formatNumber(d.open)));
    el.innerHTML = h + foot.map(s => `<p class="text-muted fs-085">${esc(s)}</p>`).join('');
}

function atkrRow(g) {
    const key = `${g.server}|${g.address}`, open = _atkr.open.has(key), o = g.outcome;
    const aiWon = g.incidents.some(i => i.ai_outcome === 'succeeded');
    const tags = (g.shared ? `<span class="sec-tag" title="${esc(t('sec_od_shared_' + g.shared))}">${esc(t('camp_shared'))}</span>` : '')
        + (g.blocked_until ? `<span class="sec-tag" title="${esc(t('camp_blocked_tip').replace('{t}', secUtc(g.blocked_until)))}">${icon('block', 12)} ${esc(t('camp_blocked'))}</span>` : '');
    const n = g.incidents.length + g.more;
    const acts = (g.blocked_until || g.shared ? '' : blkIcon(g)) + `<button type="button" class="btn-sm btn-secondary" data-act="riskShowIncidents" data-args="${esc(JSON.stringify([g.address, '90']))}" title="${esc(t('camp_open_list'))}" aria-label="${esc(t('camp_open_list'))}">${icon('filter', 14)}</button>`;
    return `<tr class="sec-row sec-row-${esc(g.severity)}">
        <td class="sec-entity">${entName(g.address)}<div>${secSevBadge(g.severity)}${tags}</div></td>
        <td class="atkr-out">${outChip(o)}${aiWon ? `<span class="sec-tag sec-tag-warn">${esc(t('camp_ai_succeeded'))}</span>` : ''}${o ? `<div class="fs-085 atkr-why">${esc(outWhy(o))}</div>` : ''}</td>
        <td><div class="atkr-kinds">${outKinds(g.kinds)}</div>${g.tactics.length ? `<div class="text-muted fs-08" title="MITRE ATT&amp;CK">${esc(g.tactics.map(x => t('atk_' + x)).join(' · '))}</div>` : ''}</td>
        <td class="fs-085 atkr-targets">${g.targets.length ? g.targets.slice(0, 3).map(v => `<div title="${esc(v)}"><code>${esc(v)}</code></div>`).join('') : '—'}</td>
        <td class="u-nowrap"><button type="button" class="link-btn" data-act="atkrToggle" data-args="${esc(JSON.stringify([key]))}" aria-expanded="${open}"><span class="atkr-caret">${icon('chevron_down', 14)}</span> ${esc(t('camp_n_incidents').replace('{n}', formatNumber(n)))}</button><div class="text-muted fs-08">${g.events ? esc(t('camp_n_events').replace('{n}', formatNumber(g.events))) : ''}</div></td>
        <td class="u-nowrap fs-085"><div>${esc(secUtc(g.first_seen))}</div><div>${esc(secUtc(g.last_seen))}</div></td>
        <td class="sec-actions"><div class="atkr-acts">${acts}</div></td>
    </tr>${open ? atkrDetail(g) : ''}`;
}

function blkIcon(g) {
    const inc = g.incidents.find(i => i.entity === g.address);
    return blkCan(g.address, true) ? `<button type="button" class="btn-sm btn-secondary" data-act="blkOpen" data-args="${esc(JSON.stringify([g.address, inc ? inc.id : null]))}" title="${esc(t('blk_btn_block'))}" aria-label="${esc(t('blk_btn_block'))}">${icon('block', 14)}</button>` : '';
}

function atkrDetail(g) {
    const li = g.incidents.map(i => `<li>${secSevBadge(i.severity)} <button type="button" class="link-btn" data-act="entIncident" data-args="[${Number(i.id)}]">#${Number(i.id)}</button>
        <span>${esc(secDetTitle(i.detector, i.title))}</span>${i.entity !== g.address ? ` <code>${esc(i.entity)}</code>` : ''} ${i.result ? outChip(i) : ''}${i.part ? outPart() : ''}${secVerdictChip(i.verdict)}
        <span class="text-muted fs-08">${esc(secUtc(i.last_seen))}</span></li>`).join('');
    return `<tr class="atkr-detail"><td colspan="7">${g.outcome ? `<div class="sec-ctx-box fs-085">${outDetails(g.outcome)}</div>` : ''}<ul>${li}</ul>
        ${g.more ? `<p class="text-muted fs-085">+${esc(formatNumber(g.more))}</p>` : ''}</td></tr>`;
}

function atkrToggle(key) { if (!_atkr.open.delete(key)) _atkr.open.add(key); atkrRender(); }

async function atkrCheck() {
    document.getElementById('atkr-check').disabled = true;
    const d = await fetchJSON(`${API}/security/attacks/check`, {method: 'POST'});
    if (!d || d.error) secMsg(d && d.error, 'err');
    atkrLoad();
}

function atkrClose() {
    const ids = _atkr.d.closable.slice();
    showConfirm(esc(t('camp_close_title')), esc(t('camp_close_ask').replace('{n}', formatNumber(ids.length))), async () => {
        const d = await fetchJSON(`${API}/security/attacks/close`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ids})});
        if (!d || d.error) secMsg(d && d.error, 'err');
        else secMsg(t(d.kept ? 'camp_closed_kept' : 'camp_closed').replace('{n}', formatNumber(d.closed)).replace('{k}', formatNumber(d.kept)), 'ok');
        atkrLoad();
        secLoad(0);
    });
}
