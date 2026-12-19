frappe.ui.form.on("CFG Process Certificate Type", {
    refresh(frm) {
        if (frm.doc.docstatus !== 1 || !frm.doc.active || !frm.doc.capture_fields?.length || !frm.perm?.some(row=>row.write)) return;
        frm.add_custom_button(__("Certificate Data QR Labels"), () => {
            const rows = frm.doc.capture_fields;
            const dialog = new frappe.ui.Dialog({title:__("Certificate Data QR Labels"),fields:[
                {fieldtype:"HTML",options:__("Enter sample or production values. Blank optional fields are omitted. Preview the exact payload before printing; this does not record certificate work.")},
                ...rows.map(f=>({fieldname:f.field_key,label:__(f.label),fieldtype:f.data_type === "Integer" ? "Int" : f.data_type,default:f.default_value ?? undefined})),
                {fieldname:"delimiter",label:__("Include && separators"),fieldtype:"Check"},
                {fieldname:"preview",fieldtype:"HTML"},
                {fieldname:"payload",label:__("QR Payload — select and copy"),fieldtype:"Small Text",read_only:1},
            ],primary_action_label:__("Validate / Preview"),primary_action:async values=>{
                const data = Object.fromEntries(rows.map(f=>[f.field_key,values[f.field_key]]).filter(([,v])=>v !== undefined && v !== null && v !== ""));
                const response = await frappe.call({method:"cfg_kanban.services.certificate_data.label_preview",args:{certificate_type:frm.doc.name,values:JSON.stringify(data),delimiter:values.delimiter}});
                const result=response.message, e=frappe.utils.escape_html;
                await dialog.set_value("payload",result.payload);
                dialog.get_field("preview").$wrapper.html(`<img alt="${e(__("Certificate data QR"))}" src="${e(result.svg)}" style="width:220px;height:220px"><pre>${e(JSON.stringify(result.values,null,2))}</pre>`);
                dialog.set_secondary_action_label(__("Print This Label"));
                dialog.set_secondary_action(()=>{
                    const popup=window.open("","_blank");
                    if(!popup)return frappe.msgprint(__("Allow popups to print labels."));
                    popup.document.write(`<html><head><title>${e(frm.doc.certificate_name)}</title></head><body style="font-family:Arial;text-align:center"><h2>${e(frm.doc.certificate_name)} · ${e(frm.doc.name)}</h2><img alt="QR" src="${e(result.svg)}" style="width:240px;height:240px"><pre style="white-space:pre-wrap">${e(result.payload)}</pre><button onclick="window.print()">${e(__("Print"))}</button></body></html>`);
                    popup.document.close();
                });
            }});
            dialog.show();
        });
    }
});
