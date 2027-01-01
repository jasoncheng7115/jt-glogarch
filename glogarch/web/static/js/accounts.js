/* jt-glogarch — System Settings: two-step sign-in of all accounts (added 1.69). Setting it up for the own
   account is a page of its own (/two-step, templates/two_step.html). */
'use strict';

async function loadTwoStep() {
    const el = document.getElementById('settings-two-step');
    if (el) _tsRender(await fetchJSON(`${API}/two-step`));
}

function _tsRender(d) {
    const el = document.getElementById('settings-two-step');
    if (!d || !d.accounts) { el.innerHTML = `<div class="pk-err">${esc((d && d.error) || t('load_failed'))}</div>`; return; }
    const rows = d.accounts.map(a => `<tr><td class="ts-name">${esc(a.account)}</td><td class="nowrap">${esc(formatDT(a.created_at))}</td>
        <td class="nowrap">${esc(formatDT(a.used_at))}</td><td class="num">${esc(String(a.recovery_left))}</td>
        <td class="ts-act">${a.account === d.me ? '' : `<button class="btn-danger btn-sm" data-act="resetTwoStep" data-arg="${esc(a.account)}">${icon('close', 14)} ${esc(t('ts_adm_reset'))}</button>`}</td></tr>`).join('');
    el.innerHTML = `<div class="ts-mine"><span class="${d.me_on ? 'ts-is-on' : 'ts-is-off'}">${icon(d.me_on ? 'check' : 'warning', 16)} ${esc(t(d.me_on ? 'ts_adm_mine_on' : 'ts_adm_mine_off'))}</span>
            <a class="btn-${d.me_on ? 'secondary' : 'primary'}" href="/two-step">${icon('lock', 15)} ${esc(t('ts_adm_mine_btn'))}</a></div>
        <div class="form-group"><label class="u065"><input type="checkbox" id="ts-required" ${d.required ? 'checked' : ''} ${d.required || d.me_on ? '' : 'disabled'} data-act-change="requireTwoStep"> ${esc(t('ts_adm_required'))}</label>
            <div class="text-muted fs-08 ipam-hint">${esc(t('ts_adm_required_hint'))}</div></div>
        ${rows ? `<div class="table-wrap"><table class="sec-table"><thead><tr><th>${esc(t('ts_account'))}</th><th>${esc(t('ts_since'))}</th><th>${esc(t('ts_used'))}</th><th class="num">${esc(t('ts_left'))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
            : `<div class="text-muted fs-085">${esc(t('ts_adm_none'))}</div>`}
        <span id="settings-ts-result"></span>`;
}

async function _tsPost(path, body) {
    const r = await fetchJSON(`${API}/two-step/${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    if (r && r.accounts) _tsRender(r); else await loadTwoStep();
    _setResult('settings-ts-result', !(r && r.error), (r && r.error) || t('settings_saved'));
}

// the box shows what is in force: it goes back until the answer is there, and on Cancel
function requireTwoStep() {
    const box = document.getElementById('ts-required'), on = box.checked;
    if (!on) return _tsPost('required', {required: false});
    box.checked = false;
    showConfirm(`${icon('lock')} ${esc(t('ts_adm_required'))}`, esc(t('ts_adm_require_msg')), () => _tsPost('required', {required: true}));
}

function resetTwoStep(account) {
    showConfirm(`${icon('warning')} ${esc(t('ts_title'))}`, esc(t('ts_adm_reset_msg')).replace('{account}', () => `<b>${esc(account)}</b>`),
        () => _tsPost('reset', {account}));
}
