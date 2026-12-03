/* jt-glogarch — Security -> Identities (1.39): who is who across this site's log sources.
   The directory is built by the server from the site's own data and pipeline lookups; this page
   shows it, tries a name, and keeps the admin's corrections. */
'use strict';

const _id = {server: '', data: null, poll: null, ov: null};

async function idLoad(server) {
    const el = document.getElementById('sec-identity-panel');
    if (!el) return;
    if (typeof server === 'string') _id.server = server;
    const q = _id.server ? `?server=${encodeURIComponent(_id.server)}` : '';
    const d = await fetchJSON(`${API}/identity${q}`);
    if (!d || d.error) { el.innerHTML = `<div class="card"><span class="pk-err">${esc((d && d.error) || '')}</span></div>`; return; }
    _id.data = d;
    _id.server = d.server;
    _id.ov = JSON.parse(JSON.stringify(d.overrides || {}));
    _idRender();
    clearTimeout(_id.poll);
    if (d.building) _id.poll = setTimeout(() => { if (!document.getElementById('sec-identity-panel').classList.contains('hidden')) idLoad(); }, 4000);
}

function _idRender() {
    const d = _id.data, ov = _id.ov || {};
    const off = new Set(ov.disabled_fields || []);
    const servers = d.servers.length > 1
        ? `<select id="id-server" data-act-change="idServerChange">${d.servers.map(n => `<option value="${esc(n)}" ${n === d.server ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select>`
        : `<strong>${esc(d.server)}</strong>`;
    const status = d.building ? `<span class="spinner-text">${esc(t('id_building'))}</span>`
        : d.built_at ? esc(t('id_built').replace('{t}', formatDT(d.built_at)).replace('{f}', formatNumber(d.fields.length))
            .replace('{l}', formatNumber(d.links.length)).replace('{s}', String(d.seconds ?? '')))
        : esc(t('id_never'));
    const warn = !d.ai_on ? t('id_ai_off') : (!d.expand_on ? t('id_expand_off') : '');
    const fieldRows = d.fields.map(f => `<tr class="${off.has(f.name) ? 'id-off' : ''}">
        <td><label class="sec-chk"><input type="checkbox" class="id-use" value="${esc(f.name)}" ${off.has(f.name) ? '' : 'checked'}> <code>${esc(f.name)}</code></label></td>
        <td>${esc(t('id_role_' + (f.role === 'target' ? 'target' : 'actor')))}</td>
        <td class="text-muted fs-085">${esc(Object.keys(f.inputs || {}).join(', '))}</td>
        <td class="num">${formatNumber(f.count)}</td><td class="num">${formatNumber(f.values)}</td></tr>`).join('');
    const manual = (ov.links || []);
    const linkRows = d.links.filter(l => l.rule !== '(set by hand)').map(l => `<tr>
        <td><code>${esc(l.from)}</code> → <code>${esc(l.to)}</code></td><td>${esc(l.table || '')}</td>
        <td class="text-muted fs-085">${esc(l.rule || '')}</td><td class="num">${formatNumber(l.pairs)}</td><td></td></tr>`).join('')
        + manual.map((l, i) => `<tr><td><code>${esc(l.from)}</code> → <code>${esc(l.to)}</code></td><td>—</td>
        <td class="text-muted fs-085">${esc(t('id_link_manual'))}</td>
        <td class="num">${formatNumber((d.links.find(x => x.from === l.from && x.to === l.to) || {}).pairs || 0)}</td>
        <td><button type="button" class="btn-sm btn-secondary" data-act="idDelLink" data-args="${esc(JSON.stringify([i]))}">${icon('trash', 13)}</button></td></tr>`).join('');
    document.getElementById('sec-identity-panel').innerHTML = `
      <div class="card mb15">
        <div class="id-head"><div><h3 class="id-title">${icon('user', 18)} ${esc(t('id_title'))}</h3>
            <p class="text-muted fs-085">${esc(t('id_help'))}</p></div>
          <div class="id-head-r"><span class="ai-gl-label">${esc(t('al_server'))}</span>${servers}
            <button type="button" class="btn-secondary btn-sm" data-act="idRebuild" ${d.building ? 'disabled' : ''}>${icon('refresh', 14)} ${esc(t('id_rebuild'))}</button></div></div>
        <div class="text-muted fs-085">${status}</div>
        ${warn ? `<div class="override-note">${icon('warning', 15)}<span>${esc(warn)}</span></div>` : ''}
        ${(d.errors || []).length ? `<details class="id-errors"><summary>${esc(t('id_errors').replace('{n}', d.errors.length))}</summary><pre>${esc(d.errors.join('\n'))}</pre></details>` : ''}
      </div>
      <div class="card mb15">
        <h4>${esc(t('id_try'))}</h4>
        <div class="id-try"><input type="text" id="id-term" maxlength="200" placeholder="${esc(t('id_try_ph'))}">
          <button type="button" class="btn-primary btn-sm" data-act="idTry">${icon('search', 14)} ${esc(t('id_try_btn'))}</button></div>
        <div id="id-try-out"></div>
      </div>
      <div class="card mb15">
        <h4>${esc(t('id_people'))}</h4><p class="text-muted fs-085">${esc(t('id_people_help'))}</p>
        ${(d.suggestions || []).length ? `<div class="id-sugs"><div class="fs-085 id-sub">${esc(t('id_sug_title'))}</div>
          ${d.suggestions.map((g, i) => `<div class="id-sug"><span><strong>${esc(g.name)}</strong> ↔ <code>${esc(g.login)}</code>
            <span class="text-muted fs-08">${esc(t('id_sug_count').replace('{n}', formatNumber(g.count)))}</span></span>
            <span class="id-sug-btns"><button type="button" class="btn-sm btn-primary" data-act="idSugAccept" data-args="${esc(JSON.stringify([i]))}">${icon('check', 13)} ${esc(t('id_sug_yes'))}</button>
            <button type="button" class="btn-sm btn-secondary" data-act="idSugReject" data-args="${esc(JSON.stringify([i]))}">${icon('close', 13)} ${esc(t('id_sug_no'))}</button></span></div>`).join('')}</div>` : ''}
        <div class="id-people">${(ov.people || []).map((p, i) => `<div class="id-person"><strong>${esc(p.label)}</strong>
            <span class="id-aliases">${(p.aliases || []).map(a => `<code>${esc(a)}</code>`).join('')}</span>
            <button type="button" class="ai-act" data-act="idDelPerson" data-args="${esc(JSON.stringify([i]))}" title="${esc(t('btn_delete'))}" aria-label="${esc(t('btn_delete'))}">${icon('trash', 13)}</button></div>`).join('')
            || `<div class="text-muted fs-085">${esc(t('id_people_none'))}</div>`}</div>
        <div class="id-add"><input type="text" id="id-p-label" maxlength="200" placeholder="${esc(t('id_p_label_ph'))}">
          <input type="text" id="id-p-aliases" maxlength="2000" placeholder="${esc(t('id_p_aliases_ph'))}">
          <button type="button" class="btn-secondary btn-sm" data-act="idAddPerson">${icon('plus', 14)} ${esc(t('id_p_add'))}</button></div>
        ${(ov.rejected || []).length ? `<details class="id-rej"><summary class="fs-085">${esc(t('id_rejected').replace('{n}', ov.rejected.length))}</summary>
          ${ov.rejected.map((r, i) => `<span class="id-chip"><code>${esc(r[0])}</code> ≠ ${esc(r[1])}<button type="button" class="ai-act" data-act="idDelReject" data-args="${esc(JSON.stringify([i]))}" aria-label="${esc(t('btn_delete'))}">${icon('close', 12)}</button></span>`).join('')}</details>` : ''}
      </div>
      <div class="card mb15">
        <h4>${esc(t('id_fields'))}</h4><p class="text-muted fs-085">${esc(t('id_fields_help'))}</p>
        <div class="table-wrap id-scroll"><table class="sec-table"><thead><tr><th>${esc(t('id_th_field'))}</th><th>${esc(t('id_th_role'))}</th>
          <th>${esc(t('id_th_inputs'))}</th><th class="num">${esc(t('id_th_count'))}</th><th class="num">${esc(t('id_th_values'))}</th></tr></thead>
          <tbody>${fieldRows || `<tr><td colspan="5" class="text-muted">${esc(t('id_none'))}</td></tr>`}</tbody></table></div>
        <div class="id-add"><input type="text" id="id-extra" maxlength="200" placeholder="${esc(t('id_extra_ph'))}">
          <button type="button" class="btn-secondary btn-sm" data-act="idAddField">${icon('plus', 14)} ${esc(t('id_extra_add'))}</button>
          ${(ov.extra_fields || []).map((f, i) => `<span class="id-chip"><code>${esc(f)}</code><button type="button" class="ai-act" data-act="idDelField" data-args="${esc(JSON.stringify([i]))}" aria-label="${esc(t('btn_delete'))}">${icon('close', 12)}</button></span>`).join('')}</div>
      </div>
      <div class="card mb15">
        <h4>${esc(t('id_links'))}</h4><p class="text-muted fs-085">${esc(t('id_links_help'))}</p>
        <div class="table-wrap"><table class="sec-table"><thead><tr><th>${esc(t('id_th_link'))}</th><th>${esc(t('id_th_table'))}</th>
          <th>${esc(t('id_th_rule'))}</th><th class="num">${esc(t('id_th_pairs'))}</th><th></th></tr></thead>
          <tbody>${linkRows || `<tr><td colspan="5" class="text-muted">${esc(t('id_links_none'))}</td></tr>`}</tbody></table></div>
        <div class="id-add"><input type="text" id="id-link-from" maxlength="200" placeholder="${esc(t('id_link_from_ph'))}"> →
          <input type="text" id="id-link-to" maxlength="200" placeholder="${esc(t('id_link_to_ph'))}">
          <button type="button" class="btn-secondary btn-sm" data-act="idAddLink">${icon('plus', 14)} ${esc(t('id_link_add'))}</button></div>
        <div class="sec-save-row id-save"><span id="id-status" class="sec-set-status" role="status" aria-live="polite"></span>
          <button class="btn-primary" data-act="idSave">${icon('check', 16)} ${esc(t('btn_save'))}</button></div>
      </div>`;
    if (typeof initCustomSelects === 'function') initCustomSelects();
}

function idServerChange(sel) { idLoad(sel && sel.value !== undefined ? sel.value : (document.getElementById('id-server') || {}).value); }

async function idRebuild() {
    const r = await fetchJSON(`${API}/identity/rebuild`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({server: _id.server})});
    if (r && r.error) { secMsg(r.error, 'err'); return; }
    idLoad();
}

async function idTry() {
    const term = (document.getElementById('id-term').value || '').trim();
    const out = document.getElementById('id-try-out');
    if (!term) return;
    out.innerHTML = `<span class="spinner-text">${esc(t('loading'))}</span>`;
    const d = await fetchJSON(`${API}/identity/resolve?server=${encodeURIComponent(_id.server)}&term=${encodeURIComponent(term)}`);
    if (!d || d.error) { out.innerHTML = `<span class="pk-err">${esc((d && d.error) || '')}</span>`; return; }
    if (!d.identities.length) { out.innerHTML = `<p class="text-muted">${esc(t('id_try_none'))}</p>`; return; }
    out.innerHTML = `<p class="fs-085">${esc(t('id_try_found').replace('{n}', formatNumber(d.identities.length)))}</p>
      <div class="table-wrap"><table class="sec-table"><thead><tr><th>${esc(t('id_th_field'))}</th><th>${esc(t('id_th_value'))}</th>
        <th>${esc(t('id_th_role'))}</th><th>${esc(t('id_th_via'))}</th><th class="num">${esc(t('id_th_count'))}</th></tr></thead><tbody>
      ${d.identities.map(i => `<tr><td><code>${esc(i.field)}</code></td><td>${esc(i.value)}</td>
        <td>${esc(t('id_role_' + (i.role === 'target' ? 'target' : 'actor')))}</td>
        <td class="fs-085">${esc(i.via === 'name' ? t('id_via_name') : t('id_via_lookup').replace('{t}', i.via.replace(/^lookup\s*/, '')))}</td>
        <td class="num">${formatNumber(i.count)}</td></tr>`).join('')}</tbody></table></div>
      ${d.query ? `<div class="id-query"><div class="text-muted fs-085">${esc(t('id_try_query'))}</div><code>${esc(d.query)}</code></div>` : ''}`;
}

function _idCapture() {
    const ov = _id.ov || {};
    const all = [...document.querySelectorAll('.id-use')];
    const unticked = all.filter(x => !x.checked).map(x => x.value);
    const shown = new Set(all.map(x => x.value));
    ov.disabled_fields = [...new Set([...(ov.disabled_fields || []).filter(f => !shown.has(f)), ...unticked])];
    _id.ov = ov;
}

function idAddField() {
    _idCapture();
    const v = (document.getElementById('id-extra').value || '').trim();
    if (!v) return;
    _id.ov.extra_fields = [...new Set([...(_id.ov.extra_fields || []), v])];
    _idRender();
}

function idDelField(i) { _idCapture(); (_id.ov.extra_fields || []).splice(Number(i), 1); _idRender(); }

function idAddLink() {
    _idCapture();
    const a = (document.getElementById('id-link-from').value || '').trim(), b = (document.getElementById('id-link-to').value || '').trim();
    if (!a || !b || a === b) return;
    _id.ov.links = [...(_id.ov.links || []), {from: a, to: b}];
    _idRender();
}

function idDelLink(i) { _idCapture(); (_id.ov.links || []).splice(Number(i), 1); _idRender(); }

async function idSave() {
    _idCapture();
    const st = document.getElementById('id-status');
    if (st) st.textContent = t('sec_saving');
    const r = await fetchJSON(`${API}/identity/overrides`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({server: _id.server, ...(_id.ov || {})})});
    if (!r || r.error) { if (st) st.innerHTML = `<span class="pk-err">${esc((r && r.error) || '')}</span>`; return; }
    if (st) st.textContent = t('id_saved');
    setTimeout(() => idLoad(), 600);
}

// a suggestion confirmed joins (or starts) the person who has that login; rejected, it is never offered again
function idSugAccept(i) {
    _idCapture();
    const g = (_id.data.suggestions || [])[Number(i)];
    if (!g) return;
    const ov = _id.ov;
    ov.people = ov.people || [];
    const p = ov.people.find(x => (x.aliases || []).some(a => a.toLowerCase() === g.login));
    if (p) { if (!p.aliases.some(a => a.toLowerCase() === g.name.toLowerCase())) p.aliases.push(g.name); }
    else ov.people.push({label: g.name, aliases: [g.login, g.name]});
    idSave();
}

function idSugReject(i) {
    _idCapture();
    const g = (_id.data.suggestions || [])[Number(i)];
    if (!g) return;
    _id.ov.rejected = [...(_id.ov.rejected || []), [g.login, g.name]];
    idSave();
}

function idAddPerson() {
    _idCapture();
    const label = (document.getElementById('id-p-label').value || '').trim();
    const aliases = (document.getElementById('id-p-aliases').value || '').split(/[,;\n]/).map(x => x.trim()).filter(Boolean);
    if (!label || !aliases.length) return;
    _id.ov.people = [...(_id.ov.people || []), {label, aliases}];
    _idRender();
}

function idDelPerson(i) { _idCapture(); (_id.ov.people || []).splice(Number(i), 1); _idRender(); }
function idDelReject(i) { _idCapture(); (_id.ov.rejected || []).splice(Number(i), 1); _idRender(); }
