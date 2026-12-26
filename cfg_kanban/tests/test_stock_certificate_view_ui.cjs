/* Runs the real inline renderer; no stock actions or scanner interaction. */
const assert = require('node:assert/strict');
const {test} = require('node:test');
const view = require('../public/js/finished_certificate_data.js');
const escape = value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;')
    .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const render = data => view.certificatesHTML(data, escape);
const item = overrides => ({handling_unit:'H1',tag:'103-24',item_code:'BAG',quantity:10,
    stock_uom:'Nos',certificate_set:'SET',certificates:[],reports:[],...overrides});
const report = overrides => ({run:'RUN1',status:'ERP Posted',run_status:'Completed',
    stock_entry:'REPACK1',fields:[],lots:[],...overrides});

test('issued revision, validity and stored status are distinct from printed expiry', () => {
    const html = render({items:[item({certificates:[{name:'CERT1',certificate_name_snapshot:'Bag Print',
        certificate_code_snapshot:'PRINT',revision_snapshot:2,status:'Expired',certified_qty:10,
        stock_uom:'Nos',valid_from:'2026-01-01',valid_until:'2026-12-31'}],reports:[report({
        fields:[{key:'printed_expiry',label:'Printed Expiry',value:'2027-06-30'}]})]})]});
    for (const value of ['Bag Print','PRINT','Revision 2','Expired','2026-12-31','2027-06-30','CERT1','REPACK1'])
        assert(html.includes(value), value);
    assert(html.includes('Printed expiry and certificate validity are separate'));
});

test('all stored labels and values are escaped, including report and tag identifiers', () => {
    const html = render({items:[item({tag:'<img onerror=bad>',item_code:'<script>bad</script>',
        reports:[report({run:'<svg onload=bad>',warning:'<iframe>',fields:[{label:'<img>',value:'<script>'}],
        lots:[{name:'<object>',quantity:0,fields:[{label:'Counter',value:0}]}]})]})],notices:['<input>']});
    assert(!/<(?:img|script|svg|iframe|object|input)\b/.test(html));
    for (const value of ['&lt;img','&lt;script','&lt;svg','&lt;input','>0<']) assert(html.includes(value),value);
});

test('pending increments never imply released stock or a posted Repack', () => {
    const html = render({items:[item({handling_unit:null,quantity:null,tag_held:true,reports:[report({
        status:'Pending ERP settlement',pending:true,stock_entry:null,run_status:'Awaiting Source ERP Stock'})]})]});
    for (const value of ['Unposted output','Tag held','Pending ERP settlement','No certified stock is released'])
        assert(html.includes(value),value);
    assert(!html.includes('REPACK1'));
    assert(!html.includes('Recorded tag quantity: 0'));
});

test('each loaded bin identity has separate fields and per-report provenance', () => {
    const html = render({items:[item({tag:'TAG-A',reports:[report({fields:[{label:'Expiry',value:'2027-01-01'}],
        lots:[{name:'P1',quantity:2,recorded_on:'2026-12-26',fields:[{key:'boundary',value:'00001',value_scope:'Per Report'}]}]})]}),
        item({handling_unit:'H2',tag:'TAG-B',reports:[report({run:'RUN2',fields:[{label:'Expiry',value:'2027-02-02'}]})]})]});
    const a = html.slice(html.indexOf('<article'),html.indexOf('</article>'));
    const b = html.slice(html.lastIndexOf('<article'));
    assert(a.includes('TAG-A') && a.includes('2027-01-01') && a.includes('00001'));
    assert(!a.includes('TAG-B') && !a.includes('2027-02-02'));
    assert(b.includes('TAG-B') && b.includes('2027-02-02') && !b.includes('00001'));
    assert(a.includes('not an allocated ERP serial range'));
});

test('transferred or split stock identifies parent captures without claiming exact child serials', () => {
    const html = render({items:[item({handling_unit:'CHILD',quantity:2,reports:[report({source_tag:'PARENT'})]})]});
    assert(html.includes('Captured on source stock identity: PARENT'));
    assert(html.includes('not exact serials allocated to this tag'));
    assert(html.includes('Recorded tag quantity: 2 Nos'));
});

test('empty, restricted and limited views state what is available without old-fill fallback', () => {
    assert.equal(render(null),'');
    assert(render({items:[]}).includes('Empty bins do not inherit previous fills'));
    assert(render({items:[item({restricted:true})]}).includes('require Read permission'));
    assert(render({items:[],notices:['Company scope denied']}).includes('Company scope denied'));
    assert(render({items:[item({reports:[report({history_limited:true})]})],truncated:true}).includes('Only recent reports'));
    assert(render({items:[],truncated:true}).includes('Scan an individual contained Stock Tag'));
});

test('certificate display is inline and has no operational controls or focus targets', () => {
    const html = render({items:[item({reports:[report({pending:true})]})]});
    assert(html.includes('Certificate Details'));
    assert(!/<(?:button|input|textarea|select|audio|video|a)\b/i.test(html));
    assert(!/tabindex|autofocus|CFG:CMD|data-live-focus|onclick|presigned|https?:/i.test(html));
});
