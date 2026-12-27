/* jt-glogarch — Look back in the archives on the Security Incidents page (added 1.53): the archive
 * index, looking values up in every archive, and checking the archives against the threat lists.
 * Values, accounts and hosts come from logs and people: esc(). */

const _retro = {data: null, timer: null, res: null, open: null, asked: '', was: ''};

function retroShown() {
    const p = document.getElementById('sec-retro-panel');
    return !!p && !p.classList.contains('hidden');
}

async function retroLoad() {
    clearTimeout(_retro.timer);
    const d = await fetchJSON(`${API}/security/retro`);
    if (!retroShown()) return;
    const st = d && d.current ? d.current.status : '';
    // finished while the page watched (or a first visit): show the newest result
    if (d && d.history && d.history.length && (!_retro.res || (_retro.was === 'running' && st !== 'running')))
        await retroShow(d.history[0].id, true);
    _retro.was = st;
    _retro.data = d || {error: ''};
    retroRender();
    const busy = d && (st === 'running' || (d.index && d.index.running));
    if (busy) _retro.timer = setTimeout(retroLoad, st === 'running' ? 1500 : 5000);
}

async function retroShow(id, quiet) {
    const r = await fetchJSON(`${API}/security/retro/${id}`);
    if (!r || r.error) { secMsg(r && r.error, 'err'); return; }
    _retro.res = r;
    _retro.open = null;
    if (!quiet) retroRender();
}

async function retroAsk(mode) {
    const box = document.getElementById('retro-values');
    if (box) _retro.asked = box.value;
    const d = await fetchJSON(`${API}/security/retro`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(mode === 'feeds' ? {mode} : {mode, values: _retro.asked})});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    _retro.was = 'running';
    retroLoad();
}

async function retroCancel() {
    await fetchJSON(`${API}/security/retro/cancel`, {method: 'POST'});
    retroLoad();
}

async function retroSet(el) {
    const key = el.id === 'retro-auto' ? 'auto' : 'index';
    const d = await fetchJSON(`${API}/security/retro/settings`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({[key]: el.checked})});
    if (!d || d.error) secMsg(d && d.error, 'err');
    retroLoad();
}

function retroClear() {
    showConfirm(t('retro_clear'), t('retro_clear_ask'), async () => {
        const d = await fetchJSON(`${API}/security/retro/index/clear`, {method: 'POST'});
        if (!d || d.error) secMsg(d && d.error, 'err');
        retroLoad();
    });
}

function retroDetail(v) {
    _retro.open = _retro.open === v ? null : v;
    _retro.all = false;
    retroRender();
}

function retroAll() { _retro.all = true; retroRender(); }

function retroSwitch(id, on, label, help) {
    return `<div class="retro-set"><label class="tgl-switch"><input type="checkbox" role="switch" id="${id}" data-act-change="retroSet" data-act-self ${on ? 'checked' : ''}><span class="tgl-track" aria-hidden="true"></span> <span class="tgl-label">${esc(label)}</span></label>
        <div class="text-muted fs-085">${esc(help)}</div></div>`;
}

function retroIndex(d) {
    const ix = d.index, pct = ix.archives ? Math.floor(100 * ix.indexed / ix.archives) : 0;
    const note = ix.error ? `<span class="pk-err">${esc(jobNote(ix.error))}</span>`
        : ix.waiting ? `<span class="sec-cov-bad">${esc(t('retro_wait_' + ix.waiting))}</span>`
            : ix.running ? `<span class="spinner-text">${esc(t('retro_ix_running'))}</span>` : '';
    const bar = ix.enabled || ix.indexed ? `<div class="retro-ix">
        <svg class="retro-bar" viewBox="0 0 100 6" preserveAspectRatio="none" role="img" aria-label="${pct}%"><rect class="retro-bar-bg" width="100" height="6"/><rect class="retro-bar-on" width="${pct}" height="6"/></svg>
        <span>${esc(t('retro_ix_state').replace('{a}', formatNumber(ix.indexed)).replace('{b}', formatNumber(ix.archives)).replace('{s}', formatBytes(ix.bytes)))}</span>
        ${ix.failed ? `<span class="sec-cov-bad">${esc(t('retro_ix_failed').replace('{a}', formatNumber(ix.failed)))}</span>` : ''}${note}
        ${!ix.enabled && ix.indexed ? `<button class="btn-secondary btn-sm" data-act="retroClear">${icon('trash', 14)} ${esc(t('retro_clear'))}</button>` : ''}</div>` : '';
    return `<div class="retro-sets">${retroSwitch('retro-index', ix.enabled, t('retro_ix_on'), t('retro_ix_help'))}
        ${retroSwitch('retro-auto', d.auto, t('retro_auto'), t('retro_auto_help'))}</div>${bar}`;
}

function retroDetailRow(v) {
    const all = _retro.all || v.sources.length <= 12;
    const nets = (all ? v.sources : v.sources.slice(0, 10)).map(s => `<tr><td><code>${esc(s[0])}</code></td><td class="num">${formatNumber(s[1])}</td><td class="num">${formatNumber(s[2])}</td><td class="u-nowrap">${esc(secUtc(s[3]))}</td></tr>`).join('');
    const names = (k, list) => list.length ? `<div><span class="text-muted">${esc(t(k))}</span> ${list.map(x => `<code>${esc(x[0])}</code> <span class="text-muted">${formatNumber(x[1])}</span>`).join(' &nbsp;')}</div>` : '';
    const smp = v.samples.map(s => `<div class="retro-smp">${esc(s)}</div>`).join('');
    return `<tr class="retro-more"><td colspan="7">
        ${nets ? `<table class="retro-src"><thead><tr><th>${esc(t('retro_th_src'))}</th><th class="num">${esc(t('retro_th_count'))}</th><th class="num">${esc(t('retro_th_allowed'))}</th><th>${esc(t('retro_th_last'))}</th></tr></thead><tbody>${nets}</tbody></table>` : ''}
        ${all ? '' : `<button type="button" class="link-btn" data-act="retroAll">${esc(t('retro_src_all').replace('{a}', formatNumber(v.sources.length)))}</button>`}
        ${all && v.source_count > v.sources.length ? `<p class="text-muted fs-085">${esc(t('retro_src_more').replace('{a}', formatNumber(v.source_count)))}</p>` : ''}
        ${names('retro_accounts', v.accounts)}${names('retro_hosts', v.hosts)}
        ${smp ? `<div class="retro-smps"><div class="text-muted">${esc(t('retro_samples'))}</div>${smp}</div>` : ''}</td></tr>`;
}

function retroWhen(v, ts) {      // the first and last archive were not both read: the time is only the best known
    return v.count && v.ends_read ? `<td class="u-nowrap">${esc(secUtc(ts))}</td>`
        : `<td class="u-nowrap text-muted" title="${esc(t('retro_when_about'))}">~ ${esc(secUtc(ts))}</td>`;
}

function retroResult(r) {
    const x = r.result, vals = x.values;
    const head = `<h4>${esc(t(r.mode === 'feeds' ? 'retro_r_feeds' : 'retro_r_values'))} <span class="text-muted fs-085">${esc(secUtc(r.ran_at))} · ${esc(r.ran_by || t('retro_by_auto'))}</span></h4>`;
    const said = [t('retro_cover').replace('{a}', formatNumber(x.covered)).replace('{b}', formatNumber(x.archives))
        + (x.from ? `${getLang() === 'en' ? ' ' : ''}${t('retro_span').replace('{a}', secUtc(x.from)).replace('{b}', secUtc(x.to))}` : '')];
    const warn = [];
    if (x.covered < x.archives) warn.push(t('retro_not_covered').replace('{a}', formatNumber(x.archives - x.covered)));
    if (x.incomplete) warn.push(t('retro_incomplete').replace('{a}', formatNumber(x.incomplete)));
    if (x.read < x.to_read) warn.push(t('retro_not_read').replace('{a}', formatNumber(x.read)).replace('{b}', formatNumber(x.to_read)));
    if (x.failed) warn.push(t('retro_failed').replace('{a}', formatNumber(x.failed)));
    if (x.cancelled) warn.push(t('retro_cancelled'));
    const rows = vals.map(v => `<tr>
        <td><button type="button" class="link-btn retro-val" data-act="retroDetail" data-arg="${esc(v.value)}" aria-expanded="${_retro.open === v.value}">${esc(v.value)}</button>${v.new ? ` <span class="sec-tag">${esc(t('retro_new'))}</span>` : ''}
            ${v.feeds.length ? `<div class="text-muted fs-08">${esc(v.feeds.join(', '))}</div>` : ''}</td>
        <td class="num">${v.count ? formatNumber(v.count) : `<span class="text-muted">${esc(t('retro_unconfirmed'))}</span>`}${v.complete || !v.count ? '' : '+'}</td>
        <td class="num">${v.count ? formatNumber(v.allowed) : '—'}</td><td class="num">${v.count ? formatNumber(v.blocked) : '—'}</td>
        ${retroWhen(v, v.first)}${retroWhen(v, v.last)}
        <td class="num">${formatNumber(v.source_count)}</td></tr>${_retro.open === v.value ? retroDetailRow(v) : ''}`).join('');
    const none = x.absent || [];
    return `<div class="blind-sec">${head}
        <p class="text-muted fs-085">${esc(said.join(' '))}</p>
        ${warn.length ? `<p class="sec-cov-bad fs-085">${esc(warn.join(' '))}</p>` : ''}
        ${rows ? `<div class="table-wrap"><table class="blind-table"><thead><tr><th>${esc(t('retro_th_value'))}</th><th class="num">${esc(t('retro_th_count'))}</th><th class="num">${esc(t('retro_th_allowed'))}</th><th class="num">${esc(t('retro_th_blocked'))}</th><th>${esc(t('retro_th_first'))}</th><th>${esc(t('retro_th_last'))}</th><th class="num">${esc(t('retro_th_srcs'))}</th></tr></thead><tbody>${rows}</tbody></table></div>`
        : `<p>${esc(t(r.mode === 'feeds' ? 'retro_none_feeds' : 'retro_none_values'))}</p>`}
        ${rows && none.length ? `<p class="text-muted fs-085">${esc(t('retro_not_found'))} ${none.slice(0, 20).map(a => `<code>${esc(a)}</code>`).join(' &nbsp;')}${none.length > 20 ? ` +${formatNumber(none.length - 20)}` : ''}</p>` : ''}</div>`;
}

function retroRender() {
    const el = document.getElementById('sec-retro-panel'), d = _retro.data;
    if (!el || !d) return;
    const box = document.getElementById('retro-values');
    if (box) _retro.asked = box.value;                       // a redraw while someone types keeps the text
    const typing = box && document.activeElement === box ? [box.selectionStart, box.selectionEnd] : null;
    let html = `<h3>${icon('clock', 18)} ${esc(t('retro_title'))}</h3><p class="text-muted fs-085">${esc(t('retro_help'))}</p>`;
    if (d.error !== undefined) { el.innerHTML = html + `<p class="pk-err">${esc(d.error)}</p>`; return; }
    const cur = d.current || {}, running = cur.status === 'running', ready = d.index.indexed > 0;
    const off = running || !ready ? 'disabled' : '';
    const state = running ? `<span class="spinner-text">${esc(t('retro_p_' + (cur.phase || 'index')).replace('{a}', formatNumber(cur.done)).replace('{b}', formatNumber(cur.total)))}</span>
            <button class="btn-secondary btn-sm" data-act="retroCancel">${icon('close', 14)} ${esc(t('btn_cancel'))}</button>`
        : cur.status === 'error' ? `<span class="pk-err">${esc(jobNote(cur.error || ''))}</span>` : '';
    html += `${retroIndex(d)}
        <div class="blind-sec"><h4>${esc(t('retro_ask'))}</h4><p class="text-muted fs-085">${esc(t('retro_ask_help'))}</p>
        <textarea id="retro-values" class="retro-values" rows="4" spellcheck="false" aria-label="${esc(t('retro_ask'))}" placeholder="203.0.113.5&#10;bad.example.com&#10;user:alice">${esc(_retro.asked)}</textarea>
        <div class="blind-bar"><button class="btn-primary btn-sm" data-act="retroAsk" data-arg="values" ${off}>${icon('search', 14)} ${esc(t('retro_btn_values'))}</button>
            <button class="btn-secondary btn-sm" data-act="retroAsk" data-arg="feeds" ${off || (d.ti_enabled ? '' : 'disabled')}>${icon('warning', 14)} ${esc(t('retro_btn_feeds'))}</button>${state}
            ${ready ? '' : `<span class="text-muted fs-085">${esc(t('retro_need_index'))}</span>`}${ready && !d.ti_enabled ? `<span class="text-muted fs-085">${esc(t('retro_need_ti'))}</span>` : ''}</div></div>`;
    if (_retro.res) html += retroResult(_retro.res);
    if (d.history.length) html += `<div class="blind-sec"><h4>${esc(t('retro_history'))} <span class="blind-n">${formatNumber(d.history.length)}</span></h4>
        <div class="table-wrap"><table class="blind-table"><thead><tr><th>${esc(t('retro_th_when'))}</th><th>${esc(t('retro_th_what'))}</th><th>${esc(t('retro_th_by'))}</th><th class="num">${esc(t('retro_th_found'))}</th></tr></thead><tbody>${d.history.map(h => {
        const a = (h.asked || '').split('\n').filter(Boolean);
        const what = h.mode === 'feeds' ? t('retro_btn_feeds') : a.slice(0, 3).join(', ') + (a.length > 3 ? ` +${a.length - 3}` : '');
        return `<tr><td class="u-nowrap">${esc(secUtc(h.ran_at))}</td><td><button type="button" class="link-btn" data-act="retroShow" data-args="${esc(JSON.stringify([h.id]))}">${esc(what)}</button></td><td>${esc(h.ran_by || t('retro_by_auto'))}</td><td class="num">${formatNumber(h.found)}</td></tr>`;
    }).join('')}</tbody></table></div></div>`;
    el.innerHTML = html;
    if (typing) { const b = document.getElementById('retro-values'); b.focus(); b.setSelectionRange(...typing); }
}
