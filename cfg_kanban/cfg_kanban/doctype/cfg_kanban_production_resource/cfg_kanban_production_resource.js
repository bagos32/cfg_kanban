frappe.ui.form.on('CFG Kanban Production Resource',{
 refresh(frm){
  if(frm.is_new())return;
  frm.add_custom_button(__('Print Permanent Resource QR'),async()=>{
   const response=await frappe.call({method:'cfg_kanban.services.production_resources.get_resource_label',args:{resource_name:frm.doc.name}}),r=response.message,e=frappe.utils.escape_html;
   const d=new frappe.ui.Dialog({title:__('Permanent Production Resource'),primary_action_label:__('Print Permanent QR'),primary_action(){
    const win=window.open('','_blank');if(!win)return frappe.msgprint(__('Allow this label window to open, then press Print Permanent QR again.'));
    win.opener=null;win.document.write(`<html><head><title>${e(r.resource_name)}</title><style>@page{size:100mm 100mm;margin:5mm}body{font-family:Arial;text-align:center}img{width:55mm;height:55mm}h2{font-size:20pt}p{font-size:9pt;overflow-wrap:anywhere}</style></head><body><h2>${e(r.resource_name)}</h2><img src="${e(r.qr_svg)}" alt="${e(r.payload)}"><p>${e(r.payload)}</p><p>Permanent identity · scan to resolve current contents and QC</p><script>window.onload=()=>window.print();<\/script></body></html>`);win.document.close();
   },fields:[{fieldtype:'HTML',options:`<div style="text-align:center"><h2>${e(r.resource_name)}</h2><img src="${e(r.qr_svg)}" alt="${e(r.payload)}" width="240" height="240"><p>${e(r.payload)}</p><p>${__('Permanent identity; contents and QC are resolved fresh for every occupancy.')}</p></div>`}]});d.show();
  });
 },
 kanban_master(frm){frm.set_value('qc_task_key','');}
});
