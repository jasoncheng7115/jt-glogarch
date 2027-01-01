/* jt-glogarch — Security incidents page (added 1.20).
 * The server counts security events in Graylog on a schedule and keeps them as
 * incidents (glogarch/security/). Everything shown here that came from logs (an
 * account name, an IDS signature) is attacker-influenced: always esc(). */

const _sec = {data: null, offset: 0, limit: 100, total: 0, running: false, rows: {}, aiId: null, aiTimer: null};

function secMsg(text, level) {
    const el = document.getElementById('sec-message');
    if (!el) return;
    el.className = 'pk-message ' + (level === 'err' ? 'pk-err' : 'pk-ok');
    el.textContent = text || '';
    el.classList.toggle('hidden', !text);
}

function secDetTitle(id, title) {
    if (title) return title;            // a Sigma rule's own title (detector_title from the API)
    const k = 'sec_det_' + id;
    const s = t(k);
    return s === k ? id : s;
}

// how long a query took: 340 ms, 2.4 s
function secMs(ms) {
    if (ms === null || ms === undefined) return '—';
    return ms < 1000 ? `${formatNumber(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

// under a rule's last result: what its queries cost
function secTook(ms, n) {
    if (ms === null || ms === undefined) return '';
    return `<div class="text-muted fs-08">${esc(n > 1 ? t('sec_took_n').replace('{n}', formatNumber(n)).replace('{t}', secMs(ms)) : t('sec_took').replace('{t}', secMs(ms)))}</div>`;
}

function secSevBadge(sev) {
    return `<span class="sec-sev sec-sev-${esc(sev)}">${esc(t('sec_sev_' + sev))}</span>`;
}

// detections whose count is failed logins
const SEC_LOGIN_FAILS = ['auth_bruteforce', 'auth_spray', 'auth_multi_host', 'auth_success_after_fail', 'account_multi_host'];

// kinds of decoy (security/decoys.py)
const SEC_DECOYS = ['account', 'address', 'path', 'file', 'text'];

function secStats(m, withContext = true, det = '') {
    const order = ['count', 'success', 'card:user_name', 'card:source', 'card:source_ip',
        'card:uri', 'card:vhost', 'card:rule_id', 'min:alert_severity', 'baseline', 'new_sources', 'usual_networks', 'rate', 'usual',
        // behaviour baselines (1.52)
        'off_hours', 'usual_hours', 'active_days', 'weekend_logins', 'idle_days', 'last_login', 'new_hosts', 'known_hosts',
        'places', 'distance_km', 'speed_kmh', 'new_destinations', 'known_destinations',
        // 1.58
        'login_hosts', 'admin_hosts', 'last_admin', 'files_now', 'files_usual', 'dns_now', 'dns_usual', 'dns_names',
        'out_now', 'out_usual', 'ratio', 'every_s', 'regular_pct', 'destinations',
        'allowed_contacts', 'listed_total', 'listed', 'last_contact'];
    const parts = [];
    for (const k of order) {
        if (m == null || m[k] == null || (k === 'count' && ['rate', 'files_now', 'dns_now', 'out_now'].some(x => m[x] != null))) continue;   // an amount per hour says it
        const label = t(k === 'count' && SEC_LOGIN_FAILS.includes(det) ? 'sec_m_fail' : 'sec_m_' + k.replace(':', '_'));
        if (Array.isArray(m[k])) { parts.push(`${esc(label)} ${esc(m[k].slice(0, 5).map(String).join(', '))}`); continue; }
        parts.push(k === 'min:alert_severity' || typeof m[k] === 'string' ? `${label} ${esc(m[k])}` : `${formatNumber(m[k])} ${label}`);
    }
    if (m && SEC_DECOYS.includes(m.decoy)) parts.unshift(esc(t('sec_dk_' + m.decoy)));
    const waf = secWaf(m);
    if (waf && !withContext) parts.push(esc(waf));
    return parts.join(' · ') + (withContext ? secContext(m, waf) : '');
}

// what the WAF did with a scan (metrics.blocked / passed, 1.35)
function secWaf(m) {
    if (!m || m.blocked == null) return '';
    const b = formatNumber(m.blocked), p = formatNumber(m.passed || 0);
    const s = !m.passed ? t('sec_waf_all').replace('{b}', b)
        : !m.blocked ? t('sec_waf_none').replace('{p}', p)
        : t('sec_waf_some').replace('{b}', b).replace('{p}', p);
    return m.ordinary ? `${s} · ${t('sec_waf_ordinary').replace('{n}', formatNumber(m.ordinary))}` : s;
}

// `DOMAIN\\Alice`, `alice@example.com` and `alice` are one account (logins.account_key)
function secAccKey(s) { return String(s).trim().split('\\').pop().split('@')[0].toLowerCase(); }

// what a "failed, then succeeded" incident means and what to check (metrics.login_kind, security/logins.py)
function secLoginNote(m, external) {
    if (!m || typeof m.login_kind !== 'string') return '';
    const v = {a: String(m.login_account || ''), n: formatNumber(m.login_run || 0), t: m.login_ok_at ? secUtc(m.login_ok_at) : ''};
    const s = t('sec_n_' + (m.login_kind || 'unknown')).replace(/\{([ant])\}/g, (_, k) => v[k]);
    return external === 1 ? s + t('sec_n_ext') : s;
}

// who reported it, where, which paths (metrics.context, 1.35)
function secContext(m, waf) {
    const c = (m && m.context && typeof m.context === 'object') ? m.context : {};
    // a correlation finding: which steps happened, and when (metrics.corr_steps, 1.49)
    const steps = m && Array.isArray(m.corr_steps) && typeof corrChain === 'function' ? m.corr_steps : [];
    const keys = ['rule_description', 'rule_mitre_id', 'data_srcip', 'source', 'vhost', 'user_name', 'source_ip', 'destination_ip', 'outside_name', 'inside_host', 'inside_program', 'inside_host_other', 'inside_program_other', 'event_category', 'uri', 'http_response_code'];
    const row = (label, list) => {
        const vals = list.map(([v, n]) => `<span class="sec-ctx-v"><code>${esc(String(v))}</code>${list.length > 1 ? ` ×${esc(formatNumber(n))}` : ''}</span>`).join('<span class="sep">·</span>');
        return `<div class="sec-ctx"><span class="text-muted">${esc(t(label))}${esc(t('sec_colon'))}</span>${vals}</div>`;
    };
    const who = m && Array.isArray(m.login_failed) && m.login_failed.length;    // names the accounts itself
    const rows = keys.filter(k => Array.isArray(c[k]) && c[k].length && !(who && k === 'user_name')).map(k => row('sec_c_' + k, c[k]));
    if (who) {
        const ok = m.login_ok || [], one = m.login_failed.length === 1 && ok.length === 1;
        if (one && secAccKey(ok[0][0]) === secAccKey(m.login_failed[0][0])) rows.push(row('sec_l_both', [ok[0]]));
        else rows.push(row('sec_l_failed', m.login_failed), row('sec_l_ok', ok));
    }
    if (steps.length) rows.unshift(`<div class="corr-chain">${corrChain(steps, 'sequence', true)}</div><div class="sec-ctx text-muted">${esc(secUtc(m.corr_from))} → ${esc(secUtc(m.corr_to))}</div>`);
    if (waf) rows.unshift(`<div class="sec-ctx sec-ctx-waf">${esc(waf)}</div>`);
    if (m && Array.isArray(m.kinds)) rows.unshift(`<div class="sec-ctx"><span class="text-muted">${esc(t('sec_l_kinds'))}${esc(t('sec_colon'))}</span>${outKinds(m.kinds)}</div>`);
    const out = outLine(m);
    if (out) rows.unshift(out);
    return rows.length ? `<div class="sec-ctx-box fs-08">${rows.join('')}</div>` : '';
}

function secUtc(s) { return s ? formatDT(s.endsWith('Z') ? s : s + 'Z') : '—'; }

// date over time in a table cell; the time zone (the same for every row) only in the tooltip
function secDT(s) {
    if (!s) return '—';
    const full = secUtc(s);
    const [d, tm] = full.split(' ');
    return `<span class="sec-dt" title="${esc(full)}"><span>${esc(d)}</span><span>${esc(tm || '')}</span></span>`;
}

async function secInit() {
    if (!document.getElementById('sec-status-card')) return;
    if (typeof sigmaSubTabInit === 'function') sigmaSubTabInit();
    await secLoadOverview();
    await secLoad();
    await secOpenFromLink();
}

// /security?incident=<id> (the link in a notification): open that incident
async function secOpenFromLink() {
    // /security?case=<id> (a case saved from the AI chat, 1.37): the cases tab with that case open
    const cs = new URLSearchParams(window.location.search).get("case");
    if (cs && /^\d+$/.test(cs) && typeof secTab === 'function' && typeof caseOpen === 'function') {
        secTab('cases');
        caseOpen(Number(cs));
        return;
    }
    // /security?entity=<source or subject> (1.50)
    const ent = new URLSearchParams(window.location.search).get('entity');
    if (ent && typeof entOpen === 'function') { secTab('risk'); entOpen(ent); return; }
    const id = new URLSearchParams(window.location.search).get('incident');
    if (!id || !/^\d+$/.test(id)) return;
    const d = await fetchJSON(`${API}/security/incidents/${encodeURIComponent(id)}`);
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    _sec.rows[d.id] = d;
    if (typeof secTab === 'function') secTab('incidents');
    secOpenAi(d.id);
}

// the status strip: one labelled item each, no separators to dangle
function secStatTime(s) {
    const full = s ? formatDT(s) : '';
    const m = full.match(/^(.*\S)\s+([+-]\d\d:\d\d|UTC|Z)$/);
    return m ? `${esc(m[1])}<span class="sec-tz">${esc(m[2])}</span>` : esc(full || '—');
}

// the header line: is analysis on, and against which Graylog
function secStatusHead(d) {
    return `<span class="sec-pill ${d.enabled ? 'is-on' : 'is-off'}"><span class="sec-pill-dot" aria-hidden="true"></span>${esc(t(d.enabled ? 'sec_on' : 'sec_off'))}</span>`
        + `<span class="sec-sc-srv"><span class="sec-stat-l">${esc(t('al_server'))}</span><strong>${esc(d.server || '—')}</strong></span>`;
}

// three equal tiles under it: last run, next run, open high incidents
// "Quick check every 5 minutes", and how the newest one went (added 1.67)
function secFastLine(f) {
    const bad = f.last && ['error', 'partial'].includes(f.last.status), by = f.by_status || {};
    const tip = [t('sec_fast_tip').replace('{n}', formatNumber(Object.values(by).reduce((a, b) => a + b, 0))).replace('{o}', formatNumber(f.opened || 0))];
    if (f.last) tip.push(`${t('sec_last_run')} ${secUtc(f.last.started_at)}`);
    if (f.last && f.last.note) tip.push(jobNote(f.last.note));
    return `<span id="sec-fast" title="${esc(tip.join('\n'))}" class="${bad ? 'blk-warn' : ''}">${bad ? icon('warning', 12) + ' ' : ''}${esc(t(bad ? 'sec_fast_bad' : 'sec_fast_every').replace('{n}', formatNumber(f.minutes)))}</span>`;
}

function secStatusStrip(d, last) {
    const tile = (label, val, sub) => `<div class="sec-tile"><span class="sec-stat-l">${esc(label)}</span>`
        + `<span class="sec-tile-v">${val}</span>${sub ? `<span class="sec-tile-sub">${sub}</span>` : ''}</div>`;
    const out = [];
    if (last) {
        const st = last.status || '';
        const note = last.note ? `<span class="sec-stat-note" title="${esc(jobNote(last.note))}">${esc(jobNote(last.note))}</span>` : '';
        out.push(tile(t('sec_last_run'), secStatTime(last.started_at ? (last.started_at.endsWith('Z') ? last.started_at : last.started_at + 'Z') : ''),
            `<span class="sec-run-badge sec-run-${esc(st)}">${esc(t('sec_run_' + st))}</span>${note}`));
    } else {
        out.push(tile(t('sec_last_run'), `<span class="text-muted">${esc(t('sec_never_run'))}</span>`));
    }
    out.push(tile(t('sec_next_run'), d.next_run ? secStatTime(d.next_run) : `<span class="text-muted">—</span>`, d.fast ? secFastLine(d.fast) : ''));
    const c = d.counts_24h || {};
    const n = (c['high:open'] || 0);
    out.push(`<button type="button" class="sec-tile sec-stat-btn${n > 0 ? ' is-alert' : ''}" data-act="secShowOpenHigh"
        title="${esc(t('sec_open_high_24h').replace('{n}', formatNumber(n)))}"><span class="sec-stat-l">${esc(t('sec_stat_open_high'))}</span>`
        + `<span class="sec-tile-v"><span class="sec-stat-big">${esc(formatNumber(n))}</span>`
        + `<span class="sec-tile-go">${icon('arrow_right', 14)}</span></span></button>`);
    return out.join('');
}

// the number in the strip opens the incident list filtered the same way
function secShowOpenHigh() {
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.value = v; };
    set('sec-f-status', 'open'); set('sec-f-severity', 'high'); set('sec-f-days', '1');
    if (typeof secTab === 'function') secTab('incidents');
    secLoad();
    const tabs = document.getElementById('sec-tabs');
    if (tabs) tabs.scrollIntoView({block: 'start', behavior: 'smooth'});
}

async function secLoadOverview() {
    const d = await fetchJSON(`${API}/security/overview`);
    if (!d || d.error) { secMsg(d && d.error, 'err'); stopWaiting(['sec-status'], unreadText(d)); return; }
    _sec.data = d;
    _sec.running = !!d.running;
    const last = (d.runs || [])[0];
    document.getElementById('sec-status').innerHTML = secStatusStrip(d, last);
    const head = document.getElementById('sec-status-id');
    if (head) head.innerHTML = secStatusHead(d);
    const btn = document.getElementById('sec-run-btn');
    if (btn) btn.disabled = _sec.running;
    const lastErr = last && last.errors && last.errors.length ? last.errors[0] : '';
    if (last && last.status === 'error' && lastErr) secMsg(t('sec_last_error') + jobNote(lastErr), 'err');
    blkBadge(d.blocks_waiting);
    secRenderCoverage();
    if (!document.getElementById('sec-settings').classList.contains('hidden')) secRenderSettings();
}

// the whole list is sorted on the server, then paged (sorting the rows on screen sorted one page)
function secSortBy(key, dir) { _sec.sort = {key, dir}; secLoad(0); }

async function secLoad(page) {
    if (typeof page === 'number') _sec.offset = Math.max(0, page) * _sec.limit;
    else _sec.offset = 0;
    const sort = _sec.sort || {key: 'last_seen', dir: 'desc'};
    const q = new URLSearchParams({..._secFilters(), limit: _sec.limit, offset: _sec.offset, sort: sort.key, order: sort.dir});
    syncSortHeader(document.querySelector('.sec-inc-table'), sort.key, sort.dir);
    secLoadDetectors();
    const d = await fetchJSON(`${API}/security/incidents?${q}`);
    const tb = document.getElementById('sec-tbody');
    if (!d || d.error) { tb.innerHTML = `<tr><td colspan="8">${esc(d && d.error || '')}</td></tr>`; return; }
    _sec.total = d.total || 0;
    document.getElementById('sec-total').textContent = t('sec_total').replace('{n}', formatNumber(_sec.total));
    if (!d.incidents.length) {
        tb.innerHTML = `<tr><td colspan="8" class="text-muted">${esc(t(_sec.data && _sec.data.enabled ? 'sec_empty' : 'sec_empty_off'))}</td></tr>`;
    } else {
        _sec.rows = {};
        d.incidents.forEach(i => { _sec.rows[i.id] = i; });
        tb.innerHTML = d.incidents.map(secRow).join('');
    }
    secRenderPager();
}

// Graylog no longer holds this incident's events (its retention deleted them): the link finds nothing.
// Says so, and where the archive has that time.
function secGone(i) {
    const g = i.graylog_gone;
    if (!g) return '';
    const tip = t('sec_gone_tip').replace('{t}', secUtc(g.oldest));
    const arch = g.covers ? t('sec_gone_archived') : (g.archived ? t('sec_gone_archived_part') : t('sec_gone_not_archived'));
    return `<div class="sec-gone fs-08" title="${esc(tip)}"><span class="sec-tag sec-tag-warn">${esc(t('sec_gone'))}</span>
        ${g.archived ? `<a href="/archives">${esc(arch)}</a>` : `<span class="text-muted">${esc(arch)}</span>`}</div>`;
}

// a row of its own under the incident: in the narrow count column it ran over seven lines
function secNoteRow(i) {
    const note = secLoginNote(i.metrics, i.external);
    return note ? `<tr class="sec-note-row sec-row-${esc(i.severity)}"><td></td><td colspan="7"><div class="sec-login-note">${icon('info', 15)}<span>${esc(note)}</span></div></td></tr>` : '';
}

function secRow(i) {
    const ext = i.external === 1 ? ` <span class="sec-tag">${esc(t('sec_external'))}</span>`
        : (i.external === 0 ? ` <span class="sec-tag sec-tag-int">${esc(t('sec_internal'))}</span>` : '');
    const isNew = i.is_new ? ` <span class="sec-tag sec-tag-new">${esc(t('sec_new'))}</span>` : '';
    // icon buttons are all one size; only acknowledge / close carry words
    // (buttons of different widths left every row ragged)
    const ib = (act, args, ic, tip, extra = '') =>
        `<button type="button" class="btn-sm btn-secondary sec-ic" data-act="${act}" data-args="${esc(JSON.stringify(args))}" title="${esc(tip)}" aria-label="${esc(tip)}">${icon(ic, 15)}${extra}</button>`;
    const acts = [];
    if (/^https?:\/\//.test(i.graylog_url || '')) {
        const gtip = i.graylog_gone ? `${t('sec_open_graylog')} — ${t('sec_gone_tip').replace('{t}', secUtc(i.graylog_gone.oldest))}` : t('sec_open_graylog');
        acts.push(`<a class="btn-sm btn-secondary sec-ic${i.graylog_gone ? ' sec-ic-gone' : ''}" href="${esc(i.graylog_url)}" target="_blank" rel="noopener noreferrer" title="${esc(gtip)}" aria-label="${esc(gtip)}">${icon('search', 15)}</a>`);
    } else acts.push('<span class="sec-ic-gap"></span>');
    const ai = _sec.data && _sec.data.ai;
    if (ai && ai.analysis_enabled) {
        // the verdict is a dot on the AI button (its word is in the tooltip), so the button keeps its width
        const v = i.ai && i.ai.verdict;
        const tip = t('sec_ai_title') + (i.ai_running ? ` · ${t('sec_ai_running_short')}` : v ? ` · ${t('sec_ai_v_' + v)}` : '');
        const dot = i.ai_running ? '<span class="sec-ic-dot sec-ic-run"></span>' : v ? `<span class="sec-ic-dot sec-verdict-${esc(v)}"></span>` : '';
        acts.push(ib('secOpenAi', [i.id], 'chat', tip, dot));
    }
    acts.push(ib('secSuppress', [i.id], 'eye_closed', t('sup_btn_title')));
    acts.push(ib('casePick', [i.id], 'log', t('case_pick_title')));
    acts.push(ib('entOpen', [i.entity], 'report', t('ent_open')));
    const tb = (args, ic, key) => `<button type="button" class="btn-sm btn-secondary sec-tb" data-act="secSetStatus" data-args="${esc(JSON.stringify(args))}">${icon(ic, 14)} ${esc(t(key))}</button>`;
    const words = [];
    if (i.status === 'open') words.push(tb([i.id, 'acknowledged'], 'check', 'sec_btn_ack'));
    if (i.status !== 'closed') words.push(tb([i.id, 'closed'], 'close', 'sec_btn_close'));
    else words.push(tb([i.id, 'open'], 'refresh', 'sec_btn_reopen'));
    const by = (i.status_by ? `<div class="text-muted fs-08">${esc(stlBy(i.status_by))}</div>` : '')
        + (i.close_reason ? `<div class="text-muted fs-08">${esc(t('stl_r_' + i.close_reason))}</div>` : '');
    const note = secNoteRow(i);
    return `<tr class="sec-row sec-row-${esc(i.severity)}${note ? ' sec-has-note' : ''}">
        <td class="sec-sev-cell">${secSevBadge(i.severity)}</td>
        <td class="sec-det"><button type="button" class="sec-det-name sec-filter-link" data-act="secFilterBy" data-args="${esc(JSON.stringify(['detector', i.detector]))}" title="${esc(t('sec_filter_det'))}">${esc(secDetTitle(i.detector, i.detector_title))}</button>${secAttackChips(i.attack)}</td>
        <td class="sec-entity"><button type="button" class="sec-filter-link" data-act="secFilterBy" data-args="${esc(JSON.stringify(['q', i.entity]))}" title="${esc(t('sec_filter_ent'))}"><code>${esc(i.entity)}</code></button>${ext}${isNew}${assetTag(i.asset)}${typeof ipamTag === 'function' ? ipamTag((i.metrics || {}).ipam) : ''}${typeof personTag === 'function' ? personTag((i.metrics || {}).person) : ''}${tiTags(i.threat_intel)}<div class="text-muted fs-08">${esc(i.entity_field)}</div>${(i.cases || []).map(c => `<button type="button" class="case-badge" data-act="caseOpen" data-args="${esc(JSON.stringify([c.id]))}" title="${esc(c.title)}">${icon('log', 12)} #${esc(String(c.id))} ${esc(t('case_st_' + c.status))}</button>`).join('')}</td>
        <td>${secStats(i.metrics, true, i.detector)}<div class="text-muted fs-08">${esc(t('sec_peak').replace('{n}', formatNumber(i.peak_count)))} · ${esc(t('sec_runs').replace('{n}', formatNumber(i.runs)))}</div></td>
        <td>${secDT(i.first_seen)}</td>
        <td>${secDT(i.last_seen)}${secGone(i)}</td>
        <td class="sec-status"><span class="sec-st sec-st-${esc(i.status)}">${esc(t('sec_st_' + i.status))}</span>${by}</td>
        <td class="sec-actions"><div class="sec-acts"><span class="sec-ics">${acts.join('')}</span><span class="sec-tbs sec-tbs-${words.length}">${words.join('')}</span></div></td>
    </tr>${note}`;
}

function secRenderPager() {
    const el = document.getElementById('sec-pager');
    const pages = Math.ceil(_sec.total / _sec.limit);
    if (pages <= 1) { el.innerHTML = ''; return; }
    const cur = Math.floor(_sec.offset / _sec.limit);
    el.innerHTML = `<button ${cur === 0 ? 'disabled' : ''} data-act="secLoad" data-args="[${cur - 1}]">&laquo;</button>`
        + `<span class="u028">${cur + 1} / ${pages}</span>`
        + `<button ${cur >= pages - 1 ? 'disabled' : ''} data-act="secLoad" data-args="[${cur + 1}]">&raquo;</button>`;
}

// the list's filters (status, severity, detection, time range, text): the same for the list and every export
function _secFilters() {
    const v = id => (document.getElementById(id) || {}).value || '';
    return {status: v('sec-f-status'), severity: v('sec-f-severity'), detector: v('sec-f-detector'),
            days: v('sec-f-days'), ai: v('sec-f-ai'), q: v('sec-f-q').trim()};
}

// a detection or a source/target in the table becomes the list's filter (shown in the filter bar,
// where it can be changed or cleared like one picked there)
function secFilterBy(kind, value) {
    const id = kind === 'detector' ? 'sec-f-detector' : 'sec-f-q';
    const el = document.getElementById(id);
    if (!el || value == null) return;
    if (kind === 'detector' && !Array.from(el.options).some(o => o.value === value)) {
        el.insertAdjacentHTML('beforeend', `<option value="${esc(value)}">${esc(secDetTitle(value, (_sec.rows && Object.values(_sec.rows).find(r => r.detector === value) || {}).detector_title))}</option>`);
    }
    el.value = String(value);
    clearTimeout(_sec.searchTimer);
    secLoad();
    const bar = document.getElementById('sec-f-q');
    if (bar) bar.scrollIntoView({block: 'nearest', behavior: 'smooth'});
}

function secSearch() {
    clearTimeout(_sec.searchTimer);
    _sec.searchTimer = setTimeout(() => secLoad(), 300);
}

// detections that have incidents, for the filter (kept when the list reloads)
async function secLoadDetectors() {
    const sel = document.getElementById('sec-f-detector');
    if (!sel || (_sec.detLoadedAt && Date.now() - _sec.detLoadedAt < 60000)) return;
    _sec.detLoadedAt = Date.now();
    const d = await fetchJSON(`${API}/security/incidents/detectors`);
    if (!d || d.error) return;
    const cur = sel.value;
    sel.innerHTML = `<option value="">${esc(t('sec_f_det_all'))}</option>` + (d.detectors || []).map(x =>
        `<option value="${esc(x.detector)}"${x.detector === cur ? ' selected' : ''}>${esc(secDetTitle(x.detector, x.title))} (${formatNumber(x.count)})</option>`).join('');
}

function secExportMenu(e) {
    const m = document.getElementById('sec-export-menu');
    const btn = document.querySelector('.sec-export-btn');
    if (!m) return;
    const open = m.classList.toggle('hidden') === false;
    if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) {
        setTimeout(() => document.addEventListener('click', function off(ev) {
            if (!ev.target.closest('.sec-export')) { m.classList.add('hidden'); if (btn) btn.setAttribute('aria-expanded', 'false'); }
            document.removeEventListener('click', off);
        }), 0);
    }
}

function secExport(fmt) {
    // a plain navigation: the session cookie goes along and the browser saves the attachment
    document.getElementById('sec-export-menu').classList.add('hidden');
    const q = new URLSearchParams({format: fmt, ..._secFilters()});
    window.location.href = `${API}/security/incidents/export?${q}`;
}

function secExportCsv() { secExport('csv'); }

async function secSetStatus(id, status) {
    const d = await fetchJSON(`${API}/security/incidents/${encodeURIComponent(id)}/status`, {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({status})});
    if (d && d.error) { secMsg(d.error, 'err'); return; }
    await secLoad(Math.floor(_sec.offset / _sec.limit));
    await secLoadOverview();
}

async function secRunNow() {
    const btn = document.getElementById('sec-run-btn');
    if (btn) btn.disabled = true;
    secMsg(t('sec_running'), 'ok');
    const d = await fetchJSON(`${API}/security/run`, {method: 'POST'});
    if (!d || d.error) secMsg(d && d.error, 'err');
    else if (d.status === 'skipped') secMsg(t('sec_run_skipped_msg') + jobNote(d.note || ''), 'err');
    else if (d.status === 'error') secMsg(t('sec_last_error') + jobNote((d.errors || [d.error || ''])[0] || ''), 'err');
    else secMsg(t('sec_run_done').replace('{f}', formatNumber(d.findings || 0)).replace('{q}', formatNumber(d.queries || 0)), 'ok');
    await secLoadOverview();
    await secLoad();
}

// The three panels opened from the bar: each has its own Collapse button, and the bar's button
// shows pressed while its panel is open, so it is clear how to close them.
function secPanelHead(title, act) {
    return `<div class="sec-panel-head"><h3>${esc(title)}</h3><button type="button" class="btn-sm btn-secondary" data-act="${act}">${icon('chevron_up', 14)} ${esc(t('btn_collapse'))}</button></div>`;
}

function secSyncToggles() {
    [['secToggleSettings', 'sec-settings'], ['secToggleCoverage', 'sec-coverage'], ['secToggleBlind', 'sec-blind'], ['secToggleUpkeep', 'sec-upkeep'], ['secToggleAttack', 'sec-attack']].forEach(([act, id]) => {
        const panel = document.getElementById(id);
        const on = !!panel && !panel.classList.contains('hidden');
        document.querySelectorAll(`#sec-status-card [data-act="${act}"]`).forEach(b => {
            b.classList.toggle('is-on', on);
            b.setAttribute('aria-pressed', on ? 'true' : 'false');
            b.setAttribute('aria-expanded', on ? 'true' : 'false');
        });
    });
}

// detections with a line about when they start to judge
const SEC_HINTS = ['waf_scanner', 'volume_anomaly', 'account_off_hours', 'account_dormant', 'account_new_host', 'impossible_travel', 'new_destination',
    'service_interactive', 'account_first_admin', 'mass_file_access', 'dns_volume', 'outbound_volume', 'beaconing', 'wazuh_alert', 'multi_attack', 'ai_service_probe', 'decoy_path', 'decoy_used', 'log_prompt_injection'];
// one panel at a time under the status card; opening
// one closes the others, and the CSS drops it down into place
const SEC_PANELS = ['sec-settings', 'sec-coverage', 'sec-blind', 'sec-upkeep', 'sec-attack'];
function secOnlyPanel(id) {
    SEC_PANELS.forEach(p => { if (p !== id) { const o = document.getElementById(p); if (o) o.classList.add('hidden'); } });
}

function secToggleCoverage() {
    const el = document.getElementById('sec-coverage');
    if (el.classList.contains('hidden')) secOnlyPanel('sec-coverage');
    el.classList.toggle('hidden');
    secRenderCoverage();
    secSyncToggles();
}

function secRenderCoverage() {
    const el = document.getElementById('sec-coverage');
    if (!el || el.classList.contains('hidden') || !_sec.data) return;
    const cov = _sec.data.coverage || [];
    if (!cov.length) { el.innerHTML = `${secPanelHead(t('sec_cov_title'), 'secToggleCoverage')}<p class="text-muted">${esc(t('sec_cov_none'))}</p>`; return; }
    // A probe tries several fields (the WAF's peer is client_ip, the firewall's
    // source_ip). An empty alternate is only a problem when NO field has data.
    const usedField = {};
    cov.forEach(c => { if (!c.error && c.events && c.missing < c.events && !usedField[c.probe]) usedField[c.probe] = c.field; });
    const rows = cov.map(c => {
        const filled = c.events - c.missing;
        const pct = c.events ? Math.round(filled * 100 / c.events) : null;
        let state;
        if (!c.error && pct === 0 && usedField[c.probe] && usedField[c.probe] !== c.field)
            state = `<span class="text-muted">${esc(t('sec_cov_alt_unused').replace('{f}', usedField[c.probe]))}</span>`;
        else if (c.error) state = `<span class="sec-cov-bad">${esc(t('sec_cov_error'))}</span> <span class="text-muted fs-08">${esc(jobNote(c.error))}</span>`;
        else if (!c.events) state = `<span class="text-muted">${esc(t(/^decoy/.test(c.probe) ? 'sec_cov_untouched' : 'sec_cov_nodata'))}</span>`;
        else if (pct === 0) state = `<span class="sec-cov-bad">${esc(t('sec_cov_field_empty'))}</span>`;
        else state = `${pct}%`;
        return `<tr><td>${esc(t('sec_probe_' + c.probe))}</td><td><code>${esc(c.field)}</code></td>
            <td class="num">${formatNumber(c.events)}</td><td class="num u-nowrap">${secMs(c.ms)}</td><td>${state}${c.truncated ? ` <span class="text-muted fs-08">${esc(t('sec_cov_truncated'))}</span>` : ''}</td></tr>`;
    }).join('');
    el.innerHTML = `${secPanelHead(t('sec_cov_title'), 'secToggleCoverage')}
        <p class="text-muted fs-085">${esc(t('sec_cov_help'))} ${esc(t('sec_cov_at').replace('{t}', secUtc(_sec.data.coverage_at)))}</p>
        <div class="table-wrap"><table class="blind-table"><thead><tr><th>${esc(t('sec_cov_probe'))}</th><th>${esc(t('sec_cov_field'))}</th>
        <th class="num">${esc(t('sec_cov_events'))}</th><th class="num">${esc(t('sec_cov_ms'))}</th><th>${esc(t('sec_cov_filled'))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

// ---- MITRE ATT&CK (added 1.23) ---------------------------------------------------------

// ATT&CK names: MITRE publishes English only, so zh-TW / ja show this tool's translation with the
// official English kept beside it; an id we have no translation for stays English.
function atkName(id, en) {
    const lang = typeof getLang === 'function' ? getLang() : 'en';
    if (lang === 'en' || !id) return en || '';
    const k = 'atk_' + String(id).replace('.', '_');
    const s = t(k);
    return s === k ? (en || '') : s;
}

function atkLabel(id, en) {
    const loc = atkName(id, en);
    return !en || loc === en ? esc(en || '') : `${esc(loc)}<span class="atk-en">${esc(en)}</span>`;
}

function atkTip(id, en) {
    const loc = atkName(id, en);
    return !en || loc === en ? (en || '') : `${loc} (${en})`;
}

function secAttackChips(list) {
    if (!list || !list.length) return '';
    return '<div class="sec-attack-chips">' + list.map(x => /^https:\/\/attack\.mitre\.org\//.test(x.url)
        ? `<a class="sec-attack" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer" title="${esc(atkTip(x.id, x.name))}">${esc(x.id)}</a>`
        : `<span class="sec-attack" title="${esc(atkTip(x.id, x.name))}">${esc(x.id)}</span>`).join('') + '</div>';
}

async function secToggleAttack() {
    const el = document.getElementById('sec-attack');
    if (el.classList.contains('hidden')) secOnlyPanel('sec-attack');
    el.classList.toggle('hidden');
    secSyncToggles();
    if (el.classList.contains('hidden')) return;
    el.innerHTML = `${secPanelHead(t('sec_attack_title'), 'secToggleAttack')}<span class="spinner-text">${esc(t('loading'))}</span>`;
    const d = await fetchJSON(`${API}/security/attack`);
    if (!d || d.error) { el.innerHTML = `${secPanelHead(t('sec_attack_title'), 'secToggleAttack')}<p class="pk-err">${esc(d && d.error)}</p>`; return; }
    const rows = [];
    d.tactics.forEach(ta => ta.techniques.forEach((te, n) => {
        // one line per detection: its name, then its state in a column of its own
        const dets = te.detectors.map(x => `<div class="sec-attack-det"><span>${esc(secDetTitle(x.detector))}${x.by_signature ? ` <span class="text-muted fs-08">${esc(t('sec_attack_by_sig'))}</span>` : ''}</span><span class="sec-attack-st sec-attack-st-${esc(x.state)}">${esc(t('sec_attack_st_' + x.state))}</span></div>`).join('');
        const taLoc = atkName(ta.id, ta.name);
        rows.push(`<tr>${n === 0 ? `<td rowspan="${ta.techniques.length}" class="sec-attack-tactic"><strong>${esc(taLoc)}</strong><div class="text-muted fs-08">${taLoc !== ta.name ? `${esc(ta.name)} · ` : ''}${esc(ta.id)}</div></td>` : ''}
            <td class="sec-attack-tech"><a href="${esc(te.url)}" target="_blank" rel="noopener noreferrer"><code>${esc(te.id)}</code></a> ${atkLabel(te.id, te.name)}</td>
            <td><span class="sec-attack-st sec-attack-st-${esc(te.state)}">${esc(t('sec_attack_st_' + te.state))}</span></td>
            <td class="fs-085 sec-attack-dets">${dets}</td></tr>`);
    }));
    el.innerHTML = `${secPanelHead(t('sec_attack_title'), 'secToggleAttack')}
        <p class="text-muted fs-085">${esc(t('sec_attack_help').replace('{v}', d.version))} ${d.coverage_at ? esc(t('sec_cov_at').replace('{t}', secUtc(d.coverage_at))) : ''}${typeof getLang === 'function' && getLang() !== 'en' ? ` ${esc(t('sec_attack_tr_note'))}` : ''}</p>
        <div class="table-wrap"><table class="sec-attack-table"><thead><tr><th>${esc(t('sec_attack_tactic'))}</th><th>${esc(t('sec_attack_technique'))}</th>
        <th>${esc(t('sec_attack_state'))}</th><th>${esc(t('sec_th_detector'))}</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
}

function secToggleSettings() {
    const el = document.getElementById('sec-settings');
    if (el.classList.contains('hidden')) secOnlyPanel('sec-settings');
    el.classList.toggle('hidden');
    if (!el.classList.contains('hidden')) secRenderSettings();
    secSyncToggles();
}

// one address or network per line; a pasted column or a comma-separated list reads the same
function secOwnList(text) { return [...new Set(String(text || '').split(/[,;，、；\s]+/).filter(Boolean))]; }
function secOwnCount(list) { return t('sec_own_count').replace('{n}', list.length.toLocaleString('en-US')); }

function secRenderSettings() {
    const d = _sec.data;
    if (!d) return;
    const s = d.settings;
    const opt = (v, cur, label) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(label)}</option>`;
    const servers = [opt('', s.server, t('sec_default_server'))].concat((d.servers || []).map(n => opt(n, s.server, n))).join('');
    const sevs = ['high', 'medium', 'low', 'off'].map(v => opt(v, s.notify_min_severity, t('sec_notify_' + v))).join('');
    const aiSevs = ['high', 'medium', 'low'].map(v => opt(v, s.ai_auto_min_severity, t('sec_s_ai_sev_' + v))).join('');
    const num = (id, v, min, max) => `<input type="number" id="${id}" value="${esc(v)}" min="${min}" max="${max}">`;
    if (typeof fmCapture === 'function') fmCapture();   // unsaved field-map edits survive a re-render
    const dets = d.detectors.map(x => `<tr data-det="${esc(x.id)}">
        <td><label class="sec-chk"><input type="checkbox" class="sec-det-en" ${x.enabled ? 'checked' : ''}> ${esc(secDetTitle(x.id))}</label>
            <div class="text-muted fs-08">${x.query ? `<code>${esc(x.query)}</code> · ${esc(x.fields.join(' / '))}` : esc(t('sec_det_no_query'))}</div>
            ${SEC_HINTS.includes(x.id) ? `<div class="text-muted fs-08">${esc(t('sec_hint_' + x.id))}</div>` : ''}</td>
        <td><input type="number" class="sec-det-min" min="1" value="${esc(x.min_count)}" title="${esc(t('sec_default_is').replace('{v}', x.default_min_count))}">
            ${x.default_blocked_min_count ? `<label class="sec-det-blocked-l"><span class="text-muted fs-08">${esc(t('sec_s_blocked_min'))}</span>
                <input type="number" class="sec-det-blocked" min="1" value="${esc(x.blocked_min_count)}" title="${esc(t('sec_default_is').replace('{v}', x.default_blocked_min_count))}"></label>` : ''}</td>
        <td><input type="text" class="sec-det-ex" value="${esc(x.exclude)}" placeholder="${esc(t('sec_exclude_ph'))}"></td>
    </tr>`).join('');
    // grouped like a settings page, field titles never wrapping:
    // a title and one line on the left, the fields on the right; the ids are the same as before
    const sw = (id, on, label) => `<label class="tgl-switch sec-set-sw"><input type="checkbox" role="switch" id="${id}" ${on ? 'checked' : ''}>`
        + `<span class="tgl-track" aria-hidden="true"></span><span class="tgl-label">${esc(label)}</span></label>`;
    const fld = (label, control, cls) => `<div class="sec-set-f${cls ? ' ' + cls : ''}"><label title="${esc(label)}">${esc(label)}</label>${control}</div>`;
    const group = (title, hint, body) => `<section class="sec-set-g"><div class="sec-set-h"><h4>${esc(title)}</h4>`
        + `${hint ? `<p>${esc(hint)}</p>` : ''}</div><div class="sec-set-b">${body}</div></section>`;
    const secReportGroup = (k, title, hint, on, label, cron, plain) => group(title, hint, `${sw('sec-s-' + k, on, label)}
            <div class="sec-set-grid">
                ${fld(t('dg_cron'), `<input type="text" id="sec-s-${k}-cron" maxlength="100" value="${esc(cron)}">
                    <div class="sec-set-note">${esc(typeof cronHuman === 'function' ? cronHuman(cron) : '')}</div>`)}
                ${plain ? '' : `<div class="sec-set-f sec-set-btns"><button type="button" class="btn-sm btn-secondary" data-act="secDigestPreview" data-arg="${k}">${icon('eye', 14)} ${esc(t('dg_preview'))}</button>
                    <button type="button" class="btn-sm btn-secondary" data-act="secDigestSend" data-arg="${k}">${icon('bell', 14)} ${esc(t('dg_send'))}</button></div>`}
            </div>
            ${plain ? '' : `<pre class="sec-dg-preview hidden" id="sec-${k}-preview"></pre>`}`);
    const aiOn = d.ai && d.ai.analysis_enabled;
    document.getElementById('sec-settings').innerHTML = `
        ${secPanelHead(t('sec_settings_title'), 'secToggleSettings')}
        <p class="text-muted fs-085">${esc(t('sec_settings_help'))}</p>
        <div class="sec-set">
        ${group(t('sec_grp_schedule'), t('sec_grp_schedule_d'), `${sw('sec-s-enabled', s.enabled, t('sec_s_enabled'))}
            <p class="sec-set-offnote${s.enabled ? ' is-hidden' : ''}" id="sec-s-offnote">${icon('info', 14)}<span>${esc(t('sec_s_off_note'))}</span></p>
            <div class="sec-set-grid">
                ${fld(t('al_server'), `<select id="sec-s-server">${servers}</select>`)}
                ${fld(t('sec_s_interval'), num('sec-s-interval', s.interval_minutes, 5, 1440))}
                ${fld(t('sec_s_window'), num('sec-s-window', s.window_minutes, 5, 1440))}
            </div>
            ${sw('sec-s-fast', s.fast_enabled, t('sec_s_fast'))}
            <div class="sec-set-grid">
                ${fld(t('sec_s_fast_min'), num('sec-s-fast-min', s.fast_minutes, 2, 30))}
                <div class="sec-set-f sec-set-wide"><div class="sec-set-note">${esc(t('sec_s_fast_note'))}</div></div>
            </div>`)}
        ${group(t('sec_grp_notify'), t('sec_grp_notify_d'), `<div class="sec-set-grid">
                ${fld(t('sec_s_notify'), `<select id="sec-s-notify">${sevs}</select>`)}
                ${fld(t('sec_s_renotify'), num('sec-s-renotify', s.renotify_hours, 1, 720))}
            </div>`)}
        ${group(t('sec_grp_events'), t('sec_grp_events_d'), `<div class="sec-set-grid">
                ${fld(t('sec_s_reopen'), num('sec-s-reopen', s.reopen_hours, 1, 720))}
                ${fld(t('sec_s_new_days'), num('sec-s-newdays', s.new_days, 1, 365))}
                ${fld(t('sec_s_retention'), num('sec-s-retention', s.retention_days, 7, 3650))}
                <div class="sec-set-f sec-set-wide">${sw('sec-s-settle', s.settle_auto, t('sec_s_settle'))}</div>
                ${fld(t('sec_s_settle_days'), num('sec-s-settle-days', s.settle_days, 3, 90))}
                <div class="sec-set-f sec-set-wide"><div class="sec-set-note">${esc(t('sec_s_settle_note'))}</div></div>
                ${fld(t('sec_s_exclude'), `<input type="text" id="sec-s-exclude" value="${esc(s.exclude_query)}" placeholder="${esc(t('sec_exclude_ph'))}">`, 'sec-set-wide')}
                ${fld(t('sec_s_internal_domains'), `<input type="text" id="sec-s-intdom" maxlength="1000" value="${esc((s.internal_domains || []).join(', '))}" placeholder="corp.example, corp.local">
                    <div class="sec-set-note">${esc(t('sec_s_internal_domains_note'))}</div>`, 'sec-set-wide')}
                ${fld(t('sec_s_own_addresses'), `<textarea id="sec-s-own" rows="5" spellcheck="false" autocomplete="off" placeholder="203.0.113.10&#10;198.51.100.0/24">${esc((s.own_addresses || []).join('\n'))}</textarea>
                    <div class="sec-own-n" id="sec-s-own-n" aria-live="polite">${esc(secOwnCount(s.own_addresses || []))}</div>
                    <div class="sec-set-note">${esc(t('sec_s_own_addresses_note'))}</div>`, 'sec-set-wide')}
                ${fld(t('sec_s_service_accounts'), `<textarea id="sec-s-svc" rows="3" spellcheck="false" autocomplete="off" placeholder="svc_*&#10;backup">${esc((s.service_accounts || []).join('\n'))}</textarea>
                    <div class="sec-set-note">${esc(t('sec_s_service_accounts_note'))}</div>`, 'sec-set-wide')}
                <div class="sec-set-f sec-set-wide"><label>${esc(t('sec_s_vulns'))}</label>
                    <label class="sec-chk"><input type="checkbox" id="sec-s-vulns" ${s.use_wazuh_vulns ? 'checked' : ''}> ${esc(t('sec_s_vulns_on'))}</label>
                    <div class="sec-set-note">${esc(t('sec_s_vulns_note'))}</div></div>
            </div>`)}
        ${group(t('sec_grp_decoys'), t('sec_grp_decoys_d'), `<div class="sec-set-grid" id="sec-decoys">
                ${SEC_DECOYS.map(k => fld(t('sec_dk_' + k), `<textarea id="sec-s-dk-${k}" rows="3" spellcheck="false" autocomplete="off" placeholder="${esc(SEC_DECOY_PH[k])}">${esc(((s.decoys || {})[k] || []).join('\n'))}</textarea>
                    <div class="sec-set-note">${esc(t('sec_dk_note_' + k))}</div>`)).join('')}
                <div class="sec-set-f sec-set-wide"><div class="sec-dk-act"><button class="btn-secondary" id="sec-dk-check" data-act="secCheckDecoys">${icon('search', 16)} ${esc(t('sec_dk_check'))}</button>
                    <span class="sec-set-note">${esc(t('sec_dk_check_note'))}</span></div><div id="sec-dk-out" aria-live="polite"></div>
                    <div class="sec-dk-act"><button class="btn-secondary" id="sec-dk-ai" data-act="secDraftDecoys">${icon('chat', 16)} ${esc(t('sec_dk_ai'))}</button>
                    <span class="sec-set-note">${esc(t('sec_dk_ai_note'))}</span></div><div id="sec-dk-prop" aria-live="polite"></div></div>
            </div>`)}
        ${group(t('sec_grp_ai'), t(aiOn ? 'sec_s_ai_note' : 'sec_s_ai_off'), `${sw('sec-s-ai-auto', s.ai_auto, t('sec_s_ai_auto'))}
            <div class="sec-set-grid">
                ${fld(t('sec_s_ai_min'), `<select id="sec-s-ai-min">${aiSevs}</select>`)}
                ${fld(t('sec_s_ai_max'), num('sec-s-ai-max', s.ai_auto_max_per_run, 1, 10))}
                <div class="sec-set-f sec-set-wide"><label>${esc(t('sec_s_ai_notify'))}</label><div class="sec-set-checks">${['malicious', 'suspicious'].map(v =>
                    `<label class="sec-chk sec-ai-nv"><input type="checkbox" class="sec-ai-notify" value="${v}" ${(s.ai_notify_verdicts || []).includes(v) ? 'checked' : ''}> ${esc(t('sec_ai_v_' + v))}</label>`).join('')}</div></div>
            </div>
            ${sw('sec-s-ai-inv', s.ai_investigate, t('sec_s_ai_inv'))}
            <div class="sec-set-grid">
                ${fld(t('sec_s_ai_rounds'), num('sec-s-ai-rounds', s.ai_investigate_rounds, 1, 6))}
                <div class="sec-set-f sec-set-wide"><div class="sec-set-note">${esc(t('sec_s_ai_inv_note'))}</div></div>
            </div>`)}
        ${secReportGroup('hunt', t('hunt_title'), t(aiOn ? 'hunt_set_help' : 'sec_s_ai_off'), s.hunt_enabled, t('hunt_enable'), s.hunt_cron || '30 6 * * *', true)}
        ${secReportGroup('br', t('sec_grp_briefing'), t('br_help'), s.briefing_enabled, t('br_enable'), s.briefing_cron || '0 8 * * *')}
        ${secReportGroup('dg', t('sec_grp_digest'), t('dg_help'), s.digest_enabled, t('dg_enable'), s.digest_cron || '0 8 * * 1')}
        ${group(t('sec_grp_detectors'), t('sec_grp_detectors_d'), `<div class="table-wrap"><table class="sec-det-table"><thead><tr><th>${esc(t('sec_th_detector'))}</th>
            <th>${esc(t('sec_s_min_count'))}</th><th>${esc(t('sec_s_det_exclude'))}</th></tr></thead><tbody>${dets}</tbody></table></div>`)}
        </div>
        <div class="sec-save-row sec-set-save"><span id="sec-set-status" class="sec-set-status" role="status" aria-live="polite"></span>
            <button class="btn-primary" id="sec-set-save-btn" data-act="secSaveSettings">${icon('check', 16)} ${esc(t('btn_save'))}</button></div>
        ${typeof fmPanelHtml === 'function' ? fmPanelHtml() : ''}`;
    if (typeof initCustomSelects === 'function') initCustomSelects();
    secApplyNeeds();
    secBindSettings();
    secPollDecoyDraft();        // proposals asked for before the page was left
}

// A field that only matters while its switch is on is greyed out and locked while it is off
// (its value is kept and still saved). The Graylog and look-back fields stay open: Run now uses them.
const SEC_NEEDS = {
    'sec-s-enabled': ['#sec-s-interval'],
    'sec-s-fast': ['#sec-s-fast-min'],
    'sec-s-ai-auto': ['#sec-s-ai-min', '#sec-s-ai-max', '.sec-ai-notify'],
    'sec-s-ai-inv': ['#sec-s-ai-rounds'],
    'sec-s-hunt': ['#sec-s-hunt-cron'],
    'sec-s-br': ['#sec-s-br-cron'],
    'sec-s-dg': ['#sec-s-dg-cron'],
};

function secApplyNeeds() {
    // with the schedule off, say that Run now still uses the rest of the form
    const sched = document.getElementById('sec-s-enabled'), note = document.getElementById('sec-s-offnote');
    if (sched && note) note.classList.toggle('is-hidden', sched.checked);
    for (const [sw, deps] of Object.entries(SEC_NEEDS)) {
        const box = document.getElementById(sw);
        if (!box) continue;
        const on = box.checked;
        deps.forEach(q => document.querySelectorAll('#sec-settings ' + q).forEach(el => {
            el.disabled = !on;
            const f = el.closest('.sec-set-f');
            if (f) f.classList.toggle('is-off', !on);
            if (typeof el._skinRepaint === 'function') el._skinRepaint();
        }));
    }
}

const SEC_DECOY_PH = {account: 'adm_backup2\nsql_report_old', address: '10.20.30.250', path: '/old-admin\n/backup/site.zip',
    file: 'passwords_2024.xlsx\nfinance/payroll_all.xlsx', text: 'JT-DECOY-7Q4X2M9K'};

function secDecoyLists() {
    const out = {};
    SEC_DECOYS.forEach(k => {
        const el = document.getElementById('sec-s-dk-' + k);
        const rows = el ? el.value.split('\n').map(x => x.trim()).filter(Boolean) : [];
        if (rows.length) out[k] = rows;
    });
    return out;
}

// were these names seen already, and do the records arrive that would show them
async function secCheckDecoys() {
    const out = document.getElementById('sec-dk-out'), btn = document.getElementById('sec-dk-check');
    const lists = secDecoyLists();
    if (!Object.keys(lists).length) { out.innerHTML = `<p class="text-muted">${esc(t('sec_dk_none'))}</p>`; return; }
    btn.disabled = true;
    out.innerHTML = `<p class="text-muted">${esc(t('sec_dk_checking'))}</p>`;
    let d;
    try {
        d = await fetchJSON(`${API}/security/decoys/check`, {method: 'POST',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify({decoys: lists})});
    } finally {
        btn.disabled = false;
    }
    if (!document.body.contains(out)) return;       // the form was drawn again meanwhile
    if (!d || d.error) { out.innerHTML = `<p class="pk-err">${icon('warning', 16)} ${esc((d && d.error) || t('sec_save_failed'))}</p>`; return; }
    const say = (ok, text) => `<span class="sec-dk-r ${ok ? 'pk-ok' : 'pk-err'}">${icon(ok ? 'check' : 'warning', 16)}<span>${esc(text)}</span></span>`;
    out.innerHTML = `<div class="table-wrap"><table class="sec-dk-table"><thead><tr><th>${esc(t('sec_dk_th_kind'))}</th><th>${esc(t('sec_dk_th_name'))}</th><th>${esc(t('sec_dk_th_result'))}</th></tr></thead><tbody>${d.kinds.map(k => {
        const kind = `<td>${esc(t('sec_dk_' + k.kind))}</td>`;
        const head = k.error ? `<tr>${kind}<td></td><td>${say(false, k.error)}</td></tr>`
            : !k.records ? `<tr>${kind}<td></td><td>${say(false, t('sec_dk_no_records_' + k.kind))}</td></tr>` : '';
        return head + k.decoys.map(x => `<tr>${kind}<td><code>${esc(x.name)}</code></td><td>${say(!x.count, x.count
            ? t('sec_dk_seen').replace('{n}', formatNumber(x.count)).replace('{d}', d.days) : t('sec_dk_unseen').replace('{d}', d.days))}</td></tr>`).join('');
    }).join('')}</tbody></table></div>`;
}

// names proposed by the LLM: a job on the server, because a model on a CPU takes minutes
const _dkAi = {timer: null, d: null};

async function secDraftDecoys() {
    const btn = document.getElementById('sec-dk-ai'), out = document.getElementById('sec-dk-prop');
    btn.disabled = true;
    const d = await fetchJSON(`${API}/security/decoys/draft`, {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({decoys: secDecoyLists(), lang: getLang()})});
    if (!document.body.contains(out)) return;
    if (!d || d.error) { btn.disabled = false; secDrawDecoyDraft({state: 'failed', error: (d && d.error) || t('sec_save_failed')}); return; }
    secPollDecoyDraft();
}

async function secPollDecoyDraft() {
    clearTimeout(_dkAi.timer);
    const d = await fetchJSON(`${API}/security/decoys/draft`);
    if (!document.getElementById('sec-dk-prop')) return;
    secDrawDecoyDraft(d || {});
    if (d && d.state === 'running') _dkAi.timer = setTimeout(secPollDecoyDraft, 2000);
}

function secDrawDecoyDraft(d) {
    const out = document.getElementById('sec-dk-prop'), btn = document.getElementById('sec-dk-ai'), run = d.state === 'running';
    btn.disabled = run || !!d.unavailable;
    _dkAi.d = d.state === 'done' ? d.result : null;
    if (d.unavailable) { out.innerHTML = `<p class="text-muted fs-085">${esc(jobNote(d.unavailable))}</p>`; return; }
    if (run) {
        out.innerHTML = `<div class="cd-run"><span class="spinner-text">${esc(t('sec_dk_step_' + (['names', 'ask', 'check'].includes(d.step) ? d.step : 'ask')))}</span><span class="text-muted fs-085">${esc(t('cd_seconds').replace('{n}', formatNumber(d.seconds || 0)))}</span>
            <button type="button" class="btn-secondary" data-act="secStopDecoyDraft">${icon('pause', 16)} ${esc(t('cd_stop'))}</button></div>`;
        return;
    }
    if (d.error) { out.innerHTML = `<p class="pk-err">${icon('warning', 16)} ${esc(jobNote(d.error))}</p>`; return; }
    if (!_dkAi.d) { out.innerHTML = ''; return; }
    const have = secDecoyLists();
    out.innerHTML = `<div class="table-wrap"><table class="sec-dk-table sec-dk-prop"><thead><tr><th>${esc(t('sec_dk_th_kind'))}</th><th>${esc(t('sec_dk_th_name'))}</th><th></th><th>${esc(t('sec_dk_th_place'))}</th></tr></thead><tbody>${_dkAi.d.kinds.map((k, i) =>
        (k.arrives === false ? `<tr><td>${esc(t('sec_dk_' + k.kind))}</td><td></td><td></td><td><span class="sec-dk-r pk-err">${icon('warning', 16)}<span>${esc(t('sec_dk_no_records_' + k.kind))}</span></span></td></tr>` : '')
        + k.names.map((x, j) => {
            const on = (have[k.kind] || []).includes(x.name);
            return `<tr><td>${esc(t('sec_dk_' + k.kind))}</td><td><code>${esc(x.name)}</code></td><td>${on ? `<span class="sec-dk-r pk-ok">${icon('check', 16)}<span>${esc(t('sec_dk_added'))}</span></span>`
                : `<button type="button" class="btn-secondary btn-sm" data-act="secAddDecoy" data-args="[${i},${j}]">${icon('plus', 14)} ${esc(t('sec_dk_add'))}</button>`}</td><td>${esc(x.place || (k.kind === 'text' ? t('sec_dk_place_text') : ''))}</td></tr>`;
        }).join('')).join('')}</tbody></table></div>
        <p class="sec-set-note">${esc(t('sec_dk_ai_by').replace('{m}', _dkAi.d.model))}</p>`;
}

// into the form; stored when the form is saved
function secAddDecoy(i, j) {
    const k = _dkAi.d.kinds[i], el = document.getElementById('sec-s-dk-' + k.kind), rows = el.value.split('\n').map(x => x.trim()).filter(Boolean);
    if (!rows.includes(k.names[j].name)) rows.push(k.names[j].name);
    el.value = rows.join('\n');
    el.dispatchEvent(new Event('input', {bubbles: true}));
    secDrawDecoyDraft({state: 'done', result: _dkAi.d});
}

async function secStopDecoyDraft() {
    clearTimeout(_dkAi.timer);
    await fetchJSON(`${API}/security/decoys/draft/cancel`, {method: 'POST'});
    secPollDecoyDraft();
}

function secBindSettings() {
    const el = document.getElementById('sec-settings');
    if (!el || el.dataset.bound) return;
    el.dataset.bound = '1';
    const edited = e => {
        if (e.target && SEC_NEEDS[e.target.id]) secApplyNeeds();
        if (e.target && e.target.id === 'sec-s-own') document.getElementById('sec-s-own-n').textContent = secOwnCount(secOwnList(e.target.value));
        // the saved note is about what was saved: an edit after it makes it stale
        if (e.target && e.target.closest('.sec-set')) secSetNote('');
    };
    el.addEventListener('change', edited);
    el.addEventListener('input', edited);
}

// The result of Save next to the button: the page message is at the top, out of sight
// when the button is reached at the bottom of the form.
function secSetNote(text, level) {
    const el = document.getElementById('sec-set-status');
    if (!el) return;
    el.className = 'sec-set-status' + (text ? (level === 'err' ? ' pk-err' : ' pk-ok') : '');
    el.innerHTML = text ? `${icon(level === 'err' ? 'warning' : 'check', 16)}<span>${esc(text)}</span>` : '';
}

async function secSaveSettings() {
    const v = id => document.getElementById(id).value;
    // an empty number box is left out (the server keeps the stored value); Number('') is 0,
    // which the server clamped to 5 minutes for the interval and window
    const n = id => { const x = v(id).trim(); return x === '' ? undefined : Number(x); };
    const detectors = {};
    document.querySelectorAll('#sec-settings tr[data-det]').forEach(tr => {
        detectors[tr.dataset.det] = {
            enabled: tr.querySelector('.sec-det-en').checked,
            min_count: tr.querySelector('.sec-det-min').value,
            exclude: tr.querySelector('.sec-det-ex').value,
        };
        const bl = tr.querySelector('.sec-det-blocked');
        if (bl) detectors[tr.dataset.det].blocked_min_count = bl.value;
    });
    const body = {
        enabled: document.getElementById('sec-s-enabled').checked,
        server: v('sec-s-server'),
        interval_minutes: n('sec-s-interval'),
        window_minutes: n('sec-s-window'),
        fast_enabled: document.getElementById('sec-s-fast').checked,
        fast_minutes: n('sec-s-fast-min'),
        notify_min_severity: v('sec-s-notify'),
        renotify_hours: n('sec-s-renotify'),
        reopen_hours: n('sec-s-reopen'),
        settle_auto: document.getElementById('sec-s-settle').checked,
        settle_days: n('sec-s-settle-days'),
        new_days: n('sec-s-newdays'),
        retention_days: n('sec-s-retention'),
        exclude_query: v('sec-s-exclude'),
        internal_domains: String(v('sec-s-intdom') || '').split(/[,;\s]+/).map(x => x.trim().toLowerCase().replace(/^\.+|\.+$/g, '')).filter(Boolean),
        own_addresses: secOwnList(v('sec-s-own')),
        use_wazuh_vulns: document.getElementById('sec-s-vulns').checked,
        service_accounts: v('sec-s-svc').split(/[\n,]+/).map(x => x.trim()).filter(Boolean),   // a name may contain spaces
        decoys: secDecoyLists(),
        ai_auto: document.getElementById('sec-s-ai-auto').checked,
        ai_auto_min_severity: v('sec-s-ai-min'),
        ai_auto_max_per_run: n('sec-s-ai-max'),
        ai_investigate: document.getElementById('sec-s-ai-inv').checked,
        ai_investigate_rounds: n('sec-s-ai-rounds'),
        ai_notify_verdicts: [...document.querySelectorAll('#sec-settings .sec-ai-notify:checked')].map(x => x.value),
        digest_enabled: document.getElementById('sec-s-dg').checked,
        digest_cron: v('sec-s-dg-cron'),
        hunt_enabled: document.getElementById('sec-s-hunt').checked,
        hunt_cron: v('sec-s-hunt-cron'),
        briefing_enabled: document.getElementById('sec-s-br').checked,
        briefing_cron: v('sec-s-br-cron'),
        detectors,
    };
    const btn = document.getElementById('sec-set-save-btn');
    if (btn) btn.disabled = true;
    secSetNote(t('sec_saving'));
    let d;
    try {
        d = await fetchJSON(`${API}/security/settings`, {method: 'POST',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    } finally {
        if (btn) btn.disabled = false;
    }
    if (!d || d.error) {
        const msg = (d && d.error) || t('sec_save_failed');
        secMsg(msg, 'err');
        secSetNote(msg, 'err');
        return;
    }
    const done = t(d.registered ? 'sec_saved_on' : 'sec_saved_off');
    secMsg(done, 'ok');
    await secLoadOverview();
    secSetNote(done, 'ok');     // after the reload, which may re-render the form
}

// the daily briefing (br, 1.50) and the weekly summary (dg) work the same way
const SEC_REPORTS = {br: 'briefing', dg: 'digest'};

async function secDigestPreview(k) {
    const d = await fetchJSON(`${API}/security/${SEC_REPORTS[k]}`);
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    const el = document.getElementById(`sec-${k}-preview`);
    el.textContent = `${d.title}\n\n${d.body}`;
    el.classList.remove('hidden');
}

function secDigestSend(k) {
    showConfirm(t('dg_send'), esc(t(k + '_send_confirm')), async () => {
        const d = await fetchJSON(`${API}/security/${SEC_REPORTS[k]}/send`, {method: 'POST'});
        if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
        secMsg(t(k + '_sent'), 'ok');
    });
}

// ---- AI analysis (added 1.22) --------------------------------------------------------
// Everything the model wrote is shown through esc(): its input was log data.

function secVerdictChip(v) {
    if (!v) return '';
    return `<span class="sec-verdict sec-verdict-${esc(v)}">${esc(t('sec_ai_v_' + v))}</span>`;
}

function secOpenAi(id) {
    _sec.aiId = id;
    document.getElementById('sec-ai-modal').style.display = 'flex';
    document.getElementById('sec-ai-content').innerHTML = `<span class="spinner-text">${esc(t('loading'))}</span>`;
    secLoadAi();
}

function secCloseAi() {
    _sec.aiId = null;
    if (_sec.aiTimer) { clearTimeout(_sec.aiTimer); _sec.aiTimer = null; }
    document.getElementById('sec-ai-modal').style.display = 'none';
    secLoad(Math.floor(_sec.offset / _sec.limit));
}

async function secLoadAi(polled) {
    // the list is redrawn while an analysis runs: not under someone who is typing a correction
    if (polled === true && document.querySelector('#sec-ai-content .fb-edit')) { _sec.aiTimer = setTimeout(() => secLoadAi(true), 3000); return; }
    const id = _sec.aiId;
    if (id == null) return;
    const d = await fetchJSON(`${API}/security/incidents/${encodeURIComponent(id)}/analyses`);
    if (id !== _sec.aiId) return;
    if (!d || d.error) { document.getElementById('sec-ai-content').innerHTML = `<p class="pk-err">${esc(d && d.error)}</p>`; return; }
    secRenderAi(id, d);
    if (_sec.aiTimer) clearTimeout(_sec.aiTimer);
    _sec.aiTimer = d.running ? setTimeout(() => secLoadAi(true), 3000) : null;
}

function _secList(items) {
    return items && items.length ? `<ul class="sec-ai-list">${items.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '';
}

function _secEvidence(ev) {
    if (!ev) return '';
    const parts = [];
    if (ev.events_in_window != null) parts.push(`<p>${esc(t('sec_ai_ev_events').replace('{n}', formatNumber(ev.events_in_window)))}</p>`);
    const bd = ev.breakdown || {};
    const tables = Object.keys(bd).map(f => `<div class="sec-ai-bd"><div class="text-muted fs-08"><code>${esc(f)}</code></div>`
        + bd[f].map(r => `<div class="sec-ai-bd-row"><span>${esc(String(r.value))}</span><span>${formatNumber(r.count)}</span></div>`).join('') + '</div>').join('');
    if (tables) parts.push(`<div class="sec-ai-bds">${tables}</div>`);
    if (ev.successful_logins) parts.push(`<p>${esc(t('sec_ai_ev_success').replace('{n}', formatNumber(ev.successful_logins.count)))}</p>`);
    if (ev.sample_messages_sent) parts.push(`<p class="text-muted fs-08">${esc(t('sec_ai_ev_samples').replace('{n}', ev.sample_messages_sent))}</p>`);
    if (ev.site_knowledge && ev.site_knowledge.length) parts.push(`<p class="text-muted">${esc(t('sec_ai_ev_notes'))}</p>${_secList(ev.site_knowledge.map(n => typeof n === 'string' ? n : [n.about || n.subject, n.note || n.text].filter(Boolean).join(t('sec_colon'))))}`);
    if (ev.errors && ev.errors.length) parts.push(`<p class="pk-err fs-08">${esc(t('sec_ai_ev_errors'))} ${esc(ev.errors.join('; '))}</p>`);
    return `<details class="sec-ai-evidence"><summary>${esc(t('sec_ai_evidence'))} · ${esc(t('sec_ai_ev_queries').replace('{n}', ev.queries || 0))}</summary>${parts.join('')}</details>`;
}

function _secAnalysis(a) {
    const meta = `${esc(secUtc(a.created_at))} · ${esc(t('sec_ai_trigger_' + a.trigger))}${a.username && a.trigger === 'manual' ? ' · ' + esc(a.username) : ''}`
        + ` · <code>${esc(a.model || '')}</code> · ${esc(t('sec_ai_cost').replace('{n}', formatNumber(a.tokens)).replace('{s}', (a.elapsed_ms / 1000).toFixed(0)))}`;
    if (a.error) return `<div class="sec-ai-item"><div class="text-muted fs-08">${meta}</div><p class="pk-err">${esc(t('sec_ai_failed'))} ${esc(jobNote(a.error))}</p>${_secEvidence(a.evidence)}</div>`;
    const r = a.result || {};
    const warn = a.unverified && a.unverified.length
        ? `<p class="sec-ai-warn">${icon('warning', 14)} ${esc(t('sec_ai_unverified').replace('{a}', a.unverified.join(', ')))}</p>` : '';
    const cites = r.bad_citations && r.bad_citations.length
        ? `<p class="sec-ai-warn">${icon('warning', 14)} ${esc(t('sec_ai_bad_cites').replace('{a}', r.bad_citations.join(', ')))}</p>` : '';
    const inj = r.injection && r.injection.found && r.injection.found.length
        ? `<p class="sec-ai-warn">${icon('warning', 14)} <span>${esc(t('sec_ai_injected').replace('{a}', () => r.injection.found.join(', ')))}${r.injection.changed ? ' ' + esc(t('sec_ai_injected_changed')) : ''}</span></p>` : '';
    const kind = r.benign_kind ? ` <span class="sec-tag">${esc(t('sec_ai_k_' + r.benign_kind))}</span>` : '';
    const kept = r.remember > 0 ? `<p class="text-muted fs-085">${icon('light_bulb', 14)} ${esc(t('sec_ai_proposed').replace('{n}', r.remember))}</p>` : '';
    return `<div class="sec-ai-item">
        <div class="sec-ai-head">${secVerdictChip(a.verdict)}${kind} <span class="text-muted">${esc(t('sec_ai_confidence'))}${esc(t('sec_colon'))}${esc(t('sec_ai_c_' + a.confidence))}</span>${r.outcome ? ` <span class="text-muted">${esc(t('sec_ai_outcome'))}${esc(t('sec_ao_' + r.outcome))}</span>` : ''}</div>
        <div class="text-muted fs-08">${meta}</div>
        ${warn}${cites}${inj}
        <p class="sec-ai-summary">${esc(r.summary || '')}</p>
        ${r.key_findings && r.key_findings.length ? `<h4>${esc(t('sec_ai_findings'))}</h4>${_secList(r.key_findings)}` : ''}
        ${r.recommended_actions && r.recommended_actions.length ? `<h4>${esc(t('sec_ai_actions'))}</h4>${_secList(r.recommended_actions)}` : ''}
        ${r.false_positive_notes ? `<h4>${esc(t('sec_ai_fp'))}</h4><p>${esc(r.false_positive_notes)}</p>` : ''}
        ${saiFeedback(a)}${kept}
        ${invSteps((a.evidence || {}).investigation)}${_secEvidence(a.evidence)}
    </div>`;
}

function secRenderAi(id, d) {
    const i = _sec.rows[id] || {};
    const head = `<div class="sec-ai-inc">${secSevBadge(i.severity || '')} <strong>${esc(secDetTitle(i.detector || '', i.detector_title))}</strong>${secAttackChips(i.attack)}
        <code>${esc(i.entity || '')}</code> <span class="text-muted fs-08">#${esc(String(id))} · ${esc(secStats(i.metrics, false, i.detector))}</span></div>`;
    const list = d.analyses || [];
    const latest = list[0];
    const older = list.slice(1);
    const running = d.running ? invProgress(id, d.progress) : '';
    const body = latest ? _secAnalysis(latest) : (d.running ? '' : `<p class="text-muted">${esc(t('sec_ai_none'))}</p>`);
    const hist = older.length ? `<details class="sec-ai-older"><summary>${esc(t('sec_ai_older').replace('{n}', older.length))}</summary>${older.map(_secAnalysis).join('')}</details>` : '';
    const unavailable = d.unavailable ? `<p class="pk-err fs-085">${esc(jobNote(d.unavailable))}</p>` : '';
    const chat = _sec.data && _sec.data.ai && _sec.data.ai.chat_enabled
        ? `<a class="btn-secondary" href="/ai-chat?incident=${encodeURIComponent(id)}">${icon('chat', 16)} ${esc(t('sec_ai_ask_chat'))}</a>` : '';
    document.getElementById('sec-ai-content').innerHTML = `${head}
        <p class="text-muted fs-08">${esc(t('sec_ai_advisory'))}</p>
        ${unavailable}${running}${body}${hist}
        <div class="sec-ai-btns"><button class="btn-secondary sec-ai-close" data-act="secCloseAi">${icon('close', 16)} ${esc(t('btn_close'))}</button>${chat}${i ? blkButton(i.entity, i.external, id) : ''}
            <button class="btn-primary" data-act="secAnalyze" ${d.running || d.unavailable ? 'disabled' : ''}>${icon('refresh', 16)} ${esc(t(latest ? 'sec_ai_reanalyze' : 'sec_ai_analyze'))}</button>
        </div>`;
}

async function secAnalyze() {
    const id = _sec.aiId;
    if (id == null) return;
    const d = await fetchJSON(`${API}/security/incidents/${encodeURIComponent(id)}/analyze`, {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({lang: getLang()})});
    if (d && d.error) {
        document.getElementById('sec-ai-content').insertAdjacentHTML('afterbegin', `<p class="pk-err">${esc(d.error)}</p>`);
        return;
    }
    await secLoadAi();
}

document.addEventListener('DOMContentLoaded', secInit);

// applyI18n() reaches only data-i18n elements; the status strip, the incident table, the
// suppression list and the open tab are written here, so a language switch redraws them
// (the settings panel is left alone: redrawing it would drop unsaved edits).
document.addEventListener('langchange', () => {
    if (!document.getElementById('sec-status-card')) return;
    secLoadOverview();
    secLoad(Math.floor(_sec.offset / _sec.limit));
    if (typeof supLoad === 'function' && document.getElementById('sec-supp-list')) supLoad();
    const tab = document.querySelector('#sec-tabs .arch-tab.active')?.dataset.arg;
    if (tab && tab !== 'incidents' && typeof secTab === 'function') secTab(tab);
});
