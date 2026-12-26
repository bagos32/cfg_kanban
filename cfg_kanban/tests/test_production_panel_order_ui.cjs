/* Executes the actual page render with section doubles, preserving event callbacks. */
const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const panel = fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_operator/kanban_operator.js'),'utf8');
const code = panel.slice(panel.indexOf('\tfunction render() {'),panel.indexOf('\tfunction render_service_tasks('));
function harness(context = {}) {
    const sections = [], calls = [], events = [];
    const root = {empty(){sections.length=0;return this;},html(value){sections.push(value);return this;},
        append(value){sections.push(value);return this;},find(){return node();}};
    function node(html='') { return {html(){return this;},find(){return node();},hide(){return this;},empty(){return this;},
        toggle(){return this;},on(event,fn){events.push([event,fn]);return this;},append(){return this;},
        appendTo(target){if(target===root)sections.push(html);return this;}}; }
    const state = {operator:{employee:'EMP',employee_name:'Operator',permissions:{}},session_token:'TOKEN',context:{
        card:{name:'CARD',card_number:'PROD-1',card_type:'Physical Batch Card',current_state:'Production Released'},
        master:{control_type:'Production',kanban_name:'Master'},cycle:{name:'CYCLE',status:'In Production'},
        executions:[{name:'E1',operation:'Packing'},{name:'E2',operation:'Washing'}],...context}};
    const env = {state,$root:root,$operator_identity:node(),$card_camera:node(),$current_action:node(),$:node,
        __:v=>v,frappe:{utils:{escape_html:v=>String(v??''),get_random:()=> 'NONCE'}},
        set_scanner_message(){},focus_scanner(){calls.push('focus');},refresh_console(){},
        document_link:(dt,name)=>`${dt}:${name}`,status_line:()=>'',indicator:()=> 'blue',
        consume_card(){},propose_runtime_selection(){},show_timeline(){},open_pphu_event_dialog(){},
        add_action(){},scan_operator_qr(){},show_operator_login(){},show_development_proxy_login(){}};
    for (const name of ['render_pphu_events','render_production_material_flow','render_production_stock_entries',
        'render_process_tasks','render_job_role_coverage','render_summaries','render_service_tasks',
        'render_certificate_process','render_workstation_queue','render_live_current_action'])
        env[name] = (...args) => {sections.push(name);calls.push([name,...args]);};
    env.render_executions = rows => {calls.push(['render_executions',rows]);if(rows.length)sections.push('render_executions');};
    vm.createContext(env);vm.runInContext(code+';globalThis.draw=render;',env);
    return {state,sections,calls,events,draw:env.draw};
}

test('production operation cards immediately follow main Card ahead of ERP, material and summaries', () => {
    const h = harness({route_warnings:['ROUTE WARNING'],work_order_attention:{message:'ERP attention'},
        cycle:{name:'CYCLE',runtime_allocation:'ALLOC',status:'In Production'}});
    h.draw();
    assert(h.sections[0].includes('cfg-active-production-card'));
    assert.equal(h.sections[1],'render_executions');
    for (const name of ['render_pphu_events','render_production_material_flow','render_production_stock_entries',
        'render_process_tasks','render_job_role_coverage','render_summaries']) assert(h.sections.indexOf(name)>1,name);
    assert(h.sections[2].includes('ROUTE WARNING'));
    assert(h.sections[3].includes('ERP attention'));
    assert.equal(h.calls.filter(c=>c[0]==='render_executions').length,1);
    assert.strictEqual(h.calls.find(c=>c[0]==='render_executions')[1],h.state.context.executions);
});

test('Process Card, repeat refresh and newly released Card preserve lane identity and ordering', () => {
    const h = harness({card:{name:'PROCESS',card_number:'OP-1',card_type:'Process Kanban',operation:'Packing'}});
    h.draw();assert.equal(h.sections[1],'render_executions');
    h.draw();assert.equal(h.sections.filter(c=>c==='render_executions').length,1);
    assert.equal(h.state.context.executions.map(e=>e.name).join(','),'E1,E2');
    h.state.context.cycle=null;h.state.context.executions=[];h.draw();
    assert(!h.sections.includes('render_executions'));
    h.state.context.cycle={name:'NEW'};h.state.context.executions=[{name:'E3'}];h.draw();
    assert.equal(h.sections[1],'render_executions');
});

test('non-Production, Service, Certificate and Workstation panels keep their existing section flow', () => {
    const non = harness({master:{control_type:'Purchase Replenishment'}});non.draw();
    assert(non.sections.indexOf('render_executions')>non.sections.indexOf('render_summaries'));
    const service = harness({service_identity_card:true});service.draw();
    assert(service.sections.includes('render_service_tasks'));assert(!service.sections.includes('render_executions'));
    const cert = harness({master:{control_type:'Certificate Process'}});cert.draw();
    assert(cert.sections.includes('render_certificate_process'));assert(!cert.sections.includes('render_executions'));
    const station = harness({workstation_queue_card:true});station.draw();
    assert.deepEqual(station.sections,['render_workstation_queue','render_live_current_action']);
});

test('no selected Card and user switching clear old cards using the existing render path', () => {
    const h = harness();h.draw();assert(h.sections.includes('render_executions'));
    h.state.context=null;h.draw();assert(!h.sections.includes('render_executions'));
    assert(h.sections[0].includes('No production card is selected'));
    h.state.operator=null;h.draw();assert(!h.sections.includes('render_executions'));
    assert(h.sections[0].includes('Operator identification required'));
});
