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
 function certificatesHTML(data,escape,translate=value=>value){
  if(!data)return "";
  const e=value=>escape(String(value ?? "")),t=value=>e(translate(value));
  const fields=rows=>(rows || []).map(row=>`<tr><th scope="row">${e(row.label || row.key)}</th><td>${e(row.value)}${row.value_scope==="Per Report"?`<br><small class="text-muted">${t("Per-report value; not an allocated ERP serial range")}</small>`:""}</td></tr>`).join("");
  const warning=value=>value?`<p class="text-warning">${e(value)}</p>`:"";
  const records=(data.items || []).map(item=>{
   const certificates=(item.certificates || []).map(row=>`<tr><td><strong>${e(row.certificate_name_snapshot || row.certificate_code_snapshot || row.certificate_type)}</strong><br><small>${e(row.certificate_code_snapshot || row.certificate_type)} · ${t("Revision")} ${e(row.revision_snapshot ?? "—")} · ${e(row.name)}</small></td><td>${e(row.status || "—")}</td><td>${e(row.certified_qty ?? "—")} ${e(row.stock_uom)}</td><td>${e(row.valid_from || "—")}<br>${e(row.valid_until || "—")}</td></tr>`).join("");
   const reports=(item.reports || []).map(report=>{
    const lots=(report.lots || []).map(lot=>`<div class="border rounded p-2 mt-2"><strong>${e(lot.name)}</strong> · ${e(lot.quantity ?? "—")} ${e(item.stock_uom)} · ${e(lot.recorded_on || "")}<table class="table table-sm mb-0"><tbody>${fields(lot.fields)}</tbody></table>${warning(lot.warning)}</div>`).join("");
    return `<div class="cfg-certificate-report mt-3"><strong>${e(report.run)}</strong> · <span class="indicator-pill ${report.pending?"orange":"blue"}">${e(report.status)}</span>${report.run_status?` · ${e(report.run_status)}`:""}${report.stock_entry?` · ${e(report.stock_entry)}`:""}
     ${report.pending?`<p class="text-warning">${t("Physical work recorded. No certified stock is released by this report.")}</p>`:""}
     ${report.source_tag && report.source_tag!==item.handling_unit?`<p class="text-muted">${t("Captured on source stock identity")}: ${e(report.source_tag)}. ${t("Source report boundaries are provenance, not exact serials allocated to this tag.")}</p>`:""}
     <table class="table table-sm"><tbody>${fields(report.fields)}</tbody></table>${warning(report.warning)}${lots}
     ${report.reports_truncated || report.history_limited?`<p class="text-muted">${t("Only recent reports are shown. Full history remains in the authorized Certificate Process records.")}</p>`:""}</div>`;
   }).join("");
   return `<article class="cfg-stock-certificate-tag border rounded p-3 mb-3"><h5>${e(item.tag)}${item.item_code?` · ${e(item.item_code)}`:""}</h5>
    <p>${item.quantity==null?t("Unposted output"):t("Recorded tag quantity")+": "+e(item.quantity)+" "+e(item.stock_uom)} · ${t("Batch")}: ${e(item.batch_no || "—")} · ${t("Certificate Set")}: ${e(item.certificate_set || "—")}</p>
    ${item.tag_held?`<div class="alert alert-warning">${t("Tag held for pending certification. Earlier posted stock remains blocked until all pending contents settle or are physically reconciled.")}</div>`:""}
    ${certificates?`<div class="table-responsive"><table class="table table-sm table-bordered"><thead><tr><th>${t("Issued certificate")}</th><th>${t("Recorded status")}</th><th>${t("Certified quantity")}</th><th>${t("Valid from / until")}</th></tr></thead><tbody>${certificates}</tbody></table></div>`:""}
    ${reports}${item.restricted?`<p class="text-muted">${t("Additional certificate details require Read permission for this Company.")}</p>`:""}
    ${!certificates && !reports && !item.restricted?`<p class="text-muted">${t("No issued certificates or recorded certification reports for this stock identity.")}</p>`:""}</article>`;
  }).join("");
  return `<section class="cfg-stock-certificates mt-3"><h4>${t("Certificate Details")}</h4><p class="text-muted">${t("Read-only information at scan time. Printed expiry and certificate validity are separate. Rescan after settlement to refresh.")}</p>
   ${(data.notices || []).map(value=>warning(translate(value))).join("")}
   ${records || (!data.notices?.length?`<p class="text-muted">${t("No certificate data for the current stock contents. Empty bins do not inherit previous fills.")}</p>`:"")}
   ${data.truncated?`<p class="text-warning">${t("This view is limited. Scan an individual contained Stock Tag or use authorized certificate records for earlier history.")}</p>`:""}</section>`;
 }
 const api={html,nativeDialog,fromSnapshot,certificatesHTML};
 if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.cfg_finished_certificate_data=api;
})(typeof window === "undefined" ? globalThis : window);
