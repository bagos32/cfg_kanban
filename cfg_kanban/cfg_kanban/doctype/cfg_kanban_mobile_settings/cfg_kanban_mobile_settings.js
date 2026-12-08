frappe.ui.form.on('CFG Kanban Mobile Settings',{
 refresh(frm){frm.add_custom_button(__('Check Task Notification Runtime'),async()=>{
  const r=await frappe.call({method:'cfg_kanban.services.mobile_notifications.inspect_runtime'});
  frappe.msgprint({title:__('Task Notification Runtime'),message:'<pre>'+frappe.utils.escape_html(JSON.stringify(r.message,null,2))+'</pre>'});
 });}
});
