frappe.ui.form.on('CFG Kanban Permission Bridge', {
 setup(frm) { frm.set_query('execution_user',()=>({filters:{enabled:1,user_type:'System User'}})); },
 refresh(frm) {
  if(frm.is_new())return;
  frm.add_custom_button(__('Check Mirrored Permissions'),()=>frappe.prompt([
   {fieldname:'operator_profile',label:__('Operator Profile'),fieldtype:'Link',options:'CFG Kanban Operator Profile',reqd:1},
   {fieldname:'target_doctype',label:__('Target DocType'),fieldtype:'Link',options:'DocType',reqd:1},
   {fieldname:'workstation',label:__('Workstation scope, if assigned'),fieldtype:'Link',options:'Workstation'},
   {fieldname:'operation',label:__('Operation scope, if assigned'),fieldtype:'Link',options:'Operation'},
   {fieldname:'responsibility',label:__('Responsibility scope, if assigned'),fieldtype:'Link',options:'CFG Kanban Responsibility'},
  ],async values=>{
   const result=(await frappe.call({method:'cfg_kanban.api.permission_bridge.inspect_permissions',args:{...values,company:frm.doc.company}})).message;
   const e=frappe.utils.escape_html;
   const permissions=Object.entries(result.permissions).map(([k,v])=>`<tr><td>${e(k)}</td><td>${v?__('Allowed'):__('Denied')}</td></tr>`).join('');
   frappe.msgprint({title:__('Mirrored ERP Permission Preview'),message:`<p>${e(result.message)}</p><p><b>${__('Roles')}:</b> ${e(result.roles.join(', ')||__('No matching assignments'))}</p><p>${__('Generic target supported')}: ${result.generic_target_supported?__('Yes'):__('Dedicated integration required')}</p><p>${__('Driver Route integration supported')}: ${result.driver_route_supported?__('Yes'):__('No')}</p><table class="table table-bordered"><tbody>${permissions}</tbody></table><p><b>${__('Readable fields')}:</b> ${e(result.readable_fields.join(', '))}</p><p><b>${__('Writable fields')}:</b> ${e(result.writable_fields.join(', '))}</p>`});
  },__('Check Mirrored Permissions'),__('Inspect')));
 }
});
