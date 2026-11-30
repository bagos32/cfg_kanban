/* Map-free office comparison. Provider data stays in this component's live memory only. */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.cfg_google_route_preview = api;
})(typeof window !== 'undefined' ? window : globalThis, function (root) {
  const EVENT = 'cfg_google_route_preview', PAGE = 'kanban-google-preview';
  const tr = value => root.__ ? root.__(value) : value;
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const rpc = async (method, args) => (await root.frappe.call({
    method: 'cfg_kanban.services.google_route_preview.' + method, args,
  })).message;
  const clock = (value, timezone) => {
    try { return new Intl.DateTimeFormat('en-GB', { timeZone: timezone, dateStyle: 'medium',
      timeStyle: 'short', hourCycle: 'h23' }).format(new Date(value)) + ' · ' + timezone; }
    catch (_) { return tr('Invalid estimate'); }
  };
  const notice = (url, label) => /^https:\/\/[^\s<>"']+$/.test(url || '')
    ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${tr(label)}</a>` : '';
  function render(data, preview, busy, error, retry) {
    const button = (action, label, enabled = true) => `<button type="button" class="btn btn-default btn-sm mr-2 mb-2" data-google-preview="${action}"${busy || !enabled ? ' disabled' : ''}>${tr(label)}</button>`;
    const active = data.history?.some(row => ['Queued', 'Running'].includes(row.status));
    const labels = new Map((data.original || []).map(row => [row.stop_key, row]));
    const limit = Number.isInteger(data.attempts_limit) && data.attempts_limit > 0 ? esc(data.attempts_limit) : tr('Not configured');
    const notices = [notice(data.terms_url, 'Application Terms'), notice(data.privacy_url, 'Privacy Policy')].filter(Boolean);
    return `<style>@media print{.cfg-google-provider-result{display:none!important}}</style>
      <div class="alert alert-info">${tr('Google preview only. Your saved Trip, order assignments and LIFO remain unchanged. Google order and estimates are not saved. Closing, hiding or refreshing this page clears the preview.')}</div>
      <h4>${esc(data.trip)} · ${esc(data.company)}</h4>
      ${button('back', 'Back to Delivery Trip')}${button('settings', 'Company Planner Settings')}${button('refresh', 'Refresh Status / Clear Preview')}
      ${button('request', 'Generate Google Preview', data.ready && !active && !retry)}
      ${retry ? button('retry', 'Check / Retry Original Request') : ''}
      <p>${tr('Requests used')}: ${esc(data.attempts_used)} / ${limit} · ${tr('Shipment units per request')}: ${esc(data.shipment_count)}</p>
      ${error ? `<div class="alert alert-warning" role="alert">${esc(error)}</div>` : ''}
      <ul>${[...(data.errors || []), ...(data.warnings || [])].map(value => `<li>${esc(value)}</li>`).join('')}</ul>
      <div class="table-responsive${preview ? ' cfg-google-provider-result' : ''}"><table class="table table-bordered">
      <thead><tr><th>${tr('Saved office order')}</th><th>${tr('Google proposed order')}</th><th>${tr('Google estimated service start')}</th></tr></thead><tbody>
      ${(data.original || []).map((row, index) => {
        const proposed = preview?.proposed[index], target = proposed && labels.get(proposed.stop_key);
        return `<tr><td>${index + 1}. ${esc(row.site_name || row.customer)}<br><small>${esc(row.stop_key)}</small></td><td>${target ? `${index + 1}. ${esc(target.site_name || target.customer)}<br><small>${esc(target.stop_key)}</small>` : '—'}</td><td>${proposed ? esc(clock(proposed.start_time, data.planning_timezone)) : '—'}</td></tr>`;
      }).join('')}</tbody></table>
      ${preview ? `<p>${tr('Google estimated depot return')}: ${esc(clock(preview.end_time, data.planning_timezone))}</p>
        <p>${tr('No live traffic is modelled. No equivalent road baseline or savings claim. This preview expires after five minutes.')}</p>
        <div style="font:500 16px Arial,sans-serif;color:#5e5e5e;white-space:nowrap;margin:10px 0" translate="no">Google Maps</div>` : ''}</div>
      ${notices.length ? `<p>${notices.join(' · ')}</p>` : ''}
      <h5>${tr('Request audit — status only')}</h5>
      ${(data.history || []).map(row => `<div class="border rounded p-2 mb-2"><strong>${esc(row.name)} · ${esc(row.status)}${row.stale ? ' · ' + tr('Stale inputs') : ''}</strong><br>
        ${esc(row.requested_by)} · ${esc(row.requested_on)}<br>${esc(row.message)}
        ${['Queued', 'Running'].includes(row.status) ? `<button type="button" class="btn btn-default btn-sm ml-2" data-google-interrupt="${esc(row.name)}">${tr('Mark Interrupted (after two minutes)')}</button>` : ''}</div>`).join('')}
      <p class="text-muted">${tr('A sent preview cannot be reopened from history. A lost result needs an explicit new paid request. Manual planning and the separate Mock pilot remain available.')}</p>`;
  }

  function mount(wrapper, trip) {
    const owner = root.frappe.session.user;
    let data, preview = null, activeToken = null, originalRequest = null, busy = false, error = '';
    let destroyed = false, epoch = 0, eventEpoch = 0, timer, expiry, polls = 0;
    const visible = () => !root.document?.hidden;
    const valid = () => !destroyed && visible() && root.frappe.session.user === owner
      && (!root.frappe.get_route || (root.frappe.get_route()[0] === PAGE && root.frappe.get_route()[1] === trip));
    const clear = () => { preview = null; eventEpoch++; root.clearTimeout(expiry); };
    const draw = () => { if (!destroyed && data) wrapper.html(render(data, preview, busy, error, Boolean(originalRequest))); };
    async function refresh(keepPreview = false) {
      root.clearTimeout(timer);
      if (!valid()) { clear(); return; }
      if (!keepPreview) clear();
      const ticket = ++epoch;
      try {
        const next = await rpc('get_preview_panel', { trip_name: trip });
        if (!valid() || ticket !== epoch) return;
        data = next;
        if (preview && (preview.input_key !== data.input_key || preview.source_modified !== data.source_modified
            || !data.history.some(row => row.name === preview.preview_name && !row.stale))) clear();
        const active = data.history.find(row => row.requested_by === owner && !row.stale && ['Queued', 'Running'].includes(row.status));
        if (active) activeToken = active.request_token;
        const receipt = originalRequest && data.history.find(row => row.request_token === originalRequest.request_token);
        if (receipt) originalRequest = null;
        draw();
        if ((active || originalRequest || preview) && polls++ < 150) timer = root.setTimeout(() => refresh(true), preview ? 10000 : 2000);
      } catch (_) {
        if (valid() && ticket === epoch) {
          clear(); error = tr('Could not refresh authorised Trip data. Review the server message; no paid request was retried.');
          if (data) draw(); else wrapper.html(`<div role="alert" class="alert alert-danger">${esc(error)}</div>`);
        }
      }
    }
    async function receive(content) {
      if (!valid() || !data || !activeToken || content?.request_token !== activeToken
          || content.trip !== trip || content.company !== data.company || content.requested_by !== owner
          || content.live_trip_acceptance !== false || !Array.isArray(content.proposed)) return;
      const ticket = ++eventEpoch;
      try {
        const fresh = await rpc('get_preview_panel', { trip_name: trip });
        if (!valid() || ticket !== eventEpoch) return;
        data = fresh;
        const receipt = fresh.history.find(row => row.name === content.preview_name && row.requested_by === owner
          && row.status === 'Preview Sent' && !row.stale && row.request_token === activeToken);
        const expected = new Set(fresh.original.map(row => row.stop_key));
        const actual = new Set(content.proposed.map(row => row.stop_key));
        if (!receipt || content.input_key !== fresh.input_key || content.source_modified !== fresh.source_modified
            || content.planning_timezone !== fresh.planning_timezone || content.proposed.length !== expected.size
            || actual.size !== expected.size || [...actual].some(key => !expected.has(key))) { clear(); draw(); return; }
        preview = content; originalRequest = null; error = ''; activeToken = null;
        root.clearTimeout(expiry);
        expiry = root.setTimeout(() => { clear(); error = tr('Preview expired. Request history retains status only.'); draw(); }, 300000);
        draw(); polls = 0; refresh(true);
      } catch (_) {
        clear(); error = tr('Could not recheck Trip access and inputs. The Google result was discarded.'); draw();
      }
    }
    async function sendOriginal() {
      if (!originalRequest || busy || !valid()) return;
      busy = true; error = ''; draw();
      try {
        const receipt = await rpc('request_preview', originalRequest);
        if (!valid()) return;
        originalRequest = null;
        if (!['Queued', 'Running'].includes(receipt.status)) error = tr('Original request is already recorded. Its Google result is not retained.');
      } catch (_) {
        if (valid()) error = tr('Request outcome is unconfirmed. Refresh status or check the original request; do not create a new request yet.');
      } finally { busy = false; if (valid()) { polls = 0; await refresh(true); } }
    }
    async function act(action) {
      if (!valid() || busy) return;
      if (action === 'back') { destroy(); return root.frappe.set_route('Form', 'CFG Kanban Delivery Trip', trip); }
      if (action === 'settings') {
        const settings = data?.settings, company = data?.company;
        if (!company) return;
        destroy();
        return settings ? root.frappe.set_route('Form', 'CFG Kanban Route Planner Settings', settings)
          : root.frappe.new_doc('CFG Kanban Route Planner Settings', { company });
      }
      if (action === 'refresh') { error = ''; polls = 0; return refresh(); }
      if (action === 'retry') return sendOriginal();
      if (action !== 'request' || !data?.ready || originalRequest) return;
      if (!root.frappe.realtime?.socket?.connected) {
        error = tr('Realtime connection is unavailable. Reconnect before starting a paid preview.'); draw(); return;
      }
      busy = true; draw();
      const confirmed = await new Promise(resolve => root.frappe.confirm(
        tr('Request one billable Google preview? The Trip stays unchanged and results cannot be reopened after leaving this page.'),
        () => resolve(true), () => resolve(false)));
      busy = false;
      if (!confirmed || !valid()) { draw(); return; }
      clear();
      try { activeToken = root.crypto.randomUUID().replace(/-/g, ''); }
      catch (_) { error = tr('Secure request identity is unavailable; use a supported HTTPS browser.'); draw(); return; }
      originalRequest = { trip_name: trip, expected_modified: data.source_modified, request_token: activeToken };
      return sendOriginal();
    }
    async function interrupt(name) {
      if (!valid() || busy) return;
      busy = true; draw();
      try { await rpc('mark_interrupted', { preview_name: name }); }
      catch (_) { if (valid()) error = tr('Interruption was not confirmed. Read the server message and refresh status.'); }
      finally { busy = false; if (valid()) await refresh(); }
    }
    const hidden = () => { if (!visible()) { clear(); activeToken = null; draw(); } else refresh(); };
    const beforePrint = () => { clear(); draw(); };
    const routeChanged = () => { if (!valid()) destroy(); };
    function destroy() {
      if (destroyed) return;
      clear(); destroyed = true; epoch++; originalRequest = null; activeToken = null;
      root.clearTimeout(timer); root.frappe.realtime.off(EVENT, receive);
      root.document?.removeEventListener('visibilitychange', hidden);
      root.removeEventListener?.('beforeprint', beforePrint); root.removeEventListener?.('pagehide', destroy);
      root.frappe.router?.off?.('change', routeChanged); wrapper.off('.cfg_google_preview').empty(); data = null;
    }
    wrapper.off('.cfg_google_preview').on('click.cfg_google_preview', '[data-google-preview]', event => act(root.$(event.currentTarget).attr('data-google-preview')))
      .on('click.cfg_google_preview', '[data-google-interrupt]', event => interrupt(root.$(event.currentTarget).attr('data-google-interrupt')));
    root.frappe.realtime.on(EVENT, receive); root.frappe.router?.on?.('change', routeChanged);
    root.document?.addEventListener('visibilitychange', hidden);
    root.addEventListener?.('beforeprint', beforePrint); root.addEventListener?.('pagehide', destroy);
    refresh();
    return { refresh, act, receive, interrupt, destroy };
  }
  return { mount, render };
});
