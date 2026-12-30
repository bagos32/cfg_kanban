const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const script = fs.readFileSync(path.join(__dirname, '../cfg_kanban/report/kanban_operational_inventory_balance/kanban_operational_inventory_balance.js'), 'utf8');

function setup(canCreate=false) {
    const calls=[], handlers={}, buttons={};
    const frappe={query_reports:{},boot:{user:{can_create:canCreate?['CFG Kanban Stock Tag Reconciliation']:[]}},
        query_report:{get_filter_value:()=> 'A'},new_doc:(...args)=>calls.push(args)};
    vm.runInNewContext(script,{frappe,__:value=>value,$:element=>({attr:()=>element.payload})});
    const wrapper={off(){return this;},on(event,selector,handler){handlers[event]=handler;return this;}};
    const report={prepared_report:true,prepared_report_name:'OLD',report_doc:{prepared_report:1},
        page:{wrapper,add_inner_button(label,fn){buttons[label]=fn;}},get_filter_value:()=> 'A',
        set_filter_value:(...args)=>calls.push(args),refresh:()=>calls.push('refresh')};
    const config=frappe.query_reports['Kanban Operational Inventory Balance'];config.onload(report);
    return {config,report,calls,handlers,buttons};
}

test('report starts fresh, retires an old prepared route and retains summary navigation',()=>{
    const h=setup();assert.equal(h.report.ignore_prepared_report,true);assert.equal(h.report.prepared_report,false);
    assert.equal(h.report.prepared_report_name,null);assert.equal(h.report.report_doc.prepared_report,0);
    h.buttons['Summary View']();assert.deepEqual(h.calls,[['display_mode','Summary'],'refresh']);
});
test('viewer gets no new reconciliation button; existing native create access retains its button',()=>{
    assert.equal(setup().buttons['Reconcile Stock Tags'],undefined);
    const h=setup(true);h.buttons['Reconcile Stock Tags']();
    assert.equal(h.calls[0][0],'CFG Kanban Stock Tag Reconciliation');
});
test('missing comparison or operational access is shown as unavailable, while genuine zero stays zero',()=>{
    const h=setup();const format=(value)=>'native '+value;
    assert.match(h.config.formatter(null,null,{fieldname:'erp_actual_qty'},{erp_actual_qty:null},format),/Unavailable/);
    assert.equal(h.config.formatter(0,null,{fieldname:'erp_actual_qty'},{erp_actual_qty:0},format),'native 0');
    assert.equal(h.config.formatter('A',null,{fieldname:'company'},{company:'A'},format),'native A');
});
test('tag drill-down still reruns the report with exact row filters and detail mode',()=>{
    const h=setup();let prevented=false;
    const payload={company:'A',warehouse:'WH-A1',item_code:'RAW',stock_uom:'Kg',certificate_posting_status:'ERP Posted'};
    h.handlers['click.cfg_inventory_tag_detail']({preventDefault(){prevented=true;},currentTarget:{payload:encodeURIComponent(JSON.stringify(payload))}});
    assert.ok(prevented);assert.deepEqual(h.calls.at(-2),['display_mode','Tag Detail']);assert.equal(h.calls.at(-1),'refresh');
    assert.ok(h.calls.some(row=>Array.isArray(row)&&row[0]==='warehouse'&&row[1]==='WH-A1'));
});
