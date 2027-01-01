/* jt-glogarch — Investigations (cases) on the Security Incidents page (added 1.24).
 * A case groups incidents, keeps who works on it and a timeline of notes and
 * changes. Titles, notes and incident entities are user- or log-supplied: esc(). */

const _case = {list: [], cur: null, pickFor: null};

function secTab(which) {
    document.querySelectorAll('#sec-tabs .arch-tab').forEach(b => b.classList.toggle('active', b.dataset.arg === which));
    tabIntoView('#sec-tabs');
    ['overview', 'incidents', 'cases', 'risk', 'corr', 'sigma', 'retro', 'identity', 'ai', 'blocks', 'attacks'].forEach(k => { const p = document.getElementById(`sec-${k}-panel`); if (p) p.classList.toggle('hidden', which !== k); });
    if (which === 'identity' && typeof idLoad === 'function') idLoad();
    if (which === 'overview' && typeof ovLoad === 'function') ovLoad();
    if (which === 'corr' && typeof corrLoad === 'function') corrLoad(); else if (typeof btStop === 'function') btStop();
    if (which === 'sigma' && typeof sigmaLoad === 'function') sigmaLoad();
    if (which === 'sigma' && typeof slLoad === 'function') slLoad();
    if (which === 'ai' && typeof saiLoad === 'function') saiLoad();
    if (which === 'blocks') blkLoad();
    if (which === 'attacks') atkrLoad();
    if (which === 'cases') caseLoadList();
    if (which === 'retro') retroLoad();
    if (which === 'risk' && typeof riskInit === 'function') riskInit();
}

function caseStatusChip(st) {
    return `<span class="case-st case-st-${esc(st)}">${esc(t('case_st_' + st))}</span>`;
}

async function caseLoadList() {
    const f = document.getElementById('sec-c-status').value;
    const q = f && f !== 'all' ? `?status=${encodeURIComponent(f)}` : '';
    const d = await fetchJSON(`${API}/security/cases${q}`);
    const tb = document.getElementById('sec-c-tbody');
    if (!d || d.error) { tb.innerHTML = `<tr><td colspan="8">${esc(d && d.error || '')}</td></tr>`; return; }
    let cases = d.cases || [];
    if (!f) cases = cases.filter(c => c.status !== 'closed');
    _case.list = cases;
    document.getElementById('sec-c-total').textContent = t('case_total').replace('{n}', formatNumber(cases.length));
    tb.innerHTML = cases.length ? cases.map(c => `<tr>
        <td class="text-muted">#${esc(String(c.id))}</td>
        <td class="al-title"><button type="button" class="al-name" data-act="caseOpen" data-args="${esc(JSON.stringify([c.id]))}">${esc(c.title)}</button></td>
        <td>${secSevBadge(c.severity)}</td>
        <td>${caseStatusChip(c.status)}</td>
        <td>${esc(c.assignee || '—')}</td>
        <td>${formatNumber(c.incidents)}${c.notes ? ` <span class="text-muted fs-08">· ${esc(t('case_n_notes').replace('{n}', c.notes))}</span>` : ''}</td>
        <td>${esc(secUtc(c.updated_at))}</td>
        <td class="sec-actions"><button class="btn-sm btn-secondary" data-act="caseOpen" data-args="${esc(JSON.stringify([c.id]))}">${icon('eye', 14)} ${esc(t('case_btn_open'))}</button></td>
    </tr>`).join('') : `<tr><td colspan="8" class="text-muted">${esc(t('case_empty'))}</td></tr>`;
}

// ---- pick: add incident(s) to a new or an existing case --------------------------------

async function casePick(incidentId) {
    _case.pickFor = incidentId;
    const i = (_sec.rows || {})[incidentId] || {};
    const d = await fetchJSON(`${API}/security/cases`);
    const open = ((d && d.cases) || []).filter(c => c.status !== 'closed');
    const opts = [`<option value="new">${esc(t('case_pick_new'))}</option>`]
        .concat(open.map(c => `<option value="${esc(String(c.id))}">#${esc(String(c.id))} ${esc(c.title)}</option>`)).join('');
    const sevs = ['high', 'medium', 'low'].map(v => `<option value="${v}" ${v === (i.severity || 'medium') ? 'selected' : ''}>${esc(t('sec_sev_' + v))}</option>`).join('');
    const title = `${secDetTitle(i.detector || '', i.detector_title)} — ${i.entity || ''}`.slice(0, 200);
    document.getElementById('sec-case-pick-content').innerHTML = `
        <div class="sec-ai-inc">${secSevBadge(i.severity || '')} <strong>${esc(secDetTitle(i.detector || '', i.detector_title))}</strong> <code>${esc(i.entity || '')}</code></div>
        <div class="sec-form case-form">
            <div class="sec-wide"><label>${esc(t('case_pick_target'))}</label><select id="case-pick-target" data-act-change="casePickTarget">${opts}</select></div>
            <div class="sec-wide case-new-only"><label>${esc(t('case_th_title'))}</label><input type="text" id="case-pick-name" maxlength="200" value="${esc(title)}"></div>
            <div class="case-new-only"><label>${esc(t('sec_th_severity'))}</label><select id="case-pick-sev">${sevs}</select></div>
        </div>
        <div class="sec-ai-btns"><button class="btn-secondary sec-ai-close" data-act="casePickClose">${icon('close', 16)} ${esc(t('btn_close'))}</button>
            <button class="btn-primary" data-act="casePickSave">${icon('check', 16)} ${esc(t('case_btn_add'))}</button></div>`;
    document.getElementById('sec-case-pick-modal').style.display = 'flex';
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

function casePickTarget(v) {
    document.querySelectorAll('#sec-case-pick-content .case-new-only').forEach(el => el.classList.toggle('hidden', v !== 'new'));
}

function casePickClose() { document.getElementById('sec-case-pick-modal').style.display = 'none'; }

async function casePickSave() {
    const target = document.getElementById('case-pick-target').value;
    const ids = [_case.pickFor];
    let d, cid;
    if (target === 'new') {
        d = await fetchJSON(`${API}/security/cases`, {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({title: document.getElementById('case-pick-name').value,
                                  severity: document.getElementById('case-pick-sev').value, incident_ids: ids})});
        cid = d && d.id;
    } else {
        cid = Number(target);
        d = await fetchJSON(`${API}/security/cases/${cid}/incidents`, {method: 'POST',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify({incident_ids: ids})});
    }
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    casePickClose();
    await secLoad(Math.floor(_sec.offset / _sec.limit));
    caseOpen(cid);
}

// ---- one case -------------------------------------------------------------------------

async function caseNew() {
    const d = await fetchJSON(`${API}/security/cases`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({title: t('case_untitled'), severity: 'medium'})});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    await caseLoadList();
    caseOpen(d.id);
}

async function caseOpen(id) {
    document.getElementById('sec-case-modal').style.display = 'flex';
    document.getElementById('sec-case-content').innerHTML = `<span class="spinner-text">${esc(t('loading'))}</span>`;
    const d = await fetchJSON(`${API}/security/cases/${encodeURIComponent(id)}`);
    if (!d || d.error) { document.getElementById('sec-case-content').innerHTML = `<p class="pk-err">${esc(d && d.error)}</p>`; return; }
    if (!_case.cur || _case.cur.id !== d.id) _case.artOpen = null;
    _case.cur = d;
    caseRender();
}

function caseClose() {
    document.getElementById('sec-case-modal').style.display = 'none';
    clearTimeout(_case.poll);
    _case.cur = null;
    _case.artOpen = null;
    if (!document.getElementById('sec-cases-panel').classList.contains('hidden')) caseLoadList();
    else secLoad(Math.floor(_sec.offset / _sec.limit));
}

function _caseEvent(e) {
    const who = `<strong>${esc(e.username || '—')}</strong>`;
    const when = `<span class="text-muted fs-08">${esc(secUtc(e.created_at))}</span>`;
    if (e.kind === 'note') {
        // a conversation saved before 2026-11-28 left its Markdown in a note: render it (escaped first, https links only)
        const md = /^【(問題|Question|質問)】/.test(e.body || '') && typeof aiMarkdown === 'function';
        return `<div class="case-ev case-note"><div>${who} ${when}</div>${md
            ? `<div class="case-note-body case-md ai-bot">${aiMarkdown(e.body)}</div>`
            : `<div class="case-note-body">${esc(e.body)}</div>`}</div>`;
    }
    if (e.kind === 'evidence_added') {
        let b = {};
        try { b = JSON.parse(e.body || '{}'); } catch (x) { b = {}; }
        return `<div class="case-ev">${when} ${who} ${esc(t('case_ev_evidence_added').replace('{c}', b.conversation || '—').replace('{n}', b.items || 0))}</div>`;
    }
    const k = 'case_ev_' + e.kind;
    const label = t(k) === k ? e.kind : t(k);
    const body = e.body ? ' ' + esc(_caseChange(e)) : '';
    return `<div class="case-ev">${when} ${who} ${esc(label)}${body}</div>`;
}

function caseRender() {
    const c = _case.cur;
    const opt = (v, cur, label) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(label)}</option>`;
    const sts = ['open', 'in_progress', 'closed'].map(v => opt(v, c.status, t('case_st_' + v))).join('');
    const sevs = ['high', 'medium', 'low'].map(v => opt(v, c.severity, t('sec_sev_' + v))).join('');
    const incs = c.incidents.length ? c.incidents.map(i => {
        const link = /^https?:\/\//.test(i.graylog_url || '')
            ? `<a class="btn-sm btn-secondary" href="${esc(i.graylog_url)}" target="_blank" rel="noopener noreferrer">${icon('search', 14)} Graylog</a>` : '';
        return `<tr><td>${secSevBadge(i.severity)}</td>
            <td>${esc(secDetTitle(i.detector, i.detector_title))}${secAttackChips(i.attack)}</td>
            <td class="sec-entity"><code>${esc(i.entity)}</code><div class="text-muted fs-08">#${esc(String(i.id))} · ${esc(t('sec_st_' + i.status))}</div></td>
            <td>${i.ai ? secVerdictChip(i.ai.verdict) : '<span class="text-muted">—</span>'}</td>
            <td>${esc(secUtc(i.last_seen))}</td>
            <td class="sec-actions">${link}<button class="btn-sm btn-secondary" data-act="caseUnlink" data-args="${esc(JSON.stringify([i.id]))}" title="${esc(t('case_btn_unlink'))}">${icon('close', 14)}</button></td></tr>`;
    }).join('') : `<tr><td colspan="6" class="text-muted">${esc(t('case_no_incidents'))}</td></tr>`;
    document.getElementById('sec-case-content').innerHTML = `
        <div class="text-muted fs-08">#${esc(String(c.id))} · ${esc(t('case_created_by').replace('{u}', c.created_by || '—').replace('{t}', secUtc(c.created_at)))}${c.closed_at ? ' · ' + esc(t('case_closed_at').replace('{t}', secUtc(c.closed_at))) : ''}</div>
        <div class="sec-form case-form">
            <div class="sec-wide"><label>${esc(t('case_th_title'))}</label><input type="text" id="case-f-title" maxlength="200" value="${esc(c.title)}"></div>
            <div><label>${esc(t('sec_th_status'))}</label><select id="case-f-status">${sts}</select></div>
            <div><label>${esc(t('sec_th_severity'))}</label><select id="case-f-sev">${sevs}</select></div>
            <div><label>${esc(t('case_th_assignee'))}</label><input type="text" id="case-f-assignee" maxlength="100" value="${esc(c.assignee)}"></div>
            <div class="sec-wide"><label>${esc(t('case_f_description'))}</label><textarea id="case-f-desc" rows="3" maxlength="8000">${esc(c.description)}</textarea></div>
            <div class="sec-wide"><label>${esc(t('case_f_resolution'))}</label><textarea id="case-f-res" rows="2" maxlength="8000" placeholder="${esc(t('case_f_resolution_ph'))}">${esc(c.resolution)}</textarea></div>
        </div>
        <div class="sec-ai-btns case-save-row"><button class="btn-primary" data-act="caseSave">${icon('check', 16)} ${esc(t('btn_save'))}</button></div>
        <h4>${esc(t('case_incidents').replace('{n}', c.incidents.length))}</h4>
        <div class="table-wrap"><table class="sec-table"><thead><tr><th>${esc(t('sec_th_severity'))}</th><th>${esc(t('sec_th_detector'))}</th>
            <th>${esc(t('sec_th_entity'))}</th><th>${esc(t('sec_ai_title'))}</th><th>${esc(t('sec_th_last'))}</th><th></th></tr></thead><tbody>${incs}</tbody></table></div>
        <p class="text-muted fs-08">${esc(t('case_add_hint'))}</p>
        ${caseEvidenceHtml(c)}
        <h4>${esc(t('case_timeline'))}</h4>
        <div class="case-timeline">${c.timeline.map(_caseEvent).join('')}</div>
        <div class="case-add-note"><textarea id="case-note" rows="2" maxlength="8000" placeholder="${esc(t('case_note_ph'))}"></textarea>
            <button class="btn-secondary" data-act="caseAddNote">${icon('plus', 16)} ${esc(t('case_btn_note'))}</button></div>
        <div class="sec-ai-btns"><button class="btn-secondary sec-ai-close" data-act="caseClose">${icon('close', 16)} ${esc(t('btn_close'))}</button>
            <button class="btn-secondary" data-act="caseExport">${icon('download', 16)} ${esc(t('case_btn_export'))}</button></div>`;
    if (typeof initCustomSelects === 'function') initCustomSelects();
    if (_case.artOpen) caseArtOpen(_case.artOpen, true);
    _caseEvidencePoll();
}

// ---- evidence: what a conversation saved to the case produced -------------------------

const CASE_ART_ICON = {conversation: 'chat', html: 'dashboard', mermaid: 'view_grid', svg: 'view_grid', markdown: 'page',
    queries: 'search', summary_pdf: 'report', logs: 'log', manifest: 'lock'};

// a collecting logs item: waiting for its turn, or how far its query has been read
function _caseLiveText(a) {
    const lv = a.live || {};
    if (lv.queued) return t('case_art_queued');
    if (lv.total == null) return t('case_art_collecting');
    return t('case_art_reading').replace('{n}', formatNumber(lv.fetched || 0)).replace('{t}', formatNumber(lv.want || 0));
}

function _caseArtState(a) {
    if (a.state === 'collecting' && (a.meta || {}).full) return `<span class="case-art-st is-busy spinner-text">${esc(t('case_art_n_logs').replace('{n}', formatNumber(a.meta.fetched || 0)).replace('{t}', formatNumber(a.meta.total || 0)))}</span>`;
    if (a.state === 'collecting' && (a.live || {}).queued) return `<span class="case-art-st is-busy">${esc(_caseLiveText(a))}</span>`;
    if (a.state === 'collecting') return `<span class="case-art-st is-busy spinner-text">${esc(_caseLiveText(a))}</span>`;
    if (a.state === 'failed') return `<span class="case-art-st is-bad">${esc(t('case_art_failed'))}</span>`;
    if (a.state === 'skipped') return `<span class="case-art-st is-warn">${esc(t('case_art_skipped'))}</span>`;
    if (a.state === 'cancelled') return `<span class="case-art-st is-warn">${esc(t('case_art_cancelled'))}</span>`;
    const m = a.meta || {};
    if (a.kind === 'logs') return `<span class="case-art-st">${esc(t('case_art_n_logs').replace('{n}', formatNumber(m.fetched || 0)).replace('{t}', formatNumber(m.total || 0)))}</span>`;
    if (a.size_bytes) return `<span class="case-art-st">${esc(formatBytes(a.size_bytes))}</span>`;
    if (a.kind === 'queries') return `<span class="case-art-st">${esc(t('case_art_n_queries').replace('{n}', formatNumber((a.meta || {}).calls || 0)))}</span>`;
    return '';
}

function _caseArtTitle(a) {
    if (a.kind === 'queries') return t('case_art_kind_queries');
    if (a.kind === 'manifest') return t('case_art_kind_manifest');
    return a.title || ('#' + a.id);
}

function caseEvidenceHtml(c) {
    const arts = c.artifacts || [];
    if (!arts.length) return '';
    const rows = arts.map(a => `<button type="button" class="case-art${_case.artOpen === a.id ? ' is-open' : ''}" data-act="caseArtOpen" data-arg="${esc(String(a.id))}" aria-expanded="${_case.artOpen === a.id ? 'true' : 'false'}">
        <span class="case-art-ic">${icon(CASE_ART_ICON[a.kind] || 'page', 16)}</span>
        <span class="case-art-main"><span class="case-art-t">${esc(_caseArtTitle(a))}</span><span class="case-art-k">${(a.meta || {}).full ? esc(t('case_art_full_tag')) + ' · ' : ''}${_caseArtTitle(a) === t('case_art_kind_' + a.kind) ? '' : esc(t('case_art_kind_' + a.kind)) + ' · '}${esc(secUtc(a.created_at))}</span></span>
        ${_caseArtState(a)}</button>`).join('');
    return `<h4>${esc(t('case_evidence').replace('{n}', arts.length))}</h4>
        <p class="text-muted fs-08">${esc(t('case_evidence_hint'))}</p>
        <div class="case-art-list">${rows}</div>
        <div class="case-art-view${_case.artOpen ? '' : ' hidden'}" id="case-art-view"></div>`;
}

function _caseArtUrl(a, what) {
    return `${API}/security/cases/${encodeURIComponent(_case.cur.id)}/artifacts/${encodeURIComponent(a)}${what ? '/' + what : ''}`;
}

async function caseArtOpen(id, keep) {
    id = Number(id);
    if (_case.artOpen === id && !keep) { _case.artOpen = null; caseRender(); return; }
    _case.artOpen = id;
    if (!keep) {
        document.querySelectorAll('.case-art').forEach(b => {
            const on = Number(b.dataset.arg) === id;
            b.classList.toggle('is-open', on); b.setAttribute('aria-expanded', on ? 'true' : 'false');
        });
    }
    const box = document.getElementById('case-art-view');
    if (!box) return;
    box.classList.remove('hidden');
    if (!keep) box.innerHTML = `<span class="spinner-text">${esc(t('loading'))}</span>`;
    const a = await fetchJSON(_caseArtUrl(id));
    if (!a || a.error) { box.innerHTML = `<p class="pk-err">${esc(a && a.error || '')}</p>`; return; }
    box.innerHTML = caseArtBody(a);
    if (a.kind === 'conversation' && typeof aiTimelineDecorate === 'function') box.querySelectorAll('.ai-bot').forEach(el => aiTimelineDecorate(el));
    if (!keep) box.scrollIntoView({block: 'nearest', behavior: 'smooth'});
}

function _caseDl(a, label) {
    return `<a class="btn-sm btn-secondary" href="${esc(_caseArtUrl(a.id, 'download'))}">${icon('download', 14)} ${esc(label || t('case_art_download'))}</a>`;
}

function _caseSha(a) {
    return a.sha256 ? `<div class="case-art-kv"><span>SHA-256</span><code class="case-sha">${esc(a.sha256)}</code></div>` : '';
}

function _caseRange(r) {
    r = r || {};
    return r.from && r.to ? `${esc(formatDT(r.from))} – ${esc(formatDT(r.to))}` : '—';
}

function _caseCallRows(calls) {
    return (calls || []).map((c, i) => {
        const gl = /^https?:\/\//.test(c.graylog_url || '')
            ? `<a class="btn-sm btn-secondary" href="${esc(c.graylog_url)}" target="_blank" rel="noopener noreferrer">${icon('search', 14)} ${esc(t('ai_call_open'))}</a>` : '';
        const res = c.ok ? (c.count != null ? formatNumber(c.count) : (c.rows != null ? t('case_art_rows').replace('{n}', formatNumber(c.rows)) : '')) : `<span class="pk-err">${esc(t('case_art_failed'))}</span>`;
        return `<tr><td class="num">${i + 1}</td><td><code>${esc(c.name || '')}</code></td>
            <td><code class="case-q">${esc(c.query == null ? '' : (c.search_query || c.query || '*'))}</code>${(c.stream_names || []).length ? `<div class="text-muted fs-08">${esc(t('ai_call_streams').replace('{s}', c.stream_names.join(', ')))}</div>` : ''}</td>
            <td class="text-muted fs-08">${_caseRange(c.range)}</td><td class="num">${res}</td><td class="sec-actions">${gl}</td></tr>`;
    }).join('');
}

function caseArtBody(a) {
    const kindLabel = _caseArtTitle(a) === t('case_art_kind_' + a.kind) ? '' : `<span class="case-art-k">${esc(t('case_art_kind_' + a.kind))}</span>`;
    const head = `<div class="case-art-head"><strong>${esc(_caseArtTitle(a))}</strong>${kindLabel}<span class="case-art-acts"></span></div>`;
    const m = a.meta || {};
    if (a.kind === 'conversation') {
        const d = a.data || {};
        const msgs = (d.messages || []).map(x => x.role === 'user'
            ? `<div class="ai-msg ai-msg-user"><div class="ai-bubble ai-user">${esc(x.content || '').replace(/\n/g, '<br>')}</div></div>`
            : `<div class="ai-msg ai-msg-bot"><div class="ai-bubble ai-bot">${aiMarkdown(x.content || '')}</div>${(x.calls || []).length
                ? `<div class="text-muted fs-08 case-conv-calls">${icon('search', 12)} ${esc(t('case_art_n_queries').replace('{n}', x.calls.length))}</div>` : ''}</div>`).join('');
        return head.replace('<span class="case-art-acts"></span>', `<span class="case-art-acts">${_caseDl(a)}</span>`)
            + (m.cut ? `<p class="text-muted fs-08">${esc(t('case_art_cut'))}</p>` : '') + `<div class="case-conv">${msgs}</div>`;
    }
    if (['html', 'mermaid', 'svg', 'markdown'].includes(a.kind)) {
        const theme = typeof getTheme === 'function' ? getTheme() : 'light';
        const src = _caseArtUrl(a.id, 'preview') + '?theme=' + encodeURIComponent(theme) + '&lang=' + encodeURIComponent(typeof getLang === 'function' ? getLang() : 'en');
        return head.replace('<span class="case-art-acts"></span>', `<span class="case-art-acts"><a class="btn-sm btn-secondary" href="${esc(src)}" target="_blank" rel="noopener noreferrer">${icon('open_window', 14)} ${esc(t('case_art_new_tab'))}</a>${_caseDl(a)}</span>`)
            + `<iframe class="case-art-frame${a.kind === 'html' ? ' is-tall' : ''}" sandbox="allow-scripts" referrerpolicy="no-referrer" src="${esc(src)}" title="${esc(_caseArtTitle(a))}"></iframe>`;
    }
    if (a.kind === 'queries') {
        return head + `<div class="table-wrap"><table class="sec-table case-q-table"><thead><tr><th>#</th><th>${esc(t('case_art_th_tool'))}</th>
            <th>${esc(t('case_art_th_query'))}</th><th>${esc(t('case_art_th_range'))}</th><th>${esc(t('case_art_th_result'))}</th><th></th></tr></thead>
            <tbody>${_caseCallRows(a.data)}</tbody></table></div>`;
    }
    const kv = (k, v) => `<div class="case-art-kv"><span>${esc(k)}</span><span>${v}</span></div>`;
    if (a.kind === 'logs') {
        const note = (key, rep) => `<p class="case-art-note">${icon('warning', 14)} ${esc(Object.entries(rep || {}).reduce((x, [k, v]) => x.split('{' + k + '}').join(v), t(key)))}</p>`;
        const err = m.error ? `<p class="pk-err">${esc(jobNote(m.error))}</p>` : '';
        const n = v => formatNumber(v || 0);
        let cap = '';
        if (m.sampled === 'head_tail') {
            cap = note(m.capped_by === 'total' ? 'case_art_head_tail_total' : 'case_art_head_tail',
                {h: n(m.head), l: n(m.tail), t: n(m.total), o: n((m.total || 0) - (m.fetched || 0)),
                 a: m.head_to ? formatDT(String(m.head_to).replace(' ', 'T') + (/[Z+]/.test(String(m.head_to).slice(10)) ? '' : 'Z')) : '—',
                 b: m.tail_from ? formatDT(String(m.tail_from).replace(' ', 'T') + (/[Z+]/.test(String(m.tail_from).slice(10)) ? '' : 'Z')) : '—'});
        } else if (m.truncated && m.full) {
            cap = note('case_art_full_capped_' + (['limit', 'case_size', 'disk'].includes(m.capped_by) ? m.capped_by : 'limit'), {n: n(m.fetched), t: n(m.total)});
        } else if (m.truncated) {
            cap = note(m.capped_by === 'total' ? 'case_art_capped_total' : 'case_art_capped', {n: n(m.fetched), t: n(m.total)});
        } else if (m.full && a.state === 'done') {
            cap = `<p class="case-art-note is-ok">${icon('check', 14)} ${esc(t('case_art_full_done').replace('{n}', n(m.fetched)))}</p>`;
        }
        const skip = a.state === 'skipped' ? note('case_art_skipped_total') : '';
        let busy = '';
        if (a.state === 'collecting' && m.full) {
            busy = `<div class="case-full-run"><progress class="case-full-bar" max="${esc(String(Math.max(1, m.total || 0)))}" value="${esc(String(m.fetched || 0))}"></progress>
                <span class="spinner-text">${esc(t('case_art_full_progress').replace('{n}', n(m.fetched)).replace('{t}', n(m.total)))}</span>
                <button class="btn-sm btn-secondary" data-act="caseFullCancel" data-arg="${esc(String(a.id))}">${icon('close', 14)} ${esc(t('btn_cancel'))}</button></div>`
                + (m.paused ? `<p class="case-art-note is-paused">${icon('pause', 14)} ${esc(t('case_art_full_paused'))} <span class="text-muted fs-08">${esc(jobNote(m.paused))}</span></p>` : '');
        } else if (a.state === 'collecting') {
            busy = `<p class="${(a.live || {}).queued ? 'text-muted' : 'spinner-text'}">${esc(_caseLiveText(a))}</p>`;
        }
        let full = '';
        if (!m.full && a.state !== 'collecting') {
            if (a.full_item) {
                full = `<p class="case-art-note is-ok">${icon('check', 14)} ${esc(t('case_art_full_exists'))} <button class="btn-sm btn-secondary" data-act="caseArtOpen" data-arg="${esc(String(a.full_item))}">${icon('log', 14)} ${esc(t('case_art_full_open'))}</button></p>`;
            } else if (m.truncated || a.state === 'skipped' || (a.state === 'failed' && m.range)) {
                full = `<div class="case-full-offer"><button class="btn-sm btn-primary" data-act="caseFullSave" data-arg="${esc(String(a.id))}">${icon('download', 14)} ${esc(t('case_art_full_btn'))}</button>
                    <span class="text-muted fs-08">${esc(t('case_art_full_hint'))}</span></div><div id="case-full-msg-${esc(String(a.id))}"></div>`;
            }
        }
        const ar = a.archives || {};
        const arch = ar.count ? `<h5 class="case-arch-h">${icon('archive', 14)} ${esc(t('case_art_arch_title'))}</h5>
            <p class="text-muted fs-08">${esc(t(ar.covers ? 'case_art_arch_sum' : 'case_art_arch_part').replace('{c}', n(ar.count)).replace('{n}', n(ar.messages)).replace('{a}', secUtc(ar.from)).replace('{b}', secUtc(ar.to)))}</p>
            <div class="table-wrap"><table class="sec-table"><thead><tr><th>#</th><th>${esc(t('case_art_th_range'))}</th><th>${esc(t('case_art_arch_src'))}</th><th class="num">${esc(t('case_art_arch_msgs'))}</th></tr></thead>
            <tbody>${(ar.items || []).map(x => `<tr><td class="num">${esc(String(x.id))}</td><td class="text-muted fs-08">${esc(secUtc(x.time_from))} – ${esc(secUtc(x.time_to))}</td>
                <td>${esc(x.stream_name || x.stream_id || t('case_art_arch_all'))}</td><td class="num">${n(x.message_count)}</td></tr>`).join('')}</tbody></table></div>
            ${ar.count > (ar.items || []).length ? `<p class="text-muted fs-08">${esc(t('case_art_arch_more').replace('{n}', n(ar.count - (ar.items || []).length)))}</p>` : ''}`
            : (a.archives ? `<p class="text-muted fs-08 case-arch-none">${icon('archive', 14)} ${esc(t('case_art_arch_none'))}</p>` : '');
        return head.replace('<span class="case-art-acts"></span>', `<span class="case-art-acts">${a.state === 'done' ? _caseDl(a, t('case_art_download_logs')) : ''}</span>`)
            + busy + err + cap + skip + full + `<div class="case-art-kvs">${kv(t('case_art_th_query'), `<code class="case-q">${esc(m.query || '*')}</code>`)}
            ${kv(t('case_art_th_range'), _caseRange(m.range))}${kv('Graylog', esc(m.server || '—'))}
            ${a.state === 'done' ? kv(t('case_art_th_result'), esc(t('case_art_n_logs').replace('{n}', n(m.fetched)).replace('{t}', n(m.total)))) : ''}
            ${a.size_bytes ? kv(t('case_art_size'), esc(formatBytes(a.size_bytes))) : ''}${m.fetched_at ? kv(t('case_art_fetched_at'), esc(formatDT(m.fetched_at))) : ''}${_caseSha(a)}</div>` + arch;
    }
    if (a.kind === 'summary_pdf' || a.kind === 'manifest') {
        const err = m.error ? `<p class="pk-err">${esc(jobNote(m.error))}</p>` : '';
        const extra = a.kind === 'manifest' && a.state === 'done'
            ? kv(t('case_art_th_result'), esc(t('case_art_manifest_sum').replace('{f}', formatNumber(m.files || 0)).replace('{n}', formatNumber(m.messages || 0)))) : '';
        const busy = a.state === 'collecting' ? `<p class="spinner-text">${esc(t('case_art_collecting'))}</p>` : '';
        return head.replace('<span class="case-art-acts"></span>', `<span class="case-art-acts">${a.state === 'done' ? _caseDl(a) : ''}</span>`)
            + busy + err + `<div class="case-art-kvs">${extra}${a.size_bytes ? kv(t('case_art_size'), esc(formatBytes(a.size_bytes))) : ''}${m.made_at ? kv(t('case_art_made_at'), esc(secUtc(m.made_at))) : ''}${_caseSha(a)}</div>`;
    }
    return head;
}

// while log messages are being collected the dialog refreshes itself
function _caseEvidencePoll() {
    clearTimeout(_case.poll);
    const c = _case.cur;
    if (!c || !(c.artifacts || []).some(a => a.state === 'collecting')) return;
    _case.poll = setTimeout(async () => {
        if (!_case.cur || _case.cur.id !== c.id || document.getElementById('sec-case-modal').style.display === 'none') return;
        const d = await fetchJSON(`${API}/security/cases/${encodeURIComponent(c.id)}`);
        if (!d || d.error || !_case.cur || _case.cur.id !== c.id) return;
        _case.cur.artifacts = d.artifacts;
        const list = document.querySelector('.case-art-list');
        if (list) {
            const box = document.getElementById('case-art-view');
            const keep = box ? box.innerHTML : '';
            const tmp = document.createElement('div');
            tmp.innerHTML = caseEvidenceHtml(_case.cur);
            list.replaceWith(tmp.querySelector('.case-art-list'));
            if (box) box.innerHTML = keep;
            if (_case.artOpen && (d.artifacts || []).some(a => a.id === _case.artOpen)) caseArtOpen(_case.artOpen, true);
        }
        _caseEvidencePoll();
    }, 3000);
}

// every message of a query whose file holds only part of them, saved in the background
async function caseFullSave(id) {
    const box = document.getElementById('case-full-msg-' + id);
    const btn = document.querySelector(`[data-act="caseFullSave"][data-arg="${CSS.escape(String(id))}"]`);
    if (btn) btn.disabled = true;
    const d = await fetchJSON(_caseArtUrl(id, 'full'), {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'});
    if (!d || d.error) {
        if (btn) btn.disabled = false;
        if (box) box.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}${d && d.need_signin ? ` <a class="btn-sm btn-secondary" href="/ai-chat">${icon('login', 14)} ${esc(t('case_art_full_signin'))}</a>` : ''}</p>`;
        return;
    }
    _case.artOpen = d.id;
    caseOpen(_case.cur.id);
}

async function caseFullCancel(id) {
    const d = await fetchJSON(_caseArtUrl(id, 'cancel'), {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'});
    if (d && !d.error) caseArtOpen(Number(id), true);
}

async function _casePost(path, body) {
    const d = await fetchJSON(`${API}/security/cases/${encodeURIComponent(_case.cur.id)}${path}`, {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    if (!d || d.error) {
        document.getElementById('sec-case-content').insertAdjacentHTML('afterbegin', `<p class="pk-err">${esc(d && d.error)}</p>`);
        return null;
    }
    return d;
}

async function caseSave() {
    const v = id => document.getElementById(id).value;
    const d = await _casePost('', {title: v('case-f-title'), status: v('case-f-status'), severity: v('case-f-sev'),
        assignee: v('case-f-assignee'), description: v('case-f-desc'), resolution: v('case-f-res')});
    if (d) caseOpen(_case.cur.id);
}

async function caseAddNote() {
    const body = document.getElementById('case-note').value.trim();
    if (!body) return;
    if (await _casePost('/notes', {body})) caseOpen(_case.cur.id);
}

function caseUnlink(incidentId) {
    showConfirm(t('case_btn_unlink'), t('case_unlink_confirm').replace('{n}', incidentId), async () => {
        if (await _casePost('/incidents', {incident_ids: [incidentId], remove: true})) caseOpen(_case.cur.id);
    });
}

/* A Markdown handoff report, built in the browser from what the page shows.
 * Free text gets `<` / `>` escaped (a Markdown viewer would render HTML in it);
 * log-derived values go in code spans. */
function _md(v) { return String(v == null ? '' : v).replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/([\[\]()!`*_\\])/g, '\\$1'); }
function _mdCode(v) { return '`' + String(v == null ? '' : v).replace(/`/g, "'").replace(/\n/g, ' ') + '`'; }

function _caseChange(e) {
    const pre = {status_changed: 'case_st_', severity_changed: 'sec_sev_'}[e.kind];
    if (pre) return e.body.split(' -> ').map(v => t(pre + v)).join(' → ');
    if (e.kind === 'incident_added' || e.kind === 'incident_removed') return '#' + e.body;
    if (e.body.includes(' -> ')) return e.body.split(' -> ').map(v => v || '—').join(' → ');
    return e.body;
}

function caseMarkdown(c) {
    const C = t('sec_colon');
    const lines = [`# ${t('case_title')} #${c.id}${C}${_md(c.title)}`, '',
        `- ${t('sec_th_status')}${C}${t('case_st_' + c.status)}`,
        `- ${t('sec_th_severity')}${C}${t('sec_sev_' + c.severity)}`,
        `- ${t('case_th_assignee')}${C}${_md(c.assignee || '—')}`,
        `- ${t('case_created_by').replace('{u}', _md(c.created_by || '—')).replace('{t}', secUtc(c.created_at))}`];
    if (c.closed_at) lines.push(`- ${t('case_closed_at').replace('{t}', secUtc(c.closed_at))}`);
    if (c.description) lines.push('', `## ${t('case_f_description')}`, '', _md(c.description));
    if (c.resolution) lines.push('', `## ${t('case_f_resolution')}`, '', _md(c.resolution));
    lines.push('', `## ${t('case_incidents').replace('{n}', c.incidents.length)}`, '');
    c.incidents.forEach(i => {
        const tech = (i.attack || []).map(x => x.id).join(', ');
        lines.push(`- #${i.id} [${t('sec_sev_' + i.severity)}] ${_md(secDetTitle(i.detector, i.detector_title))}${C}${_mdCode(i.entity)}`
            + `${tech ? ` (ATT&CK ${tech})` : ''}${i.ai ? ` — AI: ${t('sec_ai_v_' + i.ai.verdict)}` : ''}`
            + ` — ${secUtc(i.first_seen)} → ${secUtc(i.last_seen)}`);
        if (i.query) lines.push(`  - ${_mdCode(i.query)}`);
    });
    const arts = c.artifacts || [];
    if (arts.length) {
        lines.push('', `## ${t('case_evidence').replace('{n}', arts.length)}`, '');
        arts.forEach(x => {
            const m = x.meta || {};
            const bits = [t('case_art_kind_' + x.kind)];
            if (x.kind === 'logs') {
                bits.push(_mdCode(m.query || '*'));
                if (m.range && m.range.from) bits.push(`${formatDT(m.range.from)} – ${formatDT(m.range.to)}`);
                if (x.state === 'done') bits.push(t('case_art_n_logs').replace('{n}', formatNumber(m.fetched || 0)).replace('{t}', formatNumber(m.total || 0)));
            }
            if (x.state !== 'done') bits.push(t('case_art_' + (x.state === 'collecting' ? 'collecting' : x.state === 'skipped' ? 'skipped' : 'failed')));
            if (x.sha256) bits.push('SHA-256 ' + _mdCode(x.sha256));
            lines.push(`- #${x.id} ${_md(_caseArtTitle(x))} — ${bits.join(' · ')}`);
        });
    }
    lines.push('', `## ${t('case_timeline')}`, '');
    c.timeline.forEach(e => {
        const k = 'case_ev_' + e.kind;
        if (e.kind === 'evidence_added') {
            let b = {};
            try { b = JSON.parse(e.body || '{}'); } catch (x) { b = {}; }
            lines.push(`- ${secUtc(e.created_at)} ${_md(e.username)}${C}${t('case_ev_evidence_added').replace('{c}', b.conversation || '—').replace('{n}', b.items || 0)}`);
            return;
        }
        lines.push(e.kind === 'note' ? `- ${secUtc(e.created_at)} ${_md(e.username)}${C}${_md(e.body).replace(/\n/g, ' ')}`
            : `- ${secUtc(e.created_at)} ${_md(e.username)}${C}${t(k) === k ? e.kind : t(k)} ${_md(_caseChange(e))}`);
    });
    return lines.join('\n') + '\n';
}

function caseExport() {
    const c = _case.cur;
    const blob = new Blob([caseMarkdown(c)], {type: 'text/markdown;charset=utf-8'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `jt-glogarch-case-${c.id}.md`;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
