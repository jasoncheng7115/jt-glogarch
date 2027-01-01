/* jt-glogarch — Closing the incidents that are over (added 1.68, security/settle.py): what would be closed
 * and why, what stays and why, and taking back what was closed together. Subjects and rule titles come
 * from logs or people: always esc(). */

const _stl = {d: null, off: new Set(), open: new Set(), timer: null, seq: 0};
const STL_KEEP = ['recent', 'unread', 'look', 'person', 'marked', 'stopped'];

function stlOpen() {
    _stl.d = null;
    _stl.off.clear();
    _stl.open.clear();
    document.getElementById('sec-settle-modal').style.display = 'flex';
    stlLoad();
}

function stlClose() { _stl.seq++; clearTimeout(_stl.timer); document.getElementById('sec-settle-modal').style.display = 'none'; }

async function stlLoad() {
    const el = document.getElementById('sec-settle-content'), my = ++_stl.seq;
    if (!_stl.d) el.innerHTML = `<span class="spinner-text">${esc(t('loading'))}</span>`;
    const d = await fetchJSON(`${API}/security/settle`);
    if (my !== _stl.seq) return;        // closed or reloaded meanwhile
    if (!d || d.error) { el.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}</p>`; return; }
    _stl.d = d;
    stlRender();
}

function _stlIds() { return _stl.d.groups.filter(g => !_stl.off.has(g.reason)).flatMap(g => g.ids); }

function stlItem(i) {
    return `<li>${secSevBadge(i.severity)} <button type="button" class="link-btn" data-act="stlIncident" data-args="[${Number(i.id)}]">#${Number(i.id)}</button>
        <span>${esc(secDetTitle(i.detector, i.title))}</span> <code>${esc(i.entity)}</code>${i.newer ? ` <span class="text-muted fs-08">${esc(t('stl_newer').replace('{n}', i.newer))}</span>` : ''}
        <span class="text-muted fs-08">${esc(secUtc(i.last_seen))}</span></li>`;
}

function stlGroup(g) {
    const open = _stl.open.has(g.reason), r = esc(JSON.stringify([g.reason]));
    return `<section class="stl-g"><div class="stl-h">
            <label class="sec-chk"><input type="checkbox" class="stl-pick" data-reason="${esc(g.reason)}" ${_stl.off.has(g.reason) ? '' : 'checked'}> <b>${esc(t('stl_r_' + g.reason))}</b></label>
            <button type="button" class="link-btn" data-act="stlToggle" data-args="${r}" aria-expanded="${open}"><span class="atkr-caret">${icon('chevron_down', 14)}</span> ${esc(t('camp_n_incidents').replace('{n}', formatNumber(g.count)))}</button></div>
        <p class="text-muted fs-085">${esc(t('stl_d_' + g.reason).replace('{d}', formatNumber(_stl.d.days)))}</p>
        ${open ? `<ul class="stl-list">${g.items.map(stlItem).join('')}</ul>${g.count > g.items.length ? `<p class="text-muted fs-085">+${esc(formatNumber(g.count - g.items.length))}</p>` : ''}` : ''}</section>`;
}

function stlRender() {
    const d = _stl.d, n = _stlIds().length, keep = STL_KEEP.filter(k => d.keep[k]);
    document.getElementById('sec-settle-content').innerHTML = `
        <p class="fs-085 text-muted">${esc(t('stl_help'))}</p>
        ${d.groups.length ? d.groups.map(stlGroup).join('') : `<p class="blk-note">${icon('check', 14)} <span>${esc(t('stl_none'))}</span></p>`}
        ${d.lookup ? `<p class="blk-note" id="stl-lookup">${icon('search', 14)} <span>${esc(t('stl_lookup').replace('{n}', formatNumber(d.lookup)))}</span>
            <button type="button" class="btn-sm btn-secondary" id="stl-check" data-act="stlCheck">${icon('search', 14)} ${esc(t('stl_btn_check'))}</button></p>` : ''}
        ${keep.length ? `<h4 class="sai-h4">${esc(t('stl_keep'))}</h4><ul class="stl-keep fs-085">${keep.map(k => `<li><span>${esc(t('stl_k_' + k))}</span><b>${esc(formatNumber(d.keep[k]))}</b></li>`).join('')}</ul>` : ''}
        ${d.batches.length ? `<h4 class="sai-h4">${esc(t('stl_last'))}</h4><ul class="stl-keep fs-085">${d.batches.map(b => `<li><span>${esc(secUtc(b.at))} · ${esc(stlBy(b.by))} · ${esc(t('camp_n_incidents').replace('{n}', formatNumber(b.count)))}</span>
            <button type="button" class="btn-sm btn-secondary" data-act="stlUndo" data-args="${esc(JSON.stringify([b.at, b.count]))}">${icon('refresh', 14)} ${esc(t('sec_btn_reopen'))}</button></li>`).join('')}</ul>` : ''}
        <div class="btn-row stl-foot"><button type="button" class="btn-primary" id="stl-go" data-act="stlGo" ${n ? '' : 'disabled'}>${icon('check', 16)} ${esc(t('camp_btn_close_n').replace('{n}', formatNumber(n)))}</button>
            <button type="button" class="btn-secondary" data-act="stlClose">${icon('close', 16)} ${esc(t('btn_cancel'))}</button></div>`;
    document.querySelectorAll('.stl-pick').forEach(b => b.addEventListener('change', () => {
        if (b.checked) _stl.off.delete(b.dataset.reason); else _stl.off.add(b.dataset.reason);
        stlRender();
    }));
}

// "auto" is the analysis itself, anything else a person's name
function stlBy(who) { return who === 'auto' ? t('stl_by_auto') : who || '—'; }

function stlToggle(r) { if (!_stl.open.delete(r)) _stl.open.add(r); stlRender(); }
function stlIncident(id) { stlClose(); entIncident(id); }

async function stlGo() {
    const ids = _stlIds(), b = document.getElementById('stl-go');
    b.disabled = true;
    const d = await fetchJSON(`${API}/security/settle`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ids})});
    if (!d || d.error) { secMsg(d && d.error, 'err'); b.disabled = false; return; }
    secMsg(t(d.kept ? 'camp_closed_kept' : 'camp_closed').replace('{n}', formatNumber(d.closed)).replace('{k}', formatNumber(d.kept)), 'ok');
    stlClose();
    secLoadOverview();
    secLoad(0);
}

function stlUndo(at, n) {
    showConfirm(esc(t('sec_btn_reopen')), esc(t('stl_undo_ask').replace('{n}', formatNumber(n))), async () => {
        const d = await fetchJSON(`${API}/security/settle/undo`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({at})});
        if (!d || d.error) secMsg(d && d.error, 'err');
        else secMsg(t('stl_undone').replace('{n}', formatNumber(d.opened)), 'ok');
        stlLoad();
        secLoadOverview();
        secLoad(0);
    });
}

// the look-up of the Attackers tab; the dialog follows it and then plans again
async function stlCheck() {
    document.getElementById('stl-check').disabled = true;
    const d = await fetchJSON(`${API}/security/attacks/check`, {method: 'POST'});
    if (d && d.error) secMsg(d.error, 'err');
    stlPoll(_stl.seq);
}

function stlPoll(my) {
    clearTimeout(_stl.timer);
    _stl.timer = setTimeout(async () => {
        const d = await fetchJSON(`${API}/security/attacks`);
        if (my !== _stl.seq) return;
        const p = d && d.progress || {}, box = document.querySelector('#stl-lookup span');
        if (!d || d.error || !d.checking) {
            if ((p.errors || []).length) secMsg(jobNote(p.errors[0]), 'err');
            stlLoad();
            return;
        }
        if (box) box.textContent = t('camp_checking').replace('{d}', formatNumber(p.done || 0)).replace('{n}', formatNumber(p.total || 0));
        stlPoll(my);
    }, 3000);
}
