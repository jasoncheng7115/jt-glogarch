// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 Jason Cheng (Jason Tools)
// 1.45: what can be done with an answer once it is there: a block list file, a saved search in Graylog,
// a comparison with an earlier period, a message to colleagues; and the handover of a shift.
// Uses the dialog of ai_export.js (_aixOpen, _aixErr, aiExportClose).

const _aif = {open: null, d: null, mid: null, hid: null, timer: null};
const AIF_ACTS = [['aiCompareDialog', 'report', 'ai_act_compare'], ['aiSavedSearchDialog', 'search', 'ai_act_saved_search'],
                  ['aiBlocklistDialog', 'shield', 'ai_act_blocklist'], ['aiShareDialog', 'send', 'ai_act_share']];

function aiMoreHtml(m, i) {
    if (!m.id || _aif.open !== m.id || _aiAccess().ai_only) return '';
    return `<div class="ai-fus ai-more-acts">${AIF_ACTS.map(([act, ic, key]) =>
        `<button type="button" class="ai-fu" data-act="${act}" data-arg="${i}">${icon(ic, 14)}<span>${esc(t(key))}</span></button>`).join('')}</div>`;
}

function aiMoreToggle(i) {
    const m = ((_ai.conv && _ai.conv.messages) || [])[Number(i)];
    if (!m || !m.id) return;
    _aif.open = _aif.open === m.id ? null : m.id;
    const box = document.querySelector(`.ai-msg-bot[data-mid="${m.id}"]`);
    document.querySelectorAll('.ai-more-acts').forEach(el => el.remove());
    document.querySelectorAll('.ai-more-btn').forEach(b => b.setAttribute('aria-expanded', 'false'));
    if (!box || !_aif.open) return;
    box.querySelector('.ai-foot').insertAdjacentHTML('afterend', aiMoreHtml(m, Number(i)));
    box.querySelector('.ai-more-btn').setAttribute('aria-expanded', 'true');
    box.querySelector('.ai-more-acts').scrollIntoView({block: 'nearest'});
}

function _aifClose(key) {
    return `<button class="btn-secondary" data-act="aiExportClose">${icon('close', 16)} ${esc(t(key || 'btn_cancel'))}</button>`;
}

function _aifNote(key) {
    return `<div class="ai-note aix-help">${icon('info', 14)}<span>${esc(t(key))}</span></div>`;
}

function _aifPost(url, body) {
    return fetchJSON(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
}

// opens the dialog and reads what it needs; null (with the reason shown) when there is nothing to show
async function _aifStart(i, titleKey, ic, path) {
    const m = ((_ai.conv && _ai.conv.messages) || [])[Number(i)];
    if (!m || !m.id) return null;
    Object.assign(_aif, {mid: m.id, d: null});
    _aix.mode = path;
    _aixOpen(titleKey, ic);
    const d = await fetchJSON(`${API}/ai/messages/${encodeURIComponent(m.id)}/${path}?lang=${encodeURIComponent(getLang())}`);
    if (_aix.mode !== path || _aif.mid !== m.id) return null;      // another dialog was opened meanwhile
    if (!d || d.error) {
        document.getElementById('ai-export-content').innerHTML =
            `<div class="pk-message pk-err">${esc((d && d.error) || '')}</div><div class="sec-ai-btns">${_aifClose('btn_close')}</div>`;
        return null;
    }
    _aif.d = d;
    return document.getElementById('ai-export-content');
}

function _aifEmpty(box, key) {
    box.innerHTML = `${_aifNote(key)}<div class="sec-ai-btns">${_aifClose('btn_close')}</div>`;
}

function _aifCh(c) {
    return c === 'webhook' ? t('notify_webhook') : ((CHANNEL_LABELS[c] || [])[1] || c);
}

function _aifQuery(q) {
    return (!q || q === '*' || q === '*:*') ? t('ai_alert_all') : q;
}

// --- block list ----------------------------------------------------------------------------------

async function aiBlocklistDialog(i) {
    const box = await _aifStart(i, 'ai_act_blocklist', 'shield', 'blocklist');
    if (!box) return;
    const d = _aif.d;
    const left = d.left_out.length ? `<p class="text-muted fs-085">${esc(t('ai_bl_left'))}${esc(t('sec_colon'))}${d.left_out.map(x =>
        `<code>${esc(x.value)}</code> ${esc(t('ai_bl_why_' + x.why))}`).join(', ')}</p>` : '';
    if (!d.items.length) {
        box.innerHTML = `${_aifNote('ai_bl_none')}${left}<div class="sec-ai-btns">${_aifClose('btn_close')}</div>`;
        return;
    }
    const tag = (cls, text) => `<span class="sec-tag ${cls}">${esc(text)}</span>`;
    box.innerHTML = `${_aifNote('ai_bl_help')}
        <div class="aix-fp-list">${d.items.map((x, k) => `<label class="sec-chk aix-fp-row"><input type="checkbox" class="aif-bl" data-k="${k}"${x.feeds.length && !x.known && !x.shared ? ' checked' : ''}>
            <code>${esc(x.value)}</code>${x.kind !== 'ip' ? tag('', t('ai_bl_kind_' + x.kind)) : ''}${x.feeds.length
                ? tag('aix-st-bad', t('ai_bl_feed').replace('{f}', x.feeds.map(f => (typeof f === 'string' ? f : f.name || f.feed || '')).filter(Boolean).join(', '))) : ''}${x.known
                ? tag('sec-tag-warn', t('ai_bl_known')) : ''}${x.shared ? tag('sec-tag-warn', t('ai_bl_shared').replace('{s}', x.shared)) : ''}</label>`).join('')}</div>
        ${left}
        <div class="sec-form aix-form">
            <div><label for="aif-bl-fmt">${esc(t('ai_bl_format'))}</label><select id="aif-bl-fmt">${d.formats.map(f =>
                `<option value="${esc(f)}">${esc(t('ai_bl_fmt_' + f))}</option>`).join('')}</select></div>
            <div><label for="aif-bl-name">${esc(t('ai_bl_name'))}</label><input type="text" id="aif-bl-name" class="pk-input" maxlength="60" value="${esc(d.name)}"></div>
        </div>
        <div class="pk-message hidden" id="aix-msg"></div>
        <div class="sec-ai-btns">${_aifClose()}<button class="btn-primary" id="aix-go" data-act="aiBlocklistSave">${icon('download', 16)} ${esc(t('ai_bl_save'))}</button></div>`;
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

async function aiBlocklistSave() {
    const values = [...document.querySelectorAll('.aif-bl:checked')].map(el => _aif.d.items[Number(el.dataset.k)].value);
    const go = document.getElementById('aix-go');
    _aixErr('');
    go.disabled = true;
    const r = await _aifPost(`${API}/ai/messages/${encodeURIComponent(_aif.mid)}/blocklist`,
        {values, format: document.getElementById('aif-bl-fmt').value, name: document.getElementById('aif-bl-name').value.trim()});
    go.disabled = false;
    if (!r || r.error) { _aixErr(r && r.error); return; }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([r.content], {type: 'text/plain;charset=utf-8'}));
    a.download = r.filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    const msg = document.getElementById('aix-msg');
    msg.className = 'pk-message pk-ok';
    msg.textContent = t(r.left ? 'ai_bl_done_left' : 'ai_bl_done').replace('{f}', r.filename).replace('{n}', r.items).replace('{l}', r.left);
}

// --- saved search in Graylog ---------------------------------------------------------------------

async function aiSavedSearchDialog(i) {
    const box = await _aifStart(i, 'ai_act_saved_search', 'search', 'saved-search');
    if (!box) return;
    const d = _aif.d;
    if (!d.queries.length) { _aifEmpty(box, 'ai_ss_none'); return; }
    if (d.need_signin) {
        box.innerHTML = `<div class="ai-note aix-help">${icon('lock', 14)}<span>${esc(t('ai_ss_signin'))}</span></div>
            <div class="sec-ai-btns">${_aifClose()}<button type="button" class="btn-primary" data-act="aiAlertSignin">${icon('login', 16)} ${esc(t('ai_signin_btn'))}</button></div>`;
        return;
    }
    box.innerHTML = `${_aifNote('ai_ss_help')}
        <div class="sec-form aix-form">
            <div class="sec-wide"><label for="aif-ss-q">${esc(t('ai_alert_query'))}</label><select id="aif-ss-q" data-act-change="aiSavedSearchPick">${d.queries.map((q, k) =>
                `<option value="${k}">${esc(_aifQuery(q.query).slice(0, 140))}</option>`).join('')}</select>
                <code class="aix-al-qtext" id="aif-ss-qtext"></code></div>
            <div class="sec-wide"><label for="aif-ss-title">${esc(t('ai_ss_title'))}</label>
                <input type="text" id="aif-ss-title" class="pk-input" maxlength="200" value="${esc(((_ai.conv && _ai.conv.title) || '').slice(0, 180))}"></div>
            <div class="sec-wide"><label for="aif-ss-range">${esc(t('ai_dash_range'))}</label><select id="aif-ss-range"></select></div>
        </div>
        <div class="pk-message hidden" id="aix-msg"></div>
        <div class="sec-ai-btns">${_aifClose()}<button class="btn-primary" id="aix-go" data-act="aiSavedSearchCreate">${icon('search', 16)} ${esc(t('ai_ss_create'))}</button></div>`;
    aiSavedSearchPick();
}

function aiSavedSearchPick() {
    const q = _aif.d.queries[Number(document.getElementById('aif-ss-q').value) || 0];
    const qt = document.getElementById('aif-ss-qtext');
    qt.textContent = q.query || '*';
    qt.classList.toggle('hidden', (q.query || '').length <= 80);
    document.getElementById('aif-ss-range').innerHTML = ['8h', '1d', '7d', '30d'].map(r => `<option value="${r}">${esc(t('ai_dash_r_' + r))}</option>`).join('')
        + (q.range ? `<option value="answer">${esc(t('ai_ss_r_answer').replace('{a}', formatDT(q.range.from)).replace('{b}', formatDT(q.range.to)))}</option>` : '');
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

async function aiSavedSearchCreate() {
    const q = _aif.d.queries[Number(document.getElementById('aif-ss-q').value) || 0];
    const title = document.getElementById('aif-ss-title').value.trim();
    if (!title) { _aixErr(t('srv_ai_ss_title')); return; }
    const go = document.getElementById('aix-go');
    go.disabled = true;
    _aixErr('');
    const r = await _aifPost(`${API}/ai/messages/${encodeURIComponent(_aif.mid)}/saved-search`,
        {k: q.k, title, range: document.getElementById('aif-ss-range').value});
    if (!r || r.error) {
        go.disabled = false;
        if (r && r.need_signin) { aiAlertSignin(); return; }
        _aixErr(r && r.error);
        return;
    }
    const url = /^https?:\/\//.test(r.url || '') ? r.url : '';
    document.getElementById('ai-export-content').innerHTML = `
        <div class="pk-message pk-ok">${icon('check', 16)} ${esc(t('ai_ss_done').replace('{t}', title))}</div>
        <div class="sec-ai-btns">${_aifClose('btn_close')}${url
            ? `<a class="btn-primary" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${icon('open_window', 16)} ${esc(t('ai_ss_open'))}</a>` : ''}</div>`;
}

// --- comparison with an earlier period -----------------------------------------------------------

async function aiCompareDialog(i) {
    const box = await _aifStart(i, 'ai_act_compare', 'report', 'compare');
    if (!box) return;
    const d = _aif.d;
    if (!d.searches.length) { _aifEmpty(box, 'ai_cmp_none'); return; }
    box.innerHTML = `${_aifNote('ai_cmp_help')}
        <div class="sec-form aix-form">
            <div class="sec-wide"><label for="aif-cmp-s">${esc(t('ai_alert_query'))}</label><select id="aif-cmp-s">${d.searches.map((s, k) =>
                `<option value="${k}">${esc((s.title || _aifQuery(s.query)).slice(0, 140))}</option>`).join('')}</select></div>
            <div class="sec-wide"><label for="aif-cmp-d">${esc(t('ai_cmp_with'))}</label><select id="aif-cmp-d">${d.days.map(n =>
                `<option value="${n}" ${n === 7 ? 'selected' : ''}>${esc(t('ai_cmp_d' + n))}</option>`).join('')}</select></div>
        </div>
        <div class="pk-message hidden" id="aix-msg"></div>
        <div id="aif-cmp-res"></div>
        <div class="sec-ai-btns">${_aifClose('btn_close')}<button class="btn-primary" id="aix-go" data-act="aiCompareRun">${icon('report', 16)} ${esc(t('ai_cmp_run'))}</button></div>`;
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

function _aifNum(v) {
    return v == null ? '—' : (Number.isInteger(v) ? formatNumber(v) : formatNumber(Math.round(v * 100) / 100));
}

function _aifPct(p) {
    if (p == null) return '';
    const v = Math.abs(p) >= 10 ? Math.round(p) : Math.round(p * 10) / 10;
    return `${v > 0 ? '+' : ''}${formatNumber(v)}%`;
}

function aiCompareHtml(r) {
    const span = g => `${formatDT(g.from)} – ${formatDT(g.to)}`;
    const tag = s => s === 'both' ? '' : `<span class="sec-tag ${s === 'new' ? 'sec-tag-new' : ''}">${esc(t('ai_cmp_' + s))}</span>`;
    const row = (name, x, cls) => `<tr${cls ? ` class="${cls}"` : ''}><td>${name}</td><td class="num">${esc(_aifNum(x.now))}</td><td class="num">${esc(_aifNum(x.before))}</td><td class="num">${esc(_aifPct(x.pct))}</td></tr>`;
    return `<code class="aix-al-qtext">${esc(r.query)}</code>
        ${r.before_empty ? `<div class="ai-note aix-help">${icon('warning', 14)}<span>${esc(t('ai_cmp_before_empty'))}</span></div>` : ''}
        <div class="table-wrap aif-cmp"><table class="data-table"><thead><tr><th>${esc(r.fields.join(' + ') || t('ai_cmp_messages'))}</th>
            <th class="num" title="${esc(span(r.range))}">${esc(t('ai_cmp_now'))}</th><th class="num" title="${esc(span(r.before_range))}">${esc(t('ai_cmp_before'))}</th><th class="num">${esc(t('ai_cmp_change'))}</th></tr></thead><tbody>
            ${row(esc(t('ai_cmp_total')), r, 'aif-cmp-total')}
            ${r.rows.map(x => row(`<span class="aif-cmp-key">${esc(x.key.join(' / '))}</span> ${tag(x.state)}`, x)).join('')}</tbody></table></div>
        ${r.metric && r.metric !== 'count' ? `<p class="text-muted fs-085">${esc(t('ai_cmp_metric').replace('{m}', r.metric))}</p>` : ''}
        ${r.rows_error ? `<div class="pk-message pk-err">${esc(r.rows_error)}</div>` : ''}
        ${r.more ? `<p class="text-muted fs-085">${esc(t('ai_cmp_more').replace('{n}', r.more))}</p>` : ''}
        ${r.rows.some(x => x.state === 'not_listed') ? `<p class="text-muted fs-085">${esc(t('ai_cmp_not_listed_note'))}</p>` : ''}
        <p class="text-muted fs-085">${esc(t('ai_cmp_now'))}${esc(t('sec_colon'))}${esc(span(r.range))}<br>${esc(t('ai_cmp_before'))}${esc(t('sec_colon'))}${esc(span(r.before_range))}</p>`;
}

async function aiCompareRun() {
    const mid = _aif.mid;
    const s = _aif.d.searches[Number(document.getElementById('aif-cmp-s').value) || 0];
    const go = document.getElementById('aix-go');
    const res = document.getElementById('aif-cmp-res');
    go.disabled = true;
    _aixErr('');
    res.innerHTML = `<p class="text-muted"><span class="spinner-text">${esc(t('ai_cmp_running'))}</span></p>`;
    const r = await fetchJSON(`${API}/ai/messages/${encodeURIComponent(mid)}/compare/${encodeURIComponent(s.id)}?days=${encodeURIComponent(document.getElementById('aif-cmp-d').value)}`);
    if (!res.isConnected || _aif.mid !== mid) return;
    go.disabled = false;
    res.innerHTML = '';
    if (!r || r.error) {
        if (r && r.need_signin) { aiAlertSignin(); return; }
        _aixErr(r && r.error);
        return;
    }
    res.innerHTML = aiCompareHtml(r);
}

// --- to colleagues -------------------------------------------------------------------------------

async function aiShareDialog(i) {
    const box = await _aifStart(i, 'ai_act_share', 'send', 'share');
    if (!box) return;
    const d = _aif.d;
    if (!d.channels.length) { _aifEmpty(box, 'ai_share_none'); return; }
    box.innerHTML = `${_aifNote('ai_share_help')}
        <div class="aix-sub">${esc(t('ai_share_channels'))}</div>
        <div class="aix-fp-list">${d.channels.map(c => `<label class="sec-chk aix-fp-row"><input type="checkbox" class="aif-sh" value="${esc(c)}"${d.channels.length === 1 ? ' checked' : ''}> ${channelChip(c)}</label>`).join('')}</div>
        <div class="sec-form aix-form"><div class="sec-wide"><label for="aif-sh-note">${esc(t('ai_share_note'))}</label>
            <textarea id="aif-sh-note" rows="2" maxlength="500" placeholder="${esc(t('ai_share_note_ph'))}"></textarea></div></div>
        <div class="aix-sub">${esc(t('ai_share_preview'))}</div>
        <pre class="aif-sh-pre"><b>${esc(d.title)}</b>\n\n${esc(d.preview)}</pre>
        <p class="text-muted fs-085">${esc(t(d.case_linked ? 'ai_share_case_link' : d.case ? 'ai_share_case_no_url' : 'ai_share_case_none'))}</p>
        <div class="pk-message hidden" id="aix-msg"></div>
        <div class="sec-ai-btns">${_aifClose()}<button class="btn-primary" id="aix-go" data-act="aiShareSend">${icon('send', 16)} ${esc(t('ai_share_send'))}</button></div>`;
}

async function aiShareSend() {
    const channels = [...document.querySelectorAll('.aif-sh:checked')].map(el => el.value);
    const go = document.getElementById('aix-go');
    _aixErr('');
    go.disabled = true;
    const r = await _aifPost(`${API}/ai/messages/${encodeURIComponent(_aif.mid)}/share`,
        {channels, note: document.getElementById('aif-sh-note').value, lang: getLang()});
    go.disabled = false;
    if (!r || r.error) { _aixErr(r && r.error); return; }
    const names = l => l.map(_aifCh).join(', ');
    if (r.failed.length) {
        _aixErr([r.sent.length ? t('ai_share_done').replace('{c}', names(r.sent)) : '',
                 ...r.failed.map(f => `${_aifCh(f.channel)}${t('sec_colon')}${f.error || t('ai_share_failed')}`)].filter(Boolean).join('\n'));
        document.querySelectorAll('.aif-sh').forEach(el => { if (r.sent.includes(el.value)) el.checked = false; });
        return;
    }
    document.getElementById('ai-export-content').innerHTML = `
        <div class="pk-message pk-ok">${icon('check', 16)} ${esc(t('ai_share_done').replace('{c}', names(r.sent)))}</div>
        <div class="sec-ai-btns">${_aifClose('btn_close')}</div>`;
}

// --- handover of a shift -------------------------------------------------------------------------

async function aiHandoverDialog(hours) {
    if (_aif.hid) { _aix.mode = 'handover'; _aixOpen('ai_ho_btn', 'log'); _aifHandoverWait(0); return; }
    _aix.mode = 'handover';
    _aixOpen('ai_ho_btn', 'log');
    const d = await fetchJSON(`${API}/ai/handover?hours=${Number(hours) || 8}`);
    if (_aix.mode !== 'handover') return;
    const box = document.getElementById('ai-export-content');
    if (!d || d.error) { box.innerHTML = `<div class="pk-message pk-err">${esc((d && d.error) || '')}</div><div class="sec-ai-btns">${_aifClose('btn_close')}</div>`; return; }
    _aif.d = d;
    box.innerHTML = `${_aifNote('ai_ho_help')}
        <div class="sec-form aix-form"><div class="sec-wide"><label for="aif-ho-h">${esc(t('ai_ho_period'))}</label><select id="aif-ho-h" data-act-change="aiHandoverDialog">${d.choices.map(h =>
            `<option value="${h}" ${h === d.hours ? 'selected' : ''}>${esc(t('ai_ho_hours').replace('{h}', h))}</option>`).join('')}</select></div></div>
        ${d.conversations.length ? `<div class="aix-fp-list aif-ho-list">${d.conversations.map(c => `<label class="sec-chk aix-fp-row"><input type="checkbox" class="aif-ho" value="${esc(String(c.id))}" checked>
            <span class="aif-ho-title">${esc(c.title || '—')}</span><span class="text-muted fs-08">${esc(formatDT(c.first))} · ${esc(t('ai_ho_questions').replace('{n}', c.questions))}</span>${c.unanswered
                ? `<span class="sec-tag sec-tag-warn">${esc(t('ai_ho_unanswered'))}</span>` : ''}</label>`).join('')}</div>`
            : `<p class="text-muted">${esc(t('ai_ho_none'))}</p>`}
        <div class="pk-message hidden" id="aix-msg"></div>
        <div class="sec-ai-btns">${_aifClose()}${d.conversations.length
            ? `<button class="btn-primary" id="aix-go" data-act="aiHandoverStart">${icon('log', 16)} ${esc(t('ai_ho_write'))}</button>` : ''}</div>`;
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

async function aiHandoverStart() {
    const ids = [...document.querySelectorAll('.aif-ho:checked')].map(el => el.value);
    const go = document.getElementById('aix-go');
    _aixErr('');
    go.disabled = true;
    const r = await _aifPost(`${API}/ai/handover`, {ids, hours: _aif.d.hours, lang: getLang(), llm: _ai.llm || ''});
    if (!r || r.error) { go.disabled = false; _aixErr(r && r.error); return; }
    _aif.hid = r.id;
    _aifHandoverWait(0);
    clearTimeout(_aif.timer);
    _aif.timer = setTimeout(_aifHandoverPoll, 2000);
}

function _aifHandoverWait(sec) {
    document.getElementById('ai-export-content').innerHTML = `
        <p><span class="spinner-text">${esc(t('ai_ho_writing').replace('{s}', sec))}</span></p>
        <p class="text-muted fs-085">${esc(t('ai_ho_background'))}</p>
        <div class="sec-ai-btns">${_aifClose('btn_close')}</div>`;
}

// goes on after the dialog is closed: the finished handover is a conversation in the list
async function _aifHandoverPoll() {
    const d = await fetchJSON(`${API}/ai/handover/${encodeURIComponent(_aif.hid)}`);
    const shown = _aix.mode === 'handover' && document.getElementById('ai-export-modal').style.display !== 'none';
    if (d && !d.error && !d.done) {
        if (shown) _aifHandoverWait(d.seconds);
        _aif.timer = setTimeout(_aifHandoverPoll, 3000);
        return;
    }
    _aif.hid = null;
    if (d && d.conversation_id) {
        aiLoadConvs();
        if (shown) { aiExportClose(); aiOpenConv(d.conversation_id); }
        return;
    }
    if (shown) {
        document.getElementById('ai-export-content').innerHTML = `
            <div class="pk-message pk-err">${esc((d && d.error) || t('ai_ho_failed'))}</div>
            <div class="sec-ai-btns">${_aifClose('btn_close')}</div>`;
    }
}
