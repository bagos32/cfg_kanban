/* Execute the actual Desk invitation handler with a data-URI QR response. */
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const pageSource=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_mobile_admin/kanban_mobile_admin.js'),'utf8');
const escape=value=>String(value??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const qr='data:image/svg+xml;base64,'+Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="145" height="145"><path fill="white" d="M0 0h145v145H0z"/><path d="M20 20h35v35H20zM90 20h35v35H90zM20 90h35v35H20zM90 90h15v15H90z"/></svg>').toString('base64');
async function invitationFixture(overrides={}){
 const dialogs=[],calls=[],response={code:'ABCD-EFGH-JKLM-NPQR',qr_svg:qr,url:'https://example.invalid/kanban-mobile',expires_on:'2026-12-06 16:10:00',...overrides};
 const host={html(){return this;},on(){return this;}};
 const page={body:{},set_primary_action(label,fn){this.issue=fn;},set_secondary_action(){},add_menu_item(){}};
 class Dialog{constructor(options){Object.assign(this,options);dialogs.push(this);}show(){this.visible=true;}hide(){this.visible=false;}}
 const frappe={pages:{'kanban-mobile-admin':{}},ui:{make_app_page:()=>page,Dialog},utils:{escape_html:escape},call:async request=>{calls.push(request);return {message:request.method.endsWith('issue_invitation')?response:[]};}};
 vm.runInNewContext(pageSource,{frappe,$:()=>({appendTo:()=>host})},{filename:'kanban_mobile_admin.js'});
 frappe.pages['kanban-mobile-admin'].on_page_load({});await Promise.resolve();page.issue();
 await dialogs[0].primary_action({operator_profile:'TEST-OPERATOR',companies:['TEST-COMPANY'],nickname:'Test phone',default_panel:'My Tasks'});
 return {html:dialogs[1].fields[0].options,dialogs,calls,response};
}

test('issued invitation renders the server QR data URI as an image alongside the manual code',async()=>{
 const r=await invitationFixture();
 const image=r.html.match(/<img\b[^>]*>/)?.[0];assert(image,'Invitation needs a visible QR image');
 assert(image.includes('class="cfg-mobile-invitation-qr"'));assert(image.includes('src="'+qr+'"'));
 assert(image.includes('width="220"'));assert(image.includes('height="220"'));
 assert(r.html.includes('<h3>'+r.response.code+'</h3>'));assert(r.html.includes(r.response.expires_on));
 assert(r.dialogs[1].visible);assert(!r.dialogs[0].visible);
});

test('displaying a QR issues one invitation and keeps the existing Company/profile request',async()=>{
 const r=await invitationFixture(),requests=r.calls.filter(x=>x.method.endsWith('issue_invitation'));
 assert.equal(requests.length,1);assert.equal(requests[0].args.companies,'["TEST-COMPANY"]');
 assert.equal(requests[0].args.operator_profile,'TEST-OPERATOR');
 assert(r.html.includes('href="https://example.invalid/kanban-mobile"'));
 assert(!r.html.includes('kanban-mobile?'));assert(r.html.includes('Home Screen'));
});

test('QR attributes and manual invitation text are escaped without changing the returned data',async()=>{
 const value='data:image/svg+xml;base64,TEST" onerror="bad',code='<test & code>';
 const r=await invitationFixture({qr_svg:value,code});
 const image=r.html.match(/<img\b[^>]*>/)?.[0];assert(image);
 assert(image.includes('src="'+escape(value)+'"'));assert(!image.includes(' onerror="'));
 assert(r.html.includes('<h3>'+escape(code)+'</h3>'));assert.equal(r.response.qr_svg,value);
});
module.exports={invitationFixture};
