/* Dispatch Approval is a queue projection of the original Dispatch Plan. */
(function (root) {
 'use strict';
 const SESSION = 'cfg_kanban_operator_session', TYPE = 'Dispatch Approval';
 const authorized = op => Boolean(op && ['Supervisor', 'Development Proxy'].includes(op.kanban_role) && op.permissions?.override);
 function bind(options) {
  const {frappe: f, host, storage} = options, tr = value => typeof __ === 'function' ? __(value) : value;
  const e = value => f.utils.escape_html(String(value ?? '—'));
  let hidden = false, working = false, review = null, epoch = 0, camera = null, rows = [], start = 0, next = null;
  let filters = {type: 'All', priority: 'All', search: ''}, operator = null, rejectedToken = null;
  host.html(`<section class="cfg-action-section cfg-dispatch-section"><div class="cfg-section-head"><div><h2>${tr('Dispatch Approval')}</h2>
   <small>${tr('Review and approve pending Dispatch Plans here. Approval does not load, dispatch or move stock.')}</small></div></div>
   <div class="cfg-dispatch-identity"></div><div class="cfg-dispatch-login"><p>${tr('Identify a Kanban Supervisor with Override permission. Company, dispatch responsibility and native or mirrored Read permissions apply.')}</p>
   <input class="form-control cfg-dispatch-credential" autocomplete="off" placeholder="${tr('Supervisor credential')}">
   <input class="form-control cfg-dispatch-pin" type="password" autocomplete="off" placeholder="${tr('PIN if required')}">
   <button class="btn btn-primary cfg-dispatch-sign-in">${tr('Sign in for Dispatch Approval')}</button>
   <button class="btn btn-default cfg-dispatch-camera">${tr('Scan with Camera')}</button></div>
   <div class="cfg-dispatch-notice" role="status" aria-live="polite"></div><div class="cfg-action-grid cfg-dispatch-rows"></div>
   <div class="cfg-dispatch-paging"><button class="btn btn-default cfg-dispatch-previous">${tr('Previous')}</button>
   <span class="cfg-dispatch-count"></span><button class="btn btn-default cfg-dispatch-next">${tr('Next')}</button></div></section>`);
  const token = () => storage.getItem(SESSION), visible = () => !hidden && options.active() && ['All', TYPE].includes(filters.type);
  const busy = () => Boolean(working || review || camera || host.find('.cfg-dispatch-credential').val() || host.find('.cfg-dispatch-pin').val());
  const notice = value => host.find('.cfg-dispatch-notice').text(value || '');
  const rpc = async (name, args) => (await f.call({method: 'cfg_kanban.services.dispatch_approvals.' + name, args})).message;
  const error = value => options.error(value) || tr('Dispatch Approval failed. Review the message and retry.');
  function stopCamera() { camera?.stop_scan?.(); camera?.dialog?.hide?.(); camera = null; }
  function clearRows() { rows = []; next = null; host.find('.cfg-dispatch-rows').empty(); host.find('.cfg-dispatch-count').text(''); options.onCount(0); }
  function closeReview() { const current = review; review = null; current?.dialog.hide(); options.onIdle(); }
  function reset() {
   epoch++; stopCamera(); closeReview(); working = false; operator = null; rejectedToken = null; clearRows();
   host.find('.cfg-dispatch-identity').text(''); host.find('.cfg-dispatch-login').show();
   host.find('.cfg-dispatch-credential,.cfg-dispatch-pin').val(''); notice('');
  }
  function renderRows() {
   host.find('.cfg-dispatch-rows').html(rows.map(row => `<article class="cfg-action-card signal-dispatch"><header><span class="indicator-pill orange">${e(row.state)}</span><span>${e(row.priority)}</span></header>
    <h3>${e(row.name)}</h3><div class="cfg-signal-type">${e(TYPE)} · ${e(row.company)}</div>
    <p>${e(row.customer_site || row.customer || row.business_label)} · ${e(row.office_delivery_trip || tr('No Office Trip'))}</p>
    <div class="cfg-action-facts"><div><small>${tr('Source')}</small><strong>${e(row.source_warehouse)}</strong></div>
    <div><small>${tr('Destination')}</small><strong>${e(row.destination_warehouse)}</strong></div>
    <div><small>${tr('Required date')}</small><strong>${e(row.required_date)}</strong></div>
    <div><small>${tr('Submitted')}</small><strong>${e(row.submitted_on || row.created_on)}</strong></div></div>
    <small>${e(row.dispatch_responsibility)} · ${e(row.permission_mode)}</small>
    <footer><button class="btn btn-primary cfg-dispatch-review" data-plan="${e(row.name)}">${tr('Review / Approve Plan')}</button></footer></article>`).join('') || `<p class="text-muted">${tr('No readable pending Dispatch Plans on this page. Check Company/responsibility scope and filters; Next may contain more candidates.')}</p>`);
   host.find('.cfg-dispatch-count').text(tr('Approvals shown on this page') + ': ' + rows.length);
   host.find('.cfg-dispatch-previous').prop('disabled', start === 0);
   host.find('.cfg-dispatch-next').prop('disabled', next === null);
   options.onCount(rows.length);
  }
  async function refresh(interactive = false) {
   if (!visible() || busy()) return;
   const savedToken = token();
   if (savedToken && savedToken === rejectedToken && !interactive) return;
   const ticket = ++epoch;
   clearRows();
   if (!savedToken) { operator = null; host.find('.cfg-dispatch-login').show(); notice(tr('Sign in with a Supervisor operator credential to load pending plans.')); return; }
   working = true; options.onBusy();
   try {
    const result = await rpc('list_dispatch_approvals', {operator_session_token: savedToken, start, page_length: 30,
     priority: filters.priority, search: filters.search, interactive: interactive ? 1 : 0});
    if (!visible() || ticket !== epoch || token() !== savedToken) return;
    operator = result.operator; rejectedToken = null; rows = result.rows || []; next = result.next_start ?? null;
    host.find('.cfg-dispatch-login').hide();
    host.find('.cfg-dispatch-identity').text(tr('Supervisor') + ': ' + (operator.employee_name || operator.employee));
    notice(''); renderRows();
   } catch (failure) {
    if (visible() && ticket === epoch && token() === savedToken) {
     operator = null; rejectedToken = savedToken; clearRows(); host.find('.cfg-dispatch-identity').text(''); host.find('.cfg-dispatch-login').show(); notice(error(failure));
    }
   } finally { if (ticket === epoch) { working = false; options.onIdle(); } }
  }
  function reviewHtml(data) {
   const facts = [['Company', data.company], ['State', data.state], ['Customer', data.customer_site || data.customer],
    ['Dispatch Profile', data.dispatch_profile], ['Dispatch point', data.dispatch_point],
    ['Tag policy', data.tag_policy], ['Stock rotation', data.stock_rotation_policy],
    ['Destination policy', data.destination_assignment_policy],
    ['Office Trip', data.office_delivery_trip], ['Sales Order', data.sales_order], ['Source', data.source_warehouse],
    ['Destination', data.destination_warehouse], ['Plan type', data.plan_type], ['Fulfilment', data.fulfilment_mode],
    ['Required date', data.required_date], ['Trip date', data.trip_date], ['Priority', data.priority],
    ['Dispatch responsibility', data.dispatch_responsibility], ['Submitted by Employee', data.submitted_by_operator],
    ['Submitted', data.submitted_on], ['Permission mode', data.permission_mode]];
   return `<p>${tr('Approve the reviewed quantities and business context. This action changes approval only; stock and dispatch actions remain separate.')}</p>
    <div class="cfg-action-facts">${facts.map(([label, value]) => `<div><small>${e(tr(label))}</small><strong>${e(value)}</strong></div>`).join('')}</div>
    <div class="table-responsive"><table class="table table-bordered"><thead><tr>${['Item', 'Customer / Sales Order', 'Batch', 'Requested', 'Stock UOM'].map(label => `<th>${e(tr(label))}</th>`).join('')}</tr></thead><tbody>
    ${(data.lines || []).map(row => `<tr><td>${e(row.item_code)}<br>${e(row.item_name)}${row.cancelled_before_loading ? ' · ' + tr('Cancelled') : ''}</td><td>${e(row.customer_site || row.customer)}<br>${e(row.sales_order)}</td><td>${e(row.batch_no)}</td><td>${e(row.requested_qty)}</td><td>${e(row.stock_uom)}</td></tr>`).join('')}</tbody></table></div>
    <div class="cfg-dispatch-review-message text-danger" role="alert"></div>`;
  }
  async function open(name) {
   if (!visible() || busy()) return;
   const savedToken = token(), ticket = ++epoch; working = true; options.onBusy();
   try {
    const data = await rpc('review_dispatch_approval', {dispatch_plan: name, operator_session_token: savedToken});
    if (!visible() || ticket !== epoch || token() !== savedToken) return;
    const selected = {name, token: savedToken, hash: data.review_hash, event: options.nonce(), dialog: null};
    selected.dialog = new f.ui.Dialog({title: tr('Dispatch Approval') + ' · ' + name,
     fields: [{fieldtype: 'HTML', fieldname: 'review', options: reviewHtml(data)}],
     primary_action_label: data.can_approve ? tr('Approve Plan') : tr('Close'),
     primary_action: () => data.can_approve ? approve() : closeReview()});
    review = selected;
    selected.dialog.$wrapper.one('hidden.bs.modal.cfg_dispatch', () => { if (review === selected) { review = null; options.onIdle(); } });
    selected.dialog.show(); notice('');
   } catch (failure) { if (visible() && ticket === epoch && token() === savedToken) notice(error(failure)); }
   finally { if (ticket === epoch) { working = false; if (!review) options.onIdle(); } }
  }
  async function approve() {
   const selected = review;
   if (!selected || working || !visible()) return;
   if (token() !== selected.token) { reset(); notice(tr('Operator changed. Load and review this plan with the current Supervisor.')); return; }
   const ticket = epoch;
   working = true; options.onBusy(); selected.dialog.get_primary_btn().prop('disabled', true);
   selected.dialog.$wrapper.find('.cfg-dispatch-review-message').text('');
   try {
    const result = await rpc('approve_dispatch_approval', {dispatch_plan: selected.name, review_hash: selected.hash,
     event_token: selected.event, operator_session_token: selected.token});
    if (!visible() || review !== selected || token() !== selected.token) return;
    closeReview(); working = false;
    const receipt = tr(result.already_approved ? 'Plan was already approved' : 'Plan approved') + ': ' + result.name;
    start = 0; await refresh(false); if (visible() && token() === selected.token) notice(receipt);
   } catch (failure) {
    if (visible() && review === selected && token() === selected.token) {
     const message = error(failure); notice(message); selected.dialog.$wrapper.find('.cfg-dispatch-review-message').text(message);
    }
   } finally {
    if (ticket === epoch) {
     working = false;
     if (review === selected) selected.dialog.get_primary_btn().prop('disabled', false);
     options.onIdle();
    }
   }
  }
  async function signIn(value) {
   if (working || review || !visible()) return;
   let credential = String(value || host.find('.cfg-dispatch-credential').val() || '').trim(); if (!credential) return;
   try { credential = new URLSearchParams(new URL(credential).hash.replace(/^#/, '')).get('operator') || credential; } catch (_) {}
   const baseline = token(), ticket = ++epoch; working = true; options.onBusy();
   try {
    const result = (await f.call({method: 'cfg_kanban.api.operator.login_operator', args: {token: credential,
     pin: host.find('.cfg-dispatch-pin').val() || '', station: storage.getItem('cfg_kanban_station') || ''}})).message;
    if (!visible() || ticket !== epoch || token() !== baseline) return;
    if (!authorized(result.operator)) throw new Error(tr('Identify a Supervisor with Override permission.'));
    storage.setItem(SESSION, result.session_token);
    host.find('.cfg-dispatch-credential,.cfg-dispatch-pin').val(''); working = false; start = 0; await refresh(true);
   } catch (failure) { if (visible() && ticket === epoch) notice(error(failure)); }
   finally { if (ticket === epoch) { working = false; options.onIdle(); } }
  }
  function startCamera() {
   if (!visible() || busy()) return;
   if (!f.ui.Scanner) { notice(tr('Camera unavailable; use the Supervisor credential field.')); return; }
   const ticket = epoch; let accepted = false; options.onBusy();
   camera = new f.ui.Scanner({dialog: true, multiple: false, on_scan: data => {
    if (accepted || ticket !== epoch || !visible()) return; accepted = true; stopCamera(); signIn(data.decodedText);
   }});
   camera.dialog?.$wrapper?.one?.('hidden.bs.modal.cfg_dispatch_camera', () => { camera = null; options.onIdle(); });
  }
  host.on('click.cfg_dispatch', '.cfg-dispatch-review', event => open($(event.currentTarget).attr('data-plan')))
   .on('click.cfg_dispatch', '.cfg-dispatch-sign-in', () => signIn())
   .on('click.cfg_dispatch', '.cfg-dispatch-camera', startCamera)
   .on('click.cfg_dispatch', '.cfg-dispatch-next', () => { if (!busy() && next !== null) { start = next; refresh(true); } })
   .on('click.cfg_dispatch', '.cfg-dispatch-previous', () => { if (!busy()) { start = Math.max(0, start - 30); refresh(true); } })
   .on('input.cfg_dispatch', '.cfg-dispatch-credential,.cfg-dispatch-pin', () => { if (busy()) options.onBusy(); else options.onIdle(); })
   .on('keydown.cfg_dispatch', '.cfg-dispatch-credential,.cfg-dispatch-pin', event => {
    if (!['Enter', 'Tab'].includes(event.key) || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey || event.isComposing) return;
    event.preventDefault(); event.stopPropagation(); signIn();
   });
  root.addEventListener?.('storage', event => { if (event.key === SESSION || event.key === null) { reset(); if (visible()) refresh(false); } });
  return {refresh, open, approve, signIn, busy, show() { hidden = false; }, hide() { hidden = true; reset(); },
   setFilters(value) {
    const changed = JSON.stringify(filters) !== JSON.stringify(value); filters = {...value};
    host.toggle(['All', TYPE].includes(filters.type));
    if (changed) {
     if (!['All', TYPE].includes(filters.type)) reset();
     else if (!review) { epoch++; working = false; start = 0; refresh(false); }
    }
   }};
 }
 const api = {bind, authorized, TYPE}; if (typeof module !== 'undefined' && module.exports) module.exports = api;
 root.cfg_supervisor_dispatch_approvals = api;
})(typeof window === 'undefined' ? globalThis : window);
