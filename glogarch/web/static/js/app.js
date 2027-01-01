/* jt-glogarch Web UI JavaScript */

const API = '/api';

// Which revision of each settings form this page was filled from (1.45, web/settings_rev.py). `seen` is
// the newest one read; `form` is set by a form that keeps what was typed while newer data arrives.
const _rev = {seen: {}, form: {}};
function revUse(form) { if (_rev.seen[form]) _rev.form[form] = _rev.seen[form]; }

function _revSend(url, opts, overwrite) {
    if (!opts || !opts.method || opts.method === 'GET' || !String(url).startsWith(API + '/')) return opts;
    const now = Object.entries({..._rev.seen, ..._rev.form});
    if (!now.length) return opts;
    const headers = {...(opts.headers || {}), 'X-JT-Rev': now.map(([k, v]) => `${k}=${v}`).join(',')};
    if (overwrite) headers['X-JT-Overwrite'] = overwrite;
    return {...opts, headers};
}

function _revRead(resp, saved) {
    const h = resp.headers && resp.headers.get('X-JT-Rev');
    if (!h) return;
    h.split(',').forEach(p => {
        const i = p.indexOf('=');
        const k = p.slice(0, i);
        _rev.seen[k] = p.slice(i + 1);
        if (saved && _rev.form[k]) _rev.form[k] = _rev.seen[k];
    });
}

// Someone saved the same settings after this form was opened: replace theirs, or keep it.
function _revAsk(c) {
    const who = c.user && c.at ? t('rev_who').replace('{u}', esc(c.user)).replace('{t}', esc(formatDT(c.at))) : t('rev_changed');
    return new Promise(done => showChoice(`${icon('warning')} ${t('rev_title')}`, `${who}<br><br>${t('rev_ask')}`, [
        {label: t('rev_overwrite'), cls: 'btn-danger', cb: () => done(true)},
        {label: t('btn_cancel'), cls: 'btn-secondary', cb: () => done(false)},
    ]));
}

async function fetchJSON(url, opts, overwrite) {
    const resp = await fetch(url, _revSend(url, opts, overwrite));
    if (resp.status === 401) {
        document.cookie = 'session=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT';
        window.location.href = '/login';
        return {};
    }
    try {
        const data = await resp.json();
        if (resp.status === 409 && data.conflict && !overwrite) {
            return await _revAsk(data.conflict) ? fetchJSON(url, opts, data.conflict.form) : {error: t('rev_kept')};
        }
        if (resp.ok) _revRead(resp, !!(opts && opts.method && opts.method !== 'GET'));
        if (!resp.ok && !data.error) {
            data.error = data.error || `HTTP ${resp.status}: ${resp.statusText}`;
        }
        _localizeServerText(data);
        return data;
    } catch (e) {
        return {error: `HTTP ${resp.status}: ${resp.statusText}`};
    }
}

// Refusals, errors and warnings come back in English (see trSrv in i18n.js).
// Translate them here, once, for every caller. Job rows are NOT touched: their
// error_message/current_detail are matched against English elsewhere (row
// colour), so those are translated where they are displayed — jobNote().
function _localizeServerText(data) {
    if (!data || typeof data !== 'object' || typeof trSrv !== 'function') return;
    if (typeof data.error === 'string') data.error = trSrv(data.error);
    for (const k of ['warnings', 'notices', 'errors', 'capacity_warnings']) {
        if (Array.isArray(data[k])) data[k] = data[k].map(v => typeof v === 'string' ? trSrv(v) : v);
    }
}

function jobNote(text) {
    return typeof trSrv === 'function' ? trSrv(text || '') : (text || '');
}

// --- UI Helpers ---

/** Run async action with button disable + spinner, show errors */
async function withButton(btnOrEvent, asyncFn) {
    const btn = btnOrEvent?.target?.closest?.('button') || btnOrEvent;
    if (!btn) { await asyncFn(); return; }
    const orig = btn.innerHTML;
    btn.disabled = true;
    btn.style.opacity = '0.5';
    btn.innerHTML = `<span class="spinner-text">${t('loading')}...</span>`;
    try {
        await asyncFn();
    } catch (e) {
        console.error(e);
    } finally {
        btn.disabled = false;
        btn.style.opacity = '1';
        btn.innerHTML = orig;
        applyI18n();
    }
}

/** "Failed to load: <reason>", escaped; the reason came through fetchJSON and is translated. */
function unreadText(data) {
    const why = data && data.error ? (getLang() === 'en' ? ': ' : '：') + data.error : '';
    return esc(t('load_failed') + why);
}

/** A "Loading" that will not be followed by anything: say what happened in its place. */
function stopWaiting(ids, text) {
    ids.forEach(id => {
        const el = document.getElementById(id);
        const wait = el && el.querySelector('.spinner-text');
        if (wait) wait.outerHTML = `<span class="pk-err fs-085">${text}</span>`;
    });
}

/** True when a list could not be read. Says so in the table, because a list without rows reads
 *  as "there is nothing". Rows that are already there stay: a timer may have hit one bad answer. */
function rowsUnread(table, data) {
    if (data && Array.isArray(data.items)) return false;
    const tb = document.querySelector(table + ' tbody');
    if (tb && ![...tb.rows].some(r => r.cells.length > 1)) {
        tb.innerHTML = `<tr><td class="u141" colspan="20">${unreadText(data)}</td></tr>`;
    }
    return true;
}

/** A settings form that could not be read has no fields, and a missing tick box reads as "off":
 *  saving it would switch the feature off. So the save buttons ask here first. */
function formWasRead(field, result) {
    if (document.getElementById(field)) return true;
    _setResult(result, false, t('notify_not_loaded'));
    return false;
}

/** Show loading in a table tbody, then load data */
async function loadTable(selector, asyncFn) {
    const tbody = document.querySelector(selector + ' tbody');
    if (tbody) tbody.innerHTML = `<tr><td class="u143" colspan="20"><span class="spinner-text">${t('loading')}...</span></td></tr>`;
    try {
        await asyncFn();
        if (tbody && tbody.innerHTML.includes('spinner-text')) {
            tbody.innerHTML = `<tr><td class="u143" colspan="20">${t('log_no_data')}</td></tr>`;
        }
    } catch (e) {
        if (tbody) tbody.innerHTML = `<tr><td class="u141" colspan="20">${t('load_failed')}</td></tr>`;
    }
    initTableSort();
}

/** Replace native alert with custom modal */
function showAlert(msg) {
    showConfirm('', msg, null);
}

/** Copy arbitrary text to the clipboard (used by the fingerprint modal). */
function copyText(text) {
    if (!text) return;
    navigator.clipboard.writeText(String(text)).then(() => showAlert(t('msg_copied'))).catch(() => {});
}

/** Show a report's SHA-256 fingerprint + how to independently verify the PDF. */
function showReportFingerprint(arg) {
    const [hash, filename] = String(arg).split('|');
    const fn = filename || 'report.pdf';
    const body = `<div class="fp-modal">
        <div class="fp-label">${t('reports_fp_sha256')}</div>
        <div class="fp-hashbox">
          <code class="fp-full" id="fp-full-hash">${esc(hash)}</code>
          <button type="button" class="fp-copy btn-sm btn-secondary" data-act="copyText" data-arg="${esc(hash)}">${icon('copy',14)}</button>
        </div>
        <div class="fp-hint">${t('reports_fp_hint')}</div>
        <pre class="fp-cmd">sha256sum ${esc(fn)}</pre>
        <div class="fp-note">${t('reports_fp_note')}</div>
      </div>`;
    showConfirm(icon('shield') + ' ' + t('reports_verify_title'), body, null);
}

/** Escape HTML to prevent XSS */
function esc(s) {
    if (!s) return '';
    return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function formatBytes(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function formatMB(mb) {
    if (mb >= 1024) return (mb / 1024).toFixed(1) + ' GB';
    return mb.toFixed(0) + ' MB';
}

function formatNumber(n) {
    return (n || 0).toLocaleString();
}

// Compact elapsed time (e.g. 45s / 12m03s / 3h07m) for long-running jobs.
function formatDuration(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    if (sec < 60) return `${sec}s`;
    const m = Math.floor(sec / 60), s = sec % 60;
    if (m < 60) return `${m}m${String(s).padStart(2, '0')}s`;
    const h = Math.floor(m / 60);
    return `${h}h${String(m % 60).padStart(2, '0')}m`;
}

function _unitFor(jobType) {
    // verify counts archive files (份), cleanup counts deleted files (個檔),
    // export/import count messages (筆). Header reads "Processed" / "處理量"
    // and the row appends the right unit so "3,454" never gets misread as
    // "only 3,454 messages" when verify actually scanned 3,454 archives
    // containing millions of messages.
    if (jobType === 'verify' || jobType === 'offsite') return t('unit_archives');
    if (jobType === 'cleanup') return t('unit_files');
    if (jobType === 'alerting') return t('unit_definitions');
    return t('unit_records'); // export, import, default
}
// the stored job type is an English word; the lists show it in the page's language
function jobTypeName(v) {
    const k = {export: 'sched_type_export', cleanup: 'sched_type_cleanup', verify: 'sched_type_verify',
        report_cleanup: 'sched_type_report_cleanup', import: 'job_type_import', report: 'job_type_report',
        alerting: 'job_type_alerting', offsite: 'job_type_offsite', drill: 'job_type_drill'}[v];
    return k ? t(k) : (v || '');
}

function formatRecords(done, total, jobType) {
    const d = formatNumber(done);
    const u = jobType ? ` <span class="u024">${_unitFor(jobType)}</span>` : '';
    // the total only says something while it differs from what was done
    if (!total || total === done) return `<span class="u149"><strong>${d}</strong>${u}</span>`;
    return `<span class="u149"><strong>${d}</strong> <span class="rec-total">/ ${formatNumber(total)}${u}</span></span>`;
}

function formatDT(iso) {
    if (!iso) return '-';
    // Ensure UTC parsing — DB stores UTC without Z suffix
    let s = iso;
    if (!s.endsWith('Z') && !s.includes('+') && !s.includes('-', 10)) s += 'Z';
    const d = new Date(s);
    const pad = (n) => String(n).padStart(2, '0');
    const tz = -d.getTimezoneOffset();
    const tzSign = tz >= 0 ? '+' : '-';
    const tzH = pad(Math.floor(Math.abs(tz) / 60));
    const tzM = pad(Math.abs(tz) % 60);
    return `${d.getFullYear()}/${pad(d.getMonth()+1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())} ${tzSign}${tzH}:${tzM}`;
}

// A date and time on two lines, for tables with several time columns. The text (sorting, copying) is formatDT's.
function formatDT2(iso) {
    if (!iso) return '-';
    const [d, ...tm] = formatDT(iso).split(' ');
    return `<span class="dt2"><span>${esc(d)}</span> <span>${esc(tm.join(' '))}</span></span>`;
}

// Coarse "time left" for a running job, from the rate it has actually averaged.
// A backlog export can run for weeks; "4% · 58h26m" alone cannot tell the
// operator whether that means another day or another two months (one real site
// had 53 days left). Deliberately coarse — days/hours, never false precision.
function formatEta(sec) {
    if (sec == null || !isFinite(sec) || sec <= 0) return '';
    // Sub-minute must not round to "0m" — a search estimated at 7 seconds was
    // being advertised as taking no time at all.
    if (sec < 90) return `${Math.round(sec)}s`;
    const min = Math.round(sec / 60);
    if (min < 60) return `${min}m`;
    const hr = Math.floor(min / 60);
    if (hr < 48) return `${hr}h${min % 60 ? (min % 60) + 'm' : ''}`;
    const d = Math.round(hr / 24);
    return `${d}${t('eta_days') || 'd'}`;
}

// The elapsed cell of a RUNNING job, with the remaining estimate beneath it.
function elapsedWithEta(j) {
    const el = formatElapsed(j.started_at, j.completed_at);
    const eta = (j.status === 'running') ? formatEta(j.eta_seconds) : '';
    if (!eta) return el;
    // Whole phrase from i18n: word order differs (en "about 53d left" vs
    // zh 「剩餘約 53 天」), so it cannot be assembled from fragments.
    const label = (t('eta_left') || 'about {v} left').replace('{v}', eta);
    return `${el}<br><span class="job-eta" title="${esc(t('eta_hint') || '')}">${esc(label)}</span>`;
}

// Dashboard stat value: shrink ONLY when it would actually be clipped.
// `.stat-card` sets `overflow:hidden` for the sparkline, so a value wider than
// the card is silently CUT OFF — a site at 1,060,702,960 records showed
// "1,060,702,96". The first fix stepped the size down by character count, but
// character count is not width: on a wide window the card has room for the full
// 1.8em and shrinking it anyway just made one card look different from its
// neighbours. So measure the rendered text against the box and scale only by
// what is actually missing. (CSSOM assignment is fine under our CSP; only the
// HTML `style` attribute is blocked — see .is-hidden in style.css.)
function fitStatValue(el) {
    if (!el) return;
    el.style.fontSize = '';                 // back to the stylesheet size
    const avail = el.clientWidth;
    if (!avail) return;                     // not laid out yet (hidden tab)
    const r = document.createRange();
    r.selectNodeContents(el);
    const w = r.getBoundingClientRect().width;
    if (w <= avail) return;                 // fits at full size — leave it
    const base = parseFloat(getComputedStyle(el).fontSize) || 29;
    el.style.fontSize = Math.max(11, Math.floor(base * avail / w)) + 'px';
}

function setStatValue(el, text) {
    if (!el) return;
    el.textContent = text;
    fitStatValue(el);
}

// A window that gets narrower must re-fit, or the value silently clips again
// between status polls.
let _statFitTimer = null;
window.addEventListener('resize', () => {
    clearTimeout(_statFitTimer);
    _statFitTimer = setTimeout(() => {
        document.querySelectorAll('.card-value').forEach(fitStatValue);
    }, 120);
});

function formatElapsed(startIso, endIso) {
    if (!startIso) return '-';
    let s = startIso;
    if (!s.endsWith('Z') && !s.includes('+') && !s.includes('-', 10)) s += 'Z';
    const start = new Date(s);
    let end;
    if (endIso) {
        let e = endIso;
        if (!e.endsWith('Z') && !e.includes('+') && !e.includes('-', 10)) e += 'Z';
        end = new Date(e);
    } else {
        end = new Date();
    }
    const sec = Math.max(0, Math.floor((end - start) / 1000));
    if (sec < 60) return `${sec}s`;
    const min = Math.floor(sec / 60);
    const remSec = sec % 60;
    if (min < 60) return `${min}m${remSec ? remSec + 's' : ''}`;
    const hr = Math.floor(min / 60);
    const remMin = min % 60;
    return `${hr}h${remMin ? remMin + 'm' : ''}`;
}

function statusBadge(status, errorMessage) {
    const icons = {
        completed: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#4caf50" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 13l4 4L19 7"/></svg>',
        completed_with_failures: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#ff9800" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><path d="M22 4L12 14.01l-3-3"/></svg>',
        running: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#ff9800" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 6v6l4 2"/><circle cx="12" cy="12" r="10"/></svg>',
        failed: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#f44336" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
        pending: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#888" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 6v6"/></svg>',
        deleted: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#888" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 9L18 20.35C17.84 21.3 17.01 22 16.04 22H7.96C6.99 22 6.16 21.3 6 20.35L4 9"/><path d="M21 6H15.38M3 6H8.63M8.63 6V4C8.63 2.9 9.52 2 10.63 2H13.38C14.48 2 15.38 2.9 15.38 4V6M8.63 6H15.38"/></svg>',
        corrupted: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#f44336" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 9v4"/><path d="M12 17h.01"/><path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/></svg>',
        missing: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#ff9800" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 8v4"/><path d="M12 16h.01"/></svg>',
        cancelled: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#888" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="8" y1="12" x2="16" y2="12"/></svg>',
        tampered: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#d32f2f" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><line x1="9.5" y1="9.5" x2="14.5" y2="14.5"/><line x1="14.5" y1="9.5" x2="9.5" y2="14.5"/></svg>',
    };
    const labels = {
        // A cancelled job has no icon or label of its own until it has one
        // here — the badge falls through to rendering the raw status string.
        cancelled: t('status_cancelled'),
        corrupted: t('status_corrupted'),
        missing: t('status_missing'),
        tampered: t('status_tampered'),
        completed_with_failures: t('status_completed_with_failures'),
    };
    // A "completed" job with a non-empty error_message that mentions
    // "Compliance violation" is a partial success — render as
    // completed_with_failures (orange checkmark) with the violation message
    // as tooltip.
    let renderStatus = status;
    if (status === 'completed' && errorMessage && errorMessage.indexOf('Compliance violation') !== -1) {
        renderStatus = 'completed_with_failures';
    }
    const label = labels[renderStatus] || (renderStatus === 'completed_with_failures' ? errorMessage : renderStatus);
    const tooltip = renderStatus === 'completed_with_failures' ? errorMessage : (labels[renderStatus] || renderStatus);
    return `<span class="status-${renderStatus}" title="${esc(tooltip)}">${icons[renderStatus] || renderStatus}</span>`;
}

// ---- Dashboard ----
function _sparkLabel(v, unit) {
    if (unit === 'bytes') return formatBytes(v);
    if (unit === 'mb') return formatMB(v);
    if (unit === 'min') return t('dash_spark_min').replace('{n}', formatNumber(Math.round(v)));
    if (unit === 'ratio') return v.toFixed(1) + ' : 1';
    return formatNumber(v);
}

// fromMin: scale between the lowest and highest value (free disk, compression ratio: a line from zero
// would be flat at the top and hide the change)
function buildSparkSVG(data, color, unit, fromMin) {
    if (!data || data.length < 2) return '';
    const vals = data.map(d => d.count);
    const days = data.map(d => d.day);
    const lo = fromMin ? Math.min(...vals) : 0;
    const max = Math.max(...vals, lo + (fromMin ? 1e-9 : 1));
    const w = 200, h = 50;
    const step = w / (vals.length - 1);
    const y = v => fromMin ? h - 6 - ((v - lo) / (max - lo || 1)) * (h * 0.7) : h - (v / max) * h * 0.85;
    const points = vals.map((v, i) => `${(i * step).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
    const areaPoints = `0,${h} ${points} ${w},${h}`;
    // Invisible hover rects for tooltip
    const hoverRects = vals.map((v, i) => {
        const x = (i * step - step / 2).toFixed(1);
        const rw = step.toFixed(1);
        const label = _sparkLabel(v, unit);
        return `<rect x="${Math.max(0, x)}" y="0" width="${rw}" height="${h}" fill="transparent"><title>${days[i]}: ${label}</title></rect>`;
    }).join('');
    return `<svg class="sparkline-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
        <defs><linearGradient id="sg-${color.replace('#','')}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${color}" stop-opacity="0.4"/>
            <stop offset="100%" stop-color="${color}" stop-opacity="0.05"/>
        </linearGradient></defs>
        <polygon points="${areaPoints}" fill="url(#sg-${color.replace('#','')})" />
        <polyline points="${points}" fill="none" stroke="${color}" stroke-width="1.5" stroke-linejoin="round" />
        ${hoverRects}
    </svg>`;
}

// Small bars (jobs per hour, integrity checks): `ok` in the card's colour, `failed` stacked on top in red.
function buildSparkBars(items, color, title) {
    if (!items || !items.length) return '';
    // the gap shrinks with the count and no bar is widened past its share: a 1-unit floor
    // pushed the newest bars out of the 200-unit box from about 100 of them
    const w = 200, h = 50, n = items.length, gap = n > 100 ? 0 : n > 30 ? 1 : 2;
    const bw = (w - gap * (n - 1)) / n;
    const max = Math.max(...items.map(x => (x.ok || 0) + (x.failed || 0)), 1);
    return `<svg class="sparkline-svg spark-bars" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">` + items.map((x, i) => {
        const ok = x.ok || 0, bad = x.failed || 0, x0 = (i * (bw + gap)).toFixed(2);
        const hOk = ok / max * h * 0.9, hBad = bad / max * h * 0.9;
        const base = (ok + bad) ? '' : `<rect x="${x0}" y="${h - 1}" width="${bw.toFixed(2)}" height="1" fill="${color}" opacity="0.35"/>`;
        return `<g><title>${esc(title(x))}</title>${base}`
            + (ok ? `<rect x="${x0}" y="${(h - hOk).toFixed(1)}" width="${bw.toFixed(2)}" height="${hOk.toFixed(1)}" fill="${color}" opacity="0.75"/>` : '')
            + (bad ? `<rect x="${x0}" y="${(h - hOk - hBad).toFixed(1)}" width="${bw.toFixed(2)}" height="${hBad.toFixed(1)}" fill="#e53935"/>` : '')
            + `<rect x="${x0}" y="0" width="${bw.toFixed(2)}" height="${h}" fill="transparent"/></g>`;
    }).join('') + '</svg>';
}

function _putSpark(id, svg) {
    const card = document.getElementById(id);
    if (!card) return;
    card.querySelectorAll('.sparkline-svg').forEach(e => e.remove());   // a reload must not stack a second one
    if (svg) card.insertAdjacentHTML('beforeend', svg);
}

// "12/02 03:27" in local time from a stored UTC time (naive or Z): fits one line on a card
function _shortDT(ts) {
    const d = new Date(/Z$|[+-]\d\d:?\d\d$/.test(ts) ? ts : String(ts).replace(' ', 'T') + 'Z');
    if (isNaN(d)) return String(ts || '');
    const p = n => String(n).padStart(2, '0');
    return `${p(d.getMonth() + 1)}/${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

// "3 h ago" from a stored UTC time (naive or Z)
function _agoText(ts) {
    if (!ts) return '';
    const d = new Date(/Z$|[+-]\d\d:?\d\d$/.test(ts) ? ts : ts.replace(' ', 'T') + 'Z');
    const m = Math.max(0, Math.round((Date.now() - d.getTime()) / 60000));
    if (m < 60) return t('dash_ago_m').replace('{n}', m);
    if (m < 48 * 60) return t('dash_ago_h').replace('{n}', Math.round(m / 60));
    return t('dash_ago_d').replace('{n}', Math.round(m / 1440));
}

// The four health cards (1.39): newest archive and the last export run, compression ratio,
// jobs of the last 24 h (failures in red), the last integrity check and archives it found bad.
function renderHealthCards(h, s) {
    const set = (id, html, cls) => { const el = document.getElementById(id); if (el) { el.innerHTML = html; if (cls !== undefined) el.className = el.className.replace(/\s*is-(bad|ok|warn)/g, '') + (cls ? ' ' + cls : ''); } };
    const le = h.last_export;
    set('stat-last-export', esc(h.newest_archive_at ? _agoText(h.newest_archive_at) : t('dash_none')));
    // one line on the card: a short local time; the full time is the tooltip
    const leAt = le ? (le.completed_at || le.started_at) : '';
    const leSub = le ? t('dash_last_run').replace('{s}', t('dash_st_' + (le.status || 'unknown')) || le.status)
        .replace('{t}', leAt ? _shortDT(leAt) : '—') : t('dash_none');
    set('stat-last-export-sub', esc(leSub), le && le.status === 'failed' ? 'is-bad' : '');
    const leEl = document.getElementById('stat-last-export-sub');
    if (leEl) leEl.title = le && leAt ? t('dash_last_run').replace('{s}', t('dash_st_' + (le.status || 'unknown')) || le.status).replace('{t}', formatDT(leAt)) : '';
    const orig = Number(s.total_original_bytes || 0), comp = Number(s.total_bytes || 0);
    set('stat-ratio', comp > 0 && orig > 0 ? esc((orig / comp).toFixed(1) + ' : 1') : '--');
    set('stat-ratio-sub', comp > 0 && orig > 0 ? esc(t('dash_ratio_sub').replace('{a}', formatBytes(orig)).replace('{b}', formatBytes(comp))
        .replace('{p}', (comp / orig * 100).toFixed(1))) : '');
    const j = h.jobs_24h || {};
    const failed = Number(j.failed || 0), ok = Number(j.completed || 0), run = Number(j.running || 0);
    set('stat-jobs24', `${esc(formatNumber(ok))}${failed ? ` <span class="stat-bad">/ ${esc(formatNumber(failed))}</span>` : ''}`);
    set('stat-jobs24-sub', esc(t('dash_jobs24_sub').replace('{ok}', formatNumber(ok)).replace('{f}', formatNumber(failed)).replace('{r}', formatNumber(run))),
        failed ? 'is-bad' : '');
    const v = h.last_verify, bad = h.bad_archives || {};
    const nbad = Number(bad.corrupted || 0) + Number(bad.missing || 0) + Number(bad.tampered || 0);
    set('stat-verify', v ? esc(_agoText(v.completed_at)) : esc(t('dash_none')));
    set('stat-verify-sub', nbad ? esc(t('dash_verify_bad').replace('{c}', formatNumber(bad.corrupted || 0)).replace('{m}', formatNumber(bad.missing || 0))
        .replace('{t}', formatNumber(bad.tampered || 0))) : esc(v ? t('dash_verify_ok') : t('dash_verify_never')), nbad ? 'is-bad' : '');
}

async function loadDashboard() {
    try {
        const status = await fetchJSON(`${API}/status`);
        _dashUnread = status.archive_stats ? null : status;
        if (_dashUnread) throw new Error(status.error || 'no archive statistics');
        const s = status.archive_stats;
        setStatValue(document.getElementById('stat-total'), formatNumber(s.total));
        setStatValue(document.getElementById('stat-messages'), formatNumber(s.total_messages));
        setStatValue(document.getElementById('stat-original'), formatBytes(s.total_original_bytes || 0));
        setStatValue(document.getElementById('stat-size'), formatBytes(s.total_bytes || 0));
        setStatValue(document.getElementById('stat-disk'), formatMB(status.storage_stats.available_mb || 0));

        // Days that hold an archive (host local dates), the range they span and
        // the days in between with none. The span alone overstates it: one
        // stray old archive stretches it by months.
        const ad = status.archive_days || {};
        setStatValue(document.getElementById('stat-days'),
            (t('archive_days_value') || '{n} days').replace('{n}', formatNumber(ad.days || 0)));
        const dr = document.getElementById('stat-days-range');
        if (dr) {
            // records whose sender had a wrong clock or year: counted apart, or a year of days reads as missing
            const ahead = ad.future_days > 0
                ? `<br><span class="days-missing" title="${esc(t('archive_days_future_tip').replace('{t}', ad.future_last))}">${esc(t('archive_days_future').replace('{n}', formatNumber(ad.future_days)))}</span>` : '';
            if (!ad.days) {
                dr.innerHTML = esc(t('archive_days_none')) + ahead;
            } else {
                const span = (a, b) => t('archive_days_range').replace('{a}', a).replace('{b}', b);
                const range = span(ad.first_day, ad.last_day);
                if (ad.missing_days > 0) {
                    const gaps = (ad.missing_ranges || []).map(r => r[0] === r[1] ? r[0] : span(r[0], r[1]));
                    if ((ad.missing_ranges_total || 0) > gaps.length) gaps.push('…');
                    const miss = t('archive_days_missing').replace('{n}', formatNumber(ad.missing_days));
                    dr.innerHTML = `${esc(range)}<br><span class="days-missing" title="${esc(t('archive_days_missing_tip') + '\n' + gaps.join('\n'))}">${esc(miss)}</span>${ahead}`;
                } else {
                    dr.innerHTML = esc(range) + ahead;
                }
            }
        }

        // Projected remaining archive retention (compressed footprint per month
        // of log × free disk). Muted normally; red when below the alert months.
        const rel = document.getElementById('stat-disk-retention');
        if (rel) {
            const re = status.retention_estimate;
            const alertM = status.disk_alert_months || 0;
            if (re && re.available) {
                const m = re.remaining_months;
                const low = alertM > 0 && m < alertM;
                const txt = t('disk_retention_est').replace('{m}', formatNumber(m));
                rel.innerHTML = low ? `<span class="low">⚠ ${txt}</span>` : txt;
            } else {
                rel.textContent = t('disk_retention_wait');
            }
        }

        renderHealthCards(status.health || {}, s);

        // Sparklines
        const sp = status.sparkline || {};
        const cardArchives = document.getElementById('card-archives');
        const cardMessages = document.getElementById('card-messages');
        const cardSize = document.getElementById('card-size');
        const cardOriginal = document.getElementById('card-original');
        if (cardArchives) cardArchives.insertAdjacentHTML('beforeend', buildSparkSVG(sp.archives, '#6c63ff', 'number'));
        if (cardMessages) cardMessages.insertAdjacentHTML('beforeend', buildSparkSVG(sp.messages, '#4caf50', 'number'));
        if (cardOriginal) cardOriginal.insertAdjacentHTML('beforeend', buildSparkSVG(sp.original_bytes, '#29b6f6', 'bytes'));
        if (cardSize) cardSize.insertAdjacentHTML('beforeend', buildSparkSVG(sp.bytes, '#ff9800', 'bytes'));
        // the health cards (1.39): free disk per day, export minutes per day, ratio of each day's
        // archives, jobs per hour (failures red), the last integrity checks (failed runs red)
        const tr = status.trends || {};
        _putSpark('card-disk', buildSparkSVG(tr.disk, '#26a69a', 'mb', true));
        _putSpark('card-last-export', buildSparkSVG(tr.export_minutes, '#7e57c2', 'min'));
        const comp = {}; (sp.bytes || []).forEach(d => { comp[d.day] = d.count; });
        const ratio = (sp.original_bytes || []).filter(d => comp[d.day] > 0 && d.count > 0)
            .map(d => ({day: d.day, count: d.count / comp[d.day]}));
        _putSpark('card-ratio', buildSparkSVG(ratio, '#ec407a', 'ratio', true));
        _putSpark('card-jobs24', buildSparkBars(tr.jobs_hourly, '#43a047', x =>
            t('dash_spark_jobs').replace('{t}', formatDT(x.hour).slice(0, 16)).replace('{ok}', formatNumber(x.ok)).replace('{f}', formatNumber(x.failed))));
        _putSpark('card-verify', buildSparkBars((tr.verify_runs || []).map(x => ({at: x.at, ok: x.failed ? 0 : x.count, failed: x.failed ? Math.max(x.count, 1) : 0, n: x.count})),
            '#5c6bc0', x => t('dash_spark_verify').replace('{t}', formatDT(x.at)).replace('{n}', formatNumber(x.n))
                + (x.failed ? ' · ' + t('dash_st_failed') : '')));
    } catch (e) {
        console.warn('dashboard figures unavailable', e);       // shown by loadArchiveAlerts
    }

    loadArchiveAlerts();

    // ---- Hardware sizing advice (computed from this box's real readings) ----
    // One row per resource (what this host has / what it needs / enough or not),
    // then only the actions; paragraphs were hard to read.
    try {
        const sz = await fetchJSON(`${API}/sizing`);
        const sec = document.getElementById('sizing-section');
        const el = document.getElementById('sizing-info');
        if (sec && el && sz && sz.recommended) {
            el.innerHTML = renderSizingCard(sz);
            // The card starts with class is-hidden (CSS display:none); clearing an
            // inline style never showed it.
            sec.classList.remove('is-hidden');
            try {
                const ah = await fetchJSON(`${API}/servers/api-heap`);
                if (ah && ah.available && ah.heap_bound && ah.api_in_use) {
                    sizingAddAction(el, apiHeapText(ah));
                }
            } catch (e) { /* advisory */ }
        }
    } catch (e) { /* sizing is advisory — never block the dashboard */ }

    const _stb0 = document.querySelector('#servers-table tbody');
    if (_stb0) _stb0.innerHTML = `<tr><td colspan="5" class="text-center text-muted"><span class="spinner-text">${t('loading')}...</span></td></tr>`;
    try {
        const servers = await fetchJSON(`${API}/servers`);
        if (rowsUnread('#servers-table', servers)) throw new Error(servers.error || 'no server list');
        // Detect Data Node — set global flag for export/import mode warnings.
        // A Data Node server that jt-glogarch holds a certificate for (beta)
        // does NOT lock OpenSearch Direct / Bulk any more.
        window._hasDataNode = (servers.items || []).some(s => s.has_datanode && !s.datanode_access);
        // Store default server name for schedule table display
        if (servers.items && servers.items.length > 0) {
            window._defaultServerName = servers.items[0].name;
        }
        const tbody = document.querySelector('#servers-table tbody');
        tbody.innerHTML = servers.items.map((s, i) => `
            <tr>
                <td>${esc(s.name)}</td>
                <td>${esc(s.url)}</td>
                <td>${s.connected ? statusBadge('completed') : statusBadge('failed')}</td>
                <td>${s.version || '-'}${s.has_datanode ? ' <span class="u031">(Data Node' + (s.datanode_access ? ' · ' + esc(t('datanode_access_short')) : '') + ')</span>' : ''}</td>
                <td><button class="btn-sm btn-secondary" data-act="testGraylogServer" data-args="${esc(JSON.stringify([s.name, i]))}">${icon('refresh', 14)} ${t('btn_test_connection')}</button></td>
            </tr>
            <tr class="srv-result-row hidden" id="srv-result-row-${i}"><td colspan="5"><div id="srv-result-${i}" class="test-result-line"></div></td></tr>
        `).join('');
    } catch (e) {
        rowsUnread('#servers-table', {error: e.message});
        console.warn('server list unavailable', e);
    }

    await loadRecentJobs();
}

// Dashboard "Recent Jobs" — its own loader so it can refresh on a timer
// without re-running the whole dashboard (servers, stats, sizing).
async function loadRecentJobs() {
    try {
        const jobs = await fetchJSON(`${API}/jobs?limit=5`);
        const tbody = document.querySelector('#recent-jobs-table tbody');
        if (!tbody || rowsUnread('#recent-jobs-table', jobs)) return;
        tbody.innerHTML = jobs.items.map(j => {
            const srcParts = (j.source || '').split(':');
            const st = srcParts[0] || '', sm = srcParts[1] || '';
            let badges = '';
            if (st === 'scheduled') badges += '<span class="job-badge job-badge-sched">' + t('job_scheduled') + '</span> ';
            else if (st === 'manual') badges += '<span class="job-badge job-badge-manual">' + t('job_manual') + '</span> ';
            if (sm === 'api') badges += '<span class="job-badge u002">API</span>';
            else if (sm === 'opensearch') badges += '<span class="job-badge u001">OS</span>';
            else if (st && !sm) badges += '<span class="job-badge u002">API</span>';
            const isDim = j.status === 'completed' && j.messages_done === 0 && !j.error_message;
            return `
            <tr class="${isDim ? 'job-row-dim' : ''}">
                <td title="${j.id}">${j.id.substring(0, 8)}</td>
                <td>${esc(jobTypeName(j.job_type))} ${badges}</td>
                <td>${statusBadge(j.status, j.error_message)}</td>
                <td>${j.progress_pct.toFixed(0)}%</td>
                <td class="u147">${isDim ? '<span class="u024">' + t('job_no_new_data') + '</span>' : formatRecords(j.messages_done, j.messages_total, j.job_type)}</td>
                <td>${formatDT(j.started_at)}</td>
                <td>${formatElapsed(j.started_at, j.completed_at)}</td>
            </tr>`;
        }).join('');
    } catch (e) {
        console.error('Failed to load jobs:', e);
    }
}

// ---- OpenSearch ----
async function loadOpenSearchStatus() {
    try {
        const el = document.getElementById('opensearch-info');
        if (!el) return;
        let servers = [];
        try { servers = (await fetchJSON(`${API}/servers`)).items || []; } catch (_) {}
        // Per-server view: show EACH Graylog server's resolved OpenSearch cluster
        // (its own per-server block, or the global fallback). A multi-cluster setup
        // used to hide every server except the global one — making users think the
        // others were on API mode.
        if (Array.isArray(servers) && servers.length) {
            const rows = [];
            for (const s of servers) {
                let data = null;
                try { data = await fetchJSON(`${API}/opensearch/status?server=${encodeURIComponent(s.name)}`); } catch (_) {}
                rows.push(renderOsServerRow(s.name, data));
            }
            el.innerHTML = rows.join('');
            return;
        }
        // Fallback (no server list): single global status.
        const data = await fetchJSON(`${API}/opensearch/status`);
        el.innerHTML = data.configured ? renderOsServerRow(null, data)
            : `<tr><td colspan="4"><span class="u030">${t('opensearch_not_configured')}</span> <span class="text-muted">${t('opensearch_optional_note')}</span></td></tr>`;
    } catch (e) {}
}

function renderOsServerRow(serverName, data) {
    const name = esc(serverName || t('settings_global_os'));
    if (!data || !data.configured) {
        return `<tr><td>${name}</td><td colspan="3"><span class="u030">${t('opensearch_not_configured')}</span></td></tr>`;
    }
    let src = '';
    if (serverName) {
        src = data.source === 'per-server'
            ? ` <span class="os-src os-src-own" title="${t('os_src_perserver_hint')}">${t('os_src_perserver')}</span>`
            : ` <span class="os-src os-src-global" title="${t('os_src_global_hint')}">${t('os_src_global')}</span>`;
    }
    const multi = data.hosts.length > 1;
    const hosts = data.hosts.map((h, i) => {
        // "Node 1" marks the first failover node WITHIN this cluster (only shown
        // when a cluster actually has >1 node) — not a "primary cluster".
        const badge = (multi && i === 0)
            ? ` <span class="u075" title="${t('os_primary_hint')}">&#9679; ${t('os_primary')}</span>` : '';
        const sv = serverName || '';
        return `<span class="host-label" data-server="${esc(sv)}" data-idx="${i}" data-count="${data.hosts.length}" oncontextmenu="showHostMenu(event)" title="${t('os_right_click')}">${icon('server')} ${esc(h)}${badge}</span>`;
    }).join(' ');
    // Per-server test button (tests THIS server's resolved OpenSearch cluster),
    // so two servers each get their own button like the Graylog table.
    const testBtn = `<button class="btn-sm btn-secondary" data-act="osTestServer" data-arg="${esc(serverName || '')}">${icon('refresh', 14)} ${t('btn_test_connection')}</button>`;
    return `<tr><td>${name}</td><td>${src}</td><td><span class="os-hosts">${hosts}</span></td><td>${testBtn}</td></tr>`;
}

// Test one server's whole OpenSearch cluster (server-aware endpoint resolves its
// per-server or global-fallback hosts). Empty server = the global config.
async function osTestServer(server) {
    const resultEl = document.getElementById('opensearch-result');
    const who = esc(server || t('settings_global_os'));
    if (resultEl) resultEl.innerHTML = `<span class="u022">${who} — ${t('btn_test_connection')}…</span>`;
    try {
        const data = await fetchJSON(`${API}/opensearch/test`, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(server ? {server} : {}),
        });
        if (!resultEl) return;
        if (data.connected) {
            resultEl.innerHTML = `<span class="status-completed">${t('test_connected')}</span> ${who} — ${esc(data.cluster_name || '')} ${esc(data.version || '')} — ${t('os_status')}: ${esc(data.status || '')} — ${t('os_nodes')}: ${esc(String(data.nodes || ''))}`;
        } else {
            resultEl.innerHTML = `<span class="status-failed">${t('test_failed')}</span> ${who} — ${esc(data.error || t('unknown_error'))}`;
        }
    } catch (e) {
        if (resultEl) resultEl.innerHTML = `<span class="status-failed">${t('test_error')}</span> ${esc(e.message)}`;
    }
}

function showHostMenu(e) {
    e.preventDefault();
    const elx = e.currentTarget;
    const server = (elx && elx.dataset.server) || '';
    const idx = parseInt((elx && elx.dataset.idx) || '0', 10);
    const count = parseInt((elx && elx.dataset.count) || '1', 10);
    // Remove existing menu
    const old = document.getElementById('host-context-menu');
    if (old) old.remove();

    const menu = document.createElement('div');
    menu.id = 'host-context-menu';
    menu.className = 'context-menu';
    menu.style.left = e.pageX + 'px';
    menu.style.top = e.pageY + 'px';

    let items = '';
    // Reordering only means something for a multi-node cluster's non-first node.
    if (count > 1 && idx > 0) {
        items += `<div class="context-menu-item" data-act="osSetPrimary" data-args="${esc(JSON.stringify([server, idx]))}">${icon('shield')} ${t('os_set_primary')}</div>`;
    }
    items += `<div class="context-menu-item" data-act="osTestSingle" data-args="${esc(JSON.stringify([server, idx]))}">${icon('refresh')} ${t('btn_test_connection')}</div>`;
    if (count > 1 && idx === 0) {
        items += `<div class="context-menu-item disabled">${icon('shield')} ${t('os_is_primary')}</div>`;
    }

    menu.innerHTML = items;
    document.body.appendChild(menu);

    // Close on click anywhere
    setTimeout(() => {
        document.addEventListener('click', function closeMenu() {
            menu.remove();
            document.removeEventListener('click', closeMenu);
        }, {once: true});
    }, 10);
}

async function osSetPrimary(server, idx) {
    try {
        await fetchJSON(`${API}/opensearch/reorder`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({server: server || null, from_index: idx, to_index: 0}),
        });
        loadOpenSearchStatus();
    } catch (e) {
        const el = document.getElementById('opensearch-result');
        if (el) el.innerHTML = `<span class="status-failed">${e.message}</span>`;
    }
}

async function osTestSingle(server, idx) {
    const resultEl = document.getElementById('opensearch-result');
    try {
        const q = server ? `?server=${encodeURIComponent(server)}` : '';
        const data = await fetchJSON(`${API}/opensearch/status${q}`);
        const host = data.hosts[idx];
        resultEl.innerHTML = `<span class="spinner-text">${esc(host)}...</span>`;
        const res = await fetchJSON(`${API}/opensearch/test`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({hosts: [host]}),
        });
        if (res.connected) {
            resultEl.innerHTML = `<span class="status-completed">${esc(host)} — Connected!</span> ${esc(res.version || '')}`;
        } else {
            resultEl.innerHTML = `<span class="status-failed">${esc(host)} — ${esc(res.error || 'Failed')}</span>`;
        }
    } catch (e) {
        resultEl.innerHTML = `<span class="status-failed">${e.message}</span>`;
    }
}

async function testOpenSearch() {
    const resultEl = document.getElementById('opensearch-result');
    resultEl.innerHTML = '<span class="u022">Testing...</span>';
    try {
        const data = await fetchJSON(`${API}/opensearch/test`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: '{}',
        });
        if (data.connected) {
            resultEl.innerHTML = `<span class="status-completed">${t('test_connected')}</span> ${esc(data.cluster_name || '')} — ${esc(data.version || '')} — ${t('os_status')}: ${esc(data.status || '')} — ${t('os_nodes')}: ${esc(String(data.nodes || ''))}`;
        } else {
            resultEl.innerHTML = `<span class="status-failed">${t('test_failed')}</span> ${esc(data.error || t('unknown_error'))}`;
        }
    } catch (e) {
        resultEl.innerHTML = `<span class="status-failed">${t('test_error')}</span> ${esc(e.message)}`;
    }
}

// ---- Dashboard warnings: archiving blocked by the disk, nobody hearing alerts, Graylog
// about to delete logs that were never archived (GET /api/archive-alerts; advisory) ----
function _alertDate(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return iso || '';
    const p = n => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function renderArchiveAlerts(a) {
    const box = (level, title, body, link) => `<div class="archive-alert archive-alert-${level}">
        <span class="archive-alert-icon">${icon('warning', 18)}</span>
        <div><div class="archive-alert-title">${esc(title)}</div><div class="archive-alert-body">${esc(body)}</div>${link || ''}</div></div>`;
    const out = [];
    const sp = getLang() === 'en' ? ' ' : '';     // no space after a full-width full stop
    const d = a.disk || {};
    if (d.blocked) {
        out.push(box('danger', t('arch_alert_blocked_title'), t('arch_alert_blocked_body')
            .replace('{free}', formatMB(d.free_mb || 0)).replace('{min}', formatMB(d.min_mb || 0))));
    }
    for (const h of (a.horizons || [])) {
        const lag = h.lag_hours >= 48 ? t('arch_alert_days').replace('{n}', formatNumber(Math.floor(h.lag_hours / 24)))
                                       : t('arch_alert_hours').replace('{n}', formatNumber(Math.round(h.lag_hours)));
        const base = t('arch_alert_behind').replace('{server}', h.server).replace('{to}', _alertDate(h.archived_to)).replace('{lag}', lag);
        if (h.lost_from) {
            out.push(box('danger', t('arch_alert_lost_title'), base + sp + t('arch_alert_lost_body')
                .replace('{set}', h.title).replace('{from}', _alertDate(h.lost_from)).replace('{to}', _alertDate(h.lost_to))));
        } else {
            const n = Math.max(0, Math.floor(h.days_left));
            out.push(box(n <= 7 ? 'danger' : 'warn', t('arch_alert_horizon_title').replace('{n}', formatNumber(n)),
                base + sp + t('arch_alert_horizon_body').replace('{set}', h.title)
                    .replace('{span}', formatNumber(Math.round(h.span_days))).replace('{n}', formatNumber(n))));
        }
    }
    if (a.unheard) {
        const r = a.receivers || {};
        out.push(box('warn', t('arch_alert_unheard_title'),
            t((r.channels || []).length ? 'arch_alert_unheard_off' : 'arch_alert_unheard_none'),
            `<a class="archive-alert-link" href="/notify-settings">${icon('bell', 14)} ${esc(t('arch_alert_unheard_link'))}</a>`));
    }
    return out.join('');
}

let _dashUnread = null;         // the answer of /status when it held no figures
async function loadArchiveAlerts() {
    const el = document.getElementById('archive-alerts');
    if (!el) return;
    try {
        const d = await fetchJSON(`${API}/archive-alerts`);
        // no warning and "the warnings could not be read" must not look the same
        const bad = d && d.error ? d : _dashUnread;
        el.innerHTML = (bad ? `<div class="pk-err mb15">${unreadText(bad)}</div>` : '') + (d && d.error ? '' : renderArchiveAlerts(d));
    } catch (e) {
        const why = unreadText({error: e.message});          // escaped there
        el.innerHTML = `<div class="pk-err mb15">${why}</div>`;
        console.warn('archive alerts unavailable', e);
    }
}

// Channel logos: the notification settings headings and the dashboard's channel list
const CHANNEL_LOGOS = {
    tg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="#229ED9"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm4.64 6.8c-.15 1.58-.8 5.42-1.13 7.19-.14.75-.42 1-.68 1.03-.58.05-1.02-.38-1.58-.75-.88-.58-1.38-.94-2.23-1.5-.99-.65-.35-1.01.22-1.59.15-.15 2.71-2.48 2.76-2.69a.2.2 0 00-.05-.18c-.06-.05-.14-.03-.21-.02-.09.02-1.49.95-4.22 2.79-.4.27-.76.41-1.08.4-.36-.01-1.04-.2-1.55-.37-.63-.2-1.12-.31-1.08-.66.02-.18.27-.36.74-.55 2.92-1.27 4.86-2.11 5.83-2.51 2.78-1.16 3.35-1.36 3.73-1.36.08 0 .27.02.39.12.1.08.13.19.14.27-.01.06.01.24 0 .38z"/></svg>',
    discord: '<svg width="20" height="20" viewBox="0 0 24 24" fill="#5865F2"><path d="M20.317 4.37a19.8 19.8 0 00-4.885-1.515.07.07 0 00-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 00-5.487 0 12.64 12.64 0 00-.617-1.25.077.077 0 00-.079-.037A19.74 19.74 0 003.677 4.37a.07.07 0 00-.032.027C.533 9.046-.32 13.58.099 18.057a.08.08 0 00.031.057 19.9 19.9 0 005.993 3.03.08.08 0 00.084-.028c.462-.63.874-1.295 1.226-1.994a.076.076 0 00-.041-.106 13.1 13.1 0 01-1.872-.892.077.077 0 01-.008-.128 10 10 0 00.372-.292.074.074 0 01.077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 01.078.01c.12.098.246.198.373.292a.077.077 0 01-.006.127 12.3 12.3 0 01-1.873.892.077.077 0 00-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 00.084.028 19.84 19.84 0 006.002-3.03.077.077 0 00.032-.054c.5-5.177-.838-9.674-3.549-13.66a.06.06 0 00-.031-.03zM8.02 15.33c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.095 2.157 2.42 0 1.333-.956 2.418-2.157 2.418zm7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.095 2.157 2.42 0 1.333-.946 2.418-2.157 2.418z"/></svg>',
    slack: '<svg width="20" height="20" viewBox="0 0 24 24"><path fill="#E01E5A" d="M5.042 15.165a2.528 2.528 0 01-2.52 2.523A2.528 2.528 0 010 15.165a2.527 2.527 0 012.522-2.52h2.52v2.52zm1.271 0a2.527 2.527 0 012.521-2.52 2.527 2.527 0 012.521 2.52v6.313A2.528 2.528 0 018.834 24a2.528 2.528 0 01-2.521-2.522v-6.313z"/><path fill="#36C5F0" d="M8.834 5.042a2.528 2.528 0 01-2.521-2.52A2.528 2.528 0 018.834 0a2.528 2.528 0 012.521 2.522v2.52H8.834zm0 1.271a2.528 2.528 0 012.521 2.521 2.528 2.528 0 01-2.521 2.521H2.522A2.528 2.528 0 010 8.834a2.528 2.528 0 012.522-2.521h6.312z"/><path fill="#2EB67D" d="M18.956 8.834a2.528 2.528 0 012.522-2.521A2.528 2.528 0 0124 8.834a2.528 2.528 0 01-2.522 2.521h-2.522V8.834zm-1.27 0a2.528 2.528 0 01-2.523 2.521 2.527 2.527 0 01-2.52-2.521V2.522A2.527 2.527 0 0115.163 0a2.528 2.528 0 012.523 2.522v6.312z"/><path fill="#ECB22E" d="M15.163 18.956a2.528 2.528 0 012.523 2.522A2.528 2.528 0 0115.163 24a2.527 2.527 0 01-2.52-2.522v-2.522h2.52zm0-1.27a2.527 2.527 0 01-2.52-2.523 2.527 2.527 0 012.52-2.52h6.315A2.528 2.528 0 0124 15.163a2.528 2.528 0 01-2.522 2.523h-6.315z"/></svg>',
    teams: '<svg width="20" height="20" viewBox="0 0 24 24" fill="#6264A7"><path d="M20.625 8.5h-3.75c-.69 0-1.25.56-1.25 1.25v5c0 .69.56 1.25 1.25 1.25h2.5v2.5c0 .414.336.75.75.75s.75-.336.75-.75V9.75c0-.69-.56-1.25-1.25-1.25zM19.5 7a1.5 1.5 0 100-3 1.5 1.5 0 000 3zM14.5 6.5h-9C4.672 6.5 4 7.172 4 8v8c0 .828.672 1.5 1.5 1.5H9v3.25c0 .414.336.75.75.75s.75-.336.75-.75V17.5h4c.828 0 1.5-.672 1.5-1.5V8c0-.828-.672-1.5-1.5-1.5zM10 5a2 2 0 100-4 2 2 0 000 4z"/></svg>',
    nc: '<svg width="20" height="20" viewBox="0 0 24 24" fill="#0082C9"><path d="M12 2C6.477 2 2 6.477 2 12s4.477 10 10 10 10-4.477 10-10S17.523 2 12 2zm-1.5 14.5L7 13l1.414-1.414L10.5 13.672l5.086-5.086L17 10l-6.5 6.5z"/></svg>',
    zulip: '<svg width="20" height="20" viewBox="0 0 24 24"><circle cx="12" cy="12" r="11" fill="#6492FE"/><path d="M7 7.5h10l-6.6 7.2H17v1.8H7l6.6-7.2H7z" fill="#fff"/></svg>',
    email: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M7 9l5 3.5L17 9"/><path d="M2 17V7c0-1.1.9-2 2-2h16c1.1 0 2 .9 2 2v10c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2z"/></svg>',
};
// /api/notify/status channel name -> [logo key, display name]
const CHANNEL_LABELS = {
    telegram: ['tg', 'Telegram'], discord: ['discord', 'Discord'], slack: ['slack', 'Slack'],
    teams: ['teams', 'Microsoft Teams'], nextcloud_talk: ['nc', 'Nextcloud Talk'], zulip: ['zulip', 'Zulip'],
    webhook: ['', ''], email: ['email', 'Email'],
};

function channelChip(name) {
    const [key, label] = CHANNEL_LABELS[name] || ['', name];
    const logo = key ? CHANNEL_LOGOS[key] : icon('link', 16);
    const text = name === 'webhook' ? t('notify_webhook') : (label || name);
    return `<span class="notify-ch">${logo}<span>${esc(text)}</span></span>`;
}

// ---- Notifications ----
async function loadNotifyStatus() {
    try {
        const data = await fetchJSON(`${API}/notify/status`);
        const el = document.getElementById('notify-info');
        const btn = document.querySelector('#notify-card .btn-secondary');
        if (!el) return;
        if (!Array.isArray(data.channels)) { el.innerHTML = `<span class="u018">${unreadText(data)}</span>`; return; }
        if (data.channels.length > 0) {
            el.innerHTML = `<span class="notify-ch-label">${t('enabled_channels')}${getLang() === 'en' ? ':' : '：'}</span> ${data.channels.map(c => channelChip(c.name)).join('')}`;
            if (btn) { btn.disabled = false; btn.style.opacity = '1'; }
        } else {
            el.innerHTML = `<span class="u030">${t('no_channels')}</span>`;
            if (btn) { btn.disabled = true; btn.style.opacity = '0.4'; btn.style.cursor = 'not-allowed'; }
        }
    } catch (e) {}
}

async function testNotify() {
    const el = document.getElementById('notify-result');
    el.innerHTML = '<span class="u022">Sending...</span>';
    try {
        const data = await fetchJSON(`${API}/notify/test`, {method: 'POST'});
        if (data.results && data.results.length > 0) {
            const lines = data.results.map(r =>
                `${esc(r.channel)}: ${r.success ? '<span class="status-completed">' + t('notify_sent') + '</span>' : '<span class="status-failed">' + esc(r.error || 'Failed') + '</span>'}`
            );
            el.innerHTML = lines.join('<br>');
        } else {
            el.innerHTML = `<span class="u030">${t('notify_no_channels')}</span>`;
        }
    } catch (e) {
        el.innerHTML = `<span class="status-failed">${e.message}</span>`;
    }
}

// ---- Archives ----
let archivePage = 1;
let archiveSort = 'time_from';
let archiveOrder = 'desc';

async function loadArchives(page) {
    archivePage = page || 1;
    const tbody = document.querySelector('#archives-table tbody');
    if (tbody) tbody.innerHTML = `<tr><td class="u144" colspan="20"><span class="spinner-text">${t('loading')}...</span></td></tr>`;
    try { await _loadArchivesInner(page); } catch(e) {
        if (tbody) tbody.innerHTML = `<tr><td class="u140" colspan="20">${t('load_failed')}</td></tr>`;
    }
}
async function _loadArchivesInner(page) {
    archivePage = page || 1;
    const params = new URLSearchParams({page: archivePage, page_size: 50, sort: archiveSort, order: archiveOrder});
    const server = document.getElementById('filter-server')?.value;
    const stream = document.getElementById('filter-stream')?.value;
    const fromRaw = document.getElementById('filter-from')?.value;
    const toRaw = document.getElementById('filter-to')?.value;
    // Convert local datetime-local to UTC ISO string for API
    const localToUTC = (v) => { if (!v) return ''; const d = new Date(v); return d.toISOString().replace('.000Z', 'Z'); };
    const from = localToUTC(fromRaw);
    const to = localToUTC(toRaw);
    if (server) params.set('server', server);
    if (stream) params.set('stream', stream);
    if (from) params.set('time_from', from);
    if (to) params.set('time_to', to);

    // Remember the ACTIVE filter so "select all matching" can span every page
    // (and reset a cross-page selection when the filter itself changes).
    const newFilter = {server: server || '', stream: stream || '', time_from: from || '', time_to: to || ''};
    if (JSON.stringify(newFilter) !== JSON.stringify(_archiveFilter)) {
        _selectAllPages = false;
        _selectAllIds = null;
        const _sa = document.getElementById('archive-select-all'); if (_sa) _sa.checked = false;
    }
    _archiveFilter = newFilter;

    const data = await fetchJSON(`${API}/archives?${params}`);
    if (!Array.isArray(data.items)) {
        document.querySelector('#archives-table tbody').innerHTML = '';
        rowsUnread('#archives-table', data);
        return;
    }
    _archiveTotal = data.total || 0;
    // Load stream names for display
    if (!window._streamNames) {
        try {
            const sd = await fetchJSON(`${API}/streams`);
            window._streamNames = {};
            (sd.items || []).forEach(s => { window._streamNames[s.id] = s.title; });
        } catch(e) { window._streamNames = {}; }
    }
    const _sn = window._streamNames || {};
    const tbody = document.querySelector('#archives-table tbody');
    tbody.innerHTML = data.items.map(a => `
        <tr>
            <td><input type="checkbox" class="archive-check" value="${a.id}" data-act-change="onArchiveCheckChange"></td>
            <td class="col-id">${a.id}</td>
            <td class="col-server">${esc(a.server_name)}</td>
            <td class="col-stream">${esc(a.stream_id && a.stream_id.match(/^[a-z]+_\d+$/) ? a.stream_id : (_sn[a.stream_id] || a.stream_name || (a.stream_id ? a.stream_id.substring(0,8) + '...' : 'all')))}</td>
            <td class="col-from">${formatDT(a.time_from)}</td>
            <td class="col-to">${formatDT(a.time_to)}</td>
            <td class="col-records u147">${formatNumber(a.message_count)}</td>
            <td class="col-compressed u147">${formatBytes(a.file_size_bytes)}</td>
            <td class="col-original u147">${a.original_size_bytes ? formatBytes(a.original_size_bytes) : '~' + formatBytes(a.file_size_bytes * 8)}</td>
            <td class="col-status">${statusBadge(a.status)}</td>
            <td class="col-filename u087">${esc((a.file_path || '').split('/').pop())}</td>
            <td class="col-actions u149">
                <button class="btn-sm btn-primary" data-act="importSingle" data-args="[${a.id}]" data-i18n="btn_import">Import</button>
                <button class="btn-sm btn-danger" data-act="deleteArchive" data-args="[${a.id}]" data-i18n="btn_delete">Delete</button>
            </td>
        </tr>
    `).join('');
    applyI18n();
    applyColumnSettings();
    initTableSort();

    // Flash effect to indicate filter/load completed
    const table = document.getElementById('archives-table');
    if (table) {
        table.classList.remove('flash-loaded');
        // Force reflow to restart animation
        void table.offsetWidth;
        table.classList.add('flash-loaded');
    }

    const totalPages = Math.ceil(data.total / data.page_size);
    const pag = document.getElementById('archives-pagination');
    if (pag && totalPages > 1) {
        const cur = archivePage;
        const pages = [];
        pages.push(1);
        if (cur > 3) pages.push('...');
        for (let i = Math.max(2, cur - 1); i <= Math.min(totalPages - 1, cur + 1); i++) pages.push(i);
        if (cur < totalPages - 2) pages.push('...');
        if (totalPages > 1) pages.push(totalPages);

        let html = `<button ${cur === 1 ? 'disabled' : ''} data-act="loadArchives" data-args="[${cur - 1}]">&laquo;</button>`;
        pages.forEach(p => {
            if (p === '...') { html += `<span class="u126">...</span>`; }
            else { html += `<button class="${p === cur ? 'active' : ''}" data-act="loadArchives" data-args="[${p}]">${p}</button>`; }
        });
        html += `<button ${cur === totalPages ? 'disabled' : ''} data-act="loadArchives" data-args="[${cur + 1}]">&raquo;</button>`;
        html += `<span class="u104">${data.total} ${t('nav_archives').toLowerCase()}</span>`;
        pag.innerHTML = html;
    } else if (pag) {
        pag.innerHTML = data.total ? `<span class="u024">${data.total} ${t('nav_archives').toLowerCase()}</span>` : '';
    }
}

function toggleColumnSettings() {
    const el = document.getElementById('column-settings');
    el.style.display = el.style.display === 'none' ? 'flex' : 'none';
}

function applyColumnSettings() {
    document.querySelectorAll('#column-settings input[data-col]').forEach(cb => {
        const cls = cb.getAttribute('data-col');
        const show = cb.checked;
        document.querySelectorAll('.' + cls).forEach(el => {
            el.style.display = show ? '' : 'none';
        });
    });
}

// Init column settings — bind change events and apply defaults
function initColumnSettings() {
    document.querySelectorAll('#column-settings input[data-col]').forEach(cb => {
        // Load saved preference
        const cls = cb.getAttribute('data-col');
        const saved = localStorage.getItem('col-' + cls);
        if (saved !== null) cb.checked = saved === '1';
        cb.addEventListener('change', () => {
            localStorage.setItem('col-' + cls, cb.checked ? '1' : '0');
            applyColumnSettings();
        });
    });
    applyColumnSettings();
}

let _selectAllPages = false;   // true = "all archives matching the current filter"
let _archiveFilter = {};       // the filter the current list was loaded with
let _archiveTotal = 0;         // total archives matching that filter (all pages)
let _selectAllIds = null;      // resolved COMPLETED ids when cross-page select is active

// Header checkbox: select/deselect the CURRENT page. A plain click no longer
// needs Shift — if more rows match the filter than are on this page, the
// batch bar offers a discoverable "select all N matching" link (Gmail-style).
function toggleArchiveSelectAll(evt) {
    const el = evt.target;
    _selectAllPages = false;   // a page-level toggle always clears cross-page mode
    document.querySelectorAll('.archive-check').forEach(cb => cb.checked = el.checked);
    onArchiveCheckChange();
}

// Cross-page: select every COMPLETED archive matching the active filter (all
// pages). Scoped to status=completed so batch import/delete never act on
// corrupted/missing/importing rows the user didn't intend. One request resolves
// the exact id set, which the count then reflects truthfully.
async function selectAllMatching() {
    const p = new URLSearchParams({status: 'completed'});
    if (_archiveFilter.server) p.set('server', _archiveFilter.server);
    if (_archiveFilter.stream) p.set('stream', _archiveFilter.stream);
    if (_archiveFilter.time_from) p.set('time_from', _archiveFilter.time_from);
    if (_archiveFilter.time_to) p.set('time_to', _archiveFilter.time_to);
    const count = document.getElementById('batch-count');
    if (count) count.innerHTML = `<span class="u022">${t('loading')}…</span>`;
    try {
        const data = await fetchJSON(`${API}/archives/ids?${p}`);
        _selectAllIds = data.ids || [];
    } catch (e) { _selectAllIds = []; }
    _selectAllPages = true;
    document.querySelectorAll('.archive-check').forEach(cb => cb.checked = true);
    const sa = document.getElementById('archive-select-all'); if (sa) sa.checked = true;
    onArchiveCheckChange();
}

function clearArchiveSelection() {
    _selectAllPages = false;
    _selectAllIds = null;
    document.querySelectorAll('.archive-check').forEach(cb => cb.checked = false);
    const sa = document.getElementById('archive-select-all'); if (sa) sa.checked = false;
    onArchiveCheckChange();
}

function onArchiveCheckChange() {
    const checked = document.querySelectorAll('.archive-check:checked');
    const actions = document.getElementById('batch-actions');
    const count = document.getElementById('batch-count');
    const show = checked.length > 0 || _selectAllPages;
    if (actions) actions.style.display = show ? 'flex' : 'none';
    if (count) {
        if (_selectAllPages) {
            // whole filtered set selected — show the real total + a clear link
            count.innerHTML =
                `<strong class="u030">${t('sel_all_matching_active').replace('{n}', formatNumber(_selectAllIds ? _selectAllIds.length : _archiveTotal))}</strong> · ` +
                `<a data-act="clearArchiveSelection" class="link-inline">${t('sel_clear')}</a>`;
        } else if (checked.length > 0 && _archiveTotal > checked.length) {
            // more rows match than are on this page — offer cross-page select
            count.innerHTML =
                `${checked.length} ${t('btn_selected')} · ` +
                `<a data-act="selectAllMatching" class="link-inline"><strong>${t('sel_all_matching_offer').replace('{n}', formatNumber(_archiveTotal))}</strong></a>`;
        } else {
            count.textContent = `${checked.length} ${t('btn_selected')}`;
        }
    }
    if (!checked.length && !_selectAllPages) {
        const sa = document.getElementById('archive-select-all'); if (sa) sa.checked = false;
    }
}

async function getSelectedArchiveIds() {
    // Cross-page selection returns the COMPLETED ids already resolved by
    // selectAllMatching() (scoped to the active filter) — no per-page walk, and
    // never the whole archive store or non-completed rows.
    if (_selectAllPages) return _selectAllIds || [];
    return Array.from(document.querySelectorAll('.archive-check:checked')).map(c => parseInt(c.value));
}

async function batchImport() {
    const selAll = _selectAllPages;
    const ids = await getSelectedArchiveIds();
    if (ids.length === 0) return;
    const openModal = (finalIds) => {
        _importArchiveId = null;
        const modal = document.getElementById('import-modal');
        document.getElementById('modal-import-result').innerHTML = '';
        modal.style.display = 'flex';
        window._batchImportIds = finalIds;
        applyI18n();
        _autofillImportModal();
        _applyImportDataNodeLock();
        setTimeout(estimateImportCapacity, 400);
    };
    // SAFETY NET for the recurring "全選 = only this page" incomplete-import
    // footgun: the user selected a subset while MORE archives match the current
    // filter. Force an explicit choice — import ALL matching (the usual intent)
    // or only the selected page — so a partial restore can never happen silently.
    if (!selAll && _archiveTotal > ids.length) {
        showChoice(`${icon('warning')} ${t('sel_partial_title')}`,
            t('sel_partial_msg').replace('{sel}', formatNumber(ids.length))
                                .replace('{total}', formatNumber(_archiveTotal)),
            [
                {label: t('sel_import_all').replace('{n}', formatNumber(_archiveTotal)), cls: 'btn-primary',
                 cb: async () => { await selectAllMatching(); openModal(_selectAllIds || ids); }},
                {label: t('sel_import_these').replace('{n}', formatNumber(ids.length)), cls: 'btn-secondary',
                 cb: () => openModal(ids)},
            ]);
        return;
    }
    // Cross-page / large selection: surface the real count first.
    if (selAll || ids.length > 100) {
        showConfirm(t('batch_import_confirm_title'),
            t('batch_import_confirm_msg').replace('{n}', formatNumber(ids.length)),
            () => openModal(ids));
    } else {
        openModal(ids);
    }
}

// Pre-fill the import dialog's target fields from the saved restore-target
// defaults (系統設定 → 匯入預設目標). Only fills empty fields so it never
// clobbers something the user already typed. Secrets come back masked; the
// import endpoint substitutes the real stored secret for a masked value.
// Data Node can't reach OpenSearch _bulk → disable Bulk import and force GELF.
async function _applyImportDataNodeLock() {
    let dn = window._hasDataNode;
    if (dn === undefined) {
        try { const s = await fetchJSON(`${API}/servers`); dn = (s.items || []).some(x => x.has_datanode && !x.datanode_access); window._hasDataNode = dn; }
        catch (e) { dn = false; }
    }
    const bulkRadio = document.querySelector('input[name="import-mode"][value="bulk"]');
    if (!bulkRadio) return;
    const bulkLabel = bulkRadio.closest('.mode-option');
    if (dn) {
        bulkRadio.disabled = true;
        if (bulkLabel) { bulkLabel.style.opacity = '0.5'; bulkLabel.title = t('datanode_warning'); }
        const gelfRadio = document.querySelector('input[name="import-mode"][value="gelf"]');
        if (gelfRadio && !gelfRadio.checked) gelfRadio.checked = true;
        onImportModeChange('gelf');
    } else {
        bulkRadio.disabled = false;
        if (bulkLabel) { bulkLabel.style.opacity = ''; bulkLabel.title = ''; }
    }
}

async function _autofillImportModal() {
    let c;
    try { c = await fetchJSON(`${API}/config/import-defaults`); } catch (e) { return; }
    if (!c || c.error) return;
    const setIf = (id, val) => {
        const el = document.getElementById(id);
        if (!el || val === undefined || val === null || val === '') return;
        if (!el.value) { el.value = val; if (el.dataset) el.dataset.userEdited = 'true'; }
    };
    setIf('modal-gelf-host', c.gelf_host);
    setIf('modal-gelf-port', c.gelf_port ? String(c.gelf_port) : '');
    const proto = document.getElementById('modal-gelf-protocol');
    if (proto && c.gelf_protocol && !proto.value) proto.value = c.gelf_protocol;
    setIf('modal-target-api-url', c.target_api_url);
    setIf('modal-target-api-user', c.target_api_username);
    if (c.has_token) setIf('modal-target-api-token', c.target_api_token);
    if (c.has_password) setIf('modal-target-api-pass', c.target_api_password);

    // The stored defaults often carry a GELF host but no API URL (only the GELF
    // side was ever configured). The API URL is REQUIRED, so derive it from the
    // host we just filled in — the same rule that applies when the operator
    // types the host by hand. Left as a suggestion (userEdited stays false) so
    // changing the host still updates it.
    const apiEl = document.getElementById('modal-target-api-url');
    const host = (document.getElementById('modal-gelf-host')?.value || '').trim();
    if (apiEl && !apiEl.value && host) {
        apiEl.value = `http://${host}:9000`;
        apiEl.dataset.userEdited = 'false';
    }
}

// Pre-import capacity estimate: does the target index set's rotation + retention
// hold this batch? Auto-computed when the dialog opens (silent if creds/target
// aren't ready yet). Warns BEFORE importing so the operator can raise
// max_number_of_indices instead of retention silently deleting the new data.
async function estimateImportCapacity() {
    const el = document.getElementById('import-capacity-estimate');
    if (!el) return;
    const ids = window._batchImportIds || (_importArchiveId ? [_importArchiveId] : []);
    const url = (document.getElementById('modal-target-api-url')?.value || '').trim();
    if (!ids.length || !url) { el.innerHTML = ''; return; }
    el.innerHTML = `<span class="u022">${t('cap_checking')}…</span>`;
    let r;
    try {
        r = await fetchJSON(`${API}/import/capacity-estimate`, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                archive_ids: ids,
                mode: document.querySelector('input[name="import-mode"]:checked')?.value || 'gelf',
                target_index_pattern: document.getElementById('modal-bulk-index-pattern')?.value?.trim() || 'jt_restored',
                target_api_url: url,
                target_api_token: document.getElementById('modal-target-api-token')?.value || '',
                target_api_username: document.getElementById('modal-target-api-user')?.value || '',
                target_api_password: document.getElementById('modal-target-api-pass')?.value || '',
            }),
        });
    } catch (e) { el.innerHTML = ''; return; }
    if (!r || r.error || r.pending) { el.innerHTML = ''; return; }   // silent — creds may not be ready
    window._lastEstimate = {ids: ids.slice().sort().join(','), total_messages: r.total_messages,
                            index_set_id: r.index_set_id, suggested: r.suggested_setting,
                            est_indices: r.estimated_indices};
    const gb = (r.total_bytes / 1e9).toFixed(2);
    const head = `${icon('db', 14)} ${t('cap_summary')
        .replace('{m}', formatNumber(r.total_messages))
        .replace('{gb}', gb)
        .replace('{n}', formatNumber(r.estimated_indices))}`;
    const lines = [`<div>${head}</div>`];
    // Capacity risk differs BY MODE: GELF mixes restored data into the LIVE
    // default set (over-capacity rotation deletes the oldest LIVE indices);
    // bulk is isolated in its own set but still consumes the same cluster disk.
    if (r.mode === 'bulk') {
        lines.push(`<div class="cap-warn cap-info">${r.bulk_new_set
            ? esc(t('cap_bulk_new').replace('{p}', r.index_pattern || 'jt_restored').replace('{cap}', formatNumber(r.max_indices || 30)))
            : esc(t('cap_bulk_isolated').replace('{p}', r.index_pattern || 'jt_restored'))}</div>`);
    } else {
        lines.push(`<div class="cap-warn"><span class="u030">${esc(t('cap_gelf_mix'))}</span></div>`);
    }

    if (r.os_disk_reachable) {
        // Disk-aware sizing: read the real OpenSearch data-path disk + measured
        // indexed size, and recommend the retention that fits 80% of the disk.
        const perIdx = formatBytes(r.per_index_bytes * (1 + (r.replicas || 0)));
        const ratio = r.json_to_index_ratio ? ` (${t('cap_ratio').replace('{x}', r.json_to_index_ratio)})` : '';
        // Show WHICH disk/host was measured so a wrong-cluster read is obvious.
        const where = (r.os_disk_host || (r.os_disk_paths || []).length)
            ? `<div class="cap-warn cap-info">${t('cap_disk_where')
                .replace('{host}', esc(r.os_disk_host || '?'))
                .replace('{path}', esc((r.os_disk_paths || []).join(', ') || '?'))}</div>` : '';
        lines.push(`<div class="cap-info">${t('cap_disk')
            .replace('{avail}', formatBytes(r.os_disk_avail_bytes))
            .replace('{total}', formatBytes(r.os_disk_total_bytes))
            .replace('{idx}', perIdx).replace('{rep}', r.replicas)
            .replace('{rec}', formatNumber(r.recommended_max_indices))}${ratio}</div>${where}`);
        const anywayBtn = `<button class="btn-sm btn-secondary" data-act="importAnyway">${t('cap_anyway')}</button>`;
        if (r.disk_fits === false) {
            lines.push(`<div class="cap-warn status-failed">${t('cap_disk_full')
                .replace('{rec}', formatNumber(r.recommended_max_indices))
                .replace('{est}', formatNumber(r.estimated_indices))} ${anywayBtn}</div>`);
        } else if (r.max_indices > 0 && r.max_indices < r.estimated_indices) {
            lines.push(`<div class="cap-warn"><span class="status-failed">${t('cap_raise')
                .replace('{max}', formatNumber(r.max_indices))
                .replace('{est}', formatNumber(r.estimated_indices))}</span> ` +
                `<button class="btn-sm btn-primary" data-act="applyRetention" data-arg="${r.suggested_setting}">${t('cap_apply').replace('{n}', formatNumber(r.suggested_setting))}</button> ${anywayBtn}</div>` +
                `<div class="cap-warn cap-info">${t('cap_sop')}</div>`);
        } else {
            lines.push(`<div class="cap-warn"><span class="status-completed">${t('cap_ok_disk')}</span></div>`);
        }
    } else if (r.bulk_new_set) {
        // Fresh isolated set: the cap verdict is against its CREATION defaults.
        // The "cannot read the OS data-path disk" hint would be misleading —
        // nothing was probed; the set does not exist yet.
        const okNew = r.sufficient !== false;
        lines.push(`<div><span class="${okNew ? 'status-completed' : 'status-failed'}">${
            (okNew ? t('cap_ok') : t('cap_insufficient')).replace('{max}', formatNumber(r.max_indices))}</span></div>`);
    } else {
        // No OS disk access (Data Node / OS not configured) — retention-count only.
        let verdict, cls;
        if (r.max_indices > 0) {
            verdict = (r.sufficient ? t('cap_ok') : t('cap_insufficient')).replace('{max}', formatNumber(r.max_indices));
            cls = r.sufficient ? 'status-completed' : 'status-failed';
        } else { verdict = t('cap_no_deletion'); cls = 'status-completed'; }
        lines.push(`<div><span class="${cls}">${verdict}</span></div><div class="cap-warn cap-info">${t('cap_no_disk')}</div>`);
        if (!r.sufficient && (r.warnings || []).length) {
            lines.push(`<div class="cap-warn u030">${esc(r.warnings[0])}</div>`);
            lines.push(`<div class="cap-warn"><button class="btn-sm btn-secondary" data-act="importAnyway">${t('cap_anyway')}</button></div>`);
        }
    }
    el.innerHTML = lines.join('');
}

// One-click SOP action: raise the target index set's max_number_of_indices so
// retention won't delete freshly-imported data (never lowers it).
async function applyRetention(n) {
    const rc = window._lastEstimate;
    if (!rc || !rc.index_set_id) return;
    showConfirm(`${icon('shield')} ${t('cap_apply_title')}`,
        t('cap_apply_msg').replace('{n}', formatNumber(n)), async () => {
        const r = await fetchJSON(`${API}/import/set-retention`, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                index_set_id: rc.index_set_id, max_number_of_indices: parseInt(n),
                target_api_url: document.getElementById('modal-target-api-url')?.value || '',
                target_api_token: document.getElementById('modal-target-api-token')?.value || '',
                target_api_username: document.getElementById('modal-target-api-user')?.value || '',
                target_api_password: document.getElementById('modal-target-api-pass')?.value || '',
            }),
        });
        if (r && r.ok) { showAlert(t('cap_applied').replace('{n}', formatNumber(n))); estimateImportCapacity(); }
        else { showAlert((r && r.error) || t('unknown_error')); }
    });
}

// "Import anyway": proceed despite the capacity warning (the estimate can
// over-count from raw JSON; the operator may accept old data rotating out).
function importAnyway() {
    showConfirm(`${icon('warning')} ${t('cap_anyway_title')}`, t('cap_anyway_msg'), () => {
        window._ignoreCapacity = true;
        doImportSingle();
    });
}

async function batchDelete() {
    const ids = await getSelectedArchiveIds();
    if (ids.length === 0) return;
    showConfirm(
        `${icon('trash')} ${t('btn_batch_delete')}`,
        `${t('confirm_delete_archive')} (${ids.length} ${t('btn_selected')})`,
        async () => {
            const countEl = document.getElementById('batch-count');
            const btns = document.querySelectorAll('#batch-actions button');
            btns.forEach(b => { b.disabled = true; b.style.opacity = '0.5'; });
            let done = 0;
            let errors = 0;
            for (const id of ids) {
                try {
                    const resp = await fetch(`${API}/archives/${id}`, {method: 'DELETE'});
                    if (!resp.ok) errors++;
                } catch (e) { errors++; }
                done++;
                if (countEl) countEl.innerHTML = `<span class="spinner-text">${done}/${ids.length}...</span>`;
            }
            btns.forEach(b => { b.disabled = false; b.style.opacity = '1'; });
            if (errors > 0) {
                if (countEl) countEl.innerHTML = `<span class="status-failed">${errors} ${t('progress_error')}</span>`;
            }
            // Reset
            _selectAllPages = false;
            _selectAllIds = null;
            const selectAll = document.getElementById('archive-select-all');
            if (selectAll) selectAll.checked = false;
            onArchiveCheckChange();
            loadArchives(archivePage);
        }
    );
}

async function loadArchivePath() {
    try {
        const data = await fetchJSON(`${API}/settings/archive-path`);
        const el = document.getElementById('archive-path-info');
        if (el) el.innerHTML = `${icon('disk')} ${t('archive_path')}: <code>${esc(data.base_path)}</code>`;
        const input = document.getElementById('new-archive-path');
        if (input) input.value = data.base_path;
    } catch (e) {}
    loadArchiveTimeline();
}

function clearTimelineSelection() {
    const fromInput = document.getElementById('filter-from');
    const toInput = document.getElementById('filter-to');
    if (fromInput) fromInput.value = '';
    if (toInput) toInput.value = '';
    const selRect = document.getElementById('tl-selection');
    if (selRect) { selRect.setAttribute('width', '0'); selRect.style.display = 'none'; }
    const clearBtn = document.getElementById('tl-clear');
    if (clearBtn) clearBtn.style.visibility = 'hidden';
    const tooltip = document.getElementById('tl-tooltip');
    if (tooltip) tooltip.textContent = t('tl_drag_hint');
    loadArchives(1);
}

// Width of one day's bar on the archive timeline (viewBox units). A 0.3 gap
// separates wide bars; a thin bar keeps its whole width: from about 2,667 days
// (800 / 0.3) the gap made every width negative and the browser drew nothing.
function tlBarWidth(barWidth) {
    return barWidth > 2 ? barWidth - 0.3 : barWidth;
}

async function loadArchiveTimeline() {
    const el = document.getElementById('archive-timeline');
    if (!el) return;
    // Cleanup previous listeners
    if (el._cleanupListeners) el._cleanupListeners();
    try {
        const data = await fetchJSON(`${API}/archives/timeline`);
        if (!data.items || data.items.length === 0) {
            el.innerHTML = '';
            return;
        }
        const items = data.items;
        const earliest = new Date(items[0].day);
        const today = new Date();
        const totalDays = Math.max(1, Math.ceil((today - earliest) / 86400000) + 1);

        const dayMap = {};
        items.forEach(i => { dayMap[i.day] = i; });

        // Use messages (record count) for bar height — more meaningful than file count
        const maxMessages = Math.max(...items.map(i => i.messages), 1);

        const w = 800, h = 70;
        const barWidth = w / totalDays;
        let bars = '';
        let cur = new Date(earliest);
        for (let i = 0; i < totalDays; i++) {
            const dayStr = cur.toISOString().slice(0, 10);
            const item = dayMap[dayStr];
            const x = (i * barWidth).toFixed(3);
            if (item) {
                const barH = Math.max(2, (item.messages / maxMessages) * h * 0.9);
                const y = (h - barH).toFixed(2);
                bars += `<rect class="tl-bar" data-day="${dayStr}" data-day-idx="${i}" data-count="${item.count}" data-messages="${item.messages}" data-bytes="${item.bytes}" x="${x}" y="${y}" width="${tlBarWidth(barWidth).toFixed(3)}" height="${barH.toFixed(2)}" fill="var(--accent)" opacity="0.75" />`;
            } else {
                bars += `<rect class="tl-gap" data-day="${dayStr}" data-day-idx="${i}" x="${x}" y="${h - 3}" width="${tlBarWidth(barWidth).toFixed(3)}" height="3" fill="var(--danger)" opacity="0.3" />`;
            }
            cur.setDate(cur.getDate() + 1);
        }

        const fmtShort = (d) => `${d.getFullYear()}/${String(d.getMonth()+1).padStart(2,'0')}/${String(d.getDate()).padStart(2,'0')}`;
        const fmtShortH = (d) => `${d.getFullYear()}/${String(d.getMonth()+1).padStart(2,'0')}/${String(d.getDate()).padStart(2,'0')} ${String(d.getHours()).padStart(2,'0')}:00`;
        const totalArchives = items.reduce((s, i) => s + i.count, 0);
        const totalMessages = items.reduce((s, i) => s + i.messages, 0);
        const totalBytes = items.reduce((s, i) => s + i.bytes, 0);

        el.innerHTML = `
        <div class="u057">
            <div class="u089">${icon('clock')} ${t('archive_timeline')} <span class="u029">(${totalDays} ${t('export_days')})</span></div>
            <button class="u148" id="tl-clear" data-act="clearTimelineSelection">${t('tl_clear')}</button>
            <div class="u079" id="tl-tooltip">${t('tl_drag_hint')}</div>
        </div>
        <div class="u136">
            <svg class="u152" id="tl-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
                ${bars}
                <rect class="u066" id="tl-selection" x="0" y="0" width="0" height="${h}" fill="var(--accent)" opacity="0.2" pointer-events="none"/>
                <line class="u066" id="tl-cursor" x1="0" y1="0" x2="0" y2="${h}" stroke="var(--accent)" stroke-width="1" stroke-dasharray="3,3" opacity="0.7" pointer-events="none"/>
            </svg>
        </div>
        <div class="u058">
            <span>${fmtShort(earliest)}</span>
            <span><strong>${formatNumber(totalArchives)}</strong> ${t('tl_archives')} · <strong>${formatNumber(totalMessages)}</strong> ${t('tl_records')} · <strong>${formatBytes(totalBytes)}</strong></span>
            <span>${fmtShort(today)}</span>
        </div>`;

        // Hover + drag selection handlers
        const tooltip = document.getElementById('tl-tooltip');
        const defaultText = t('tl_drag_hint');
        const svg = document.getElementById('tl-svg');
        const selRect = document.getElementById('tl-selection');
        const clearBtn = document.getElementById('tl-clear');

        // Map x position -> day index for column-based hover
        const xToDayIdx = (clientX) => {
            const r = svg.getBoundingClientRect();
            const ratio = Math.max(0, Math.min(0.9999, (clientX - r.left) / r.width));
            return Math.floor(ratio * totalDays);
        };
        const dayIdxToDate = (idx) => {
            const d = new Date(earliest);
            d.setDate(d.getDate() + idx);
            return d;
        };

        const cursorLine = document.getElementById('tl-cursor');
        let lastHoveredIdx = -1;
        const onSvgHover = (e) => {
            if (window._tlDragging) return;
            // Move cursor line
            const r = svg.getBoundingClientRect();
            const cursorX = ((e.clientX - r.left) / r.width) * w;
            cursorLine.style.display = 'block';
            cursorLine.setAttribute('x1', cursorX.toFixed(2));
            cursorLine.setAttribute('x2', cursorX.toFixed(2));

            const idx = xToDayIdx(e.clientX);
            if (idx === lastHoveredIdx) return;
            // Reset previous bar opacity
            if (lastHoveredIdx >= 0) {
                const prev = svg.querySelector(`[data-day-idx="${lastHoveredIdx}"]`);
                if (prev) prev.setAttribute('opacity', prev.classList.contains('tl-bar') ? '0.75' : '0.3');
            }
            lastHoveredIdx = idx;
            const d = dayIdxToDate(idx);
            const dayStr = d.toISOString().slice(0, 10);
            const item = dayMap[dayStr];
            const cur = svg.querySelector(`[data-day-idx="${idx}"]`);
            if (item) {
                tooltip.innerHTML = `<strong>${dayStr}</strong> · ${item.count} ${t('tl_archives')} · ${formatNumber(item.messages)} ${t('tl_records')} · ${formatBytes(item.bytes)}`;
                if (cur) cur.setAttribute('opacity', '1');
            } else {
                tooltip.innerHTML = `<strong>${dayStr}</strong> · <span class="u018">${t('tl_no_data')}</span>`;
                if (cur) cur.setAttribute('opacity', '0.6');
            }
        };
        const onSvgLeave = () => {
            if (window._tlDragging) return;
            cursorLine.style.display = 'none';
            if (lastHoveredIdx >= 0) {
                const prev = svg.querySelector(`[data-day-idx="${lastHoveredIdx}"]`);
                if (prev) prev.setAttribute('opacity', prev.classList.contains('tl-bar') ? '0.75' : '0.3');
            }
            lastHoveredIdx = -1;
            tooltip.textContent = defaultText;
        };
        svg.addEventListener('mousemove', onSvgHover);
        svg.addEventListener('mouseleave', onSvgLeave);

        // Drag-to-select with hour precision
        const xToDay = (clientX) => {
            const rect = svg.getBoundingClientRect();
            const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
            const totalHours = totalDays * 24;
            const hourIdx = Math.floor(ratio * totalHours);
            const d = new Date(earliest);
            d.setHours(d.getHours() + hourIdx);
            return d;
        };

        let dragStart = null;
        let dragStartX = 0;
        let dragMoved = false;

        svg.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            window._tlDragging = true;
            dragMoved = false;
            dragStart = xToDay(e.clientX);
            const r = svg.getBoundingClientRect();
            dragStartX = ((e.clientX - r.left) / r.width) * w;
            e.preventDefault();
        });

        const onMove = (e) => {
            if (!window._tlDragging) return;
            const r = svg.getBoundingClientRect();
            const curX = Math.max(0, Math.min(w, ((e.clientX - r.left) / r.width) * w));
            const x1 = Math.min(dragStartX, curX);
            const x2 = Math.max(dragStartX, curX);
            // Only treat as drag once we've moved >3px
            if (Math.abs(curX - dragStartX) >= 3) {
                dragMoved = true;
                selRect.style.display = 'block';
                selRect.setAttribute('x', x1.toFixed(2));
                selRect.setAttribute('width', (x2 - x1).toFixed(2));
                const dragEnd = xToDay(e.clientX);
                const from = dragStart < dragEnd ? dragStart : dragEnd;
                const to = dragStart < dragEnd ? dragEnd : dragStart;
                tooltip.innerHTML = `<strong>${fmtShortH(from)} ~ ${fmtShortH(to)}</strong>`;
            }
        };

        const onUp = (e) => {
            if (!window._tlDragging) return;
            window._tlDragging = false;
            const dragEnd = xToDay(e.clientX);
            let from, to;
            if (!dragMoved) {
                // Pure click — select 1 hour at click position and move the selection rect
                from = new Date(dragStart);
                to = new Date(dragStart);
                const totalHours = totalDays * 24;
                const hourW = w / totalHours;
                selRect.style.display = 'block';
                selRect.setAttribute('x', dragStartX.toFixed(2));
                selRect.setAttribute('width', hourW.toFixed(2));
            } else {
                from = dragStart < dragEnd ? dragStart : dragEnd;
                to = dragStart < dragEnd ? dragEnd : dragStart;
            }
            // Set "to" to end of day
            // Hour precision: from = start of hour, to = end of hour
            from.setMinutes(0, 0, 0);
            to.setMinutes(59, 59, 0);
            // Format for datetime-local input (local time, no Z)
            const toLocal = (d) => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}T${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;
            const fromInput = document.getElementById('filter-from');
            const toInput = document.getElementById('filter-to');
            if (fromInput) fromInput.value = toLocal(from);
            if (toInput) toInput.value = toLocal(to);
            clearBtn.style.visibility = 'visible';
            tooltip.innerHTML = `<strong class="u017">${fmtShortH(from)} ~ ${fmtShortH(to)}</strong> ${t('tl_filtering')}`;
            // Apply filter
            loadArchives(1);
        };

        document.addEventListener('mousemove', onMove);
        document.addEventListener('mouseup', onUp);
        // Cleanup on next reload
        el._cleanupListeners = () => {
            document.removeEventListener('mousemove', onMove);
            document.removeEventListener('mouseup', onUp);
        };
    } catch (e) {
        console.error('Failed to load timeline:', e);
    }
}

function togglePathSettings() {
    const el = document.getElementById('path-settings');
    el.style.display = el.style.display === 'none' ? 'block' : 'none';
    document.getElementById('path-save-result').innerHTML = '';
}

async function saveArchivePath() {
    const newPath = document.getElementById('new-archive-path')?.value?.trim();
    const resultEl = document.getElementById('path-save-result');
    if (!newPath) { resultEl.innerHTML = `<span class="status-failed">${t('field_required')}</span>`; return; }

    const data = await fetchJSON(`${API}/settings/archive-path`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({base_path: newPath}),
    });

    if (data.new_path) {
        const msg = t('path_changed_hint')
            .replace('{old}', data.old_path)
            .replace('{new}', data.new_path);
        resultEl.innerHTML = `<span class="status-completed">${t('saved')}</span> (${formatMB(data.available_mb)} ${t('disk_available').toLowerCase()})
            <div class="form-hint u114">${msg}</div>`;
        loadArchivePath();
    } else {
        resultEl.innerHTML = `<span class="status-failed">${esc(data.error || 'Failed')}</span>`;
    }
}

async function rescanArchives() {
    const el = document.getElementById('rescan-result');
    const btn = event.target.closest('button');
    btn.disabled = true;
    btn.style.opacity = '0.5';
    el.innerHTML = `<span class="spinner-text u022">${t('loading')}...</span>`;
    try {
        const data = await fetchJSON(`${API}/settings/rescan`, {method: 'POST'});
        if (data.registered !== undefined) {
            const parts = [];
            parts.push(t('rescan_done').replace('{n}', data.registered));
            if (data.removed > 0) parts.push(t('rescan_removed').replace('{n}', data.removed));
            el.innerHTML = `<span class="status-completed">${parts.join(' ')}</span>`;
            if (data.registered > 0 || data.removed > 0) loadArchives();
        } else {
            el.innerHTML = `<span class="status-failed">${esc(data.error || 'Failed')}</span>`;
        }
    } finally {
        btn.disabled = false;
        btn.style.opacity = '1';
    }
}

function deleteArchive(archiveId) {
    showConfirm(
        `${icon('trash')} ${t('confirm_delete_archive')}`,
        t('confirm_delete_archive'),
        async () => {
            await fetch(`${API}/archives/${archiveId}`, {method: 'DELETE'});
            loadArchives(archivePage);
        }
    );
}

let _importArchiveId = null;

function importSingle(archiveId) {
    _importArchiveId = archiveId;
    window._batchImportIds = null;
    const modal = document.getElementById('import-modal');
    document.getElementById('modal-import-result').innerHTML = '';
    modal.style.display = 'flex';
    applyI18n();
    _autofillImportModal().then(() => maybeLoadClearIdxSets());
    _applyImportDataNodeLock();
    setTimeout(estimateImportCapacity, 400);
}

function closeImportModal() {
    // If a job is still running, just hide the modal — don't reset state.
    // The user can reopen via the sidebar progress indicator.
    document.getElementById('import-modal').style.display = 'none';
    if (_activeImportJobId) {
        // Active import is still running. Keep _activeImportJobId, _batchImportIds,
        // progressDiv visibility, etc. so reopen() can show progress mid-stream.
        return;
    }
    _importArchiveId = null;
    window._batchImportIds = null;
    const progressDiv = document.getElementById('import-modal-progress');
    if (progressDiv) progressDiv.style.display = 'none';
    const controls = document.getElementById('import-controls');
    if (controls) controls.style.display = 'none';
    // Reset the post-completion Close button so the next fresh open doesn't
    // show a stale "done" state.
    const doneBtn = document.getElementById('import-done-btn');
    if (doneBtn) doneBtn.style.display = 'none';
    const resultEl = document.getElementById('modal-import-result');
    if (resultEl) resultEl.innerHTML = '';
    const form = document.getElementById('import-modal-form');
    if (form) form.style.display = 'block';
    // Reset auto-fill flags so the next fresh open auto-fills cleanly
    const portEl = document.getElementById('modal-gelf-port');
    if (portEl) portEl.dataset.userEdited = 'false';
    const apiEl = document.getElementById('modal-target-api-url');
    if (apiEl) apiEl.dataset.userEdited = 'false';
    stopImportStatusPoll();
}

// Re-open the import modal mid-import (e.g., user clicked outside to dismiss
// it accidentally and wants to come back to watch the progress). Called from
// the sidebar running-job indicator.
function reopenActiveImportModal() {
    if (!_activeImportJobId) {
        // No active import — fall back to navigating to /jobs
        window.location.href = '/jobs';
        return;
    }
    const modal = document.getElementById('import-modal');
    if (!modal) {
        // Not on a page that has the modal — go to /jobs instead
        window.location.href = '/jobs';
        return;
    }
    modal.style.display = 'flex';
    const form = document.getElementById('import-modal-form');
    if (form) form.style.display = 'none';
    const progressDiv = document.getElementById('import-modal-progress');
    if (progressDiv) progressDiv.style.display = 'block';
    const controls = document.getElementById('import-controls');
    if (controls) controls.style.display = 'flex';
}

let _activeImportJobId = null;

// GELF protocol → port auto-switch
// Default ports: UDP=32201, TCP=32202.
// If the user has manually typed a port we leave it alone.
function onGelfProtocolChange(proto) {
    const portEl = document.getElementById('modal-gelf-port');
    if (!portEl) return;
    if (portEl.dataset.userEdited === 'true') return;
    portEl.value = proto === 'tcp' ? '32202' : '32201';
}

// When user types a GELF host (typically an IP), auto-suggest the matching
// Graylog API URL: http://<host>:9000. Only sets the value if the user hasn't
// manually edited the API URL field.
function onGelfHostChange(host) {
    const apiEl = document.getElementById('modal-target-api-url');
    if (!apiEl) return;
    if (apiEl.dataset.userEdited === 'true') return;
    apiEl.value = host ? `http://${host}:9000` : '';
}

// Switch between GELF and OpenSearch Bulk import modes
function onImportModeChange(mode) {
    // The clear-before-import preselection depends on the mode (GELF -> default
    // index set, bulk -> its target pattern) — refresh it if already loaded.
    if (document.getElementById('import-clear-target')?.open) {
        _clearIdxSets = [];
        loadClearIdxSets();
    }
    // The landing index set differs per mode — recompute the capacity estimate.
    setTimeout(estimateImportCapacity, 200);
    const gelfFields = document.getElementById('gelf-mode-fields');
    const bulkFields = document.getElementById('bulk-mode-fields');
    const bulkWarning = document.getElementById('bulk-mode-warning');
    if (gelfFields) gelfFields.style.display = mode === 'gelf' ? 'block' : 'none';
    if (bulkFields) bulkFields.style.display = mode === 'bulk' ? 'block' : 'none';
    if (bulkWarning) bulkWarning.style.display = mode === 'bulk' ? 'block' : 'none';
    // Show Data Node warning when bulk mode selected
    let dnWarn = document.getElementById('datanode-bulk-warning');
    if (!dnWarn && mode === 'bulk' && window._hasDataNode) {
        const parent = bulkWarning?.parentElement || bulkFields?.parentElement;
        if (parent) {
            dnWarn = document.createElement('div');
            dnWarn.id = 'datanode-bulk-warning';
            dnWarn.style.cssText = 'background:rgba(244,67,54,0.1);border:1px solid var(--danger);border-radius:6px;padding:10px 12px;margin:8px 0;font-size:0.9em;color:var(--danger)';
            dnWarn.textContent = t('datanode_warning');
            parent.insertBefore(dnWarn, bulkFields || parent.firstChild);
        }
    }
    if (dnWarn) dnWarn.style.display = (mode === 'bulk' && window._hasDataNode) ? 'block' : 'none';
    // Update visual selection on radio cards
    document.querySelectorAll('.mode-option').forEach(opt => {
        const radio = opt.querySelector('input[type="radio"]');
        if (radio) {
            opt.classList.toggle('mode-option-selected', radio.value === mode);
        }
    });
}

function onBulkAutoDetectToggle(autoDetect) {
    const manual = document.getElementById('bulk-os-manual');
    if (manual) manual.style.display = autoDetect ? 'none' : 'block';
}

async function doImportSingle() {
    const ids = window._batchImportIds || (_importArchiveId ? [_importArchiveId] : []);
    if (ids.length === 0) return;

    const mode = document.querySelector('input[name="import-mode"]:checked')?.value || 'gelf';
    const host = document.getElementById('modal-gelf-host')?.value;
    const port = document.getElementById('modal-gelf-port')?.value || '32202';
    const protocol = document.getElementById('modal-gelf-protocol')?.value || 'tcp';
    const target = document.getElementById('modal-target-name')?.value || host;
    const rateMs = document.getElementById('modal-rate-ms')?.value || '100';
    const apiUrl = document.getElementById('modal-target-api-url')?.value?.trim() || '';
    const apiToken = document.getElementById('modal-target-api-token')?.value?.trim() || '';
    const apiUser = document.getElementById('modal-target-api-user')?.value?.trim() || '';
    const apiPass = document.getElementById('modal-target-api-pass')?.value || '';
    const resultEl = document.getElementById('modal-import-result');

    // --- Required field validation (compliance: zero indexer failures) ---
    // GELF host only required for GELF mode
    if (mode === 'gelf' && !host) {
        resultEl.innerHTML = `<span class="status-failed">${t('import_gelf_host')} is required</span>`;
        return;
    }
    if (!apiUrl) {
        resultEl.innerHTML = `<span class="status-failed">${t('import_target_api_required')}</span>`;
        return;
    }
    if (!apiToken && !(apiUser && apiPass)) {
        resultEl.innerHTML = `<span class="status-failed">${t('import_target_auth_required')}</span>`;
        return;
    }

    const btn = document.getElementById('modal-import-btn');
    if (btn) { btn.disabled = true; btn.style.opacity = '0.5'; }
    resultEl.innerHTML = `<span class="spinner-text">${t('loading')}...</span>`;

    const body = {
        archive_ids: ids,
        target_server: target || 'restored',
        mode: mode,
        target_api_url: apiUrl,
        target_api_token: apiToken,
        target_api_username: apiUser,
        target_api_password: apiPass,
        // "Import anyway": the capacity estimate can over-count (raw JSON); when
        // the user chooses to proceed, don't let the preflight abort on it.
        ignore_capacity: !!window._ignoreCapacity,
        // Pass the dialog's MEASURED index count so the import's capacity check
        // uses the SAME number the operator saw (not a raw-JSON recompute).
        estimated_indices: (window._lastEstimate
            && window._lastEstimate.ids === ids.slice().sort().join(',')
            && window._lastEstimate.est_indices) || 0,
    };

    if (mode === 'gelf') {
        body.gelf_host = host;
        body.gelf_port = parseInt(port);
        body.gelf_protocol = protocol;
        body.rate_ms = parseInt(rateMs);
        body.batch_size = parseInt(document.getElementById('modal-batch-size')?.value || '500');
        // Sync the live-view batch selector to the chosen starting value.
        const liveBatch = document.getElementById('import-live-batch');
        if (liveBatch) liveBatch.value = String(body.batch_size);
    } else {
        // bulk mode
        body.target_index_pattern = document.getElementById('modal-bulk-index-pattern')?.value?.trim() || 'jt_restored';
        body.dedup_strategy = document.getElementById('modal-bulk-dedup')?.value || 'id';
        body.batch_docs = parseInt(document.getElementById('modal-bulk-batch-docs')?.value || '10000');
        const autoDetect = document.getElementById('modal-bulk-os-autodetect')?.checked;
        if (!autoDetect) {
            body.target_os_url = document.getElementById('modal-bulk-os-url')?.value?.trim() || '';
            body.target_os_username = document.getElementById('modal-bulk-os-user')?.value?.trim() || '';
            body.target_os_password = document.getElementById('modal-bulk-os-pass')?.value || '';
        }
    }

    const result = await fetchJSON(`${API}/import`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body),
    });
    window._ignoreCapacity = false;   // consume the one-shot "import anyway" flag

    // NOTE: do NOT clear window._batchImportIds here — if the job fails and the
    // user wants to retry (e.g. after fixing the host), we need the ids to be
    // available. closeImportModal() will clear them when the modal is closed.

    if (result.job_id) {
        _activeImportJobId = result.job_id;
        window._activeImportMode = mode;
        // Hide form, show progress
        document.getElementById('import-modal-form').style.display = 'none';
        const progressDiv = document.getElementById('import-modal-progress');
        if (progressDiv) progressDiv.style.display = 'block';
        const controls = document.getElementById('import-controls');
        if (controls) controls.style.display = 'flex';
        // Re-enable the cancel button (a previous run may have disabled it).
        const cancelBtn0 = document.getElementById('import-cancel-btn');
        if (cancelBtn0) { cancelBtn0.disabled = false; cancelBtn0.style.opacity = '1'; }
        // Hide GELF-only controls (pause + speed slider) when running bulk:
        // bulk has no inter-batch delay and pause is not honored by the bulk
        // loop, so the controls would just confuse the user.
        const gelfControls = document.getElementById('import-gelf-controls');
        if (gelfControls) gelfControls.style.display = (mode === 'bulk') ? 'none' : 'flex';
        // Remember the mode so the health badge shows the right target signals:
        // Graylog journal/buffers for GELF, OpenSearch heap for bulk.
        window._activeImportMode = mode;
        // Set live rate slider
        const liveRate = document.getElementById('import-live-rate');
        if (liveRate) { liveRate.value = rateMs; const rd = document.getElementById('import-live-rate-display'); if (rd) rd.value = rateMs; }

        // Show the record count alongside the archive count so "50 份歸檔" isn't
        // mistaken for 50 records (from the pre-import capacity estimate).
        const _recs = (window._lastEstimate && window._lastEstimate.ids === ids.slice().sort().join(',') && window._lastEstimate.total_messages)
            ? ` · ${formatNumber(window._lastEstimate.total_messages)} ${t('unit_records')}` : '';
        resultEl.innerHTML = `<span class="status-completed">${t('import_started')}${esc(result.job_id.substring(0,8))} (${ids.length} ${t('import_archives_unit')}${_recs})</span>`;
        watchJob(result.job_id, 'import', () => {
            if (btn) { btn.disabled = false; btn.style.opacity = '1'; }
            _activeImportJobId = null;
            // Keep the form HIDDEN after completion — only the progress bar
            // and result text should be visible. User can dismiss the modal
            // by clicking outside or via the explicit Close button shown
            // by the post-completion handler below.
            // (Form will be re-shown next time the modal is opened fresh.)
            if (controls) controls.style.display = 'none';
            // Show a Close button so user can dismiss the modal cleanly.
            const doneBtn = document.getElementById('import-done-btn');
            if (doneBtn) doneBtn.style.display = 'inline-flex';
        });
        // Start journal status polling
        // Always poll journal status — we always have target API credentials now
        startImportStatusPoll(result.job_id);
    } else {
        resultEl.innerHTML = `<span class="status-failed">${esc(result.error || 'Failed')}</span>`;
        if (btn) { btn.disabled = false; btn.style.opacity = '1'; }
    }
}

function cancelActiveImport() {
    if (!_activeImportJobId) return;
    // NOTE: this used to call `customConfirm(...)`, which does not exist anywhere
    // in the codebase. It threw ReferenceError on the very first line, so the
    // handler died before reaching the API and Cancel silently did NOTHING —
    // while the identical action on the Job History page worked. `node --check`
    // cannot see this: the syntax is valid, the name is only missing at runtime.
    showConfirm(t('btn_cancel'), t('confirm_cancel_import') || 'Cancel this import?',
        async () => {
            // Cancellation is not instant: the backend checks the flag between
            // preflight steps and message batches.
            const resultEl = document.getElementById('modal-import-result');
            if (resultEl) resultEl.innerHTML = `<span class="spinner-text">${t('import_cancelling')}</span>`;
            const cancelBtn = document.getElementById('import-cancel-btn');
            if (cancelBtn) { cancelBtn.disabled = true; cancelBtn.style.opacity = '0.5'; }
            try {
                const r = await fetchJSON(`${API}/jobs/${_activeImportJobId}/cancel`, {method: 'POST'});
                if (r && r.error) {
                    // e.g. 409: the import had already ended — don't sit on "Cancelling…"
                    if (resultEl) resultEl.innerHTML = '';
                    if (cancelBtn) { cancelBtn.disabled = false; cancelBtn.style.opacity = '1'; }
                    if (JOB_ENDED_STATUSES.includes(r.status)) _showJobAlreadyEnded(r.status);
                    else showAlert(esc(r.error));
                }
            } catch (e) {
                showAlert(t('error') + ': ' + (e && e.message ? e.message : e));
                if (cancelBtn) { cancelBtn.disabled = false; cancelBtn.style.opacity = '1'; }
            }
        });
}

async function toggleImportPause() {
    if (!_activeImportJobId) return;
    const btn = document.getElementById('import-pause-btn');
    if (!btn) return;
    // Use data-state attribute (not textContent) so it survives i18n switches
    const wasPaused = btn.dataset.state === 'paused';
    const endpoint = wasPaused ? 'resume' : 'pause';
    await fetchJSON(`${API}/import/${_activeImportJobId}/${endpoint}`, {method: 'POST'});
    btn.dataset.state = wasPaused ? 'running' : 'paused';
    btn.dataset.i18n = wasPaused ? 'btn_pause' : 'btn_resume';
    btn.textContent = t(btn.dataset.i18n);
}

async function updateImportRate(val) {
    const rd = document.getElementById('import-live-rate-display'); if (rd) rd.value = parseInt(val);
    if (!_activeImportJobId) return;
    await fetchJSON(`${API}/import/${_activeImportJobId}/rate`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({rate_ms: parseInt(val)}),
    });
}

// Keyboard/numeric entry for the live import speed — clamp, sync the slider,
// and push the new rate to the running job.
async function updateImportRateNum(val) {
    let n = parseInt(val, 10); if (isNaN(n)) n = 100;
    n = Math.max(1, Math.min(2000, n));
    const s = document.getElementById('import-live-rate'); if (s) s.value = n;
    const rd = document.getElementById('import-live-rate-display'); if (rd) rd.value = n;
    if (!_activeImportJobId) return;
    await fetchJSON(`${API}/import/${_activeImportJobId}/rate`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({rate_ms: n}),
    });
}

// Live batch-size adjustment during an import (50/500/1000/2000).
async function updateImportBatch(val) {
    if (!_activeImportJobId) return;
    await fetchJSON(`${API}/import/${_activeImportJobId}/rate`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({batch_size: parseInt(val)}),
    });
}

let _importStatusPoll = null;
function startImportStatusPoll(jobId) {
    stopImportStatusPoll();
    _importStatusPoll = setInterval(async () => {
        if (!_activeImportJobId) { stopImportStatusPoll(); return; }
        try {
            const st = await fetchJSON(`${API}/import/${jobId}/status`);
            // Reflect the ACTUAL running batch size in the live selector (unless the
            // user is mid-selection) so it never shows a stale value.
            const lb = document.getElementById('import-live-batch');
            if (lb && st.batch_size && document.activeElement !== lb && String(st.batch_size) !== lb.value) {
                lb.value = String(st.batch_size);
            }
            const badge = document.getElementById('import-journal-badge');
            if (badge && st.journal) {
                badge.style.display = 'inline';
                const isBulk = window._activeImportMode === 'bulk';
                const u = st.journal.uncommitted;
                const action = st.journal_action;
                const color = action === 'normal' ? 'var(--success)' : action === 'slow' ? 'var(--warning)' : 'var(--danger)';
                const actionLabel = t(`import_journal_${action}`) || action;
                // === Group 1: the TARGET being written INTO ===
                // GELF goes through Graylog (journal / JVM heap / output buffer);
                // bulk writes straight to OpenSearch, where those Graylog signals
                // don't exist — showing "Journal: ?" there was just misleading.
                let html;
                if (isBulk) {
                    html = `<span class="badge-owner" title="${esc(t('import_owner_target_hint'))}">${icon('db', 12)} ${t('import_owner_target_os')}</span> `;
                    html += `<span data-style="color:${color}">${esc(actionLabel)}</span>`;
                } else {
                    html = `<span class="badge-owner" title="${esc(t('import_owner_target_hint'))}">${icon('server', 12)} ${t('import_owner_target')}</span> `;
                    html += `<span data-style="color:${color}">${t('import_journal_label')}: ${u !== null ? formatNumber(u) : '?'} (${actionLabel})</span>`;
                    const hp = st.heap_percent;
                    if (hp !== null && hp !== undefined) {
                        const hc = hp >= 98 ? 'var(--danger)' : hp >= 95 ? 'var(--warning)' : 'var(--success)';
                        html += ` <span data-style="color:${hc}">· ${t('import_heap_label')}: ${hp}%</span>`;
                    }
                    const bo = st.buffer_output_pct;
                    if (bo !== null && bo !== undefined) {
                        const bc = bo >= 90 ? 'var(--danger)' : bo >= 70 ? 'var(--warning)' : 'var(--success)';
                        html += ` <span data-style="color:${bc}">· ${t('import_buffer_label')}: ${bo}%</span>`;
                    }
                }
                // Bulk (OpenSearch-direct) mode: the target-side signal is the
                // OpenSearch JVM heap rather than Graylog's journal/buffers.
                const oh = st.os_heap_percent;
                if (oh !== null && oh !== undefined) {
                    const ohc = oh >= 90 ? 'var(--danger)' : oh >= 80 ? 'var(--warning)' : 'var(--success)';
                    html += ` <span data-style="color:${ohc}">· ${t('import_os_heap_label')}: ${oh}%</span>`;
                }
                // === Group 2: THIS host (jt-glogarch's own box free RAM — it
                // often shares the VM with Graylog/OS, so low free RAM pauses). ===
                const mm = st.mem_available_mb;
                if (mm !== null && mm !== undefined) {
                    const mc = mm <= 700 ? 'var(--danger)' : mm <= 1400 ? 'var(--warning)' : 'var(--success)';
                    html += `  <span class="badge-owner" title="${esc(t('import_owner_host_hint'))}">${icon('disk', 12)} ${t('import_owner_host')}</span> `;
                    html += `<span data-style="color:${mc}">${t('import_mem_label')}: ${formatNumber(mm)}MB</span>`;
                }
                // Elapsed time — applies to BOTH modes, so a long-running import
                // shows how long it has actually been going.
                if (st.elapsed_sec !== null && st.elapsed_sec !== undefined) {
                    html += ` <span class="cap-info">· ${t('import_elapsed_label')}: ${esc(formatDuration(st.elapsed_sec))}</span>`;
                }
                // Auto-shrunk batch (memory pressure) — explain the smaller batch
                // instead of letting it look like a setting that changed itself.
                if (st.batch_adapted) {
                    html += ` <span data-style="color:var(--warning)">· ${t('import_batch_adapted')}</span>`;
                }
                badge.innerHTML = html;
            }
            // Prominent "paused/waiting" banner so a frozen progress bar reads as
            // "waiting for the target to drain", not "stuck". Auto-pause (target
            // backpressure) names the dominant signal; a manual pause says so.
            const pb = document.getElementById('import-pause-banner');
            if (pb) {
                const action = st.journal_action;
                const autoPause = action === 'pause' || action === 'stop';
                const manualPause = !!st.paused;
                if (autoPause || manualPause) {
                    let reason;
                    if (autoPause) {
                        const bo = st.buffer_output_pct, hp = st.heap_percent, mm = st.mem_available_mb;
                        const u = st.journal ? st.journal.uncommitted : null;
                        if (mm !== null && mm !== undefined && mm <= 700) {
                            reason = t('import_pause_mem').replace('{v}', formatNumber(mm));
                        } else if (bo !== null && bo !== undefined && bo >= 90) {
                            reason = t('import_pause_buffer').replace('{v}', bo);
                        } else if (hp !== null && hp !== undefined && hp >= 95) {
                            reason = t('import_pause_heap').replace('{v}', hp);
                        } else {
                            reason = t('import_pause_journal').replace('{v}', (u !== null && u !== undefined) ? formatNumber(u) : '?');
                        }
                    } else {
                        reason = t('import_pause_manual');
                    }
                    pb.innerHTML = t('import_paused_banner').replace('{reason}', reason);
                    pb.style.display = 'block';
                } else {
                    pb.style.display = 'none';
                    pb.innerHTML = '';
                }
            }
        } catch(e) {}
    }, 5000);
}
function stopImportStatusPoll() {
    if (_importStatusPoll) { clearInterval(_importStatusPoll); _importStatusPoll = null; }
    // Clear the paused banner so a finished/closed import never leaves it behind.
    const pb = document.getElementById('import-pause-banner');
    if (pb) { pb.style.display = 'none'; pb.innerHTML = ''; }
}

// ---- Record search (Archives page) ---------------------------------------
// Scans the archives themselves; there is no index, so the time range chosen
// above is what makes it fast. Everything here is bounded on purpose: one page
// of results at a time, with an explicit "load more" that RESUMES from the
// server-side cursor instead of re-running the whole query.
let _searchId = null, _searchPoll = null, _searchShown = 0, _searchHasMore = false;

// Text this pane writes itself (the plan line, the summary, the progress line
// and the expand/collapse buttons) has no data-i18n attribute, so applyI18n()
// cannot reach it — switching language left the whole search panel in the old
// language. i18n.js already dispatches `langchange`; listen and re-render.
document.addEventListener('langchange', () => {
    const pane = document.getElementById('search-pane');
    if (!pane || pane.classList.contains('is-hidden')) return;
    planRecordSearch();
    _relabelHitButtons();
    if (_searchId) _refreshSearchLabels();
});

// Re-label expand/collapse without touching the rows themselves.
function _relabelHitButtons() {
    const tb = document.getElementById('search-tbody');
    if (!tb) return;
    for (let i = 0; i * 2 + 1 < tb.children.length; i++) {
        const det = tb.children[i * 2 + 1];
        const btn = tb.children[i * 2].querySelector('button');
        if (!btn || !det) continue;
        const open = !det.classList.contains('is-hidden');
        btn.innerHTML = open
            ? `${icon('eye_closed', 14)} ${esc(t('btn_collapse') || 'Collapse')}`
            : `${icon('eye', 14)} ${esc(t('btn_expand') || 'Expand')}`;
        if (open) _renderHitJson(det, i);
    }
}

// The summary sentence is built from several strings; rebuild it in the new
// language from the state we already hold rather than re-running the search.
function _refreshSearchLabels() {
    const sum = document.getElementById('search-summary');
    if (!sum || sum.classList.contains('is-hidden')) return;
    const tail = _searchHasMore ? (t('search_more_exist') || 'more exist')
                                : (t('search_all_shown') || 'that is all of them');
    sum.innerHTML = `<b>${(t('search_hits') || '{n} hits')
        .replace('{n}', formatNumber(_searchShown))}</b> <span class="muted">— ${esc(tail)}</span>`;
}

// Which result columns to show. Same mechanism as the archive list's column
// settings (checkbox + localStorage), so the two behave identically. Level and
// the source archive default OFF: most reads want when, where and what.
function toggleSearchColumns() {
    const el = document.getElementById('search-columns');
    if (el) el.classList.toggle('is-hidden');
}

function applySearchColumns() {
    const tbl = document.getElementById('search-table');
    if (!tbl) return;
    // One class on the table, not display:none on each cell — see the CSS.
    // Per-cell hiding only reached the rows that already existed, so every
    // row appended afterwards had to be fixed up by a second call; forget it
    // once and the body renders in the wrong columns.
    document.querySelectorAll('#search-columns input[data-scol]').forEach(cb => {
        tbl.classList.toggle('hide-' + cb.getAttribute('data-scol'), !cb.checked);
    });
    _recalcSearchColSpan();
}

// The expanded-record row spans the whole table with a colspan, and that
// colspan MUST equal the number of VISIBLE columns. The column picker hides
// cells with display:none, so a hardcoded colspan="6" asked for six columns
// when only four were rendered; the browser then invents the two missing
// ones, and under table-layout:fixed those phantoms take an equal share of
// the leftover width — the record column collapsed to a third and the table
// visibly pulled inwards the moment a row was expanded. Recompute whenever
// the visible set changes, and cache it: _appendHit runs once per hit (up to
// 500 a page), so it must not re-measure the header every time.
let _searchColSpan = 6;

function _recalcSearchColSpan() {
    const ths = document.querySelectorAll('#search-table thead th');
    if (!ths.length) return;
    let n = 0;
    ths.forEach(th => { if (getComputedStyle(th).display !== 'none') n++; });
    _searchColSpan = Math.max(1, n);
    // Rows already on screen have to follow, or toggling a column while
    // results are showing re-introduces exactly the same mismatch.
    document.querySelectorAll('#search-table tr.hit-detail > td')
        .forEach(td => { td.colSpan = _searchColSpan; });
}

function initSearchColumns() {
    document.querySelectorAll('#search-columns input[data-scol]').forEach(cb => {
        const cls = cb.getAttribute('data-scol');
        const saved = localStorage.getItem('scol-' + cls);
        if (saved !== null) cb.checked = saved === '1';
        if (cb._scolHooked) return;
        cb._scolHooked = true;
        cb.addEventListener('change', () => {
            localStorage.setItem('scol-' + cls, cb.checked ? '1' : '0');
            applySearchColumns();
        });
    });
    applySearchColumns();
}

function archTab(which) {
    const list = document.getElementById('archives-pane');
    const pane = document.getElementById('search-pane');
    if (!list || !pane) return;
    const searching = which === 'search';
    list.classList.toggle('is-hidden', searching);
    pane.classList.toggle('is-hidden', !searching);
    document.querySelectorAll('.arch-tab').forEach(b =>
        b.classList.toggle('active', b.getAttribute('data-arg') === which));
    if (searching) {
        planRecordSearch();
        _watchSearchRange(true);
        _hookSearchEnter();
        initSearchColumns();
    } else {
        _watchSearchRange(false);
    }
}

// Watch the range by VALUE, not by event. The archive timeline sets
// #filter-from/#filter-to with a plain `.value =` assignment, which fires no
// `change` event at all — so a `change` listener leaves the search button
// disabled forever after a drag, while the range is plainly filled in. Polling
// the value is immune to how it got there, and to whoever writes it next.
let _searchRangeTimer = null, _searchRangeSeen = null;

function _watchSearchRange(on) {
    clearInterval(_searchRangeTimer);
    _searchRangeTimer = null;
    if (!on) return;
    _searchRangeSeen = null;
    _searchRangeTimer = setInterval(() => {
        const pane = document.getElementById('search-pane');
        if (!pane || pane.classList.contains('is-hidden')) {
            _watchSearchRange(false);
            return;
        }
        const b = _searchBody();
        const key = [b.time_from, b.time_to, b.server, b.stream_id].join('|');
        if (key !== _searchRangeSeen) {
            _searchRangeSeen = key;
            planRecordSearch();
        }
    }, 400);
}

// Backend refusals carry a stable `code`; translate that. Showing `d.error`
// verbatim put an English sentence in front of a Chinese user
// ("Enter a keyword or a field filter").
function _searchErr(d) {
    if (!d) return '';
    const key = d.code ? ('err_search_' + d.code) : null;
    const tr = key ? t(key) : null;
    if (tr && tr !== key) return tr.replace('{v}', d.value || '');
    return d.error || '';
}

function _searchBody() {
    return {
        q: (document.getElementById('search-q') || {}).value || '',
        field_filters: (document.getElementById('search-fields') || {}).value || '',
        time_from: (document.getElementById('filter-from') || {}).value || '',
        time_to: (document.getElementById('filter-to') || {}).value || '',
        server: (document.getElementById('filter-server') || {}).value || '',
        stream_id: (document.getElementById('filter-stream') || {}).value || '',
        limit: (document.getElementById('search-limit') || {}).value || '500'
    };
}

// Tell the user the cost BEFORE they commit: on this data the difference
// between an hour and a month is seconds versus tens of minutes.
async function planRecordSearch() {
    const el = document.getElementById('search-plan');
    if (!el) return;
    const b = _searchBody();
    // No range, no search — and the button is genuinely disabled, not merely
    // labelled that way. The range is the only index this search has; without
    // it the scan is the entire corpus (173 GB / 1.06 billion records on one
    // real box), which is not a thing to start by accident.
    const btn = document.querySelector("[data-act='runRecordSearch']");
    if (!b.time_from || !b.time_to) {
        el.innerHTML = esc(t('search_need_range') || 'Choose a time range above.');
        if (btn) { btn.disabled = true; btn.classList.add('is-disabled'); }
        return;
    }
    if (btn) { btn.disabled = false; btn.classList.remove('is-disabled'); }
    try {
        const r = await fetch(`${API}/search/plan`, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(Object.assign({}, b, {q: b.q || 'x'}))
        });
        const d = await r.json();
        if (!r.ok) { el.innerHTML = esc(_searchErr(d)); return; }
        el.innerHTML = (t('search_plan') || '{a} archives, ~{m} records, about {s}')
            .replace('{a}', `<b>${formatNumber(d.archives)}</b>`)
            .replace('{m}', `<b>${formatNumber(d.messages)}</b>`)
            .replace('{s}', `<b>${formatEta(d.estimated_seconds) || '<1m'}</b>`);
    } catch (e) { el.textContent = ''; }
}

// Enter in either box runs the search — a form-shaped UI that ignores Enter
// reads as broken.
function _hookSearchEnter() {
    ['search-q', 'search-fields'].forEach(id => {
        const inp = document.getElementById(id);
        if (!inp || inp._enterHooked) return;
        inp._enterHooked = true;
        inp.addEventListener('keydown', ev => {
            if (ev.key !== 'Enter') return;
            ev.preventDefault();
            const btn = document.querySelector("[data-act='runRecordSearch']");
            if (btn && btn.disabled) return;      // same rule as the button
            runRecordSearch();
        });
    });
}

async function runRecordSearch() {
    const b = _searchBody();
    if (!b.time_from || !b.time_to) {
        showAlert(t('search_need_range') || 'Choose a time range above.');
        return;
    }
    const r = await fetch(`${API}/search`, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(b)
    });
    const d = await r.json();
    if (!r.ok) { showAlert(_searchErr(d) || 'search failed'); return; }
    _searchId = d.search_id;
    _searchShown = 0;
    // Freeze what this search asked for; the highlight must describe the
    // results on screen, not whatever the boxes say a minute later.
    _searchTerms = _parseTermsJS(b.q);
    _searchFilters = _parseFiltersJS(b.field_filters);
    document.getElementById('search-tbody').innerHTML = '';
    document.getElementById('search-table').classList.remove('is-hidden');
    document.getElementById('search-progress').classList.remove('is-hidden');
    document.getElementById('search-more-wrap').classList.add('is-hidden');
    _pollSearch();
}

async function cancelRecordSearch() {
    if (!_searchId) return;
    await fetch(`${API}/search/${_searchId}/cancel`, {method: 'POST'});
}

async function loadMoreRecords() {
    if (!_searchId) return;
    const r = await fetch(`${API}/search/${_searchId}/more`, {method: 'POST'});
    const d = await r.json();
    if (!r.ok) { showAlert(_searchErr(d)); return; }
    document.getElementById('search-progress').classList.remove('is-hidden');
    document.getElementById('search-more-wrap').classList.add('is-hidden');
    _pollSearch();
}

function _pollSearch() {
    clearInterval(_searchPoll);
    _searchPoll = setInterval(_refreshSearch, 1000);
    _refreshSearch();
}

async function _refreshSearch() {
    if (!_searchId) return;
    let d;
    try {
        const r = await fetch(`${API}/search/${_searchId}?offset=${_searchShown}`);
        d = await r.json();
        if (!r.ok) throw new Error(d.error || '');
    } catch (e) { clearInterval(_searchPoll); return; }

    const done = d.status !== 'running';
    const total = d.archives_total || 0;
    const pct = total ? Math.min(100, Math.round((d.archives_scanned / total) * 100)) : 0;
    const bar = document.getElementById('search-prog-bar');
    if (bar) bar.style.width = pct + '%';
    const pt = document.getElementById('search-prog-text');
    if (pt) {
        const spin = done ? '' : '<span class="search-spinner"></span> ';
        pt.innerHTML = spin + `<b>${esc(done ? (t('search_done') || 'Finished')
                                      : (t('search_running') || 'Searching…'))}</b> ` +
            `<span class="muted">${(t('search_scanned') || 'scanned {n} / {t} archives · {h} hits')
                .replace('{n}', formatNumber(d.archives_scanned || 0))
                .replace('{t}', formatNumber(total))
                .replace('{h}', formatNumber(d.hit_count || 0))}</span>`;
    }
    const note = document.getElementById('search-prog-note');
    if (note) note.textContent = d.throttled ? (t('search_throttled') || '') : '';

    (d.hits || []).forEach(h => _appendHit(h));
    _searchShown += (d.hits || []).length;
    // No re-applying the column prefs here any more: they live as a class on
    // the table, so a row is born with the right columns hidden. This call
    // was the only thing keeping the layout correct, and it ran once per
    // publish batch over every cell on the page.

    if (done) {
        clearInterval(_searchPoll);
        document.getElementById('search-progress').classList.add('is-hidden');
        _searchHasMore = !!d.has_more;
        const sum = document.getElementById('search-summary');
        if (sum) {
            sum.classList.remove('is-hidden');
            // Say plainly whether this is everything or merely the first page —
            // a count with no such statement reads as "that is all there is".
            const tail = d.has_more ? (t('search_more_exist') || 'more exist')
                                    : (t('search_all_shown') || 'that is all of them');
            sum.innerHTML = `<b>${(t('search_hits') || '{n} hits')
                .replace('{n}', formatNumber(_searchShown))}</b> <span class="muted">— ${esc(tail)}</span>`;
        }
        document.getElementById('search-more-wrap')
            .classList.toggle('is-hidden', !d.has_more);
        // Offer the download once there is something to download.
        const acts = document.getElementById('search-actions');
        if (acts) acts.classList.toggle('is-hidden', _searchShown === 0);
        const dlNote = document.getElementById('search-download-note');
        if (dlNote) dlNote.classList.toggle('is-hidden', _searchShown === 0);
    }
}

// Download EVERY matching record, not the page on screen — that is what an
// evidence request or a hand-off to another tool needs, and the reason the
// server re-scans instead of dumping the retained page.
//
// `location.href` on purpose: the response carries Content-Disposition, so
// the browser streams it to disk itself and the page is untouched. fetch() +
// blob() would hold the whole export in the tab's memory before the save
// dialog even appears, which on a million-row CSV is exactly the failure this
// is meant to avoid.
function downloadSearch(fmt) {
    const b = _searchBody();
    if (!b.time_from || !b.time_to) {
        showAlert(t('search_need_range') || 'Choose a time range above.');
        return;
    }
    const p = new URLSearchParams({
        q: b.q, field_filters: b.field_filters,
        time_from: b.time_from, time_to: b.time_to,
        server: b.server, stream_id: b.stream_id,
        format: fmt === 'jsonl' ? 'jsonl' : 'csv',
    });
    window.location.href = `${API}/search/export?${p.toString()}`;
}

// One archived record can be thousands of characters (a syslog "Log
// statistics" line runs past 4,000), which turns a single result row into a
// wall of text and buries every other hit. Truncate the PREVIEW explicitly —
// with a visible marker — rather than letting CSS clip it, because a silently
// clipped line reads as the whole message with a chunk missing from the
// middle. The untruncated record is one click away.
const REC_PREVIEW_CHARS = 320;

// What the current search was looking for, so a result can show WHY it
// matched. Captured when the search starts rather than read from the inputs
// at render time — the user may edit the boxes while results are streaming
// in, and highlighting the new text on the old results would be a lie.
let _searchTerms = [];
let _searchFilters = {};

// Mirrors the server's shlex-based split: a quoted phrase is one term.
function _parseTermsJS(raw) {
    const out = [];
    const re = /"([^"]*)"|(\S+)/g;
    let m;
    while ((m = re.exec(raw || '')) !== null) {
        const t = (m[1] !== undefined ? m[1] : m[2]).trim().toLowerCase();
        if (t) out.push(t);
    }
    return out;
}

function _parseFiltersJS(raw) {
    const out = {};
    (raw || '').split(/\s+/).forEach(p => {
        const i = p.indexOf('=');
        if (i > 0) out[p.slice(0, i).trim().toLowerCase()] = p.slice(i + 1).trim();
    });
    return out;
}

// Escape FIRST, mark second — and never the other way round. Searching for
// the term inside already-escaped text would match the wrong offsets (an `&`
// has become `&amp;`), and injecting <mark> before escaping would let a log
// line containing markup execute. So the raw string is split into matched and
// unmatched spans, each span is escaped on its own, and only then joined.
function _hlEsc(text, terms) {
    const s = String(text == null ? '' : text);
    if (!terms || !terms.length) return esc(s);
    const low = s.toLowerCase();
    const spans = [];
    terms.forEach(t => {
        if (!t) return;
        let i = low.indexOf(t);
        while (i !== -1) {
            spans.push([i, i + t.length]);
            i = low.indexOf(t, i + t.length);
        }
    });
    if (!spans.length) return esc(s);
    spans.sort((a, b) => a[0] - b[0]);
    const merged = [];
    spans.forEach(sp => {
        const last = merged[merged.length - 1];
        if (last && sp[0] <= last[1]) last[1] = Math.max(last[1], sp[1]);
        else merged.push([sp[0], sp[1]]);
    });
    let out = '', pos = 0;
    merged.forEach(([a, b]) => {
        out += esc(s.slice(pos, a)) + '<mark class="hl">' + esc(s.slice(a, b)) + '</mark>';
        pos = b;
    });
    return out + esc(s.slice(pos));
}

function _recPreview(msg) {
    const s = String(msg).replace(/\s+/g, ' ').trim();
    return s.length > REC_PREVIEW_CHARS
        ? s.slice(0, REC_PREVIEW_CHARS) + ' …'
        : s;
}

function _appendHit(h) {
    const tb = document.getElementById('search-tbody');
    if (!tb) return;
    // Each hit occupies TWO rows — the summary and its (hidden) detail — so
    // the hit index is half the row count, not the row count. Using the row
    // count made hit n claim index 2n: toggleHit() then opened the detail row
    // of a LATER hit and rendered a different record's fields into it, so the
    // reader was shown a record they had not clicked. Hit 0 worked by
    // coincidence (2×0 = 0), which is why it survived a two-row check.
    const i = tb.children.length / 2;
    const tr = document.createElement('tr');
    tr.innerHTML =
        `<td class="scol-time">${esc(formatDT(h.timestamp))}</td>` +
        `<td class="scol-source">${esc(h.source || '')}</td>` +
        `<td class="scol-level">${esc(h.level || '')}</td>` +
        `<td class="scol-record rec-msg">${_hlEsc(_recPreview(h.message || ''), _searchTerms)}</td>` +
        `<td class="scol-archive rec-archive">${esc(h.archive_file || '')}</td>` +
        `<td class="scol-act"><button class="btn-sm" data-act="toggleHit" data-arg="${i}">` +
        `${icon('eye', 14)} ${esc(t('btn_expand') || 'Expand')}</button></td>`;
    tb.appendChild(tr);
    const det = document.createElement('tr');
    det.className = 'hit-detail is-hidden';
    det.innerHTML = `<td colspan="${_searchColSpan}"><div class="hit-json" id="hit-json-${i}"></div></td>`;
    tb.appendChild(det);
    det._doc = h.doc;
    det._file = h.archive_file;
}

function toggleHit(i) {
    const tb = document.getElementById('search-tbody');
    const det = tb.children[Number(i) * 2 + 1];
    if (!det) return;
    const open = !det.classList.contains('is-hidden');
    det.classList.toggle('is-hidden', open);
    const btn = tb.children[Number(i) * 2].querySelector('button');
    if (btn) btn.innerHTML = open
        ? `${icon('eye', 14)} ${esc(t('btn_expand') || 'Expand')}`
        : `${icon('eye_closed', 14)} ${esc(t('btn_collapse') || 'Collapse')}`;
    if (!open) _renderHitJson(det, i);
}

// Expanding a record shows ALL of its fields. It used to stop at 12 with a
// "… N more fields (click to show)" link, on the theory that a 1,100-field
// record would swamp the page — but expanding is already the deliberate "show
// me everything" click, and making the reader click a second time to see the
// field they came for is the wrong trade. The box is height-capped in CSS
// instead, so a wide-schema record scrolls inside itself rather than burying
// the rest of the results.
function _renderHitJson(det, i) {
    const box = document.getElementById(`hit-json-${i}`);
    if (!box) return;
    const doc = det._doc || {};
    const keys = Object.keys(doc).filter(k => doc[k] !== null && doc[k] !== '');
    let body = '';
    keys.forEach((k, n) => {
        const v = doc[k];
        // A field filter matched this exact key: mark the whole value, and
        // the key with it. Keyword terms are highlighted inside any value.
        const want = _searchFilters[String(k).toLowerCase()];
        const isFilter = want !== undefined && String(v).toLowerCase() === String(want).toLowerCase();
        const raw = String(v);
        const shown = isFilter ? `<mark class="hl">${esc(raw)}</mark>`
                               : _hlEsc(raw, _searchTerms);
        const val = (typeof v === 'number' || typeof v === 'boolean')
            ? `<span class="j-num">${shown}</span>`
            : `<span class="j-str">"${shown}"</span>`;
        body += `  <span class="j-key${isFilter ? ' hl-key' : ''}">"${esc(k)}"</span>` +
                `<span class="j-p">:</span> ` +
                `${val}<span class="j-p">${n < keys.length - 1 ? ',' : ''}</span>\n`;
    });
    box.innerHTML =
        `<div class="hit-json-head"><span class="muted">${esc(
            (t('search_full_record') || 'Full record ({n} fields)').replace('{n}', keys.length))}</span>` +
        `<button class="btn-sm" data-act="copyHitJson" data-arg="${i}">${icon('copy', 14)} ${esc(t('btn_copy_json') || 'Copy JSON')}</button></div>` +
        `<pre><code><span class="j-p">{</span>\n${body}<span class="j-p">}</span></code></pre>` +
        `<div class="hit-json-src muted">${esc(t('search_from_archive') || 'From archive')} ` +
        `<code>${esc(det._file || '')}</code></div>`;
}

function copyHitJson(i) {
    const tb = document.getElementById('search-tbody');
    const det = tb.children[Number(i) * 2 + 1];
    if (!det) return;
    // copyText() already handles the clipboard + its own feedback.
    copyText(JSON.stringify(det._doc || {}, null, 2));
}

// ---- jt-glogarch's own operation log -------------------------------------
// Records who did what in THIS tool (deleted archives, changed settings, ran a
// search). Written since day one, but until now with no interface at all — the
// only way to read it was to open the SQLite file, which is no help to anyone
// doing a compliance review.
let _alogPage = 1, _alogActionsLoaded = false;
const ALOG_PAGE_SIZE = 100;

function auditTab(which) {
    const gl = document.getElementById('audit-graylog-pane');
    const app = document.getElementById('audit-app-pane');
    if (!gl || !app) return;
    const isApp = which === 'app';
    gl.classList.toggle('is-hidden', isApp);
    app.classList.toggle('is-hidden', !isApp);
    document.querySelectorAll('#audit-tabs .arch-tab').forEach(b =>
        b.classList.toggle('active', b.getAttribute('data-arg') === which));
    // The stat cards count GRAYLOG operations. Left visible above this tab
    // they would read as counts of what was done in this tool.
    const stats = document.getElementById('audit-graylog-stats');
    if (stats) stats.classList.toggle('is-hidden', isApp);
    if (isApp) loadAppAudit(1);
}

async function loadAppAuditStats() {
    let st;
    try { st = await fetchJSON(`${API}/logs/audit/stats`); } catch (e) { return; }
    if (!st || st.error) return;
    const sp = st.sparkline || {};
    [['alog-stat-total', st.total, sp.ops, '#6c63ff'], ['alog-stat-users', st.unique_users, sp.users, '#4caf50'],
     ['alog-stat-loginfail', st.login_failures, sp.login_failures, '#ff9800'], ['alog-stat-important', st.important, sp.important, '#f44336']]
        .forEach(([id, v, series, colour]) => {
            const card = document.getElementById(id);
            if (!card) return;
            card.querySelector('.card-value').textContent = formatNumber(v || 0);
            card.querySelectorAll('.sparkline-svg').forEach(x => x.remove());
            if (series) card.insertAdjacentHTML('beforeend', buildSparkSVG(series, colour, 'number'));
        });
}

async function loadAppAudit(page) {
    _alogPage = Math.max(1, Number(page) || 1);
    loadAppAuditStats();
    const q = new URLSearchParams({
        limit: ALOG_PAGE_SIZE, offset: (_alogPage - 1) * ALOG_PAGE_SIZE
    });
    const put = (id, key) => {
        const v = (document.getElementById(id) || {}).value;
        if (v) q.set(key, v);
    };
    put('alog-user', 'username');
    put('alog-action', 'action');
    put('alog-from', 'time_from');
    put('alog-to', 'time_to');

    let d;
    try {
        d = await fetchJSON(`${API}/logs/audit?${q}`);
    } catch (e) {
        showAlert(String(e));
        return;
    }

    if (!_alogActionsLoaded && Array.isArray(d.actions)) {
        _alogActionsLoaded = true;
        const sel = document.getElementById('alog-action');
        if (sel) {
            const keep = sel.value;
            sel.innerHTML = `<option value="">${esc(t('alog_all_actions') || 'All actions')}</option>` +
                d.actions.map(a => `<option value="${esc(a)}">${esc(a)}</option>`).join('');
            sel.value = keep;
        }
    }

    const tb = document.querySelector('#alog-table tbody');
    if (tb) {
        tb.innerHTML = (d.items || []).map(r => `<tr>
            <td class="u-nowrap">${esc(formatDT(r.timestamp))}</td>
            <td>${esc(r.username || '')}</td>
            <td>${esc(r.ip_address || '')}</td>
            <td><span class="alog-op">${esc(r.action || '')}</span></td>
            <td class="alog-detail">${esc(r.detail || '')}</td>
        </tr>`).join('') ||
        `<tr><td colspan="5" class="u023">${esc(t('alog_empty') || 'No entries')}</td></tr>`;
    }
    _renderAlogPagination(d.total || 0);
}

function _renderAlogPagination(total) {
    const el = document.getElementById('alog-pagination');
    if (!el) return;
    const pages = Math.max(1, Math.ceil(total / ALOG_PAGE_SIZE));
    if (pages <= 1) {
        el.innerHTML = `<span class="u023">${esc((t('alog_total') || '{n} entries')
            .replace('{n}', formatNumber(total)))}</span>`;
        return;
    }
    const btn = (p, label, on) =>
        `<button class="btn-sm${on ? ' btn-primary' : ''}" data-act="loadAppAudit" data-args="[${p}]">${esc(label)}</button>`;
    let html = btn(Math.max(1, _alogPage - 1), '‹');
    const from = Math.max(1, _alogPage - 2), to = Math.min(pages, from + 4);
    for (let p = from; p <= to; p++) html += ' ' + btn(p, String(p), p === _alogPage);
    html += ' ' + btn(Math.min(pages, _alogPage + 1), '›');
    html += ` <span class="u023">${esc((t('alog_total') || '{n} entries')
        .replace('{n}', formatNumber(total)))}</span>`;
    el.innerHTML = html;
}

// ---- Export ----
async function loadExportPage() {
    // Load current mode from server config
    try {
        const osStatus = await fetchJSON(`${API}/opensearch/status`);
        const modeSelect = document.getElementById('export-mode');
        if (modeSelect) modeSelect.value = osStatus.export_mode || 'api';
        onExportModeChange();
    } catch (e) {}

    // Load servers (from /api/servers — carries per-server Data Node flag).
    try {
        const servers = await fetchJSON(`${API}/servers`);
        const items = servers.items || [];
        window._exportServerDN = {};
        window._exportServerDNAccess = {};
        // Locked only while jt-glogarch has no Data Node certificate for it.
        items.forEach(s => {
            window._exportServerDN[s.name] = !!s.has_datanode && !s.datanode_access;
            window._exportServerDNAccess[s.name] = !!s.datanode_access;
        });
        const sel = document.getElementById('export-server');
        if (sel) {
            sel.innerHTML = items.map(s =>
                `<option value="${esc(s.name)}">${esc(s.name)} (${esc(s.url)})${s.has_datanode ? ' — Data Node' : ''}${s.datanode_access ? ' (beta)' : ''}</option>`).join('');
        }
        onExportServerChange();   // apply the Data Node lock for the initial server
    } catch (e) {}

    // Load streams and index sets
    try {
        const servers = await fetchJSON(`${API}/servers`);
        if (servers.items && servers.items.length > 0 && servers.items[0].connected) {
            loadExportStreams();
            loadExportIndexSets();
        }
    } catch (e) {}
}

async function loadExportStreams() {
    const div = document.getElementById('export-stream-list');
    if (div) div.innerHTML = `<span class="u022">${icon('refresh')} ${t('loading')}...</span>`;
    try {
        const data = await fetchJSON(`${API}/streams`);
        if (div && data.items) {
            div.innerHTML = data.items.map(s =>
                `<label><input type="checkbox" class="export-stream-check" value="${s.id}"> ${s.title || s.id}</label>`
            ).join('');
        }
    } catch (e) {
        if (div) div.innerHTML = `<span class="u018">${t('load_failed')}</span>`;
    }
}

// System index prefixes to exclude
const SYSTEM_INDEX_PREFIXES = ['gl-events', 'gl-system-events', 'gl-failures', 'investigation_', 'restored-archive'];

async function loadExportIndexSets() {
    const sel = document.getElementById('export-indexset');
    if (sel) sel.innerHTML = `<option>${t('loading')}...</option>`;
    try {
        const resp = await fetch(`${API}/index-sets`);
        const data = await resp.json();
        if (data.error) {
            if (sel) sel.innerHTML = `<option>${esc(data.error)}</option>`;
            return;
        }
        if (sel && data.items) {
            const filtered = data.items.filter(s =>
                !SYSTEM_INDEX_PREFIXES.some(p => s.index_prefix.startsWith(p))
            );
            sel.innerHTML = `<option value="" data-i18n-opt="opt_all_default">${esc(t('opt_all_default'))}</option>` +
                filtered.map(s =>
                    `<option value="${s.id}" data-prefix="${esc(s.index_prefix)}">${esc(s.title)} (${esc(s.index_prefix)})</option>`
                ).join('');
        }
    } catch (e) {
        if (sel) sel.innerHTML = `<option>${t('load_failed')}</option>`;
    }
    initCustomSelects();
}

// Also load into schedule form if present
async function loadSchedIndexSets() {
    const sel = document.getElementById('sched-indexset');
    if (!sel) return;
    sel.innerHTML = `<option>${t('loading')}...</option>`;
    try {
        const resp = await fetch(`${API}/index-sets`);
        const data = await resp.json();
        if (data.error) {
            sel.innerHTML = `<option>${esc(data.error)}</option>`;
            return;
        }
        if (data.items) {
            const filtered = data.items.filter(s =>
                !SYSTEM_INDEX_PREFIXES.some(p => s.index_prefix.startsWith(p))
            );
            sel.innerHTML = `<option value="" data-i18n-opt="opt_all_default">${esc(t('opt_all_default'))}</option>` +
                filtered.map(s =>
                    `<option value="${s.id}" data-prefix="${esc(s.index_prefix)}">${esc(s.title)} (${esc(s.index_prefix)})</option>`
                ).join('');
        }
    } catch (e) {
        sel.innerHTML = `<option>${t('load_failed')}</option>`;
    }
    initCustomSelects();
}

function onExportRangeChange() {
    const type = document.getElementById('export-range-type')?.value;
    document.getElementById('export-days-group').style.display = type === 'days' ? 'block' : 'none';
    document.getElementById('export-custom-group').style.display = type === 'custom' ? 'block' : 'none';
}

// Selected export server is a Data Node → OpenSearch Direct is unreachable, so
// lock the export to Graylog API (disable the OpenSearch option) instead of just
// warning about it. Falls back to enabling it for a standalone-OpenSearch server.
function onExportServerChange() {
    const srvSel = document.getElementById('export-server');
    const modeSel = document.getElementById('export-mode');
    if (!modeSel) return;
    const isDN = !!(srvSel && window._exportServerDN && window._exportServerDN[srvSel.value]);
    const osOpt = modeSel.querySelector('option[value="opensearch"]');
    if (osOpt) osOpt.disabled = isDN;
    if (isDN && modeSel.value === 'opensearch') modeSel.value = 'api';
    onExportModeChange();
}

function _selectedExportServerIsDN() {
    const srvSel = document.getElementById('export-server');
    return !!(srvSel && window._exportServerDN && window._exportServerDN[srvSel.value]);
}

// Graylog heap -> API export speed (most customers run ONE
// Graylog, often with a small heap). Graylog keeps every API search result 5
// minutes, so on one node the heap sets the speed (~200 msg/s per GB, measured).
// Shown only for API mode on a heap under 4 GB; anything unreadable shows nothing.
// ---- Hardware sizing card ----
function _szRow(label, value, rec, ok, sub, badText) {
    const tag = ok == null ? ''
        : `<span class="sz-tag ${ok ? 'ok' : 'bad'}">${icon(ok ? 'check' : 'close', 13)}` +
          `${esc(ok ? t('sz_enough') : (badText || t('sz_short')))}</span>`;
    return `<div class="sz-row"><div class="sz-k">${esc(label)}</div><div class="sz-v">` +
        `<span class="sz-val">${esc(value)}</span>` +
        (rec ? `<span class="sz-rec">${esc(rec)}</span>` : '') + tag +
        (sub || '') + `</div></div>`;
}

function _szHead(n) {
    const ok = n === 0;
    return `<div class="sz-head ${ok ? 'ok' : 'bad'}" data-n="${n}">${icon(ok ? 'check' : 'warning', 16)}` +
        `<span>${esc(ok ? t('sz_all_ok') : t('sz_todo').replace('{n}', n))}</span></div>`;
}

function renderSizingCard(sz) {
    const cur = sz.current || {}, det = sz.detected || {}, rec = sz.recommended || {};
    const W = new Set(sz.warnings || []);
    const q = v => (v != null ? v : '?');
    let rows = '';
    rows += _szRow(t('sz_ram'), `${q(cur.ram_gb)} GB`, t('sz_rec').replace('{v}', `${rec.ram_gb} GB`),
                   cur.ram_gb != null ? !W.has('ram_below_recommended') : null);
    rows += _szRow(t('sz_cpu'), t('sz_cores').replace('{n}', q(cur.cpu_count)),
                   t('sz_rec').replace('{v}', t('sz_cores').replace('{n}', rec.cpu_cores)),
                   cur.cpu_count != null ? !W.has('cores_below_recommended') : null);
    if (W.has('swap_in_use')) {
        rows += _szRow(t('sz_swap'), t('sz_swap_used').replace('{mb}', formatNumber(cur.swap_used_mb || 0)), '', false,
                       '', t('sz_swap_bad'));
    }
    if (sz.colocated) {
        const heapBad = W.has('jvm_heaps_too_large');
        if (det.graylog_heap_gb != null) {
            rows += _szRow(t('sz_gl_heap'), `${det.graylog_heap_gb} GB`,
                           rec.graylog_heap_gb ? t('sz_rec').replace('{v}', `${rec.graylog_heap_gb} GB`) : '',
                           !(heapBad || W.has('graylog_heap_low')));
        }
        if (det.opensearch_heap_gb != null) {
            rows += _szRow(t('sz_os_heap'), `${det.opensearch_heap_gb} GB`,
                           rec.opensearch_heap_gb ? t('sz_rec').replace('{v}', `${rec.opensearch_heap_gb} GB`) : '',
                           !heapBad, `<div class="sz-sub">${esc(t('sz_xms'))}</div>`);
        }
    } else {
        rows += _szRow(t('sz_colocated'), t('sz_colocated_none'), '', null).replace('class="sz-row"', 'class="sz-row sz-text"');
    }
    const ad = sz.archive_disk;
    if (ad && ad.available) {
        const holds = ad.months_current_disk_holds, months = ad.retention_months;
        let sub = '';
        if (holds != null && months) {
            const w = Math.max(1, Math.min(100, Math.round(holds / months * 100)));
            sub += `<div class="sz-barwrap"><svg class="sz-bar" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true">` +
                   `<rect class="sz-bar-bg" width="100" height="6"/>` +
                   `<rect class="sz-bar-fg ${ad.sufficient === false ? 'bad' : 'ok'}" width="${w}" height="6"/></svg></div>` +
                   `<div class="sz-sub">${esc(t('sz_disk_holds').replace('{holds}', formatNumber(holds))
                                                               .replace('{months}', formatNumber(months)))}</div>`;
        }
        sub += `<div class="sz-sub">${esc(t('sz_disk_rate').replace('{rate}', formatBytes(ad.bytes_per_month))
                                                       .replace('{days}', formatNumber(ad.retention_days)))}</div>`;
        rows += _szRow(t('sz_disk'), ad.current_total_bytes ? formatBytes(ad.current_total_bytes) : '?',
                       t('sz_disk_need').replace('{need}', formatBytes(ad.required_bytes)),
                       ad.sufficient == null ? null : ad.sufficient, sub)
                .replace('class="sz-row"', 'class="sz-row sz-wide"');
    }
    // Only what someone has to DO; RAM / CPU shortfalls already show on their rows.
    const A = {
        swap_in_use: t('sizing_w_swap').replace('{mb}', formatNumber(cur.swap_used_mb || 0)),
        jvm_heaps_too_large: t('sizing_w_heaps'),
        graylog_heap_low: t('sizing_w_glheap'),
        archive_disk_below_retention: t('sizing_w_archdisk'),
    };
    const acts = (sz.warnings || []).map(w => A[w]).filter(Boolean);
    let html = _szHead((sz.warnings || []).length);
    html += `<div class="sz-rows">${rows}</div>`;
    html += `<div class="sz-actions${acts.length ? '' : ' is-hidden'}">` +
            acts.map(a => `<div class="sz-act">${icon('warning', 15)}<span>${esc(a)}</span></div>`).join('') + `</div>`;
    if (sz.colocated) {
        html += `<details class="sz-more"><summary>${esc(t('sz_import'))}</summary>` +
                `<div>${esc(t('sizing_import_gelf'))}</div><div>${esc(t('sizing_import_bulk'))}</div></details>`;
    }
    html += `<div class="sz-basis">${esc(t('sz_basis').replace('{n}', formatNumber(sz.archive_count || 0)))}</div>`;
    return html;
}

function sizingAddAction(el, text) {
    const box = el.querySelector('.sz-actions');
    if (!box) return;
    box.insertAdjacentHTML('beforeend', `<div class="sz-act">${icon('warning', 15)}<span>${esc(text)}</span></div>`);
    box.classList.remove('is-hidden');
    const head = el.querySelector('.sz-head');
    if (head) head.outerHTML = _szHead((parseInt(head.dataset.n, 10) || 0) + 1);
}

function apiHeapText(r) {
    const day = Math.round((r.per_day || 0) / 100000) * 100000;
    return t('api_heap_hint').replace('{heap}', r.heap_max_gb)
        .replace('{rate}', formatNumber(r.per_sec)).replace('{day}', formatNumber(day));
}

async function showApiHeapHint(elId, server, mode) {
    const el = document.getElementById(elId);
    if (!el) return;
    const want = `${server}|${mode}`;
    el.dataset.want = want;             // a slower answer for an earlier choice must not win
    el.textContent = '';
    el.style.display = 'none';
    if (mode !== 'api') return;
    let r;
    try {
        r = await fetchJSON(`${API}/servers/api-heap?server=${encodeURIComponent(server || '')}`);
    } catch (e) { return; }
    if (el.dataset.want !== want || !r || !r.available || !r.heap_bound) return;
    el.textContent = apiHeapText(r);
    el.style.color = 'var(--warning)';
    el.style.display = 'block';
}

function refreshSchedHeapHint() {
    showApiHeapHint('sched-heap-hint', document.getElementById('sched-server')?.value || '',
                    document.getElementById('sched-mode')?.value || 'api');
}

function onExportModeChange() {
    const mode = document.getElementById('export-mode')?.value;
    const streamGroup = document.getElementById('export-stream-group');
    const hint = document.getElementById('export-mode-hint');
    const coverage = document.getElementById('export-mode-coverage');
    const rangeGroup = document.getElementById('export-range-type')?.closest('.form-group');
    const daysGroup = document.getElementById('export-days-group');
    const customGroup = document.getElementById('export-custom-group');
    if (streamGroup) streamGroup.style.display = mode === 'api' ? 'block' : 'none';
    if (hint) {
        let hintText = mode === 'api' ? t('export_mode_api_hint') : t('export_mode_os_hint');
        const dn = _selectedExportServerIsDN();
        // Data Node: OpenSearch Direct is disabled → explain why the export is
        // locked to Graylog API. Also keep the plain warning if OS is somehow shown.
        const srvSel2 = document.getElementById('export-server');
        const dnAccess = !!(srvSel2 && window._exportServerDNAccess && window._exportServerDNAccess[srvSel2.value]);
        if (dn || (mode === 'opensearch' && window._hasDataNode && !dnAccess)) {
            hintText += '\n\n' + t('datanode_warning');
        } else if (mode === 'opensearch' && dnAccess) {
            hintText += '\n\n' + t('datanode_beta_hint');
        }
        hint.textContent = hintText;
        hint.style.color = (dn || mode === 'opensearch') ? 'var(--warning)' : '';
    }
    showApiHeapHint('export-heap-hint', document.getElementById('export-server')?.value || '', mode);
    // OpenSearch: hide time range selector, show index picker in coverage
    if (rangeGroup) rangeGroup.style.display = mode === 'api' ? 'block' : 'none';
    if (daysGroup) daysGroup.style.display = mode === 'api' ? 'block' : 'none';
    if (customGroup) customGroup.style.display = 'none';
    if (coverage) {
        coverage.style.display = 'block';
        coverage.dataset.wantMode = mode;   // guard against async load races
        if (mode === 'opensearch') {
            loadOsCoverage(coverage);
        } else {
            loadApiCoverage(coverage);
        }
    }
}

async function loadApiCoverage(el) {
    const _want = el.dataset.wantMode;
    el.innerHTML = `<span class="spinner-text">${t('loading')}...</span>`;
    try {
        const status = await fetchJSON(`${API}/status`);
        if (el.dataset.wantMode !== _want) return;   // mode switched mid-fetch
        const stats = status.archive_stats || {};
        if (!stats.earliest || !stats.latest) {
            el.innerHTML = `<div class="coverage-box"><span class="u022">${t('log_no_data')}</span></div>`;
            return;
        }

        const earliest = new Date(stats.earliest);
        const latest = new Date(stats.latest);
        const now = new Date();
        const totalSpan = now - earliest || 1;

        let html = '<div class="coverage-box">';
        html += `<div class="u081">${icon('archive')} ${t('api_coverage_title')}</div>`;

        // Timeline bar
        html += '<div class="timeline-bar u097">';
        // Archived range
        const archivedWidth = ((latest - earliest) / totalSpan) * 100;
        html += `<div class="timeline-segment" data-style="left:0;width:${archivedWidth}%;background:var(--success);opacity:0.7" title="${t('api_archived')}"></div>`;
        // Gap (not yet archived)
        if (latest < now) {
            const gapLeft = archivedWidth;
            const gapWidth = 100 - archivedWidth;
            html += `<div class="timeline-segment" data-style="left:${gapLeft}%;width:${gapWidth}%;background:var(--danger);opacity:0.3" title="${t('api_not_archived')}"></div>`;
        }
        html += '</div>';

        // Labels — positioned to match timeline bar
        const fmtShort = (iso) => { const d = new Date(iso); const p = n => String(n).padStart(2,'0'); return `${d.getFullYear()}/${p(d.getMonth()+1)}/${p(d.getDate())}`; };
        html += '<div class="u137">';
        html += `<span class="u132">${t('api_earliest')}<br>${fmtShort(stats.earliest)}</span>`;
        // Position "latest" label at the end of the green bar
        const latestPos = Math.min(archivedWidth, 85); // cap so it doesn't overlap "now"
        html += `<span data-style="position:absolute;left:${latestPos}%;transform:translateX(-50%);text-align:center;font-weight:600;color:var(--success)">${t('api_latest')}<br>${fmtShort(stats.latest)}</span>`;
        html += `<span class="u133">${t('api_now')}</span>`;
        html += '</div>';

        // Stats
        html += `<div class="u050">`;
        html += `<span><span class="u062"></span>${t('api_archived')}: ${formatNumber(stats.total)} ${t('nav_archives').toLowerCase()}, ${formatNumber(stats.total_messages)} ${t('unit_records')}</span>`;
        if (latest < now) {
            const gapHours = Math.round((now - latest) / 3600000);
            html += `<span><span class="u061"></span>${t('api_not_archived')}: ~${gapHours}h</span>`;
        }
        html += '</div>';

        html += '</div>';
        el.innerHTML = html;
    } catch (e) {
        el.innerHTML = `<div class="coverage-box u018">${t('load_failed')}</div>`;
    }
}

async function loadOsCoverage(el) {
    const _want = el.dataset.wantMode;
    el.innerHTML = `<span class="spinner-text">${t('loading')}...</span>`;
    try {
        // Use selected index set prefix if available
        const isetSel = document.getElementById('export-indexset') || document.getElementById('sched-indexset');
        const selectedOpt = isetSel?.selectedOptions?.[0];
        const prefix = selectedOpt?.getAttribute('data-prefix') || '';
        // the server chosen in this form (export page or schedule dialog): its own OpenSearch
        const srvEl = document.getElementById(el.closest('#sched-modal') ? 'sched-server' : 'export-server');
        const params = new URLSearchParams();
        if (prefix) params.set('prefix', prefix);
        if (srvEl && srvEl.value) params.set('server', srvEl.value);
        const qs = params.toString() ? `?${params}` : '';
        const osData = await fetchJSON(`${API}/opensearch/indices${qs}`);
        if (el.dataset.wantMode !== _want) return;   // mode switched mid-fetch
        if (!osData.indices || osData.indices.length === 0) {
            el.innerHTML = `<div class="coverage-box"><span class="u018">${t('os_no_indices')}</span></div>`;
            return;
        }

        const indices = osData.indices;
        const active = osData.active_index || '';

        // Build timeline
        let html = '<div class="coverage-box">';
        html += `<div class="u081">${icon('db')} ${t('os_available_indices')} (${indices.length})</div>`;
        html += '<div class="coverage-timeline">';

        // Find time range
        const allDates = indices.filter(i => i.min_ts && i.max_ts);
        if (allDates.length === 0) {
            html += `<span class="u022">${t('os_no_time_data')}</span>`;
        } else {
            const minTime = new Date(Math.min(...allDates.map(i => new Date(i.min_ts))));
            const maxTime = new Date(Math.max(...allDates.map(i => new Date(i.max_ts))));
            const totalSpan = maxTime - minTime || 1;

            // Today marker
            const now = new Date();

            html += '<div class="timeline-bar">';

            allDates.forEach(idx => {
                const start = new Date(idx.min_ts);
                const end = new Date(idx.max_ts);
                const left = ((start - minTime) / totalSpan) * 100;
                const width = Math.max(((end - start) / totalSpan) * 100, 1);
                const isActive = idx.index === active;
                const color = isActive ? 'var(--warning)' : 'var(--accent)';
                const label = `${idx.index} (${formatNumber(idx.docs_count)} docs)`;
                html += `<div class="timeline-segment" data-style="left:${left}%;width:${width}%;background:${color}" title="${label}"></div>`;
            });

            html += '</div>';

            // Index list (read-only display)
            const exportable = allDates.filter(i => i.index !== active);
            html += `<div class="os-index-list u115">`;
            allDates.forEach(idx => {
                const isActive = idx.index === active;
                const shortName = idx.index.replace(/.*_/, '#');
                const start = new Date(idx.min_ts);
                const end = new Date(idx.max_ts);
                const pad = n => String(n).padStart(2, '0');
                const dateRange = `${pad(start.getMonth()+1)}/${pad(start.getDate())} ~ ${pad(end.getMonth()+1)}/${pad(end.getDate())}`;
                const ic = isActive ? icon('clock') : icon('archive');
                html += `<div class="os-index-item ${isActive ? 'os-index-active' : ''}" title="${esc(idx.index)}">
                    <span>${ic} ${shortName}</span>
                    <span class="os-index-date">${dateRange}</span>
                    ${isActive ? '<span class="os-index-tag">' + t('os_active_skip') + '</span>' : '<span></span>'}
                    <span class="os-index-docs">${formatNumber(idx.docs_count)}</span>
                </div>`;
            });
            html += '</div>';

            // Keep N indices input — prominent
            html += `<div class="u107">
                <div class="u038">
                    <label class="u088">${icon('archive')} ${t('os_keep_recent')}</label>
                    <input class="u161" type="number" id="os-keep-n" value="${exportable.length}" min="1"
                       data-all="${exportable.length}">
                    <span class="u090"> ${t('os_of_exportable').replace('{n}', exportable.length)}</span>
                </div>
                <small class="form-hint u113">${t('os_keep_recent_hint')}</small>
            </div>`;

            // Legend
            html += '<div class="u049">';
            html += `<span><span class="u060"></span>${t('os_exportable')}</span>`;
            html += `<span><span class="u063"></span>${t('os_active_skip')}</span>`;
            html += `<span class="u018">${t('os_not_available')}</span>`;
            html += '</div>';
        }

        html += '</div></div>';
        el.innerHTML = html;
    } catch (e) {
        el.innerHTML = `<div class="coverage-box u018">${t('load_failed')}</div>`;
    }
}

async function startExport() {
    const mode = document.getElementById('export-mode')?.value || 'api';
    const server = document.getElementById('export-server')?.value;
    const rangeType = document.getElementById('export-range-type')?.value || 'days';
    const from = document.getElementById('export-from')?.value;
    const to = document.getElementById('export-to')?.value;
    const days = document.getElementById('export-days')?.value;
    const resume = document.getElementById('export-resume')?.checked;
    const indexSet = document.getElementById('export-indexset')?.value;

    const streamChecks = document.querySelectorAll('.export-stream-check:checked');
    const streams = Array.from(streamChecks).map(c => c.value);

    if (rangeType === 'days' && !days) { showConfirm(icon('warning'), t('export_days') + ' is required', null); return; }
    if (rangeType === 'custom' && !from) { showConfirm(icon('warning'), t('alert_set_start_time'), null); return; }

    const body = {
        mode: mode,
        server: server,
        time_from: (rangeType === 'custom' && from) ? new Date(from).toISOString().replace('.000Z', 'Z') : null,
        time_to: (rangeType === 'custom' && to) ? new Date(to).toISOString().replace('.000Z', 'Z') : null,
        days: rangeType === 'days' ? parseInt(days) : null,
        resume: resume,
        index_set: indexSet || null,
        streams: streams.length > 0 ? streams : null,
    };
    // "Export recent N indices" (OpenSearch Direct): shown since it existed, never sent until 1.34.
    // Only a number below "all exportable" is sent, so an untouched form exports what it always did,
    // and only for one chosen index set: the list it counts is that set's (the exporter applies N
    // to every set, so with "all index sets" it would not be what the form showed).
    const keepEl = document.getElementById('os-keep-n');
    const keep = keepEl ? parseInt(keepEl.value, 10) : NaN;
    if (mode === 'opensearch' && indexSet && keepEl && keep >= 1 && keep < parseInt(keepEl.dataset.all || '0', 10)) {
        body.keep_indices = keep;
    }

    // Disable button
    const btn = document.querySelector('[data-act="startExport"]');
    if (btn) { btn.disabled = true; btn.style.opacity = '0.5'; btn.innerHTML = `<span class="spinner-text">${t('loading')}...</span>`; }

    const result = await fetchJSON(`${API}/export`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(body),
    });

    const resetBtn = () => { if (btn) { btn.disabled = false; btn.style.opacity = '1'; btn.innerHTML = `${icon('play')} ${t('btn_start_export')}`; } };

    if (result.job_id) {
        document.getElementById('export-progress').style.display = 'block';
        document.getElementById('export-progress-text').textContent = t('loading') + '...';
        // Poll immediately once, then start watchJob
        setTimeout(async () => {
            try {
                const job = await fetchJSON(`${API}/jobs/${result.job_id}`);
                if (job && (job.status === 'completed' || job.status === 'failed')) {
                    // Already done — show result directly
                    const bar = document.getElementById('export-progress-bar');
                    const text = document.getElementById('export-progress-text');
                    if (bar) bar.style.width = '100%';
                    if (job.status === 'failed') {
                        if (text) text.innerHTML = `<span class="status-failed">${t('progress_error')}${esc(jobNote(job.error_message))}</span>`;
                    } else if ((job.messages_done || 0) === 0) {
                        if (text) text.innerHTML = `<span class="u030">${t('export_no_data')}</span>`;
                    } else {
                        if (text) text.innerHTML = `<span class="status-completed">${t('progress_completed')} (${formatNumber(job.messages_done)} ${t('unit_records')})</span>`;
                    }
                    resetBtn();
                    return;
                }
            } catch(e) {}
            // Not done yet — use watchJob for ongoing progress
            watchJob(result.job_id, 'export', resetBtn);
        }, 1500);
    } else {
        resetBtn();
        document.getElementById('export-progress').style.display = 'block';
        document.getElementById('export-progress-text').innerHTML = `<span class="status-failed">${esc(result.error || 'Failed')}</span>`;
    }
}

// ---- Import ----
// Import page removed — import is done via batch actions on the Archives page

// ---- Jobs ----
// Colored chip summarising an OpenSearch export's index-set coverage
// (from the job's structured `result`). Green = all covered; amber = some skipped.
function coverageChip(job) {
    const r = job && job.result;
    // A cancelled run never covered "all index sets" — it covered whatever
    // Phase B reached. The server omits index_sets_covered for it; this guard
    // holds even for rows written by an older version.
    if (job && job.status === 'cancelled') return '';
    if (!r || r.index_sets_covered === undefined || r.index_sets_covered === null) return '';
    const skipped = r.index_sets_skipped || [];
    if (skipped.length === 0) {
        // Graylog's own Events / System Events sets hold no ingested logs, so
        // leaving them out is still full coverage — green, named in the hint.
        const internal = r.index_sets_internal || [];
        const hint = internal.length
            ? `${t('job_cov_internal_hint')}: ${esc(internal.join(', '))}`
            : t('job_cov_all_hint');
        return `<span class="cov-chip cov-ok" title="${hint}">&#10003; ${t('job_cov_all')}</span>`;
    }
    return `<span class="cov-chip cov-warn" title="${t('job_cov_partial_hint')}: ${esc(skipped.join(', '))}">&#9888; ${skipped.length} ${t('job_cov_partial')}</span>`;
}

async function loadJobs() {
    const tbody = document.querySelector('#jobs-table tbody');
    if (!tbody) return;
    const data = await fetchJSON(`${API}/jobs?limit=100`);
    if (rowsUnread('#jobs-table', data)) return;
    // This runs on a timer now, so keep whatever column the operator sorted by.
    const sortedTh = document.querySelector('#jobs-table thead th.sort-asc, #jobs-table thead th.sort-desc');
    const sortDesc = !!(sortedTh && sortedTh.classList.contains('sort-desc'));
    tbody.innerHTML = data.items.map(j => {
        const isRunning = j.status === 'running' || j.status === 'pending';
        const cancelBtn = isRunning
            ? `<button class="btn-sm btn-danger" data-act="cancelJob" data-arg="${j.id}" data-i18n="btn_cancel" data-icon="close">Cancel</button>`
            : '';
        // One-click retry: an import that hit indexer failures (fields now
        // auto-pinned as string) can be re-run to recover them. Bulk-preferred
        // (dedups); shown only when we still have the job's archive list.
        const _em = j.error_message || '';
        const canRetry = (j.job_type === 'import') && !isRunning
            && j.retry_config && (j.retry_config.archive_ids || []).length
            && (j.status === 'failed' || _em.indexOf('indexer failures') !== -1 || _em.indexOf('Compliance') !== -1);
        const retryBtn = canRetry
            ? `<button class="btn-sm btn-secondary" data-act="retryImport" data-arg="${j.id}" title="${esc(t('retry_import_hint'))}">${icon('refresh', 14)} ${t('retry_import')}</button>`
            : '';
        // Records display with context
        let recordsHtml;
        if (j.status === 'completed' && j.messages_done === 0 && !j.error_message) {
            recordsHtml = `<span class="u024">${t('job_no_new_data')}</span>`;
        } else {
            recordsHtml = formatRecords(j.messages_done, j.messages_total, j.job_type);
        }

        // Source + mode badges
        const srcParts = (j.source || '').split(':');
        const srcType = srcParts[0] || '';
        const srcMode = srcParts[1] || '';
        let srcHtml = '';
        if (srcType === 'scheduled') srcHtml += `<span class="job-badge job-badge-sched">${t('job_scheduled')}</span> `;
        else if (srcType === 'manual') srcHtml += `<span class="job-badge job-badge-manual">${t('job_manual')}</span> `;
        if (srcMode === 'api') srcHtml += `<span class="job-badge u002">API</span>`;
        else if (srcMode === 'opensearch') srcHtml += `<span class="job-badge u001">OpenSearch</span>`;
        else if (srcType && !srcMode) srcHtml += `<span class="job-badge u002">API</span>`;

        return `<tr class="${j.status === 'completed' && j.messages_done === 0 ? 'job-row-dim' : ''}">
            <td title="${j.id}">${j.id.substring(0, 8)}</td>
            <td>${esc(jobTypeName(j.job_type))} ${srcHtml}</td>
            <td>${statusBadge(j.status)}${jobPausedLabel(j) ? `<div class="job-paused" title="${esc(jobNote(j.current_detail))}">⏸ ${esc(jobPausedLabel(j))}</div>` : ''}</td>
            <td class="u149">
                <div class="progress-bar u155">
                    <div class="progress-fill" data-style="width:${j.progress_pct}%"></div>
                </div> ${j.progress_pct.toFixed(0)}%
                ${j.current_detail && j.status === 'running' ? `<div class="u074" title="${esc(jobNote(j.current_detail))}">${esc(jobNote(j.current_detail))}</div>` : ''}
            </td>
            <td class="u147">${recordsHtml}</td>
            <td class="u-nowrap">${formatDT2(j.started_at)}</td>
            <td class="u-nowrap">${formatDT2(j.completed_at)}</td>
            <td class="u-nowrap">${elapsedWithEta(j)}</td>
            <td data-style="color:${j.status === 'failed' || (j.error_message || '').indexOf('Compliance violation') !== -1 || (j.error_message || '').indexOf('Interrupted') !== -1 ? 'var(--danger)' : (j.error_message || '').indexOf('Skipped') !== -1 ? 'var(--text-muted)' : 'var(--text-muted)'};font-size:0.85em;max-width:220px;overflow:hidden;text-overflow:ellipsis" title="${esc(jobNote(j.error_message))}"><div class="job-note">${coverageChip(j)}${esc(jobNote(j.error_message))}</div></td>
            <td>${cancelBtn}${retryBtn}</td>
        </tr>`;
    }).join('');
    applyI18n();
    if (sortedTh) {
        // sortTable() flips the direction it finds, so set the opposite first.
        sortedTh.classList.remove('sort-asc', 'sort-desc');
        if (sortDesc) sortedTh.classList.add('sort-asc');
        sortTable(sortedTh);
    }
}

// Job lists refresh themselves. The Task Log and the dashboard's
// Recent Jobs used to be rendered ONCE, when the page was opened: each
// administrator saw the state of the moment THEY loaded it, so one saw a job
// "running" while another saw it stopped, and a healthy job's frozen counter
// read as a hang — which is how admins ended up cancelling each other's work.
let _jobsPollTimer = null;
function startJobsPoll(refresh) {
    if (_jobsPollTimer) clearInterval(_jobsPollTimer);
    const tick = () => {
        if (document.visibilityState !== 'visible') return;
        // never redraw underneath an open confirmation (e.g. Cancel)
        const confirm = document.getElementById('global-confirm-modal');
        if (confirm && confirm.style.display === 'flex') return;
        refresh();
    };
    _jobsPollTimer = setInterval(tick, 5000);
    document.addEventListener('visibilitychange', tick);
}

const JOB_ENDED_STATUSES = ['completed', 'failed', 'cancelled'];

function jobStatusText(status) {
    const key = 'job_st_' + status;
    const v = t(key);
    return v === key ? status : v;
}

function _showJobAlreadyEnded(status) {
    showConfirm(`${icon('check')} ${esc(t('job_not_running_title'))}`,
        esc(t('job_not_running_msg').replace('{status}', jobStatusText(status))), null);
    loadJobs();
}

async function cancelJob(jobId) {
    // The row that was clicked may be minutes or hours old, and another
    // administrator may have acted since. Read the job's state NOW and confirm
    // against that — never against the snapshot on this screen.
    const j = await fetchJSON(`${API}/jobs/${encodeURIComponent(jobId)}`);
    if (!j || j.error || !j.status) {
        showAlert(esc((j && j.error) || t('unknown_error')));
        return;
    }
    if (JOB_ENDED_STATUSES.includes(j.status)) {
        _showJobAlreadyEnded(j.status);
        return;
    }
    const rows = [
        [t('th_type'), esc(jobTypeName(j.job_type)) + (j.source ? ' · ' + esc(j.source) : '')],
        [t('th_status'), esc(jobStatusText(j.status))],
        [t('th_progress'), `${Number(j.progress_pct || 0).toFixed(0)}%`],
        [t('th_messages'), formatRecords(j.messages_done, j.messages_total, j.job_type)],
        [t('th_started'), esc(formatDT(j.started_at))],
        [t('th_elapsed'), esc(formatElapsed(j.started_at))],
    ];
    const paused = jobPausedLabel(j);
    if (paused) rows.push(['⏸', esc(paused)]);
    if (j.current_detail) rows.push(['', esc(jobNote(j.current_detail))]);
    const table = `<table class="cancel-live">${rows.map(([k, v]) =>
        `<tr><td>${esc(k)}</td><td>${v}</td></tr>`).join('')}</table>`;
    showConfirm(
        `${icon('trash')} ${esc(t('cancel_live_title'))}`,
        `<span>${esc(t('cancel_live_state'))}</span>${table}<span class="cancel-live-warn">${esc(t('cancel_live_warn'))}</span>`,
        async () => {
            const r = await fetchJSON(`${API}/jobs/${encodeURIComponent(jobId)}/cancel`, {method: 'POST'});
            if (r && r.error && JOB_ENDED_STATUSES.includes(r.status)) {
                _showJobAlreadyEnded(r.status);
                return;
            }
            loadJobs();
        }
    );
}

// One-click retry of a failed import: re-imports that job's archives with its
// target. The mode follows what actually reached the target, because only Bulk
// dedups (by gl2_message_id) and GELF never forwards that id (gelf/sender.py
// SKIP_FIELDS), so a GELF-indexed message cannot be recognised by either mode:
//   - nothing was imported (a preflight abort, 0 sent): same mode, no duplicates
//   - a Bulk job: Bulk again, only the missing documents are added
//   - a GELF job that sent some: GELF again (same destination), with a
//     duplicate warning. Switching it to Bulk used to promise "no duplicates"
//     while writing every message again into another index set.
// The offending fields were already auto-pinned as string during the first run.
async function _retryPlan(jobId) {
    const j = await fetchJSON(`${API}/jobs/${encodeURIComponent(jobId)}`);
    const rc = (j && j.retry_config) || {};
    const ids = rc.archive_ids || [];
    let dn = window._hasDataNode;
    if (dn === undefined) {
        try { const s = await fetchJSON(`${API}/servers`); dn = (s.items || []).some(x => x.has_datanode && !x.datanode_access); window._hasDataNode = dn; }
        catch (e) { dn = false; }
    }
    const sent = Number((j && j.messages_done) || 0);
    const mode = (rc.mode === 'bulk' && !dn) ? 'bulk' : 'gelf';
    let key;
    if (sent === 0) key = 'retry_confirm_same';
    else if (mode === 'bulk') key = 'retry_confirm_bulk';
    else if (rc.mode === 'bulk') key = 'retry_confirm_gelf';      // a Bulk job, but Bulk is unavailable now
    else key = 'retry_confirm_gelf_dup';
    const msg = t(key).replace('{n}', formatNumber(ids.length)).replace('{done}', formatNumber(sent))
        .replace('{mode}', mode === 'bulk' ? 'Bulk' : 'GELF');
    return {ids, rc, mode, msg};
}

function _openRetryImport(plan) {
    const {ids, rc, mode} = plan;
    window._batchImportIds = ids;
    _importArchiveId = null;
    const modal = document.getElementById('import-modal');
    document.getElementById('modal-import-result').innerHTML = '';
    const form = document.getElementById('import-modal-form');
    if (form && !_activeImportJobId) form.style.display = 'block';
    modal.style.display = 'flex';
    applyI18n();
    // The job's own target goes in BEFORE the stored defaults load: the
    // autofill only fills fields that are still empty.
    const setv = (id, v) => { const el = document.getElementById(id); if (el && v) el.value = v; };
    setv('modal-target-api-url', rc.target_api_url);
    setv('modal-gelf-host', rc.gelf_host);
    setv('modal-gelf-protocol', rc.gelf_protocol);
    if (rc.gelf_port) setv('modal-gelf-port', String(rc.gelf_port));
    _autofillImportModal();
    _applyImportDataNodeLock().then(() => {
        const radio = document.querySelector(`input[name="import-mode"][value="${mode}"]`);
        if (radio && !radio.disabled) { radio.checked = true; onImportModeChange(mode); }
    });
    setTimeout(estimateImportCapacity, 400);
}

async function retryImport(jobId) {
    const plan = await _retryPlan(jobId);
    if (!plan.ids.length) { showAlert(t('retry_no_archives')); return; }
    showConfirm(`${icon('refresh')} ${t('retry_import')}`, plan.msg, () => {
        // The import dialog lives on the Archives page. Job History has no
        // #import-modal, and opening it there threw, so Confirm did nothing
        // (v1.13.35-1.16.3).
        if (!document.getElementById('import-modal')) {
            window.location.href = `/archives?retry_import=${encodeURIComponent(jobId)}`;
            return;
        }
        _openRetryImport(plan);
    });
}

// Archives page opened from Job History's Retry: the operator already
// confirmed there, so open the dialog straight away (once — the parameter is
// dropped so a reload does not reopen it).
async function _resumeRetryImport() {
    const jobId = new URLSearchParams(window.location.search).get('retry_import');
    if (!jobId) return;
    history.replaceState(null, '', window.location.pathname);
    const plan = await _retryPlan(jobId);
    if (!plan.ids.length) { showAlert(t('retry_no_archives')); return; }
    _openRetryImport(plan);
}

// ---- Schedules ----
async function loadSchedules() {
    // Load schedule list + running jobs
    const [data, jobsData] = await Promise.all([
        fetchJSON(`${API}/schedules`),
        fetchJSON(`${API}/jobs?limit=5`),
    ]);
    const tbody = document.querySelector('#schedules-table tbody');
    if (!tbody || rowsUnread('#schedules-table', data)) return;
    // Build a map of running export jobs keyed by schedule name. The job's
    // `source` field is "{manual|scheduled}:{api|opensearch}:{schedule_name}".
    // Two-part values ("manual:api" / "scheduled:api" without a schedule
    // name) belong to /export-page runs and are not attached to any
    // schedule row.
    const runningBySchedule = {};
    let anyRunningExport = false;
    (jobsData.items || []).forEach(j => {
        if (j.status === 'running' && j.job_type === 'export' && j.progress_pct < 100) {
            anyRunningExport = true;
            const schedName = (j.source || '').split(':')[2];
            if (schedName) runningBySchedule[schedName] = j;
        }
    });

    tbody.innerHTML = data.items.map(s => {
        const c = s.config || {};
        let modeHtml = '-';
        let configHtml = '';
        if (s.job_type === 'export') {
            const mode = c.mode === 'opensearch' ? 'OpenSearch' : 'API';
            const serverName = c.server || window._defaultServerName || '';
            const serverLabel = serverName ? `<span class="host-label u076">${esc(serverName)}</span>` : '';
            modeHtml = `${serverLabel}<span class="host-label u072">${mode}</span>`;
            if (c.mode === 'opensearch') {
                if (c.keep_indices) {
                    configHtml = `${c.keep_indices} ${t('sched_indices_unit')}`;
                } else {
                    configHtml = `${c.days || '?'} ${t('export_days')} (${t('sched_all_indices')})`;
                }
            } else {
                configHtml = `${c.days || '?'} ${t('export_days')}`;
            }
        } else if (s.job_type === 'cleanup') {
            modeHtml = '-';
            configHtml = `${c.retention_days || '?'} ${t('export_days')}`;
        } else if (s.job_type === 'verify') {
            modeHtml = '-';
            configHtml = 'SHA256';
        } else if (s.job_type === 'report_cleanup') {
            modeHtml = '-';
            configHtml = `${c.days || 720} ${t('export_days')}`;
        }
        // Show running status only on the schedule that actually triggered the job.
        let runningHtml = '';
        const runningJob = runningBySchedule[s.name];
        if (s.job_type === 'export' && runningJob) {
            const pct = runningJob.progress_pct?.toFixed(0) || 0;
            const msgs = formatNumber(runningJob.messages_done || 0);
            const elapsed = formatElapsed(runningJob.started_at);
            const detail = jobNote(runningJob.current_detail);
            const statsLine = runningJob.messages_done ? `${pct}% ${msgs} ${elapsed}` : `${pct}% ${elapsed}`;
            runningHtml = `<div class="u112">
                <div class="progress-bar u096">
                    <div class="progress-fill" data-style="width:${pct}%"></div>
                </div>
                <span class="u084">${esc(statsLine)}</span>
                ${detail ? `<div class="u073" title="${esc(detail)}">${esc(detail)}</div>` : ''}
            </div>`;
        }
        return `<tr>
            <td class="sched-name">${esc(s.name)}</td>
            <td>${esc(jobTypeName(s.job_type))}</td>
            <td title="${esc(s.cron_expr)}"><span class="cron-human">${esc(cronHuman(s.cron_expr))}</span> <code class="u030 cron-raw">${esc(s.cron_expr)}</code></td>
            <td>${modeHtml}</td>
            <td>${configHtml}</td>
            <td>${s.enabled ? '<span class="status-completed">' + t('yes') + '</span>' : '<span class="status-failed">' + t('no') + '</span>'}</td>
            <td>${formatDT2(s.last_run_at)}${runningHtml}</td>
            <td>${s.running_since
                    ? `<span class="status-running" title="${t('sched_running_hint')}">${icon('refresh', 14)} ${t('sched_running_since').replace('{since}', esc(formatDT(s.running_since))).replace('{elapsed}', esc(formatElapsed(s.running_since)))}</span>`
                    : (s.enabled ? formatDT2(s.next_run_at) : '<span class="u022">-</span>')}</td>
            <td><div class="u051">
                <button class="btn-sm btn-primary" data-act="editSchedule" data-arg="${esc(s.name)}">${icon('edit')} ${t('btn_edit')}</button>
                ${(s.job_type === 'export' || s.job_type === 'cleanup' || s.job_type === 'verify') && !anyRunningExport ? `<button class="btn-sm btn-success" data-act="runScheduleNow" data-arg="${esc(s.name)}" title="${t('btn_run_now')}">${icon('play')} ${t('btn_run_now')}</button>` : ''}
                <button class="btn-sm ${s.enabled ? 'btn-secondary' : 'btn-primary'}" data-act="toggleSchedule" data-args='["${esc(s.name)}",${!s.enabled}]'>${s.enabled ? icon('pause') + ' ' + t('btn_disable') : icon('play') + ' ' + t('btn_enable')}</button>
                ${s.name.startsWith('auto-') ? '' : `<button class="btn-sm btn-danger" data-act="deleteSchedule" data-arg="${esc(s.name)}">${icon('trash')}</button>`}
            </div></td>
        </tr>`;
    }).join('');
    applyI18n();

    // Load index sets for schedule form
    loadSchedIndexSets();

    // Set default mode from config
    try {
        const osStatus = await fetchJSON(`${API}/opensearch/status`);
        const modeSelect = document.getElementById('sched-mode');
        if (modeSelect) modeSelect.value = osStatus.export_mode || 'api';
    } catch (e) {}
}

function openSchedModal() {
    stopSchedPoll(); // Pause auto-refresh while editing
    _editingSchedule = null;
    _editingSchedServer = '';
    document.getElementById('sched-name').readOnly = false;
    document.getElementById('sched-name').value = '';
    const titleEl = document.getElementById('sched-modal-title');
    if (titleEl) {
        titleEl.setAttribute('data-i18n', 'add_schedule');
        titleEl.setAttribute('data-icon', 'plus');
        titleEl.innerHTML = `${icon('plus')} ${t('add_schedule')}`;
    }
    document.getElementById('sched-modal').style.display = 'flex';
    loadSchedIndexSets();
    loadSchedStreams();
    loadSchedServers();
    onSchedModeChange();
    onSchedTypeChange();
    onSchedFreqChange();
    setTimeout(initCustomSelects, 100);
    applyI18n();
}

async function loadSchedServers() {
    const sel = document.getElementById('sched-server');
    if (!sel) return;
    try {
        const data = await fetchJSON(`${API}/servers`);
        sel.innerHTML = `<option value="">${t('sched_server_default')}</option>` +
            (data.items || []).map(s =>
                `<option value="${esc(s.name)}">${esc(s.name)} (${esc(s.url)})</option>`
            ).join('');
    } catch (e) {}
    initCustomSelects();
}

function closeSchedModal() {
    document.getElementById('sched-modal').style.display = 'none';
    startSchedPoll(); // Resume auto-refresh
    _editingSchedule = null;
    _editingSchedServer = '';
    document.getElementById('sched-name').readOnly = false;
}

function onSchedModeChange() {
    const mode = document.getElementById('sched-mode')?.value;
    const hint = document.getElementById('sched-mode-hint');
    const streamGroup = document.getElementById('sched-stream-group');
    const daysGroup = document.getElementById('sched-days-group');
    const coverage = document.getElementById('sched-mode-coverage');
    if (hint) {
        let hintText = mode === 'api' ? t('export_mode_api_hint') : t('export_mode_os_hint');
        if (mode === 'opensearch' && window._hasDataNode) {
            hintText += '\n\n' + t('datanode_warning');
        }
        hint.textContent = hintText;
        hint.style.color = mode === 'opensearch' ? 'var(--warning)' : '';
    }
    refreshSchedHeapHint();
    if (streamGroup) streamGroup.style.display = mode === 'api' ? 'block' : 'none';
    if (daysGroup) daysGroup.style.display = mode === 'api' ? 'block' : 'none';
    if (coverage) {
        coverage.style.display = 'block';
        // Stamp the wanted mode so a slower in-flight loader for the OTHER mode
        // can't overwrite this panel after the user switches (async race).
        coverage.dataset.wantMode = mode;
        if (mode === 'opensearch') {
            loadOsCoverage(coverage);
        } else {
            loadApiCoverage(coverage);
        }
    }
}

async function loadSchedStreams() {
    const div = document.getElementById('sched-stream-list');
    if (!div) return;
    div.innerHTML = `<span class="u022">${t('loading')}...</span>`;
    try {
        const data = await fetchJSON(`${API}/streams`);
        if (data.items) {
            div.innerHTML = data.items.map(s =>
                `<label><input type="checkbox" class="sched-stream-check" value="${s.id}"> ${esc(s.title || s.id)}</label>`
            ).join('');
        }
    } catch (e) {
        div.innerHTML = `<span class="u018">${t('load_failed')}</span>`;
    }
}

function onSchedTypeChange() {
    const type = document.getElementById('sched-type')?.value;
    const exportOpts = document.getElementById('sched-export-options');
    const cleanupOpts = document.getElementById('sched-cleanup-options');
    const verifyOpts = document.getElementById('sched-verify-options');
    const reportCleanupOpts = document.getElementById('sched-report-cleanup-options');
    if (exportOpts) exportOpts.style.display = type === 'export' ? 'block' : 'none';
    if (cleanupOpts) cleanupOpts.style.display = type === 'cleanup' ? 'block' : 'none';
    if (verifyOpts) verifyOpts.style.display = type === 'verify' ? 'block' : 'none';
    if (reportCleanupOpts) reportCleanupOpts.style.display = type === 'report_cleanup' ? 'block' : 'none';
}

function onSchedFreqChange() {
    const freq = document.getElementById('sched-freq')?.value;
    const customGroup = document.getElementById('sched-custom-group');
    if (customGroup) customGroup.style.display = freq === 'custom' ? 'block' : 'none';
}

async function addSchedule() {
    const name = document.getElementById('sched-name')?.value;
    const type = document.getElementById('sched-type')?.value;
    const freqSel = document.getElementById('sched-freq')?.value;
    const customCron = document.getElementById('sched-cron')?.value;
    const cron = freqSel === 'custom' ? customCron : freqSel;

    if (!name) { showAlert(t('alert_name_cron_required')); return; }
    if (!cron) { showAlert(t('alert_name_cron_required')); return; }

    const btn = event.target.closest('button');
    await withButton(btn, async () => {
        const body = { name, job_type: type, cron_expr: cron };
        if (type === 'export') {
            const srvSel = document.getElementById('sched-server');
            body.server = srvSel?.value || '';
            // "Default server" picked from a list that really loaded (an empty list must not
            // move a schedule to the default server: the 1.15.1 class of bug)
            // nor may a stored server that is no longer in the list (config.yaml edited by hand)
            const storedListed = !_editingSchedule || !_editingSchedServer
                || [...(srvSel?.options || [])].some(o => o.value === _editingSchedServer);
            if (srvSel && !body.server && srvSel.options.length > 1 && storedListed) body.server_default = true;
            body.mode = document.getElementById('sched-mode')?.value || 'api';
            body.days = parseInt(document.getElementById('sched-days')?.value) || 1095;
            body.index_set = document.getElementById('sched-indexset')?.value || '';
            body.streams = Array.from(document.querySelectorAll('.sched-stream-check:checked')).map(c => c.value);
            // OpenSearch: save keep_indices from the OS coverage widget
            if (body.mode === 'opensearch') {
                const keepN = document.getElementById('os-keep-n')?.value;
                if (keepN) body.keep_indices = parseInt(keepN);
            }
        } else if (type === 'cleanup') {
            body.retention_days = parseInt(document.getElementById('sched-retention-days')?.value) || 1095;
        } else if (type === 'report_cleanup') {
            body.days = parseInt(document.getElementById('sched-report-days')?.value) || 720;
        }
        const r = await fetchJSON(`${API}/schedules`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(body),
        });
        if (!r || r.error) { showAlert((r && r.error) || t('load_failed')); return; }   // the dialog stays open
        closeSchedModal();
        loadSchedules();
    });
}

let _editingSchedule = null;
let _editingSchedServer = '';   // the server stored on the schedule being edited

async function editSchedule(name) {
    stopSchedPoll(); // Pause auto-refresh while editing
    // Find schedule data
    const data = await fetchJSON(`${API}/schedules`);
    const sched = data.items.find(s => s.name === name);
    if (!sched) return;

    _editingSchedule = name;
    const c = sched.config || {};

    // Show the modal with edit title
    document.getElementById('sched-modal').style.display = 'flex';
    const titleEl = document.getElementById('sched-modal-title');
    if (titleEl) {
        titleEl.removeAttribute('data-i18n');
        titleEl.removeAttribute('data-icon');
        titleEl.innerHTML = `${icon('edit')} ${t('btn_edit')}: ${esc(name)}`;
    }

    // Populate fields
    document.getElementById('sched-name').value = sched.name;
    document.getElementById('sched-name').readOnly = true; // Can't rename
    document.getElementById('sched-type').value = sched.job_type;
    onSchedTypeChange();

    // Set frequency
    const freqSel = document.getElementById('sched-freq');
    const predefined = Array.from(freqSel.options).find(o => o.value === sched.cron_expr);
    if (predefined) {
        freqSel.value = sched.cron_expr;
    } else {
        freqSel.value = 'custom';
        document.getElementById('sched-cron').value = sched.cron_expr;
    }
    onSchedFreqChange();

    // Set type-specific options
    if (sched.job_type === 'cleanup') {
        const retDays = document.getElementById('sched-retention-days');
        if (retDays) retDays.value = c.retention_days || 1095;
    }
    if (sched.job_type === 'report_cleanup') {
        const rd = document.getElementById('sched-report-days');
        if (rd) rd.value = c.days || 720;
    }
    if (sched.job_type === 'export') {
        await loadSchedServers();
        const serverSel = document.getElementById('sched-server');
        _editingSchedServer = c.server || '';
        if (serverSel && c.server) serverSel.value = c.server;
        const modeSel = document.getElementById('sched-mode');
        if (modeSel) modeSel.value = c.mode || 'api';
        onSchedModeChange();
        const daysSel = document.getElementById('sched-days');
        if (daysSel) daysSel.value = c.days || 1095;
        await loadSchedIndexSets();
        const isetSel = document.getElementById('sched-indexset');
        if (isetSel && c.index_set) isetSel.value = c.index_set;
        // Load and check streams
        await loadSchedStreams();
        const savedStreams = c.streams || [];
        document.querySelectorAll('.sched-stream-check').forEach(cb => {
            cb.checked = savedStreams.includes(cb.value);
        });
        // Restore keep_indices after coverage widget has rendered
        if (c.keep_indices) {
            setTimeout(() => {
                const keepN = document.getElementById('os-keep-n');
                if (keepN) keepN.value = c.keep_indices;
            }, 500);
        }
    }

    setTimeout(initCustomSelects, 100);
    applyI18n();
}

function cancelEditSchedule() {
    _editingSchedule = null;
    _editingSchedServer = '';
    document.getElementById('sched-name').readOnly = false;
    closeSchedModal();
}

async function toggleSchedule(name, enabled) {
    await withButton(event.target.closest('button'), async () => {
        await fetchJSON(`${API}/schedules/${name}/toggle`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({enabled}),
        });
        loadSchedules();
    });
}

async function runScheduleNow(name) {
    await withButton(event.target.closest('button'), async () => {
        const result = await fetchJSON(`${API}/schedules/${name}/run`, {method: 'POST'});
        if (result.error) {
            // e.g. 409: an export of this server is already running
            showAlert(esc(result.error));
        } else if (result.job_id) {
            showAlert(`${t('btn_run_now')}: ${result.job_id.substring(0, 8)}`);
            setTimeout(() => loadSchedules(), 1000);
        } else if (result.status === 'started') {
            // cleanup / verify now run in the background — follow it in Task Log
            showAlert(`${esc(t('btn_run_now'))}: ${esc(t('job_running'))}`);
            setTimeout(() => loadSchedules(), 1000);
        } else if (result.status === 'completed') {
            // Cleanup/Verify completed synchronously
            const info = result.files_deleted !== undefined
                ? `${t('btn_run_now')}: ${result.files_deleted} files deleted`
                : `${t('btn_run_now')}: ${result.total_checked} checked, ${result.corrupted || 0} corrupted`;
            showAlert(info);
            loadSchedules();
        }
    });
}

// Auto-refresh schedule page every 10s while on it
let _schedPollInterval = null;
function startSchedPoll() {
    stopSchedPoll();
    _schedPollInterval = setInterval(() => {
        if (window.location.pathname === '/schedules') loadSchedules();
        else stopSchedPoll();
    }, 10000);
}
function stopSchedPoll() {
    if (_schedPollInterval) { clearInterval(_schedPollInterval); _schedPollInterval = null; }
}

function deleteSchedule(name) {
    showConfirm(
        `${icon('trash')} ${t('confirm_delete_sched')}`,
        `"${name}"`,
        async () => {
            await fetch(`${API}/schedules/${name}`, {method: 'DELETE'});
            loadSchedules();
        }
    );
}

// ---- SSE Progress Watcher ----
function watchJob(jobId, type, onComplete) {
    const bar = document.getElementById(`${type}-progress-bar`);
    const text = document.getElementById(`${type}-progress-text`);

    // Reset any leftover state from a previous run (e.g. failed attempt)
    if (bar) bar.style.width = '0%';
    if (text) text.textContent = '';

    // Monotonic progress renderer shared by the SSE stream AND the 2s poll, so
    // the bar keeps advancing from the poll even when the SSE stream stalls or
    // drops (common behind a proxy on a long import). It must NEVER freeze while
    // the job is still running server-side, and never move the count backwards.
    let lastMsgs = -1;
    function renderProgress(pct, msgs, total, index, detail, phase) {
        const detailOnly = detail && (!msgs || phase === 'scanning' || phase === 'dedup' || phase === 'skipping');
        if (!detailOnly && msgs != null) {
            if (msgs < lastMsgs) return;   // older/stale reading — ignore
            lastMsgs = msgs;
        }
        if (bar) bar.style.width = (pct || 0) + '%';
        if (!text) return;
        if (detailOnly) { text.textContent = detail; return; }
        const idx = index ? ` ${index}` : '';
        text.textContent = `${formatNumber(msgs || 0)}/${total ? formatNumber(total) : '?'}${idx} — ${(pct || 0).toFixed(1)}%`;
    }

    function showResult(job) {
        const msgs = job.messages_done || 0;
        const cancelled = job.status === 'cancelled' || job.phase === 'cancelled';
        // A cancelled run stays where it stopped; snapping to 100% is how the
        // live page came to say "Completed!" over a job the operator had just
        // cancelled (only the Job History badge disagreed).
        if (bar && !cancelled) bar.style.width = '100%';
        if (text) {
            if (cancelled) {
                let html = `<span class="status-cancelled">${t('status_cancelled')} (${formatNumber(msgs)} ${t('unit_records')})</span>`;
                if (job.error_message) {
                    html += `<div data-style="margin-top:8px;padding:8px 10px;background:rgba(108,99,255,0.08);border-left:3px solid var(--text-dim);border-radius:4px;font-size:0.85em">${esc(jobNote(job.error_message))}</div>`;
                }
                text.innerHTML = html;
            } else if (job.status === 'failed' || job.phase === 'error') {
                text.innerHTML = `<span class="status-failed">${t('progress_error')}${esc(jobNote(job.error_message || job.error))}</span>`;
            } else if (msgs === 0) {
                text.innerHTML = `<span class="u030">${t('export_no_data')}</span>`;
            } else {
                // Destination verification for imports: how many the TARGET
                // actually indexed (sent minus indexer failures).
                let verified = '';
                if (job.job_type === 'import' && job.result && typeof job.result.messages_indexed === 'number') {
                    const fails = job.result.indexer_failures || 0;
                    verified = ` · <span class="${fails > 0 ? 'status-failed' : 'status-completed'}">${t('verify_indexed').replace('{n}', formatNumber(job.result.messages_indexed))}</span>`;
                }
                let html = `<span class="status-completed">${t('progress_completed')} (${formatNumber(msgs)} ${t('unit_records')})${verified}</span>`;
                const cov = coverageChip(job);
                if (cov) html += ` <span class="cov-chip-wrap">${cov}</span>`;
                // Surface bulk-mode "where to find" notice (and any other
                // post-completion info written into the job's error_message)
                if (job.error_message) {
                    const isViolation = job.error_message.indexOf('Compliance violation') !== -1;
                    const colour = isViolation ? 'var(--warning)' : 'var(--accent)';
                    html += `<div data-style="margin-top:8px;padding:8px 10px;background:rgba(108,99,255,0.08);border-left:3px solid ${colour};border-radius:4px;font-size:0.85em">${esc(jobNote(job.error_message))}</div>`;
                }
                text.innerHTML = html;
            }
        }
        if (onComplete) onComplete(job);
    }

    function cleanup() {
        clearInterval(pollInterval);
        try { es.close(); } catch (_) {}
    }

    // Try SSE first
    let sseOk = false;
    const es = new EventSource(`${API}/jobs/${jobId}/stream`);
    es.addEventListener('progress', (e) => {
        sseOk = true;
        const data = JSON.parse(e.data);
        if (data.phase === 'cancelling') {
            // Cancel acknowledged; the exporter is finishing its current batch
            // and will publish the real final state. Keep the bar, say so.
            if (text) text.textContent = jobNote(data.detail);
            return;
        }
        renderProgress(data.pct, data.messages_done, data.messages_total, data.index, jobNote(data.detail), data.phase);
    });
    // Heartbeat: the server sends these while a running import is paused on
    // backpressure (no message progress for minutes). Just keep the stream
    // marked alive — never treat the silence as a failure.
    es.addEventListener('heartbeat', () => { sseOk = true; });
    es.addEventListener('done', async (e) => {
        sseOk = true;
        const evt = JSON.parse(e.data);
        // SSE 'done' event payload only has phase/pct/messages, NOT the
        // job's error_message (where post-completion notes live, e.g.
        // bulk-mode "find your data in stream X"). Fetch the full job
        // record before showing the result so the notice surfaces.
        try {
            const resp = await fetch(`${API}/jobs/${jobId}`);
            if (resp.ok) {
                const job = await resp.json();
                // Defensive: a 'done' carrying a transport-level error (e.g. a
                // stale client's "SSE timeout") must NOT be shown as the job's
                // result while the job is still running — keep polling instead.
                if (job && job.status && ['running', 'pending', 'importing'].includes(job.status)) {
                    try { es.close(); } catch (_) {}
                    return;
                }
                cleanup();
                // Merge SSE event data with full job record
                showResult({...job, ...evt, error_message: job.error_message});
                return;
            }
        } catch (_) {}
        // Fallback: just show what SSE gave us
        cleanup();
        showResult(evt);
    });
    es.onerror = () => { sseOk = false; try { es.close(); } catch (_) {} };

    // Clean up EventSource on page navigation/unload
    const _cleanupOnUnload = () => cleanup();
    window.addEventListener('beforeunload', _cleanupOnUnload, {once: true});

    // Polling fallback — check every 2s until job finishes
    let pollCount = 0;
    const pollInterval = setInterval(async () => {
        pollCount++;
        try {
            const resp = await fetch(`${API}/jobs/${jobId}`);
            if (resp.status === 401) {
                cleanup();
                window.removeEventListener('beforeunload', _cleanupOnUnload);
                if (text) text.innerHTML = `<span class="status-failed">${t('progress_error')}Session expired. Please refresh and login.</span>`;
                if (onComplete) onComplete({});
                return;
            }
            const job = await resp.json();
            if (!job || !job.status) return;

            if (job.status === 'completed' || job.status === 'failed' || job.status === 'cancelled') {
                cleanup();
                window.removeEventListener('beforeunload', _cleanupOnUnload);
                showResult(job);
            } else {
                // Always refresh from the authoritative job record while running —
                // NOT gated on sseOk, so a stalled or dropped SSE stream can never
                // freeze the bar. renderProgress keeps it monotonic vs the SSE.
                renderProgress(job.progress_pct, job.messages_done, job.messages_total,
                               job.index, jobNote(job.current_detail), job.phase);
            }
        } catch (e) {
            // Network error — stop after 30 attempts (1 min)
            if (pollCount > 30) {
                cleanup();
                window.removeEventListener('beforeunload', _cleanupOnUnload);
                if (text) text.innerHTML = `<span class="status-failed">${t('progress_error')}Connection lost</span>`;
                if (onComplete) onComplete({});
            }
        }
    }, 2000);
}

// ---- System Logs ----
function _colorizeLogLine(raw) {
    const e = esc(raw);
    // our own lines carry their level in brackets ("[info     ]"): read that first, so an info
    // line whose fields say error='...' is not painted as an error
    const lvl = (raw.match(/\[(debug|info|warning|warn|error|critical|exception)\s*\]/i) || [])[1];
    if (lvl) {
        const l = lvl.toLowerCase();
        const cls = l === 'debug' ? 'log-c-debug' : l === 'info' ? 'log-c-info'
            : (l === 'warning' || l === 'warn') ? 'log-c-warn' : 'log-c-error';
        return `<span class="${cls}">${e}</span>`;
    }
    if (/\b(ERROR|CRITICAL)\b|Traceback/.test(raw)) return `<span class="log-c-error">${e}</span>`;
    if (/\bWARN/i.test(raw)) return `<span class="log-c-warn">${e}</span>`;
    if (/\bDEBUG\b/.test(raw)) return `<span class="log-c-debug">${e}</span>`;
    if (/Started|Completed|startup complete/i.test(raw)) return `<span class="log-c-ok">${e}</span>`;
    if (/systemd\[/.test(raw)) return `<span class="log-c-sys">${e}</span>`;
    return `<span class="log-c-text">${e}</span>`;
}

async function loadRealtimeLog() {
    const lines = document.getElementById('log-lines')?.value || 100;
    const el = document.getElementById('log-output');
    el.textContent = t('loading') + '...';
    try {
        const data = await fetchJSON(`${API}/logs/realtime?lines=${lines}`);
        if (data.error) { el.textContent = t('load_failed') + (getLang() === 'en' ? ': ' : '：') + data.error; return; }
        const raw = data.lines || t('log_no_data');
        el.innerHTML = raw.split('\n').map(_colorizeLogLine).join('\n');
        el.scrollTop = el.scrollHeight;
    } catch (e) {
        el.textContent = t('load_failed');
    }
}

// jt-glogarch's own operations per day over the last 30 days, above the list on System Logs:
// one bar a day, failed logins as the red part of it (SVG attributes only: the CSP blocks style attributes)
async function loadAppAuditTimeline() {
    const el = document.getElementById('app-audit-timeline');
    if (!el) return;
    const d = await fetchJSON(`${API}/logs/audit/timeline?days=30`);
    if (!d || d.error || !d.days) { el.classList.add('is-hidden'); return; }
    const days = d.days, w = 800, h = 70, n = days.length;
    const max = Math.max(1, ...days.map(x => x.count));
    const bw = w / n;
    const bars = days.map((x, i) => {
        const tip = `${x.day.replace(/-/g, '/')}  ${t('al_tl_ops').replace('{n}', formatNumber(x.count))}`
            + (x.failed ? ` · ${t('al_tl_failed').replace('{n}', formatNumber(x.failed))}` : '');
        const X = (i * bw + bw * 0.12).toFixed(2), W = (bw * 0.76).toFixed(2);
        if (!x.count) return `<rect class="audit-tl-none" x="${X}" y="${h - 2}" width="${W}" height="2"><title>${esc(tip)}</title></rect>`;
        const H = Math.max(2, x.count / max * h * 0.92), F = x.failed / x.count * H;
        return `<g><title>${esc(tip)}</title><rect class="audit-tl-bar" x="${X}" y="${(h - H).toFixed(2)}" width="${W}" height="${(H - F).toFixed(2)}"/>`
            + (F > 0 ? `<rect class="audit-tl-fail" x="${X}" y="${(h - F).toFixed(2)}" width="${W}" height="${F.toFixed(2)}"/>` : '') + '</g>';
    }).join('');
    const fmt = s => s.replace(/-/g, '/');
    el.innerHTML = `
        <div class="u057"><div class="u089">${icon('clock')} ${esc(t('al_tl_title'))} <span class="u029">(${esc(t('al_tl_days').replace('{n}', n))})</span></div>
            ${d.failed ? `<span class="audit-tl-key"><span class="audit-tl-swatch"></span>${esc(t('al_tl_failed_key'))}</span>` : ''}</div>
        <svg class="audit-tl-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="${esc(t('al_tl_title'))}">${bars}</svg>
        <div class="u058"><span>${fmt(days[0].day)}</span>
            <span><strong>${formatNumber(d.total)}</strong> ${esc(t('al_tl_total'))}${d.failed ? ` · <strong>${formatNumber(d.failed)}</strong> ${esc(t('al_tl_failed_total'))}` : ''}</span>
            <span>${fmt(days[n - 1].day)}</span></div>`;
}

async function loadAuditLog() {
    const tbody = document.querySelector('#audit-table tbody');
    if (!tbody) return;
    const data = await fetchJSON(`${API}/logs/audit?limit=100`);
    if (rowsUnread('#audit-table', data)) return;
    tbody.innerHTML = data.items.map(a => `<tr>
        <td>${formatDT(a.timestamp)}</td>
        <td>${esc(a.username || '-')}</td>
        <td><strong>${esc(a.action || '')}</strong></td>
        <td class="u082" title="${esc(a.detail || '')}">${esc(a.detail || '')}</td>
        <td>${esc(a.ip_address || '')}</td>
    </tr>`).join('');
}

async function loadHistory() {
    const tbody = document.querySelector('#history-table tbody');
    if (!tbody) return;
    const data = await fetchJSON(`${API}/logs/history?limit=100`);
    if (rowsUnread('#history-table', data)) return;
    tbody.innerHTML = data.items.map(j => `<tr>
        <td title="${j.id}">${j.id.substring(0, 8)}</td>
        <td>${j.job_type}</td>
        <td>${statusBadge(j.status)}</td>
        <td class="u147">${formatRecords(j.messages_done, j.messages_total, j.job_type)}</td>
        <td>${formatDT(j.started_at)}</td>
        <td>${formatDT(j.completed_at)}</td>
        <td data-style="color:${j.status === 'failed' || (j.error_message || '').indexOf('Compliance violation') !== -1 || (j.error_message || '').indexOf('Interrupted') !== -1 ? 'var(--danger)' : 'var(--text-muted)'};font-size:0.85em;max-width:220px;overflow:hidden;text-overflow:ellipsis" title="${esc(jobNote(j.error_message))}">${coverageChip(j)}${esc(jobNote(j.error_message))}</td>
    </tr>`).join('');
}

// ---- Notification Settings ----
let _notifyLoaded = false;
async function loadNotifySettings() {
    let data;
    try { data = await fetchJSON(`${API}/notify/config`); } catch(e) { data = {error: e.message}; }
    // Without the saved settings every box would be drawn unticked, and Save would store that:
    // all channels off. So nothing is drawn, and Save refuses (saveNotifySettings).
    _notifyLoaded = !!(data && !data.error && data.telegram);
    if (!_notifyLoaded) {
        const res = document.getElementById('notify-settings-result');
        if (res) res.innerHTML = `<span class="status-failed">${unreadText(data)}</span>`;
        return;
    }

    // Events
    const eventsEl = document.getElementById('notify-events-form');
    if (eventsEl) {
        const events = [
            {key: 'on_export_complete', label: t('evt_export_complete'), ic: 'upload'},
            {key: 'on_import_complete', label: t('evt_import_complete'), ic: 'download'},
            {key: 'on_cleanup_complete', label: t('evt_cleanup_complete'), ic: 'trash'},
            {key: 'on_error', label: t('evt_error'), ic: 'warning'},
            {key: 'on_verify_failed', label: t('evt_verify_failed'), ic: 'shield'},
            {key: 'on_sensitive_operation', label: t('evt_sensitive_operation'), ic: 'lock'},
            {key: 'on_audit_alert', label: t('evt_audit_alert'), ic: 'warning'},
            {key: 'on_security_incident', label: t('evt_security_incident'), ic: 'shield'},
        ];
        eventsEl.innerHTML = events.map(e =>
            `<label class="u042">
                <input type="checkbox" class="notify-event" data-key="${e.key}" ${data[e.key] ? 'checked' : ''}> ${icon(e.ic)} ${e.label}
            </label>`
        ).join('');
    }

    // Notification language
    const langEl = document.getElementById('notify-lang-form');
    if (langEl) {
        langEl.innerHTML = `<div class="form-group u120">
            <label data-i18n="notify_language">${t('notify_language')}</label>
            <select id="nf-language">
                <option value="en" ${data.language === 'en' ? 'selected' : ''}>English</option>
                <option value="zh-TW" ${data.language === 'zh-TW' ? 'selected' : ''}>繁體中文</option>
                <option value="ja" ${data.language === 'ja' ? 'selected' : ''}>日本語</option>
            </select>
        </div>
        <div class="form-group nf-link-group">
            <label for="nf-link-base">${esc(t('notify_link_base'))}</label>
            <div class="nf-link-row">
                <input type="text" id="nf-link-base" value="${esc(data.link_base_url || '')}" placeholder="https://192.0.2.10:8990" autocomplete="off">
                <button type="button" class="btn-secondary btn-sm" data-act="nfUseThisAddress">${icon('globe', 14)} ${esc(t('notify_link_use_this'))}</button>
            </div>
            <div class="text-muted fs-08">${esc(t('notify_link_base_note'))}</div>
        </div>`;
        initCustomSelects();
    }

    // Channels
    const chEl = document.getElementById('notify-channels-form');
    if (chEl) {
        const chLogos = CHANNEL_LOGOS;
        // An older backend (or a config written before Zulip existed) has no block.
        const zl = data.zulip || {};
        const wh = data.webhook || {};
        const _chk = (id, en) => `<label class="u041"><input type="checkbox" id="${id}" ${en ? 'checked' : ''} data-act-change="toggleChannelFields" data-act-self> ${t('notify_enabled')}</label>`;
        const _vis = (en) => en ? '' : 'data-collapsed="1"';
        // Secret field: password input + eye toggle button
        const _secret = (id, val, extra = '') => `<div class="secret-field"><input type="password" id="${id}" value="${esc(val)}" autocomplete="new-password" ${extra}><button type="button" class="secret-toggle" data-act="toggleSecret" data-act-self tabindex="-1" data-i18n-title="show_hide" title="Show/Hide">${icon('eye_closed')}</button></div>`;
        chEl.innerHTML = `
        <div class="channel-card">
            <h4>${chLogos.tg} Telegram</h4>
            ${_chk('nf-tg-enabled', data.telegram.enabled)}
            <div class="channel-fields" ${_vis(data.telegram.enabled)}>
                <div class="form-group"><label>${t('notify_bot_token')}</label>${_secret('nf-tg-token', data.telegram.bot_token || '')}</div>
                <div class="form-group"><label>${t('notify_chat_id')}</label>${_secret('nf-tg-chatid', data.telegram.chat_id || '')}</div>
            </div>
        </div>
        <div class="channel-card">
            <h4>${chLogos.discord} Discord</h4>
            ${_chk('nf-discord-enabled', data.discord.enabled)}
            <div class="channel-fields" ${_vis(data.discord.enabled)}>
                <div class="form-group"><label>${t('notify_webhook_url')}</label>${_secret('nf-discord-url', data.discord.webhook_url || '')}</div>
            </div>
        </div>
        <div class="channel-card">
            <h4>${chLogos.slack} Slack</h4>
            ${_chk('nf-slack-enabled', data.slack.enabled)}
            <div class="channel-fields" ${_vis(data.slack.enabled)}>
                <div class="form-group"><label>${t('notify_webhook_url')}</label>${_secret('nf-slack-url', data.slack.webhook_url || '')}</div>
            </div>
        </div>
        <div class="channel-card">
            <h4>${chLogos.teams} Microsoft Teams</h4>
            ${_chk('nf-teams-enabled', data.teams.enabled)}
            <div class="channel-fields" ${_vis(data.teams.enabled)}>
                <div class="form-group"><label>${t('notify_webhook_url')}</label>${_secret('nf-teams-url', data.teams.webhook_url || '')}</div>
            </div>
        </div>
        <div class="channel-card">
            <h4>${chLogos.nc} Nextcloud Talk</h4>
            ${_chk('nf-nc-enabled', data.nextcloud_talk.enabled)}
            <div class="channel-fields" ${_vis(data.nextcloud_talk.enabled)}>
                <div class="form-group"><label>${t('notify_nc_server')}</label>${_secret('nf-nc-server', data.nextcloud_talk.server_url || '')}</div>
                <div class="form-group"><label>${t('notify_nc_token')}</label>${_secret('nf-nc-token', data.nextcloud_talk.token || '')}</div>
                <div class="form-group"><label>${t('notify_nc_user')}</label>${_secret('nf-nc-user', data.nextcloud_talk.username || '')}</div>
                <div class="form-group"><label>${t('notify_nc_pass')}</label>${_secret('nf-nc-pass', data.nextcloud_talk.password || '')}</div>
            </div>
        </div>
        <div class="channel-card">
            <h4>${chLogos.zulip} Zulip</h4>
            ${_chk('nf-zulip-enabled', zl.enabled)}
            <div class="channel-fields" ${_vis(zl.enabled)}>
                <p class="form-hint">${t('notify_zulip_hint')}</p>
                <div class="form-group"><label>${t('notify_zulip_server')}</label><input type="text" id="nf-zulip-server" value="${esc(zl.server_url || '')}" placeholder="https://chat.example.com" autocomplete="off"></div>
                <div class="form-group"><label>${t('notify_zulip_bot_email')}</label><input type="text" id="nf-zulip-email" value="${esc(zl.bot_email || '')}" placeholder="jt-glogarch-bot@chat.example.com" autocomplete="off"></div>
                <div class="form-group"><label>${t('notify_zulip_api_key')}</label>${_secret('nf-zulip-key', zl.api_key || '')}</div>
                <div class="form-group"><label>${t('notify_zulip_stream')}</label><input type="text" id="nf-zulip-stream" value="${esc(zl.stream || '')}" autocomplete="off"></div>
                <div class="form-group"><label>${t('notify_zulip_topic')}</label><input type="text" id="nf-zulip-topic" value="${esc(zl.topic || 'jt-glogarch')}" autocomplete="off"></div>
            </div>
        </div>
        <div class="channel-card">
            <h4>${icon('link', 20)} ${t('notify_webhook')}</h4>
            ${_chk('nf-webhook-enabled', wh.enabled)}
            <div class="channel-fields" ${_vis(wh.enabled)}>
                <p class="form-hint">${t('notify_webhook_hint')}</p>
                <div class="form-group"><label>${t('notify_webhook_url')}</label>${_secret('nf-webhook-url', wh.webhook_url || '')}</div>
                <div class="form-group"><label>${t('notify_webhook_secret')}</label>${_secret('nf-webhook-secret', wh.secret || '')}</div>
                <div class="form-group"><label class="u033"><input type="checkbox" id="nf-webhook-verify" ${wh.verify_ssl === false ? '' : 'checked'}> ${t('notify_webhook_verify')}</label></div>
            </div>
        </div>
        <div class="channel-card">
            <h4>${chLogos.email} Email (SMTP)</h4>
            ${_chk('nf-email-enabled', data.email.enabled)}
            <div class="channel-fields" ${_vis(data.email.enabled)}>
                <div class="form-group"><label>${t('notify_smtp_host')}</label><input type="text" id="nf-email-host" value="${esc(data.email.smtp_host || '')}"></div>
                <div class="form-group"><label>${t('notify_smtp_port')}</label><input type="number" id="nf-email-port" value="${data.email.smtp_port || 587}"></div>
                <div class="form-group"><label class="u033"><input type="checkbox" id="nf-email-tls" ${data.email.smtp_tls ? 'checked' : ''}> ${t('notify_smtp_tls')}</label></div>
                <div class="form-group"><label>${t('notify_smtp_user')}</label><input type="text" id="nf-email-user" value="${esc(data.email.smtp_user || '')}" autocomplete="off"></div>
                <div class="form-group"><label>${t('notify_smtp_password')}</label>${_secret('nf-email-pass', data.email.smtp_password || '')}</div>
                <div class="form-group"><label>${t('notify_from')}</label><input type="text" id="nf-email-from" value="${esc(data.email.from_addr || '')}"></div>
                <div class="form-group"><label>${t('notify_to')}</label><textarea class="u153" id="nf-email-to" rows="3">${esc((data.email.to_addrs || []).join('\n'))}</textarea></div>
                <div class="form-group"><label>${t('notify_subject_prefix')}</label><input type="text" id="nf-email-prefix" value="${esc(data.email.subject_prefix || '[jt-glogarch]')}"></div>
            </div>
        </div>`;
    }
}

// the address this browser uses: right for links when people reach jt-glogarch the same way
function nfUseThisAddress() {
    const el = document.getElementById('nf-link-base');
    if (el) el.value = window.location.origin;
}

async function saveNotifySettings(evt) {
    if (!_notifyLoaded) {
        document.getElementById('notify-settings-result').innerHTML = `<span class="status-failed">${esc(t('notify_not_loaded'))}</span>`;
        return;
    }
    const body = {};
    // Language
    body.language = document.getElementById('nf-language')?.value || 'zh-TW';
    const link = document.getElementById('nf-link-base');
    if (link) body.link_base_url = link.value.trim();
    // Events
    document.querySelectorAll('.notify-event').forEach(cb => {
        body[cb.getAttribute('data-key')] = cb.checked;
    });
    // Channels
    body.telegram = {enabled: !!document.getElementById('nf-tg-enabled')?.checked, bot_token: document.getElementById('nf-tg-token')?.value || '', chat_id: document.getElementById('nf-tg-chatid')?.value || ''};
    body.discord = {enabled: !!document.getElementById('nf-discord-enabled')?.checked, webhook_url: document.getElementById('nf-discord-url')?.value || ''};
    body.slack = {enabled: !!document.getElementById('nf-slack-enabled')?.checked, webhook_url: document.getElementById('nf-slack-url')?.value || ''};
    body.teams = {enabled: !!document.getElementById('nf-teams-enabled')?.checked, webhook_url: document.getElementById('nf-teams-url')?.value || ''};
    body.nextcloud_talk = {enabled: !!document.getElementById('nf-nc-enabled')?.checked, server_url: document.getElementById('nf-nc-server')?.value || '', token: document.getElementById('nf-nc-token')?.value || '', username: document.getElementById('nf-nc-user')?.value || '', password: document.getElementById('nf-nc-pass')?.value || ''};
    body.webhook = {enabled: !!document.getElementById('nf-webhook-enabled')?.checked, webhook_url: (document.getElementById('nf-webhook-url')?.value || '').trim(), secret: document.getElementById('nf-webhook-secret')?.value || '', verify_ssl: !!document.getElementById('nf-webhook-verify')?.checked};
    body.zulip = {enabled: !!document.getElementById('nf-zulip-enabled')?.checked, server_url: (document.getElementById('nf-zulip-server')?.value || '').trim(), bot_email: (document.getElementById('nf-zulip-email')?.value || '').trim(), api_key: document.getElementById('nf-zulip-key')?.value || '', stream: (document.getElementById('nf-zulip-stream')?.value || '').trim(), topic: (document.getElementById('nf-zulip-topic')?.value || '').trim() || 'jt-glogarch'};
    const toAddrs = (document.getElementById('nf-email-to')?.value || '').split('\n').map(s => s.trim()).filter(s => s);
    body.email = {enabled: !!document.getElementById('nf-email-enabled')?.checked, smtp_host: document.getElementById('nf-email-host')?.value || '', smtp_port: parseInt(document.getElementById('nf-email-port')?.value) || 587, smtp_tls: !!document.getElementById('nf-email-tls')?.checked, smtp_user: document.getElementById('nf-email-user')?.value || '', smtp_password: document.getElementById('nf-email-pass')?.value || '', from_addr: document.getElementById('nf-email-from')?.value || '', to_addrs: toAddrs, subject_prefix: document.getElementById('nf-email-prefix')?.value || '[jt-glogarch]'};

    const el = document.getElementById('notify-settings-result');
    const data = await fetchJSON(`${API}/notify/config`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    if (data.status === 'saved') {
        el.innerHTML = `<span class="status-completed">${t('notify_save_success')}</span>`;
    } else {
        el.innerHTML = `<span class="status-failed">${esc(data.error || 'Failed')}</span>`;
    }
}

function toggleChannelFields(checkbox) {
    // A channel rendered disabled is hidden by `.channel-fields[data-collapsed]`
    // (util.css; it replaced an inline display:none for the CSP). Setting
    // style.display here could not override that rule, so ticking "Enabled" on a
    // channel that started disabled never showed its fields.
    const fields = checkbox.closest('.channel-card')?.querySelector('.channel-fields');
    if (fields) fields.toggleAttribute('data-collapsed', !checkbox.checked);
}

function toggleSecret(btn) {
    // Delegation passes the clicked toggle button; the input is its sibling.
    const el = btn.parentElement.querySelector('input');
    if (!el) return;
    const showing = el.type === 'text';
    el.type = showing ? 'password' : 'text';
    btn.innerHTML = showing ? icon('eye_closed') : icon('eye');
}

async function testNotifyFromSettings() {
    const el = document.getElementById('notify-settings-result');
    el.innerHTML = `<span class="u022">${t('loading')}...</span>`;
    const data = await fetchJSON(`${API}/notify/test`, {method: 'POST'});
    if (data.results && data.results.length > 0) {
        el.innerHTML = data.results.map(r => `${esc(r.channel)}: ${r.success ? `<span class="status-completed">${t('result_ok')}</span>` : `<span class="status-failed">${esc(r.error || t('result_failed'))}</span>`}`).join('<br>');
    } else {
        el.innerHTML = `<span class="u030">${t('notify_no_channels')}</span>`;
    }
}

// ---- Custom Dropdown ----
// ---- Confirm Modal ----
let _confirmCallback = null;

function showConfirm(title, message, onConfirm) {
    _confirmCallback = onConfirm;
    let modal = document.getElementById('global-confirm-modal');
    if (!modal) {
        modal = document.createElement('div');
        modal.id = 'global-confirm-modal';
        modal.className = 'confirm-modal-overlay';
        // Do NOT close on backdrop click — only close via buttons
        modal.innerHTML = `<div class="confirm-modal-card">
            <h3 id="confirm-title"></h3>
            <p id="confirm-message"></p>
            <div class="btn-row" id="confirm-buttons"></div>
        </div>`;
        document.body.appendChild(modal);
    }
    document.getElementById('confirm-title').innerHTML = title;
    document.getElementById('confirm-message').innerHTML = message;
    const btnRow = document.getElementById('confirm-buttons');
    if (onConfirm) {
        btnRow.innerHTML = `<button class="btn-danger" data-act="doConfirm">${icon('check')} ${t('btn_confirm')}</button>
            <button class="btn-secondary" data-act="closeConfirm">${icon('close', 15)} ${t('btn_cancel')}</button>`;
    } else {
        btnRow.innerHTML = `<button class="btn-primary" data-act="closeConfirm">${icon('check', 15)} ${esc(t('btn_ok'))}</button>`;
    }
    modal.style.display = 'flex';
}

function closeConfirm() {
    const modal = document.getElementById('global-confirm-modal');
    if (modal) modal.style.display = 'none';
    _confirmCallback = null;
}

function doConfirm() {
    if (_confirmCallback) _confirmCallback();
    closeConfirm();
}

// Multi-button choice dialog (e.g. "import all N" vs "import only these").
let _choiceCallbacks = {};
function showChoice(title, message, choices) {
    let modal = document.getElementById('global-confirm-modal');
    if (!modal) {
        modal = document.createElement('div');
        modal.id = 'global-confirm-modal';
        modal.className = 'confirm-modal-overlay';
        modal.innerHTML = `<div class="confirm-modal-card">
            <h3 id="confirm-title"></h3>
            <p id="confirm-message"></p>
            <div class="btn-row" id="confirm-buttons"></div>
        </div>`;
        document.body.appendChild(modal);
    }
    document.getElementById('confirm-title').innerHTML = title;
    document.getElementById('confirm-message').innerHTML = message;
    _choiceCallbacks = {};
    document.getElementById('confirm-buttons').innerHTML = choices.map((c, i) => {
        _choiceCallbacks[i] = c.cb;
        return `<button class="${c.cls || 'btn-secondary'}" data-act="choicePick" data-arg="${i}">${esc(c.label)}</button>`;
    }).join('');
    modal.style.display = 'flex';
}
function choicePick(i) {
    const cb = _choiceCallbacks[i];
    const modal = document.getElementById('global-confirm-modal');
    if (modal) modal.style.display = 'none';
    _choiceCallbacks = {};
    if (cb) cb();
}

// ---- Tooltip Init ----
function initTooltips() {
    document.querySelectorAll('[data-i18n]').forEach(el => {
        if (el.tagName === 'BUTTON' || el.tagName === 'A' || el.classList.contains('btn-sm')) {
            const key = el.getAttribute('data-i18n');
            if (!el.hasAttribute('data-tooltip')) {
                el.setAttribute('data-tooltip', t(key));
            }
        }
    });
}

// ---- Table Sort ----
function initTableSort() {
    document.querySelectorAll('table thead th').forEach(th => {
        if (th.querySelector('input')) return; // Skip checkbox columns
        const tb = th.closest('table');
        if (tb && tb.dataset.sortFn && !th.dataset.sort) { th.classList.add('no-sort'); return; }
        if (th._sortBound) return; // Already bound
        th._sortBound = true;
        th.addEventListener('click', () => sortTable(th));
    });
}

// A table whose rows are one page of a longer list names the function that sorts the WHOLE
// list (data-sort-fn) and gives each sortable heading a key (data-sort): reordering the rows on
// screen would sort one page only. A first click uses data-sort-first (default ascending).
const TABLE_SORTERS = {
    alSortBy: (k, d) => alSortBy(k, d),
    secSortBy: (k, d) => secSortBy(k, d),
    auditSortBy: (k, d) => auditSortBy(k, d),
};

function markSortHeader(th, dir) {
    th.closest('tr').querySelectorAll('th').forEach(h => {
        h.classList.remove('sort-asc', 'sort-desc');
        const a = h.querySelector('.sort-icon'); if (a) a.remove();
    });
    th.classList.add(dir === 'desc' ? 'sort-desc' : 'sort-asc');
    const span = document.createElement('span');
    span.className = 'sort-icon';
    span.textContent = dir === 'desc' ? ' ▼' : ' ▲';
    th.appendChild(span);
}

/** Show the order a whole-list sort is in (also the default one before any click). */
function syncSortHeader(table, key, dir) {
    const th = table && table.querySelector(`th[data-sort="${key}"]`);
    if (th && !(th.classList.contains('sort-' + dir) && th.querySelector('.sort-icon'))) markSortHeader(th, dir);
}

function sortTable(th) {
    const table = th.closest('table');
    const tbody = table.querySelector('tbody');
    if (!tbody) return;

    if (table.dataset.sortFn) {
        const key = th.dataset.sort, fn = TABLE_SORTERS[table.dataset.sortFn];
        if (!key || !fn) return;
        const dir = th.classList.contains('sort-asc') ? 'desc'
            : th.classList.contains('sort-desc') ? 'asc' : (th.dataset.sortFirst || 'asc');
        markSortHeader(th, dir);
        fn(key, dir);
        return;
    }

    // Server-side sort for archives table
    if (table.id === 'archives-table') {
        const colMap = {
            'col-server': 'server_name', 'col-from': 'time_from', 'col-to': 'time_to',
            'col-records': 'message_count', 'col-compressed': 'file_size_bytes',
        };
        const cls = Array.from(th.classList).find(c => colMap[c]);
        if (cls) {
            const isAsc = th.classList.contains('sort-asc');
            table.querySelectorAll('th').forEach(h => { h.classList.remove('sort-asc','sort-desc'); const a = h.querySelector('.sort-icon'); if(a) a.remove(); });
            archiveSort = colMap[cls];
            archiveOrder = isAsc ? 'desc' : 'asc';
            th.classList.add(isAsc ? 'sort-desc' : 'sort-asc');
            const span = document.createElement('span'); span.className = 'sort-icon'; span.textContent = isAsc ? ' ▼' : ' ▲'; th.appendChild(span);
            loadArchives(1);
            return;
        }
    }

    const idx = Array.from(th.parentNode.children).indexOf(th);
    const rows = Array.from(tbody.querySelectorAll('tr'));
    if (rows.length === 0) return;

    // Toggle direction
    const isAsc = th.classList.contains('sort-asc');
    table.querySelectorAll('th').forEach(h => {
        h.classList.remove('sort-asc', 'sort-desc');
        const arrow = h.querySelector('.sort-icon');
        if (arrow) arrow.remove();
    });
    th.classList.add(isAsc ? 'sort-desc' : 'sort-asc');
    const arrowHtml = isAsc ? ' ▼' : ' ▲';
    const span = document.createElement('span');
    span.className = 'sort-icon';
    span.textContent = arrowHtml;
    th.appendChild(span);
    const dir = isAsc ? -1 : 1;

    rows.sort((a, b) => {
        const cellA = a.children[idx]?.textContent?.trim() || '';
        const cellB = b.children[idx]?.textContent?.trim() || '';
        // Try date first (yyyy/mm/dd or yyyy-mm-dd)
        if (cellA.match(/^\d{4}[\/-]/) && cellB.match(/^\d{4}[\/-]/)) return cellA.localeCompare(cellB) * dir;
        // Numeric ONLY when the WHOLE cell is a number (optional thousands commas
        // + size unit). A loose parseFloat treated "http://192.0.2.10:9000" as
        // numeric and parsed EVERY row to 192.0 → the compare was always 0 and
        // sorting a URL column did nothing.
        const numRe = /^-?[\d,]+(\.\d+)?\s*(?:B|KB|MB|GB|TB|bytes)?$/i;
        if (numRe.test(cellA) && numRe.test(cellB)) {
            const numA = parseFloat(cellA.replace(/,/g, ''));
            const numB = parseFloat(cellB.replace(/,/g, ''));
            if (!isNaN(numA) && !isNaN(numB)) return (numA - numB) * dir;
        }
        // String (URLs, names, auth type, …)
        return cellA.localeCompare(cellB) * dir;
    });

    rows.forEach(r => tbody.appendChild(r));
}

// A running job that is THROTTLED must say so wherever it is shown. Export pauses
// itself when the source Graylog is under load (phase `backpressure_wait`) and
// import pauses on target backpressure (`paused`); in both cases the record
// counter simply stops. Without a label the row reads as "stuck at 0%", which is
// exactly how a healthy, deliberately-waiting job gets mistaken for a hung one.
function jobPausedLabel(j) {
    if (!j || j.status !== 'running') return '';
    const p = j.phase || '';
    if (p === 'backpressure_wait') return t('job_paused_source');
    if (p === 'paused') return t('job_paused_target');
    return '';
}

// ---- Sidebar Job Status ----
async function checkRunningJobs() {
    try {
        const data = await fetchJSON(`${API}/jobs?limit=10`);
        // Filter truly running jobs (not ones that are done in _job_progress but DB not yet updated)
        const running = (data.items || []).filter(j => j.status === 'running' && j.progress_pct < 100);
        const el = document.getElementById('sidebar-job-status');
        const text = document.getElementById('sidebar-job-text');
        if (!el || !text) return;
        if (running.length === 0) {
            el.classList.add('hidden');
            el.style.display = 'none';
            return;
        }
        el.classList.remove('hidden');
        el.style.display = 'block';
        el.style.cursor = 'pointer';
        el.title = t('reopen_running_job') || 'Click to reopen';
        // Clicking reopens an active import modal on this page, else goes to /jobs.
        el.onclick = () => {
            const imp = running.find(j => j.job_type === 'import' && _activeImportJobId === j.id);
            if (imp && document.getElementById('import-modal')) reopenActiveImportModal();
            else window.location.href = '/jobs';
        };
        // Render EVERY running job (export + report can run at once). A job with
        // nothing to count yet gets an indeterminate "running" bar rather than a
        // stuck 0%. Reports used to be ALWAYS indeterminate because they had no
        // incremental progress; a wide-window report now reports each finished
        // slice, so honour that whenever it has a total to count against.
        // `progress_pct` is 0 (not null) from the moment a job row is created, so
        // "has a total to count" is the only honest signal that a bar is real.
        const isIndet = (j) => !j.messages_total && !(Number(j.progress_pct) > 0);
        text.innerHTML = running.map(j => {
            const indet = isIndet(j);
            const pct = j.progress_pct != null ? Number(j.progress_pct).toFixed(0) : 0;
            const elapsed = formatElapsed(j.started_at);
            const msgs = j.messages_done ? formatNumber(j.messages_done) : '0';
            const total = j.messages_total ? formatNumber(j.messages_total) : '?';
            const detail = jobNote(j.current_detail) || j.phase || '';
            // A paused job must SAY paused even after it has processed records —
            // the counter freezes, so "170,691 / 377,835,339" alone looks stuck.
            const paused = jobPausedLabel(j);
            // an AI summary's counts are charts; what it does now (waiting for the model ...) says more
            const aiSum = j.source === 'manual:ai-summary' && detail;
            let statusLine = indet ? (t('job_running') || 'Running…')
                                   : ((detail && !j.messages_done) || aiSum ? esc(detail) : `${msgs} / ${total}`);
            if (paused) {
                statusLine = `<span class="job-paused">⏸ ${esc(paused)}</span><br>${statusLine}`;
            }
            const head = indet ? esc(j.job_type) : `${esc(j.job_type)} <strong>${pct}%</strong>`;
            // A multi-week backlog export looks the same as a one-hour one here.
            const _eta = (j.status === 'running') ? formatEta(j.eta_seconds) : '';
            const etaSuffix = _eta
                ? ` · <span class="job-eta">${esc((t('eta_left') || 'about {v} left').replace('{v}', _eta))}</span>`
                : '';
            const bar = indet ? `<div class="progress-fill indet"></div>`
                              : `<div class="progress-fill" data-style="width:${pct}%"></div>`;
            // Wrap each job so consecutive jobs get a separator (see .sb-job CSS).
            return `<div class="sb-job">
                <div class="job-detail-full u044">
                    <span>${head} · ${elapsed}${etaSuffix}</span>
                    <div class="progress-bar u099">${bar}</div>
                    <span class="u091">${statusLine}</span>
                </div>
                <div class="job-detail-mini u067" title="${esc(j.job_type)} ${indet ? '' : pct + '%'} ${elapsed}">
                    <strong>${indet ? '···' : pct + '%'}</strong>
                    <div class="progress-bar u098">${bar}</div>
                </div>
            </div>`;
        }).join('');
    } catch (e) {}
}

// Poll every 5s
setInterval(checkRunningJobs, 5000);

// ---- Sidebar Collapse ----
function toggleSidebar() {
    const sidebar = document.getElementById('sidebar');
    sidebar.classList.toggle('collapsed');
    localStorage.setItem('sidebar-collapsed', sidebar.classList.contains('collapsed') ? '1' : '');
}

// Restore sidebar state on load
(function() {
    if (localStorage.getItem('sidebar-collapsed') === '1') {
        const sidebar = document.getElementById('sidebar');
        if (sidebar) sidebar.classList.add('collapsed');
    }
})();

// ---- Init ----
document.addEventListener('DOMContentLoaded', () => {
    // an AI-chat-only login has no job list to read
    const aiOnly = document.body.dataset.access === 'ai';
    setTimeout(() => { initCustomSelects(); initTooltips(); initTableSort(); if (!aiOnly) checkRunningJobs(); }, 100);

    const path = window.location.pathname;
    if (path === '/' || path === '') { loadDashboard(); loadOpenSearchStatus(); loadNotifyStatus(); startJobsPoll(loadRecentJobs); }
    else if (path === '/archives') { initColumnSettings(); loadArchives(); loadArchivePath(); _resumeRetryImport(); }
    else if (path === '/export') { loadExportPage().then(() => setTimeout(initCustomSelects, 200)); }
    else if (path === '/import') { window.location.href = '/archives'; return; }
    else if (path === '/jobs') { loadTable('#jobs-table', loadJobs); startJobsPoll(loadJobs); }
    else if (path === '/schedules') {
        // Render the schedule table immediately (it is a fast DB-only read) with
        // a loading spinner. Do NOT block it on /api/servers, which runs live
        // per-server connectivity + Data Node probes — those carry retries and
        // connect timeouts that take 20-40s when a node is slow or unreachable.
        // The server name is only a display fallback (schedules store their own
        // c.server); it fills in on the next poll once /api/servers resolves.
        loadTable('#schedules-table', () => loadSchedules().then(() => setTimeout(initCustomSelects, 200)));
        fetchJSON(`${API}/servers`).then(d => { if (d.items?.length) window._defaultServerName = d.items[0].name; }).catch(()=>{});
        startSchedPoll();
    }
    else if (path === '/notify-settings') loadNotifySettings();
    else if (path === '/logs') { loadRealtimeLog(); loadTable('#audit-table', loadAuditLog); loadAppAuditTimeline(); }
    else if (path === '/op-audit') { loadAuditData(1); loadAuditStatus(); loadAuditNginxConfig(); startJobsPoll(loadAuditStatus); }
    else if (path === '/settings') loadSettingsPage();
    else if (path === '/reports') { loadReportsPage(); startJobsPoll(refreshReportsLists); }
    else if (path === '/alerting') alInit();
});

// Re-translate dynamic JS-rendered content when language changes.
// applyI18n() handles static data-i18n elements; this re-fires each page's
// loader so JS-built innerHTML (badges, modal labels, table cells, etc.) is
// rebuilt under the new language without forcing a browser refresh.
document.addEventListener('langchange', () => {
    const path = window.location.pathname;
    if (path === '/' || path === '') {
        loadDashboard(); loadOpenSearchStatus(); loadNotifyStatus();
    } else if (path === '/archives') {
        loadArchives(typeof archivePage !== 'undefined' ? archivePage : 1);
        loadArchivePath();
    } else if (path === '/jobs') {
        loadJobs();
    } else if (path === '/schedules') {
        loadSchedules();
    } else if (path === '/notify-settings') {
        loadNotifySettings();
    } else if (path === '/logs') {
        loadRealtimeLog(); loadTable('#audit-table', loadAuditLog);
    } else if (path === '/op-audit') {
        loadAuditData(_auditPage || 1); loadAuditStatus(); loadAuditNginxConfig();
    } else if (path === '/settings') {
        loadSettingsPage();
    } else if (path === '/reports') {
        loadReportsPage();
    } else if (path === '/alerting') {
        alRenderAll();
    }
});

// --- API Audit page ---

let _auditPage = 1;
let _auditSort = {key: 'time', dir: 'desc'};

function auditSortBy(key, dir) { _auditSort = {key, dir}; loadAuditData(1); }

async function loadAuditData(page) {
    _auditPage = page || 1;
    const fromVal = document.getElementById('audit-filter-from')?.value || '';
    const toVal = document.getElementById('audit-filter-to')?.value || '';
    const params = new URLSearchParams({page: _auditPage, page_size: 50, sort: _auditSort.key, order: _auditSort.dir});
    const atable = document.querySelector('#audit-table[data-sort-fn]');
    if (atable) syncSortHeader(atable, _auditSort.key, _auditSort.dir);
    const user = document.getElementById('audit-filter-user')?.value;
    const method = document.getElementById('audit-filter-method')?.value;
    const uri = document.getElementById('audit-filter-uri')?.value;
    const sc = document.getElementById('audit-filter-status')?.value;
    const sens = document.getElementById('audit-filter-sensitive')?.checked;
    if (user) params.set('username', user);
    if (method) params.set('method', method);
    if (uri) params.set('uri', uri);
    if (sc) params.set('status_code', sc);
    if (sens) params.set('sensitive_only', 'true');
    if (fromVal) params.set('time_from', new Date(fromVal).toISOString());
    if (toVal) params.set('time_to', new Date(toVal).toISOString());
    const tbody = document.querySelector('#audit-table tbody');
    if (tbody) tbody.innerHTML = `<tr><td class="u146" colspan="8">${t('loading')}...</td></tr>`;

    try {
        const data = await fetchJSON(`${API}/audit?${params}`);
        if (!Array.isArray(data.items)) {
            if (tbody) tbody.innerHTML = '';
            rowsUnread('#audit-table', data);
        } else if (data.items.length === 0) {
            if (tbody) tbody.innerHTML = `<tr><td class="u146" colspan="8">${t('log_no_data')}</td></tr>`;
        } else {
            const methodColors = {GET:'#4caf50',POST:'#2196f3',PUT:'#ff9800',DELETE:'#f44336',PATCH:'#9c27b0'};
            if (tbody) tbody.innerHTML = data.items.map(a => {
                const mc = methodColors[a.method] || '#888';
                const sc = a.status_code >= 400 ? 'color:var(--danger)' : '';
                const sens = a.is_sensitive ? `<span class="u030" title="${esc(a.operation)}">⚠</span>` : '';
                const target = a.target_name || '';
                const sensIcon = a.is_sensitive ? `<span class="u018" title="${t('audit_sensitive_ops')}">${icon('warning',16)}</span>` : '';
                return `<tr class="u033" data-act="showAuditDetail" data-args="[${a.id}]">
                    <td class="u149">${formatDT(a.timestamp)}</td>
                    <td class="u077">${esc(a.server_name || '')}</td>
                    <td>${esc(a.username || '-')}</td>
                    <td class="u077">${esc(a.remote_addr || '')}</td>
                    <td>${esc(a.operation || '')}</td>
                    <td class="u119" title="${esc(a.uri)}">${esc(target || a.uri || '')}</td>
                    <td class="u139">${sensIcon}</td>
                </tr>`;
            }).join('');
        }
        // Pagination
        const totalPages = Math.ceil((data.total || 0) / (data.page_size || 50));
        const pag = document.getElementById('audit-pagination');
        if (pag && totalPages > 1) {
            let html = '';
            if (_auditPage > 1) html += `<button class="btn-sm btn-secondary" data-act="loadAuditData" data-args="[${_auditPage-1}]">${icon('arrow_left')}</button>`;
            html += `<span class="u100">${_auditPage} / ${totalPages} (${data.total})</span>`;
            if (_auditPage < totalPages) html += `<button class="btn-sm btn-secondary" data-act="loadAuditData" data-args="[${_auditPage+1}]">${icon('arrow_right')}</button>`;
            pag.innerHTML = html;
        } else if (pag) {
            pag.innerHTML = data.total ? `<span class="u022">${data.total} ${t('unit_records')}</span>` : '';
        }

        // Stats
        const stats = await fetchJSON(`${API}/audit/stats?hours=24`);
        const s1 = document.getElementById('audit-stat-total');
        const s2 = document.getElementById('audit-stat-users');
        const s3 = document.getElementById('audit-stat-errors');
        const s4 = document.getElementById('audit-stat-sensitive');
        const sLF = document.getElementById('audit-stat-loginfail');
        if (stats.error) {                          // "0 failed logins" would be a statement
            [s1, s2, sLF, s4].forEach(c => { if (c) c.querySelector('.card-value').textContent = '-'; });
            return;
        }
        if (s1) s1.querySelector('.card-value').textContent = formatNumber(stats.total || 0);
        if (s2) s2.querySelector('.card-value').textContent = stats.unique_users || 0;
        if (sLF) sLF.querySelector('.card-value').textContent = stats.login_failures || 0;
        if (s4) s4.querySelector('.card-value').textContent = stats.sensitive || 0;
        // Sparklines
        const sp = stats.sparkline || {};
        if (s1 && sp.ops && !s1.querySelector('.sparkline-svg')) s1.insertAdjacentHTML('beforeend', buildSparkSVG(sp.ops, '#6c63ff', 'number'));
        if (s2 && sp.ops && !s2.querySelector('.sparkline-svg')) s2.insertAdjacentHTML('beforeend', buildSparkSVG(sp.ops, '#4caf50', 'number'));
        if (sLF && sp.login_failures && !sLF.querySelector('.sparkline-svg')) sLF.insertAdjacentHTML('beforeend', buildSparkSVG(sp.login_failures, '#ff9800', 'number'));
        if (s4 && sp.sensitive && !s4.querySelector('.sparkline-svg')) s4.insertAdjacentHTML('beforeend', buildSparkSVG(sp.sensitive, '#f44336', 'number'));
    } catch (e) {
        if (tbody) tbody.innerHTML = `<tr><td class="u145" colspan="7">${t('load_failed')}</td></tr>`;
    }
}

async function loadAuditStatus() {
    try {
        const st = await fetchJSON(`${API}/audit/status`);
        const bar = document.getElementById('audit-listener-status');
        const last = document.getElementById('audit-last-received');
        const btn = document.getElementById('audit-toggle-btn');
        if (btn) {
            btn.dataset.enabled = st.enabled ? '1' : '0';
            if (st.enabled) {
                btn.className = 'btn-sm btn-danger';
                btn.innerHTML = `${icon('pause',14)} ${t('btn_disable')}`;
            } else {
                btn.className = 'btn-sm btn-success';
                btn.innerHTML = `${icon('play',14)} ${t('btn_enable')}`;
            }
        }
        if (bar) {
            if (st.enabled && st.listening) {
                const ips = st.allowed_ips?.join(', ') || '-';
                const rx = st.last_received_at
                    ? `${t('audit_last_received')}: ${formatDT(st.last_received_at)} (${formatNumber(st.received)} ${t('audit_received_count')})`
                    : `${t('audit_last_received')}: -`;
                const hbAlert = st.heartbeat_alert
                    ? `<span class="u019">${icon('warning',14)} ${t('audit_heartbeat_alert')}</span>`
                    : '';
                const ret = st.retention_days ? `<span class="u123">${t('audit_retention')}: ${st.retention_days} ${t('audit_retention_days')}</span>` : '';
                bar.innerHTML = `<span class="u021">● ${t('audit_listening')}</span>`
                    + `<span>UDP :${st.port}</span>`
                    + `<span class="u123">${rx}</span>`
                    + ret
                    + hbAlert;
            } else if (st.enabled && st.bind_error) {
                bar.innerHTML = `<span class="u019">${icon('warning',14)} ${t('audit_bind_blocked').replace('{port}', esc(String(st.port)))}</span>`
                    + `<span class="u123">${esc(st.bind_error)}</span>`;
            } else if (st.enabled) {
                bar.innerHTML = `<span class="u032">● ${t('audit_starting')}...</span>`;
            } else {
                bar.innerHTML = '';
            }
        }
        if (last) last.textContent = '';
    } catch (e) {}
}

async function toggleAuditEnabled() {
    const btn = document.getElementById('audit-toggle-btn');
    if (btn) btn.disabled = true;
    try {
        // Ask for the state this button offers, not "flip it": another admin may
        // have changed it since this page last read it.
        const want = !(btn && btn.dataset.enabled === '1');
        const r = await fetchJSON(`${API}/audit/toggle`, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({enabled: want}),
        });
        if (r && r.code === 'already_in_state') showAlert(esc(t('audit_toggle_stale')));
        await loadAuditStatus();
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function showAuditDetail(id) {
    try {
        const entry = await fetchJSON(`${API}/audit/${id}`);
        const el = document.getElementById('audit-detail-content');
        if (!el) return;
        let bodyHtml = '';
        if (entry.request_body) {
            let formatted = null;
            try {
                formatted = JSON.stringify(JSON.parse(entry.request_body), null, 2);
            } catch {
                // Truncated JSON — try to pretty-print what we have
                try {
                    // Simple heuristic: add enough closing braces/brackets
                    let fix = entry.request_body.replace(/\.\.\.\[truncated\]$/, '');
                    fix = fix.replace(/,[^,]*$/, '');  // remove incomplete last field
                    const opens = (fix.match(/[{[]/g) || []).length;
                    const closes = (fix.match(/[}\]]/g) || []).length;
                    for (let i = 0; i < opens - closes; i++) fix += fix.includes('[') ? ']' : '}';
                    formatted = JSON.stringify(JSON.parse(fix), null, 2) + '\n... (truncated)';
                } catch { /* give up */ }
            }
            if (formatted) {
                bodyHtml = `<pre class="log-output u124">${_syntaxHL(formatted)}</pre>`;
            } else {
                bodyHtml = `<pre class="log-output u125">${esc(entry.request_body)}</pre>`;
            }
        }
        const L = 'class="audit-k"';
        const V = 'class="audit-v"';
        const tgt = entry.target_name || '';
        el.innerHTML = `
            <table class="u151">
                <tr><td ${L}>${t('th_time')}</td><td ${V}>${formatDT(entry.timestamp)}</td></tr>
                <tr><td ${L}>${t('login_username')}</td><td ${V}>${esc(entry.username || '-')}</td></tr>
                <tr><td ${L}>${t('audit_operation')}</td><td ${V}>${esc(entry.operation || '-')}</td></tr>
                <tr><td ${L}>${t('audit_target')}</td><td ${V}>${esc(tgt || '-')}</td></tr>
                <tr><td ${L}>${t('audit_sensitive_ops')}</td><td ${V}>${entry.is_sensitive ? `<span class="u018">${icon('warning',16)} ${t('audit_sensitive_yes')}</span>` : '-'}</td></tr>
                <tr><td ${L}>${t('audit_method')}</td><td ${V}><strong>${esc(entry.method)}</strong> ${entry.status_code}</td></tr>
                <tr><td ${L}>URI</td><td ${V}>${esc(entry.uri)}${entry.query_string ? '?' + esc(entry.query_string) : ''}</td></tr>
                <tr><td ${L}>${t('audit_ip')}</td><td ${V}>${esc(entry.remote_addr)}</td></tr>
                <tr><td ${L}>${t('audit_user_agent')}</td><td class="u130" ${V}>${esc(entry.user_agent || '-')}</td></tr>
                <tr><td ${L}>${t('audit_response_time')}</td><td ${V}>${(entry.request_time_ms || 0).toFixed(1)} ms</td></tr>
                <tr><td ${L}>${t('audit_server')}</td><td ${V}>${esc(entry.server_name || '-')}</td></tr>
            </table>
            ${bodyHtml ? `<div class="u138"><h4 class="u117">${t('audit_request_body')}</h4><button class="u135" data-act="copyAuditBody" data-act-self>${t('btn_copy')}</button><div class="u066" id="audit-body-raw">${esc(entry.request_body)}</div>${bodyHtml}</div>` : ''}
        `;
        document.getElementById('audit-detail-modal').style.display = 'flex';
    } catch (e) {}
}

async function loadAuditNginxConfig() {
    try {
        const cfg = await fetchJSON(`${API}/audit/nginx-config`);
        const el = document.getElementById('audit-nginx-config');
        const port = cfg.server_block?.match(/:(\d+),/)?.[1] || '8991';
        if (el) el.innerHTML = _nginxHL(
`# ======================================================
# Step 1: /etc/nginx/nginx.conf
# Add inside http { } block, BEFORE "include" lines
# ======================================================
#
# http {
#     ...existing settings...
#
${cfg.log_format}
#
#     include /etc/nginx/conf.d/*.conf;      <-- must be AFTER log_format
#     include /etc/nginx/sites-enabled/*;    <-- must be AFTER log_format
# }

# ======================================================
# Step 2: Graylog site config
# e.g. /etc/nginx/sites-available/graylog.conf
# Add inside server { } block
# ======================================================
#
# server {
#     ...existing settings...
#
${cfg.server_block}
#
# }

# ======================================================
# Step 3: Open UDP port ${port} on jt-glogarch server
# ======================================================
# sudo ufw allow ${port}/udp
# or: sudo firewall-cmd --add-port=${port}/udp --permanent && sudo firewall-cmd --reload

# ======================================================
# Step 4: Test and reload nginx (on each Graylog server)
# ======================================================
# sudo nginx -t && sudo systemctl reload nginx`);
    } catch (e) {}
}

function _nginxHL(text) {
    // nginx config syntax highlighting
    // Content is from our own API (safe), so we escape < > & only, not quotes
    const e = s => s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    const C = '#6a9955', D = '#569cd6', S = '#ce9178', V = '#dcdcaa', T = '#4ec9b0', P = '#c586c0';
    return text.split('\n').map(line => {
        let s = e(line);
        if (/^\s*#/.test(line)) return `<span data-style="color:${C}">${s.replace(/(Step \d)/g, `</span><span data-style="color:${P};font-weight:600">$1</span><span data-style="color:${C}">`)}</span>`;
        s = s.replace(/\b(http|server|location|log_format|access_log|client_body_buffer_size|include|sudo|nginx|systemctl|ufw|firewall-cmd)\b/g, `<span data-style="color:${D};font-weight:600">$1</span>`);
        s = s.replace(/('[^']*')/g, `<span data-style="color:${S}">$1</span>`);
        s = s.replace(/(\$\w+)/g, `<span data-style="color:${V}">$1</span>`);
        s = s.replace(/(escape=json|syslog:server=|facility=|tag=)/g, `<span data-style="color:${T}">$1</span>`);
        return s;
    }).join('\n');
}

function _syntaxHL(json) {
    // JSON syntax highlighting — returns HTML with color spans
    return esc(json).replace(
        /("(?:\\.|[^"\\])*")\s*:/g,  // keys
        '<span class="u006">$1</span>:'
    ).replace(
        /:\s*("(?:\\.|[^"\\])*")/g,  // string values
        ': <span class="u010">$1</span>'
    ).replace(
        /:\s*(\d+\.?\d*)/g,  // numbers
        ': <span class="u014">$1</span>'
    ).replace(
        /:\s*(true|false)/g,  // booleans
        ': <span class="u016">$1</span>'
    ).replace(
        /:\s*(null)/g,  // null
        ': <span class="u007">$1</span>'
    );
}

function copyAuditNginxConfig() {
    const el = document.getElementById('audit-nginx-config');
    if (el) navigator.clipboard.writeText(el.textContent).then(() => showAlert(t('msg_copied'))).catch(() => {});
}


// ============================================================
// System Settings page — Graylog servers + OpenSearch (Web UI editable)
// ============================================================

let _serversCache = [];
let _osCache = {};

function _setResult(elId, ok, msg) {
    const el = document.getElementById(elId);
    if (el) el.innerHTML = `<span data-style="color:${ok ? 'var(--success)' : 'var(--danger)'}">${esc(msg)}</span>`;
}

function _secretField(id, val) {
    return `<div class="secret-field"><input type="password" id="${id}" value="${esc(val || '')}" autocomplete="new-password"><button type="button" class="secret-toggle" data-act="toggleSecret" data-act-self tabindex="-1" title="Show/Hide">${icon('eye_closed')}</button></div>`;
}

async function loadSettingsPage() {
    const [servers, os, imp] = await Promise.all([
        fetchJSON(`${API}/config/servers`),
        fetchJSON(`${API}/config/opensearch`),
        fetchJSON(`${API}/config/import-defaults`),
    ]);
    _serversCache = servers.items || [];
    _osCache = os || {};
    renderServersTable(servers);
    const modeSel = document.getElementById('settings-export-mode');
    if (modeSel && servers.export_mode) modeSel.value = servers.export_mode;
    toggleMaxResultHint(modeSel ? modeSel.value : 'api');
    renderOpenSearchForm(os);
    renderImportDefaultsForm(imp || {});
    renderAdminForm();
    applyI18n();
    loadIpamSettings();
    loadMispSettings();
    loadWebSearchSettings();
    loadCveLookupSettings();
    loadPrivacySettings();
    loadTwoStep();
}

// Settings form twin of onGelfHostChange: the API URL is required for every
// import, and the answer is almost always http://<gelf-host>:9000 — suggest it
// while the field is empty or still carrying our own suggestion, but never
// overwrite something the operator typed.
function onSettingsImpHostInput(host) {
    const api = document.getElementById('settings-imp-api-url');
    if (!api) return;
    if (api.value && api.dataset.suggested !== '1') return;
    api.value = (host || '').trim() ? `http://${host.trim()}:9000` : '';
    api.dataset.suggested = '1';
}

function renderImportDefaultsForm(c) {
    const el = document.getElementById('settings-import-form');
    if (!el) return;
    if (!c || c.error) { el.innerHTML = `<div class="pk-err">${unreadText(c)}</div>`; return; }
    el.innerHTML = `
      <div class="form-group"><label>${t('settings_imp_gelf_host')}</label>
        <input type="text" id="settings-imp-host" value="${esc(c.gelf_host || '')}" placeholder="192.168.1.10" data-act-input="onSettingsImpHostInput"></div>
      <div class="u039">
        <div class="form-group"><label>${t('settings_imp_gelf_port')}</label>
          <input type="text" id="settings-imp-port" value="${esc(String(c.gelf_port || 32202))}"></div>
        <div class="form-group"><label>${t('settings_imp_gelf_proto')}</label>
          <select id="settings-imp-proto" class="u131">
            <option value="tcp" ${(c.gelf_protocol || 'tcp') === 'tcp' ? 'selected' : ''}>TCP</option>
            <option value="udp" ${c.gelf_protocol === 'udp' ? 'selected' : ''}>UDP</option>
          </select></div>
      </div>
      <div class="form-group"><label>${t('settings_imp_api_url')}</label>
        <input type="text" id="settings-imp-api-url" value="${esc(c.target_api_url || (c.gelf_host ? `http://${c.gelf_host}:9000` : ''))}" data-suggested="${c.target_api_url ? '' : '1'}" placeholder="http://192.168.1.10:9000"></div>
      <div class="form-group"><label>${t('settings_imp_api_token')}</label>${_secretField('settings-imp-token', c.target_api_token)}</div>
      <div class="form-group"><label>${t('settings_imp_api_user')}</label>
        <input type="text" id="settings-imp-user" value="${esc(c.target_api_username || '')}" autocomplete="off"></div>
      <div class="form-group"><label>${t('settings_imp_api_pass')}</label>${_secretField('settings-imp-pass', c.target_api_password)}</div>`;
}

function _gatherImportBody() {
    return {
        gelf_host: document.getElementById('settings-imp-host')?.value?.trim() || '',
        gelf_port: document.getElementById('settings-imp-port')?.value?.trim() || '32202',
        gelf_protocol: document.getElementById('settings-imp-proto')?.value || 'tcp',
        target_api_url: document.getElementById('settings-imp-api-url')?.value?.trim() || '',
        target_api_token: document.getElementById('settings-imp-token')?.value || '',
        target_api_username: document.getElementById('settings-imp-user')?.value?.trim() || '',
        target_api_password: document.getElementById('settings-imp-pass')?.value || '',
    };
}

async function saveImportDefaults() {
    if (!formWasRead('settings-imp-host', 'settings-import-result')) return;
    const r = await fetchJSON(`${API}/config/import-defaults`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(_gatherImportBody()),
    });
    _setResult('settings-import-result', !r.error, r.error || t('settings_saved'));
    if (!r.error) loadSettingsPage();
}

async function testImportDefaults() {
    _setResult('settings-import-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/config/import-defaults/test`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(_gatherImportBody()),
    });
    if (r.connected) {
        _setResult('settings-import-result', true, `${t('test_ok')} — Graylog ${esc(r.version || '')}`);
    } else {
        _setResult('settings-import-result', false, esc(r.error || t('test_failed')));
    }
}

function renderServersTable(data) {
    const tbody = document.querySelector('#servers-table tbody');
    if (!tbody) return;
    if (rowsUnread('#servers-table', data)) return;
    const items = data.items;
    const def = data.default_server || '';
    if (!items.length) {
        tbody.innerHTML = `<tr><td class="u142" colspan="6">${t('settings_none')}</td></tr>`;
        return;
    }
    tbody.innerHTML = items.map(s => {
        const auth = s.auth_token ? t('settings_auth_token') : (s.username ? t('settings_auth_userpass') : '-');
        const isDef = s.name === def;
        const osCell = s.has_opensearch ? t('settings_yes') : t('settings_no');
        const defCell = isDef
            ? `<span class="u020">${t('settings_is_default')}</span>`
            : `<button class="btn-sm btn-secondary" data-act="setDefaultServer" data-arg="${esc(s.name)}">${icon('check', 14)} ${t('settings_make_default')}</button>`;
        return `<tr>
            <td>${esc(s.name)}</td>
            <td>${esc(s.url)}</td>
            <td>${esc(auth)}</td>
            <td>${esc(osCell)}</td>
            <td>${defCell}</td>
            <td>
                <button class="btn-sm btn-secondary" data-act="testGraylogServer" data-arg="${esc(s.name)}">${icon('refresh', 14)} ${t('btn_test_connection')}</button>
                <button class="btn-sm btn-secondary" data-act="flushServer" data-arg="${esc(s.name)}" title="${esc(t('flush_target_hint'))}">${icon('refresh', 14)} ${t('flush_server')}</button>
                <button class="btn-sm btn-secondary" data-act="openServerModal" data-arg="${esc(s.name)}" data-icon-btn>${icon('edit', 14)} ${t('btn_edit')}</button>
                <button class="btn-sm btn-danger" data-act="deleteServer" data-arg="${esc(s.name)}">${icon('trash', 14)} ${t('btn_delete')}</button>
            </td>
        </tr>`;
    }).join('');
}

function buildServerForm(s) {
    s = s || {};
    const os = s.opensearch || {};
    const dnOn = !!(s.datanode && s.datanode.connected);
    const hasOs = !!s.has_opensearch;
    const authType = s.auth_token ? 'token' : (s.username ? 'userpass' : 'token');
    return `
      <input type="hidden" id="srv-orig-name" value="${esc(s.name || '')}">
      <div class="form-group"><label>${t('settings_srv_name')}</label>
        <input type="text" id="srv-name" value="${esc(s.name || '')}" ${s.name ? 'readonly' : ''} placeholder="graylog-main"></div>
      <div class="form-group"><label>${t('settings_srv_url')}</label>
        <input type="text" id="srv-url" value="${esc(s.url || '')}" placeholder="http://192.168.1.10:9000"></div>
      <div class="form-group"><label>${t('settings_srv_auth_type')}</label>
        <select id="srv-auth-type" class="u131" data-act-change="_toggleSrvAuth">
          <option value="token" ${authType === 'token' ? 'selected' : ''}>${t('settings_auth_token')}</option>
          <option value="userpass" ${authType === 'userpass' ? 'selected' : ''}>${t('settings_auth_userpass')}</option>
        </select></div>
      <div class="form-group" id="srv-token-group"><label>${t('settings_srv_token')}</label>${_secretField('srv-token', s.auth_token)}</div>
      <div class="form-group" id="srv-user-group"><label>${t('settings_srv_user')}</label>
        <input type="text" id="srv-user" value="${esc(s.username || '')}" autocomplete="off"></div>
      <div class="form-group" id="srv-pass-group"><label>${t('settings_srv_pass')}</label>${_secretField('srv-pass', s.password)}</div>
      <div class="form-group"><label class="u065">
        <input type="checkbox" id="srv-verify-ssl" ${s.verify_ssl ? 'checked' : ''}> ${t('settings_verify_ssl')}</label></div>
      <hr class="u003">
      <div class="form-group u022 dn-managed" id="srv-dn-managed" ${dnOn ? '' : 'data-style="display:none"'}>${esc(t('dn_managed_note'))}</div>
      <div class="form-group" id="srv-os-enable-group" ${dnOn ? 'data-style="display:none"' : ''}><label class="u065">
        <input type="checkbox" id="srv-os-enable" ${hasOs && !dnOn ? 'checked' : ''} data-act-change="_toggleSrvOs"> ${t('settings_per_os_enable')}</label></div>
      <div id="srv-os-group" data-style="${hasOs && !dnOn ? '' : 'display:none'}">
        <div class="form-group"><label>${t('settings_os_hosts')}</label>
          <textarea class="u150" id="srv-os-hosts" rows="2">${esc((os.hosts || []).join('\n'))}</textarea></div>
        <div class="form-group"><label>${t('settings_os_user')}</label>
          <input type="text" id="srv-os-user" value="${esc(os.username || '')}" autocomplete="off"></div>
        <div class="form-group"><label>${t('settings_os_pass')}</label>${_secretField('srv-os-pass', os.password)}</div>
        <div class="form-group"><label class="u065">
          <input type="checkbox" id="srv-os-verify" ${os.verify_ssl ? 'checked' : ''}> ${t('settings_verify_ssl')}</label></div>
      </div>
      <hr class="u003">
      <div class="form-group"><label>${icon('server', 14)} ${esc(t('dn_section_title'))}</label>
        <div id="srv-dn-box" class="dn-box">${s.name ? `<span class="u022">${esc(t('loading'))}…</span>` : `<span class="u022">${esc(t('dn_new_server_note'))}</span>`}</div>
      </div>`;
}

// ---- Graylog Data Node access (beta) ------------------------------------
// Only for a SAVED server: the certificate is issued with that server's own
// stored Graylog account, never with what the form currently shows.
let _dnServer = null;

async function loadServerDataNode(name) {
    _dnServer = name;
    const box = document.getElementById('srv-dn-box');
    if (!box) return;
    box.innerHTML = `<span class="u022">${esc(t('loading'))}…</span>`;
    const r = await fetchJSON(`${API}/config/servers/${encodeURIComponent(name)}/datanode`);
    if (_dnServer !== name) return;
    box.innerHTML = _dnBoxHtml(r || {});
    _dnSyncOsFields(!!(r && r.status && r.status.connected));
    initCustomSelects();
}

// CJK labels take a full-width colon and parentheses.
function _dnColon() { return getLang() === 'en' ? ': ' : '：'; }
function _dnParen(x) { return getLang() === 'en' ? ` (${x})` : `（${x}）`; }

// A connected Data Node owns the server's OpenSearch block: hide the manual
// per-server OpenSearch fields and say why.
function _dnSyncOsFields(connected) {
    const g = document.getElementById('srv-os-enable-group');
    const os = document.getElementById('srv-os-group');
    const note = document.getElementById('srv-dn-managed');
    if (g) g.style.display = connected ? 'none' : '';
    if (note) note.style.display = connected ? '' : 'none';
    if (connected && os) os.style.display = 'none';
    if (connected) { const cb = document.getElementById('srv-os-enable'); if (cb) cb.checked = false; }
}

function _dnStatusHtml(st) {
    if (!st || !st.connected) return '';
    const days = (st.days_left != null) ? t('dn_days_left').replace('{n}', st.days_left) : '';
    let warn = '';
    if (!st.files_present) warn = `<div class="status-failed">${esc(t('dn_files_missing'))}</div>`;
    else if (st.renewal_due) warn = `<div class="u030">${esc(t('dn_renewal_due'))}</div>`;
    return `<div class="dn-meta">
        <div><span class="status-completed">${esc(t('dn_connected'))}</span></div>
        <div>${esc(t('dn_hosts_label_short') + _dnColon())}<code>${esc((st.hosts || []).join(', '))}</code></div>
        <div>${esc(t('dn_principal') + _dnColon())}<code>${esc(st.principal || '')}</code> · ${esc(t('dn_role') + _dnColon())}<code>${esc((st.roles || []).join(', '))}</code></div>
        <div>${esc(t('dn_valid_until') + _dnColon() + formatDT(st.not_after ? st.not_after + 'Z' : ''))}${days ? ' · ' + esc(days) : ''}</div>
        ${warn}
    </div>`;
}

function _dnBoxHtml(r) {
    const st = r.status || {};
    const nodes = r.nodes || [];
    let html = '';
    if (r.error && !st.connected) {
        return `<div class="status-failed">${esc(r.error)}</div>`;
    }
    if (nodes.length) {
        html += `<div class="u022">${esc(t('dn_found').replace('{n}', nodes.length))} `
            + nodes.map(n => `<code>${esc(n.hostname || '')}</code>` + esc(_dnParen((n.status || '?') + (n.version ? ', ' + n.version : '')))).join(', ')
            + `</div>`;
    } else if (!st.connected) {
        return `<div class="u022">${esc(t('dn_none'))}</div>`;
    }
    if (st.connected) {
        html += _dnStatusHtml(st);
        html += `<div class="dn-actions">
            <button type="button" class="btn-sm btn-secondary" data-act="testServerDataNode">${icon('refresh', 14)} ${esc(t('btn_test_connection'))}</button>
            <button type="button" class="btn-sm btn-secondary" data-act="renewServerDataNode">${icon('shield', 14)} ${esc(t('dn_btn_renew'))}</button>
            <button type="button" class="btn-sm btn-danger" data-act="disconnectServerDataNode">${icon('trash', 14)} ${esc(t('dn_btn_disconnect'))}</button>
        </div>`;
    } else {
        const hosts = (r.discovered_hosts || []).join('\n');
        html += `<div class="u022 dn-intro">${esc(t('dn_intro'))}</div>
          <div class="form-group"><label>${esc(t('dn_hosts_label'))}</label>
            <textarea class="u150" id="srv-dn-hosts" rows="2">${esc(hosts)}</textarea>
            <div class="u022">${esc(t('dn_hosts_hint'))}</div></div>
          <div class="form-group"><label>${esc(t('dn_lifetime_label'))}</label>
            <input type="number" id="srv-dn-lifetime" min="7" max="3650" value="90"></div>
          <div class="form-group"><label class="u065">
            <input type="checkbox" id="srv-dn-verify-host"> ${esc(t('dn_verify_host'))}</label></div>
          <div class="dn-actions">
            <button type="button" class="btn-sm btn-primary" data-act="connectServerDataNode">${icon('lock', 14)} ${esc(t('dn_btn_connect'))}</button>
          </div>`;
    }
    html += `<div id="srv-dn-result" class="test-result-line"></div>`;
    return html;
}

function _dnResult(ok, msg, extraHtml) {
    const el = document.getElementById('srv-dn-result');
    if (!el) return;
    el.innerHTML = `<span class="${ok ? 'status-completed' : 'status-failed'}">${esc(msg)}</span>` + (extraHtml || '');
}

function _dnTestText(tst) {
    if (!tst) return '';
    return t('dn_connect_ok').replace('{cluster}', tst.cluster_name || '?')
        .replace('{version}', tst.version || '?').replace('{status}', tst.status || '?');
}

async function connectServerDataNode(replace) {
    const name = _dnServer;
    if (!name) return;
    const hosts = (document.getElementById('srv-dn-hosts')?.value || '').split('\n').map(h => h.trim()).filter(Boolean);
    const lifetime = parseInt(document.getElementById('srv-dn-lifetime')?.value || '90', 10) || 90;
    const verify = !!document.getElementById('srv-dn-verify-host')?.checked;
    _dnResult(true, t('dn_connecting'));
    const r = await fetchJSON(`${API}/config/servers/${encodeURIComponent(name)}/datanode/connect`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hosts, lifetime_days: lifetime, verify_hostname: verify, replace_opensearch: !!replace }),
    });
    if (r && r.code === 'replace_opensearch') {
        showConfirm(t('dn_section_title'), t('dn_replace_confirm'), () => connectServerDataNode(true));
        _dnResult(false, r.error || '');
        return;
    }
    if (!r || r.error) { _dnResult(false, (r && r.error) || t('unknown_error')); return; }
    await _refreshServersCacheAfterDn(name);
    _dnResult(true, _dnTestText(r.test));
}

async function _refreshServersCacheAfterDn(name) {
    try {
        const d = await fetchJSON(`${API}/config/servers`);
        if (d && d.items) { _serversCache = d.items; renderServersTable(d); }
    } catch (e) { console.warn('servers refresh failed', e); }
    const keep = document.getElementById('srv-dn-result')?.innerHTML || '';
    await loadServerDataNode(name);
    const el = document.getElementById('srv-dn-result');
    if (el && keep) el.innerHTML = keep;
}

async function testServerDataNode() {
    const name = _dnServer;
    if (!name) return;
    _dnResult(true, t('loading') + '…');
    const r = await fetchJSON(`${API}/config/servers/${encodeURIComponent(name)}/datanode/test`, { method: 'POST' });
    if (!r || r.error) { _dnResult(false, (r && r.error) || t('unknown_error')); return; }
    if (r.test && r.test.connected) _dnResult(true, _dnTestText(r.test));
    else _dnResult(false, `${t('test_failed')}: ${(r.test && r.test.error) || t('unknown_error')}`);
}

async function renewServerDataNode() {
    const name = _dnServer;
    if (!name) return;
    _dnResult(true, t('dn_connecting'));
    const r = await fetchJSON(`${API}/config/servers/${encodeURIComponent(name)}/datanode/renew`, { method: 'POST' });
    if (!r || r.error) { _dnResult(false, (r && r.error) || t('unknown_error')); return; }
    await _refreshServersCacheAfterDn(name);
    _dnResult(true, t('dn_renewed') + (r.test && r.test.connected ? ' · ' + _dnTestText(r.test) : ''));
}

function disconnectServerDataNode() {
    const name = _dnServer;
    if (!name) return;
    showConfirm(t('dn_section_title'), t('dn_disconnect_confirm').replace('{name}', name), () => _doDisconnectDn(name, false));
}

async function _doDisconnectDn(name, confirmSchedules) {
    const r = await fetchJSON(`${API}/config/servers/${encodeURIComponent(name)}/datanode/disconnect`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirm: !!confirmSchedules }),
    });
    if (r && r.code === 'schedules_use_datanode') {
        showConfirm(t('dn_section_title'),
            t('dn_schedules_confirm').replace('{list}', (r.schedules || []).join(', ')),
            () => _doDisconnectDn(name, true));
        return;
    }
    if (!r || r.error) { _dnResult(false, (r && r.error) || t('unknown_error')); return; }
    await _refreshServersCacheAfterDn(name);
    _dnResult(true, t('dn_disconnected') + ((r.revoke_errors || []).length ? ' (' + r.revoke_errors.join('; ') + ')' : ''));
}

function _toggleSrvAuth() {
    const type = document.getElementById('srv-auth-type')?.value;
    const tok = document.getElementById('srv-token-group');
    const usr = document.getElementById('srv-user-group');
    const pas = document.getElementById('srv-pass-group');
    if (tok) tok.style.display = (type === 'token') ? '' : 'none';
    if (usr) usr.style.display = (type === 'userpass') ? '' : 'none';
    if (pas) pas.style.display = (type === 'userpass') ? '' : 'none';
}

function _toggleSrvOs() {
    const on = document.getElementById('srv-os-enable')?.checked;
    const g = document.getElementById('srv-os-group');
    if (g) g.style.display = on ? '' : 'none';
}

function openServerModal(name) {
    const s = name ? _serversCache.find(x => x.name === name) : null;
    const title = document.getElementById('server-modal-title');
    if (title) title.innerHTML = icon('server') + ' ' + esc(s ? t('settings_edit_server') : t('settings_add_server'));
    document.getElementById('server-modal-form').innerHTML = buildServerForm(s);
    _setResult('server-modal-result', true, '');
    document.getElementById('server-modal-result').innerHTML = '';
    document.getElementById('server-modal').style.display = 'flex';
    _toggleSrvAuth();
    _dnServer = null;
    if (s && s.name) loadServerDataNode(s.name);
}

function _gatherServerBody() {
    const v = id => (document.getElementById(id)?.value || '').trim();
    const ck = id => !!document.getElementById(id)?.checked;
    const authType = document.getElementById('srv-auth-type')?.value;
    const body = {
        name: v('srv-name'),
        url: v('srv-url'),
        verify_ssl: ck('srv-verify-ssl'),
    };
    body.auth_type = authType === 'token' ? 'token' : 'password';
    if (authType === 'token') {
        body.auth_token = v('srv-token');
        body.username = '';
        body.password = '';
    } else {
        body.username = v('srv-user');
        body.password = v('srv-pass');
        body.auth_token = '';
    }
    if (ck('srv-os-enable')) {
        const hosts = v('srv-os-hosts').split('\n').map(h => h.trim()).filter(Boolean);
        body.opensearch = {
            hosts,
            username: v('srv-os-user'),
            password: v('srv-os-pass'),
            verify_ssl: ck('srv-os-verify'),
        };
    } else {
        body.opensearch = { hosts: [] };  // explicit empty → drop per-server OS
    }
    return body;
}

async function saveServer() {
    const body = _gatherServerBody();
    if (!body.name || !body.url) { _setResult('server-modal-result', false, t('settings_srv_name') + ' / ' + t('settings_srv_url')); return; }
    const r = await fetchJSON(`${API}/config/servers`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    if (r.error) { _setResult('server-modal-result', false, r.error); return; }
    document.getElementById('server-modal').style.display = 'none';
    loadSettingsPage();
}

// Render Graylog JVM heap sizing advice from a connection-test response.
function _heapAdviceHtml(heap) {
    if (!heap || !heap.heap_max_gb) return '';
    const used = (heap.used_pct != null) ? `（${t('heap_used')} ${heap.used_pct}%）` : '';
    let verdict, cls;
    if (heap.level === 'low') { verdict = t('heap_low').replace('{n}', heap.recommended_min_gb); cls = 'status-failed'; }
    else if (heap.level === 'ok') { verdict = t('heap_ok').replace('{n}', heap.recommended_min_gb); cls = 'u022'; }
    else { verdict = t('heap_good'); cls = 'status-completed'; }
    return `<div class="test-result-line mt4">`
        + `${t('heap_label')}: <b>${heap.heap_max_gb} GB</b>${used} — <span class="${cls}">${esc(verdict)}</span>`
        + (heap.level !== 'good' ? `<br><span class="u022">${t('heap_hint')}</span>` : '')
        + `</div>`;
}

async function testServerFromModal() {
    const body = _gatherServerBody();
    // Omit masked secrets so the backend falls back to the stored value.
    if (body.auth_token && body.auth_token.includes('***')) delete body.auth_token;
    if (body.password && body.password.includes('***')) delete body.password;
    if (!body.url) { _setResult('server-modal-result', false, t('settings_srv_url')); return; }
    _setResult('server-modal-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/config/servers/test`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    if (r.connected) {
        _setResult('server-modal-result', true, `${t('test_ok')} (${esc(r.version || '')})`);
        const box = document.getElementById('server-modal-result');
        if (box && r.heap) box.insertAdjacentHTML('beforeend', _heapAdviceHtml(r.heap));
    } else _setResult('server-modal-result', false, `${t('test_failed')}: ${esc(r.error || '')}`);
}

function deleteServer(name) {
    showConfirm(t('settings_edit_server'), t('settings_confirm_delete').replace('{name}', name), async () => {
        const r = await fetchJSON(`${API}/config/servers/${encodeURIComponent(name)}`, { method: 'DELETE' });
        if (r.error) { showAlert(r.error); return; }
        loadSettingsPage();
    });
}

async function testGraylogServer(name, i) {
    // Inline result shown in a sub-row directly under this server (like the
    // OpenSearch panel shows its result inside its own box).
    const row = (i !== undefined) ? document.getElementById('srv-result-row-' + i) : null;
    const el = (i !== undefined) ? document.getElementById('srv-result-' + i)
        : (document.getElementById('servers-result') || document.getElementById('config-servers-result'));
    if (row) row.classList.remove('hidden');
    if (el) el.innerHTML = `<span class="u022">${esc(name)} — ${t('btn_test_connection')}…</span>`;
    const r = await fetchJSON(`${API}/config/servers/${encodeURIComponent(name)}/test`, { method: 'POST' });
    const html = (r && r.connected)
        ? `<span class="status-completed">${t('test_connected')}</span> ${esc(name)} — Graylog ${esc(r.version || '')}` + (r.heap ? _heapAdviceHtml(r.heap) : '')
        : `<span class="status-failed">${t('test_failed')}</span> ${esc(name)} — ${esc((r && r.error) || t('unknown_error'))}`;
    if (el) el.innerHTML = html;
    else showAlert(html.replace(/<[^>]+>/g, ''));
}

async function setDefaultServer(name) {
    const r = await fetchJSON(`${API}/config/general`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ default_server: name }),
    });
    if (r.error) { showAlert(r.error); return; }
    loadSettingsPage();
}

// --- Non-destructive "relieve / flush" a wedged target Graylog --------------
// Renders the before/after backpressure snapshot + per-action outcome. NEVER
// deletes data — the backend only cycles the write index and rebuilds ranges.
function _flushResultHtml(r) {
    if (!r || r.error) {
        return `<span class="status-failed">${t('flush_failed')}</span> ${esc((r && r.error) || t('unknown_error'))}`;
    }
    const actName = n => n === 'cycle_deflector' ? t('flush_action_cycle')
        : (n === 'rebuild_index_ranges' ? t('flush_action_rebuild') : n);
    const acts = (r.actions || []).map(a => {
        const cls = a.status === 'ok' ? 'status-completed' : 'status-failed';
        const detail = a.status === 'ok' ? '' : ` — ${esc(a.detail || '')}`;
        return `<div><span class="${cls}">${esc(actName(a.name))}</span>${detail}</div>`;
    }).join('');
    const b = r.before || {}, af = r.after || {};
    const delta = (before, after) => {
        if (before == null || after == null) return '';
        const d = after - before;
        return ` <span class="u030">(${before} → ${after}${d ? (d < 0 ? ' ▼' : ' ▲') : ''})</span>`;
    };
    const snap = (Object.keys(b).length || Object.keys(af).length)
        ? `<div class="u030 u112">
             ${t('flush_journal')}:${delta(b.journal_uncommitted, af.journal_uncommitted)}<br>
             ${t('flush_buffers')}:${delta(b.buffer_process, af.buffer_process)} /${delta(b.buffer_output, af.buffer_output)}
           </div>` : '';
    const head = r.ok ? `<span class="status-completed">${t('flush_done')}</span>`
        : `<span class="status-failed">${t('flush_failed')}</span>`;
    return `${head}${acts}${snap}`;
}

async function flushServer(name) {
    showConfirm(t('flush_confirm_title'), t('flush_confirm_msg'), async () => {
        const el = document.getElementById('servers-result') || document.getElementById('config-servers-result');
        if (el) el.innerHTML = `<span class="u022">${esc(name)} — ${t('flush_running')}</span>`;
        const r = await fetchJSON(`${API}/graylog/flush`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ server: name }),
        });
        const html = `${esc(name)} — ${_flushResultHtml(r)}`;
        if (el) el.innerHTML = html; else showAlert(html.replace(/<[^>]+>/g, ''));
    });
}

async function flushImportTarget() {
    showConfirm(t('flush_confirm_title'), t('flush_confirm_msg'), async () => {
        const el = document.getElementById('modal-import-result');
        if (el) el.innerHTML = `<span class="u022">${t('flush_running')}</span>`;
        // Empty body → backend uses the stored import-default target creds.
        const r = await fetchJSON(`${API}/graylog/flush`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
        });
        if (el) el.innerHTML = _flushResultHtml(r);
        else showAlert(_flushResultHtml(r).replace(/<[^>]+>/g, ''));
    });
}

// --- Clear target index set before an import (destructive) -----------------
// The dialog's own target fields win over the stored import defaults, so an
// operator importing to a one-off target clears THAT target, not the saved one.
function _clearIdxBody(extra) {
    const v = id => (document.getElementById(id)?.value || '').trim();
    return Object.assign({
        target_api_url: v('modal-target-api-url'),
        target_api_token: v('modal-target-api-token'),
        target_api_username: v('modal-target-api-user'),
        target_api_password: v('modal-target-api-pass'),
    }, extra || {});
}

let _clearIdxSets = [];

// Enough to even attempt a call: a URL plus some credential. Auto-load must not
// fire before these exist, or merely expanding the section greets the operator
// with a red "Provide a token or username + password" they have not earned yet.
function _clearIdxCredsReady() {
    const b = _clearIdxBody();
    return !!b.target_api_url && !!(b.target_api_token ||
        (b.target_api_username && b.target_api_password));
}

// Expanding the section should just work. The credential autofill is async, so
// an operator who expands immediately can arrive before it lands — retry a few
// times rather than parking on "fill in the credentials" forever.
function maybeLoadClearIdxSets(attempt = 0) {
    if (_clearIdxSets.length) return;
    const cz = document.getElementById('import-clear-target');
    if (!cz || !cz.open) return;
    if (_clearIdxCredsReady()) { loadClearIdxSets(); return; }
    if (attempt < 6) {
        setTimeout(() => maybeLoadClearIdxSets(attempt + 1), 500);
        return;
    }
    const info = document.getElementById('clear-idx-info');
    if (info) info.textContent = t('clear_idx_need_creds');
}

async function loadClearIdxSets() {
    const sel = document.getElementById('clear-idx-select');
    const info = document.getElementById('clear-idx-info');
    const btn = document.getElementById('clear-idx-btn');
    if (!sel) return;
    const res = document.getElementById('clear-idx-result');
    if (res) res.innerHTML = '';
    // Visible "loading" state: reading index sets off a busy Graylog can take a
    // few seconds, and a blank dropdown during that time reads as "there is
    // nothing here" rather than "not fetched yet".
    if (info) info.textContent = t('clear_idx_loading');
    sel.innerHTML = `<option>${esc(t('clear_idx_loading'))}</option>`;
    sel.disabled = true;
    btn?.setAttribute('disabled', '');
    if (typeof initCustomSelects === 'function') initCustomSelects();
    const r = await fetchJSON(`${API}/graylog/index-sets`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(_clearIdxBody()),
    });
    sel.innerHTML = '';
    sel.disabled = false;
    _clearIdxSets = r.error ? [] : (r.index_sets || []);
    if (r.error || !_clearIdxSets.length) {
        if (info) {
            info.innerHTML = r.error
                ? `<span class="status-failed">${esc(r.error)}</span>` : esc(t('clear_idx_none'));
        }
        btn?.setAttribute('disabled', '');
        if (typeof initCustomSelects === 'function') initCustomSelects();
        return;
    }
    // Preselect where THIS import will actually land — the two modes differ:
    // GELF goes through Graylog's pipeline into the DEFAULT index set (no
    // stream rules match), while Bulk writes straight into the index set of
    // its target pattern (default jt_restored). Preselecting the default set
    // for a bulk import would have the operator delete unrelated data while
    // the bad mappings in the real destination survive.
    const mode = document.querySelector('input[name="import-mode"]:checked')?.value || 'gelf';
    const bulkPattern = (document.getElementById('modal-bulk-index-pattern')?.value || '').trim() || 'jt_restored';
    // In bulk mode there is NO fallback to the default set: clearing the
    // default set is almost never right for a bulk import, so when the target
    // pattern does not exist yet nothing is preselected and Clear stays
    // disabled — the operator must choose a set deliberately.
    const pick = (mode === 'bulk')
        ? _clearIdxSets.find(x => x.index_prefix === bulkPattern)
        : _clearIdxSets.find(x => x.is_default);
    sel.innerHTML = (pick ? '' : '<option value="" selected>—</option>')
        + _clearIdxSets.map(s =>
        `<option value="${esc(s.id)}"${pick && s.id === pick.id ? ' selected' : ''}>`
        + `${esc(s.title)} (${esc(s.index_prefix)})${s.is_default ? ' ★' : ''}</option>`).join('');

    btn?.removeAttribute('disabled');
    // The custom dropdown skin (`select:not(.no-custom)`) is built once at page
    // load — at which point this select is still empty. Filling `innerHTML`
    // updates only the hidden native element, so the visible control stays
    // blank while `.value` is perfectly correct. Repaint it.
    if (typeof initCustomSelects === 'function') initCustomSelects();
    onClearIdxSelect();
    if (mode === 'bulk' && !_clearIdxSets.some(x => x.index_prefix === bulkPattern)) {
        // First bulk import to this pattern: the set does not exist yet, so
        // there is nothing of it to clear. Append AFTER onClearIdxSelect —
        // that call rewrites the info line with the fallback selection's
        // counts and used to swallow this hint entirely.
        const info = document.getElementById('clear-idx-info');
        if (info) info.innerHTML += `<br><span class="status-failed">${esc(t('clear_idx_bulk_new').replace('{p}', bulkPattern))}</span>`;
    }
}

function onClearIdxSelect() {
    const sel = document.getElementById('clear-idx-select');
    const info = document.getElementById('clear-idx-info');
    if (!sel || !info) return;
    const s = _clearIdxSets.find(x => x.id === sel.value);
    const btn = document.getElementById('clear-idx-btn');
    if (btn) btn.toggleAttribute('disabled', !s);
    if (!s) { info.textContent = ''; return; }
    info.innerHTML = `${esc(t('clear_idx_count'))}: <strong>${s.index_count}</strong>`
        + ` &nbsp; ${esc(t('clear_idx_size'))}: <strong>${esc(formatBytes(s.size_bytes))}</strong>`;
    const ph = document.getElementById('clear-idx-confirm');
    if (ph) ph.placeholder = s.index_prefix;
}

async function clearTargetIndexSet() {
    const sel = document.getElementById('clear-idx-select');
    const res = document.getElementById('clear-idx-result');
    const s = _clearIdxSets.find(x => x.id === sel?.value);
    if (!s) return;
    // Type-the-prefix: a mis-click must not be able to wipe an index set.
    const typed = (document.getElementById('clear-idx-confirm')?.value || '').trim();
    if (typed !== s.index_prefix) {
        if (res) res.innerHTML = `<span class="status-failed">${esc(t('clear_idx_mismatch').replace('{prefix}', s.index_prefix))}</span>`;
        return;
    }
    const msg = t('clear_idx_confirm_msg').replace('{prefix}', s.index_prefix)
        .replace('{count}', s.index_count).replace('{size}', formatBytes(s.size_bytes));
    showConfirm(t('clear_idx_confirm_title'), msg, async () => {
        if (res) res.innerHTML = `<span class="u022">${esc(t('clear_idx_running'))}</span>`;
        const r = await fetchJSON(`${API}/graylog/clear-index-set`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(_clearIdxBody({ index_set_id: s.id, confirm: typed })),
        });
        if (!res) return;
        if (r.error) { res.innerHTML = `<span class="status-failed">${esc(r.error)}</span>`; return; }
        const failed = (r.failed || []).length
            ? `<div class="status-failed">${esc(t('clear_idx_failed'))}: ${esc((r.failed || []).join(', '))}</div>` : '';
        res.innerHTML = `<span class="status-completed">${esc(t('clear_idx_done')
            .replace('{count}', r.deleted_count).replace('{size}', formatBytes(r.bytes_freed))
            .replace('{kept}', r.write_index_kept || ''))}</span>${failed}`;
        const ci = document.getElementById('clear-idx-confirm');
        if (ci) ci.value = '';
        await loadClearIdxSets();   // reflect the new state
    });
}

// Human-readable cron for the schedules table. Raw expression stays in the
// tooltip — the label is for scanning, the tooltip for precision.
// Day-of-week names use POSIX semantics (0/7=Sun .. 6=Sat): the backend runs
// every user cron through posix_cron_to_apscheduler() BEFORE from_crontab, so
// what the operator types (and what we label) is plain POSIX cron. Verified
// against real firings: '0 3 1-7 * 6' fires Saturdays. (v1.13.75 labelled it
// 週日 by reading the raw-from_crontab pitfall note and missing the wrapper.)
function cronHuman(expr) {
    const lang = getLang();
    const zh = lang === 'zh-TW', ja = lang === 'ja';
    const p = (expr || '').trim().split(/\s+/);
    if (p.length !== 5) return expr || '';
    const [min, hr, dom, mon, dow] = p;
    const DOW = zh ? ['日', '一', '二', '三', '四', '五', '六', '日']
              : ja ? ['日', '月', '火', '水', '木', '金', '土', '日']
                   : ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    const num = v => /^\d+$/.test(v);
    const pad = v => String(v).padStart(2, '0');
    const hhmm = (num(hr) && num(min)) ? `${pad(hr)}:${pad(min)}` : null;
    const dowName = v => {
        const one = x => num(x) && +x <= 7 ? (zh ? '週' + DOW[+x] : ja ? DOW[+x] + '曜' : DOW[+x]) : null;
        if (num(v)) return one(v);
        const r = v.match(/^(\d)-(\d)$/);
        if (r && one(r[1]) && one(r[2]))
            return zh ? one(r[1]) + '至' + DOW[+r[2]]
                 : ja ? one(r[1]) + '〜' + one(r[2])
                      : one(r[1]) + '–' + DOW[+r[2]];
        return null;
    };
    const domTxt = v => {
        if (num(v)) return zh ? `${+v} 日` : ja ? `${+v}日` : `day ${+v}`;
        const r = v.match(/^(\d+)-(\d+)$/);
        if (r) return zh ? `${+r[1]}–${+r[2]} 日` : ja ? `${+r[1]}〜${+r[2]}日` : `days ${+r[1]}–${+r[2]}`;
        return null;
    };
    let m;
    if ((m = min.match(/^\*\/(\d+)$/)) && hr === '*' && dom === '*' && mon === '*' && dow === '*')
        return zh ? `每 ${+m[1]} 分鐘` : ja ? `${+m[1]}分ごと` : `every ${+m[1]} min`;
    if (min === '0' && (m = hr.match(/^\*\/(\d+)$/)) && dom === '*' && mon === '*' && dow === '*')
        return zh ? `每 ${+m[1]} 小時` : ja ? `${+m[1]}時間ごと` : `every ${+m[1]} h`;
    if (!hhmm) return expr;
    if (dom === '*' && mon === '*' && dow === '*')
        return zh ? `每天 ${hhmm}` : ja ? `毎日 ${hhmm}` : `daily ${hhmm}`;
    if (dom === '*' && mon === '*' && dowName(dow))
        return (zh ? `每${dowName(dow)} ` : ja ? `毎週${dowName(dow)} ` : `${dowName(dow)} `) + hhmm;
    if (mon === '*' && dow === '*' && domTxt(dom))
        return (zh ? `每月 ${domTxt(dom)} ` : ja ? `毎月${domTxt(dom)} ` : `monthly ${domTxt(dom)} `) + hhmm;
    if (mon === '*' && domTxt(dom) && dowName(dow))
        return zh ? `每月 ${domTxt(dom)} 且${dowName(dow)} ${hhmm}`
             : ja ? `毎月${domTxt(dom)}かつ${dowName(dow)} ${hhmm}`
                  : `${domTxt(dom)} & ${dowName(dow)} ${hhmm}`;
    return expr;
}

async function saveExportMode(mode) {
    toggleMaxResultHint(mode);
    const r = await fetchJSON(`${API}/config/general`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ export_mode: mode }),
    });
    _setResult('settings-export-mode-result', !r.error, r.error || t('settings_saved'));
}

// The max_result_window caveat only applies to Graylog API mode (offset
// pagination bounded by index.max_result_window). Show it only for API mode.
function toggleMaxResultHint(mode) {
    const hint = document.getElementById('settings-max-result-hint');
    if (!hint) return;
    hint.classList.toggle('hidden', mode !== 'api');
}

// ---- jt-ipam connection (1.39) ----
async function loadMispSettings() {
    const el = document.getElementById('settings-misp-form');
    if (!el) return;
    const d = await fetchJSON(`${API}/misp`);
    if (!d || d.error) { el.innerHTML = `<div class="pk-err">${esc((d && d.error) || '')}</div>`; return; }
    const c = d.config || {};
    const chk = (id, on, key, hint) => `<div class="form-group"><label class="u065"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}> ${esc(t(key))}</label>`
        + (hint ? `<div class="text-muted fs-08 ipam-hint">${esc(t(hint))}</div>` : '') + '</div>';
    const num = (id, val, min, max, key, hint) => `<div class="form-group"><label>${esc(t(key))}</label><input type="number" id="${id}" min="${min}" max="${max}" value="${esc(String(val))}">`
        + (hint ? `<div class="text-muted fs-08">${esc(t(hint))}</div>` : '') + '</div>';
    el.innerHTML = `
      ${chk('misp-enabled', c.enabled, 'misp_enabled', 'misp_enabled_hint')}
      <div class="form-group"><label>${esc(t('misp_url'))}</label>
        <input type="text" id="misp-url" value="${esc(c.url || '')}" placeholder="https://misp.example.com" autocomplete="off"></div>
      <div class="form-group"><label>${esc(t('ipam_key'))}</label>${_secretField('misp-key', c.api_key)}
        <div class="text-muted fs-08">${esc(t('ipam_key_hint'))}</div></div>
      ${chk('misp-verify', c.verify_ssl !== false, 'settings_verify_ssl')}
      <div class="form-group"><label>${esc(t('misp_cert'))}</label>
        <input type="text" id="misp-cert" value="${esc(c.cert_sha256 || '')}" maxlength="200" autocomplete="off" spellcheck="false">
        <div class="text-muted fs-08">${esc(t('misp_cert_hint'))}</div></div>
      <div class="ipam-uses"><div class="ipam-uses-title">${esc(t('misp_what'))}</div>
        ${chk('misp-ids', c.to_ids_only !== false, 'misp_to_ids', 'misp_to_ids_hint')}
        ${chk('misp-pub', c.published_only !== false, 'misp_published')}
      </div>
      <div class="form-group"><label>${esc(t('misp_skip'))}</label>
        <input type="text" id="misp-skip" maxlength="1000" value="${esc((c.skip_events || []).join(', '))}">
        <div class="text-muted fs-08">${esc(t('misp_skip_hint'))}</div></div>
      <div class="ipam-grid">
        ${num('misp-days', c.days ?? 90, 0, 3650, 'misp_days', 'misp_days_hint')}
        ${num('misp-hours', c.refresh_hours ?? 24, 1, 168, 'misp_hours')}
        ${num('misp-timeout', c.timeout_seconds ?? 120, 10, 600, 'ipam_timeout')}
      </div>
      <div class="text-muted fs-085" id="misp-status"></div>`;
    // Sync reads the SAVED settings
    const sync = document.querySelector('[data-act="refreshMisp"]');
    if (sync) {
        sync.disabled = !(c.enabled && c.url);
        sync.title = sync.disabled ? t('srv_misp_turn_on') : t('misp_sync_tip');
    }
    _mispShow(d.status || {});
}

let _mispPoll = null;
function _mispShow(st) {
    const el = document.getElementById('misp-status');
    if (!el) return;
    const lines = [];
    if (st.running) lines.push(t('misp_running').replace('{n}', formatNumber((st.progress || {}).rows || 0)));
    if (st.refreshed_at) {
        let s = t('misp_status').replace('{n}', formatNumber(st.count || 0)).replace('{e}', formatNumber(st.events || 0)).replace('{t}', formatDT(st.refreshed_at));
        if (st.truncated) s += ' · ' + t('misp_truncated');
        lines.push(s);
    }
    if (st.error) lines.push(t('ipam_status_error').replace('{e}', jobNote(st.error)));
    el.innerHTML = lines.length ? lines.map(esc).join('<br>') : esc(t('misp_status_never'));
    clearTimeout(_mispPoll);
    if (st.running) _mispPoll = setTimeout(async () => {
        if (!document.getElementById('misp-status')?.offsetParent) return;      // the page was left
        const s = await fetchJSON(`${API}/misp/status`);
        if (s && s.running !== undefined) _mispShow(s);
    }, 2000);
}

function _gatherMispBody() {
    const v = id => (document.getElementById(id)?.value || '').trim();
    const c = id => !!document.getElementById(id)?.checked;
    const n = (id, dflt) => v(id) === '' ? dflt : Number(v(id));
    return {
        enabled: c('misp-enabled'), url: v('misp-url'), api_key: v('misp-key'), verify_ssl: c('misp-verify'), cert_sha256: v('misp-cert'),
        to_ids_only: c('misp-ids'), published_only: c('misp-pub'), days: n('misp-days', 90), refresh_hours: n('misp-hours', 24),
        timeout_seconds: n('misp-timeout', 120), skip_events: v('misp-skip').split(',').map(x => x.trim()).filter(Boolean),
    };
}

function _mispPost(path) {
    _setResult('settings-misp-result', true, t('loading') + '...');
    return fetchJSON(`${API}/misp/${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: path === 'refresh' ? '{}' : JSON.stringify(_gatherMispBody())});
}

async function saveMispConfig() {
    if (!formWasRead('misp-enabled', 'settings-misp-result')) return;
    const r = await _mispPost('config');
    _setResult('settings-misp-result', !r.error, r.error || t('settings_saved'));
    if (r.error) return;
    await loadMispSettings();
    if (r.reading) _mispShow({...r.status, running: true});         // it starts in a moment: follow it
}

async function testMispConfig() {
    const r = await _mispPost('test');
    const ok = !!(r && r.ok);
    _setResult('settings-misp-result', ok, ok ? t('misp_test_ok').replace('{v}', r.version) : `${t('test_failed')}: ${(r && r.error) || ''}`);
}

async function refreshMisp() {
    const r = await _mispPost('refresh');
    _setResult('settings-misp-result', !r.error, r.error || t(r.started ? 'misp_started' : 'misp_busy'));
    if (!r.error) _mispShow({...await fetchJSON(`${API}/misp/status`)});
}

async function loadIpamSettings() {
    const el = document.getElementById('settings-ipam-form');
    if (!el) return;
    const d = await fetchJSON(`${API}/ipam`);
    if (!d || d.error) { el.innerHTML = `<div class="pk-err">${esc((d && d.error) || '')}</div>`; return; }
    const c = d.config || {};
    const chk = (id, on, key, hint) => `<div class="form-group"><label class="u065"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}> ${esc(t(key))}</label>`
        + (hint ? `<div class="text-muted fs-08 ipam-hint">${esc(t(hint))}</div>` : '') + '</div>';
    el.innerHTML = `
      ${chk('ipam-enabled', c.enabled, 'ipam_enabled', 'ipam_enabled_hint')}
      <div class="form-group"><label>${esc(t('ipam_url'))}</label>
        <input type="text" id="ipam-url" value="${esc(c.url || '')}" placeholder="https://ipam.example.com/api/mcp" autocomplete="off"></div>
      <div class="form-group"><label>${esc(t('ipam_key'))}</label>${_secretField('ipam-key', c.api_key)}
        <div class="text-muted fs-08">${esc(t('ipam_key_hint'))}</div></div>
      <div class="ipam-grid">
        <div class="form-group"><label>${esc(t('ipam_timeout'))}</label><input type="number" id="ipam-timeout" min="3" max="120" value="${esc(String(c.timeout_seconds ?? 15))}"></div>
        <div class="form-group"><label>${esc(t('ipam_enrich_max'))}</label><input type="number" id="ipam-enrich-max" min="0" max="200" value="${esc(String(c.enrich_max_per_run ?? 20))}"></div>
      </div>
      ${chk('ipam-verify', c.verify_ssl !== false, 'settings_verify_ssl')}
      <div class="ipam-uses"><div class="ipam-uses-title">${esc(t('ipam_uses'))}</div>
        ${chk('ipam-internal', c.use_internal !== false, 'ipam_use_internal', 'ipam_use_internal_hint')}
        ${chk('ipam-enrich', c.use_enrich !== false, 'ipam_use_enrich', 'ipam_use_enrich_hint')}
        ${chk('ipam-assets', c.use_assets, 'ipam_use_assets', 'ipam_use_assets_hint')}
        ${chk('ipam-chat', c.use_chat !== false, 'ipam_use_chat', 'ipam_use_chat_hint')}
        ${chk('ipam-extllm', c.allow_external_llm, 'ipam_external_llm', 'ipam_external_llm_hint')}
      </div>
      <div class="ipam-grid">
        <div class="form-group"><label>${esc(t('ipam_customers'))}</label><input type="text" id="ipam-customers" maxlength="1000" value="${esc((c.internal_customers || []).join(', '))}">
          <div class="text-muted fs-08">${esc(t('ipam_customers_hint'))}</div></div>
        <div class="form-group"><label>${esc(t('ipam_sections'))}</label><input type="text" id="ipam-sections" maxlength="1000" value="${esc((c.internal_sections || []).join(', '))}">
          <div class="text-muted fs-08">${esc(t('ipam_sections_hint'))}</div></div>
      </div>
      <div class="text-muted fs-085" id="ipam-status">${_ipamStatusText(d.status || {})}</div>`;
    // Sync reads the SAVED settings: locked until jt-ipam and one of the lists are saved on
    const sync = document.querySelector('[data-act="refreshIpamSubnets"]');
    if (sync) {
        const can = !!(c.enabled && (c.use_internal !== false || c.use_assets) && c.url);
        sync.disabled = !can;
        sync.title = can ? t('ipam_sync_tip') : t('ipam_sync_locked');
    }
}

function _ipamStatusText(st) {
    const lines = [];
    if (st.tried_at || st.refreshed_at) {
        let s = t('ipam_status').replace('{n}', formatNumber(st.subnets || 0))
            .replace('{t}', st.refreshed_at ? formatDT(st.refreshed_at) : '—');
        if (st.truncated) s += ' · ' + t('ipam_status_truncated');
        if (st.error) s += ' · ' + t('ipam_status_error').replace('{e}', jobNote(st.error));
        lines.push(s);
    }
    const a = st.assets || {};
    for (const k of ['devices', 'agents']) {
        const x = a[k];
        if (!x) continue;
        const p = [];
        if (x.refreshed_at) p.push(t('ipam_status_' + k).replace('{n}', formatNumber(x.count || 0)) + ' · ' + formatDT(x.refreshed_at));
        if (x.truncated) p.push(t('ipam_status_cut').replace('{a}', formatNumber(x.count || 0)).replace('{b}', formatNumber(x.total || 0)));
        if (x.error) p.push(t('ipam_status_error').replace('{e}', jobNote(x.error)));
        if (p.length) lines.push(p.join(' · '));
    }
    return lines.length ? lines.map(esc).join('<br>') : esc(t('ipam_status_never'));
}

function _gatherIpamBody() {
    const v = id => (document.getElementById(id)?.value || '').trim();
    const c = id => !!document.getElementById(id)?.checked;
    return {
        enabled: c('ipam-enabled'), url: v('ipam-url'), api_key: v('ipam-key'), verify_ssl: c('ipam-verify'),
        timeout_seconds: Number(v('ipam-timeout') || 15), enrich_max_per_run: Number(v('ipam-enrich-max') || 0),
        use_internal: c('ipam-internal'), use_enrich: c('ipam-enrich'), use_assets: c('ipam-assets'), use_chat: c('ipam-chat'),
        allow_external_llm: c('ipam-extllm'),
        internal_customers: v('ipam-customers').split(',').map(x => x.trim()).filter(Boolean),
        internal_sections: v('ipam-sections').split(',').map(x => x.trim()).filter(Boolean),
    };
}

async function saveIpamConfig() {
    if (!formWasRead('ipam-enabled', 'settings-ipam-result')) return;
    _setResult('settings-ipam-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/ipam/config`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(_gatherIpamBody())});
    _setResult('settings-ipam-result', !r.error, r.error || t('settings_saved'));
    if (!r.error) loadIpamSettings();
}

async function testIpamConfig() {
    _setResult('settings-ipam-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/ipam/test`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(_gatherIpamBody())});
    if (r && r.server) {
        const msg = t('ipam_test_ok').replace('{v}', `${r.server} ${r.version}`).replace('{n}', formatNumber(r.tools))
            .replace('{a}', formatNumber((r.allowed || []).length));
        _setResult('settings-ipam-result', !!r.ok, r.ok ? msg : `${msg} · ${r.error || ''}`);
    } else {
        _setResult('settings-ipam-result', false, `${t('test_failed')}: ${(r && r.error) || ''}`);
    }
}

// ---- web search through mcp_searxng (1.40) ----
async function loadWebSearchSettings() {
    const el = document.getElementById('settings-ws-form');
    if (!el) return;
    const d = await fetchJSON(`${API}/web-search`);
    if (!d || d.error) { el.innerHTML = `<div class="pk-err">${esc((d && d.error) || '')}</div>`; return; }
    const c = d.config || {};
    const chk = (id, on, key, hint) => `<div class="form-group"><label class="u065"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}> ${esc(t(key))}</label>`
        + (hint ? `<div class="text-muted fs-08 ipam-hint">${esc(t(hint))}</div>` : '') + '</div>';
    const langs = (d.languages || ['en-US']).map(l => `<option value="${esc(l)}" ${l === c.language ? 'selected' : ''}>${esc(l)}</option>`).join('');
    el.innerHTML = `
      ${chk('ws-enabled', c.enabled, 'ws_enabled', 'ws_enabled_hint')}
      <div class="form-group"><label>${esc(t('ws_url'))}</label>
        <input type="text" id="ws-url" value="${esc(c.url || '')}" placeholder="http://searxng-mcp.example:8021/mcp" autocomplete="off">
        <div class="text-muted fs-08">${esc(t('ws_url_hint'))}</div></div>
      <div class="ipam-grid">
        <div class="form-group"><label>${esc(t('ws_timeout'))}</label><input type="number" id="ws-timeout" min="5" max="120" value="${esc(String(c.timeout_seconds ?? 45))}"></div>
        <div class="form-group"><label>${esc(t('ws_max_results'))}</label><input type="number" id="ws-max-results" min="1" max="10" value="${esc(String(c.max_results ?? 8))}"></div>
        <div class="form-group"><label>${esc(t('ws_per_question'))}</label><input type="number" id="ws-per-question" min="1" max="10" value="${esc(String(c.max_per_question ?? 4))}">
          <div class="text-muted fs-08">${esc(t('ws_per_question_hint'))}</div></div>
        <div class="form-group"><label>${esc(t('ws_language'))}</label><select id="ws-language">${langs}</select></div>
      </div>
      ${chk('ws-verify', c.verify_ssl !== false, 'settings_verify_ssl')}
      <div class="ipam-uses"><div class="ipam-uses-title">${esc(t('ws_guard'))}</div>
        <div class="text-muted fs-08 mb8">${esc(t('ws_guard_hint'))}</div>
        <div class="form-group"><label>${esc(t('ws_blocked'))}</label><input type="text" id="ws-blocked" maxlength="4000" value="${esc((c.blocked_words || []).join(', '))}">
          <div class="text-muted fs-08">${esc(t('ws_blocked_hint'))}</div></div>
        ${chk('ws-ai-only', c.ai_only_accounts, 'ws_ai_only', 'ws_ai_only_hint')}
      </div>`;
}

function _gatherWebSearchBody() {
    const v = id => (document.getElementById(id)?.value || '').trim();
    const c = id => !!document.getElementById(id)?.checked;
    return {
        enabled: c('ws-enabled'), url: v('ws-url'), verify_ssl: c('ws-verify'),
        timeout_seconds: Number(v('ws-timeout') || 45), max_results: Number(v('ws-max-results') || 8),
        max_per_question: Number(v('ws-per-question') || 4), language: v('ws-language') || 'en-US',
        ai_only_accounts: c('ws-ai-only'),
        blocked_words: v('ws-blocked').split(',').map(x => x.trim()).filter(Boolean),
    };
}

async function saveWebSearchConfig() {
    if (!formWasRead('ws-enabled', 'settings-ws-result')) return;
    _setResult('settings-ws-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/web-search/config`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(_gatherWebSearchBody())});
    _setResult('settings-ws-result', !r.error, r.error || t('settings_saved'));
    if (!r.error) loadWebSearchSettings();
}

async function testWebSearchConfig() {
    _setResult('settings-ws-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/web-search/test`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(_gatherWebSearchBody())});
    if (r && r.ok) {
        _setResult('settings-ws-result', true, t('ws_test_ok').replace('{v}', `${r.server || 'mcp'} ${r.version || ''}`.trim()));
    } else {
        _setResult('settings-ws-result', false, `${t('test_failed')}: ${(r && r.error) || ''}`);
    }
}

// ---- vulnerability lookup: NVD / CISA KEV / MSRC ----
async function loadCveLookupSettings() {
    const el = document.getElementById('settings-cve-form');
    if (!el) return;
    const d = await fetchJSON(`${API}/cve-lookup`);
    if (!d || d.error) { el.innerHTML = `<div class="pk-err">${esc((d && d.error) || '')}</div>`; return; }
    const c = d.config || {};
    const chk = (id, on, key, hint) => `<div class="form-group"><label class="u065"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}> ${esc(t(key))}</label>`
        + (hint ? `<div class="text-muted fs-08 ipam-hint">${esc(t(hint))}</div>` : '') + '</div>';
    el.innerHTML = `
      ${chk('cve-enabled', c.enabled, 'cve_enabled', 'cve_enabled_hint')}
      <div class="ipam-uses"><div class="ipam-uses-title">${esc(t('cve_sources'))}</div>
        ${chk('cve-nvd', c.nvd !== false, 'cve_src_nvd', 'cve_src_nvd_hint')}
        ${chk('cve-kev', c.kev !== false, 'cve_src_kev', 'cve_src_kev_hint')}
        ${chk('cve-msrc', c.msrc !== false, 'cve_src_msrc', 'cve_src_msrc_hint')}
      </div>
      <div class="ipam-grid">
        <div class="form-group"><label>${esc(t('cve_nvd_key'))}</label>${_secretField('cve-nvd-key', c.nvd_api_key || '')}
          <div class="text-muted fs-08">${esc(t('cve_nvd_key_hint'))}</div>
          ${c.nvd_api_key ? `<label class="u065 fs-08"><input type="checkbox" id="cve-nvd-key-clear"> ${esc(t('cve_nvd_key_clear'))}</label>` : ''}</div>
        <div class="form-group"><label>${esc(t('ws_timeout'))}</label><input type="number" id="cve-timeout" min="5" max="120" value="${esc(String(c.timeout_seconds ?? 20))}"></div>
        <div class="form-group"><label>${esc(t('cve_per_question'))}</label><input type="number" id="cve-per-question" min="1" max="20" value="${esc(String(c.max_per_question ?? 6))}"></div>
      </div>
      ${chk('cve-verify', c.verify_ssl !== false, 'settings_verify_ssl')}
      ${chk('cve-ai-only', c.ai_only_accounts, 'cve_ai_only', 'cve_ai_only_hint')}`;
}

function _gatherCveLookupBody() {
    const v = id => (document.getElementById(id)?.value || '').trim();
    const c = id => !!document.getElementById(id)?.checked;
    return {
        enabled: c('cve-enabled'), nvd: c('cve-nvd'), kev: c('cve-kev'), msrc: c('cve-msrc'),
        nvd_api_key: v('cve-nvd-key'), nvd_api_key_clear: c('cve-nvd-key-clear'), verify_ssl: c('cve-verify'),
        timeout_seconds: Number(v('cve-timeout') || 20), max_per_question: Number(v('cve-per-question') || 6),
        ai_only_accounts: c('cve-ai-only'),
    };
}

async function saveCveLookupConfig() {
    if (!formWasRead('cve-enabled', 'settings-cve-result')) return;
    _setResult('settings-cve-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/cve-lookup/config`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(_gatherCveLookupBody())});
    _setResult('settings-cve-result', !r.error, r.error || t('settings_saved'));
    if (!r.error) loadCveLookupSettings();
}

async function testCveLookupConfig() {
    _setResult('settings-cve-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/cve-lookup/test`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(_gatherCveLookupBody())});
    if (!r || r.error) { _setResult('settings-cve-result', false, `${t('test_failed')}: ${(r && r.error) || ''}`); return; }
    const parts = Object.entries(r.sources || {}).map(([k, x]) => `${k.toUpperCase()} ${x.ok ? '✓ ' + x.ms + ' ms' : '✗ ' + trSrv(x.error || '')}`);
    _setResult('settings-cve-result', !!r.ok, parts.length ? parts.join(' · ') : t('cve_no_source'));
}

// ---- personal data masking: national ID numbers in notifications and in what a model is given ----
async function loadPrivacySettings() {
    const el = document.getElementById('settings-priv-form');
    if (!el) return;
    const d = await fetchJSON(`${API}/privacy`);
    if (!d || d.error) { el.innerHTML = `<div class="pk-err">${esc((d && d.error) || '')}</div>`; return; }
    const c = d.config || {};
    const chk = (id, on, key) => `<div class="form-group"><label class="u065"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}> ${esc(t(key))}</label>`
        + `<div class="text-muted fs-08 ipam-hint">${esc(t(key + '_hint'))}</div></div>`;
    el.innerHTML = chk('priv-id-notify', c.mask_tw_id_notify, 'priv_id_notify') + chk('priv-id-ai', c.mask_tw_id_ai, 'priv_id_ai');
}

async function savePrivacyConfig() {
    if (!formWasRead('priv-id-notify', 'settings-priv-result')) return;
    _setResult('settings-priv-result', true, t('loading') + '...');
    const on = id => !!document.getElementById(id)?.checked;
    const r = await fetchJSON(`${API}/privacy/config`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({mask_tw_id_notify: on('priv-id-notify'), mask_tw_id_ai: on('priv-id-ai')})});
    _setResult('settings-priv-result', !r.error, r.error || t('settings_saved'));
    if (!r.error) loadPrivacySettings();
}

async function refreshIpamSubnets() {
    _setResult('settings-ipam-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/ipam/refresh`, {method: 'POST'});
    const st0 = (r && r.status) || {}, as = st0.assets || {};
    const errs = [r && r.error, st0.error, (as.devices || {}).error, (as.agents || {}).error].filter(Boolean);
    _setResult('settings-ipam-result', !!(r && r.ok) && !errs.length, errs.length ? errs.map(jobNote).join(' · ') : t('ipam_refreshed'));
    const st = document.getElementById('ipam-status');
    if (st && r && r.status) st.innerHTML = _ipamStatusText(r.status);
}

function renderOpenSearchForm(os) {
    const el = document.getElementById('settings-os-form');
    if (!el) return;
    if (!os || os.error) { el.innerHTML = `<div class="pk-err">${unreadText(os)}</div>`; return; }
    el.innerHTML = `
      <div class="form-group"><label>${t('settings_os_hosts')}</label>
        <textarea class="u150" id="settings-os-hosts" rows="2">${esc((os.hosts || []).join('\n'))}</textarea></div>
      <div class="form-group"><label>${t('settings_os_user')}</label>
        <input type="text" id="settings-os-user" value="${esc(os.username || '')}" autocomplete="off"></div>
      <div class="form-group"><label>${t('settings_os_pass')}</label>${_secretField('settings-os-pass', os.password)}</div>
      <div class="form-group"><label class="u065">
        <input type="checkbox" id="settings-os-verify" ${os.verify_ssl ? 'checked' : ''}> ${t('settings_verify_ssl')}</label></div>`;
}

function _gatherOsBody() {
    const v = id => (document.getElementById(id)?.value || '').trim();
    const hosts = v('settings-os-hosts').split('\n').map(h => h.trim()).filter(Boolean);
    return {
        hosts,
        username: v('settings-os-user'),
        password: v('settings-os-pass'),
        verify_ssl: !!document.getElementById('settings-os-verify')?.checked,
    };
}

async function saveOpenSearchConfig() {
    if (!formWasRead('settings-os-hosts', 'settings-os-result')) return;
    const body = _gatherOsBody();
    const r = await fetchJSON(`${API}/config/opensearch`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    _setResult('settings-os-result', !r.error, r.error || t('settings_saved'));
    if (!r.error) loadSettingsPage();
}

async function testOpenSearchConfig() {
    const body = _gatherOsBody();
    if (body.password && body.password.includes('***')) delete body.password;
    _setResult('settings-os-result', true, t('loading') + '...');
    const r = await fetchJSON(`${API}/opensearch/test`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    if (r.connected) _setResult('settings-os-result', true, `${t('test_ok')} (${esc(r.version || r.cluster_name || '')})`);
    else _setResult('settings-os-result', false, `${t('test_failed')}: ${esc(r.error || '')}`);
}

function renderAdminForm() {
    const el = document.getElementById('settings-admin-form');
    if (!el) return;
    el.innerHTML = `<div class="form-group u121"><label>${t('settings_admin_pass')}</label>${_secretField('settings-admin-pass', '')}</div>`;
}

async function saveAdminPassword() {
    const pw = (document.getElementById('settings-admin-pass')?.value || '');
    const r = await fetchJSON(`${API}/config/admin-password`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: pw }),
    });
    _setResult('settings-admin-result', !r.error, r.error || t('settings_admin_saved'));
    if (!r.error) { const f = document.getElementById('settings-admin-pass'); if (f) f.value = ''; }
}

// ============================================================
// CSP-safe event delegation. Replaces inline on* handlers (which require
// script-src 'unsafe-inline'). Markup uses:
//   data-act="fnName"                      -> fnName()
//   data-act="fnName" data-arg="x"         -> fnName("x")
//   data-act="fnName" data-args='["a","b"]'-> fnName("a","b")
//   data-act="fnName" data-act-self        -> fnName(clickedEl)
//   data-act="fnName" data-act-event       -> fnName(event)
//   data-act-change="fnName"               -> fnName(el.value)   (on change)
// The named functions remain global (declared with `function` in this file).
// ============================================================
(function () {
    function argsFor(el, e) {
        if (el.hasAttribute('data-act-self')) return [el];
        if (el.hasAttribute('data-act-event')) return [e];
        if (el.dataset.args !== undefined) { try { return JSON.parse(el.dataset.args); } catch (_) { return []; } }
        if (el.dataset.arg !== undefined) return [el.dataset.arg];
        return [];
    }
    // A Save button answers at once: greyed out, not clickable, a spinner and "Saving…" until the
    // save has finished (at least SAVE_BUSY_MIN_MS, so a fast save is still seen). Handlers that
    // already disable their own button, or carry data-no-busy, are left to themselves.
    const SAVE_BUSY_MIN_MS = 400;
    function saveBusy(btn, pending) {
        const html = btn.innerHTML, started = Date.now();
        btn.disabled = true;
        btn.classList.add('btn-busy');
        btn.setAttribute('aria-busy', 'true');
        btn.innerHTML = `<span class="spinner-text">${esc(t('btn_saving'))}</span>`;
        const done = () => setTimeout(() => {
            if (!btn.isConnected) return;          // the handler re-rendered: the new button is idle
            btn.innerHTML = html;
            btn.disabled = false;
            btn.classList.remove('btn-busy');
            btn.removeAttribute('aria-busy');
        }, Math.max(0, SAVE_BUSY_MIN_MS - (Date.now() - started)));
        pending.then(done, done);
    }
    document.addEventListener('click', e => {
        const el = e.target.closest('[data-act]');
        if (!el) return;
        const fn = window[el.dataset.act];
        if (typeof fn !== 'function') return;
        if (el.tagName === 'BUTTON' && el.disabled) return;
        const res = fn.apply(null, argsFor(el, e));
        if (res && typeof res.then === 'function' && el.tagName === 'BUTTON' && /save/i.test(el.dataset.act)
            && !el.disabled && !el.hasAttribute('data-no-busy')) saveBusy(el, res);
    });
    document.addEventListener('change', e => {
        const el = e.target.closest('[data-act-change]');
        if (!el) return;
        const fn = window[el.dataset.actChange];
        if (typeof fn !== 'function') return;
        let arg;
        if (el.hasAttribute('data-act-self')) arg = el;
        else if (el.dataset.pass === 'checked') arg = el.checked;
        else if (el.dataset.arg !== undefined) arg = el.dataset.arg;
        else arg = el.value;
        fn(arg);
    });
    document.addEventListener('input', e => {
        const el = e.target;
        if (el.matches && el.matches('[data-mark-edited]')) el.dataset.userEdited = 'true';
        if (el.id === 'settings-imp-api-url') el.dataset.suggested = '';
        const host = el.closest && el.closest('[data-act-input]');
        if (host) { const fn = window[host.dataset.actInput]; if (typeof fn === 'function') fn(host.value); }
    });
    // Fixed chrome present on every SPA page (was inline onclick/onchange).
    document.addEventListener('DOMContentLoaded', () => {
        const st = document.getElementById('sidebar-toggle');
        if (st) st.addEventListener('click', () => toggleSidebar());
        const tt = document.getElementById('theme-toggle');
        if (tt) tt.addEventListener('click', () => toggleTheme());
        const ls = document.getElementById('lang-select');
        if (ls) ls.addEventListener('change', e => setLang(e.target.value));
        // Expanding the "clear target indices" section loads the target's index
        // sets straight away. Requiring a separate "Load" click left the dropdown
        // empty on open, which reads as "there are no index sets" rather than
        // "nothing has been fetched yet". The button stays as a manual refresh.
        const cz = document.getElementById('import-clear-target');
        if (cz) cz.addEventListener('toggle', () => {
            if (cz.open) maybeLoadClearIdxSets();
        });
    });
})();

// --- Small named helpers replacing former inline DOM-manipulation handlers ---
function closeModalById(id) { const e = document.getElementById(id); if (e) e.style.display = 'none'; }
function clearLogOutput() { const e = document.getElementById('log-output'); if (e) e.textContent = ''; }
function showRateMs(v) { const e = document.getElementById('rate-display'); if (e) e.value = v; }
// Keyboard/numeric entry for the batch delay (dialog) — clamp + sync the slider.
function setRateMsNum(v) {
    let n = parseInt(v, 10); if (isNaN(n)) n = 100;
    n = Math.max(1, Math.min(2000, n));
    const s = document.getElementById('modal-rate-ms'); if (s) s.value = n;
    const e = document.getElementById('rate-display'); if (e) e.value = n;
}
function copyAuditBody(btn) {
    const src = document.getElementById('audit-body-raw');
    if (!src) return;
    navigator.clipboard.writeText(src.textContent).then(() => {
        btn.innerHTML = icon('check');
        setTimeout(() => { btn.innerHTML = t('btn_copy'); }, 1500);
    });
}

// --- Hydrate dynamic styles under a strict CSP -------------------------------
// Inline style="" attributes are forbidden by our CSP, so genuinely dynamic
// values (widths, colours) are emitted as data-style="..." and applied here via
// CSSOM (element.style.cssText), which CSP does NOT govern. A MutationObserver
// hydrates any inserted node so every render path is covered automatically.
(function () {
    function hydrate(root) {
        if (root.nodeType !== 1) return;
        if (root.hasAttribute && root.hasAttribute('data-style')) {
            root.style.cssText = root.getAttribute('data-style');
            root.removeAttribute('data-style');
        }
        if (root.querySelectorAll) root.querySelectorAll('[data-style]').forEach(el => {
            el.style.cssText = el.getAttribute('data-style');
            el.removeAttribute('data-style');
        });
    }
    const obs = new MutationObserver(muts => {
        for (const m of muts) for (const n of m.addedNodes) hydrate(n);
    });
    document.addEventListener('DOMContentLoaded', () => {
        hydrate(document.body);
        obs.observe(document.body, { childList: true, subtree: true });
    });
})();

// ============================================================
// Reports (beta)
// ============================================================
let _reportServers = [];
let _reportDashboards = [];
let _reportDashTabs = {};   // {dashboardId: chosen tab state_id}

async function loadReportsPage() {
    const [defs, hist, status, servers] = await Promise.all([
        fetchJSON(`${API}/reports`), fetchJSON(`${API}/reports/history?limit=30`),
        fetchJSON(`${API}/reports/status`), fetchJSON(`${API}/config/servers`),
    ]);
    _reportServers = servers.items || [];
    const warn = document.getElementById('reports-engine-warn');
    if (warn) {
        if (status && status.render_engine === false) {
            warn.className = 'report-warn mb15';
            warn.innerHTML = `${t('reports_engine_missing')} <button type="button" class="btn-sm btn-secondary" data-act="showReportEngineHelp">${t('reports_engine_howto')}</button>`;
        } else { warn.className = 'hidden'; }
    }
    if (!rowsUnread('#reports-table', defs)) renderReportsTable(defs.items);
    if (!rowsUnread('#reports-history-table', hist)) renderReportHistory(hist.items);
    applyI18n();
}

// Every 5 s (startJobsPoll: visible tab, never under an open confirm): a report run
// by the schedule or another admin shows up without a reload. Lists only.
async function refreshReportsLists() {
    const modal = document.getElementById('report-modal');
    if (modal && !modal.classList.contains('hidden')) return;   // editing: leave the page as it is
    const [defs, hist] = await Promise.all([fetchJSON(`${API}/reports`), fetchJSON(`${API}/reports/history?limit=30`)]);
    if (defs && defs.items) renderReportsTable(defs.items);
    if (hist && hist.items) renderReportHistory(hist.items);
}

// Show how to install the optional PDF render engine (custom modal, not native).
function showReportEngineHelp() {
    showConfirm(t('reports_engine_help_title'), t('reports_engine_help_body'), null);
}

function renderReportsTable(items) {
    const tb = document.querySelector('#reports-table tbody');
    if (!tb) return;
    if (!items.length) { tb.innerHTML = `<tr><td colspan="4" class="text-center text-muted u128">${t('settings_none')}</td></tr>`; return; }
    tb.innerHTML = items.map(r => {
        const c = r.config || {};
        const bits = [];
        if (c.include_evidence) bits.push(t('reports_content_evidence'));
        if (c.include_archive_summary !== false) bits.push(t('reports_content_archive'));
        if ((c.dashboards || []).length) bits.push(`${c.dashboards.length} ${t('reports_content_dash')}`);
        return `<tr>
            <td>${esc(r.name)}${(c.schedule_cron ? ' <span class="job-badge job-badge-sched">'+esc(c.schedule_cron)+'</span>' : '')}</td>
            <td>${esc(bits.join('、') || '-')}</td>
            <td class="text-muted fs-085">${r.last_run_at ? esc(formatDT(r.last_run_at)) : '-'}</td>
            <td>
                <div class="row-actions">
                    <label class="tgl-switch" title="${esc(t(c.schedule_cron ? 'reports_enabled_tip' : 'reports_enabled_tip_nosched'))}">
                        <input type="checkbox" role="switch" data-act-change="reportToggleEnabled" data-act-self data-name="${esc(r.name)}" ${r.enabled ? 'checked' : ''}>
                        <span class="tgl-track" aria-hidden="true"></span><span class="tgl-label">${esc(t(r.enabled ? 'reports_enabled_on' : 'reports_enabled_off'))}</span></label>
                    <button class="btn-sm btn-primary" data-act="generateReport" data-arg="${esc(r.name)}">${icon('play',14)} ${t('reports_generate')}</button>
                    <button class="btn-sm btn-secondary" data-act="openReportModal" data-arg="${esc(r.name)}">${icon('edit',14)} ${t('btn_edit')}</button>
                    <button class="btn-sm btn-info" data-act="duplicateReport" data-arg="${esc(r.name)}">${icon('copy',14)} ${t('reports_duplicate')}</button>
                    <button class="btn-sm btn-danger" data-act="deleteReport" data-arg="${esc(r.name)}">${icon('trash',14)} ${t('btn_delete')}</button>
                </div>
            </td></tr>`;
    }).join('');
}

async function reportToggleEnabled(el) {
    const name = el.dataset.name;
    const on = el.checked;
    const d = await fetchJSON(`${API}/reports/${encodeURIComponent(name)}/enabled`, {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({enabled: on})});
    if (!d || d.error) { el.checked = !on; showAlert((d && d.error) || 'Error'); return; }
    const lab = el.parentNode.querySelector('.tgl-label');
    if (lab) lab.textContent = t(on ? 'reports_enabled_on' : 'reports_enabled_off');
}

function renderReportHistory(items) {
    const tb = document.querySelector('#reports-history-table tbody');
    if (!tb) return;
    if (!items.length) { tb.innerHTML = `<tr><td colspan="6" class="text-center text-muted u128">${t('log_no_data')}</td></tr>`; return; }
    tb.innerHTML = items.map(h => `<tr>
        <td>${esc(h.report_name === 'ai-summary' ? t('ai_summary_hist_name') : h.report_name)} ${h.triggered_by === 'scheduled' ? '<span class="job-badge job-badge-sched">' + t('job_scheduled') + '</span>' : '<span class="job-badge job-badge-manual">' + t('job_manual') + '</span>'}${h.title ? `<div class="fs-085 text-muted rp-hist-title">${esc(h.title)}</div>` : ''}</td>
        <td class="text-muted fs-085">${esc(formatDT(h.created_at))}</td>
        <td>${h.status === 'completed' ? statusBadge('completed')
              : statusBadge('failed') + (h.error ? ` <span class="text-danger fs-08">${esc(jobNote(h.error).slice(0, 18))}${jobNote(h.error).length > 18 ? '…' : ''}</span> <span class="link-like fs-08" data-act="showAlert" data-arg="${esc(h.error)}">${t('reports_err_detail')}</span>` : '')}</td>
        <td>${h.size_bytes ? formatBytes(h.size_bytes) : '-'}</td>
        <td>${h.sha256 ? `<code class="fp-hash" title="SHA-256: ${esc(h.sha256)}">${esc(h.sha256.slice(0,12))}…</code> <button type="button" class="btn-sm btn-secondary fp-verify" data-act="showReportFingerprint" data-arg="${esc(h.sha256)}|${esc(h.filename||'')}">${icon('shield', 13)} ${esc(t('reports_verify'))}</button>` : '-'}</td>
        <td>${h.status === 'completed' && h.file_path ? `<a class="btn-sm btn-secondary" href="${API}/reports/history/${h.id}/download">${icon('download',14)} PDF</a>` : '-'}</td>
    </tr>`).join('');
}

function _reportSecret(id, val) {
    // Blank-on-edit: never echo the stored secret (not even masked) back into the
    // field. A non-empty `val` from the API means a password IS stored, so we show
    // an empty field with a "leave blank = unchanged" hint. This makes the save
    // rule unambiguous (empty → backend keeps the stored secret; typed → replaces)
    // and makes it IMPOSSIBLE to accidentally save a masked/partial value — the
    // exact trap that once overwrote a real password with its own mask.
    const hasSecret = !!(val && String(val).length);
    const ph = hasSecret ? t('secret_keep_hint') : '';
    return `<div class="secret-field"><input type="password" id="${id}" value="" autocomplete="new-password" placeholder="${esc(ph)}"><button type="button" class="secret-toggle" data-act="toggleSecret" data-act-self tabindex="-1" title="Show/Hide">${icon('eye_closed')}</button></div>`;
}

async function openReportModal(name) {
    let cfg = {}; let existing = false;
    if (name) {
        const list = await fetchJSON(`${API}/reports`);
        const r = (list.items || []).find(x => x.name === name);
        if (r) { cfg = r.config || {}; cfg.__name = r.name; cfg.__id = r.id; cfg.__enabled = r.enabled; existing = true; }
    }
    document.getElementById('report-modal-title').innerHTML = icon('log') + ' ' + esc(existing ? t('reports_edit') : t('reports_add'));
    // Default the Graylog server: if the report has none saved and exactly one
    // server is configured, pre-select it (and auto-load its dashboards below).
    const _rpServer = cfg.server || (_reportServers.length === 1 ? _reportServers[0].name : '');
    const serverOpts = _reportServers.map(s => `<option value="${esc(s.name)}"${_rpServer===s.name?' selected':''}>${esc(s.name)}</option>`).join('');
    // Max-widget picker: "全部" (0 = unlimited) is the default.
    const _mwVal = String((cfg.max_widgets === undefined || cfg.max_widgets === null) ? 0 : cfg.max_widgets);
    let _mwList = ['0', '10', '20', '30', '50'];
    if (!_mwList.includes(_mwVal)) _mwList.push(_mwVal);
    const _mwSelect = `<select id="rp-maxw">${_mwList.map(v => `<option value="${v}"${v===_mwVal?' selected':''}>${v==='0'?esc(t('reports_maxw_all')):v}</option>`).join('')}</select>`;
    // A saved report keeps its language (none saved = the generator's zh-TW
    // default). A NEW report starts in the language the operator is using.
    const _rpLang = cfg.lang || (existing ? 'zh-TW' : getLang());
    const _rpLangSelect = `<select id="rp-lang">${[['zh-TW', '繁體中文'], ['en', 'English'], ['ja', '日本語']]
        .map(([v, l]) => `<option value="${v}"${_rpLang === v ? ' selected' : ''}>${l}</option>`).join('')}</select>`;
    document.getElementById('report-modal-form').innerHTML = `
      <input type="hidden" id="rp-orig" value="${esc(cfg.__name||'')}">
      <input type="hidden" id="rp-id" value="${esc(cfg.__id!==undefined&&cfg.__id!==null?String(cfg.__id):'')}">
      <div class="form-group"><label>${t('reports_f_name')}</label><input type="text" id="rp-name" value="${esc(cfg.__name||'')}" placeholder="weekly-security">${existing?`<div class="text-muted fs-08 mt3">${t('reports_name_editable_hint')}</div>`:''}</div>
      <div class="form-group"><label>${t('reports_f_title')}</label><input type="text" id="rp-title" value="${esc(cfg.title||'')}" placeholder="${esc(t('reports_title_ph'))}"></div>
      <div class="form-group"><label>${t('reports_f_subtitle')}</label><input type="text" id="rp-subtitle" value="${esc(cfg.subtitle||'')}"></div>
      <div class="form-group"><label>${t('reports_f_author')}</label><input type="text" id="rp-author" value="${esc(cfg.author||'')}"></div>
      <div class="form-group"><label>${t('reports_f_lang')}</label>
        ${_rpLangSelect}</div>
      <div class="form-group"><label>${t('reports_f_header')}</label><input type="text" id="rp-header" value="${esc(cfg.header_text||'')}" placeholder="${esc(t('reports_wm_text_ph'))}"></div>
      ${_reportLogoField('rp-logo', cfg.logo_data_uri, 'logo-preview-cover', 'reports_f_logo', 'reports_logo_hint')}
      <div class="form-group"><label>${t('reports_f_logo_size')}</label><input type="number" id="rp-logo-size" min="20" max="200" step="2" value="${esc(String(cfg.logo_height_px||72))}" class="mw120"> <span class="text-muted fs-08">px</span></div>
      ${_reportLogoField('rp-hlogo', cfg.header_logo_data_uri, 'logo-preview-dark', 'reports_f_hlogo_dark', 'reports_hlogo_dark_hint')}
      ${_reportLogoField('rp-hlogo2', cfg.header_logo_light_data_uri, '', 'reports_f_hlogo_light', 'reports_hlogo_light_hint')}
      <div class="form-group"><label class="inline-check"><input type="checkbox" id="rp-archive" ${cfg.include_archive_summary===true?'checked':''}> ${t('reports_f_archive')}</label></div>
      <div class="form-group"><label class="inline-check"><input type="checkbox" id="rp-evidence" ${cfg.include_evidence===true?'checked':''} data-act-change="reportToggleEvidence" data-act-self> ${t('reports_f_evidence')}</label>
        <div class="text-muted fs-08 mt3">${t('reports_evidence_hint')}</div></div>
      <div class="form-group${cfg.include_evidence===true?'':' hidden'}" id="rp-evidence-g"><label>${t('reports_f_evidence_days')}</label><input type="number" id="rp-evidence-days" min="7" max="366" step="1" value="${esc(String(cfg.evidence_days||90))}" class="mw120"> <span class="text-muted fs-08">${t('reports_evidence_days_unit')}</span></div>
      <hr class="u003">
      <div class="form-group"><label>${t('reports_f_server')}</label><select id="rp-server" data-act-change="reportLoadDashboards"><option value="">-</option>${serverOpts}</select></div>
      <div class="form-group"><label>${t('reports_f_dashboards')}</label><div id="rp-dashboards" class="text-muted fs-085">${t('reports_pick_server')}</div></div>
      <div class="form-group"><label>${t('reports_f_mode')}</label>
        <select id="rp-mode" data-act-change="reportToggleMode">
          <option value="rebuild"${cfg.dashboard_mode!=='screenshot'?' selected':''}>${t('reports_mode_rebuild')}</option>
          <option value="screenshot"${cfg.dashboard_mode==='screenshot'?' selected':''}>${t('reports_mode_shot')}</option>
        </select>
        <div class="text-muted fs-08 mt3" data-i18n="reports_mode_hint">${t('reports_mode_hint')}</div></div>
      <div class="form-group" id="rp-usedbtime-g"><label class="inline-check"><input type="checkbox" id="rp-usedbtime" ${cfg.use_dashboard_time!==false?'checked':''} data-act-change="reportToggleDbTime" data-act-self> ${t('reports_f_usedbtime')}</label>
        <div class="text-muted fs-08 mt3">${t('reports_usedbtime_hint')}</div></div>
      <div class="rp-row">
        <div class="form-group flex1${cfg.use_dashboard_time!==false?' hidden':''}" id="rp-hours-g"><label>${t('reports_f_hours')}</label><input type="text" id="rp-hours" value="${esc(String(Math.round((cfg.time_range_seconds||86400)/3600)))}" placeholder="24"></div>
        <div class="form-group flex1"><label>${t('reports_f_searchwait')}</label><input type="text" id="rp-searchwait" value="${esc(String(cfg.search_wait_seconds||300))}" placeholder="300"></div>
        <div class="form-group flex1" id="rp-maxw-g"><label>${t('reports_f_maxw')}</label>${_mwSelect}</div>
      </div>
      <div class="text-muted fs-08 mt3 mb8">${t('reports_f_searchwait_hint')}</div>
      <div id="rp-rebuild-opts">
        <div class="rp-grid3">
          <div class="form-group"><label>${t('reports_f_msgrows')}</label><input type="text" id="rp-msgrows" value="${esc(String(cfg.message_rows!==undefined?cfg.message_rows:20))}" placeholder="20"></div>
          <div class="form-group"><label>${t('reports_f_msgcols')}</label><input type="text" id="rp-msgcols" value="${esc(String(cfg.message_max_cols!==undefined?cfg.message_max_cols:8))}" placeholder="8"></div>
          <div class="form-group"><label>${t('reports_f_bardir')}</label>
            <select id="rp-bardir">
              <option value="v"${cfg.bar_horizontal?'':' selected'}>${esc(t('reports_bar_vertical'))}</option>
              <option value="h"${cfg.bar_horizontal?' selected':''}>${esc(t('reports_bar_horizontal'))}</option>
            </select></div>
        </div>
        <div class="text-muted fs-08 mt3">${t('reports_msgcols_hint')}</div>
        <div class="form-group mt8"><label class="inline-check"><input type="checkbox" id="rp-heatval" ${cfg.heatmap_values===true?'checked':''}> ${t('reports_f_heatval')}</label>
          <div class="text-muted fs-08 mt3">${t('reports_heatval_hint')}</div></div>
      </div>
      <div id="rp-shot-creds"${cfg.dashboard_mode==='screenshot'?'':' class="hidden"'}>
        <div class="text-muted fs-08 mb8">${t('reports_web_note')}</div>
        <div class="form-group"><label>${t('reports_f_webuser')}</label><input type="text" id="rp-webuser" value="${esc(cfg.graylog_web_username||'')}" autocomplete="off" placeholder="${t('reports_web_hint')}"></div>
        <div class="form-group"><label>${t('reports_f_webpass')}</label>${_reportSecret('rp-webpass', cfg.graylog_web_password)}</div>
      </div>
      <hr class="u003">
      <div class="form-group"><label class="inline-check"><input type="checkbox" id="rp-wm-enabled" ${cfg.watermark_enabled?'checked':''} data-act-change="reportToggleWm" data-act-self> ${t('reports_f_wm')}</label></div>
      <div id="rp-wm-opts"${cfg.watermark_enabled?'':' class="hidden"'}>
        <div class="form-group"><label>${t('reports_f_wm_text')}</label><input type="text" id="rp-wm-text" value="${esc(cfg.watermark_text||'')}" placeholder="${esc(t('reports_wm_text_ph'))}"></div>
        <div class="rp-grid3">
          <div class="form-group"><label>${t('reports_f_wm_size')}</label>
            <select id="rp-wm-size">
              <option value="small"${cfg.watermark_size==='small'?' selected':''}>${t('reports_wm_small')}</option>
              <option value="medium"${cfg.watermark_size==='medium'?' selected':''}>${t('reports_wm_medium')}</option>
              <option value="large"${(cfg.watermark_size||'large')==='large'?' selected':''}>${t('reports_wm_large')}</option>
            </select></div>
          <div class="form-group"><label>${t('reports_f_wm_dir')}</label>
            <select id="rp-wm-dir">
              <option value="diagonal"${(cfg.watermark_direction||'diagonal')==='diagonal'?' selected':''}>${t('reports_wm_diagonal')}</option>
              <option value="horizontal"${cfg.watermark_direction==='horizontal'?' selected':''}>${t('reports_wm_horizontal')}</option>
            </select></div>
        </div>
        <div class="form-group"><label>${t('reports_f_wm_append')}</label>
          <div class="wm-append">
            ${['server','ip','time','dashboard','recipients'].map(k=>`<label class="inline-check"><input type="checkbox" class="rp-wm-ap" value="${k}" ${(cfg.watermark_append||[]).includes(k)?'checked':''}> ${t('reports_wm_ap_'+k)}</label>`).join('')}
          </div>
          <div class="text-muted fs-08 mt3">${t('reports_wm_hint')}</div></div>
      </div>
      <div class="form-group"><label>${t('reports_f_recipients')}</label><input type="text" id="rp-recipients" value="${esc((cfg.recipients||[]).join(', '))}" placeholder="a@x.com, b@y.com"></div>
      <div class="form-group"><label>${t('reports_f_cron')}</label>
        <select id="rp-cron-freq" data-act-change="reportCronPreset">
          <option value="">${t('reports_cron_none')}</option>
          <option value="0 * * * *">${t('reports_cron_hourly')}</option>
          <option value="0 5 * * *">${t('reports_cron_daily')}</option>
          <option value="0 5 * * 1">${t('reports_cron_weekly')}</option>
          <option value="0 5 1 * *">${t('reports_cron_monthly')}</option>
          <option value="custom">${t('reports_cron_custom')}</option>
        </select>
        <input type="text" id="rp-cron" class="mt3" value="${esc(cfg.schedule_cron||'')}" placeholder="0 5 * * 1"></div>
      <div class="form-group"><label class="inline-check"><input type="checkbox" id="rp-align-midnight" ${cfg.align_midnight?'checked':''}> ${t('reports_f_align_midnight')}</label>
        <div class="text-muted fs-08 mt3">${t('reports_align_midnight_hint')}</div></div>
      <div class="form-group"><label class="inline-check"><input type="checkbox" id="rp-enabled" ${cfg.__enabled!==false?'checked':''}> ${t('reports_f_enabled')}</label></div>`;
    document.getElementById('report-modal-result').innerHTML = '';
    document.getElementById('report-modal').classList.remove('hidden');
    document.getElementById('report-modal').style.display = 'flex';
    _reportDashboards = cfg.dashboards || [];
    reportToggleMode(cfg.dashboard_mode || 'rebuild');
    reportCronInit(cfg.schedule_cron || '');
    _wireLogoDnD();
    if (_rpServer) reportLoadDashboards(_rpServer);
}

// Cron picker: presets fill the (advanced) text field; text field stays the
// single source of truth read by _gatherReport.
const _RP_CRON_PRESETS = ['', '0 * * * *', '0 5 * * *', '0 5 * * 1', '0 5 1 * *'];
function reportCronInit(cron) {
    const sel = document.getElementById('rp-cron-freq');
    const txt = document.getElementById('rp-cron');
    if (!sel || !txt) return;
    if (_RP_CRON_PRESETS.includes(cron)) {
        sel.value = cron;
        txt.classList.add('hidden');   // preset (incl. "none") controls it
    } else {
        sel.value = 'custom';
        txt.classList.remove('hidden');
    }
}
function reportCronPreset() {
    const sel = document.getElementById('rp-cron-freq');
    const txt = document.getElementById('rp-cron');
    if (!sel || !txt) return;
    if (sel.value === 'custom') { txt.classList.remove('hidden'); txt.focus(); }
    else { txt.value = sel.value; txt.classList.add('hidden'); }
}

// Cover logo: read the chosen image entirely client-side into a data URI stored
// in the report config (rendered on the cover; no backend upload needed).
// Generic logo picker (cover + header share this via a `data-lg` prefix).
function _applyLogoDataUri(prefix, uri) {
    document.getElementById(prefix).value = uri;
    const p = document.getElementById(prefix + '-prev');
    if (p) { p.src = uri; p.classList.remove('hidden'); }
    document.getElementById(prefix + '-ph')?.classList.add('hidden');
    document.getElementById(prefix + '-box')?.classList.remove('empty');
    document.getElementById(prefix + '-clear')?.classList.remove('hidden');
}

function _handleLogoFile(prefix, f) {
    if (!f) return;
    if (!/^image\//.test(f.type || '')) { showAlert(t('reports_logo_none')); return; }
    if (f.size > 3 * 1024 * 1024) { showAlert(t('reports_logo_too_big')); return; }
    const rd = new FileReader();
    rd.onload = e => _applyLogoDataUri(prefix, e.target.result);
    rd.readAsDataURL(f);
}

function reportLogoPick(el) {
    const prefix = (el && el.dataset && el.dataset.lg) || 'rp-logo';
    _handleLogoFile(prefix, document.getElementById(prefix + '-file')?.files?.[0]);
}

// Attach drag-and-drop to every logo preview box in the report modal.
function _wireLogoDnD() {
    document.querySelectorAll('#report-modal-form .logo-preview-box').forEach(box => {
        if (box._dndWired) return;
        box._dndWired = true;
        const prefix = box.id.replace(/-box$/, '');
        box.addEventListener('dragover', e => { e.preventDefault(); box.classList.add('logo-drag'); });
        box.addEventListener('dragleave', () => box.classList.remove('logo-drag'));
        box.addEventListener('drop', e => {
            e.preventDefault();
            box.classList.remove('logo-drag');
            _handleLogoFile(prefix, e.dataTransfer?.files?.[0]);
        });
    });
}
function reportLogoClear(prefix) {
    prefix = prefix || 'rp-logo';
    const h = document.getElementById(prefix); if (h) h.value = '';
    const p = document.getElementById(prefix + '-prev'); if (p) { p.src = ''; p.classList.add('hidden'); }
    const f = document.getElementById(prefix + '-file'); if (f) f.value = '';
    document.getElementById(prefix + '-ph')?.classList.remove('hidden');
    document.getElementById(prefix + '-box')?.classList.add('empty');
    document.getElementById(prefix + '-clear')?.classList.add('hidden');
}

// One tidy logo picker (preview box + a styled choose button + clear). bgClass
// sets the preview backdrop so you can judge the logo against where it'll sit:
// '' = light, 'logo-preview-cover' = brand cover, 'logo-preview-dark' = dark band.
function _reportLogoField(prefix, value, bgClass, labelKey, hintKey) {
    const has = !!value;
    return `<div class="form-group">
      <label>${t(labelKey)}</label>
      <div class="logo-field">
        <div class="logo-preview-box ${bgClass}${has?'':' empty'}" id="${prefix}-box">
          <img id="${prefix}-prev" class="report-logo-prev${has?'':' hidden'}" src="${esc(value||'')}" alt="">
          <span class="logo-placeholder${has?' hidden':''}" id="${prefix}-ph">${esc(t('reports_logo_none'))}</span>
        </div>
        <div class="logo-controls">
          <label class="logo-pick-btn">${icon('upload',14)} <span>${esc(t('reports_logo_choose'))}</span>
            <input type="file" id="${prefix}-file" accept="image/png,image/jpeg,image/svg+xml" data-act-change="reportLogoPick" data-act-self data-lg="${prefix}"></label>
          <button type="button" class="logo-clear-btn${has?'':' hidden'}" id="${prefix}-clear" data-act="reportLogoClear" data-arg="${prefix}">${icon('close',14)} ${esc(t('reports_logo_clear'))}</button>
        </div>
      </div>
      <input type="hidden" id="${prefix}" value="${esc(value||'')}">
      <div class="text-muted fs-08 mt3">${t(hintKey)}</div>
    </div>`;
}

function closeReportModal() { const m = document.getElementById('report-modal'); m.classList.add('hidden'); m.style.display = 'none'; }

async function reportLoadDashboards(server) {
    const el = document.getElementById('rp-dashboards');
    if (!server) { el.innerHTML = `<div class="load-block">${esc(t('reports_pick_server'))}</div>`; return; }
    el.innerHTML = `<div class="load-block"><span class="spinner-text">${esc(t('loading'))}...</span></div>`;
    const r = await fetchJSON(`${API}/reports/dashboards?server=${encodeURIComponent(server)}`);
    const items = r.items || [];
    const chosen = new Set((_reportDashboards || []).map(d => d.id || d));
    _reportDashTabs = {};
    (_reportDashboards || []).forEach(d => { if (d && d.id) _reportDashTabs[d.id] = d.tabs || (d.tab ? [d.tab] : []); });
    if (!items.length) { el.innerHTML = `<div class="load-block">${esc(t('reports_no_dash'))}</div>`; return; }
    el.innerHTML = items.map(d => `
      <div class="rp-dash-block">
        <label class="inline-check u113 rp-dash-row"><input type="checkbox" class="rp-dash" value="${esc(d.id)}" data-title="${esc(d.title)}" data-act-change="reportDashToggle" data-act-self ${chosen.has(d.id) ? 'checked' : ''}> ${esc(d.title)}</label>
        <div class="rp-dash-tabs hidden" data-id="${esc(d.id)}"></div>
      </div>`).join('');
    // Populate the tab checkboxes for any pre-selected (multi-tab) dashboards.
    items.forEach(d => { if (chosen.has(d.id)) _populateDashTabs(d.id); });
}

async function reportDashToggle(el) {
    const box = document.querySelector('.rp-dash-tabs[data-id="' + el.value + '"]');
    if (el.checked) { await _populateDashTabs(el.value); }
    else if (box) { box.classList.add('hidden'); box.innerHTML = ''; }
}

// Fetch a dashboard's tabs; show a multi-select checklist only when it has >1
// tab. No tab checked = all tabs. Each checked tab becomes its own report section.
async function _populateDashTabs(id) {
    const server = document.getElementById('rp-server')?.value;
    const box = document.querySelector('.rp-dash-tabs[data-id="' + id + '"]');
    if (!server || !box) return;
    const r = await fetchJSON(`${API}/reports/dashboard-tabs?server=${encodeURIComponent(server)}&id=${encodeURIComponent(id)}`);
    const tabs = r.items || [];
    if (tabs.length <= 1) { box.classList.add('hidden'); box.innerHTML = ''; return; }
    const cur = new Set(_reportDashTabs[id] || []);
    box.innerHTML = `<div class="rp-tabs-hint">${esc(t('reports_tabs_hint'))}</div>` +
        tabs.map((tb, i) => `<label class="inline-check fs-08"><input type="checkbox" class="rp-tab" data-dash="${esc(id)}" value="${esc(tb.id)}"${cur.has(tb.id) ? ' checked' : ''}> ${esc(tb.title || (t('reports_tab') + ' ' + (i + 1)))}</label>`).join('');
    box.classList.remove('hidden');
}

function reportToggleDbTime(el) {
    // When "use dashboard time" is on, the manual hours override is hidden.
    document.getElementById('rp-hours-g')?.classList.toggle('hidden', !!el.checked);
}

function reportToggleMode(mode) {
    const shot = mode === 'screenshot';
    const creds = document.getElementById('rp-shot-creds');
    const maxwg = document.getElementById('rp-maxw-g');
    const rebuildOpts = document.getElementById('rp-rebuild-opts');
    const usedbG = document.getElementById('rp-usedbtime-g');
    const hoursG = document.getElementById('rp-hours-g');
    const heatvalG = document.getElementById('rp-heatval-g');
    if (creds) creds.classList.toggle('hidden', !shot);
    if (maxwg) maxwg.classList.toggle('hidden', shot);
    // Message-rows + bar-direction + heatmap-values are rebuild-only (screenshot
    // renders the native dashboard as-is), as is the per-widget-time toggle.
    if (rebuildOpts) rebuildOpts.classList.toggle('hidden', shot);
    if (usedbG) usedbG.classList.toggle('hidden', shot);
    if (heatvalG) heatvalG.classList.toggle('hidden', shot);
    // Screenshot always needs an explicit capture window → force the hours field
    // visible; in rebuild it follows the use-dashboard-time checkbox.
    if (hoursG) {
        const useDb = document.getElementById('rp-usedbtime')?.checked;
        hoursG.classList.toggle('hidden', shot ? false : (useDb !== false));
    }
}

function reportToggleEvidence(on) {
    document.getElementById('rp-evidence-g')?.classList.toggle('hidden', !document.getElementById('rp-evidence')?.checked);
}

function reportToggleWm(on) {
    const opts = document.getElementById('rp-wm-opts');
    if (opts) opts.classList.toggle('hidden', !document.getElementById('rp-wm-enabled')?.checked);
}

function _gatherReport() {
    const v = id => (document.getElementById(id)?.value || '').trim();
    const ck = id => !!document.getElementById(id)?.checked;
    const dashboards = Array.from(document.querySelectorAll('.rp-dash:checked')).map(c => {
        const tabs = Array.from(document.querySelectorAll('.rp-tab[data-dash="' + c.value + '"]:checked')).map(x => x.value);
        return {id: c.value, title: c.dataset.title, tabs};
    });
    const hours = parseInt(v('rp-hours'), 10);
    const maxw = parseInt(v('rp-maxw'), 10);
    const msgrows = parseInt(v('rp-msgrows'), 10);
    const msgcols = parseInt(v('rp-msgcols'), 10);
    const rid = v('rp-id');
    return {
        id: rid === '' ? null : rid,
        name: v('rp-name'),
        enabled: ck('rp-enabled'),
        config: {
            title: v('rp-title'), subtitle: v('rp-subtitle'), author: v('rp-author'),
            lang: v('rp-lang'), header_text: v('rp-header'),
            include_archive_summary: ck('rp-archive'),
            include_evidence: ck('rp-evidence'),
            evidence_days: Math.max(7, Math.min(366, parseInt(v('rp-evidence-days'), 10) || 90)),
            server: v('rp-server'), dashboards,
            dashboard_mode: v('rp-mode') || 'rebuild',
            time_range_seconds: (isNaN(hours) ? 24 : hours) * 3600,
            max_widgets: isNaN(maxw) ? 0 : maxw,
            graylog_web_username: v('rp-webuser'), graylog_web_password: v('rp-webpass'),
            recipients: v('rp-recipients').split(',').map(s => s.trim()).filter(Boolean),
            watermark_enabled: ck('rp-wm-enabled'),
            watermark_text: v('rp-wm-text'),
            watermark_size: v('rp-wm-size') || 'large',
            watermark_direction: v('rp-wm-dir') || 'diagonal',
            watermark_append: Array.from(document.querySelectorAll('.rp-wm-ap:checked')).map(x => x.value),
            align_midnight: ck('rp-align-midnight'),
            schedule_cron: v('rp-cron'),
            logo_data_uri: v('rp-logo'),
            logo_height_px: Math.max(20, Math.min(200, parseInt(v('rp-logo-size'), 10) || 72)),
            header_logo_data_uri: v('rp-hlogo'),
            header_logo_light_data_uri: v('rp-hlogo2'),
            message_rows: isNaN(msgrows) ? 20 : msgrows,
            message_max_cols: isNaN(msgcols) ? 8 : msgcols,
            bar_horizontal: v('rp-bardir') === 'h',
            heatmap_values: ck('rp-heatval'),
            use_dashboard_time: ck('rp-usedbtime'),
            search_wait_seconds: parseInt(document.getElementById('rp-searchwait')?.value, 10) || 300,
        },
    };
}

async function saveReport() {
    const body = _gatherReport();
    if (!body.name) { document.getElementById('report-modal-result').innerHTML = `<span class="err-text">${t('reports_f_name')}</span>`; return; }
    const r = await fetchJSON(`${API}/reports`, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
    if (r.error) { document.getElementById('report-modal-result').innerHTML = `<span class="err-text">${esc(r.error)}</span>`; return; }
    closeReportModal(); loadReportsPage();
}

function deleteReport(name) {
    showConfirm(t('reports_edit'), t('reports_confirm_delete').replace('{name}', name), async () => {
        const r = await fetchJSON(`${API}/reports/${encodeURIComponent(name)}`, {method:'DELETE'});
        if (r.error) { showAlert(r.error); return; }
        loadReportsPage();
    });
}

// Duplicate a report definition; auto-name "<name> - (N)" avoiding collisions.
async function duplicateReport(name) {
    const list = await fetchJSON(`${API}/reports`);
    const items = list.items || [];
    const src = items.find(x => x.name === name);
    if (!src) return;
    const existing = new Set(items.map(x => x.name));
    let i = 1, newName;
    do { newName = `${name} - (${i})`; i++; } while (existing.has(newName));
    const cfg = JSON.parse(JSON.stringify(src.config || {}));
    cfg.name = newName;
    // Masked secrets (***) from the list can't be copied — clear so they're re-entered.
    if (typeof cfg.graylog_web_password === 'string' && cfg.graylog_web_password.includes('*')) cfg.graylog_web_password = '';
    const r = await fetchJSON(`${API}/reports`, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: newName, enabled: src.enabled, config: cfg}),
    });
    if (r.error) { showAlert(r.error); return; }
    loadReportsPage();
}

let _adhocReportName = null;

// Manual "Generate" asks for an OPTIONAL one-off time range first. Left empty,
// the report's saved settings apply; filled in, these bounds are used for THIS
// run only and nothing is written back to the report. Custom modal, never a
// native prompt (project rule).
function generateReport(name) {
    _adhocReportName = name;
    let modal = document.getElementById('report-adhoc-modal');
    if (!modal) {
        modal = document.createElement('div');
        modal.id = 'report-adhoc-modal';
        modal.className = 'confirm-modal-overlay';
        modal.innerHTML = `<div class="confirm-modal-card">
            <h3>${esc(t('reports_adhoc_title'))}</h3>
            <p class="muted" id="report-adhoc-hint">${esc(t('reports_adhoc_hint'))}</p>
            <div class="form-row">
              <label>${esc(t('reports_adhoc_from'))}<input type="datetime-local" id="report-adhoc-from" class="no-custom"></label>
              <label>${esc(t('reports_adhoc_to'))}<input type="datetime-local" id="report-adhoc-to" class="no-custom"></label>
            </div>
            <p class="status-failed is-hidden" id="report-adhoc-err"></p>
            <div class="btn-row">
              <button class="btn-primary" data-act="doGenerateReportAdhoc">${icon('play', 15)} ${esc(t('reports_adhoc_run'))}</button>
              <button class="btn-secondary" data-act="closeReportAdhoc">${icon('close', 15)} ${esc(t('btn_cancel'))}</button>
            </div>
        </div>`;
        document.body.appendChild(modal);
    }
    document.getElementById('report-adhoc-from').value = '';
    document.getElementById('report-adhoc-to').value = '';
    document.getElementById('report-adhoc-err').classList.add('is-hidden');
    modal.style.display = 'flex';
}

function closeReportAdhoc() {
    const m = document.getElementById('report-adhoc-modal');
    if (m) m.style.display = 'none';
    _adhocReportName = null;
}

async function doGenerateReportAdhoc() {
    const name = _adhocReportName;
    if (!name) return;
    const from = document.getElementById('report-adhoc-from').value;
    const to = document.getElementById('report-adhoc-to').value;
    const err = document.getElementById('report-adhoc-err');
    // both or neither; and a real interval
    if ((from && !to) || (!from && to) || (from && to && to <= from)) {
        err.textContent = t('reports_adhoc_invalid');
        err.classList.remove('is-hidden');
        return;
    }
    const body = (from && to) ? {time_from: from, time_to: to} : {};
    const r = await fetchJSON(`${API}/reports/${encodeURIComponent(name)}/generate`,
                              {method: 'POST', headers: {'Content-Type': 'application/json'},
                               body: JSON.stringify(body)});
    if (r.error) { err.textContent = r.error; err.classList.remove('is-hidden'); return; }
    closeReportAdhoc();
    showAlert(t('reports_started'));
    setTimeout(loadReportsPage, 4000);
    setTimeout(loadReportsPage, 12000);
}

// ---- Every dialog closes from an × in its title bar ----
// The × used to sit absolutely positioned in the card's corner, where the sticky title covered it
// once the form scrolled; four dialogs had none. At load each title gets the dialog's own close
// action as an × inside it; the title's text moves to an inner span that keeps its id / i18n
// attributes, so code that rewrites the title by id still works.
const _MODAL_CLOSE = {'sched-modal': ['closeSchedModal'], 'al-action-modal': ['alCloseAction'],
                      'al-signin-modal': ['alCloseSignin'], 'server-modal': ['closeModalById', 'server-modal']};
function modalCloseButtons(root) {
    (root || document).querySelectorAll('.modal-overlay > .modal-card').forEach(card => {
        let x = card.querySelector(':scope > .u134, :scope > .pk-modal-x');
        const head = card.querySelector(':scope > .pk-v-head');
        if (head && x) {          // the pack viewer: its title row already holds the title and revision
            x.type = 'button';
            if (!x.textContent.trim()) x.innerHTML = '&times;';
            x.classList.remove('u134', 'pk-modal-x');
            x.classList.add('modal-x');
            head.classList.add('modal-head-x');
            head.appendChild(x);
            return;
        }
        const h3 = card.querySelector(':scope > h3');
        if (!h3 || h3.classList.contains('modal-head-x')) return;
        if (!x) {
            const def = _MODAL_CLOSE[card.parentElement.id];
            if (!def) return;
            x = document.createElement('button');
            x.dataset.act = def[0];
            if (def[1]) x.dataset.arg = def[1];
            x.innerHTML = '&times;';
        }
        const span = document.createElement('span');
        while (h3.firstChild) span.appendChild(h3.firstChild);
        ['id', 'data-i18n', 'data-icon'].forEach(a => {
            if (h3.hasAttribute(a)) { span.setAttribute(a, h3.getAttribute(a)); h3.removeAttribute(a); }
        });
        h3.appendChild(span);
        x.type = 'button';
        if (!x.textContent.trim()) x.innerHTML = '&times;';
        x.classList.remove('u134', 'pk-modal-x');
        x.classList.add('modal-x');
        const label = (typeof t === 'function' && t('btn_close')) || 'Close';
        x.title = label;
        x.setAttribute('aria-label', label);
        h3.appendChild(x);
        h3.classList.add('modal-head-x');
    });
}
document.addEventListener('DOMContentLoaded', () => modalCloseButtons());

// A table whose rows are still on their way shows "Loading" with a spinner, not an empty frame
// (an empty table on arrival reads as data gone missing). Every loader replaces the
// tbody, which removes the row; one nobody fills says "No data" after 30 s instead of spinning on.
function markLoadingTables(root) {
    (root || document).querySelectorAll('table tbody').forEach(tb => {
        if (tb.children.length || tb.dataset.noLoading !== undefined || tb.closest('.modal, dialog, .is-hidden, .hidden')) return;
        const cols = Math.max(1, (tb.closest('table').querySelector('thead tr') || {children: [1]}).children.length);
        tb.innerHTML = `<tr class="loading-row"><td colspan="${cols}" class="text-center text-muted"><span class="spinner-text">${esc(t('loading'))}</span></td></tr>`;
        setTimeout(() => {
            const row = tb.querySelector('tr.loading-row');
            if (row && tb.children.length === 1) row.firstElementChild.textContent = t('no_data');
        }, 30000);
    });
}
document.addEventListener('DOMContentLoaded', () => markLoadingTables());
