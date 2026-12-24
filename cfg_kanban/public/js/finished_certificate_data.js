/* Read-only inherited manufacturing data; all labels/values are escaped. */
(function(root){
 "use strict";
 function html(data,escape){
  if(!data || (!data.expiry_date && !(data.fields || []).length))return "";
  const e=value=>escape(String(value ?? ""));
  const fields=(data.fields || []).map(field=>{
   const value=field.value_scope === "Per Report" ? (field.reports || []).map(row=>`${e(row.value)} (${e(row.certificate_progress || row.certificate_process_run)})`).join("; ") : e(field.value);
   return `<tr><td>${e(field.label || field.field_key)}</td><td>${value}${field.value_scope === "Per Report" ? "<br><small>Source report provenance; not allocated finished serials</small>" : ""}</td></tr>`;
  }).join("");
  return `<div class="cfg-finished-certificate-data"><strong>Inherited manufacturing data${data.status ? " · "+e(data.status) : ""}</strong>${data.expiry_date ? `<p><strong>Expiry: ${e(data.expiry_date)}</strong></p>` : ""}<table class="table table-bordered"><tbody>${fields}</tbody></table></div>`;
 }
 async function nativeDialog(args){
  const response=await frappe.call({method:"cfg_kanban.services.finished_certificate_data.get_finished_output_data",args,freeze:true});
  const e=frappe.utils.escape_html;
  const rows=response.message || [];
  frappe.msgprint({title:__("Finished Output Data"),wide:true,message:rows.length ? rows.map(row=>`<p><strong>${e(row.tag)} · ${e(row.qty)} ${e(row.stock_uom)} · ${e(row.status)}</strong><br>${e(row.declaration)} · ${e(row.stock_entry || "Pending ERP")} · ${e(row.source_progress)}</p>${html({...row,status:row.status === "Posted" ? "ERP Posted" : row.status},e)}`).join("<hr>") : __("No inherited finished-output data for this document.")});
 }
 function fromSnapshot(payload,expiry_date,escape){
  if(!payload)return "";
  try{return html({...JSON.parse(payload),expiry_date},escape);}
  catch(_){return "<p>Inherited data needs supervisor review.</p>";}
 }
 const api={html,nativeDialog,fromSnapshot};
 if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.cfg_finished_certificate_data=api;
})(typeof window === "undefined" ? globalThis : window);
