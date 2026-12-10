frappe.ui.form.on("CFG Kanban Custody Item", {
 refresh(frm) {
  frm.set_query("home_location_card", () => ({filters:{card_type:"Location Card",active:1,company:frm.doc.company}}));
  if (frm.is_new() || !frappe.user.has_role("System Manager")) return;
  frm.add_custom_button(__("Print Item Label"), async () => {
   if(frm.is_dirty())return frappe.msgprint(__("Save or reload the item before printing its saved label."));
   const popup=window.open("about:blank","_blank");
   if(!popup)return frappe.msgprint(__("Allow pop-ups for this site to open the native custody label preview."));
   popup.opener=null;popup.document.body.textContent=__("Preparing saved custody label…");
   try {
    const response = await frappe.call({method:"cfg_kanban.api.custody.print_label",type:"POST",args:{item_name:frm.doc.name}});
    const value=response.message;
    if(!popup.closed)popup.location.replace("/printview?doctype="+encodeURIComponent(value.doctype)+"&name="+encodeURIComponent(value.name)+"&format="+encodeURIComponent(value.print_format)+"&no_letterhead=1");
   }catch(error){popup.close();throw error;}
  }, __("Custody"));
  frm.add_custom_button(__("Replace Compromised QR"), () => {
   if(frm.is_dirty())return frappe.msgprint(__("Save or reload the item before replacing its identity."));
   frappe.prompt([{fieldname:"reason",label:__("Replacement Reason"),fieldtype:"Small Text",reqd:1}],async values=>{
    await frappe.call({method:"cfg_kanban.api.custody.replace_identity",type:"POST",args:{item_name:frm.doc.name,reason:values.reason}});
    await frm.reload_doc();frappe.msgprint(__("Identity replaced. Reprint the label; the old QR no longer resolves this item. Custody history was preserved."));
   },__("Replace Custody Identity"),__("Replace and Audit"));
  }, __("Custody"));
 }
});
