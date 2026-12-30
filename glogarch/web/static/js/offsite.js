/* jt-glogarch — Off-site Copies page (1.65): copies of the archives on a NAS or S3 storage, and the
   restore drill. Settings are read and saved as a whole; the status part is polled while a run goes on. */
'use strict';

const OFS_TABS = ['copies', 'drill'];
const _ofs = {copy: null, drill: null, timer: null};

function ofsTab(name) {
    if (!OFS_TABS.includes(name)) name = 'copies';
    document.querySelectorAll('#ofs-tabs .arch-tab').forEach(b => b.classList.toggle('active', b.dataset.arg === name));
    tabIntoView('#ofs-tabs');
    OFS_TABS.forEach(k => document.getElementById('ofs-pane-' + k).classList.toggle('is-hidden', k !== name));
    history.replaceState(null, '', name === 'copies' ? location.pathname : '#' + name);
}

async function ofsInit() {
    if (!document.getElementById('ofs-tabs')) return;
    window.addEventListener('hashchange', () => ofsTab(location.hash.slice(1)));
    ofsTab(location.hash.slice(1));
    await Promise.all([ofsLoadCopies(), ofsLoadDrill()]);
    _ofsTick();
}

function _ofsErr(id, d) {
    document.getElementById(id).innerHTML = `<div class="card mb15"><span class="pk-err">${esc((d && d.error) || t('load_failed'))}</span></div>`;
}

async function ofsLoadCopies() {
    const d = await fetchJSON(`${API}/offsite`);
    if (!d || !d.config) return _ofsErr('ofs-pane-copies', d);
    _ofs.copy = d;
    _ofsRenderCopies();
}

async function ofsLoadDrill() {
    const d = await fetchJSON(`${API}/restore-drill`);
    if (!d || !d.config) return _ofsErr('ofs-pane-drill', d);
    _ofs.drill = d;
    _ofsRenderDrill();
}

// a run in progress is followed closely; otherwise the page looks now and then for a scheduled one
function _ofsTick() {
    clearTimeout(_ofs.timer);
    const busy = (_ofs.copy && _ofs.copy.status.running) || (_ofs.drill && _ofs.drill.status.running);
    _ofs.timer = setTimeout(async () => {
        if (!document.hidden) {
            const [c, d] = await Promise.all([fetchJSON(`${API}/offsite/status`), fetchJSON(`${API}/restore-drill/status`)]);
            if (c && c.archives !== undefined && _ofs.copy) { _ofs.copy.status = c; _ofsCopyStatus(); }
            if (d && d.drills && _ofs.drill) { _ofs.drill.status = d; _ofsDrillStatus(); }
        }
        _ofsTick();
    }, busy ? 3000 : 30000);
}

// ---------------------------------------------------------------- form helpers

function _ofsChk(id, on, key, hint) {
    return `<div class="form-group"><label class="u065"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}> ${esc(t(key))}</label>`
        + (hint ? `<div class="text-muted fs-08 ipam-hint">${esc(t(hint))}</div>` : '') + '</div>';
}

function _ofsNum(id, val, min, max, key, hint) {
    return `<div class="form-group"><label for="${id}">${esc(t(key))}</label><input type="number" id="${id}" min="${min}" max="${max}" value="${esc(String(val))}">`
        + (hint ? `<div class="text-muted fs-08">${esc(t(hint))}</div>` : '') + '</div>';
}

function _ofsText(id, val, key, ph, hint) {
    return `<div class="form-group"><label for="${id}">${esc(t(key))}</label><input type="text" id="${id}" value="${esc(val || '')}" placeholder="${esc(ph || '')}" maxlength="500" autocomplete="off" spellcheck="false">`
        + (hint ? `<div class="text-muted fs-08">${esc(t(hint))}</div>` : '') + '</div>';
}

function _ofsSelect(id, val, opts, key, change) {
    return `<div class="form-group"><label for="${id}">${esc(t(key))}</label><select id="${id}"${change ? ` data-act-change="${change}"` : ''}>`
        + opts.map(([v, k]) => `<option value="${v}"${v === val ? ' selected' : ''}>${esc(t(k))}</option>`).join('') + '</select></div>';
}

const _ofsV = id => (document.getElementById(id)?.value || '').trim();
const _ofsC = id => !!document.getElementById(id)?.checked;
const _ofsN = (id, dflt) => _ofsV(id) === '' ? dflt : Math.round(Number(_ofsV(id)));

function _ofsPost(path, body) {
    return fetchJSON(`${API}/${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
}

function _ofsFacts(rows) {
    return `<div class="ofs-facts">${rows.map(([k, v, cls]) => `<div class="ofs-fact"><span class="ofs-fact-k">${esc(t(k))}</span><strong class="${cls || ''}">${esc(v)}</strong></div>`).join('')}</div>`;
}

// ---------------------------------------------------------------- copies

function _ofsRenderCopies() {
    const c = _ofs.copy.config;
    document.getElementById('ofs-pane-copies').innerHTML = `<div class="card mb15" id="ofs-copy-status"></div>
      <div class="card mb15"><h3>${icon('settings', 18)} ${esc(t('ofs_settings'))}</h3>
        <p class="text-muted fs-085">${esc(t('ofs_desc'))}</p>
        ${_ofsChk('ofs-enabled', c.enabled, 'ofs_enabled', 'ofs_enabled_hint')}
        ${_ofsSelect('ofs-kind', c.kind, [['path', 'ofs_kind_path'], ['s3', 'ofs_kind_s3']], 'ofs_kind', 'ofsKind')}
        <div id="ofs-k-path">${_ofsText('ofs-path', c.path, 'ofs_path', '/mnt/nas/jt-glogarch', 'ofs_path_hint')}</div>
        <div id="ofs-k-s3">
          ${_ofsText('ofs-s3-endpoint', c.s3_endpoint, 'ofs_s3_endpoint', 'https://s3.example.com:9000')}
          <div class="ipam-grid">
            ${_ofsText('ofs-s3-bucket', c.s3_bucket, 'ofs_s3_bucket', 'graylog-archives')}
            ${_ofsText('ofs-s3-prefix', c.s3_prefix, 'ofs_s3_prefix', '')}
            ${_ofsText('ofs-s3-region', c.s3_region, 'ofs_s3_region', 'us-east-1')}
          </div>
          <div class="ipam-grid">
            ${_ofsText('ofs-s3-access', c.s3_access_key, 'ofs_s3_access', '')}
            <div class="form-group"><label>${esc(t('ofs_s3_secret'))}</label>${_secretField('ofs-s3-secret', c.s3_secret_key)}</div>
          </div>
          <div class="text-muted fs-08 mb15">${esc(t('ofs_s3_hint'))}</div>
          ${_ofsChk('ofs-s3-pathstyle', c.s3_path_style, 'ofs_s3_pathstyle', 'ofs_s3_pathstyle_hint')}
          ${_ofsChk('ofs-s3-verify', c.verify_ssl, 'settings_verify_ssl')}
        </div>
        <div class="ipam-grid">
          ${_ofsNum('ofs-hours', c.check_hours, 1, 24, 'ofs_hours')}
          ${_ofsNum('ofs-mbs', c.max_mb_per_second, 0, 10000, 'ofs_mbs', 'ofs_mbs_hint')}
          ${_ofsNum('ofs-timeout', c.timeout_seconds, 10, 600, 'ipam_timeout')}
        </div>
        <div class="btn-row">
          <button class="btn-primary btn-sm" data-act="ofsSave" data-act-event>${icon('check')} ${esc(t('btn_save'))}</button>
          <button class="btn-secondary btn-sm" data-act="ofsTest" data-act-event>${icon('link')} ${esc(t('btn_test'))}</button>
          <span id="ofs-result"></span>
        </div>
      </div>`;
    ofsKind();
    _ofsCopyStatus();
    initCustomSelects();
}

function ofsKind() {
    const s3 = _ofsV('ofs-kind') === 's3';
    document.getElementById('ofs-k-path').classList.toggle('is-hidden', s3);
    document.getElementById('ofs-k-s3').classList.toggle('is-hidden', !s3);
}

function _ofsCopyStatus() {
    const el = document.getElementById('ofs-copy-status');
    if (!el) return;
    const s = _ofs.copy.status, on = !!s.where, last = s.last, left = s.archives - s.copied;
    const pct = s.archives ? Math.floor(100 * s.copied / s.archives) : 100;
    const state = !on ? ['is-off', 'ofs_st_off'] : s.running ? ['is-on', 'ofs_st_running'] : last && last.problem ? ['is-bad', 'ofs_st_problem']
        : left ? ['is-off', 'ofs_st_behind'] : ['is-on', 'ofs_st_ok'];
    const facts = [['ofs_f_copied', `${formatNumber(s.copied)} / ${formatNumber(s.archives)} · ${pct}%`],
        ['ofs_f_size', `${formatBytes(s.copied_bytes || 0)} / ${formatBytes(s.bytes || 0)}`],
        ['ofs_f_last', s.last_copied_at ? formatDT(s.last_copied_at) : '-'],
        ['ofs_f_run', last && last.ran_at ? formatDT(last.ran_at) : '-']];
    if (left && s.oldest_pending) facts.push(['ofs_f_oldest', formatDT(s.oldest_pending)]);
    const probs = (s.problems || []).map(p => `<tr><td class="ofs-file" title="${esc(p.file_path)}">${esc(p.name)}</td><td>${esc(jobNote(p.error))}</td>
        <td class="num">${formatNumber(p.attempts)}</td><td class="u-nowrap">${formatDT2(p.tried_at)}</td></tr>`).join('');
    el.innerHTML = `<div class="al-bar"><div class="al-bar-left"><h3 class="ofs-h">${icon('archive', 18)} ${esc(t('ofs_status'))}</h3>
          <span class="sec-pill ${state[0]}"><span class="sec-pill-dot"></span>${esc(t(state[1]))}</span>${on ? `<code class="ofs-where">${esc(s.where)}</code>` : ''}</div>
        <div class="al-bar-right"><button class="btn-primary btn-sm" data-act="ofsRun" data-act-event ${on && !s.running ? '' : 'disabled'} title="${esc(t(on ? 'ofs_run_tip' : 'ofs_run_off'))}">${icon('play')} ${esc(t('ofs_run'))}</button></div></div>
      ${on ? _ofsFacts(facts) + `<div class="progress-bar ofs-bar"><div class="progress-fill" data-style="width:${pct}%"></div></div>` : `<p class="text-muted">${esc(t('ofs_off_text'))}</p>`}
      ${on && last && last.problem ? `<p class="pk-err">${esc(jobNote(last.problem))}</p>` : ''}
      ${on && probs ? `<h4 class="ofs-probs">${esc(t('ofs_problems'))}</h4><div class="table-wrap"><table class="sec-table"><thead><tr><th>${esc(t('ofs_th_file'))}</th><th>${esc(t('ofs_th_reason'))}</th><th class="num">${esc(t('ofs_th_tries'))}</th><th>${esc(t('ofs_th_tried'))}</th></tr></thead><tbody>${probs}</tbody></table></div>` : ''}
      <span id="ofs-run-result"></span>`;
}

function _ofsCopyBody() {
    return {
        enabled: _ofsC('ofs-enabled'), kind: _ofsV('ofs-kind'), path: _ofsV('ofs-path'), s3_endpoint: _ofsV('ofs-s3-endpoint'),
        s3_bucket: _ofsV('ofs-s3-bucket'), s3_prefix: _ofsV('ofs-s3-prefix'), s3_region: _ofsV('ofs-s3-region'),
        s3_access_key: _ofsV('ofs-s3-access'), s3_secret_key: _ofsV('ofs-s3-secret'), s3_path_style: _ofsC('ofs-s3-pathstyle'),
        verify_ssl: _ofsC('ofs-s3-verify'), check_hours: _ofsN('ofs-hours', 1), max_mb_per_second: _ofsN('ofs-mbs', 0),
        timeout_seconds: _ofsN('ofs-timeout', 60),
    };
}

function ofsTest(ev) {
    return withButton(ev, async () => {
        const r = await _ofsPost('offsite/test', _ofsCopyBody());
        _setResult('ofs-result', !!r.ok, r.ok ? t('ofs_test_ok') : (r.error || t('test_failed')));
    });
}

function ofsSave(ev) {
    return withButton(ev, () => _ofsSave(_ofsCopyBody()));
}

async function _ofsSave(body) {
    const r = await _ofsPost('offsite/config', body);
    if (r.other_site) {
        _setResult('ofs-result', false, r.error);
        return showConfirm(t('ofs_adopt_title'), t('ofs_adopt_text'), () => _ofsSave({...body, adopt: true}));
    }
    if (r.error) return _setResult('ofs-result', false, r.error);
    await Promise.all([ofsLoadCopies(), ofsLoadDrill()]);      // the drill page says whether copies are on
    _setResult('ofs-result', true, t('settings_saved'));
    _ofsTick();
}

function ofsRun(ev) {
    return withButton(ev, async () => {
        const r = await _ofsPost('offsite/run');
        if (!r.error) { _ofs.copy.status.running = true; _ofsCopyStatus(); _ofsTick(); }
        _setResult('ofs-run-result', !r.error, r.error || t(r.started ? 'ofs_started' : 'ofs_busy'));
    });
}

// ---------------------------------------------------------------- restore drill

function _ofsRenderDrill() {
    const c = _ofs.drill.config;
    document.getElementById('ofs-pane-drill').innerHTML = `<div class="card mb15" id="drl-status"></div>
      <div class="card mb15"><h3>${icon('settings', 18)} ${esc(t('drl_settings'))}</h3>
        <p class="text-muted fs-085">${esc(t('drl_desc'))}</p>
        ${_ofsChk('drl-enabled', c.enabled, 'drl_enabled', 'drl_enabled_hint')}
        <div class="ipam-grid">
          ${_ofsNum('drl-days', c.interval_days, 1, 365, 'drl_days')}
          ${_ofsNum('drl-hour', c.hour, 0, 23, 'drl_hour', 'drl_hour_hint')}
          ${_ofsNum('drl-max', c.max_messages, 100, 1000000, 'drl_max', 'drl_max_hint')}
        </div>
        ${_ofsSelect('drl-source', c.source, [['local', 'drl_src_local'], ['offsite', 'drl_src_offsite']], 'drl_source')}
        ${_ofs.drill.offsite_ready ? '' : `<div class="text-muted fs-08 mb15">${esc(t('drl_src_hint'))}</div>`}
        <div class="ipam-uses"><div class="ipam-uses-title">${esc(t('drl_target'))}</div>
          <div class="text-muted fs-08 mb15">${esc(t('drl_target_hint'))}</div>
          ${_ofsText('drl-url', c.target_url, 'drl_url', 'https://opensearch.example.com:9200')}
          <div class="ipam-grid">
            ${_ofsText('drl-user', c.target_username, 'drl_user', '')}
            <div class="form-group"><label>${esc(t('drl_pass'))}</label>${_secretField('drl-pass', c.target_password)}</div>
          </div>
          ${_ofsChk('drl-verify', c.verify_ssl, 'settings_verify_ssl')}
        </div>
        <div class="btn-row">
          <button class="btn-primary btn-sm" data-act="drlSave" data-act-event>${icon('check')} ${esc(t('btn_save'))}</button>
          <span id="drl-result"></span>
        </div>
      </div>`;
    _ofsDrillStatus();
    initCustomSelects();
}

const _DRL_PILL = {passed: ['is-on', 'drl_passed'], failed: ['is-bad', 'drl_failed'], error: ['is-warn', 'drl_error']};

function _drlPill(st) {
    const [cls, key] = _DRL_PILL[st] || ['is-off', ''];
    return `<span class="sec-pill ${cls}"><span class="sec-pill-dot"></span>${esc(key ? t(key) : st)}</span>`;
}

function _ofsDrillStatus() {
    const el = document.getElementById('drl-status');
    if (!el) return;
    const s = _ofs.drill.status, c = _ofs.drill.config, rows = s.drills || [];
    const next = c.enabled ? (s.next_after ? t('drl_next').replace('{t}', formatDT(s.next_after)) : t('drl_next_first')) : t('drl_not_scheduled');
    const body = rows.map(d => `<tr><td class="u-nowrap">${formatDT2(d.started_at)}</td><td class="u-nowrap">${_drlPill(d.status)}</td>
        <td class="ofs-file" title="${esc(d.file_path)}">${esc(d.name || '-')}<div class="text-muted fs-08">${esc([d.server_name, d.stream_name, t(d.source === 'offsite' ? 'drl_src_offsite' : 'drl_src_local')].filter(Boolean).join(' · '))}</div>
          ${d.status === 'passed' ? '' : `<div class="pk-err fs-085">${esc(jobNote(d.error))}</div>`}</td>
        <td class="num u-nowrap">${formatNumber(d.indexed)} / ${formatNumber(d.expected)}</td><td class="num">${formatNumber(d.sampled)}</td>
        <td class="num u-nowrap">${esc(formatDuration(d.seconds))}</td><td class="u-nowrap">${esc(d.started_by === 'scheduled' ? t('job_scheduled') : d.started_by)}</td></tr>`).join('');
    const heads = [['drl_th_when'], ['drl_th_result'], ['ofs_th_file'], ['drl_th_records', 1], ['drl_th_sampled', 1], ['drl_th_seconds', 1], ['drl_th_by']];
    el.innerHTML = `<div class="al-bar"><div class="al-bar-left"><h3 class="ofs-h">${icon('check', 18)} ${esc(t('drl_history'))}</h3>
          ${s.running ? `<span class="sec-pill is-on"><span class="sec-pill-dot"></span>${esc(t('drl_running'))}</span>` : `<span class="text-muted fs-085">${esc(next)}</span>`}</div>
        <div class="al-bar-right">
          ${rows.length ? `<a class="btn-sm btn-secondary ofs-csv" href="${API}/restore-drill/export.csv">${icon('download')} ${esc(t('drl_csv'))}</a>` : ''}
          <button class="btn-primary btn-sm" data-act="drlRun" data-act-event ${s.running ? 'disabled' : ''} title="${esc(t('drl_run_tip'))}">${icon('play')} ${esc(t('drl_run'))}</button></div></div>
      ${body ? `<div class="table-wrap ofs-tbl"><table class="sec-table"><thead><tr>${heads.map(([k, n]) => `<th${n ? ' class="num"' : ''}>${esc(t(k))}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`
        : `<p class="text-muted">${esc(t('drl_none'))}</p>`}
      <span id="drl-run-result"></span>`;
}

function drlSave(ev) {
    return withButton(ev, async () => {
        const r = await _ofsPost('restore-drill/config', {
            enabled: _ofsC('drl-enabled'), interval_days: _ofsN('drl-days', 30), hour: _ofsN('drl-hour', 5), max_messages: _ofsN('drl-max', 200000),
            source: _ofsV('drl-source'), target_url: _ofsV('drl-url'), target_username: _ofsV('drl-user'), target_password: _ofsV('drl-pass'),
            verify_ssl: _ofsC('drl-verify')});
        if (r.error) return _setResult('drl-result', false, r.error);
        await ofsLoadDrill();
        _setResult('drl-result', true, t('settings_saved'));
    });
}

function drlRun() {
    showConfirm(t('drl_run'), t('drl_run_text'), async () => {
        const r = await _ofsPost('restore-drill/run');
        if (!r.error) { _ofs.drill.status.running = true; _ofsDrillStatus(); _ofsTick(); }
        _setResult('drl-run-result', !r.error, r.error || t(r.started ? 'drl_started' : 'drl_busy'));
    });
}

document.addEventListener('DOMContentLoaded', ofsInit);
document.addEventListener('langchange', () => {
    if (!document.getElementById('ofs-tabs')) return;
    if (_ofs.copy) _ofsRenderCopies();
    if (_ofs.drill) _ofsRenderDrill();
});
