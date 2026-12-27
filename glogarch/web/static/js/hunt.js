/* jt-glogarch — AI threat hunt (added 1.55): the newest hunt, what it suggests to check, the leads and the
 * searches behind it. Names, titles and reasons come from logs or from the model: always esc(). */

const _hunt = {list: [], id: null, h: null, timer: null, running: false};
const HUNT_LOOKS = ['accounts', 'login_sources', 'failed_accounts', 'spread', 'programs', 'actions', 'signatures'];

async function huntLoad() {
    const el = document.getElementById('hunt-body');
    if (!el) return;
    clearTimeout(_hunt.timer);
    const d = await fetchJSON(`${API}/security/hunts`);
    if (!d || d.error) { el.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}</p>`; return; }
    const ended = _hunt.running && !d.running;
    _hunt.running = !!d.running;
    _hunt.list = d.hunts;
    document.getElementById('hunt-state').textContent = d.enabled
        ? t('hunt_on').replace('{c}', typeof cronHuman === 'function' ? cronHuman(d.cron) || d.cron : d.cron) : t('hunt_off');
    const run = document.getElementById('hunt-run');
    run.classList.toggle('hidden', !!d.running);
    run.disabled = !!d.unavailable;
    document.getElementById('hunt-why').textContent = d.unavailable ? jobNote(d.unavailable) : '';
    document.getElementById('hunt-prog').innerHTML = d.running ? huntProgress(d.running) : '';
    if (d.running) _hunt.timer = setTimeout(() => { if (el.offsetParent) huntLoad(); }, 3000);
    if (!d.hunts.length) { el.innerHTML = d.running ? '' : `<p class="text-muted fs-085">${esc(t('hunt_none_yet'))}</p>`; return; }
    if (ended || !d.hunts.some(h => h.id === _hunt.id)) _hunt.id = d.hunts[0].id;
    // while a hunt runs the page asks every 3 s: an answer being typed must stay
    if (!_hunt.h || _hunt.h.id !== _hunt.id) await huntShow(_hunt.id);
}

function huntProgress(p) {
    const doing = p.phase === 'collecting' ? `${t('inv_a_' + p.action)} ${p.value}` : p.phase === 'verdict' ? t('hunt_p_report') : t('inv_p_' + p.phase);
    const where = p.rounds ? t('inv_p_round').replace('{n}', p.round).replace('{m}', p.rounds).replace('{s}', p.steps) : '';
    const stop = p.phase === 'verdict' ? '' : `<button class="btn-secondary btn-sm" data-act="huntStop" ${p.stopping ? 'disabled' : ''}>${icon('pause', 14)} ${esc(t(p.stopping ? 'inv_stopping' : 'inv_stop'))}</button>`;
    return `<div class="inv-prog"><p class="spinner-text">${esc(doing)}</p><span class="text-muted fs-08">${esc(where)}</span>${stop}</div>`;
}

async function huntShow(id) {
    const el = document.getElementById('hunt-body');
    const h = await fetchJSON(`${API}/security/hunts/${Number(id)}`);
    if (!h || h.error) { el.innerHTML = `<p class="pk-err">${esc(h && h.error || '')}</p>`; return; }
    _hunt.id = h.id;
    _hunt.h = h;
    huntRender();
}

function huntRender() {
    const h = _hunt.h, r = h.result;
    const by = t(h.trigger === 'manual' ? 'hunt_by_person' : 'hunt_by_schedule').replace('{u}', () => h.ran_by || '');
    const meta = [secUtc(h.ran_at), by, h.server, t('sai_secs').replace('{n}', formatNumber(Math.round(h.elapsed_ms / 1000))),
        t('hunt_searches').replace('{n}', formatNumber(r.searches || 0)), h.tokens ? `${h.model} · ${formatNumber(h.tokens)} tokens` : ''].filter(Boolean).join(' · ');
    let head = '';
    if (h.status === 'error') head = `<p class="pk-err">${esc(t('hunt_failed'))} ${esc(jobNote(h.error))}</p>`;
    else if (h.status === 'stopped') head = `<p>${esc(t('hunt_stopped'))}</p>`;
    else if (!r.leads.length) head = `<p>${icon('check', 14)} ${esc(t('hunt_quiet'))}</p>`;
    else if (!r.findings.length) head = `<p>${icon('check', 14)} ${esc(t('hunt_no_findings').replace('{n}', formatNumber(r.leads.length)))}</p>`;
    document.getElementById('hunt-body').innerHTML = `<div class="text-muted fs-08 hunt-meta">${esc(meta)}</div>${head}
        ${r.summary ? `<p class="hunt-sum">${esc(r.summary)}</p>` : ''}
        ${r.findings.map((f, n) => huntFinding(h.id, f, n)).join('')}
        ${huntLeads(r)}${r.steps.length ? huntSteps(r) : ''}${huntHistory()}`;
}

function huntFinding(hid, f, n) {
    const warn = [f.unknown_subject ? t('hunt_w_subject') : '', f.unverified.length ? t('hunt_w_addr').replace('{a}', () => f.unverified.join(', ')) : '',
        f.bad_citations.length ? t('hunt_w_cite').replace('{a}', () => f.bad_citations.join(', ')) : '', f.no_citation ? t('hunt_w_nocite') : ''].filter(Boolean);
    return `<article class="hunt-f"><div class="hunt-f-h"><span class="hunt-lv hunt-lv-${f.level === 'today' ? 'today' : 'later'}">${esc(t(f.level === 'today' ? 'hunt_today' : 'hunt_later'))}</span>
            <strong>${esc(f.title)}</strong>${f.url ? huntLink(f.url) : ''}</div>
        <div class="hunt-f-s"><code>${esc(f.subject)}</code></div>
        <p>${esc(f.why)}</p>
        ${f.next ? `<p class="hunt-next"><span class="text-muted">${esc(t('hunt_next'))}</span> ${esc(f.next)}</p>` : ''}
        ${warn.map(w => `<p class="hunt-warn fs-085">${icon('warning', 14)} ${esc(w)}</p>`).join('')}
        ${huntAnswer(hid, f, n)}</article>`;
}

function huntLink(url) {
    return `<a class="btn-sm btn-secondary inv-open" href="${esc(url)}" target="_blank" rel="noopener">${icon('open_window', 14)} ${esc(t('inv_open'))}</a>`;
}

function huntAnswer(hid, f, n) {
    const btn = (mark, ic, label) => `<button class="btn-sm btn-secondary" data-act="${mark ? 'huntNote' : 'huntSend'}" data-args="${esc(JSON.stringify([hid, n, mark]))}">${icon(ic, 14)} ${esc(t(label))}</button>`;
    if (f.answer) return `<div class="fb-row"><span>${icon(f.answer.mark === 'useful' ? 'eye' : 'check', 14)} ${esc(t('hunt_is_' + f.answer.mark))}</span>
        <span class="text-muted fs-08">${esc(f.answer.by || '')} · ${esc(secUtc(f.answer.at))}${f.answer.note ? ' · ' + esc(f.answer.note) : ''}</span>${btn('', 'refresh', 'fb_undo')}</div>`;
    return `<div class="fb-row" id="hunt-a-${n}"><span>${esc(t('hunt_ask'))}</span>${btn('useful', 'eye', 'hunt_useful')}${btn('harmless', 'check', 'hunt_harmless')}</div>`;
}

function huntNote(hid, n, mark) {
    const row = document.getElementById('hunt-a-' + n);
    if (!row) return;
    row.classList.add('fb-edit');
    row.innerHTML = `<div class="fb-f fb-note"><label>${esc(t(mark === 'useful' ? 'hunt_useful' : 'hunt_harmless'))}${esc(t('sec_colon'))}${esc(t('hunt_note_l'))}</label>
            <input type="text" id="hunt-n-${n}" maxlength="300" placeholder="${esc(t('hunt_note_ph_' + mark))}"></div>
        <button class="btn-primary" data-act="huntSend" data-args="${esc(JSON.stringify([hid, n, mark]))}">${icon('check', 16)} ${esc(t('btn_save'))}</button>`;
    document.getElementById('hunt-n-' + n).focus();
}

async function huntSend(hid, n, mark) {
    const note = document.getElementById('hunt-n-' + n);
    const d = await fetchJSON(`${API}/security/hunts/${hid}/findings/${n}`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mark, note: note ? note.value : ''})});
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    await huntShow(hid);
}

function huntLeads(r) {
    const groups = HUNT_LOOKS.filter(k => r.leads.some(x => x.look === k) || r.errors[k] || r.notes[k]).map(k => {
        const rows = r.leads.filter(x => x.look === k).map(x => `<tr><td class="sec-entity"><code>${esc(x.value)}</code></td>
            <td class="num">${x.accounts ? esc(t('hunt_n_accounts').replace('{n}', formatNumber(x.accounts))) : ''}</td><td class="num">${formatNumber(x.count)}</td>
            <td class="u-nowrap">${x.last_seen ? esc(secUtc(x.last_seen)) : ''}</td><td class="sec-actions">${x.url ? huntLink(x.url) : ''}</td></tr>`).join('');
        const note = r.errors[k] ? `<p class="pk-err fs-085">${esc(jobNote(r.errors[k]))}</p>` : r.notes[k] ? `<p class="text-muted fs-085">${esc(jobNote(r.notes[k]))}</p>` : '';
        return `<h4 class="sai-h4">${esc(t('hunt_l_' + k))}${r.more[k] ? ` <span class="text-muted fs-085">${esc(t('hunt_more').replace('{n}', formatNumber(r.more[k])))}</span>` : ''}</h4>${note}
            ${rows ? `<div class="table-wrap"><table class="sec-table hunt-leads"><thead><tr><th>${esc(t('hunt_th_value'))}</th><th></th><th class="num">${esc(t('inv_k_events'))}</th><th>${esc(t('sec_th_last'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : ''}`;
    }).join('');
    const left = r.left_out ? `<p class="text-muted fs-085">${esc(t('hunt_left_out').replace('{n}', formatNumber(r.left_out)))}</p>` : '';
    if (!groups && !left) return '';
    return `<details class="sec-ai-evidence inv-box"><summary><span class="sec-tag hunt-e1">E1</span> ${esc(t('hunt_leads').replace('{n}', formatNumber(r.leads.length)))}</summary>${left}${groups}</details>`;
}

function huntSteps(r) {
    return invSteps({steps: r.steps, rounds: r.rounds || 0, searches: r.searches || 0, ended: r.ended}).replace('<details class="sec-ai-evidence inv-box" open>', '<details class="sec-ai-evidence inv-box">');
}

function huntHistory() {
    if (_hunt.list.length < 2) return '';
    const rows = _hunt.list.map(h => `<tr class="${h.id === _hunt.id ? 'hunt-cur' : ''}"><td class="u-nowrap">${esc(secUtc(h.ran_at))}</td>
        <td>${esc(h.status === 'ok' ? t('hunt_h_ok').replace('{f}', formatNumber(h.findings)).replace('{l}', formatNumber(h.leads)) : t(h.status === 'error' ? 'hunt_h_error' : 'hunt_h_stopped'))}</td>
        <td class="sec-actions">${h.id === _hunt.id ? esc(t('hunt_shown')) : `<button class="btn-sm btn-secondary" data-act="huntShow" data-args="[${Number(h.id)}]">${icon('eye', 14)} ${esc(t('hunt_show'))}</button>`}</td></tr>`).join('');
    return `<details class="sec-ai-evidence inv-box"><summary>${esc(t('hunt_history').replace('{n}', formatNumber(_hunt.list.length)))}</summary>
        <div class="table-wrap hunt-hist"><table class="sec-table"><thead><tr><th>${esc(t('hunt_th_when'))}</th><th>${esc(t('hunt_th_result'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div></details>`;
}

async function huntRun() {
    const d = await fetchJSON(`${API}/security/hunts`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({lang: getLang()})});
    if (!d || d.error) secMsg(d && d.error, 'err');
    else _hunt.running = true;
    huntLoad();
}

async function huntStop() {
    const d = await fetchJSON(`${API}/security/hunts/stop`, {method: 'POST'});
    if (d && d.error) secMsg(d.error, 'err');
    huntLoad();
}
