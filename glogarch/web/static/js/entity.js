/* jt-glogarch — one source or subject over time (added 1.50): risk score, its trend, why, and
 * everything recorded about it in one timeline. Entity names come from logs: esc(). */

const _ent = {data: null, watch: null};
const ENT_CHART_H = 170;

function entNum(v) { return String(Math.round(v * 10) / 10); }

// the axis label of a score: short, whatever the size
function entShort(v) {
    if (v >= 1e15) return v.toExponential(0);
    for (const [n, u] of [[1e12, 'T'], [1e9, 'G'], [1e6, 'M'], [1e3, 'k']]) if (v >= n) return entNum(v / n) + u;
    return entNum(v);
}

/* One bar per day. A day the analysis recorded with a score of 0 has a mark on the baseline; a day
 * with no record has only its hover area and says so (a gap is not a zero). */
function entChart(points, width) {
    const W = Math.max(200, Math.round(width || 760)), H = ENT_CHART_H, padB = 24, padT = 10;
    const max = Math.max(...points.map(p => p.score || 0), 1);
    const mag = Math.pow(10, Math.floor(Math.log10(max / 4))), step = [1, 2, 5, 10].map(k => k * mag).find(s => s * 4 >= max);
    const lines = Math.ceil(max / step), top = step * lines;
    const labels = Array.from({length: lines + 1}, (_, i) => entShort(i * step));
    const padL = 14 + 7 * Math.max(...labels.map(s => s.length));
    const plotW = W - padL - 6, plotH = H - padB - padT, bw = plotW / points.length;
    const y = v => padT + plotH - (v / top) * plotH;
    const grid = labels.map((s, i) => `<line class="ov-grid" x1="${padL}" x2="${W - 6}" y1="${y(i * step).toFixed(1)}" y2="${y(i * step).toFixed(1)}"></line>`
        + `<text class="ov-axis" x="${padL - 8}" y="${(y(i * step) + 4).toFixed(1)}" text-anchor="end">${s}</text>`).join('');
    const every = Math.max(1, Math.ceil(46 / bw));
    const bars = points.map((p, i) => {
        const w = Math.max(1, Math.min(22, bw * 0.6)), x = padL + i * bw + (bw - w) / 2;
        const h = p.score == null ? 0 : Math.max(2, y(0) - y(p.score));
        const tip = `${p.day}  ${p.score == null ? t('ent_no_record') : `${t('risk_th_score')} ${entNum(p.score)}`}`;
        const lab = (points.length - 1 - i) % every === 0 && padL + i * bw + bw / 2 >= 18
            ? `<text class="ov-axis" x="${Math.min(W - 18, padL + i * bw + bw / 2).toFixed(1)}" y="${H - 6}" text-anchor="middle">${esc(p.day.slice(5))}</text>` : '';
        return `<g class="ov-day"><title>${esc(tip)}</title><rect class="ov-hit" x="${(padL + i * bw).toFixed(1)}" y="${padT}" width="${bw.toFixed(2)}" height="${plotH}"></rect>`
            + (h ? `<rect class="${p.score ? 'ent-bar' : 'ent-bar ent-bar-0'}" x="${x.toFixed(1)}" y="${(y(0) - h).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="${Math.min(2, h / 2).toFixed(1)}"></rect>` : '')
            + `</g>${lab}`;
    }).join('');
    return `<svg class="ov-chart" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('ent_trend'))}">${grid}${bars}</svg>`;
}

// the trend in a table row: bars only, no axis
function entSpark(points) {
    const W = 92, H = 22, bw = W / points.length, max = Math.max(...points.map(p => p.score || 0), 1);
    const bars = points.map((p, i) => {
        if (p.score == null) return '';
        const h = Math.max(1, p.score / max * H);
        return `<rect class="${p.score ? 'ent-bar' : 'ent-bar ent-bar-0'}" x="${(i * bw).toFixed(2)}" y="${(H - h).toFixed(1)}" width="${Math.max(0.5, bw * 0.7).toFixed(2)}" height="${h.toFixed(1)}"></rect>`;
    }).join('');
    return `<svg class="ent-spark" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true">${bars}</svg>`;
}

// how the score moved in 7 days; the sign carries it, not the colour alone
function entChange(c) {
    if (c == null) return `<span class="text-muted" title="${esc(t('ent_change_none'))}">—</span>`;
    const cls = c > 0 ? 'ent-up' : c < 0 ? 'ent-down' : 'text-muted';
    return `<span class="${cls}" title="${esc(t('ent_change_tip'))}">${c > 0 ? '+' : c < 0 ? '−' : ''}${esc(entNum(Math.abs(c)))}</span>`;
}

function entTrendCell(r) {
    const any = (r.trend || []).some(p => p.score);      // all zero: the figure says it
    return `<span class="ent-trend">${any ? entSpark(r.trend) : ''}${entChange(r.change)}</span>`;
}

// a button that opens the view of one entity: its name as the text
function entName(value) {
    return `<button type="button" class="sec-filter-link ent-link" data-act="entOpen" data-args="${esc(JSON.stringify([value]))}" title="${esc(t('ent_open'))}"><code>${esc(value)}</code></button>`;
}

function entDrawChart() {
    const box = document.getElementById('ent-chart-box');
    if (box && _ent.data && box.clientWidth) box.innerHTML = entChart(_ent.data.trend, box.clientWidth);
}

const ENT_ICON = {opened: 'warning', last_seen: 'clock', status: 'check', ai: 'chat', case: 'log', mentioned: 'link', observed: 'eye', login_first: 'login'};

function entEvent(e) {
    const det = e.detector ? secDetTitle(e.detector, e.title) : '';
    const inc = e.incident ? `<button type="button" class="link-btn" data-act="entIncident" data-args="[${Number(e.incident)}]" title="${esc(t('ent_show_incident'))}">#${Number(e.incident)}</button> ` : '';
    const sev = e.severity ? ` ${secSevBadge(e.severity)}` : '';
    const text = {
        opened: () => `${inc}${esc(t('ent_ev_opened').replace('{d}', det))}${sev}`,
        last_seen: () => `${inc}${esc(t('ent_ev_last').replace('{d}', det))}`,
        status: () => `${inc}${esc(t('ent_ev_status').replace('{s}', t('sec_st_' + e.status)).replace('{u}', e.by || '—'))}`,
        ai: () => `${inc}${esc(t('ent_ev_ai'))} ${secVerdictChip(e.verdict)}${e.confidence ? ` <span class="text-muted">${esc(t('sec_ai_confidence') + t('sec_colon') + t('sec_ai_c_' + e.confidence))}</span>` : ''}`,
        case: () => `${esc(t('ent_ev_case'))} <button type="button" class="link-btn" data-act="entCase" data-args="[${Number(e.case)}]">#${Number(e.case)} ${esc(e.case_title)}</button> <span class="text-muted">${esc(t('case_st_' + e.case_status))}</span>`,
        mentioned: () => `${inc}${esc(t('ent_ev_mentioned').replace('{d}', det))} ${entName(e.entity)}${sev}`,
        observed: () => `${esc(t('ent_ev_observed').replace('{d}', det).replace('{n}', formatNumber(e.runs)))}${sev}`,
        login_first: () => `${esc(t('ent_ev_login'))} ${entName(e.other)}`,
    }[e.kind];
    return text ? `<div class="case-ev ent-ev"><span class="ent-ev-t">${esc(secUtc(e.at))}</span><span class="ent-ev-i">${icon(ENT_ICON[e.kind], 14)}</span><span class="ent-ev-b">${text()}</span></div>` : '';
}

function entLogins(title, rows, key) {
    if (!rows.length) return '';
    return `<div class="ent-block"><h4>${esc(title)} <span class="text-muted">${formatNumber(rows.length)}</span></h4><div class="table-wrap ent-scroll"><table class="sec-table">
        <thead><tr><th>${esc(t(key === 'source' ? 'ent_th_source' : 'ent_th_account'))}</th><th>${esc(t('sec_th_first'))}</th><th>${esc(t('sec_th_last'))}</th></tr></thead>
        <tbody>${rows.map(r => `<tr><td>${entName(r[key])}</td><td>${esc(secUtc(r.first_seen))}</td><td>${esc(secUtc(r.last_seen))}</td></tr>`).join('')}</tbody></table></div></div>`;
}

// the host behind the entity (1.59): its kind and agent for the head line, its open vulnerabilities as a block
function entHostTags(h) {
    if (!h) return '';
    return `${h.device ? ` <span class="ipam-tag">${icon('server', 11)} ${esc(devType(h.device))}</span>` : ''} ${agentChip(h)}`;
}

function entVulns(h) {
    const v = h && h.vulns;
    if (!v || !(v.critical || v.high)) return '';
    const rows = (v.list || []).map(x => `<tr><td class="u-nowrap"><code>${esc(x.cve)}</code></td><td><span class="sec-sev sec-sev-${x.severity === 'critical' ? 'high' : 'medium'}">${esc(t('vuln_' + x.severity))}</span></td><td>${esc((x.packages || '—').split(',').join(', '))}</td><td>${secDT(x.first_seen)}</td></tr>`).join('');
    const left = v.critical + v.high - (v.list || []).length;
    return `<div class="ent-block"><h4>${esc(t('ent_vulns'))} <span class="text-muted">${esc(t('ent_vulns_count').replace('{c}', formatNumber(v.critical)).replace('{h}', formatNumber(v.high)))}</span></h4>
        <p class="text-muted fs-08">${esc(v.host)}${v.since ? ` · ${esc(t('ent_vulns_note').replace('{t}', secUtc(v.since)))}` : ''}</p>
        <div class="table-wrap ent-scroll"><table class="sec-table"><thead><tr><th>CVE</th><th>${esc(t('sec_th_severity'))}</th><th>${esc(t('ent_th_package'))}</th><th>${esc(t('sec_th_first'))}</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${left > 0 ? `<p class="text-muted fs-08 asset-sugg-more">${esc(t('hunt_more').replace('{n}', formatNumber(left)))}</p>` : ''}</div>`;
}

async function entOpen(value) {
    const modal = document.getElementById('sec-entity-modal'), el = document.getElementById('sec-entity-content');
    if (!modal) return;
    _ent.data = null;
    el.innerHTML = `<p class="text-muted">${esc(t('loading'))}</p>`;
    modal.style.display = 'flex';
    const d = await fetchJSON(`${API}/security/entity?value=${encodeURIComponent(value)}`);
    if (!d || d.error) { el.innerHTML = `<p class="pk-err">${esc(d && d.error || '')}</p>`; return; }
    _ent.data = d;
    const ext = d.external === 1 || d.external === true ? ` <span class="sec-tag">${esc(t('sec_external'))}</span>`
        : d.external === 0 ? ` <span class="sec-tag sec-tag-int">${esc(t('sec_internal'))}</span>` : '';
    const recorded = d.trend.some(p => p.score != null);
    const tiles = [ovTile(t('ent_score'), esc(entNum(d.score)), recorded ? `${entChange(d.change)} <span>${esc(t('ent_in_7d'))}</span>`
                          : d.history_score ? esc(t('ent_history').replace('{n}', entNum(d.history_score))) : '', null),
                   ovTile(t('ov_open'), formatNumber(d.open), d.max_severity ? secSevBadge(d.max_severity) : '', null),
                   ovTile(t('ent_all_incidents').replace('{n}', d.days), formatNumber(d.incidents), '', null)].join('');
    const parts = d.parts.length ? d.parts.map(p => `<li><button type="button" class="link-btn" data-act="entIncident" data-args="[${Number(p.incident)}]" title="${esc(t('ent_show_incident'))}">#${Number(p.incident)}</button> ${esc(secDetTitle(p.detector, p.title))} · <strong>${esc(String(p.points))}</strong> <span class="text-muted">= ${esc(p.factors.map(riskFactor).join(' × '))}</span></li>`).join('')
        : `<li class="text-muted">${esc(t('ov_none'))}</li>`;
    const more = d.events_total > d.events.length ? `<p class="text-muted fs-08">${esc(t('ent_ev_more').replace('{n}', formatNumber(d.events_total - d.events.length)))}</p>` : '';
    el.innerHTML = `<div class="ent-head"><code>${esc(d.entity)}</code>${ext}${assetTag(d.asset)}${ipamTag(d.ipam)}${personTag(d.person)}${entHostTags(d.host)}${tiTags(d.threat_intel)}<span class="text-muted fs-08">${esc(d.entity_field)}</span></div>
        <div class="ov-tiles ent-tiles">${tiles}</div>
        <div class="ent-block"><h4>${esc(t('ent_trend'))}</h4>${recorded ? '<div class="ent-chart-box" id="ent-chart-box"></div>' : `<p class="text-muted fs-085">${esc(t('ent_trend_empty'))}</p>`}
            ${recorded ? `<details class="ov-table"><summary>${esc(t('ov_as_table'))}</summary><div class="table-wrap ent-scroll"><table class="sec-table"><thead><tr><th>${esc(t('ov_day'))}</th><th>${esc(t('risk_th_score'))}</th></tr></thead>
                <tbody>${d.trend.slice().reverse().map(p => `<tr><td>${esc(p.day)}</td><td>${p.score == null ? esc(t('ent_no_record')) : esc(entNum(p.score))}</td></tr>`).join('')}</tbody></table></div></details>` : ''}</div>
        <div class="ent-block"><h4>${esc(t('ent_why'))}</h4><ul class="ent-why">${parts}</ul></div>
        ${entVulns(d.host)}
        ${entLogins(t('ent_sources'), d.login_sources, 'source')}${entLogins(t('ent_accounts'), d.login_accounts, 'account')}
        <div class="ent-block"><h4>${esc(t('ent_timeline'))}</h4>${d.events.length ? `<div class="case-timeline ent-timeline">${d.events.map(entEvent).join('')}</div>${more}` : `<p class="text-muted fs-085">${esc(t('ent_nothing').replace('{n}', d.days))}</p>`}</div>
        <div class="sec-ai-btns"><button type="button" class="btn-secondary sec-ai-close" data-act="entClose">${icon('close', 16)} ${esc(t('btn_close'))}</button>
            ${d.incidents ? `<button type="button" class="btn-secondary" data-act="entIncidents">${icon('log', 16)} ${esc(t('risk_btn_incidents'))}</button>` : ''}
            ${blkButton(d.entity, d.external)}
            ${/^https?:\/\//.test(d.graylog_url || '') ? `<a class="btn-secondary" href="${esc(d.graylog_url)}" target="_blank" rel="noopener noreferrer" title="${esc(d.graylog_query)}">${icon('search', 16)} ${esc(t('sec_open_graylog'))}</a>` : ''}</div>`;
    entDrawChart();
    if (!_ent.watch && window.ResizeObserver) {
        let tmr = null;
        _ent.watch = new ResizeObserver(() => { clearTimeout(tmr); tmr = setTimeout(entDrawChart, 120); });
        _ent.watch.observe(el);
    }
}

function entClose() { document.getElementById('sec-entity-modal').style.display = 'none'; }

function entIncidents() {
    const e = _ent.data && _ent.data.entity;
    entClose();
    if (e) riskShowIncidents(e, '90');
}

// one incident of the timeline: its analysis window when AI analysis is on, else the list showing it
async function entIncident(id) {
    const d = await fetchJSON(`${API}/security/incidents/${encodeURIComponent(id)}`);
    if (!d || d.error) { secMsg(d && d.error, 'err'); return; }
    entClose();
    _sec.rows[d.id] = d;
    if (_sec.data && _sec.data.ai && _sec.data.ai.analysis_enabled) secOpenAi(d.id);
    else riskShowIncidents(d.entity, '90');
}

function entCase(id) { entClose(); secTab('cases'); caseOpen(id); }
