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
 function stockActivityHTML(data,escape,translate=value=>value,compact=false){
  if(!data)return "";
  const e=value=>escape(String(value ?? "")),t=value=>e(translate(value));
  const number=(value,uom)=>value==null?t("Unavailable"):e(value)+" "+e(uom);
  const erp=row=>row?`${e(row.name)} · ${e(row.purpose || "")} · ${t(row.docstatus===1?"Submitted":row.docstatus===2?"Cancelled":"Draft")}${row.work_order?" · "+e(row.work_order):""}`:"";
  const records=rows=>(compact?[...(rows || [])].sort((a,b)=>(a.kind==="Material Run claim")-(b.kind==="Material Run claim")).slice(0,4):(rows || [])).map(row=>{
   const qty=row.kind==="Material Run claim"?`${t("Used")}: ${e(row.used_qty ?? "—")} · ${t("Unused hold")}: ${e(row.remaining_qty ?? "—")}`:
    row.kind==="Posted tag movement"?`${t("Stock change")}: ${e(row.quantity_delta ?? "—")} · ${t("Reservation change")}: ${e(row.reservation_delta ?? "—")}`:
    e(row.good_qty ?? row.qty ?? "—")+(row.released_qty?` · ${t("Released")}: ${e(row.released_qty)}`:"");
   const run=row.run,trace=row.trace,refs=[row.work_order,row.material_run,row.material_trace,row.source_code,row.source_declaration,
    row.bound_stock_entry,row.stock_entry,row.source_progress,row.reference_doctype,row.reference_name,
    run?.name,run?.status,run?.repack_stock_entry,trace?.name,trace?.status,trace?.stock_entry].filter(Boolean);
   const sources=(run?.sources || []).map(source=>{
    const balance=source.balance;
    return `<div>${t("Run input")}: ${e(source.source_code)} · ${e(source.status)} · ${t("Claim")}: ${e(Number(source.qty || 0)-Number(source.released_qty || 0))}
     ${source.source_declaration?" · "+e(source.source_declaration):""}${source.bound_stock_entry?" · "+e(source.bound_stock_entry):""}
     ${balance?` · ${t(balance.current_qty==null?"Unposted declaration":"Source posted stock")}: ${e(balance.current_qty ?? balance.qty ?? "—")} · ${t("Source reserved")}: ${e(balance.reserved_qty ?? "—")} · ${t("Free after Material Run / declaration claims")}: ${e(balance.free_qty ?? "—")}`:""}</div>`;
   }).join("");
   return `<tr><td>${t(row.kind)}<br><small>${e(row.name)} ${e(row.event_type || "")}</small></td><td>${qty}</td><td>${e(row.status || row.posting_datetime || "—")}</td><td>${e([...new Set(refs)].join(" · "))}<br>${erp(row.erp || run?.erp || trace?.erp)}${sources}${run?.sources_limited?`<small>${t("Run input list is limited.")}</small>`:""}</td></tr>`;
  }).join("");
  return `<section class="cfg-stock-activity mt-3"><h5>${t("Stock Balance and Linked Transactions")}</h5>
   ${(data.notices || []).map(message=>`<p class="text-warning">${e(translate(message))}</p>`).join("")}
   ${(data.items || []).map(item=>`<article class="border rounded p-2 mb-2"><strong>${e(item.code)} · ${e(item.item_code)} · ${e(item.warehouse)}</strong>
    <div class="row mt-2"><div class="col-sm-4">${t("Posted tag stock")}: <strong>${number(item.posted_qty,item.stock_uom)}</strong></div><div class="col-sm-4">${t("Reserved tag quantity")}: <strong>${number(item.reserved_qty,item.stock_uom)}</strong></div><div class="col-sm-4">${t("Material Run hold")}: <strong>${number(item.material_held,item.stock_uom)}</strong></div></div>
    <p>${t("Free after quantity holds")}: <strong>${number(item.free_qty,item.stock_uom)}</strong> · ${t("Pending certified output")}: <strong>${number(item.pending_output_qty,item.stock_uom)}</strong>
    ${item.pending_declared_qty!=null?`<br>${t("Unposted production declaration")}: <strong>${number(item.pending_declared_qty,item.stock_uom)}</strong> · ${t("Claimed for certification")}: <strong>${number(item.pending_claimed_qty,item.stock_uom)}</strong>`:""}</p>
    ${item.blocked?`<p class="text-warning">${t("Stock remains blocked by pending production/certification or its recorded lifecycle/quality state.")}</p>`:""}
    ${item.records?.length?`<div class="table-responsive"><table class="table table-sm"><thead><tr><th>${t("Record")}</th><th>${t("Quantity")}</th><th>${t("State / time")}</th><th>${t("Linked production / ERP records")}</th></tr></thead><tbody>${records(item.records)}</tbody></table></div>`:""}
    ${item.restricted?`<p class="text-warning">${t("Some balances or linked records require Read permission for this Company.")}</p>`:""}</article>`).join("") || `<p class="text-muted">${t("No current stock or pending declaration for this physical identity.")}</p>`}
   <small class="text-muted">${t("Read-only at scan time. Pending quantities are not ERP stock. Quality and posting gates still apply. Rescan to refresh.")}${compact?" "+t("Recent linked records are shown; inspect the tag in Logistics for more history."):""}</small>
   ${data.truncated?`<p class="text-warning">${t("History is limited. Inspect an individual stock identity or its authorized records for the full history.")}</p>`:""}</section>`;
 }
 function certificateInputsHTML(context,escape,translate=value=>value){
  const e=value=>escape(String(value ?? "")),t=value=>e(translate(value));
  const run=context?.run,rows=context?.input_rows || [];
  if(!run)return "";
  const left=Math.max(0,Number(run.selected_qty || 0)-Number(run.good_qty || 0)-Number(run.reject_qty || 0));
  return `<div class="cfg-certificate-source-balance"><strong>${t("Confirmed certification inputs")}</strong><p>${t("Selected")}: ${e(run.selected_qty || 0)} · ${t("Reported good / reject")}: ${e(run.good_qty || 0)} / ${e(run.reject_qty || 0)} · ${t("Remaining to report")}: <strong>${e(left)} ${e(run.stock_uom)}</strong></p>
   ${rows.map(row=>`<div>${e(row.source_code)} · ${e(row.source_kind)} · ${e(Number(row.qty || 0)-Number(row.released_qty || 0))} ${e(run.stock_uom)} · ${e(row.status)}${row.source_declaration?" · "+e(row.source_declaration):""}${row.bound_stock_entry?" · "+e(row.bound_stock_entry):""}</div>`).join("")}</div>`;
 }
 async function inspectCertificateScan({dialog,field,scan,inputName,state,frappe,translate=value=>value}){
  const wrapper=dialog.get_field("stock_activity")?.$wrapper;
  const run=state.context?.certificate_process?.run,token=state.session_token;
  if(!wrapper || !run || (!scan && !inputName))return;
  const versions=dialog.cfg_stock_versions ||= {},version=versions[field]=(versions[field] || 0)+1;
  const valid=()=>versions[field]===version && state.session_token===token && state.context?.certificate_process?.run?.name===run.name && state.active_certificate_dialog?.dialog===dialog && dialog.$wrapper.is(":visible");
  if(!valid())return;
  dialog.cfg_stock_views ||= {};
  const render=()=>wrapper.html(certificateInputsHTML(state.context.certificate_process,frappe.utils.escape_html,translate)+
    Object.values(dialog.cfg_stock_views).join(""));
  dialog.cfg_stock_views[field]=`<p class="text-muted">${frappe.utils.escape_html(translate("Reading stock balance and linked records…"))}</p>`;render();
  try{
   const response=await frappe.call({method:"cfg_kanban.services.stock_activity.inspect_certificate_scan",args:{cycle_name:run.kanban_cycle,scan_value:scan,input_name:inputName,operator_session_token:token},error:()=>{}});
   if(!valid())return;
   dialog.cfg_stock_views[field]=stockActivityHTML(response.message,frappe.utils.escape_html,translate,true);render();
  }catch(_){
   if(!valid())return;
   dialog.cfg_stock_views[field]=`<p class="text-warning">${frappe.utils.escape_html(translate("Stock details could not be read. The normal source/output validation still applies; rescan to retry."))}</p>`;render();
  }
 }
 const api={html,nativeDialog,fromSnapshot,certificatesHTML,stockActivityHTML,certificateInputsHTML,inspectCertificateScan};
 if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.cfg_finished_certificate_data=api;
})(typeof window === "undefined" ? globalThis : window);
